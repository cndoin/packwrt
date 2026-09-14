# OpenWrt Package Troubleshooting

Ordered by how often each failure actually occurs. Read the *cause* column, not just the fix — several
of these are symptoms of the same three root problems (TAB indentation, missing dependency declaration,
architecture/version mismatch).

## Build-time failures

| Symptom | Cause | Fix |
| --- | --- | --- |
| `Makefile:NN: *** missing separator. Stop.` | Recipe line indented with spaces instead of a TAB. | `grep -nP '^ +\S' Makefile`; re-indent with real tabs. Configure your editor to insert tabs in Makefiles. |
| `WARNING: PKG_HASH is not set` / `Hash mismatch` | New package without `PKG_HASH`, or the tarball changed / upstream re-rolled the release. | Compute `sha256sum` of the downloaded file (`make package/<n>/download V=s` puts it in `dl/`) and paste it. |
| `ERROR: No download URL for <pkg>` | `PKG_SOURCE` set but `PKG_SOURCE_URL` missing/invalid, or you forgot `include $(INCLUDE_DIR)/package.mk`. | Add `PKG_SOURCE_URL`; verify the `include` order: `rules.mk` first, then variable definitions, then `package.mk`. |
| `Package <x> is missing dependencies for the following libraries: libfoo.so.1` | The shared library is linked but not declared as a runtime dependency. | Add `+libfoo` to `DEPENDS`, or make the package depend on the provider that ships `libfoo.so.1`. |
| `Package <x> is missing dependencies for the following libraries:` for something you *do* depend on | The library comes from a package whose name differs from the library name. | Find the provider: `grep -rl 'libfoo.so' */Makefile` in the feed, or `opkg -A whatprovides libfoo`. Declare the package, not the soname. |
| `Package/<x>/install` seems ignored / files missing from the artifact | The macro block is defined **after** `$(eval $(call BuildPackage,x))`, or the name inside does not match the `BuildPackage` argument exactly. | All `define Package/<x>/...` blocks must appear before the terminator, with the exact same `<x>`. |
| `undefined reference to ...` at link time | Missing library in `Build/Compile`, or the dependency uses a `-dev` staging package you forgot. | Pass `-lfoo` in the link command and ensure the provider is in `PKG_BUILD_DEPENDS` (build-time) in addition to `DEPENDS` (runtime). |
| Kernel module fails with `Kernel configuration is invalid` / `CONFIG_KERNEL_*` mismatch | Kernel modules cannot be built by the standalone SDK. | Use a full buildroot (`include $(INCLUDE_DIR)/kernel.mk`, `PKG_KMOD`-style package) with the same kernel version as the target. |
| `configure: error: cannot run C compiled programs` | Using the host compiler instead of `$(TARGET_CC)`, or passing cross-compile flags that do not apply. | Delete `conftest` artefacts in `PKG_BUILD_DIR`, ensure `--target/--host` are set by `Build/Configure/Default`, and do not override `CC`/`CFLAGS` with host values. |
| Build succeeds but artifact is in the wrong arch dir | `PKGARCH:=all` missing on an architecture-independent package. | Add `PKGARCH:=all` inside the `Package/<x>` block (LuCI apps get it from `luci.mk`). |
| `Package <x> is not supported on this target` | A `DEPENDS` uses `@TARGET_<arch>` that the selected target does not satisfy. | Remove/adjust the target restriction, or build for a matching target. |
| `make` rebuilds the whole toolchain every time | Using the buildroot without selecting anything (`CONFIG_ALL`), or no `defconfig`. | `make defconfig` after `menuconfig`; select only what you need; use the SDK instead of buildroot for single packages. |

## Packaging and artifact problems

| Symptom | Cause | Fix |
| --- | --- | --- |
| Artifact not produced although the build said "success" | The package compiled but was not packaged because `BuildPackage` was never evaluated. | Ensure the file ends with `$(eval $(call BuildPackage,<name>))` (LuCI: `include ../../luci.mk` does it). |
| `PKG_NAME` mismatch between Makefile and feed index | Underscore in `PKG_NAME` confuses the name/version/arch split. | Remove underscores; use `-`. |
| `opkg install` works, `apk add` fails with `UNTRUSTED signature` | `apk` verifies signatures; self-built packages are unsigned. | `apk add --allow-untrusted ./x.apk` (or sign the feed with `PRIVATE_KEY`/`KEY_BUILD` in CI). |
| `.ipk` will not install on a 25.12 device (or vice versa) | Wrong package format for that release. | Rebuild for the right release: 24.10 → `.ipk`, 25.12+ → `.apk`. |
| `Exec format error` when running an installed binary | Architecture mismatch (built for the wrong arch/subtarget). | Check `opkg print-architecture` / `apk --print-arch` on the device and rebuild with the matching SDK tag. |
| `satisfy_dependencies_for: cannot satisfy the following dependencies` | A runtime dep is missing from the device's feeds, or the dep name changed between opkg and apk. | Verify the dependency exists for that release; a few package names changed in the opkg→apk migration. Install the dep explicitly to see the real error. |
| `Collected errors: * opkg_install_cmd: Cannot install package` | Usually an unsigned/again-mismatched arch, or a conflicting `PROVIDES`. | Read the lines above the error; check `CONFLICTS`/`PROVIDES`. |
| Installed files vanish after reboot | Files were written outside `/etc/config`, `/etc/uci-defaults` or a declared `conffiles` path. | Ship persistent files inside the package payload; use `uci-defaults` for first-boot seeding and `conffiles` for user-editable config. |
| Configuration lost on upgrade | `/etc/config/<name>` not listed in `Package/<x>/conffiles`. | Add a `conffiles` block. |
| `Installed-Size` absurdly large | Debug symbols not stripped. | Do not override `TARGET_CFLAGS`; keep `-g` out of release builds; check with `scripts/inspect_artifact.py`. |

