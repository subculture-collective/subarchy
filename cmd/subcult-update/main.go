// Command subcult-update serves `subcult update` (ADR 0026): snapshot,
// upgrade, DKMS check, migrations, optional firmware/AUR/mise updates,
// cleanup and a report; `subcult update check` counts available updates;
// `subcult update migrate` runs or lists pending migrations.
package main

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"os/signal"
	"path/filepath"
	"strconv"
	"strings"
	"syscall"
	"time"

	"git.subcult.tv/subculture-collective/subarchy/internal/atomicfile"
	"git.subcult.tv/subculture-collective/subarchy/internal/dispatch"
	"git.subcult.tv/subculture-collective/subarchy/internal/update"
)

var routes = []dispatch.Described{
	{Words: []string{"update"}, Metadata: dispatch.Metadata{
		Values:  map[string][]string{"": {"--yes", "--no-snapshot", "--dry-run"}},
		Summary: "Update the system: snapshot, packages, migrations, cleanup",
		Args:    "[--yes] [--no-snapshot] [--dry-run]", RequiresSudo: true,
		Examples: []string{"subcult update", "subcult update --dry-run"}}},
	{Words: []string{"update", "check"}, Metadata: dispatch.Metadata{
		Values:  map[string][]string{"": {"--quiet", "--state"}},
		Summary: "Count available package updates without installing them, retrying a failed fetch",
		Args:    "[--quiet] [--state]", Examples: []string{"subcult update check"}}},
	{Words: []string{"update", "migrate"}, Metadata: dispatch.Metadata{
		Values:  map[string][]string{"": {"--pending", "--mark-all"}, "--pending": nil, "--mark-all": nil},
		Summary: "Run pending migrations, or list them with --pending",
		Args:    "[--pending | --mark-all]", Examples: []string{"subcult update migrate --pending"}}},
	{Words: []string{"update", "privileged"}, Metadata: dispatch.Metadata{
		Summary: "Run one root step of the update (used through sudo)",
		Args:    "snapshot | upgrade [--noconfirm] | prune | services", Hidden: true, RequiresSudo: true}},
}

// selfPath is the installed helper used for the privileged steps.
const selfPath = "/usr/bin/subcult-update"

type app struct {
	stdin          io.Reader
	stdout, stderr io.Writer
	runner         update.Runner
	migrations     func() (update.Migrations, error)
	euid           int
	procDir        string // /proc, for the services step
	stateDir       func() (string, error)
	sleep          func(context.Context, time.Duration) error // injectable for tests
}

// checkBackoff is the wait before each retry of a failed fetch: three
// attempts, at most 20 s of waiting in total.
var checkBackoff = []time.Duration{5 * time.Second, 15 * time.Second}

// exitStale is the status of a --state check whose fetch failed every time.
// The last count stays in place and the unit treats it as success.
const exitStale = 3

// staleLimit is how long failed checks count as an outage. After that the
// check reports an error, so a check that never works shows as a failed unit.
const staleLimit = 72 * time.Hour

func sleepCtx(ctx context.Context, d time.Duration) error {
	t := time.NewTimer(d)
	defer t.Stop()
	select {
	case <-ctx.Done():
		return ctx.Err()
	case <-t.C:
		return nil
	}
}

func main() {
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM, syscall.SIGHUP)
	defer stop()
	a := &app{
		stdin: os.Stdin, stdout: os.Stdout, stderr: os.Stderr,
		runner:     update.ExecRunner{Stdin: os.Stdin, Stdout: os.Stdout, Stderr: os.Stderr},
		migrations: update.DefaultMigrations,
		euid:       os.Geteuid(),
		procDir:    "/proc",
		stateDir:   stateDir,
		sleep:      sleepCtx,
	}
	os.Exit(a.main(ctx, os.Args[1:]))
}

func (a *app) main(ctx context.Context, args []string) int {
	if len(args) == 1 && args[0] == dispatch.MetadataFlag {
		if err := json.NewEncoder(a.stdout).Encode(routes); err != nil {
			return a.fail(err)
		}
		return 0
	}
	sub := ""
	if len(args) > 0 && !strings.HasPrefix(args[0], "-") {
		sub, args = args[0], args[1:]
	}
	if sub == "privileged" {
		return a.privileged(ctx, strings.Join(args, " "))
	}
	flags := map[string]bool{}
	for _, f := range args {
		flags[f] = true
	}
	allowed := map[string][]string{
		"":        {"--yes", "-y", "--no-snapshot", "--dry-run", "-n", "--help", "-h"},
		"check":   {"--quiet", "-q", "--state"},
		"migrate": {"--pending", "--mark-all"},
	}
	known, ok := allowed[sub]
	if !ok {
		return a.usage(fmt.Errorf("unknown subcommand %q", sub))
	}
	for f := range flags {
		if !contains(known, f) {
			return a.usage(fmt.Errorf("unknown option %s", f))
		}
	}
	switch sub {
	case "check":
		return a.check(ctx, flags["--quiet"] || flags["-q"], flags["--state"], len(checkBackoff)+1)
	case "migrate":
		return a.migrate(ctx, flags["--pending"], flags["--mark-all"])
	}
	if flags["--help"] || flags["-h"] {
		a.help(a.stdout)
		return 0
	}
	return a.update(ctx, flags["--yes"] || flags["-y"], flags["--no-snapshot"], flags["--dry-run"] || flags["-n"])
}

