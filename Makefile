# Subarchy build and checks. `make verify` is what CI runs.
GO ?= go
BUILD := build
VERSION ?= 0.0.0
LDFLAGS := -X git.subcult.tv/subculture-collective/subarchy/internal/dispatch.Version=$(VERSION)
# Vendored upstream scripts in packaging/aur/<name>/ are not ours to lint;
# packaging/aur/build.sh is.
SHELL_SCRIPTS := $(shell git ls-files '*.sh' 'bin/subcult-*' 2>/dev/null | grep -vE '^packaging/aur/[^/]+/|^bin/subcult-screensaver-render$$')
QT6BIN ?= /usr/lib/qt6/bin
QT6QML ?= /usr/lib/qt6/qml
.DEFAULT_GOAL := verify

.PHONY: verify fmt-check vet test build smoke shellcheck docs-check package iso iso-test install-test install-test-offline install-test-online install-test-net hypr-check shell-test shell-lint shell-index-check shell-native-test manual-check site-commands site-keys hw-fix-table

# Quickshell shell (shell and look design). Pure JavaScript models are tested
# with Qt 6's qmltestrunner; QML files are linted. Needs qt6-declarative and,
# for the shell's imports, quickshell; the CI shell job installs both.
shell-test:
	@mkdir -p $(BUILD)
	@for d in shell/tests shell/widgets/*/tests lock/tests; do \
	  [ -d "$$d" ] || continue; \
	  echo "shell-test: $$d"; \
	  $(QT6BIN)/qmltestrunner -platform offscreen -input "$$d" >$(BUILD)/shell-test.log 2>&1 || { cat $(BUILD)/shell-test.log; exit 1; }; \
	  grep -E '^Totals' $(BUILD)/shell-test.log; \
	done

# Panels, the greeter and the lock drawn by Quickshell itself, offscreen,
# with screenshots under build/*-preview/. Needs quickshell, qt6-declarative,
# librsvg, imagemagick and python; CI runs it in the Arch shell job.
shell-native-test:
	python3 -m unittest discover -s tools/lock -p 'test_*.py' -v
	tools/test/lock-pam-test.sh
	tools/test/dell-power-refresh.sh
	tools/test/lock-focus-test.sh
	python3 -m unittest discover -s tools/bluetooth -p 'test_*.py' -v
	tools/test/bluetooth-panel-test.sh $(BUILD)/bluetooth-preview
	tools/test/ht3-panel-test.sh $(BUILD)/ht3-preview
	tools/test/battery-panel-test.sh $(BUILD)/battery-preview
	tools/test/display-panel-test.sh $(BUILD)/display-preview
	tools/test/camera-panel-test.sh $(BUILD)/camera-preview
	@for scale in 1 1.6 2; do \
	  echo "greeter-test: scale $$scale"; \
	  QT_SCALE_FACTOR="$$scale" tools/test/greeter-test.sh "$(BUILD)/greeter-preview/scale-$$scale" || exit 1; \
	done

# The widget index is generated and committed; this fails when it is stale.
shell-index-check:
	@[ "$$(sha256sum < lock/AsciiClock.js)" = "$$(sha256sum < default/sddm/theme/AsciiClock.js)" ] || { echo 'login/lock ASCII clocks differ'; exit 1; }
	@for f in MotionModel.js WatchedFile.qml; do \
	  [ "$$(sha256sum < shell/Commons/$$f)" = "$$(sha256sum < lock/$$f)" ] || { echo "lock/$$f differs from shell/Commons/$$f"; exit 1; }; done
	@[ "$$(sha256sum < shell/Commons/ThemeModel.js)" = "$$(sha256sum < lock/ThemeModel.js)" ] || { echo "lock/ThemeModel.js differs from shell/Commons/ThemeModel.js; copy it"; exit 1; }
	python3 tools/shell/test_gen_index.py
	python3 tools/shell/test_frame_probe.py
	python3 tools/shell/gen-index.py --check

# Quickshell maps the shell folder to the module prefix qs (import qs.Commons),
# so the linter gets a qs -> shell link on its import path. Quickshell 0.3.2's
# Quickshell.Hyprland has no types of its own: its qmldir only imports the
# _Ipc, _FocusGrab, _GlobalShortcuts and _SurfaceExtensions submodules, and
# qmllint from Qt 6.12.1 (2026-11-28) fails to import such a module. The
# _GlobalShortcuts qmldir also lacks `depends Quickshell`, so GlobalShortcut's
# base type did not resolve. The linter reads a copy of Quickshell.Hyprland
# that carries the submodules' types itself and depends on Quickshell, placed
# ahead of the system modules ($(QT6QML)).
shell-lint:
	@mkdir -p $(BUILD)/qml && ln -sfn ../../shell $(BUILD)/qml/qs
	@hy=$(BUILD)/qml/Quickshell/Hyprland; src=$(QT6QML)/Quickshell/Hyprland; \
	  if [ -f "$$src/qmldir" ]; then mkdir -p "$$hy" && cp "$$src"/*.qmltypes "$$src"/_*/*.qmltypes "$$hy"/ && \
	  { echo 'module Quickshell.Hyprland'; for f in "$$src"/*.qmltypes "$$src"/_*/*.qmltypes; do echo "typeinfo $${f##*/}"; done; \
	    echo 'depends Quickshell'; echo 'depends QtQuick'; } >"$$hy/qmldir"; fi
	@files=$$(git ls-files 'shell/*.qml' 'lock/*.qml' | sed 's|^|$(CURDIR)/|'); [ -z "$$files" ] || $(QT6BIN)/qmllint --bare --max-warnings 0 -I $(CURDIR)/$(BUILD)/qml -I $(QT6QML) $$files

