# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, add_months, get_last_day, get_first_day, getdate, date_diff, add_days, nowdate, month_diff
from hrms.sws.doctype.sws_loan_application.sws_loan_application import get_existing_loan_details
from frappe.model.mapper import get_mapped_doc
from datetime import datetime, date
import math
from erpnext.accounts.general_ledger import make_gl_entries
from erpnext.controllers.accounts_controller import AccountsController

class SWSLoan(AccountsController):
	def validate(self):
		self.set_missing_values()
		if self.sanction_date and self.repayment_term:
			self.make_repayment_schedule()

		self.calculate_totals()
		if self.application_type == "Refinance" and self.existing_loan:
			doc = frappe.get_doc("SWS Loan", self.existing_loan)
			data = doc.calculate_closing_interest(closing_date=self.posting_date)
			# calc. interest for till current days
			# data = get_existing_loan_details(self.existing_loan, self.posting_date)
			self.outstanding_principal = data[2]
			self.outstanding_interest_accrued = data[1]
			self.new_loan_amount = flt(self.loan_amount) - (flt(data[2]) + flt(data[1]))

	def on_submit(self):
		if not self.cost_center:
			frappe.throw("Cost Center is missing.")
		if not self.salary_component:
			frappe.throw("Salary Component is missing.")

		if self.application_type == "Refinance" and self.outstanding_principal > 0:
			self.refinance_adjustment()
		elif self.is_old_loan == 0:
			self.make_bank_entry()

		self.update_salary_structure()
		self.update_loan_status()

	def on_cancel(self):
		self.ignore_linked_doctypes = ("GL Entry", "Payment Ledger Entry",)
		self.update_salary_structure(cancel=True)
		frappe.db.set_value(
			'SWS Loan Application',
		    self.loan_application,
			{
				'workflow_state': 'Ready For Disbursement',
			}
		)

		# if self.journal_entry:
		# 	je = frappe.get_doc("Journal Entry", self.journal_entry)
		# 	je.cancel()
	def set_missing_values(self):
		if not self.salary_component:
			self.salary_component = frappe.db.get_value("SWS Loan Type", self.loan_type, "salary_component")
		if self.docstatus == 0 and (not self.status or self.status == ""):
		    self.status = "Draft"

	def update_loan_status(self):
		frappe.db.set_value(
			'SWS Loan Application',
			self.loan_application,
			{
				'workflow_state': 'Active'
			}
		)

		frappe.db.set_value('SWS Loan', self.name, 'status', 'Disbursed')

	@frappe.whitelist()
	def calculate_closing_interest(self, closing_date=None):
		sanction_date = str(self.sanction_date).split("-")
		current_date_array = str(closing_date).split("-")
		if not self.sanction_date:
			frappe.throw("No Sanction Date found for this SWS Loan")
		#--------------Closing Date validation on Sanction Date and Expiry Date----------------------------------------
		if datetime.strptime(str(closing_date).split(" ")[0], "%Y-%m-%d") < datetime.strptime(str(self.sanction_date).split(" ")[0], "%Y-%m-%d"):
			frappe.throw("Closing Date cannot be before Sanction Date")
		if datetime.strptime(str(closing_date).split(" ")[0], "%Y-%m-%d") > datetime.strptime(str(self.expiry_date).split(" ")[0], "%Y-%m-%d"):
			frappe.throw("Closing Date cannot be after Expiry Date")
		#-------------------------Validation Ends----------------------------------------------------------------------
		#---------------Interest and remaining days calculation logic starts-------------------------------------------
		repayment_details = frappe.db.sql("""
			select ifnull(interest_amount,0) as interest_amount, days, principal_amount from `tabSWS Repayment Schedule` where month(payment_date) = month(%s)
			and parent = %s and year(payment_date) = year(%s)
		""", (closing_date, self.name, closing_date), as_dict = 1)
		if repayment_details:
			if sanction_date[0] == current_date_array[0] and sanction_date[1] == current_date_array[1]:
				remaining_days = date_diff(getdate(closing_date), getdate(self.sanction_date))+1
			else:
				remaining_days = date_diff(getdate(closing_date), getdate(get_first_day(closing_date)))+1
			interest_amount = flt(flt(flt(repayment_details[0].interest_amount,2)/flt(repayment_details[0].days),2)*flt(remaining_days),2)
			outstanding_principal = flt(repayment_details[0].principal_amount,2)
		else:
			frappe.throw("Loan repayment details not found for the month %s and year %s.", (current_date_array[1], current_date_array[0]))
		#-------------------------Interest and remaining days calculation----------------------------------------------
		return remaining_days, interest_amount, outstanding_principal

	def refinance_adjustment(self):
		self.make_refinance_journal_entry()

		# Remove the existing loan deduction from the salary structure
		ss = frappe.db.get_value('SWS Loan Application', {frappe.db.get_value('SWS Loan', self.existing_loan, 'loan_application')}, 'salary_structure')
		rem_list = []
		if frappe.db.exists("Salary Structure", {"name": ss, "employee": self.employee, "is_active": "Yes"}):
			doc = frappe.get_doc("Salary Structure", ss)
			for d in doc.get("deductions"):
				if d.salary_component == self.salary_component and str(self.existing_loan) in (d.reference_number, d.ref_docname):
					rem_list.append(d)

			[doc.remove(d) for d in rem_list]
			doc.save(ignore_permissions=True)

		# Update the existing loan application status to "Refinanced"
		frappe.db.set_value('SWS Loan', self.existing_loan, 'status', 'Refinanced')
		if self.is_old_loan == 0:
			frappe.db.set_value('SWS Loan Application', frappe.db.get_value('SWS Loan', self.existing_loan, 'loan_application'), 'workflow_state', 'Closed')

	def make_refinance_journal_entry(self, cancel=0, adv_adj=0):
		# delete the accrued interest entry
		start_date, payment_date = frappe.get_value("SWS Repayment Schedule", {"parent": str(self.existing_loan), "start_date": ["<=", getdate(self.posting_date)], "payment_date": [">=", getdate(self.posting_date)]}, ["start_date", "payment_date"])

		frappe.db.sql("delete from `tabSWS Interest Accrual` where sws_loan = %s and posting_date between %s and %s", (self.existing_loan, getdate(start_date), getdate(payment_date)))

		# submit directly, existing_loan in reference name
		# adjust the difference from interest accrued or nullify
		gle_map = []

		# loan_account = frappe.db.get_value("SWS Loan Type", loan_type, "loan_account")
		interest_receivable = frappe.db.get_value("SWS Loan Type", self.loan_type, "interest_receivable")
		interest_account = frappe.db.get_value("SWS Loan Type", self.loan_type, "interest_account")

		if self.outstanding_interest_accrued:
			gle_map.append(
				self.get_gl_dict(
					{
						"account": interest_receivable,
						"party_type": "Employee",
						"party": self.employee,
						"against": interest_account,
						"debit": self.outstanding_interest_accrued,
						"debit_in_account_currency": self.outstanding_interest_accrued,
						"against_voucher_type": "SWS Loan",
						"against_voucher": self.existing_loan,
						"remarks": _("Interest accrued on {0} against loan: {1}").format(
							self.posting_date, self.existing_loan
						),
						"cost_center": self.cost_center,
						"posting_date": self.posting_date,
					}
				)
			)

			gle_map.append(
				self.get_gl_dict(
					{
						"account": interest_account,
						"against": interest_receivable,
						"credit": self.outstanding_interest_accrued,
						"credit_in_account_currency": self.outstanding_interest_accrued,
						"against_voucher_type": "SWS Loan",
						"against_voucher": self.existing_loan,
						"remarks": ("Interest accrued on {0} against loan: {1}").format(
							self.posting_date, self.existing_loan
						),
						"cost_center": self.cost_center,
						"posting_date": self.posting_date,
					}
				)
			)

		if gle_map:
			make_gl_entries(gle_map, cancel=cancel, adv_adj=adv_adj)

		############# Adjustment account
		default_payment_account = frappe.db.get_value("Company", self.company, "default_bank_account")
		default_payable_account = frappe.db.get_value("Company", self.company, "default_payable_account")
		sws_loan_account = frappe.db.get_value("SWS Loan Type", self.loan_type, "loan_account")

		if not default_payment_account:
			frappe.throw("Missing Default Bank Account in Company.")
		if not default_payable_account:
			frappe.throw("Missing Default Payable Account in Company.")
		if not sws_loan_account:
			frappe.throw("Missing Loan Account in SWS Loan Type.")
		rf_jv = None
		je = frappe.new_doc("Journal Entry")
		je.posting_date = nowdate()
		# je.voucher_type = "Journal Entry"
		je.company = self.company
		je.branch = frappe.db.get_value("Branch", {"cost_center": self.cost_center}, "name")
		je.remark = f"Refinance of SWS Loan: {self.name}"
		closing_amount = flt(self.outstanding_principal + self.outstanding_interest_accrued)
		# je.append(
		# 	"accounts",
		# 	{
		# 		"account": default_payable_account,
		# 		"debit_in_account_currency": closing_amount,
		# 		"reference_type": self.doctype,
		# 		"reference_name": self.name,
		# 		"cost_center": self.cost_center,
		# 		"party_type": "Employee",
		# 		"party": self.employee,
		# 		"business_activity": "Common"
		# 	},
		# )
		je.append(
			"accounts",
			{
				"account": sws_loan_account,
				"credit_in_account_currency": closing_amount,
				"cost_center": self.cost_center,
				"party_type": "Employee",
				"party": self.employee,
				"business_activity": "Common"
			},
		)
		je.flags.ignore_permissions=1
		# je.insert()
		# je.submit()
		# frappe.db.set_value(self.doctype, self.name, "refinance_journal_entry", je.name)
		############# Bank entry
		# je = frappe.new_doc("Journal Entry")
		# je.posting_date = nowdate()
		je.voucher_type = "Bank Entry"
		je.company = self.company
		je.branch = frappe.db.get_value("Branch", {"cost_center": self.cost_center}, "name")
		je.remark = f"Disbursement of SWS Loan: {self.name}"

		je.append(
			"accounts",
			{
				"account": sws_loan_account,
				"debit_in_account_currency": flt(self.loan_amount),
				"reference_type": self.doctype,
				"reference_name": self.name,
				"cost_center": self.cost_center,
				"party_type": "Employee",
				"party": self.employee,
				"business_activity": "Common"
			},
		)
		# je.append(
		# 	"accounts",
		# 	{
		# 		"account": default_payable_account,
		# 		"credit_in_account_currency": flt(closing_amount),
		# 		"cost_center": self.cost_center,
		# 		"party_type": "Employee",
		# 		"party": self.employee,
		# 		"business_activity": "Common"
		# 	},
		# )
		je.append(
			"accounts",
			{
				"account": default_payment_account,
				"credit_in_account_currency": flt(self.new_loan_amount),
				"cost_center": self.cost_center,
				"party_type": "Employee",
				"party": self.employee,
				"business_activity": "Common"
			},
		)
		je.flags.ignore_permissions=1
		je.insert()
		frappe.db.set_value(self.doctype, self.name, "journal_entry", je.name)

	def whole_months_between(start: date, end: date) -> int:
		if end < start:
			raise ValueError("end date must be on or after start date")

		months = (end.year - start.year) * 12 + (end.month - start.month)
		if end.day < start.day:
			months -= 1
		return max(0, months)

	def make_bank_entry(self):
    	# default_payment_account = frappe.db.get_value("Company", self.company, "default_bank_account")
		default_payment_account = frappe.db.get_value("SWS Loan Type", self.loan_type, "loan_disbursement_account")
		sws_loan_account = frappe.db.get_value("SWS Loan Type", self.loan_type, "loan_account")

		if not default_payment_account:
			frappe.throw("Missing Default Bank Account in Company.")
		if not sws_loan_account:
			frappe.throw("Missing Loan Account in SWS Loan Type.")

		je = frappe.new_doc("Journal Entry")
		je.posting_date = nowdate()
		je.voucher_type = "Bank Entry"
		je.company = self.company
		je.branch = frappe.db.get_value("Branch", {"cost_center": self.cost_center}, "name")
		je.remark = f"Disbursement of SWS Loan: {self.name}"

		je.append(
			"accounts",
			{
				"account": sws_loan_account,
				"debit_in_account_currency": flt(self.loan_amount),
				"reference_type": self.doctype,
				"reference_name": self.name,
				"cost_center": self.cost_center,
				"party_type": "Employee",
				"party": self.employee,
				"business_activity": "Common"
			},
		)
		je.append(
			"accounts",
			{
				"account": default_payment_account,
				"credit_in_account_currency": flt(self.loan_amount),
				"cost_center": self.cost_center,
				"party_type": "Employee",
				"party": self.employee,
				"business_activity": "Common"
			},
		)
		je.flags.ignore_permissions=1
		je.insert()
		frappe.db.set_value(self.doctype, self.name, "journal_entry", je.name)

	def update_salary_structure(self, cancel=False):
		if self.loan_application:
			ss = frappe.db.get_value('SWS Loan Application', self.loan_application, 'salary_structure')
		else:
			ss = frappe.db.get_value('Salary Structure', {"employee": self.employee, "is_active": "Yes"}, 'name')
		if cancel:
			rem_list = []
			if ss:
				doc = frappe.get_doc("Salary Structure", ss)
				for d in doc.get("deductions"):
					if d.salary_component == self.salary_component and self.name in (d.reference_number, d.ref_docname):
						rem_list.append(d)

				[doc.remove(d) for d in rem_list]
				doc.save(ignore_permissions=True)
		else:
			if frappe.db.exists("Salary Structure", {"name": ss, "employee": self.employee, "is_active": "Yes"}):
				doc = frappe.get_doc("Salary Structure", ss)
				row = doc.append("deductions",{})
				row.salary_component        = self.salary_component
				row.from_date               = self.sanction_date
				row.to_date                 = self.expiry_date
				row.amount                  = flt(self.emi)
				row.default_amount          = flt(self.emi)
				row.reference_number        = self.name
				row.ref_docname             = self.name
				row.total_deductible_amount = flt(self.total_payable_amount)
				row.total_deducted_amount   = 0 if self.is_old_loan == 0 else self.total_deducted_amount
				row.total_outstanding_amount= flt(self.total_payable_amount - self.total_deducted_amount)
				row.total_days_in_month     = 0
				row.working_days            = 0
				row.leave_without_pay       = 0
				row.payment_days            = 0
				doc.save(ignore_permissions=True)
			else:
				frappe.throw(_("No active salary structure found for employee {0} {1}").format(self.employee, self.employee_name), title="No Data Found")


	def make_repayment_schedule(self):
		# Calculate the expiry date based on the sanction date and repayment term
		# expiry_date = frappe.utils.add_months(self.sanction_date, self.repayment_term)
		# self.expiry_date = frappe.utils.get_last_day(expiry_date)
		#------Made few changes for old loan Kinley 24/11/2026 ---------
		self.repayment_schedule = []
		salary_run = 1 if flt(str(self.sanction_date).split("-")[2]) < 26 else 0
		balance_amount = self.loan_amount if self.is_old_loan == 0 else self.opening_principal_amount
		self.total_deducted_amount = 0 if self.is_old_loan == 0 else flt(self.loan_amount - self.opening_principal_amount,2)
		if self.is_old_loan == 0:
			start_date = getdate(self.sanction_date)
		else:
			start_date = getdate(self.posting_date)
		payment_date = get_last_day(start_date)
		emi = flt(self.emi)
		while balance_amount > 0:
			days = date_diff(payment_date, start_date) + 1
			interest_amount = flt(balance_amount * flt(self.interest_rate) / (365 * 100) * days,2)
			principal_amount = flt(balance_amount)
			gross_payment = flt(principal_amount + interest_amount)
			balance_amount = flt(gross_payment - emi)
			if balance_amount < 0:
				emi += balance_amount
				balance_amount = 0.0

			self.append(
				"repayment_schedule",
				{
					"start_date": start_date,
					"payment_date": payment_date,
					"days": days,
					"principal_amount": principal_amount,
					"interest_amount": interest_amount,
					"gross_amount": gross_payment,
					"emi": emi,
					"balance_amount": balance_amount,
				},
			)
			start_date = add_days(payment_date, 1)
			try:
				next_payment_date = add_single_month(payment_date)
			except:
				frappe.throw(str(payment_date))
			payment_date = next_payment_date

	def calculate_totals(self):
		self.total_payable_amount = self.total_interest_payable =  0
		if self.repayment_schedule:
			if self.is_old_loan == 0:
				loan_amount = self.loan_amount
			else:
				for idx, a in enumerate(self.repayment_schedule):
					if idx == 0:
						loan_amount = a.principal_amount
			for data in self.repayment_schedule:
				self.total_interest_payable += data.interest_amount
			if self.is_old_loan == 0:
				self.total_payable_amount = flt(loan_amount + self.total_interest_payable)
			else:
				self.total_payable_amount = flt(loan_amount + self.total_interest_payable)
				self.total_deducted_amount = self.loan_amount - loan_amount
		else:
			self.total_payable_amount = self.loan_amount

