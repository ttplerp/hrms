# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import nowdate, flt
from frappe.model.document import Document

class SWSLoanClosure(Document):
    def validate(self):
        self.update_loan_status()
        self.calculate()

    def on_submit(self):
        self.make_bank_entry()
        self.update_salary_structure()
        self.update_loan_status()

    def calculate(self):
        if self.payoff_amount == 0 or not self.payoff_amount:
            self.payoff_amount = self.outstanding_principal + self.interest_amount

    def make_bank_entry(self):
        # default_payment_account = frappe.db.get_value("Company", self.company, "default_bank_account")
        default_payment_account = frappe.db.get_value("SWS Loan Type", self.loan_type, "loan_disbursement_account")
        sws_loan_account = frappe.db.get_value("SWS Loan Type", frappe.db.get_value("SWS Loan", self.sws_loan_id, "loan_type"), "loan_account")

        if not default_payment_account:
            frappe.throw("Missing Default Bank Account in Company.")
        if not sws_loan_account:
            frappe.throw(f"Missing Loan Account in SWS Loan Type {frappe.db.get_value('SWS Loan', self.sws_loan_id, 'loan_type')}.")

        je = frappe.new_doc("Journal Entry")
        je.posting_date = nowdate()
        je.voucher_type = "Bank Entry"
        je.company = self.company
        je.branch = frappe.db.get_value("Branch", {"cost_center": self.cost_center}, "name")
        je.remark = f"Closure of SWS Loan: {self.name}"
        closing_amount = flt(self.outstanding_principal_amount+self.outstanding_interest_amount)
        je.append(
            "accounts",
            {
                "account": default_payment_account,
                "debit_in_account_currency": closing_amount,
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
                "account": sws_loan_account,
                "credit_in_account_currency": closing_amount,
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
        ss = frappe.db.get_value('SWS Loan Application', frappe.db.get_value("SWS Loan", self.sws_loan_id, "loan_application"), 'salary_structure')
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
            if not frappe.db.exists("Salary Structure", {"name": ss, "employee": self.employee, "is_active": "Yes"}):
                ss = frappe.db.get_value("Salary Structure", { "employee": self.employee, "is_active": "Yes"}, "name")
            if frappe.db.exists("Salary Structure", {"name": ss, "employee": self.employee, "is_active": "Yes"}):
                doc = frappe.get_doc("Salary Structure", ss)
                # for ded in doc.deductions:
                #     if ded.salary_component == self.salary_component and ded.reference_number == self.sws_loan_id:
                #         frappe.db.set_value("Salary Detail", ded.name, "total_outstanding_amount", 0)
                #         frappe.db.set_value("Salary Detail", ded.name, "total_deducted_amount", ded.total_deductible_amount)
                # row = doc.append("deductions",{})
                # row.salary_component        = self.salary_component
                # row.from_date               = self.sanction_date
                # row.to_date                 = self.expiry_date
                # row.amount                  = flt(self.emi)
                # row.default_amount          = flt(self.emi)
                # row.reference_number        = self.name
                # row.ref_docname             = self.name
                # row.total_deductible_amount = flt(self.total_payable_amount)
                # row.total_deducted_amount   = 0
                # row.total_outstanding_amount= flt(self.total_payable_amount)
                # row.total_days_in_month     = 0
                # row.working_days            = 0
                # row.leave_without_pay       = 0
                # row.payment_days            = 0
                # doc.save(ignore_permissions=True)
            else:
                frappe.throw(_("No active salary structure found for employee {0} {1}").format(self.employee, self.employee_name), title="No Data Found")

    def update_loan_status(self):
        # frappe.db.set_value(
        #     'SWS Loan Application',
        #     self.loan_application,
        #     {
        #         'workflow_state': 'Active'
        #     }
        # )
        if self.docstatus == 1:
            frappe.db.set_value('SWS Loan', self.sws_loan_id, 'status', 'Closed')
        elif self.docstatus == 0:
            frappe.db.set_value('SWS Loan', self.sws_loan_id, 'status', 'Closure Requested')