## LuCI-specific problems

| Symptom | Cause | Fix |
| --- | --- | --- |
| UI shows **"Access denied"** | Missing/incorrect `acl.d` entry for the ubus object, UCI file or path being used. | Add the object+methods to `read.ubus` (and `write.ubus` if modifying), the config name to `read.uci`/`write.uci`. Then `/etc/init.d/rpcd reload`. Check `logread -f` for the exact denial. |
| Menu entry missing entirely | `menu.d` JSON invalid, written to the wrong path, or `depends.acl` does not match an existing ACL group. | Validate JSON; confirm `root/usr/share/luci/menu.d/<name>.json` lands in the artifact; make `depends.acl` equal the top-level key in the ACL file. |
| Page loads but is blank | `action.path` points to a view file that does not exist at `htdocs/luci-static/resources/view/<path>.js`. | Path in `menu.d` is relative to `view/` and has no `.js` suffix. A stray `.js` or an extra directory level breaks the module loader. |
| `Failed to load resource ... 404` in the browser console | View file not installed, or edited on a host path that never got copied. | `scp htdocs/* root@<ip>:/www/` then hard-reload (Ctrl-Shift-R). |
| `ReferenceError: L is not defined` / `form is not defined` | Missing `'require'` declarations at the top of the module. | `'require view'; 'require form'; 'require uci'; 'require rpc';` before use. |
| `TypeError: Cannot read properties of undefined` in `render()` | `load()` did not return a Promise, or the value index is off. | `load()` must return a Promise (or `Promise.all([...])`); results arrive as the `data` array argument. |
| Changes appear only after restarting rpcd | rpcd caches. | `luci.mk`'s `postinst` reloads it on install; during manual development run `/etc/init.d/rpcd reload`. |
| App works on the device but not after install | File installed with wrong permissions (views must be world-readable, rpcd scripts 0755). | `$(INSTALL_DATA)` for JS, `$(INSTALL_BIN)` for `root/` executables. |
| Translation strings not translated | `.po` file not in `po/<lang>/`, or the string is not wrapped in `_()`. | Run the i18n scan and confirm a `luci-i18n-<app>-<lang>` package is produced. |

## Service / runtime problems

| Symptom | Cause | Fix |
| --- | --- | --- |
| `/etc/init.d/myservice: not found` after install | Init script installed without the executable bit, or missing the `#!/bin/sh /etc/rc.common` shebang. | `$(INSTALL_BIN)` (0755) and keep the rc.common shebang on line 1. |
| Service starts but is not enabled at boot | Only `start` was called; `enable` was never run. | Run `/etc/init.d/myservice enable`, or do it in `Package/<x>/postinst` guarded by `[ -n "$${IPKG_INSTROOT}" ]`. |
| Service starts then dies silently | No `stdout`/`stderr` redirection to logd. | `procd_set_param stdout 1` and `procd_set_param stderr 1`, then `logread -f`. |
| Config changes do not restart the daemon | `procd_set_param file /etc/config/<name>` missing. | Add it; then `/etc/init.d/<name> reload` reacts to UCI changes. |
| `uci: Entry not found` on first boot | `uci-defaults` script never ran or failed. | Check it is installed under `/etc/uci-defaults/` and executable; it runs once, so re-running requires deleting the marker or invoking it manually. |
| Package installs but `/etc/config/<name>` is absent | Config shipped under `files/` but not copied in `Package/<x>/install`. | Either install it explicitly with `$(INSTALL_CONF)` or mirror it under `<pkg>/root/etc/config/<name>`. |

## Process / workflow traps

- **Not running with `V=s`.** Verbose output is the difference between a 2-minute fix and an hour of guessing.
- **Testing by copying files instead of installing the artifact.** The real acceptance criterion is
  "package manager installs it, then the feature works". Files copied by hand hide missing
  `conffiles`, wrong permissions and missing dependencies.
- **Rebuilding the whole buildroot for a one-line change.** Use `make package/<n>/{clean,compile}`; the
  SDK makes this seconds instead of minutes.
- **Assuming a `.ipk` from a random router works on another router.** Subtarget matters, not just CPU.
- **Deleting `build_dir/.../...` by hand to force a rebuild.** Use `make package/<n>/clean`.
- **Forgetting `PKG_RELEASE` bumps.** Feed clients compare `VERSION-rRELEASE`; without a bump an update
  never appears to exist.