def roundoff(amount):
	return math.ceil(amount) if (amount - int(amount)) >= 0.5 else math.floor(amount)

def add_single_month(date):
	if getdate(date) == get_last_day(date):
		return get_last_day(add_months(date, 1))
	else:
		return add_months(date, 1)

@frappe.whitelist()
def close_loan(source_name, target_doc=None, submit=0):
	# Retrieve the arguments passed from the client script
	closing_reason = frappe.flags.args.get('closing_reason')
	closing_date = frappe.flags.args.get('closing_date')
	days = frappe.flags.args.get('days')
	interest_amount = frappe.flags.args.get('interest_amount')
	outstanding_principal = frappe.flags.args.get('outstanding_principal')
	def update_accounts(source_doc, target_doc, source_parent):
		account_details = frappe.get_all(
			"SWS Loan Type",
			fields=[
				"interest_rate",
				"loan_account",
				"interest_account",
				"penalty_account",
			],
			filters={"name": source_doc.loan_type},
		)[0]
		#--------------Closing Date validation on Sanction Date and Expiry Date----------------------------------------
		if datetime.strptime(str(closing_date), "%Y-%m-%d") < datetime.strptime(str(source_doc.sanction_date), "%Y-%m-%d"):
			frappe.throw("Closing Date cannot be before Sanction Date")
		if datetime.strptime(str(closing_date), "%Y-%m-%d") > datetime.strptime(str(source_doc.expiry_date), "%Y-%m-%d"):
			frappe.throw("Closing Date cannot be after Expiry Date")
		#-------------------------Validation Ends----------------------------------------------------------------------
		# target_doc.mode_of_payment = account_details.mode_of_payment
		# target_doc.payment_account = account_details.payment_account
		# target_doc.loan_account = account_details.loan_account
		# target_doc.interest_income_account = account_details.interest_income_account
		# target_doc.penalty_income_account = account_details.penalty_income_account
		target_doc.loan_application = source_name
		if source_doc.is_old_loan == 0:
			target_doc.outstanding_principal_amount = source_doc.loan_amount if frappe.db.get_value("SWS Loan Application", source_doc.loan_application, "special_consideration") == 0 else frappe.db.get_value("SWS Loan Application", source_doc.loan_application, "sc_loan_amount")
		else:
			target_doc.outstanding_principal_amount = flt(outstanding_principal,2)
		target_doc.payoff_amount = flt(outstanding_principal+interest_amount,2)
		# target_doc.emi = source_doc.monthly_loan_installment
		# target_doc.posting_date = nowdate()
		target_doc.employee = source_doc.employee
		target_doc.employee_name = source_doc.employee_name
		target_doc.closing_reason = closing_reason
		target_doc.closing_date = closing_date
		target_doc.days = days
		target_doc.cost_center = source_doc.cost_center
		target_doc.outstanding_interest_amount = flt(interest_amount,2)


	doclist = get_mapped_doc(
		"SWS Loan",
		source_name,
		{
			"SWS Loan": {
				"doctype": "SWS Loan Closure",
				"validation": {"docstatus": ["=", 1]},
				"postprocess": update_accounts,
			}
		},
		target_doc,
	)

	if submit:
		doclist.submit()

	return doclist
