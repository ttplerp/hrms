// Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.ui.form.on('SWS Loan Type', {
	// refresh: function(frm) {

	// }
});

frappe.ui.form.on('SWS Loan Limit', {
	"loan_details_add": function(frm, cdt, cdn) {
		set_range_type_state(frm, cdt, cdn);
	},
	"range_type": function(frm, cdt, cdn) {
		set_range_type_state(frm, cdt, cdn);
	}
});

function set_range_type_state(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	const grid_row = frm.fields_dict.loan_details.grid.grid_rows_by_docname[cdn];

	if (!grid_row) return;

	const is_up_to = row.range_type === "Up To";
	grid_row.toggle_editable('from_year', !is_up_to);
	
	const is_above = row.range_type === "Above";
	grid_row.toggle_editable('to_year', !is_above);
}