verify: fmt-check vet test build smoke shellcheck docs-check hypr-check shell-index-check manual-check

fmt-check:
	@out=$$(gofmt -l $$(git ls-files '*.go')); if [ -n "$$out" ]; then echo "gofmt needed:"; echo "$$out"; exit 1; fi

vet:
	$(GO) vet ./...

test:
	$(GO) test -race -count=1 ./...

build:
	mkdir -p $(BUILD)
	CGO_ENABLED=0 $(GO) build -trimpath -ldflags '$(LDFLAGS)' -o $(BUILD)/ ./cmd/...

smoke: build
	tools/test/dispatcher-smoke.sh $(BUILD)/subcult
	tools/test/core-version-test.sh
	tools/test/prepare-release-test.sh
	tools/test/power-auto-test.sh
	tools/test/secureboot-test.sh
	tools/test/migration-luks-tries-test.sh
	tools/test/system-session-test.sh $(BUILD)/subcult
	tools/test/dell-power-test.sh
	tools/test/migration-faillock-test.sh
	tools/test/fingerprint-setup-test.sh
	tools/test/displaylink-setup-test.sh
	tools/test/bluetooth-privacy-test.sh
	tools/test/toolchain-setup-test.sh
	tools/test/migration-taildrop-test.sh
	tools/test/migration-linecast-test.sh
	tools/test/migration-hostname-test.sh
	tools/test/migration-tools-test.sh
	tools/test/migration-printing-test.sh
	tools/test/migration-multilib-test.sh
	tools/test/migration-clevo-wmi-test.sh
	tools/test/migration-dell-dx13260-test.sh
	tools/test/migration-fnmode-test.sh
	tools/test/tailscale-helper-test.sh
	tools/test/taildrop-test.sh
	tools/test/package-databases-test.sh
	tools/test/capture-test.sh
	tools/test/dictation-test.sh
	tools/test/docker-tui-test.sh
	tools/test/installer-check-test.sh
	tools/test/gpu-test.sh
	tools/test/nvidia-license-test.sh
	tools/test/package-license-test.sh
	tools/test/cursor-test.sh $(BUILD)/subcult-cursor
	tools/test/fontconfig-test.sh
	tools/test/hypr-theme-test.sh
	tools/test/hypr-motion-test.sh
	tools/test/hypr-gesture-test.sh
	tools/test/keymap-test.sh
	tools/test/nvim-theme-test.sh
	tools/test/shell-rc-test.sh

shellcheck:
	@if [ -n "$(SHELL_SCRIPTS)" ]; then shellcheck -x $(SHELL_SCRIPTS); fi

# The manual's list of keys, from the bindings themselves (needs lua).
site-keys:
	SUBCULT_PATH=$(CURDIR) lua tools/hypr/keymap.lua >tools/site/keys.json.new && mv tools/site/keys.json.new tools/site/keys.json
	python3 tools/site/build.py

# The manual's command tables against every command's metadata (#277).
manual-check: build
	PATH="$(abspath $(BUILD)):$(CURDIR)/bin:$$PATH" $(BUILD)/subcult commands --json | python3 tools/site/build.py --check-commands -

