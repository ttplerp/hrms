# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, getdate, nowdate, cint, flt

from erpnext.accounts.general_ledger import make_gl_entries
from erpnext.controllers.accounts_controller import AccountsController

class SWSInterestAccrual(AccountsController):
	def validate(self):
		if not self.sws_loan:
			frappe.throw(_("Loan is mandatory"))

		if not self.posting_date:
			self.posting_date = nowdate()

		if not self.interest_amount and not self.principal_amount:
			frappe.throw(_("Interest Amount or Principal Amount is mandatory"))

	def on_submit(self):
		self.make_gl_entries()

	def on_cancel(self):
		self.ignore_linked_doctypes = ("GL Entry", "Payment Ledger Entry")
		if self.sws_repayment_schedule_name:
			self.update_is_accrued()

		# self.make_gl_entries(cancel=1)
		# self.ignore_linked_doctypes = ["GL Entry", "Payment Ledger Entry"]

	def update_is_accrued(self):
		frappe.db.set_value("SWS Repayment Schedule", self.sws_repayment_schedule_name, "is_accrued", 0)

	def make_gl_entries(self, cancel=0, adv_adj=0):
		gle_map = []

		cost_center = frappe.db.get_value("SWS Loan", self.sws_loan, "cost_center")
		loan_type = frappe.db.get_value("SWS Loan", self.sws_loan, "loan_type")

		# loan_account = frappe.db.get_value("SWS Loan Type", loan_type, "loan_account")
		interest_receivable = frappe.db.get_value("SWS Loan Type", loan_type, "interest_receivable")
		interest_account = frappe.db.get_value("SWS Loan Type", loan_type, "interest_account")

		if self.interest_amount:
			gle_map.append(
				self.get_gl_dict(
					{
						"account": interest_receivable,
						"party_type": "Employee",
						"party": self.employee,
						"against": interest_account,
						"debit": self.interest_amount,
						"debit_in_account_currency": self.interest_amount,
						"against_voucher_type": "SWS Loan",
						"against_voucher": self.sws_loan,
						"remarks": _("Interest accrued on {0} against loan: {1}").format(
							self.posting_date, self.sws_loan
						),
						"cost_center": cost_center,
						"posting_date": self.posting_date,
					}
				)
			)

			gle_map.append(
				self.get_gl_dict(
					{
						"account": interest_account,
						"against": interest_receivable,
						"credit": self.interest_amount,
						"credit_in_account_currency": self.interest_amount,
						"against_voucher_type": "SWS Loan",
						"against_voucher": self.sws_loan,
						"remarks": ("Interest accrued on {0} against loan: {1}").format(
							self.posting_date, self.sws_loan
						),
						"cost_center": cost_center,
						"posting_date": self.posting_date,
					}
				)
			)

		if gle_map:
			make_gl_entries(gle_map, cancel=cancel, adv_adj=adv_adj)

def make_accrual_interest_entry(
	posting_date, process_loan_interest, sws_loan=None, sws_loan_type=None
):
	curr_date = posting_date or add_days(nowdate(), 1)

	sws_loans = get_term_loans(curr_date, sws_loan, sws_loan_type)

	accrued_entries = []

	for loan in sws_loans:
		accrued_entries.append(loan.payment_entry)
		args = frappe._dict(
			{
				"sws_loan": loan.name,
				"employee": loan.employee,
				"employee_name": loan.employee_name,
				"interest_income_account": loan.interest_income_account,
				"interest_amount": loan.interest_amount,
				"principal_amount": loan.principal_amount,
				"process_sws_loan_interest_accrual": process_loan_interest,
				"sws_repayment_schedule_name": loan.payment_entry,
				"posting_date": posting_date,
			}
		)

		make_loan_interest_accrual_entry(args)

	if accrued_entries:
		frappe.db.sql(
			"""UPDATE `tabSWS Repayment Schedule`
			SET is_accrued = 1 where name in (%s)"""  # nosec
			% ", ".join(["%s"] * len(accrued_entries)),
			tuple(accrued_entries),
		)


def get_term_loans(date, sws_loan=None, sws_loan_type=None):
	condition = ""

	if sws_loan:
		condition += " AND l.name = %s" % frappe.db.escape(sws_loan)

	if sws_loan_type:
		condition += " AND l.loan_type = %s" % frappe.db.escape(sws_loan_type)

	term_loans = frappe.db.sql(
		"""SELECT l.name, l.employee, l.employee_name, l.interest_rate, 
			rs.name as payment_entry, rs.payment_date, rs.principal_amount, rs.interest_amount, rs.is_accrued , rs.balance_amount
			FROM `tabSWS Loan` l, `tabSWS Repayment Schedule` rs
			WHERE rs.parent = l.name
			AND l.docstatus=1
			AND rs.start_date <= %s
			AND rs.is_accrued=0 {0}
			AND rs.principal_amount > 0
			AND l.status = 'Disbursed'
			ORDER BY rs.payment_date""".format(
			condition
		),
		(getdate(date)),
		as_dict=1,
	)

	return term_loans

def make_loan_interest_accrual_entry(args):
	precision = cint(frappe.db.get_default("currency_precision")) or 2

	sws_interest_accrual = frappe.new_doc("SWS Interest Accrual")
	sws_interest_accrual.sws_loan = args.sws_loan
	sws_interest_accrual.employee = args.employee
	sws_interest_accrual.employee_name = args.employee_name
	sws_interest_accrual.interest_amount = flt(args.interest_amount, precision)
	sws_interest_accrual.penalty_amount = flt(args.penalty_amount, precision)
	sws_interest_accrual.posting_date = args.posting_date or nowdate()
	sws_interest_accrual.process_loan_interest_accrual = args.process_loan_interest
	sws_interest_accrual.sws_repayment_schedule_name = args.sws_repayment_schedule_name
	sws_interest_accrual.principal_amount = args.principal_amount
	sws_interest_accrual.process_sws_loan_interest_accrual = args.process_sws_loan_interest_accrual
	
	sws_interest_accrual.save()
	sws_interest_accrual.submit()