func contains(list []string, s string) bool {
	for _, x := range list {
		if x == s {
			return true
		}
	}
	return false
}

func (a *app) help(w io.Writer) {
	fmt.Fprintln(w, "Usage:")
	for _, r := range routes {
		fmt.Fprintf(w, "  subcult %s %s\n      %s\n", strings.Join(r.Words, " "), r.Args, r.Summary)
	}
}

func (a *app) usage(err error) int {
	fmt.Fprintf(a.stderr, "subcult update: %v\n\n", err)
	a.help(a.stderr)
	return 2
}

func (a *app) fail(err error) int {
	fmt.Fprintf(a.stderr, "subcult update: %v\n", err)
	return 1
}

func (a *app) update(ctx context.Context, yes, noSnapshot, dryRun bool) int {
	m, err := a.migrations()
	if err != nil {
		return a.fail(err)
	}
	r := a.runner
	procDir := "/proc"
	if dryRun {
		r = update.DryRunner{Runner: r, Out: a.stdout}
		// The root-only service scan is read-only, but sudo can still ask
		// for a password. A dry run must not invoke privileged queries.
		procDir = ""
	} else {
		stopAuthorization, err := update.Authorize(ctx, r)
		if err != nil {
			return a.fail(err)
		}
		defer stopAuthorization()
	}
	u := &update.Updater{R: r, O: update.Options{
		Yes: yes, NoSnapshot: noSnapshot || dryRun, Version: dispatch.Version,
		ModulesDir: "/usr/lib/modules", ProcDir: procDir, Migrations: m, Stdin: a.stdin, Stdout: a.stdout,
		Privileged:      []string{"sudo", selfPath, "privileged"},
		ChannelRefresh:  []string{"sudo", "/usr/bin/subcult-channel", "refresh", "--quiet", "--exit-changed"},
		HyprlandSession: os.Getenv("HYPRLAND_INSTANCE_SIGNATURE") != "",
	}}
	rep, err := u.Run(ctx)
	// After a failed migration the packages are replaced and every other
	// step has run: show the report and refresh the indicator, then fail.
	var migErr *update.MigrationError
	if err != nil && !errors.As(err, &migErr) {
		return a.fail(err)
	}
	fmt.Fprint(a.stdout, "\n"+rep.Summary())
	// The bar reads a persisted count. Refresh it after the upgrade instead
	// of leaving yesterday's value visible until the randomized daily check.
	if !dryRun && a.runner.Has("checkupdates") {
		fmt.Fprintln(a.stdout, ">> refreshing the update indicator")
		// One attempt: a person is waiting, and the daily timer retries.
		if code := a.check(ctx, false, true, 1); code == 1 || code == exitStale {
			fmt.Fprintln(a.stdout, "warning: the update indicator could not be refreshed.")
		}
	}
	if err != nil {
		return a.fail(err)
	}
	return 0
}

// privileged runs one fixed root step after normal sudo authentication
// (ADR 0069).
func (a *app) privileged(ctx context.Context, step string) int {
	argv, ok := update.PrivilegedSteps(dispatch.Version)[step]
	if !ok && step != "services" {
		return a.usage(fmt.Errorf("unknown privileged step %q", step))
	}
	if a.euid != 0 {
		return a.fail(errors.New("privileged steps run as root, through sudo"))
	}
	if step == "services" {
		services, err := update.ServicesNeedingRestart(a.procDir)
		if err != nil {
			return a.fail(err)
		}
		for _, s := range services {
			fmt.Fprintln(a.stdout, s)
		}
		return 0
	}
	if step == "snapshot" {
		out, err := a.runner.Output(ctx, argv...)
		fmt.Fprint(a.stdout, out)
		if err != nil {
			return a.fail(err)
		}
		return 0
	}
	if strings.HasPrefix(step, "upgrade") {
		if err := update.CheckKeyring(ctx, a.runner, a.stdout, a.sleep); err != nil {
			return a.fail(err)
		}
	}
	if err := a.runner.Run(ctx, argv...); err != nil {
		return a.fail(err)
	}
	return 0
}

func stateDir() (string, error) {
	state := os.Getenv("XDG_STATE_HOME")
	if state == "" {
		home, err := os.UserHomeDir()
		if err != nil {
			return "", err
		}
		state = filepath.Join(home, ".local", "state")
	}
	return filepath.Join(state, "subcult"), nil
}

// writeState records the update count for the bar (ADR 0026), in one step
// so the bar never reads an empty file.
func (a *app) writeState(n int) error {
	dir, err := a.stateDir()
	if err != nil {
		return err
	}
	return atomicfile.Write(filepath.Join(dir, "update-count"), []byte(strconv.Itoa(n)+"\n"), 0o644)
}

