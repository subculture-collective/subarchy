// Package camera lists the cameras and reads and sets the controls one
// reports (brightness, exposure, focus and the like) over the kernel's V4L2
// API (issue #397). It never starts a stream, so it captures nothing.
package camera

import (
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"unsafe"

	"golang.org/x/sys/unix"
)

// From include/uapi/linux/videodev2.h. The numbers are the same on every
// architecture with the generic ioctl encoding (x86, arm64).
const (
	vidiocGCtrl     = 0xc008561b
	vidiocSCtrl     = 0xc008561c
	vidiocQueryctrl = 0xc0445624
	vidiocQuerymenu = 0xc02c5625

	typeInteger     = 1
	typeBoolean     = 2
	typeMenu        = 3
	typeInteger64   = 5
	typeIntegerMenu = 9

	flagDisabled  = 0x1
	flagGrabbed   = 0x2
	flagReadOnly  = 0x4
	flagInactive  = 0x10
	flagWriteOnly = 0x40
	flagNext      = 0x80000000
)

type queryctrl struct {
	ID, Type                uint32
	Name                    [32]byte
	Min, Max, Step, Default int32
	Flags                   uint32
	_                       [2]uint32
}

// Name holds an int64 for an integer menu.
type querymenu struct {
	ID, Index uint32
	Name      [32]byte
	_         uint32
}

type control struct {
	ID    uint32
	Value int32
}

// Camera is one capture device.
type Camera struct {
	Path string `json:"path"`
	Name string `json:"name"`
}

// Choice is one entry of a menu control.
type Choice struct {
	Value int32  `json:"value"`
	Name  string `json:"name"`
}

// Control is one adjustment the camera reports. Inactive: the camera does
// not take it now, usually because an automatic mode decides it.
type Control struct {
	ID       uint32   `json:"id"`
	Name     string   `json:"name"`
	Type     string   `json:"type"` // integer, boolean or menu
	Min      int32    `json:"min"`
	Max      int32    `json:"max"`
	Step     int32    `json:"step"`
	Default  int32    `json:"default"`
	Value    int32    `json:"value"`
	Inactive bool     `json:"inactive"`
	Menu     []Choice `json:"menu,omitempty"`
}

// List finds the capture devices under root ("/") from sysfs and udev's
// records, without opening any of them.
func List(root string) []Camera {
	nodes, _ := filepath.Glob(filepath.Join(root, "sys/class/video4linux/video*"))
	sort.Slice(nodes, func(i, j int) bool { return number(nodes[i]) < number(nodes[j]) })
	cams := []Camera{}
	for _, node := range nodes {
		dev, err := os.ReadFile(filepath.Join(node, "dev"))
		if err != nil {
			continue
		}
		// A webcam also has a metadata node, which lists no capture.
		data, _ := os.ReadFile(filepath.Join(root, "run/udev/data", "c"+strings.TrimSpace(string(dev))))
		_, caps, _ := strings.Cut(string(data), "E:ID_V4L_CAPABILITIES=")
		caps, _, _ = strings.Cut(caps, "\n")
		if !strings.Contains(caps, ":capture:") {
			continue
		}
		name, _ := os.ReadFile(filepath.Join(node, "name"))
		cams = append(cams, Camera{Path: "/dev/" + filepath.Base(node), Name: strings.TrimSpace(string(name))})
	}
	return cams
}

func number(node string) int {
	n, _ := strconv.Atoi(strings.TrimPrefix(filepath.Base(node), "video"))
	return n
}

// Device is an open camera.
type Device struct {
	file  *os.File
	ioctl func(req uintptr, arg unsafe.Pointer) error
}

// Open opens a camera for its controls.
func Open(path string) (*Device, error) {
	f, err := os.OpenFile(path, os.O_RDWR|unix.O_NONBLOCK, 0)
	if err != nil {
		return nil, err
	}
	fd := f.Fd()
	return &Device{file: f, ioctl: func(req uintptr, arg unsafe.Pointer) error {
		for {
			_, _, errno := unix.Syscall(unix.SYS_IOCTL, fd, req, uintptr(arg))
			if errno == 0 {
				return nil
			}
			if errno != unix.EINTR {
				return errno
			}
		}
	}}, nil
}

