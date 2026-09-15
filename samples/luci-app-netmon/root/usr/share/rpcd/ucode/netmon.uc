#!/usr/bin/env ucode
// SPDX-License-Identifier: GPL-2.0-only
// RPC backend for luci-app-netmon. Installed to /usr/share/rpcd/ucode/netmon.uc
// The exported object name below MUST match the name used in:
//   - root/usr/share/rpcd/acl.d/luci-app-netmon.json        (read/write.ubus)
//   - htdocs/.../view/netmon/*.js              (rpc.declare({ object: ... }))

'use strict';

const fs = require('fs');
const uci = require('uci');

function is_running() {
	const out = fs.popen('pidof netmon 2>/dev/null').read() ?? '';
	return length(trim(out)) > 0;
}

const methods = {
	status: {
		call: function() {
			return {
				running: is_running(),
				version: '1.0.0'
			};
		}
	},

	restart: {
		call: function() {
			system('/etc/init.d/netmon restart');
			return { ok: true };
		}
	},

	set_log_level: {
		args: { level: 'string' },
		call: function(req) {
			const ctx = uci.cursor();
			ctx.set('netmon', 'main', 'log_level', req.args.level);
			ctx.commit('netmon');
			return { ok: true };
		}
	}
};

return { 'luci.netmon': methods };
