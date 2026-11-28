package main

import (
	"bytes"
	"context"
	"errors"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

// flakyFetcher answers checkupdates from a script of results, one per call;
// the last entry repeats. A nil entry is a success with one update.
type flakyFetcher struct {
	fakeRunner
	script []error
	calls  int
}

func (f *flakyFetcher) Output(_ context.Context, _ ...string) (string, error) {
	i := min(f.calls, len(f.script)-1)
	f.calls++
	if f.script[i] != nil {
		return "", f.script[i]
	}
	return "a 1 -> 2\n", nil
}

func exitWith(code string) error { return exec.Command("sh", "-c", "exit "+code).Run() }

func newRetryApp(t *testing.T, f *flakyFetcher) (*app, *bytes.Buffer, *[]time.Duration, string) {
	t.Helper()
	f.tools = map[string]bool{"checkupdates": true}
	a, _, errOut := newApp(t, f)
	var slept []time.Duration
	a.sleep = func(_ context.Context, d time.Duration) error { slept = append(slept, d); return nil }
	dir, _ := a.stateDir()
	if err := os.MkdirAll(dir, 0o755); err != nil {
		t.Fatal(err)
	}
	return a, errOut, &slept, dir
}

func TestCheckRetriesTransientFailure(t *testing.T) {
	f := &flakyFetcher{script: []error{exitWith("1"), nil}}
	a, errOut, slept, dir := newRetryApp(t, f)
	if err := os.WriteFile(filepath.Join(dir, staleMarker), []byte("old\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	if code := a.main(context.Background(), []string{"check", "--state", "-q"}); code != 0 {
		t.Fatalf("exit %d, stderr %q", code, errOut)
	}
	if f.calls != 2 || len(*slept) != 1 || (*slept)[0] != checkBackoff[0] {
		t.Errorf("calls %d, slept %v", f.calls, *slept)
	}
	if got, _ := os.ReadFile(filepath.Join(dir, "update-count")); string(got) != "1\n" {
		t.Errorf("count = %q", got)
	}
	if _, err := os.Stat(filepath.Join(dir, staleMarker)); !errors.Is(err, os.ErrNotExist) {
		t.Errorf("stale marker not cleared: %v", err)
	}
	if s := errOut.String(); !strings.Contains(s, "attempt 1 of 3 failed") || !strings.Contains(s, "ok after 2 attempt") {
		t.Errorf("stderr = %q", s)
	}
}

func TestCheckKeepsLastCountWhenFetchKeepsFailing(t *testing.T) {
	f := &flakyFetcher{script: []error{exitWith("1")}}
	a, errOut, slept, dir := newRetryApp(t, f)
	if err := os.WriteFile(filepath.Join(dir, "update-count"), []byte("7\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	if code := a.main(context.Background(), []string{"check", "--state", "-q"}); code != exitStale {
		t.Fatalf("exit %d, want %d", code, exitStale)
	}
	if f.calls != 3 || len(*slept) != 2 {
		t.Errorf("calls %d, slept %v", f.calls, *slept)
	}
	if got, _ := os.ReadFile(filepath.Join(dir, "update-count")); string(got) != "7\n" {
		t.Errorf("count changed to %q", got)
	}
	if got, err := os.ReadFile(filepath.Join(dir, staleMarker)); err != nil || !strings.Contains(string(got), "checkupdates failed") {
		t.Errorf("stale marker = %q, %v", got, err)
	}
	if n := strings.Count(errOut.String(), "failed:"); n != 3 {
		t.Errorf("%d failures logged: %q", n, errOut)
	}

	// Without --state the failure is a plain error, still after retrying.
	f.calls = 0
	if code := a.main(context.Background(), []string{"check"}); code != 1 || f.calls != 3 {
		t.Errorf("interactive exit %d, calls %d, want 1 and 3", code, f.calls)
	}
}

func TestCheckDoesNotRetryNoUpdates(t *testing.T) {
	f := &flakyFetcher{script: []error{exitWith("2")}}
	a, _, slept, _ := newRetryApp(t, f)
	if code := a.main(context.Background(), []string{"check", "--state"}); code != 2 || f.calls != 1 || len(*slept) != 0 {
		t.Errorf("exit %d, calls %d, slept %v", code, f.calls, *slept)
	}
}

func TestCheckStopsWaitingOnCancel(t *testing.T) {
	f := &flakyFetcher{script: []error{exitWith("1")}}
	a, _, _, _ := newRetryApp(t, f)
	ctx, cancel := context.WithCancel(context.Background())
	a.sleep = func(ctx context.Context, _ time.Duration) error { cancel(); return ctx.Err() }
	if code := a.main(ctx, []string{"check", "--state"}); code != 1 || f.calls != 1 {
		t.Errorf("exit %d, calls %d", code, f.calls)
	}
}

func TestCheckKeepsFirstFailureTimeAndFailsAfterLimit(t *testing.T) {
	f := &flakyFetcher{script: []error{exitWith("1")}}
	a, _, _, dir := newRetryApp(t, f)
	marker := filepath.Join(dir, staleMarker)

	// A recent first failure: still an outage, and its time is kept.
	recent := time.Now().UTC().Add(-time.Hour).Format(time.RFC3339)
	if err := os.WriteFile(marker, []byte(recent+" checkupdates failed\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	if code := a.main(context.Background(), []string{"check", "--state", "-q"}); code != exitStale {
		t.Fatalf("recent failure: exit %d, want %d", code, exitStale)
	}
	if got, _ := os.ReadFile(marker); !strings.HasPrefix(string(got), recent+" ") {
		t.Errorf("first failure time not kept: %q", got)
	}

	// Failing for longer than staleLimit: a plain error, so the unit fails.
	old := time.Now().UTC().Add(-staleLimit - time.Hour).Format(time.RFC3339)
	if err := os.WriteFile(marker, []byte(old+" checkupdates failed\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	if code := a.main(context.Background(), []string{"check", "--state", "-q"}); code != 1 {
		t.Errorf("old failure: exit %d, want 1", code)
	}
	if _, err := os.Stat(marker); err != nil {
		t.Errorf("marker removed after a failed check: %v", err)
	}
}
