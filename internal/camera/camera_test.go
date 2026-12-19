package camera

import (
	"os"
	"path/filepath"
	"reflect"
	"testing"
	"unsafe"

	"golang.org/x/sys/unix"
)

// The kernel reads these structs by size: sizes and numbers as
// <linux/videodev2.h> gives them.
func TestKernelABI(t *testing.T) {
	if s := unsafe.Sizeof(queryctrl{}); s != 68 {
		t.Errorf("queryctrl is %d bytes", s)
	}
	if s := unsafe.Sizeof(querymenu{}); s != 44 {
		t.Errorf("querymenu is %d bytes", s)
	}
	if s := unsafe.Sizeof(control{}); s != 8 {
		t.Errorf("control is %d bytes", s)
	}
}

// fake is a driver: its controls in id order, with menu entries by index.
type fake struct {
	ctrls []queryctrl
	menus map[uint32]map[uint32]querymenu
	value map[uint32]int32
	sets  []uint32
	err   error
	// auto: while the first control is not 0, the second is inactive.
	auto [2]uint32
}

func name(s string) (b [32]byte) { copy(b[:], s); return }

func (f *fake) ioctl(req uintptr, p unsafe.Pointer) error {
	if f.err != nil {
		return f.err
	}
	switch req {
	case vidiocQueryctrl:
		q := (*queryctrl)(p)
		for _, c := range f.ctrls {
			if c.ID > q.ID&^flagNext {
				if c.ID == f.auto[1] && f.value[f.auto[0]] != 0 {
					c.Flags |= flagInactive
				}
				*q = c
				return nil
			}
		}
	case vidiocQuerymenu:
		q := (*querymenu)(p)
		if m, ok := f.menus[q.ID][q.Index]; ok {
			m.ID, m.Index = q.ID, q.Index
			*q = m
			return nil
		}
	case vidiocGCtrl:
		c := (*control)(p)
		c.Value = f.value[c.ID]
		return nil
	case vidiocSCtrl:
		c := (*control)(p)
		f.value[c.ID] = c.Value
		f.sets = append(f.sets, c.ID)
		return nil
	}
	return unix.EINVAL
}

func webcam() *fake {
	return &fake{
		ctrls: []queryctrl{
			{ID: 0x980001, Type: 6, Name: name("User Controls")},
			{ID: 0x980900, Type: typeInteger, Name: name("Brightness"), Min: -64, Max: 64, Step: 1, Default: 0},
			{ID: 0x98090c, Type: typeBoolean, Name: name("White Balance, Automatic"), Max: 1, Step: 1, Default: 1},
			{ID: 0x980910, Type: typeInteger, Name: name("Disabled"), Flags: flagDisabled},
			{ID: 0x980911, Type: typeInteger, Name: name("Read only"), Flags: flagReadOnly},
			{ID: 0x980912, Type: 4, Name: name("A button"), Flags: flagWriteOnly},
			{ID: 0x980918, Type: typeMenu, Name: name("Power Line Frequency"), Max: 2, Default: 1},
			{ID: 0x98091a, Type: typeInteger, Name: name("White Balance Temperature"), Min: 2800, Max: 6500, Step: 10, Default: 4600},
			{ID: 0x98091b, Type: typeInteger64 + 2, Name: name("A string")},
			{ID: 0x9a0920, Type: typeIntegerMenu, Name: name("Link Frequency"), Max: 1},
		},
		menus: map[uint32]map[uint32]querymenu{
			0x980918: {0: {Name: name("Disabled")}, 2: {Name: name("60 Hz")}}, // no entry 1
			0x9a0920: {0: {Name: [32]byte{0x40, 0x42, 0x0f}}, 1: {Name: [32]byte{0x80, 0x84, 0x1e}}},
		},
		value: map[uint32]int32{0x980900: 12, 0x98090c: 0, 0x980918: 2, 0x98091a: 3000},
		auto:  [2]uint32{0x98090c, 0x98091a},
	}
}

func device(f *fake) *Device { return &Device{ioctl: f.ioctl} }

