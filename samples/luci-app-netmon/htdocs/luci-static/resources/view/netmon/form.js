/* SPDX-License-Identifier: GPL-2.0-only */
'use strict';
'require view';
'require form';

return view.extend({
	render: function() {
		var m, s, o;

		m = new form.Map('netmon', _('NetMon'),
			_('Configuration for NetMon.'));

		s = m.section(form.NamedSection, 'main', 'netmon', _('General'));

		o = s.option(form.Flag, 'enabled', _('Enable'));
		o.rmempty = false;
		o.default = o.enabled;

		o = s.option(form.ListValue, 'log_level', _('Log level'));
		o.value('debug', _('Debug'));
		o.value('info', _('Info'));
		o.value('warn', _('Warning'));
		o.value('error', _('Error'));
		o.default = 'info';

		o = s.option(form.Value, 'interval', _('Interval (seconds)'));
		o.datatype = 'uinteger';
		o.default = '60';
		o.depends('enabled', '1');

		return m.render();
	}
});
