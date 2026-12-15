# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from frappe.utils import nowdate
from hrms.sws.doctype.sws_interest_accrual.sws_interest_accrual import (
	make_accrual_interest_entry,
)

class ProcessSWSLoanInterestAccrual(Document):
	def on_submit(self):
		if not self.sws_loan:
			make_accrual_interest_entry(
				self.posting_date,
				self.name,
				sws_loan=self.sws_loan,
				sws_loan_type=self.sws_loan_type,
			)

def process_sws_loan_interest_accrual(posting_date=None, loan_type=None, loan=None):

	if not sws_loan_accrual_pending(posting_date or nowdate(), loan=loan):
		return

	loan_process = frappe.new_doc("Process SWS Loan Interest Accrual")
	loan_process.posting_date = posting_date or nowdate()
	loan_process.sws_loan_type = loan_type
	loan_process.sws_loan = loan

	loan_process.submit()

	return loan_process.name

def sws_loan_accrual_pending(date, loan=None):
	filters = {"start_date": ("<=", date), "is_accrued": 0, "docstatus": 1}

	if loan:
		filters.update({"parent": loan})

	pending_accrual = frappe.db.get_value("SWS Repayment Schedule", filters)

	return pending_accrual