func TestControls(t *testing.T) {
	got, err := device(webcam()).Controls()
	if err != nil {
		t.Fatal(err)
	}
	want := []Control{
		{ID: 0x980900, Name: "Brightness", Type: "integer", Min: -64, Max: 64, Step: 1, Value: 12},
		{ID: 0x98090c, Name: "White Balance, Automatic", Type: "boolean", Max: 1, Step: 1, Default: 1},
		{ID: 0x980918, Name: "Power Line Frequency", Type: "menu", Max: 2, Step: 1, Default: 1, Value: 2,
			Menu: []Choice{{0, "Disabled"}, {2, "60 Hz"}}},
		{ID: 0x98091a, Name: "White Balance Temperature", Type: "integer", Min: 2800, Max: 6500, Step: 10, Default: 4600, Value: 3000},
		{ID: 0x9a0920, Name: "Link Frequency", Type: "menu", Max: 1, Step: 1, Menu: []Choice{{0, "1000000"}, {1, "2000000"}}},
	}
	if !reflect.DeepEqual(got, want) {
		t.Errorf("got  %+v\nwant %+v", got, want)
	}

	// Nothing adjustable is an empty list; a vanished device is an error.
	if got, err := device(&fake{}).Controls(); err != nil || len(got) != 0 {
		t.Errorf("no controls: %v %v", got, err)
	}
	if _, err := device(&fake{err: unix.ENODEV}).Controls(); err != unix.ENODEV {
		t.Errorf("unplugged: %v", err)
	}
}

// A value under an automatic mode is inactive, so it goes back to its
// default before the mode does.
func TestReset(t *testing.T) {
	f := webcam()
	if err := device(f).Reset(); err != nil {
		t.Fatal(err)
	}
	for _, c := range f.ctrls {
		if v, ok := f.value[c.ID]; ok && v != c.Default {
			t.Errorf("%s is %d, default %d", c.Name[:], v, c.Default)
		}
	}
	if n := len(f.sets); n != 4 || f.sets[n-2] != 0x98090c {
		t.Errorf("order: %#x", f.sets)
	}

	// With the automatic mode on, its value is left to the camera.
	f = webcam()
	f.value[0x98090c] = 1
	if err := device(f).Reset(); err != nil {
		t.Fatal(err)
	}
	if f.value[0x98091a] != 3000 {
		t.Error("an inactive control was written")
	}
}

func TestList(t *testing.T) {
	root := t.TempDir()
	node := func(n, dev, name, caps string) {
		put(t, filepath.Join(root, "sys/class/video4linux", n, "dev"), dev+"\n")
		put(t, filepath.Join(root, "sys/class/video4linux", n, "name"), name+"\n")
		put(t, filepath.Join(root, "run/udev/data/c"+dev), "S:x\nE:ID_V4L_CAPABILITIES="+caps+"\n")
	}
	if got := List(root); len(got) != 0 {
		t.Errorf("no cameras: %v", got)
	}
	node("video10", "81:10", "Webcam", ":capture:")
	node("video2", "81:2", "Webcam", ":capture:")
	node("video3", "81:3", "Webcam", ":") // the metadata node
	node("video4", "81:4", "Decoder", ":video_output:")
	want := []Camera{{"/dev/video2", "Webcam"}, {"/dev/video10", "Webcam"}}
	if got := List(root); !reflect.DeepEqual(got, want) {
		t.Errorf("got %v", got)
	}
}

func put(t *testing.T, path, text string) {
	t.Helper()
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(path, []byte(text), 0o644); err != nil {
		t.Fatal(err)
	}
}

func TestOpenErrors(t *testing.T) {
	if _, err := Open(filepath.Join(t.TempDir(), "video0")); Explain(err) != "The camera was disconnected." {
		t.Errorf("missing: %q", Explain(err))
	}
	for err, want := range map[error]string{
		&os.PathError{Err: unix.EACCES}: "Access to the camera was denied.",
		&os.PathError{Err: unix.EBUSY}:  "Another program is using the camera.",
		unix.ENODEV:                     "The camera was disconnected.",
		unix.EIO:                        "The camera did not answer (input/output error).",
	} {
		if got := Explain(err); got != want {
			t.Errorf("%v: %q", err, got)
		}
	}
}
