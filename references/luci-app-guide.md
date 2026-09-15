# LuCI Application Guide

LuCI applications are ordinary OpenWrt packages whose payload is web UI: JavaScript views, JSON menu
and ACL declarations, optionally a ucode RPC backend, translations and UCI defaults. Verified against
`openwrt/luci` (`luci.mk`, `applications/luci-app-example`).

## Directory layout

```
applications/luci-app-example/
├── Makefile                             # required
├── README.md
├── htdocs/luci-static/resources/view/example/   # JS views → /www/luci-static/resources/view/example/
│   ├── form.js                          # UCI-backed config form
│   ├── htmlview.js                      # read-only DOM view
│   └── rpc.js                           # view driving ubus RPC
├── po/templates/example.pot             # i18n source strings
├── root/
│   ├── etc/uci-defaults/80_example      # run-once config seeding
│   └── usr/share/luci/menu.d/luci-app-example.json
│   └── usr/share/rpcd/acl.d/luci-app-example.json
│   └── usr/share/rpcd/ucode/example.uc  # (or usr/libexec/rpcd/luci.example)
└── luasrc/                              # legacy Lua CBI models — avoid for new apps
```

The directory name decides `PKG_NAME` (via `luci.mk`): a folder named `luci-app-example` becomes
package `luci-app-example`, and the *basename* used in view paths is `example`.

## Makefile

```makefile
# SPDX-License-Identifier: GPL-2.0-only
include $(TOPDIR)/rules.mk

LUCI_TITLE:=LuCI support for MyApp
LUCI_DEPENDS:=+luci-base +mytool
LUCI_PKGARCH:=all

PKG_LICENSE:=GPL-2.0
PKG_MAINTAINER:=Your Name <you@example.com>

include ../../luci.mk
# BuildPackage is invoked by luci.mk — do NOT add $(eval $(call BuildPackage,…)) yourself.
```

`luci.mk` derives `PKG_NAME` from the directory, defaults `PKG_RELEASE:=1`, and auto-detects which of
`luasrc/ ucode/ htdocs/ root/ src/` exist to build `Build/Prepare`, `Build/Compile` and
`Package/*/install`. Useful variables:

| Variable | Meaning |
| --- | --- |
| `LUCI_TITLE` | Human-readable title in menuconfig. |
| `LUCI_DEPENDS` | Runtime deps (`+luci-base` is almost always required). |
| `LUCI_PKGARCH` | `all` for pure-JS apps (default when there is no `src/Makefile`). |
| `LUCI_DESCRIPTION` | Optional longer description block. |
| `LUCI_URL`, `LUCI_MAINTAINER` | Override the defaults. |
| `LUCI_EXTRA_DEPENDS` | Versioned extra deps (e.g. a `ucode` floor for precompiled templates). |
| `LUCI_DEFAULT` | `y` to preselect in menuconfig. |
| `PKG_LICENSE` / `PKG_MAINTAINER` | Still required — `luci.mk` does not set them. |

`luci.mk` also adds a `postinst` that clears `/tmp/luci-indexcache.*`, wipes
`/tmp/luci-modulecache/` and reloads rpcd — that is why a freshly installed app appears without a
manual restart. It builds a `luci-i18n-<app>-<lang>` package per `po/<lang>/` directory automatically.

## `menu.d` — registering the page

`root/usr/share/luci/menu.d/luci-app-example.json`:

```json
{
	"admin/services/example": {
		"title": "Example",
		"order": 30,
		"action": {
			"type": "view",
			"path": "example/form"
		},
		"depends": {
			"acl": [ "luci-app-example" ],
			"uci": { "example": true }
		}
	}
}
```

| `action.type` | Behaviour |
| --- | --- |
| `view` | Loads `htdocs/luci-static/resources/view/<path>.js` (no `.js` in `path`). |
| `call` | Invokes an ubus/RPC method directly (e.g. a log-out or reboot action). |
| `firstchild` | Renders the first visible child entry (used for menu grouping). |
| `alias` | Points at another menu path. |
| `cbi` | Loads a legacy Lua CBI model — deprecated, avoid. |
| `template` | Renders a `.ut` template from `ucode/template/`. |

`title` also accepts a JSON object of translations: `{"en": "Example", "zh-cn": "示例"}`.
`depends.acl` gates the entry on an ACL group; `depends.uci` shows it only if the UCI file exists.
`order` controls sort position inside the parent menu.

## `acl.d` — granting permissions (the #1 source of "Access denied")

`root/usr/share/rpcd/acl.d/luci-app-example.json`:

```json
{
	"luci-app-example": {
		"description": "Grant access to Example configuration",
		"read": {
			"ubus": { "luci.example": [ "status", "get_log" ] },
			"uci": [ "example" ],
			"file": { "/etc/example.conf": [ "read" ] }
		},
		"write": {
			"ubus": { "luci.example": [ "restart", "set_log_level" ] },
			"uci": [ "example" ],
			"file": { "/etc/example.conf": [ "write" ] }
		}
	}
}
```

ACL semantics:

