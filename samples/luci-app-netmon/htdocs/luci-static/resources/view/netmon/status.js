/* SPDX-License-Identifier: GPL-2.0-only */
'use strict';
'require view';
'require rpc';

var callStatus = rpc.declare({
	object: 'luci.netmon',
	method: 'status',
	expect: { running: false, version: '' }
});

var callRestart = rpc.declare({
	object: 'luci.netmon',
	method: 'restart',
	expect: { ok: false }
});

return view.extend({
	load: function() {
		return callStatus();
	},

	render: function(status) {
		var self = this;

		return E('div', { 'class': 'cbi-map' }, [
			E('h2', {}, _('NetMon')),
			E('div', { 'class': 'cbi-map-descr' }, _('Runtime status of luci-app-netmon.')),

			E('div', { 'class': 'cbi-section' }, [
				E('table', { 'class': 'table' }, [
					E('tr', { 'class': 'tr' }, [
						E('td', { 'class': 'td left', 'width': '33%' }, _('Status')),
						E('td', { 'class': 'td left' },
							status.running ? _('Running') : _('Stopped'))
					]),
					E('tr', { 'class': 'tr' }, [
						E('td', { 'class': 'td left' }, _('Version')),
						E('td', { 'class': 'td left' }, status.version || _('unknown'))
					])
				])
			]),

			E('div', { 'class': 'cbi-page-actions' }, [
				E('button', {
					'class': 'btn cbi-button cbi-button-apply',
					'click': function() {
						return callRestart().then(function() {
							window.location.reload();
						});
					}
				}, _('Restart'))
			])
		]);
	},

	handleSaveApply: null,
	handleSave: null,
	handleReset: null
});
