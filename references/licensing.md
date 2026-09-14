# Licensing and Compliance for OpenWrt Packages

OpenWrt is distributed under the GNU GPL and the project is a member of Software Freedom Conservancy,
which actively pursues GPL violations. Getting license metadata right is therefore a hard requirement,
not documentation polish.

## Licence of the platform itself

| Component | Licence | Notes |
| --- | --- | --- |
| OpenWrt buildroot / core (`openwrt/openwrt`) | `GPL-2.0-only` | Per-file exceptions are listed in `LICENSES/`; most kernel/uboot code is GPL-2.0. |
| LuCI tree (`openwrt/luci`) | `Apache-2.0` | The examples ship `GPL-2.0`; `luci.mk` itself is Apache-2.0. |
| `openwrt/packages` feed | per-package | Every Makefile must declare `PKG_LICENSE`. |
| `openwrt/routing`, `openwrt/video` feeds | per-package | Same rule. |
| Kernel, busybox, dropbear, dnsmasq, hostapd… | `GPL-2.0`, `MIT`, `BSD-3-Clause`… | Verify upstream, do not assume. |

A package's own licence is whatever its **upstream** says. The packaging you write (the Makefile) is
your own work and can be licensed separately, but the *distributed binary* is governed by upstream terms.

## What every package Makefile must declare

```makefile
PKG_LICENSE:=GPL-2.0-only
PKG_LICENSE_FILES:=COPYING
PKG_MAINTAINER:=Your Name <you@example.com>
```

- `PKG_LICENSE` — one or more **SPDX identifiers**, space separated. Examples:
  `GPL-2.0-only`, `GPL-2.0-or-later`, `LGPL-2.1-or-later`, `MIT`, `BSD-3-Clause`, `Apache-2.0`,
  `ISC`, `BSD-2-Clause`, `MPL-2.0`, `Zlib`, `OpenSSL`, `Unlicense`, `CC0-1.0`.
  Multiple: `PKG_LICENSE:=GPL-2.0-only BSD-3-Clause`.
- `PKG_LICENSE_FILES` — path(s) to the licence file inside the unpacked source, e.g. `COPYING`,
  `LICENSE`, `COPYING;LICENSE.md`.
- `PKG_MAINTAINER` — required by the feed CI; format `Name <email>`.

Legacy `PKG_LICENSE:=GPL-2.0+` still appears in old packages; prefer the modern
`-only` / `-or-later` suffixes for new work. `GPL-2.0` alone is ambiguous — the SPDX-valid spellings are
`GPL-2.0-only` and `GPL-2.0-or-later`.

## SPDX identifiers worth keeping at hand

| Identifier | Meaning |
| --- | --- |
| `MIT` | MIT |
| `ISC` | ISC (functionally MIT-equivalent) |
| `BSD-2-Clause` / `BSD-3-Clause` | Simplified / New BSD |
| `Apache-2.0` | Apache 2.0 — includes a patent grant, **incompatible with GPL-2.0-only** |
| `GPL-2.0-only` / `GPL-2.0-or-later` | GNU GPL v2 |
| `GPL-3.0-only` / `GPL-3.0-or-later` | GNU GPL v3 |
| `LGPL-2.1-only` / `LGPL-2.1-or-later` | GNU LGPL v2.1 |
| `MPL-2.0` | Mozilla Public License 2.0 |
| `Zlib`, `X11`, `OpenSSL`, `curl`, `Unlicense`, `CC0-1.0`, `PD` | permissive / public domain |

Full list: <https://spdx.org/licenses/>. Verify with upstream, never guess.

## Compliance audit checklist

Run this before publishing an artifact or a feed entry.

1. **Identify** — locate the upstream `LICENSE`/`COPYING`/`LICENSE.txt` in the unpacked source. If the
   source has no licence file, treat it as "all rights reserved" and stop: do not distribute a build.
2. **Classify** — record the exact SPDX ID(s). Note if it is `-only` vs `-or-later`.
3. **Declare** — set `PKG_LICENSE` and `PKG_LICENSE_FILES` to match what you found.
4. **Check compatibility** with the rest of the image:
   - Anything linking against GPL-2.0-**only** code must itself be GPL-2.0-only compatible.
   - `Apache-2.0` is **not** compatible with `GPL-2.0-only` (it is with `GPL-3.0`). An Apache-2.0
     library linked into a GPL-2.0-only binary is a licence conflict.
   - `OpenSSL` (pre-3.0) is incompatible with GPL unless the OpenSSL exception is used; OpenSSL 3.x is
     Apache-2.0 and carries the same caveat against GPL-2.0-only.
   - LGPL libraries are fine to link, but the user must be able to relink — do not static-link an LGPL
     library into a GPL binary without shipping objects.
5. **Bundled non-free blobs** — firmware binaries, WiFi calibration data, and vendor SDK drops often
   have restrictive redistribution terms. Check whether the blob may be redistributed at all; many
   OpenWrt packages deliberately keep blobs in separate packages for this reason.
6. **Source availability** — GPL/LGPL obligations require offering the corresponding source to anyone
   who receives the binary. Windows of `PKG_SOURCE_URL` must remain live, or ship a mirror
   (`PKG_MIRROR_HASH` is what makes the OpenWrt mirror work).
7. **Notices** — do not strip upstream copyright headers or `LICENSE` files from the payload.
   Keep the `SPDX-License-Identifier` header at the top of files you author.
8. **Versioned licences** — if upstream changed licence between versions (common for e.g. `-pre`
   suffixes), pin the version you audited and record it.

## Per-file headers for code you write

```c
/* SPDX-License-Identifier: GPL-2.0-only */
/* Copyright (C) 2026 Your Name <you@example.com> */
```

```makefile
# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2026 Your Name <you@example.com>
```

```js
/* SPDX-License-Identifier: Apache-2.0 */
```

## Redistribution traps specific to routers

- Many vendor firmware blobs (`/lib/firmware/*`, WiFi calibration) are **not** freely redistributable.
  Keep them in dedicated `*-firmware-*` packages so a user can omit them.
- GPL compliance is enforced by the copyright holder, not by OpenWrt. If you redistribute a firmware
  image with GPL code, you owe the source on request — including your local patches
  (`patches/*.patch` are part of your build; keep them in the same repository you publish).
- Patching a GPL package while removing its licence headers is a violation even though the code still
  compiles. `patches/` should never delete `COPYING`/licence text.
- If you fork a package (e.g. `mytool` from `tool`) the original licence continues to apply to the
  inherited code; add your own copyright line beside the upstream one rather than replacing it.