- The **group name** must match `depends.acl` in `menu.d` (file name is only a convention).
- `uci` lists config file names *without* the `/etc/config/` prefix. Read and write are separate lists.
- `ubus` maps ubus object → allowed method names. A method not listed is denied even if the object is.
- `file` maps absolute path → `read` / `write` / `exec` / `*` (be sparing with `*`).

Diagnosis: `logread -f` while clicking shows `ubus ... Permission denied`; the UI shows
"Access denied". After editing ACL files run `/etc/init.d/rpcd reload`. Also make sure the *view* file
is actually reachable — a wrong path in `menu.d` produces a different symptom (blank page / 404 in
the browser console).

## JS view module

`htdocs/luci-static/resources/view/example/form.js`:

```js
'use strict';
'require view';
'require form';
'require uci';
'require rpc';

var callStatus = rpc.declare({
	object: 'luci.example',
	method: 'status',
	expect: { running: false, version: '' }
});

return view.extend({
	load: function() {
		return Promise.all([ uci.load('example'), callStatus() ]);
	},

	render: function(data) {
		var status = data[1];
		var m, s, o;

		m = new form.Map('example', _('Example'),
			_('Configuration for Example. Status: <em>%s</em>').format(status.running ? _('running') : _('stopped')));

		s = m.section(form.NamedSection, 'main', 'example', _('General'));

		o = s.option(form.Flag, 'enabled', _('Enable'));
		o.rmempty = false;

		o = s.option(form.Value, 'interval', _('Interval'));
		o.datatype = 'uinteger';
		o.default = '60';
		o.depends('enabled', '1');

		o = s.option(form.ListValue, 'mode', _('Mode'));
		o.value('fast', _('Fast'));
		o.value('safe', _('Safe'));

		return m.render();
	}
});
```

- Every user-visible string is wrapped in `_()` for translation.
- `form.Map` is UCI-backed and returns a Promise → cannot be embedded in an `E()` DOM tree.
- For a read-only page, `'require ui'` + `E('div', {}, …)` inside `render(data)`; `load()` returns an
  array of resolved values passed to `render`.
- Custom RPC: `rpc.declare({ object, method, params, expect, filter })`. `params` names map call
  arguments onto ubus arguments positionally.
- Handy base classes: `view`, `form.Map`, `form.JSONMap` (maps arbitrary RPC JSON to a form),
  `ui.AbstractElement` for custom widgets (implement `render()`, `getValue()`, `setValue()`, and call
  `setUpdateEvents()` / `setChangeEvents()`).

## ucode RPC backend

`root/usr/share/rpcd/ucode/example.uc`:

```ucode
#!/usr/bin/env ucode

'use strict';

const fs = require('fs');
const uci = require('uci');

const methods = {
	status: {
		call: function() {
			const running = fs.popen('pidof mydaemon >/dev/null 2>&1; echo $?').read() == 0;
			return { running, version: '1.0.0' };
		}
	},
	set_log_level: {
		args: { level: 'string' },
		call: function(req) {
			const ctx = uci.cursor();
			ctx.set('example', 'main', 'log_level', req.args.level);
			ctx.commit('example');
			return { ok: true };
		}
	}
};

return { 'luci.example': methods };
```

The exported key (`luci.example`) is the **ubus object name** and must appear verbatim in `acl.d`
(and in `rpc.declare({ object: 'luci.example' })`). The file must be executable (0755). Legacy Lua
handlers live in `root/usr/libexec/rpcd/<object>` and are still supported but should not be used for
new work.

## UCI defaults

`root/etc/uci-defaults/80_example` — an executable shell script, run once at first boot/install, then
deleted:

```sh
#!/bin/sh
[ -f /etc/config/example ] || touch /etc/config/example

uci -q batch <<-EOF
	set example.main=example
	set example.main.enabled='1'
	set example.main.interval='60'
	set example.main.log_level='info'
	commit example
EOF

exit 0
```

Prefix with a number to control ordering (lower runs first). Keep them idempotent anyway — a package
reinstall re-runs them.

## Translations

`po/templates/<app>.pot` is the source catalogue; `po/zh_Hans/<app>.po` etc. hold the translations.
Use `multiline` for multi-line entries and `#.` for translator comments. `luci.mk` compiles each
`po/<lang>/` directory into a separate `luci-i18n-<app>-<lang>` package, so only ship languages you
actually have. To generate the template: `./build/i18n-scan.pl applications/luci-app-example > po/templates/example.pot`.

## Build & install a LuCI app

```sh
make package/luci-app-example/{clean,compile} V=s
# → bin/packages/<arch>/<feed>/luci-app-example_<ver>-r1_all.ipk   (or .apk on 25.12+)
opkg install luci-app-example            # or: apk add luci-app-example
```

Manual (no packaging) development loop, useful for iterating on JS without rebuilding:

```sh
scp -r root/*   root@192.168.1.1:/
scp -r htdocs/* root@192.168.1.1:/www/
ssh root@192.168.1.1 'sh /etc/uci-defaults/80_example; /etc/init.d/rpcd reload'
# then hard-reload the browser (JS/CSS are cached aggressively)
```

Note the build minifies JS/CSS by default, so files on a device are not editor-friendly. Copy the raw
source over to edit in place, or disable minification via `LUCI_JSMIN`/`LUCI_CSSTIDY` in menuconfig.
