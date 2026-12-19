package main

import (
	"bufio"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"os/signal"
	"path/filepath"
	"strings"
	"syscall"
	"time"

	"git.subcult.tv/subculture-collective/subarchy/internal/display"
)

// previewTimeout is how long an unconfirmed arrangement stays.
const previewTimeout = 15 * time.Second

// layout prints the connected displays as an unnamed profile, for the
// display panel to arrange and hand to preview.
func (a *app) layout() int {
	ms, _, err := a.live()
	if err != nil {
		return a.fail(err)
	}
	if err := json.NewEncoder(a.stdout).Encode(display.Capture("", ms, nil)); err != nil {
		return a.fail(err)
	}
	return 0
}

// preview reads a profile on the first line of stdin and moves the displays
// to its positions. "keep" on the next line saves the layout. Anything else
// puts the old one back: another line, the end of input (the panel or the
// shell is gone), the timeout, a display that comes or goes, or a signal.
// The panel starts it in its own session, so it outlives the shell.
func (a *app) preview() int {
	// Replies may have no reader left; that must not stop the revert.
	signal.Ignore(syscall.SIGPIPE)
	stop := make(chan os.Signal, 1)
	signal.Notify(stop, syscall.SIGTERM, syscall.SIGINT, syscall.SIGHUP)
	defer signal.Stop(stop)

	in := bufio.NewReader(a.stdin)
	raw, err := in.ReadBytes('\n')
	if err != nil {
		return a.fail(fmt.Errorf("no arrangement on stdin: %w", err))
	}
	var p display.Profile
	if err := json.Unmarshal(raw, &p); err != nil {
		return a.fail(fmt.Errorf("arrangement: %w", err))
	}
	lock, err := a.endPreview()
	if err != nil {
		return a.fail(err)
	}
	defer lock.Close()
	if err := syscall.FcntlFlock(lock.Fd(), syscall.F_SETLKW, &syscall.Flock_t{Type: syscall.F_WRLCK}); err != nil {
		return a.fail(fmt.Errorf("another preview is starting: %w", err))
	}
	// Listen before looking, so no change falls in between.
	conn, err := a.openEvents()
	if err != nil {
		return a.fail(err)
	}
	defer conn.Close()
	ms, _, err := a.live()
	if err != nil {
		return a.fail(err)
	}
	apply, restore, err := display.Arrange(p, ms)
	if err != nil {
		return a.fail(err)
	}
	revert := func(why string) int {
		if err := a.hypr.Eval(restore); err != nil {
			return a.fail(fmt.Errorf("could not restore the displays (%s): %w", why, err))
		}
		fmt.Fprintln(a.stdout, "reverted", why)
		return 0
	}

	changed := make(chan struct{}, 1)
	go func() {
		sc := bufio.NewScanner(conn)
		sc.Buffer(make([]byte, 0, 64<<10), 1<<20)
		for sc.Scan() && !display.MonitorEvent(sc.Text()) {
		}
		changed <- struct{}{}
	}()
	answer := make(chan string, 1)
	go func() {
		line, _ := in.ReadString('\n')
		answer <- strings.TrimSpace(line)
	}()

	if err := a.hypr.Eval(apply); err != nil {
		a.fail(err)
		revert("not applied")
		return 1
	}
	timeout := a.after(previewTimeout)
	fmt.Fprintln(a.stdout, "previewing", int(previewTimeout.Seconds()))
	select {
	case <-timeout:
		return revert("timeout")
	case <-changed:
		return revert("displays changed")
	case <-stop:
		return revert("cancelled")
	case line := <-answer:
		if line != "keep" {
			return revert("cancelled")
		}
	}
	now, ws, err := a.live()
	if err == nil && outputs(now) != outputs(ms) {
		return revert("displays changed")
	}
	var name string
	if err == nil {
		name, err = a.remember("arranged", now, ws)
	}
	if err != nil {
		a.fail(fmt.Errorf("could not save the arrangement: %w", err))
		revert("not saved")
		return 1
	}
	fmt.Fprintln(a.stdout, "kept", name)
	return 0
}

// outputs tells one set of connected, enabled displays from another.
func outputs(ms []display.Monitor) string {
	var s strings.Builder
	for _, m := range ms {
		fmt.Fprintf(&s, "%s\x00%s\x00%s\x00%t\n", m.Name, m.Description, m.Serial, m.Disabled)
	}
	return s.String()
}

// endPreview makes a running preview restore the old arrangement and waits
// until it has, so that nothing else reads or saves an unconfirmed one. A
// preview holds a write lock on the returned file; everyone else shares it.
func (a *app) endPreview() (*os.File, error) {
	if err := os.MkdirAll(filepath.Dir(a.lockFile), 0o700); err != nil {
		return nil, err
	}
	f, err := os.OpenFile(a.lockFile, os.O_CREATE|os.O_RDWR|syscall.O_CLOEXEC, 0o600)
	if err != nil {
		return nil, err
	}
	holder := syscall.Flock_t{Type: syscall.F_RDLCK}
	err = syscall.FcntlFlock(f.Fd(), syscall.F_GETLK, &holder)
	if err == nil && holder.Type == syscall.F_WRLCK {
		if err = syscall.Kill(int(holder.Pid), syscall.SIGTERM); errors.Is(err, syscall.ESRCH) {
			err = nil // it ended by itself
		}
	}
	if err == nil {
		err = syscall.FcntlFlock(f.Fd(), syscall.F_SETLKW, &syscall.Flock_t{Type: syscall.F_RDLCK})
	}
	if err != nil {
		f.Close()
		return nil, fmt.Errorf("%s: %w", a.lockFile, err)
	}
	return f, nil
}
