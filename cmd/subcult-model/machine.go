package main

import (
	"fmt"
	"os"
	"path/filepath"
	"slices"
	"strconv"
	"strings"
	"syscall"
)

const (
	gib = 1 << 30
	// A machine sold with 16 GB reports less: the firmware and an integrated
	// GPU keep some.
	minRAM  = 14 * gib
	minDisk = 5_000_000_000
	// Less free memory than this at start and the model may swap or fail.
	wantFree = 8 * gib
	// An integrated AMD GPU reports the slice of RAM it was given as its own.
	minVRAM = 3 * gib
)

// machine is what the hardware check reads, below root.
type machine struct {
	root string // "" outside tests
	free func(dir string) (uint64, error)
}

// memory returns a /proc/meminfo field in bytes, 0 when it is missing.
func (m machine) memory(field string) uint64 {
	raw, _ := os.ReadFile(m.root + "/proc/meminfo")
	for line := range strings.Lines(string(raw)) {
		if f := strings.Fields(line); len(f) > 1 && f[0] == field+":" {
			kib, _ := strconv.ParseUint(f[1], 10, 64)
			return kib << 10
		}
	}
	return 0
}

func (m machine) avx2() bool {
	raw, _ := os.ReadFile(m.root + "/proc/cpuinfo")
	for line := range strings.Lines(string(raw)) {
		if name, flags, _ := strings.Cut(line, ":"); strings.TrimSpace(name) == "flags" {
			return slices.Contains(strings.Fields(flags), "avx2")
		}
	}
	return false
}

// gpu names a graphics card with memory of its own, and reports whether
// there is an integrated GPU (ADR 0072 has the measurements of both).
func (m machine) gpu() (card string, integrated bool) {
	vendors, _ := filepath.Glob(m.root + "/sys/bus/pci/devices/*/vendor")
	for _, path := range vendors {
		dir := filepath.Dir(path)
		read := func(name string) string {
			raw, _ := os.ReadFile(filepath.Join(dir, name))
			return strings.TrimSpace(string(raw))
		}
		if !strings.HasPrefix(read("class"), "0x03") {
			continue
		}
		switch read("vendor") {
		case "0x10de":
			// nouveau's driver is not what was measured.
			if driver, _ := os.Readlink(filepath.Join(dir, "driver")); filepath.Base(driver) == "nvidia" {
				card = "NVIDIA"
			}
		case "0x1002":
			if n, _ := strconv.ParseUint(read("mem_info_vram_total"), 10, 64); n >= minVRAM {
				card = "AMD"
			} else {
				integrated = true
			}
		case "0x8086":
			integrated = true
		}
	}
	return card, integrated
}

// problems lists why a model should not be installed here (ADR 0072).
func (m machine) problems(modelDir string) []string {
	var out []string
	if !m.avx2() {
		out = append(out, "the CPU has no AVX2; a first answer would take minutes")
	}
	if ram := m.memory("MemTotal"); ram < minRAM {
		out = append(out, fmt.Sprintf("it needs 16 GB of memory; this machine has %s", size(ram)))
	}
	// The folder may not exist yet, so ask about the nearest one that does.
	dir := modelDir
	for {
		if _, err := os.Stat(dir); err == nil || dir == "/" || dir == "." {
			break
		}
		dir = filepath.Dir(dir)
	}
	if free, err := m.free(dir); err != nil {
		out = append(out, fmt.Sprintf("cannot read the free space for %s: %v", modelDir, err))
	} else if free < minDisk {
		out = append(out, fmt.Sprintf("it needs %s free for %s; there are %s", size(minDisk), modelDir, size(free)))
	}
	return out
}

func diskFree(dir string) (uint64, error) {
	var st syscall.Statfs_t
	if err := syscall.Statfs(dir, &st); err != nil {
		return 0, err
	}
	return st.Bavail * uint64(st.Bsize), nil
}

// used adds up the files below dir; what cannot be read counts as nothing.
func used(dir string) (total uint64) {
	_ = filepath.Walk(dir, func(_ string, info os.FileInfo, err error) error {
		if err == nil && info.Mode().IsRegular() {
			total += uint64(info.Size())
		}
		return nil
	})
	return total
}

func size(n uint64) string {
	if n < 1e9 {
		return fmt.Sprintf("%d MB", (n+5e5)/1e6)
	}
	return fmt.Sprintf("%.1f GB", float64(n)/1e9)
}
