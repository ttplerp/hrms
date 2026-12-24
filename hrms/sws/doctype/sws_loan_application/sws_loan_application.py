# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

from math import ceil

import frappe
from frappe.model.document import Document
from frappe import _, qb
from frappe.query_builder import AliasedQuery, Criterion, Table
from frappe.query_builder.utils import DocType
from frappe.utils import flt,nowdate,date_diff,getdate, get_last_day, add_days, add_months
from frappe.model.mapper import get_mapped_doc
# from erpnext.custom_workflow import notify_workflow_states

class SWSLoanApplication(Document):
    def validate(self):
        self.validate_sws_loan_exist()
        self.get_missing_details()
        self.validate_data()
        if self.workflow_state == "Draft":
	        self.check_special_consideration()
        # self.get_all_details()
        # self.update_status()
        self.workflow_action()
        # if self.docstatus != 1:
        #     notify_workflow_states(self)

    def on_cancel(self):
        if self.application_type == "Closure" and self.existing_loan:
            frappe.db.set_value("SWS Loan", self.existing_loan, "closure_application_submitted", 0);
        # notify_workflow_states(self)
    def on_submit(self):
        for d in ('sws_loan_amount', 'monthly_loan_installment'):
            if not self.get(d) and self.application_type != "Closure":
                frappe.throw(f"Value required for {self.meta.get_label(d)}")
        if self.as_per_eligibility == 0 and self.special_consideration == 0 and self.application_type != "Closure":
            frappe.throw("Please tick whether approval is based on Eligibility or Special Consideration")
        if self.application_type == "Closure" and self.existing_loan:
            frappe.db.set_value("SWS Loan", self.existing_loan, "closure_application_submitted", 1);
        # if flt(self.amount_requested) != flt(self.sws_loan_amount) and self.as_per_eligibility == 1:
        #     frappe.throw("Eligible SWS Loan Amount and Requested SWS Loan Amount does not match. Please check again.")
        notify_workflow_states(self)


    # def update_status(self):
    #     if self.workflow_state == "Ready for Disbursement":
    #         self.status = "Approved"
    #     if self.workflow_state == "Draft":
    #         self.status = "Open"

    def get_missing_details(self):
        self.years_in_service = self.calculate_years_between_dates(self.initial_date_of_appointment)

        if not self.salary_structure:
            ss = frappe.get_value("Salary Structure", {"employee": self.employee, "is_active": "Yes"}, "name")
            self.salary_structure = ss

    def check_special_consideration(self):
        if self.special_consideration == 1 and not self.special_attachment:
            frappe.throw("Please attach document for special consideration")
        elif self.special_consideration == 0 and self.special_attachment:
            frappe.throw("Please remove attachment if special consideration is not granted")

    def workflow_action(self):
        action = frappe.request.form.get("action")

        if action == "Verify" and self.sws_loan_amount <= 0:
            frappe.throw(f"Loan Amount as per eligibilty is missing. Please enter the loan amount before verifying.")
        if action == "Apply" and (self.existing_loan and self.application_type == "New"):
            frappe.throw(f"Employee {self.employee} has an existing loan {self.existing_loan}. Cannot apply for New loan, consider to select Refinance in Application Type.")

        if action == "Apply" and self.application_type == "Refinance":
            frappe.msgprint("Refinance once done, cannot be reverted back to earlier loan application. Please proceed with caution.")


    # def get_all_details(self):
    #     basic_details = self.get_basic_details(self.employee, self.years_in_service)
    #     if basic_details:
    #         self.repayment_term = basic_details.get("repayment_terms")
    #         self.interest_rate = basic_details.get("rate")
    #         self.amount_eligible_asper_service = basic_details.get("eligible_loan_amount")

        # eligible_assessment = self.get_eligible_assessment(self.employee)
        # if eligible_assessment:
        #     self.gross_salary = eligible_assessment.get("gross_salary")
        #     self.statutory_deductions = eligible_assessment.get("statutory_deduction")
        #     self.net_take_home_pay = eligible_assessment.get("net_take_home_pay")
        #     self.take_home_pay = eligible_assessment.get("take_home_pay")
        #     self.amount_for_loans_payment = eligible_assessment.get("amount_for_loans_payment")
        #     self.loans_and_payments_amount = eligible_assessment.get("loans_and_payments_amount")
        #     self.eligible_repayment_amount = eligible_assessment.get("salary_eligible_for_repayment_amount")

        # emi_amount = self.get_emi_value(self.amount_requested)
        # if emi_amount:
        #     self.emi = emi_amount

    def validate_data(self):
        if flt(self.sws_loan_amount) > flt(self.amount_eligible_asper_service) and not self.special_consideration:
            frappe.throw(f"Requested loan amount {self.sws_loan_amount} is greater than eligible loan amount {self.amount_eligible_asper_service}. Please set special consideration.")

        # if self.application_type == "Refinance" and flt(self.sws_loan_amount) > flt(self.estimated_loan_amount):
        #     pass

    def validate_sws_loan_exist(self):
        sws_loan_exist = frappe.get_value("SWS Loan", {"employee": self.employee, "status": ("not in", ["Closed", "Refinanced", "Closure Requested"]), "name": ("!=", self.name), "loan_type": self.loan_type, "docstatus": 1}, "name")
        if sws_loan_exist and not self.existing_loan:
            self.existing_loan = sws_loan_exist
            loan_dtl = get_existing_loan_details(sws_loan_exist, self.posting_date)
            self.outstanding_principal = loan_dtl.get("outstanding_principal")
            self.outstanding_interest_accrued = loan_dtl.get("outstanding_interest_accrued")
            self.estimated_loan_amount = flt(self.amount_requested) - loan_dtl.get("outstanding_principal") + loan_dtl.get("outstanding_interest_accrued")
        if self.application_type in ("Refinance", "Closure") and not sws_loan_exist:
            frappe.throw("No existing loan to refinance or close.")


    def get_salarydetails(self, employee):
        SalaryStructure = DocType("Salary Structure")
        SalaryDetail = DocType("Salary Detail")

        eligible_assessment_query = (
            frappe.qb
            .from_(SalaryStructure)
            .join(SalaryDetail)
            .on(SalaryDetail.parent == SalaryStructure.name)
            .select(
                SalaryStructure.name,
                SalaryStructure.employee,
                SalaryDetail.amount,
                SalaryDetail.salary_component_type,
                SalaryDetail.salary_component,
                SalaryDetail.from_date,
                SalaryDetail.to_date,
            )
            .where(SalaryStructure.employee == employee)
        )

        return eligible_assessment_query.run(as_dict=1)
    @frappe.whitelist()
    def get_default_loan_type(self):
        default_loan_type = frappe.db.get_value("SWS Loan Type", {"default": 1}, "name")
        return default_loan_type
    ## salary structure details
    @frappe.whitelist()
    def get_eligible_assessment(self, employee):
        StatutoryDeduction = NetTakeHomePay = TakeHomePay = AmountForLoansPayment = LoansAndPaymentsAmount = EligibleRepaymentAmount = 0
        GrossSalary = frappe.get_value("Salary Structure", {"employee": employee, "is_active": "Yes", "name": self.salary_structure}, "total_earning")

        salary_details = self.get_salarydetails(employee)
        for d in salary_details:
            if d.salary_component in ('GIS', 'SWS', 'PF', 'Health Contribution'):
                StatutoryDeduction = round(StatutoryDeduction) + round(d.amount)
            if d.salary_component in ('Salary Advance Deductions', 'Financial Institution Loan(Others)'):
                LoansAndPaymentsAmount = round(LoansAndPaymentsAmount) + round(d.amount)

        NetTakeHomePay = round(GrossSalary) - round(StatutoryDeduction)

        #30% take home pay
        TakeHomePay = round(NetTakeHomePay * 30 * 0.01)
        #70% loans & payments
        AmountForLoansPayment = round(NetTakeHomePay * 70 * 0.01)

        EligibleRepaymentAmount = round(AmountForLoansPayment) - round(LoansAndPaymentsAmount)

        return {
            'gross_salary':GrossSalary,
            'statutory_deduction':StatutoryDeduction,
            'net_take_home_pay':NetTakeHomePay,
            'take_home_pay':TakeHomePay,
            'amount_for_loans_payment':AmountForLoansPayment,
            'loans_and_payments_amount':LoansAndPaymentsAmount,
            'salary_eligible_for_repayment_amount':EligibleRepaymentAmount
        }

        # frappe.throw("<pre>{}</pre>".format(frappe.as_json(salary_details)))
    @frappe.whitelist()
    def get_emi_value(self, loan_amount=0):
        """ get basic details """
        if loan_amount > 0:
            emi_details = self.set_emi_details()
            # frappe.throw(f"{emi_details['interest_rate']} - {emi_details['repayment_term']} - {emi_details['amount_eligible_asper_service']}")
            emi_amount = 0
            principle_amount = flt(loan_amount)
            # rate = 6% = 0.005 per month [0.06/12]
            rate = flt(emi_details['interest_rate']) * 0.01 / 12
            n = flt(emi_details['repayment_term'])

            common_value = flt((1 + rate)**n, 5)
            calc_numerator = principle_amount * rate * common_value
            calc_denominator = flt(common_value - 1, 5)

            emi_amount = calc_numerator / calc_denominator
            # frappe.throw(f"{calc_numerator} - {calc_denominator} - {emi_amount}")
            emi_amount = ceil(emi_amount / 10) * 10

            return {
                "emi_amount": flt(emi_amount, 2),
                "interest_rate": flt(emi_details['interest_rate']),
                "repayment_term": flt(emi_details['repayment_term']),
                "amount_eligible_asper_service": flt(emi_details['amount_eligible_asper_service'])
            }

    @frappe.whitelist()
    def set_emi_details(self):
        years_in_service = flt(self.years_in_service)
        tenure = flt(frappe.get_value("SWS Loan Type", self.loan_type, "tenure"))
        term_years = flt(self.repayment_term_years)
        # use the loan type's tenure when no term is given or the given term exceeds it
        if not term_years or term_years > tenure:
            term_years = tenure
        repayment_term = term_years * 12
        interest_rate = flt(frappe.get_value("SWS Loan Type", self.loan_type, "interest_rate"))

        eligible_loan_amount = 0
        for d in frappe.get_all("SWS Loan Limit", filters={"parent": self.loan_type}, fields=["*"]):
            if flt(years_in_service) <= flt(d.to_year) and flt(d.from_year) == 0:
                eligible_loan_amount = flt(d.limit_amount)
            elif flt(years_in_service) >= flt(d.from_year) and flt(years_in_service) <= flt(d.to_year):
                eligible_loan_amount = flt(d.limit_amount)
            elif flt(years_in_service) >= flt(d.from_year) and flt(d.to_year) == 0:
                eligible_loan_amount = flt(d.limit_amount)

        return {
            "amount_eligible_asper_service": eligible_loan_amount,
            "repayment_term": repayment_term,
            "interest_rate": interest_rate
        }

    @frappe.whitelist()
    def get_eligible_amount(self):
        years_in_service = flt(self.years_in_service)

        repayment_term = flt(frappe.get_value("SWS Loan Type", self.loan_type, "tenure")) * 12
        interest_rate = flt(frappe.get_value("SWS Loan Type", self.loan_type, "interest_rate"))

        eligible_loan_amount = 0
        for d in frappe.get_all("SWS Loan Limit", filters={"parent": self.loan_type}, fields=["*"]):
            if flt(years_in_service) <= flt(d.to_year) and flt(d.from_year) == 0:
                eligible_loan_amount = flt(d.limit_amount)
            elif flt(years_in_service) >= flt(d.from_year) and flt(years_in_service) <= flt(d.to_year):
                eligible_loan_amount = flt(d.limit_amount)
            elif flt(years_in_service) >= flt(d.from_year) and flt(d.to_year) == 0:
                eligible_loan_amount = flt(d.limit_amount)

        return {
            "amount_eligible_asper_service": eligible_loan_amount,
            "repayment_term": repayment_term,
            "interest_rate": interest_rate
        }

    @frappe.whitelist()
    def calculate_years_between_dates(self, appointment_date):
        if not appointment_date:
            frappe.throw(f"Initial Date of Appointment is missing.")

        return flt(date_diff(nowdate(), getdate(appointment_date))/365, 1)

    @frappe.whitelist()
    def get_recovery_end_date(self):
        if not self.repayment_term:
            frappe.throw(f"Repayment Term is missing.")
        self.recovery_end_date = get_last_day(add_months(self.recovery_start_date, self.repayment_term))


