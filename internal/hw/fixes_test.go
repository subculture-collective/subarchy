package hw

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func fixtureRoot(t *testing.T, files map[string]string) string {
	t.Helper()
	root := t.TempDir()
	for p, c := range files {
		full := filepath.Join(root, p)
		if err := os.MkdirAll(filepath.Dir(full), 0o755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(full, []byte(c), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	return root
}

func fixNames(fixes []Fix) []string {
	var out []string
	for _, f := range fixes {
		out = append(out, f.Name)
	}
	return out
}

func TestPeripheralBatteryDoesNotMakeALaptop(t *testing.T) {
	root := fixtureRoot(t, map[string]string{
		"proc/cpuinfo": "vendor_id\t: GenuineIntel\nmodel\t\t: 183\nflags\t\t: fpu\n",
		"sys/class/power_supply/hidpp_battery_0/type":  "Battery\n",
		"sys/class/power_supply/hidpp_battery_0/scope": "Device\n",
	})
	m, err := Detect(root)
	if err != nil {
		t.Fatal(err)
	}
	if m.Facts.Battery {
		t.Error("a wireless mouse's battery made the desktop a battery machine")
	}
	for _, name := range fixNames(Fixes(m)) {
		if name == "intel-lpmd" {
			t.Error("a desktop got the laptop power daemon")
		}
	}
}

func TestFixesPantherLakeLaptop(t *testing.T) {
	root := fixtureRoot(t, map[string]string{
		"proc/cpuinfo": "vendor_id\t: GenuineIntel\nmodel\t\t: 204\nflags\t\t: fpu\n",
		"sys/bus/pci/devices/0000:00:02.0/vendor": "0x8086\n", "sys/bus/pci/devices/0000:00:02.0/device": "0xb0a0\n", "sys/bus/pci/devices/0000:00:02.0/class": "0x030000\n",
		"sys/bus/pci/devices/0000:00:14.3/vendor": "0x8086\n", "sys/bus/pci/devices/0000:00:14.3/device": "0xe440\n", "sys/bus/pci/devices/0000:00:14.3/class": "0x028000\n",
		"sys/class/power_supply/BAT0/type":     "Battery\n",
		"sys/bus/acpi/devices/OVTI08F4:00/hid": "OVTI08F4\n",
		"sys/class/dmi/id/sys_vendor":          "Dell Inc.\n",
	})
	m, err := Detect(root)
	if err != nil {
		t.Fatal(err)
	}
	if m.Facts.CPUModel != 204 || !m.Facts.Battery || !m.hasACPI("OVTI08F4") {
		t.Fatalf("facts: %+v", m.Facts)
	}
	got := fixNames(Fixes(m))
	want := []string{"intel-wifi7-eht", "intel-fred", "intel-lpmd", "intel-video", "intel-ipu7-camera"}
	if m.Facts.Arch == "x86_64" {
		want = append(want, "hid-apple-fkeys")
	}
	if strings.Join(got, " ") != strings.Join(want, " ") {
		t.Errorf("fixes: %v, want %v", got, want)
	}
	sel := Select(m)
	for _, p := range []string{"intel-lpmd", "libvpl", "vpl-gpu-rt", "intel-ucode"} {
		if !contains(sel.Packages, p) {
			t.Errorf("packages lack %s: %v", p, sel.Packages)
		}
	}
	if contains(sel.Packages, "intel-ipu7-camera") {
		t.Error("a package that is not in Arch's repositories was selected")
	}
	if !contains(sel.Services, "intel_lpmd") {
		t.Errorf("services: %v", sel.Services)
	}
	target := t.TempDir()
	written, _, err := Apply(target, Fixes(m))
	if err != nil {
		t.Fatal(err)
	}
	for _, p := range []string{"etc/modprobe.d/iwlwifi-disable-eht.conf", "etc/limine-entry-tool.d/intel-panther-lake-fred.conf"} {
		if !contains(written, p) {
			t.Errorf("not written: %s (%v)", p, written)
		}
	}
	if b, _ := os.ReadFile(filepath.Join(target, "etc/limine-entry-tool.d/intel-panther-lake-fred.conf")); !strings.Contains(string(b), `KERNEL_CMDLINE[default]+=" fred=on"`) {
		t.Errorf("fred drop-in: %s", b)
	}
	if !NeedsInitramfs(written) {
		t.Error("modprobe and command line changes need an initramfs rebuild")
	}
	again, _, err := Apply(target, Fixes(m))
	if err != nil || len(again) != 0 {
		t.Errorf("second apply wrote %v (%v)", again, err)
	}
	// A file the user wrote is kept, and said so.
	own := filepath.Join(target, "etc/modprobe.d/iwlwifi-disable-eht.conf")
	os.WriteFile(own, []byte("options iwlwifi disable_11be=N\n"), 0o644)
	w, kept, err := Apply(target, Fixes(m))
	if err != nil || len(w) != 0 || !contains(kept, "etc/modprobe.d/iwlwifi-disable-eht.conf") {
		t.Errorf("a user file was not kept: wrote %v kept %v (%v)", w, kept, err)
	}
	if b, _ := os.ReadFile(own); string(b) != "options iwlwifi disable_11be=N\n" {
		t.Error("the user's file was overwritten")
	}
}

func TestFixesNvidiaDesktop(t *testing.T) {
	root := fixtureRoot(t, map[string]string{
		"proc/cpuinfo": "vendor_id\t: AuthenticAMD\nmodel\t\t: 97\n",
		"sys/bus/pci/devices/0000:01:00.0/vendor": "0x10de\n", "sys/bus/pci/devices/0000:01:00.0/device": "0x2684\n", "sys/bus/pci/devices/0000:01:00.0/class": "0x030000\n",
	})
	m, err := Detect(root)
	if err != nil {
		t.Fatal(err)
	}
	got := fixNames(Fixes(m))
	if !contains(got, "nvidia-modeset") || contains(got, "intel-video") || contains(got, "intel-lpmd") {
		t.Errorf("fixes: %v", got)
	}
	target := t.TempDir()
	written, _, _ := Apply(target, Fixes(m))
	if b, _ := os.ReadFile(filepath.Join(target, "etc/mkinitcpio.conf.d/nvidia.conf")); !strings.Contains(string(b), "MODULES+=(nvidia nvidia_modeset nvidia_uvm nvidia_drm)") {
		t.Errorf("nvidia initramfs modules: %s (written %v)", b, written)
	}
}

// #195: runtime PM only on a hybrid laptop; a desktop keeps the default.
func TestFixesNvidiaRuntimePM(t *testing.T) {
	laptop := fixtureRoot(t, map[string]string{
		"proc/cpuinfo":                            "vendor_id\t: GenuineIntel\nmodel\t\t: 154\n",
		"sys/class/dmi/id/chassis_type":           "10\n",
		"sys/bus/pci/devices/0000:00:02.0/vendor": "0x8086\n", "sys/bus/pci/devices/0000:00:02.0/device": "0x46a6\n", "sys/bus/pci/devices/0000:00:02.0/class": "0x030000\n",
		"sys/bus/pci/devices/0000:01:00.0/vendor": "0x10de\n", "sys/bus/pci/devices/0000:01:00.0/device": "0x25a0\n", "sys/bus/pci/devices/0000:01:00.0/class": "0x030200\n",
	})
	m, err := Detect(laptop)
	if err != nil {
		t.Fatal(err)
	}
	if !contains(fixNames(Fixes(m)), "nvidia-runtime-pm") {
		t.Fatalf("a hybrid NVIDIA laptop gets no runtime PM fix: %v", fixNames(Fixes(m)))
	}
	target := t.TempDir()
	written, _, err := Apply(target, Fixes(m))
	if err != nil {
		t.Fatal(err)
	}
	if b, _ := os.ReadFile(filepath.Join(target, "etc/modprobe.d/nvidia-pm.conf")); !strings.Contains(string(b), "NVreg_DynamicPowerManagement=0x02") {
		t.Errorf("modprobe option: %q", b)
	}
	if b, _ := os.ReadFile(filepath.Join(target, "etc/udev/rules.d/80-subarchy-nvidia-pm.rules")); !strings.Contains(string(b), `ATTR{power/control}="auto"`) {
		t.Errorf("udev rule: %q", b)
	}
	if !NeedsInitramfs(written) {
		t.Error("the modprobe option must rebuild the initramfs, which loads nvidia")
	}

	desktop := fixtureRoot(t, map[string]string{
		"proc/cpuinfo": "vendor_id\t: AuthenticAMD\nmodel\t\t: 97\n",
		"sys/bus/pci/devices/0000:01:00.0/vendor": "0x10de\n", "sys/bus/pci/devices/0000:01:00.0/device": "0x2684\n", "sys/bus/pci/devices/0000:01:00.0/class": "0x030000\n",
	})
	if m, _ := Detect(desktop); contains(fixNames(Fixes(m)), "nvidia-runtime-pm") {
		t.Error("a desktop got the runtime PM fix")
	}
}

func TestFixesVM(t *testing.T) {
	root := fixtureRoot(t, map[string]string{
		"proc/cpuinfo":                            "vendor_id\t: GenuineIntel\nmodel\t\t: 85\nflags\t\t: fpu hypervisor\n",
		"sys/class/dmi/id/sys_vendor":             "QEMU\n",
		"sys/bus/pci/devices/0000:00:01.0/vendor": "0x1234\n", "sys/bus/pci/devices/0000:00:01.0/device": "0x1111\n", "sys/bus/pci/devices/0000:00:01.0/class": "0x030000\n",
	})
	m, err := Detect(root)
	if err != nil {
		t.Fatal(err)
	}
	got := fixNames(Fixes(m))
	want := []string{}
	if m.Facts.Arch == "x86_64" {
		want = append(want, "hid-apple-fkeys")
	}
	if strings.Join(got, " ") != strings.Join(want, " ") {
		t.Errorf("a VM gets only the keyboard fix: %v", got)
	}
	if !NeedsInitramfs([]string{"etc/modprobe.d/hid_apple.conf"}) || NeedsInitramfs([]string{"etc/conf.d/x"}) {
		t.Error("NeedsInitramfs")
	}
}

func TestCatalogueIsSound(t *testing.T) {
	seen := map[string]bool{}
	for _, f := range AllFixes() {
		omarchy := strings.HasPrefix(f.Source, "install/hardware/") || strings.HasPrefix(f.Source, "plugin: ")
		if f.Name == "" || f.Summary == "" || !omarchy || f.applies == nil {
			t.Errorf("incomplete fix: %+v", f)
		}
		if seen[f.Name] {
			t.Errorf("duplicate fix %s", f.Name)
		}
		seen[f.Name] = true
		if len(f.Packages) == 0 && len(f.Services) == 0 && len(f.Files) == 0 && f.Note == "" {
			t.Errorf("fix %s does nothing", f.Name)
		}
	}
	catalog := map[string]bool{}
	for _, p := range Catalog() {
		catalog[p] = true
	}
	for _, f := range AllFixes() {
		for _, p := range f.Packages {
			if !catalog[p] {
				t.Errorf("fix %s adds %s, which the package catalogue lacks", f.Name, p)
			}
		}
	}
}

func TestDellPower(t *testing.T) {
	dell, _ := Detect(fixtureRoot(t, map[string]string{
		"proc/cpuinfo":                "vendor_id\t: GenuineIntel\nmodel\t\t: 170\n",
		"sys/class/dmi/id/sys_vendor": "Dell Inc.\n", "sys/class/dmi/id/product_name": "XPS 13 9350\n",
		"sys/class/platform-profile/platform-profile-0/name": "dell-pc\n",
	}))
	if !contains(fixNames(Fixes(dell)), "dell-power") {
		t.Errorf("a Dell with the dell-pc profile gets no dell-power fix: %v", fixNames(Fixes(dell)))
	}
	other, _ := Detect(fixtureRoot(t, map[string]string{
		"proc/cpuinfo":                "vendor_id\t: GenuineIntel\nmodel\t\t: 170\n",
		"sys/class/dmi/id/sys_vendor": "Dell Inc.\n", "sys/class/dmi/id/product_name": "OptiPlex 7010\n",
		"sys/class/platform-profile/platform-profile-0/name": "acpi-platform-profile\n",
	}))
	if contains(fixNames(Fixes(other)), "dell-power") {
		t.Error("a Dell without the dell-pc profile got the dell-power fix")
	}
	target := t.TempDir()
	written, _, err := Apply(target, Fixes(dell))
	if err != nil {
		t.Fatal(err)
	}
	if !contains(written, "etc/subcult/shell/bar.json") {
		t.Errorf("the machine layer was not written: %v", written)
	}
	b, _ := os.ReadFile(filepath.Join(target, "etc/subcult/shell/bar.json"))
	var layer struct {
		Enable []string `json:"enable"`
	}
	if err := json.Unmarshal(b, &layer); err != nil || len(layer.Enable) != 1 || layer.Enable[0] != "subcult.battery" {
		t.Errorf("machine layer: %s (%v)", b, err)
	}
	// Written again with the same content: nothing; an admin's own file: kept.
	if w, _, _ := Apply(target, Fixes(dell)); len(w) != 0 {
		t.Errorf("rewritten unchanged: %v", w)
	}
	os.WriteFile(filepath.Join(target, "etc/subcult/shell/bar.json"), []byte(`{"enable": []}`), 0o644)
	if _, kept, _ := Apply(target, Fixes(dell)); !contains(kept, "etc/subcult/shell/bar.json") {
		t.Errorf("an admin's machine layer was not kept: %v", kept)
	}
}

func contains(list []string, s string) bool {
	for _, x := range list {
		if x == s {
			return true
		}
	}
	return false
}

func TestFixesPeripherals(t *testing.T) {
	root := fixtureRoot(t, map[string]string{
		"proc/cpuinfo": "vendor_id\t: GenuineIntel\nmodel\t\t: 94\n",
		"sys/bus/pci/devices/0000:02:00.0/vendor": "0x14e4\n", "sys/bus/pci/devices/0000:02:00.0/device": "0x43a0\n", "sys/bus/pci/devices/0000:02:00.0/class": "0x028000\n",
		"sys/bus/usb/devices/1-2/idVendor": "0fd9\n", "sys/bus/usb/devices/1-2/idProduct": "0066\n", "sys/bus/usb/devices/1-2/product": "Cam Link 4K\n",
		"sys/class/input/event5/device/name": "Synaptics TM3276-022\n",
		"run/udev/data/c13:69":               "E:ID_INPUT_TOUCHPAD=1\n",
	})
	m, err := Detect(root)
	if err != nil {
		t.Fatal(err)
	}
	got := fixNames(Fixes(m))
	for _, want := range []string{"broadcom-wl", "elgato-camlink-4k"} {
		if !contains(got, want) {
			t.Errorf("fixes lack %s: %v (usb %v)", want, got, m.Facts.USBProducts)
		}
	}
	if strings.Contains(strings.ToLower(m.Facts.Touchpad), "synaptics") && !contains(got, "synaptics-intertouch") {
		t.Errorf("synaptics touchpad %q without the fix: %v", m.Facts.Touchpad, got)
	}
	sel := Select(m)
	for _, p := range []string{"broadcom-wl-dkms", "v4l2loopback-dkms", "linux-zen-headers"} {
		if !contains(sel.Packages, p) {
			t.Errorf("packages lack %s: %v", p, sel.Packages)
		}
	}
	target := t.TempDir()
	written, _, err := Apply(target, Fixes(m))
	if err != nil || !contains(written, "etc/modprobe.d/v4l2loopback-exclusive-caps.conf") {
		t.Errorf("apply: %v %v", written, err)
	}
	if contains(written, "etc/modprobe.d/psmouse-synaptics.conf") {
		t.Error("the Synaptics fix must not force intertouch past the kernel's allowlist")
	}
}

func TestFixesVendors(t *testing.T) {
	cases := []struct {
		name  string
		files map[string]string
		want  []string
		file  string
	}{
		{"ROG Flow Z13", map[string]string{
			"proc/cpuinfo":                "vendor_id\t: AuthenticAMD\nmodel\t\t: 112\n",
			"sys/class/dmi/id/sys_vendor": "ASUSTeK COMPUTER INC.\n", "sys/class/dmi/id/product_name": "ROG Flow Z13 GZ302EA\n", "sys/class/dmi/id/product_family": "ROG Flow Z13\n",
		}, []string{"asus-rog", "asus-z13-touchpad"}, "etc/udev/rules.d/99-subarchy-asus-z13-touchpad.rules"},
		{"ExpertBook B9406 on Panther Lake", map[string]string{
			"proc/cpuinfo":                "vendor_id\t: GenuineIntel\nmodel\t\t: 204\n",
			"sys/class/dmi/id/sys_vendor": "ASUSTeK COMPUTER INC.\n", "sys/class/dmi/id/product_name": "ASUS EXPERTBOOK B9406CVA\n",
		}, []string{"intel-fred", "asus-expertbook-b9406", "asus-ptl-backlight"}, "etc/libinput/asus-expertbook-b9406.quirks"},
		{"Dell XPS 13 DX13260 with sidecar amps", map[string]string{
			"proc/cpuinfo":                "vendor_id\t: GenuineIntel\nmodel\t\t: 204\n",
			"sys/class/dmi/id/sys_vendor": "Dell Inc.\n", "sys/class/dmi/id/product_name": "XPS 13 DX13260\n", "sys/class/dmi/id/product_sku": "0E53\n",
		}, []string{"dell-xps13-ptl-speakers", "dell-xps13-sidecar-amps"}, ""},
		{"Yoga Pro 7", map[string]string{
			"proc/cpuinfo":                "vendor_id\t: GenuineIntel\nmodel\t\t: 170\n",
			"sys/class/dmi/id/sys_vendor": "LENOVO\n", "sys/class/dmi/id/product_name": "83JD\n", "sys/class/dmi/id/product_family": "Yoga Pro 7 14IAH10\n",
		}, []string{"lenovo-yoga-pro7-bass"}, "etc/modprobe.d/lenovo-yoga-pro7-bass.conf"},
		{"TUXEDO", map[string]string{
			"proc/cpuinfo":                "vendor_id\t: GenuineIntel\nmodel\t\t: 186\n",
			"sys/class/dmi/id/sys_vendor": "TUXEDO\n", "sys/class/dmi/id/product_name": "TUXEDO InfinityBook Pro 14\n",
		}, []string{"tuxedo-keyboard"}, ""},
	}
	for _, c := range cases {
		t.Run(c.name, func(t *testing.T) {
			m, err := Detect(fixtureRoot(t, c.files))
			if err != nil {
				t.Fatal(err)
			}
			got := fixNames(Fixes(m))
			for _, w := range c.want {
				if !contains(got, w) {
					t.Errorf("fixes lack %s: %v", w, got)
				}
			}
			if c.file != "" {
				target := t.TempDir()
				written, _, err := Apply(target, Fixes(m))
				if err != nil || !contains(written, c.file) {
					t.Errorf("apply: %v %v", written, err)
				}
			}
		})
	}
	// A plain machine gets none of the vendor fixes.
	m, _ := Detect(fixtureRoot(t, map[string]string{"proc/cpuinfo": "vendor_id\t: GenuineIntel\nmodel\t\t: 94\n", "sys/class/dmi/id/sys_vendor": "Acme\n", "sys/class/dmi/id/product_name": "Box\n"}))
	for _, f := range Fixes(m) {
		if strings.HasPrefix(f.Name, "asus-") || strings.HasPrefix(f.Name, "dell-") || strings.HasPrefix(f.Name, "lenovo-") || f.Name == "tuxedo-keyboard" || f.Name == "framework16-qmk" {
			t.Errorf("vendor fix %s on a plain machine", f.Name)
		}
	}
}

// #389: an fnmode set in another modprobe file is the user's choice. modprobe
// reads the files in name order and the last value wins, so hid_apple.conf
// would override one that sorts before it.
func TestFnmodeYieldsToOtherFiles(t *testing.T) {
	m, err := Detect(fixtureRoot(t, map[string]string{"proc/cpuinfo": "vendor_id\t: AuthenticAMD\n"}))
	if err != nil {
		t.Fatal(err)
	}
	if m.Facts.Arch != "x86_64" {
		t.Skip("the fix is for x86_64")
	}
	const ours = "etc/modprobe.d/hid_apple.conf"
	content := Header + " hid-apple-fkeys (ADR 0050)\noptions hid_apple fnmode=2\n"
	tests := []struct {
		name, path, text string
		yields           bool
	}{
		{"media keys first", "etc/modprobe.d/apple.conf", "options hid_apple fnmode=1\n", true},
		{"a later file", "etc/modprobe.d/keyboard.conf", "options hid_apple fnmode=1\n", true},
		{"dash, other option first", "etc/modprobe.d/apple.conf", "  options\thid-apple iso_layout=0 fnmode=0\n", true},
		{"continued line", "etc/modprobe.d/apple.conf", "options hid_apple \\\n  fnmode=1\n", true},
		{"a package's file", "usr/lib/modprobe.d/apple.conf", "options hid_apple fnmode=1\n", true},
		{"a package's file of the same name", "usr/lib/modprobe.d/hid_apple.conf", "options hid_apple fnmode=1\n", true},
		{"comment", "etc/modprobe.d/apple.conf", "# options hid_apple fnmode=1\n", false},
		{"other option", "etc/modprobe.d/apple.conf", "options hid_apple swap_opt_cmd=1\n", false},
		{"other module", "etc/modprobe.d/apple.conf", "options hid_appletb_kbd fnmode=1\n", false},
		{"not a .conf file", "etc/modprobe.d/apple.conf.bak", "options hid_apple fnmode=1\n", false},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			root := fixtureRoot(t, map[string]string{tt.path: tt.text})
			for range 2 {
				written, kept, err := Apply(root, Fixes(m))
				if err != nil {
					t.Fatal(err)
				}
				if contains(kept, tt.path) != tt.yields || (tt.yields && len(written) != 0) {
					t.Errorf("wrote %v, kept %v", written, kept)
				}
				if _, err := os.Stat(filepath.Join(root, ours)); (err != nil) != tt.yields {
					t.Errorf("%s: %v", ours, err)
				}
			}
			if b, _ := os.ReadFile(filepath.Join(root, tt.path)); string(b) != tt.text {
				t.Errorf("%s was changed: %q", tt.path, b)
			}
			// With the other file gone, the default comes back.
			if err := os.Remove(filepath.Join(root, tt.path)); err != nil {
				t.Fatal(err)
			}
			if _, _, err := Apply(root, Fixes(m)); err != nil {
				t.Fatal(err)
			}
			if b, _ := os.ReadFile(filepath.Join(root, ours)); string(b) != content {
				t.Errorf("default not written: %q", b)
			}
		})
	}
	// A file masked by one of the same name in /etc is not read by modprobe.
	root := fixtureRoot(t, map[string]string{
		"etc/modprobe.d/apple.conf":     "# nothing\n",
		"usr/lib/modprobe.d/apple.conf": "options hid_apple fnmode=1\n",
	})
	if written, _, _ := Apply(root, Fixes(m)); !contains(written, ours) {
		t.Errorf("a masked file counted: wrote %v", written)
	}
}

// #388: the DX13260's amplifiers are on SoundWire, so amplifier detection
// (ACPI CSC3551) does not select their firmware; the two fixes do.
func TestFixesDellDX13260(t *testing.T) {
	const speakers, sidecar, firmware = "dell-xps13-ptl-speakers", "dell-xps13-sidecar-amps", "linux-firmware-cirrus"
	tests := []struct {
		name, model, product, sku string
		speakers, sidecar         bool
	}{
		{"Panther Lake", "204", "XPS 13 DX13260", "0E54", true, false},
		{"Wildcat Lake, sidecar SKU", "213", "XPS 13 DX13260", "0E53", false, true},
		{"sidecar SKU in lower case", "213", "XPS 13 DX13260", "0e53", false, true},
		{"Wildcat Lake, another SKU", "213", "XPS 13 DX13260", "0E530", false, false},
		{"another Panther Lake XPS", "204", "XPS 14 DA14260", "0E53", false, false},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			m, err := Detect(fixtureRoot(t, map[string]string{
				"proc/cpuinfo":                "vendor_id\t: GenuineIntel\nmodel\t\t: " + tt.model + "\n",
				"sys/class/dmi/id/sys_vendor": "Dell Inc.\n", "sys/class/dmi/id/product_name": tt.product + "\n", "sys/class/dmi/id/product_sku": tt.sku + "\n",
			}))
			if err != nil {
				t.Fatal(err)
			}
			if m.CirrusAmp {
				t.Fatal("the fixture has no ACPI amplifier")
			}
			got := fixNames(Fixes(m))
			if contains(got, speakers) != tt.speakers || contains(got, sidecar) != tt.sidecar {
				t.Errorf("fixes: %v", got)
			}
			if contains(Select(m).Packages, firmware) != (tt.speakers || tt.sidecar) {
				t.Errorf("packages: %v", Select(m).Packages)
			}
		})
	}
}

