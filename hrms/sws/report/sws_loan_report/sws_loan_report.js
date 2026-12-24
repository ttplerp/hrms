// Copyright (c) 2022, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt
/* eslint-disable */

frappe.query_reports["SWS Loan Report"] = {
	"filters": [
		{
			"fieldname": "fiscal_year",
			"label": __("Fiscal Year"),
			"fieldtype": "Link",
			"options": "Fiscal Year",
			"default": frappe.sys_defaults.fiscal_year,
			"reqd": 1,
			on_change: function(report) {
				set_as_on_date(report);
			},
		},
		{
			"fieldname": "month",
			"label": __("Month"),
			"fieldtype": "Select",
			"options": "\nJan\nFeb\nMar\nApr\nMay\nJun\nJul\nAug\nSep\nOct\nNov\nDec",
			"default": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][frappe.datetime.str_to_obj(frappe.datetime.get_today()).getMonth()],
			"reqd": 1,
			on_change: function(report) {
				set_as_on_date(report);
			},
		},
		{
			"fieldname": "as_on_date",
			"label": __("As on Date"),
			"fieldtype": "Date",
			"default": frappe.datetime.get_today(),
			"description": __("Set to the last day of the month when Fiscal Year or Month is changed."),
		},
		{
			"fieldname": "cost_center",
			"label": __("Cost Center"),
			"fieldtype": "Link",
			"options": "Cost Center",
		},
		{
			"fieldname": "employee",
			"label": __("Employee"),
			"fieldtype": "Link",
			"options": "Employee"
		},
		{
			"fieldname": "company",
			"label": __("Company"),
			"fieldtype": "Link",
			"options": "Company",
			"default": frappe.defaults.get_user_default("Company"),
		},
	],
	onload: function(report) {
		// remember the period the report opened with
		report.get_filter("month").sws_period = get_sws_period(report);
	},
};

const SWS_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

// Key for the currently selected Fiscal Year + Month
function get_sws_period(report) {
	return [report.get_filter_value("fiscal_year"), report.get_filter_value("month")].join("|");
}

// When the user changes Fiscal Year or Month, set As on Date to the last day of that month.
// Frappe also fires on_change while filling in defaults on load; since the period is
// unchanged then, As on Date keeps its default (today).
function set_as_on_date(report) {
	// stored on the filter control, which Frappe recreates each time the report opens
	const month_filter = report.get_filter("month");
	const period = get_sws_period(report);
	if (month_filter.sws_period === undefined || month_filter.sws_period === period) {
		month_filter.sws_period = period;
		return;
	}
	month_filter.sws_period = period;

	const year = cint(report.get_filter_value("fiscal_year"));
	const month_index = SWS_MONTHS.indexOf(report.get_filter_value("month"));
	if (!year || month_index < 0) {
		report.refresh();
		return;
	}

	const last_day = frappe.datetime.obj_to_str(new Date(year, month_index + 1, 0));
	if (report.get_filter_value("as_on_date") !== last_day) {
		// changing As on Date refreshes the report
		report.set_filter_value("as_on_date", last_day);
	} else {
		// a filter with on_change does not refresh on its own
		report.refresh();
	}
}