// staleMarker sits next to update-count while the count is out of date.
// Its contents are "<RFC 3339 time of the first failure> <reason>".
const staleMarker = "update-stale"

func (a *app) clearStale() error {
	dir, err := a.stateDir()
	if err != nil {
		return err
	}
	if err := os.Remove(filepath.Join(dir, staleMarker)); err != nil && !errors.Is(err, os.ErrNotExist) {
		return err
	}
	return nil
}

// markStale writes the marker, keeping the first failure's time if one is
// already recorded, and returns that time.
func (a *app) markStale() (time.Time, error) {
	dir, err := a.stateDir()
	if err != nil {
		return time.Time{}, err
	}
	path := filepath.Join(dir, staleMarker)
	if b, err := os.ReadFile(path); err == nil {
		if f := strings.Fields(string(b)); len(f) > 0 {
			if since, err := time.Parse(time.RFC3339, f[0]); err == nil {
				return since, nil
			}
		}
	}
	now := time.Now().UTC()
	return now, atomicfile.Write(path, []byte(now.Format(time.RFC3339)+" checkupdates failed\n"), 0o644)
}

// fetch runs checkupdates, retrying real fetch errors (exit 1) up to
// attempts times with backoff. Exit 2 means no updates and is not retried.
// Every failed attempt is logged to stderr, quiet or not.
func (a *app) fetch(ctx context.Context, attempts int) (out string, used int, err error) {
	for used = 1; ; used++ {
		out, err = a.runner.Output(ctx, "checkupdates", "--nocolor")
		var exit *exec.ExitError
		if err == nil || (errors.As(err, &exit) && exit.ExitCode() == 2) {
			return out, used, err
		}
		fmt.Fprintf(a.stderr, "update check: attempt %d of %d failed: %v\n", used, attempts, err)
		if used >= attempts || ctx.Err() != nil {
			return out, used, err
		}
		if a.sleep(ctx, checkBackoff[min(used-1, len(checkBackoff)-1)]) != nil {
			return out, used, err
		}
	}
}

// check prints the number of available updates. Exit 0 when there are
// updates, 2 when there are none (checkupdates' convention), 1 on error.
// With state, a fetch that fails every attempt leaves the last count alone,
// marks it stale and exits exitStale.
func (a *app) check(ctx context.Context, quiet, state bool, attempts int) int {
	if !a.runner.Has("checkupdates") {
		return a.fail(errors.New("checkupdates not found (pacman-contrib)"))
	}
	out, used, err := a.fetch(ctx, attempts)
	var exit *exec.ExitError
	noUpdates := errors.As(err, &exit) && exit.ExitCode() == 2
	if err != nil && !noUpdates {
		if state && ctx.Err() == nil {
			fmt.Fprintf(a.stderr, "update check: giving up after %d attempt(s); keeping the last count, marked stale\n", used)
			since, serr := a.markStale()
			if serr != nil {
				return a.fail(serr)
			}
			if time.Since(since) > staleLimit {
				return a.fail(fmt.Errorf("checkupdates has failed since %s: %w", since.Format(time.RFC3339), err))
			}
			return exitStale
		}
		return a.fail(fmt.Errorf("checkupdates: %w", err))
	}
	if quiet || used > 1 {
		fmt.Fprintf(a.stderr, "update check: ok after %d attempt(s)\n", used)
	}
	if state {
		if serr := a.clearStale(); serr != nil {
			return a.fail(serr)
		}
	}
	if noUpdates {
		if state {
			if err := a.writeState(0); err != nil {
				return a.fail(err)
			}
		}
		if !quiet {
			fmt.Fprintln(a.stdout, "0 updates")
		}
		return 2
	}
	n := 0
	for _, line := range strings.Split(out, "\n") {
		if strings.TrimSpace(line) != "" {
			n++
		}
	}
	if state {
		if err := a.writeState(n); err != nil {
			return a.fail(err)
		}
	}
	if quiet {
		fmt.Fprintln(a.stdout, n)
	} else {
		fmt.Fprintf(a.stdout, "%d updates (run subcult update)\n", n)
	}
	return 0
}

func (a *app) migrate(ctx context.Context, pendingOnly, markAll bool) int {
	m, err := a.migrations()
	if err != nil {
		return a.fail(err)
	}
	switch {
	case pendingOnly && markAll:
		return a.usage(errors.New("--pending and --mark-all are exclusive"))
	case markAll:
		if err := m.MarkAll(); err != nil {
			return a.fail(err)
		}
		return 0
	case pendingOnly:
		pending, err := m.Pending()
		if err != nil {
			return a.fail(err)
		}
		for _, p := range pending {
			fmt.Fprintln(a.stdout, p)
		}
		if len(pending) == 0 {
			return 1 // like omarchy-migrate --pending: nothing pending
		}
		return 0
	}
	ran, err := m.Run(ctx, a.runner)
	for _, r := range ran {
		fmt.Fprintf(a.stdout, "ran %s\n", r)
	}
	if err != nil {
		return a.fail(err)
	}
	return 0
}