// #390: an adapter gets the pointer to the opt-in command and nothing is
// written; without one the fix is not listed.
func TestBluetoothPrivacyIsOnlyOffered(t *testing.T) {
	for _, adapter := range []bool{true, false} {
		files := map[string]string{"proc/cpuinfo": "vendor_id\t: AuthenticAMD\n"}
		if adapter {
			files["sys/class/bluetooth/hci0/uevent"] = "DEVTYPE=host\n"
		}
		m, err := Detect(fixtureRoot(t, files))
		if err != nil {
			t.Fatal(err)
		}
		if got := contains(fixNames(Fixes(m)), "bluetooth-privacy"); got != adapter {
			t.Errorf("adapter %v: bluetooth-privacy listed = %v", adapter, got)
		}
		const path, text = "etc/bluetooth/main.conf", "[General]\n#Privacy = off\n"
		target := fixtureRoot(t, map[string]string{path: text})
		if _, _, err := Apply(target, Fixes(m)); err != nil {
			t.Fatal(err)
		}
		if b, _ := os.ReadFile(filepath.Join(target, path)); string(b) != text {
			t.Errorf("adapter %v: main.conf was changed: %q", adapter, b)
		}
	}
}

// #391: intel-lpmd is selected for exactly the models the packaged daemon
// accepts (id_table in src/lpmd_cpu.c, 0.1.0). It exits on any other.
func TestFixesIntelLPMDModels(t *testing.T) {
	tests := []struct {
		name, vendor, model string
		battery, want       bool
	}{
		{"Alder Lake-S", "GenuineIntel", "151", true, true},
		{"Alder Lake", "GenuineIntel", "154", true, true},
		{"Meteor Lake-H", "GenuineIntel", "170", true, true},
		{"Meteor Lake", "GenuineIntel", "172", true, true},
		{"Raptor Lake", "GenuineIntel", "183", true, true},
		{"Raptor Lake-P", "GenuineIntel", "186", true, true},
		{"Lunar Lake", "GenuineIntel", "189", true, true},
		{"Raptor Lake-S", "GenuineIntel", "191", true, true},
		{"Panther Lake", "GenuineIntel", "204", true, true},
		{"Arrow Lake-U, not in 0.1.0", "GenuineIntel", "181", true, false},
		{"Arrow Lake-H, not in 0.1.0", "GenuineIntel", "197", true, false},
		{"Wildcat Lake, not in 0.1.0", "GenuineIntel", "213", true, false},
		{"Arrow Lake-S, never listed", "GenuineIntel", "198", true, false},
		{"no battery", "GenuineIntel", "172", false, false},
		{"another vendor", "AuthenticAMD", "172", true, false},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			files := map[string]string{"proc/cpuinfo": "vendor_id\t: " + tt.vendor + "\nmodel\t\t: " + tt.model + "\n"}
			if tt.battery {
				files["sys/class/power_supply/BAT0/type"] = "Battery\n"
			}
			m, err := Detect(fixtureRoot(t, files))
			if err != nil {
				t.Fatal(err)
			}
			sel := Select(m)
			if contains(sel.Packages, "intel-lpmd") != tt.want || contains(sel.Services, "intel_lpmd") != tt.want {
				t.Errorf("packages %v, services %v", sel.Packages, sel.Services)
			}
		})
	}
	// Those left out are named in the release notes' table.
	for _, f := range AllFixes() {
		if f.Name != "intel-lpmd" {
			continue
		}
		for _, model := range []string{"181", "197", "213"} {
			if !strings.Contains(f.Note, model) {
				t.Errorf("the note does not record model %s: %q", model, f.Note)
			}
		}
	}
}

