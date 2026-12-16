# Copyright (c) 2022, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import get_last_day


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
		_("Account No") + ":Data:140",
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
			year(t5.payment_date), month(t5.payment_date)
		from  `tabSWS Loan` t4, `tabSWS Repayment Schedule` t5, `tabEmployee` e
		where t4.docstatus < 2 %s
		and t4.employee = e.employee
		and t5.parent = t4.name
	"""% conditions, filters)
	# frappe.throw(str(data))
		# and t2.reference_type != 'NULL'
	return data

def get_conditions(filters):
	conditions = ""
	# if filters.get("month"):
	month = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov",
		"Dec"].index(filters["month"]) + 1
	filters["month"] = month
	conditions += " and month(t5.payment_date) = %(month)s"
	start_date = str(filters.get("fiscal_year"))+"-"+str(filters.get("month"))+"-01"
	end_date = get_last_day(start_date)
	conditions += f" and t5.payment_date between '{start_date}' and '{end_date}'"

	if filters.get("fiscal_year"): conditions += " and year(t5.payment_date) = %(fiscal_year)s"
	if filters.get("company"): conditions += " and t4.company = %(company)s"
	if filters.get("employee"): conditions += " and t4.employee = %(employee)s"
	if filters.get("cost_center"): conditions += " and exists(select 1 from `tabCost Center` cc where t4.cost_center = cc.name and (cc.parent_cost_center = '{0}' or cc.name = '{0}'))".format(filters.cost_center)

	return conditions, filters
