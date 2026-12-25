# Copyright (c) 2022, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import cint, date_diff, flt, get_last_day, getdate


def execute(filters=None):
	if not filters:
		filters = {}
	columns, data = [], []
	data = get_data(filters)
	if not data:
		return columns, data
	columns = get_columns(data)
	return columns, data

def get_columns(data):
	columns = [
		_("Employee") + ":Link/Employee:80",
		_("Employee Name") + ":Data:140",
		_("Designation") + ":Link/Designation:120",
		_("Loan") + ":Link/SWS Loan:140",
		_("EMI Amount") + ":Currency:140",
		_("Start Date") + ":Date:100",
		_("Expiry Date") + ":Date:100",
		_("Remaining Month(s)") + ":Data:80",
		_("Loan Sanction Amount") + ":Currency:140",
		_("Principal Outstanding Amount") + ":Currency:140",
		_("Interest Amount") + ":Currency:140",
		_("Loan Outstanding Amount") + ":Currency:170",
		_("Company") + ":Link/Company:120",
		_("Cost Center") + ":Link/Cost Center:120",
		_("Branch") + ":Link/Branch:120",
		_("Department") + ":Link/Department:120",
		_("Division") + ":Link/Division:120",
		_("Section") + ":Link/Section:120",
		_("Year") + ":Data:80",
		_("Month") + ":Data:80",
	]
	return columns

def get_data(filters):
	conditions, filters = get_conditions(filters)

	data = frappe.db.sql("""
		select t4.employee, t4.employee_name, e.designation,
			t4.name, t4.emi,
			case when t4.is_old_loan = 0
			then t4.sanction_date
			else t4.posting_date end,
			t4.expiry_date,
			TIMESTAMPDIFF(MONTH, t5.payment_date, t4.expiry_date)+1,
			t4.loan_amount, t5.principal_amount, t5.interest_amount, t5.principal_amount+t5.interest_amount,
			t4.company, t4.cost_center, e.branch, e.department, e.division, e.section,
			year(t5.payment_date), month(t5.payment_date),
			t5.start_date, t5.days, t5.balance_amount, t4.old_loan_id, t4.salary_component
		from  `tabSWS Loan` t4, `tabSWS Repayment Schedule` t5, `tabEmployee` e
		where t4.docstatus = 1
		and t4.status not in ('Closed', 'Refinanced')
		and t4.employee = e.employee
		and t5.parent = t4.name
		%s
	"""% conditions, filters, as_list=1)

	deducted = get_salary_deducted_loans(data, filters)
	as_on_date = filters.get("as_on_date")
	for row in data:
		# helper columns, not displayed
		salary_component = row.pop()
		old_loan_id = row.pop()
		balance_amount = row.pop()
		days = row.pop()
		start_date = row.pop()

		if (row[3], salary_component) in deducted or (old_loan_id and (old_loan_id, salary_component) in deducted):
			# EMI recovered through salary: interest is paid and principal is the schedule's closing balance
			row[9] = flt(balance_amount, 2)
			row[10] = 0
		elif as_on_date:
			row[10] = get_interest_up_to(row[10], start_date, days, as_on_date)
		row[11] = flt(row[9]) + flt(row[10])
	return data

def get_salary_deducted_loans(data, filters):
	"""Return {(reference_number, salary_component)} for SWS loan deductions on submitted
	salary slips of the report month. reference_number holds the SWS Loan name, or the
	old loan account number (SWS Loan.old_loan_id) for migrated loans."""
	references = set()
	for row in data:
		references.add(row[3])
		if row[-2]:
			references.add(row[-2])
	if not references:
		return set()

	return set(frappe.db.sql("""
		select sd.reference_number, sd.salary_component
		from `tabSalary Slip` ss, `tabSalary Detail` sd
		where sd.parent = ss.name
		and sd.parenttype = 'Salary Slip'
		and sd.parentfield = 'deductions'
		and ss.docstatus = 1
		and ss.start_date <= %(to_date)s and ss.end_date >= %(from_date)s
		and sd.reference_number in %(references)s
		and sd.amount > 0
	""", {"from_date": filters["from_date"], "to_date": filters["to_date"], "references": tuple(references)}))

def get_interest_up_to(interest_amount, start_date, days, as_on_date):
	"""Prorate the period's interest up to as_on_date (inclusive), using the
	same daily-rate rounding as the loan closure calculation in SWS Loan."""
	if not start_date or not cint(days):
		return flt(interest_amount, 2)
	elapsed_days = date_diff(as_on_date, start_date) + 1
	elapsed_days = min(max(elapsed_days, 0), cint(days))
	if elapsed_days == cint(days):
		return flt(interest_amount, 2)
	return flt(flt(flt(interest_amount, 2) / cint(days), 2) * elapsed_days, 2)

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

def get_conditions(filters):
	if not filters.get("fiscal_year"):
		frappe.throw(_("Please select a Fiscal Year"))
	if filters.get("month") not in MONTHS:
		frappe.throw(_("Please select a Month"))

	# fiscal years on this site are calendar years named by year, e.g. "2026"
	year = cint(filters.get("fiscal_year"))
	start_date = getdate("{0}-{1:02d}-01".format(year, MONTHS.index(filters.get("month")) + 1))
	filters["from_date"] = start_date
	filters["to_date"] = get_last_day(start_date)
	conditions = " and t5.payment_date between %(from_date)s and %(to_date)s"

	if filters.get("as_on_date"):
		filters["as_on_date"] = getdate(filters.get("as_on_date"))

	if filters.get("company"): conditions += " and t4.company = %(company)s"
	if filters.get("employee"): conditions += " and t4.employee = %(employee)s"
	if filters.get("cost_center"): conditions += " and exists(select 1 from `tabCost Center` cc where t4.cost_center = cc.name and (cc.parent_cost_center = %(cost_center)s or cc.name = %(cost_center)s))"

	# users without a full-access role only see loans of the employee linked to their login
	if not can_view_all_loans():
		filters["session_user"] = frappe.session.user
		conditions += " and e.user_id = %(session_user)s"

	return conditions, filters

FULL_ACCESS_ROLES = {
	"System Manager", "HR User", "HR Manager", "Accounts User", "Accounts Manager",
	"SWS User", "SWS Member Secretary",
}

def can_view_all_loans():
	if frappe.session.user == "Administrator":
		return True
	return bool(FULL_ACCESS_ROLES.intersection(frappe.get_roles()))