// #386: TUXEDO and Slimbook machines get the note and no blacklist. A file
// already there, the user's or an earlier Subarchy's, is not touched.
func TestNoClevoBlacklist(t *testing.T) {
	for _, vendor := range []string{"TUXEDO", "SLIMBOOK", "Acme"} {
		m, err := Detect(fixtureRoot(t, map[string]string{
			"proc/cpuinfo":                "vendor_id\t: GenuineIntel\nmodel\t\t: 186\n",
			"sys/class/dmi/id/sys_vendor": vendor + "\n",
		}))
		if err != nil {
			t.Fatal(err)
		}
		if got := contains(fixNames(Fixes(m)), "tuxedo-keyboard"); got != (vendor != "Acme") {
			t.Errorf("%s: tuxedo-keyboard listed = %v", vendor, got)
		}
		const path = "etc/modprobe.d/blacklist-clevo-xsm-wmi.conf"
		target := t.TempDir()
		if _, _, err := Apply(target, Fixes(m)); err != nil {
			t.Fatal(err)
		}
		if _, err := os.Stat(filepath.Join(target, path)); err == nil {
			t.Errorf("%s: the Clevo WMI blacklist was written", vendor)
		}
		old := Header + " tuxedo-keyboard (ADR 0050)\nblacklist clevo_xsm_wmi\n"
		target = fixtureRoot(t, map[string]string{path: old})
		if _, _, err := Apply(target, Fixes(m)); err != nil {
			t.Fatal(err)
		}
		if b, _ := os.ReadFile(filepath.Join(target, path)); string(b) != old {
			t.Errorf("%s: an existing file was changed: %q", vendor, b)
		}
	}
}

