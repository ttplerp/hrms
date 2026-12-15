from frappe import _


def get_data():
	return {
		"fieldname": "reference_name",
		"non_standard_fieldnames": {"SWS Loan": "loan_application"},
		"transactions": [{"label": _("Loan"), "items": ["SWS Loan"]}],
	}