@frappe.whitelist()
def create_loan(source_name, target_doc=None, submit=0):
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

        # target_doc.mode_of_payment = account_details.mode_of_payment
        # target_doc.payment_account = account_details.payment_account
        # target_doc.loan_account = account_details.loan_account
        # target_doc.interest_income_account = account_details.interest_income_account
        # target_doc.penalty_income_account = account_details.penalty_income_account
        target_doc.loan_application = source_name
        target_doc.loan_amount = source_doc.sws_loan_amount if source_doc.special_consideration == 0 else source_doc.sc_loan_amount
        target_doc.emi = source_doc.monthly_loan_installment
        target_doc.posting_date = nowdate()

    doclist = get_mapped_doc(
        "SWS Loan Application",
        source_name,
        {
            "SWS Loan Application": {
                "doctype": "SWS Loan",
                "field_map": {
                    "application_type": "application_type",
                    "existing_loan": "existing_loan",
                    "outstanding_principal": "outstanding_principal",
                    "outstanding_interest_accrued": "outstanding_interest_accrued",
                    "estimated_loan_amount": "new_loan_amount",
                },
                "validation": {"docstatus": ["=", 1]},
                "postprocess": update_accounts,
            }
        },
        target_doc,
    )

    if submit:
        doclist.submit()

    return doclist