// Close releases the camera.
func (d *Device) Close() error { return d.file.Close() }

// Controls reads every control that can be shown and changed.
func (d *Device) Controls() ([]Control, error) {
	out := []Control{}
	q := queryctrl{ID: flagNext}
	for {
		last := q.ID &^ flagNext
		q = queryctrl{ID: last | flagNext}
		err := d.ioctl(vidiocQueryctrl, unsafe.Pointer(&q))
		// EINVAL: no further control; ENOTTY: a device without any.
		if errors.Is(err, unix.EINVAL) || errors.Is(err, unix.ENOTTY) || err == nil && q.ID <= last {
			return out, nil
		}
		if err != nil {
			return nil, err
		}
		if q.Flags&(flagDisabled|flagReadOnly|flagWriteOnly) != 0 {
			continue
		}
		c := Control{ID: q.ID, Name: text(q.Name), Min: q.Min, Max: q.Max, Step: max(1, q.Step), Default: q.Default,
			Inactive: q.Flags&(flagInactive|flagGrabbed) != 0}
		switch q.Type {
		case typeInteger:
			c.Type = "integer"
		case typeBoolean:
			c.Type = "boolean"
		case typeMenu, typeIntegerMenu:
			c.Type = "menu"
			// Menus are short; the bound is against a broken driver.
			for i := max(0, q.Min); i <= min(q.Max, 255); i++ {
				m := querymenu{ID: q.ID, Index: uint32(i)}
				if d.ioctl(vidiocQuerymenu, unsafe.Pointer(&m)) != nil {
					continue // not offered by this camera
				}
				name := text(m.Name)
				if q.Type == typeIntegerMenu {
					name = strconv.FormatInt(*(*int64)(unsafe.Pointer(&m.Name)), 10)
				}
				c.Menu = append(c.Menu, Choice{Value: i, Name: name})
			}
		default:
			continue
		}
		v := control{ID: q.ID}
		if err := d.ioctl(vidiocGCtrl, unsafe.Pointer(&v)); errors.Is(err, unix.ENODEV) {
			return nil, err
		} else if err != nil {
			continue // a control that cannot be read cannot be shown
		}
		c.Value = v.Value
		out = append(out, c)
	}
}

func text(b [32]byte) string {
	s, _, _ := strings.Cut(string(b[:]), "\x00")
	return s
}

// Set changes one control.
func (d *Device) Set(id uint32, value int32) error {
	return d.ioctl(vidiocSCtrl, unsafe.Pointer(&control{ID: id, Value: value}))
}

// Reset puts the controls back to the defaults the camera reports. The
// numbers go first: under an automatic mode, which is usually the default,
// they can no longer be set. The last pass sets those a default made active.
func (d *Device) Reset() error {
	for _, numbers := range []bool{true, false, true} {
		controls, err := d.Controls()
		if err != nil {
			return err
		}
		for _, c := range controls {
			if (c.Type == "integer") != numbers || c.Inactive || c.Value == c.Default {
				continue
			}
			if err := d.Set(c.ID, c.Default); err != nil {
				return err
			}
		}
	}
	return nil
}

// Explain turns an error from opening or reading a camera into a sentence
// for the panel.
func Explain(err error) string {
	var errno unix.Errno
	if !errors.As(err, &errno) {
		return fmt.Sprintf("The camera did not answer (%v).", err)
	}
	switch errno {
	case unix.EACCES, unix.EPERM:
		return "Access to the camera was denied."
	case unix.EBUSY:
		return "Another program is using the camera."
	case unix.ENODEV, unix.ENOENT, unix.ENXIO:
		return "The camera was disconnected."
	}
	return fmt.Sprintf("The camera did not answer (%v).", errno)
}
