// Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.ui.form.on('SWS Loan', {
	refresh: function(frm) {
		if (frm.doc.docstatus == 1 && frappe.user.has_role(["SWS Member Secretary"]) && (frm.doc.status != "Closed") && frm.doc.closure_application_submitted) {
		// if (frm.doc.workflow_state == "Draft") {
			frm.add_custom_button("Close SWS Loan", function() {
				// make_accounting_entry(frm);
				frm.trigger('close_loan');
			}).addClass("btn-primary");
		}
	},
	onload: function(frm){
		if(frm.doc.__islocal){
			frappe.db.get_value('Company', {'name': frm.doc.company}, 'company_cost_center', (r) => {
			if (r && r.company_cost_center) {
				frm.set_value('cost_center', r.company_cost_center);
				frm.refresh_field("cost_center");
			}
		});
		}
	},
	sanction_date: function(frm) {
		if (!frm.doc.sanction_date) {
			frm.set_value('expiry_date', null);
		}

		let expiry_date = frappe.datetime.add_months(frm.doc.sanction_date, frm.doc.repayment_term);
		expiry_date = moment(expiry_date).endOf('month').format('YYYY-MM-DD');

		frm.set_value('expiry_date', expiry_date);
	},
	close_loan: function(frm) {
		var remaining_days = 0
		var interest_amount = 0
		var outstanding_principal = 0
		frappe.call({
			method: "calculate_closing_interest",
			doc: frm.doc,
			args: {
				closing_date: frappe.datetime.nowdate()
			},
			callback: function(r){
				remaining_days = r.message[0];
				interest_amount = r.message[1];
				outstanding_principal = r.message[2];
				let d = new frappe.ui.Dialog({
					title: __('Close Loan'),
					fields: [
						{
							label: __('Closing Reason'),
							fieldname: 'closing_reason',
							fieldtype: 'Data',
							reqd: 1 // Makes the field mandatory
						},
						{
							label: __('Closing Date'),
							fieldname: 'closing_date',
							fieldtype: 'Date',
							default: frappe.datetime.nowdate(),
							reqd: 1,
							onchange: function() {
								let closing_date = d.get_value('closing_date');
								if (closing_date) {
									frappe.call({
										method: "calculate_closing_interest",
										doc: frm.doc,
										args: {
											closing_date: closing_date
										},
										callback: function(r) {
											if (r.message !== undefined) {
												// Dynamically update another field inside the dialog
												d.set_value('interest_amount', r.message[1]);
												d.set_value('outstanding_principal', r.message[2]);
												d.set_value('loan_closure_amount', r.message[1]+r.message[2]);
												d.set_value('days', r.message[0]);
											}
										}
									});
								}
							}
						},
						{
							label: __('Outstanding Principal Amount'),
							fieldname: 'outstanding_principal',
							fieldtype: 'Currency',
							reqd: 1,
							read_only: 1,
							default: outstanding_principal
						},
						{
							label: __(''),
							fieldname: 'cb_01',
							fieldtype: 'Column Break'
						},
						{
							label: __('Days(Interest Calculation)'),
							fieldname: 'days',
							fieldtype: 'Int',
							reqd: 1,
							read_only: 1,
							default: remaining_days
						},
						{
							label: __('Interest Amount'),
							fieldname: 'interest_amount',
							fieldtype: 'Currency',
							read_only: 1,
							default: interest_amount,
						},
						{
							label: __('Loan Closure Amount'),
							fieldname: 'loan_closure_amount',
							fieldtype: 'Currency',
							reqd: 1,
							read_only: 1,
							default: outstanding_principal+interest_amount
						},
					],
					primary_action_label: __('Proceed'),
					primary_action(values) {
						// Close the dialog box
						d.hide();
						// Pass the dialog field values via args to open_mapped_doc
						frappe.model.open_mapped_doc({
							method: 'hrms.sws.doctype.sws_loan.sws_loan.close_loan',
							frm: frm,
							args: {
								closing_reason: values.closing_reason,
								closing_date: values.closing_date,
                interest_amount: values.interest_amount,
                outstanding_principal: values.outstanding_principal,
								days: values.days
							}
						});
					}
				});
				d.show();
			}
		})
	},
});