@frappe.whitelist()
def get_existing_loan_details(existing_loan=None, posting_date=None):
    if existing_loan and posting_date:
        sws_loan = str(existing_loan)

        principal_balance, start_date, payment_date = frappe.get_value("SWS Repayment Schedule", {"parent": str(sws_loan), "start_date": ["<=", getdate(posting_date)], "payment_date": [">=", getdate(posting_date)]}, ["principal_amount", "start_date", "payment_date"])

        # frappe.throw(f"Principal Balance: {principal_balance}, Start Date: {start_date}, Payment Date: {payment_date}")

        interest_accrual = frappe.db.sql("select sum(interest_amount) from `tabSWS Interest Accrual` where sws_loan = %s and posting_date between %s and %s", (sws_loan, getdate(start_date), getdate(payment_date)))[0][0]

        return {
            "outstanding_principal": flt(principal_balance, 2),
            "outstanding_interest_accrued": flt(interest_accrual, 2),
        }

@frappe.whitelist()
def get_emi_amount(self, loan_amount=0):
    """ get basic details """
    if loan_amount > 0:
        emi_details = self.set_emi_details()
        # frappe.throw(f"{emi_details['interest_rate']} - {emi_details['repayment_term']} - {emi_details['amount_eligible_asper_service']}")
        emi_amount = 0
        principle_amount = flt(loan_amount)
        # rate = 6% = 0.005 per month [0.06/12]
        rate = flt(emi_details['interest_rate']) * 0.01 / 12
        n = flt(emi_details['repayment_term'])

        common_value = flt((1 + rate)**n, 5)
        calc_numerator = principle_amount * rate * common_value
        calc_denominator = flt(common_value - 1, 5)

        emi_amount = calc_numerator / calc_denominator
        # frappe.throw(f"{calc_numerator} - {calc_denominator} - {emi_amount}")
        emi_amount = ceil(emi_amount / 10) * 10

        return flt(emi_amount,2)

@frappe.whitelist()
def get_permission_query_conditions(user):
    if not user: user = frappe.session.user
    user_roles = frappe.get_roles(user)

    if user == "Administrator":
        return
    if "HR User" in user_roles or "HR Manager" in user_roles or "Accounts User" in user_roles or "Accounts Manager" in user_roles or "System Manager" in user_roles:
        return

    return """(
        `tabSWS Loan Application`.owner = '{user}'
        or
        exists(select 1
                from `tabEmployee`
                where `tabEmployee`.name = `tabSWS Loan Application`.employee
                and `tabEmployee`.user_id = '{user}')

    )""".format(user=user)
