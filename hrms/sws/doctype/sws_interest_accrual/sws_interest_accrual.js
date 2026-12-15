// Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.ui.form.on('SWS Interest Accrual', {
	refresh: function(frm) {
		frm.add_custom_button(__("Accounting Ledger"), function() {
			frappe.route_options = {
				voucher_no: frm.doc.name,
				company: frm.doc.company,
				from_date: moment(frm.doc.posting_date).format('YYYY-MM-DD'),
				to_date: moment(frm.doc.modified).format('YYYY-MM-DD'),
				show_cancelled_entries: frm.doc.docstatus === 2
			};

			frappe.set_route("query-report", "General Ledger");
		},__("View"));
	}
});
