// Command subcult-camera serves `subcult camera watch` (issue #397), the
// camera panel's helper. It lists the cameras, and opens the one the panel
// names on standard input:
//
//	open /dev/video0
//	set <control id> <value>
//	reset
//
// It answers with JSON lines, sleeps in between, and exits when the panel
// closes its input, which releases the camera. It never captures.
package main

import (
	"bufio"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"strings"

	"golang.org/x/sys/unix"

	"git.subcult.tv/subculture-collective/subarchy/internal/camera"
	"git.subcult.tv/subculture-collective/subarchy/internal/dispatch"
)

var routes = []dispatch.Described{
	{Words: []string{"camera", "watch"}, Metadata: dispatch.Metadata{
		Summary: "List cameras and adjust the chosen one's controls from standard input (the camera panel's helper)", Hidden: true}},
}

type device interface {
	Controls() ([]camera.Control, error)
	Set(id uint32, value int32) error
	Reset() error
	Close() error
}

// line is one line of output. cameras: the list, at the start and after a
// change. controls: the open camera's. error: a change it refused. closed:
// a camera that did not open or is gone.
type line struct {
	Event    string           `json:"event"`
	Cameras  []camera.Camera  `json:"cameras,omitempty"`
	Path     string           `json:"path,omitempty"`
	Controls []camera.Control `json:"controls,omitempty"`
	Message  string           `json:"message,omitempty"`
}

type watcher struct {
	list func() []camera.Camera
	open func(path string) (device, error)

	out  *json.Encoder
	dev  device
	path string
}

func (w *watcher) emit(l line) { _ = w.out.Encode(l) }

func (w *watcher) release() {
	if w.dev != nil {
		_ = w.dev.Close()
	}
	w.dev, w.path = nil, ""
}

func (w *watcher) fail(path string, err error) {
	w.release()
	w.emit(line{Event: "closed", Path: path, Message: camera.Explain(err)})
}

func (w *watcher) run(stdin io.Reader, stdout, stderr io.Writer, changes <-chan struct{}) int {
	w.out = json.NewEncoder(stdout)
	defer w.release()
	requests := make(chan string)
	go func() {
		defer close(requests)
		sc := bufio.NewScanner(stdin)
		for sc.Scan() {
			requests <- sc.Text()
		}
	}()
	w.emit(line{Event: "cameras", Cameras: w.list()})
	for {
		select {
		case <-changes:
			cams := w.list()
			if w.dev != nil && !has(cams, w.path) {
				w.fail(w.path, unix.ENODEV)
			}
			w.emit(line{Event: "cameras", Cameras: cams})
		case r, ok := <-requests:
			if !ok {
				return 0
			}
			if err := w.handle(r); err != nil {
				fmt.Fprintf(stderr, "subcult camera: %q: %v\n", r, err)
			}
		}
	}
}

func has(cams []camera.Camera, path string) bool {
	for _, c := range cams {
		if c.Path == path {
			return true
		}
	}
	return false
}

func (w *watcher) handle(request string) error {
	word, rest, _ := strings.Cut(request, " ")
	if word == "open" {
		w.release()
		if !has(w.list(), rest) {
			w.fail(rest, unix.ENODEV)
			return nil
		}
		dev, err := w.open(rest)
		if err != nil {
			w.fail(rest, err)
			return err
		}
		w.dev, w.path = dev, rest
		return w.show()
	}
	if w.dev == nil {
		return errors.New("no camera is open")
	}
	var err error
	switch word {
	case "set":
		var id uint32
		var value int32
		if _, err := fmt.Sscanf(rest, "%d %d", &id, &value); err != nil {
			return err
		}
		err = w.dev.Set(id, value)
	case "reset":
		err = w.dev.Reset()
	default:
		return errors.New("want open, set or reset")
	}
	if errors.Is(err, unix.ENODEV) {
		w.fail(w.path, err)
		return err
	}
	if err != nil {
		w.emit(line{Event: "error", Path: w.path, Message: "The camera refused the change."})
		return err
	}
	return w.show()
}

// show reads the controls again after every change: one can switch others
// on or off.
func (w *watcher) show() error {
	controls, err := w.dev.Controls()
	if err != nil {
		w.fail(w.path, err)
		return err
	}
	w.emit(line{Event: "controls", Path: w.path, Controls: controls})
	return nil
}

// plugged signals when udev's record of a video device (major 81) changes.
func plugged(dir string) (<-chan struct{}, error) {
	fd, err := unix.InotifyInit1(unix.IN_CLOEXEC)
	if err != nil {
		return nil, err
	}
	if _, err := unix.InotifyAddWatch(fd, dir, unix.IN_CREATE|unix.IN_MOVED_TO|unix.IN_DELETE); err != nil {
		unix.Close(fd)
		return nil, err
	}
	changes := make(chan struct{}, 1)
	go func() {
		buf := make([]byte, 64*1024)
		for {
			n, err := unix.Read(fd, buf)
			if errors.Is(err, unix.EINTR) {
				continue
			}
			if err != nil {
				return
			}
			// File names in the buffer are the only text it can hold.
			if strings.Contains(string(buf[:n]), "c81:") {
				select {
				case changes <- struct{}{}:
				default: // one is waiting already
				}
			}
		}
	}()
	return changes, nil
}

func main() {
	args := os.Args[1:]
	if len(args) == 1 && args[0] == dispatch.MetadataFlag {
		if json.NewEncoder(os.Stdout).Encode(routes) != nil {
			os.Exit(1)
		}
		return
	}
	if len(args) != 1 || args[0] != "watch" {
		fmt.Fprintln(os.Stderr, "Usage: subcult camera watch")
		os.Exit(2)
	}
	changes, err := plugged("/run/udev/data")
	if err != nil {
		fmt.Fprintf(os.Stderr, "subcult camera: plugging is not noticed: %v\n", err)
	}
	w := &watcher{
		list: func() []camera.Camera { return camera.List("/") },
		open: func(path string) (device, error) { return camera.Open(path) },
	}
	os.Exit(w.run(os.Stdin, os.Stdout, os.Stderr, changes))
}
