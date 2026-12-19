package main

import (
	"bufio"
	"encoding/json"
	"errors"
	"io"
	"testing"

	"golang.org/x/sys/unix"

	"git.subcult.tv/subculture-collective/subarchy/internal/camera"
)

type fakeDevice struct {
	value  int32
	err    error
	closed bool
}

func (f *fakeDevice) Controls() ([]camera.Control, error) {
	return []camera.Control{{ID: 1, Name: "Brightness", Type: "integer", Max: 100, Step: 1, Default: 50, Value: f.value}}, f.err
}
func (f *fakeDevice) Set(id uint32, v int32) error {
	if f.err == nil {
		f.value = v
	}
	return f.err
}
func (f *fakeDevice) Reset() error { f.value = 50; return f.err }
func (f *fakeDevice) Close() error { f.closed = true; return nil }

func TestWatch(t *testing.T) {
	two := []camera.Camera{{Path: "/dev/video0", Name: "A"}, {Path: "/dev/video2", Name: "B"}}
	cameras := two
	a, b := &fakeDevice{value: 10}, &fakeDevice{value: 20}
	opened := 0
	w := &watcher{
		list: func() []camera.Camera { return cameras },
		open: func(path string) (device, error) {
			opened++
			switch path {
			case "/dev/video0":
				return a, nil
			case "/dev/video2":
				return b, nil
			}
			return nil, errors.New("unexpected " + path)
		},
	}
	in, stdin := io.Pipe()
	out, stdout := io.Pipe()
	changes := make(chan struct{})
	done := make(chan int)
	go func() { done <- w.run(in, stdout, io.Discard, changes) }()
	sc := bufio.NewScanner(out)
	next := func(event string) line {
		t.Helper()
		if !sc.Scan() {
			t.Fatal("the helper stopped")
		}
		var l line
		if err := json.Unmarshal(sc.Bytes(), &l); err != nil || l.Event != event {
			t.Fatalf("want %s, got %s (%v)", event, sc.Text(), err)
		}
		return l
	}
	say := func(s string) { _, _ = io.WriteString(stdin, s+"\n") }

	if l := next("cameras"); len(l.Cameras) != 2 || opened != 0 {
		t.Fatalf("listing opened a camera or lost one: %+v, %d opened", l, opened)
	}
	say("open /dev/video0")
	if l := next("controls"); l.Path != "/dev/video0" || l.Controls[0].Value != 10 {
		t.Errorf("%+v", l)
	}
	say("set 1 70")
	if l := next("controls"); l.Controls[0].Value != 70 {
		t.Errorf("%+v", l)
	}
	// Choosing another camera releases the first.
	say("open /dev/video2")
	if l := next("controls"); l.Path != "/dev/video2" || !a.closed || a.value != 70 {
		t.Errorf("%+v, first closed %v", l, a.closed)
	}
	say("reset")
	if l := next("controls"); l.Controls[0].Value != 50 {
		t.Errorf("%+v", l)
	}
	// A refused value keeps the camera and shows what it still has.
	b.err = unix.ERANGE
	say("set 1 999")
	if l := next("error"); l.Message == "" || b.closed {
		t.Errorf("%+v, closed %v", l, b.closed)
	}
	b.err = nil
	// Another camera leaving changes only the list.
	cameras = two[1:]
	changes <- struct{}{}
	if l := next("cameras"); len(l.Cameras) != 1 || b.closed {
		t.Errorf("%+v, closed %v", l, b.closed)
	}
	// Unplugging the open one releases it.
	cameras = nil
	changes <- struct{}{}
	if l := next("closed"); l.Message != "The camera was disconnected." || !b.closed {
		t.Errorf("%+v, closed %v", l, b.closed)
	}
	next("cameras")
	// Only listed cameras open.
	n := opened
	say("open /etc/passwd")
	if next("closed"); opened != n {
		t.Error("opened a path that is no camera")
	}
	// Back in, then gone before the list says so.
	cameras = two
	changes <- struct{}{}
	next("cameras")
	a.closed, a.err = false, unix.ENODEV
	say("open /dev/video0")
	if l := next("closed"); l.Message != "The camera was disconnected." || !a.closed {
		t.Errorf("%+v, closed %v", l, a.closed)
	}
	// The panel going away releases the camera.
	b.closed = false
	say("open /dev/video2")
	next("controls")
	stdin.Close()
	if code := <-done; code != 0 || !b.closed {
		t.Errorf("exit %d, closed %v", code, b.closed)
	}
}