func TestFixesAppleAndSurface(t *testing.T) {
	t2, _ := Detect(fixtureRoot(t, map[string]string{
		"proc/cpuinfo":                "vendor_id\t: GenuineIntel\nmodel\t\t: 158\n",
		"sys/class/dmi/id/sys_vendor": "Apple Inc.\n", "sys/class/dmi/id/product_name": "MacBookPro16,1\n",
		"sys/bus/pci/devices/0000:03:00.0/vendor": "0x106b\n", "sys/bus/pci/devices/0000:03:00.0/device": "0x1801\n", "sys/bus/pci/devices/0000:03:00.0/class": "0x0c0300\n",
	}))
	got := fixNames(Fixes(t2))
	for _, w := range []string{"apple-t2", "apple-brcmfmac-supplicant"} {
		if !contains(got, w) {
			t.Errorf("T2 Mac lacks %s: %v", w, got)
		}
	}
	if contains(got, "apple-spi-keyboard") {
		t.Error("a MacBookPro16,1 has no SPI keyboard")
	}
	target := t.TempDir()
	written, _, _ := Apply(target, Fixes(t2))
	if !contains(written, "etc/limine-entry-tool.d/apple-t2-mac.conf") || !contains(written, "etc/modprobe.d/brcmfmac.conf") {
		t.Errorf("T2 files: %v", written)
	}
	if contains(written, "etc/modules-load.d/apple-t2.conf") || contains(written, "etc/mkinitcpio.conf.d/apple-t2.conf") {
		t.Error("modules of a kernel that is not installed were listed")
	}

	spi, _ := Detect(fixtureRoot(t, map[string]string{
		"proc/cpuinfo":                "vendor_id\t: GenuineIntel\nmodel\t\t: 78\n",
		"sys/class/dmi/id/sys_vendor": "Apple Inc.\n", "sys/class/dmi/id/product_name": "MacBookPro13,2\n",
		"sys/bus/pci/devices/0000:02:00.0/vendor": "0x14e4\n", "sys/bus/pci/devices/0000:02:00.0/device": "0x43ba\n", "sys/bus/pci/devices/0000:02:00.0/class": "0x028000\n",
	}))
	got = fixNames(Fixes(spi))
	for _, w := range []string{"apple-spi-keyboard", "apple-nvme-suspend", "apple-brcmfmac-supplicant"} {
		if !contains(got, w) {
			t.Errorf("2016 MacBook Pro lacks %s: %v", w, got)
		}
	}
	if contains(got, "apple-t2") {
		t.Error("a 2016 MacBook Pro has no T2")
	}
	if !contains(Select(spi).Services, "subarchy-apple-nvme-suspend") {
		t.Errorf("services: %v", Select(spi).Services)
	}

	surface, _ := Detect(fixtureRoot(t, map[string]string{
		"proc/cpuinfo":                "vendor_id\t: GenuineIntel\nmodel\t\t: 126\n",
		"proc/modules":                "pinctrl_icelake 16384 0 - Live 0x0\nsurface_aggregator 40960 1 - Live 0x0\n",
		"sys/class/dmi/id/sys_vendor": "Microsoft Corporation\n", "sys/class/dmi/id/product_name": "Surface Laptop 3\n",
	}))
	got = fixNames(Fixes(surface))
	for _, w := range []string{"surface-firmware", "surface-keyboard"} {
		if !contains(got, w) {
			t.Errorf("Surface lacks %s: %v (surface matcher %v)", w, got, matches(surface, "surface"))
		}
	}
	if !contains(Select(surface).Packages, "linux-firmware-marvell") {
		t.Errorf("Surface packages: %v", Select(surface).Packages)
	}
	target = t.TempDir()
	if _, _, err := Apply(target, Fixes(surface)); err != nil {
		t.Fatal(err)
	}
	if b, _ := os.ReadFile(filepath.Join(target, "etc/mkinitcpio.conf.d/surface-keyboard.conf")); !strings.Contains(string(b), "MODULES+=(pinctrl_icelake surface_aggregator") {
		t.Errorf("the live system's pinctrl module is not in the list:\n%s", b)
	}
}
