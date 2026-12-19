package update

import (
	"bytes"
	"context"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

const wkdState = "systemctl show --property=SubState --value archlinux-keyring-wkd-sync.service"

// keyringFixture is a keyring directory with files in it, a fake runner that
// names it as pacman's, and a sleep that only counts.
func keyringFixture(t *testing.T, files map[string]string) (dir string, f *fake, slept *time.Duration, sleep func(context.Context, time.Duration) error) {
	t.Helper()
	dir = t.TempDir()
	for name, content := range files {
		if err := os.WriteFile(filepath.Join(dir, name), []byte(content), 0o600); err != nil {
			t.Fatal(err)
		}
	}
	f = &fake{outputs: map[string]string{"pacman-conf GPGDir": dir + "/\n", wkdState: "dead\n"}}
	slept = new(time.Duration)
	return dir, f, slept, func(ctx context.Context, d time.Duration) error {
		*slept += d
		return ctx.Err()
	}
}

func lockFile(pid int, host string) string { return fmt.Sprintf("%10d\n%s\n", pid, host) }

func TestCheckKeyring(t *testing.T) {
	host, err := os.Hostname()
	if err != nil {
		t.Fatal(err)
	}
	const deadPID = 1 << 30 // above the kernel's pid limit
	for _, tt := range []struct {
		name  string
		files map[string]string
		wkd   []string // unit states, in order; then dead
		keys  string   // gpg's key listing
		want  []string // in the error; none means no error
		slept time.Duration
	}{
		{name: "healthy", files: map[string]string{"pubring.gpg": "x"}},
		{name: "lock held by a running process",
			files: map[string]string{"pubring.gpg.lock": lockFile(os.Getpid(), host)},
			want:  []string{"busy", "pubring.gpg.lock", fmt.Sprintf("process %d", os.Getpid())}, slept: lockWait},
		{name: "lock left by another host name",
			files: map[string]string{"pubring.kbx.lock": lockFile(deadPID, "archiso")},
			want:  []string{"busy", "pubring.kbx.lock", `host "archiso"`}, slept: lockWait},
		{name: "unreadable lock",
			files: map[string]string{"trustdb.gpg.lock": "junk"},
			want:  []string{"busy", "trustdb.gpg.lock"}, slept: lockWait},
		{name: "gpg removes a dead local process's lock itself",
			files: map[string]string{"pubring.gpg.lock": lockFile(deadPID, host)}},
		{name: "WKD sync finishes in time", wkd: []string{"start", "start"}, slept: 2 * keyringPoll},
		{name: "WKD sync waiting to retry is not running", wkd: []string{"auto-restart"}},
		{name: "stray keybox hides the trusted keys",
			files: map[string]string{"pubring.gpg": "x", "pubring.kbx": "x"}, keys: "pub:-:4096:1:AA:\n",
			want: []string{"pubring.kbx", "not trusted", "pacman-key --init"}},
		{name: "keybox with the trusted keys",
			files: map[string]string{"pubring.gpg": "x", "pubring.kbx": "x"}, keys: "tru::1:\npub:u:4096:1:AA:\n"},
		{name: "keybox beside an empty pubring.gpg",
			files: map[string]string{"pubring.gpg": "", "pubring.kbx": "x"}},
	} {
		t.Run(tt.name, func(t *testing.T) {
			dir, f, slept, sleep := keyringFixture(t, tt.files)
			f.series = map[string][]string{wkdState: tt.wkd}
			f.outputs["gpg --homedir "+dir+" --no-permission-warning --batch --no-auto-check-trustdb --with-colons --list-keys"] = tt.keys
			err := CheckKeyring(context.Background(), f, &bytes.Buffer{}, sleep)
			if (err != nil) != (tt.want != nil) {
				t.Fatalf("error %v, want %q", err, tt.want)
			}
			for _, w := range tt.want {
				if !strings.Contains(err.Error(), w) {
					t.Errorf("error %q lacks %q", err, w)
				}
			}
			if *slept != tt.slept {
				t.Errorf("waited %s, want %s", *slept, tt.slept)
			}
			// The check diagnoses; it must leave every file as it was.
			for name, content := range tt.files {
				if b, err := os.ReadFile(filepath.Join(dir, name)); err != nil || string(b) != content {
					t.Errorf("%s changed: %q, %v", name, b, err)
				}
			}
			if len(f.ran) != 0 {
				t.Errorf("ran %q", f.ran)
			}
		})
	}
}

func TestCheckKeyringBoundsWKDSync(t *testing.T) {
	_, f, slept, sleep := keyringFixture(t, nil)
	f.outputs[wkdState] = "start\n"
	out := &bytes.Buffer{}
	err := CheckKeyring(context.Background(), f, out, sleep)
	if err == nil || !strings.Contains(err.Error(), "busy") || !strings.Contains(err.Error(), "archlinux-keyring-wkd-sync") {
		t.Errorf("error = %v", err)
	}
	if *slept != wkdWait {
		t.Errorf("waited %s, want %s", *slept, wkdWait)
	}
	if strings.Count(out.String(), "waiting") != 1 {
		t.Errorf("want one line saying what it waits for:\n%s", out)
	}
}

func TestCheckKeyringStopsOnInterrupt(t *testing.T) {
	_, f, _, sleep := keyringFixture(t, nil)
	f.outputs[wkdState] = "start\n"
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	if err := CheckKeyring(ctx, f, &bytes.Buffer{}, sleep); err != context.Canceled {
		t.Errorf("error = %v", err)
	}
}
