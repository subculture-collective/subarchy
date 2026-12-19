package update

import (
	"context"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"syscall"
	"time"
)

const (
	keyringPoll = 2 * time.Second
	// lockWait is for a lock file: gpg holds one only while it writes.
	lockWait = 30 * time.Second
	// wkdWait is for archlinux-keyring-wkd-sync, which fetches keys one by
	// one for several minutes.
	wkdWait = 5 * time.Minute
)

// CheckKeyring reports, before pacman starts, a keyring pacman could not use
// for reasons other than a bad signature. It runs as root, as pacman does,
// and changes nothing.
//
// gpg waits forever for a lock it cannot clear, so `pacman-key --populate` in
// a keyring package's install script would hang inside the transaction. And
// gpg started while another rewrites pubring.gpg can create a
// pubring.kbx, which then hides the trusted keys: pacman calls good packages
// corrupted. So wait for the sync and the locks before anything runs gpg.
func CheckKeyring(ctx context.Context, r Runner, out io.Writer, sleep func(context.Context, time.Duration) error) error {
	conf, err := r.Output(ctx, "pacman-conf", "GPGDir")
	if err != nil {
		return fmt.Errorf("keyring: pacman-conf GPGDir: %w", err)
	}
	dir := filepath.Clean(strings.TrimSpace(conf))

	wait := func(limit time.Duration, busy func() string) error {
		for waited := time.Duration(0); ; waited += keyringPoll {
			why := busy()
			if why == "" {
				return nil
			}
			if waited >= limit {
				return fmt.Errorf("the pacman keyring is busy, so pacman was not started: %s", why)
			}
			if waited == 0 {
				fmt.Fprintf(out, ">> waiting up to %s for the pacman keyring: %s\n", limit, why)
			}
			if err := sleep(ctx, keyringPoll); err != nil {
				return err
			}
		}
	}
	if err := wait(wkdWait, func() string {
		// "auto-restart" is the pause before a retry, not a running sync.
		state, err := r.Output(ctx, "systemctl", "show", "--property=SubState", "--value", "archlinux-keyring-wkd-sync.service")
		if err != nil || strings.TrimSpace(state) != "start" {
			return ""
		}
		return "archlinux-keyring-wkd-sync.service is refreshing keys; update again when it has finished"
	}); err != nil {
		return err
	}
	if err := wait(lockWait, func() string {
		for _, name := range []string{"pubring.gpg.lock", "pubring.kbx.lock", "trustdb.gpg.lock"} {
			if why := lockHolder(filepath.Join(dir, name)); why != "" {
				return why
			}
		}
		return ""
	}); err != nil {
		return err
	}
	return checkStrayKeybox(ctx, r, dir)
}

// lockHolder describes who holds a GnuPG lock file ("<pid>\n<host>\n"), or
// returns "" when the lock is free. gpg removes a lock itself when its
// process on this host is gone, so that one counts as free.
func lockHolder(path string) string {
	b, err := os.ReadFile(path)
	if errors.Is(err, os.ErrNotExist) {
		return ""
	}
	if err != nil {
		return err.Error()
	}
	pidLine, rest, _ := strings.Cut(string(b), "\n")
	owner := strings.TrimSpace(rest)
	pid, err := strconv.Atoi(strings.TrimSpace(pidLine))
	if err != nil || pid <= 0 || owner == "" {
		return path + " names no process; if no gpg or pacman-key is running, remove that lock file"
	}
	host, err := os.Hostname()
	if err != nil {
		return err.Error()
	}
	if owner != host {
		return fmt.Sprintf("%s was left by process %d on host %q, which gpg never clears; if no gpg or pacman-key is running, remove that lock file", path, pid, owner)
	}
	if errors.Is(syscall.Kill(pid, 0), syscall.ESRCH) {
		return ""
	}
	return fmt.Sprintf("%s is held by process %d; if that is not gpg or pacman-key, the lock is stale and can be removed", path, pid)
}

// checkStrayKeybox finds a pubring.kbx that gpg prefers over the real
// pubring.gpg and that lacks the machine's own ultimately trusted key.
func checkStrayKeybox(ctx context.Context, r Runner, dir string) error {
	keybox := filepath.Join(dir, "pubring.kbx")
	if _, err := os.Stat(keybox); err != nil {
		return nil // the usual case; pacman reports an unreadable keyring
	}
	if ring, err := os.Stat(filepath.Join(dir, "pubring.gpg")); err != nil || ring.Size() == 0 {
		return nil // the keybox is the keyring
	}
	keys, err := r.Output(ctx, "gpg", "--homedir", dir, "--no-permission-warning", "--batch",
		"--no-auto-check-trustdb", "--with-colons", "--list-keys")
	if err != nil {
		return fmt.Errorf("keyring: list keys: %w", err)
	}
	if strings.Contains("\n"+keys, "\npub:u:") {
		return nil
	}
	return fmt.Errorf("the pacman keyring is not trusted, so pacman was not started: %s hides the keys in pubring.gpg, "+
		"and pacman would call good packages corrupted. Removing that file alone does not restore trust. "+
		"To rebuild the keyring and keep the old one: "+
		"sudo mv %s %s.old && sudo pacman-key --init && sudo pacman-key --populate "+
		"(then add again any key you added by hand)", keybox, dir, dir)
}