# Refresh the command list on the docs' commands page, and the agent skill,
# from the built commands.
site-commands: build
	PATH="$(abspath $(BUILD)):$(CURDIR)/bin:$$PATH" $(BUILD)/subcult commands --json | python3 tools/site/build.py --commands -
	python3 tools/site/build.py
	python3 tools/agent/skill.py

hw-fix-table:
	python3 tools/test/hw-fix-table-test.py --write

docs-check:
	python3 tools/obsidian/check-vault.py
	python3 tools/test/hw-fix-table-test.py
	python3 tools/test/go-app-notices-test.py
	python3 tools/test/notice-matrix-test.py
	python3 tools/test/origin-headers-test.py
	python3 tools/test/release-key-test.py
	python3 tools/test/test_package_publish.py
	python3 tools/test/test_promote_stable.py
	python3 tools/test/test_outdated_pins.py
	python3 tools/test/test_security_advisories.py
	python3 tools/test/test_iso_package_pins.py
	python3 tools/test/test_iso_manifest.py
	python3 tools/test/test_iso_compare.py
	python3 tools/test/test_kernel_release.py
	python3 tools/test/test_ci_workflows.py
	python3 tools/test/test_install_checks.py
	python3 tools/test/test_measure.py
	python3 tools/portal/test_file_chooser.py
	python3 tools/test/palette-test.py
	python3 tools/test/apps-preinstalled-test.py
	$(GO) test -count=1 -run Mimeapps ./internal/apps
	python3 tools/ci/check-package-coverage.py
	python3 tools/test/test_package_coverage.py
	python3 tools/theme/gen-palette.py --check
	python3 tools/site/build.py --check
	python3 tools/agent/skill.py --check
	python3 tools/test/agent-skill-test.py
	python3 tools/test/site-check.py
	python3 tools/test/site-offline-test.py
	python3 -m py_compile tools/inventory/collect.py tools/obsidian/check-vault.py tools/obsidian/install-plugins.py tools/iso/boot-test.py tools/iso/compare.py tools/iso/install-test.py tools/iso/manifest.py tools/iso/measure.py tools/iso/vmlib.py tools/test/test_kernel_release.py tools/test/release-key-test.py tools/test/palette-test.py tools/test/test_install_checks.py tools/ci/report-outdated-pins.py tools/theme/gen-palette.py tools/portal/file-chooser.py tools/test/apps-preinstalled-test.py tools/test/site-check.py tools/site/build.py tools/agent/skill.py

# Checks the Hyprland Lua defaults where Hyprland is installed; CI runs it in
# the Arch package job.
hypr-check:
	@if command -v Hyprland >/dev/null; then \
	  for c in default/hypr/user-hyprland.lua default/sddm/hyprland.lua; do \
	    SUBCULT_PATH=$(CURDIR) Hyprland --verify-config -c $$c 2>&1 | grep -qx 'config ok' || { echo "hypr-check: $$c"; exit 1; }; \
	  done; echo "hypr-check: ok"; \
	else echo "hypr-check: Hyprland not installed, skipped"; fi

# Builds the subarchy pacman package and checks its contents (Arch only).
package:
	tools/test/package-test.sh

# Live ISO: needs archiso and sudo (see iso/README.md). Builds the full and
# the network-install image; ISO_EDITIONS=net builds one.
ISO_EDITIONS ?= full net
iso:
	SUBARCHY_ISO_EDITIONS="$(ISO_EDITIONS)" tools/iso/build.sh

# The newest image of one edition (full or net).
ISO_EDITION ?= full
newest_iso = $$(ls -t $(BUILD)/iso/subarchy-$(1)-*.iso | head -1)

# Boots the newest ISO in QEMU and checks it over the serial console.
iso-test:
	python3 tools/iso/boot-test.py "$(call newest_iso,$(ISO_EDITION))"

# Installs from the newest ISO into a VM disk, then boots and checks it.
install-test:
	python3 tools/iso/install-test.py "$(call newest_iso,$(ISO_EDITION))"

# The same through the image's own setup with the guest's network off: the
# install must come from the repository on the image alone (ADR 0049).
install-test-offline:
	python3 tools/iso/install-test.py --guided --offline "$(call newest_iso,full)"

# The full image's own setup with a network (#337): Arch's packages must come
# from the archive at the snapshot date, not the image's repository.
install-test-online:
	python3 tools/iso/install-test.py --guided "$(call newest_iso,full)"

# The network-install image's own setup, online (#329).
install-test-net:
	python3 tools/iso/install-test.py --guided --net "$(call newest_iso,net)"
