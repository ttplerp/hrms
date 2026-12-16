frappe.listview_settings["SWS Loan"] = {
	add_fields: ["employee", "employee_name", "sws_loan_application"],
	has_indicator_for_draft: 1,
	get_indicator: function (doc) {
		let status_color = {
			"Disbursed": "green",
			"Closed": "red",
			"Refinanced": "orange",
			"Closure Requested": "red",
			"Draft": "gray",
		};
		return [__(doc.status), status_color[doc.status], "status,=," + doc.status];
	}
};
