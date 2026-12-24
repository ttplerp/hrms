// Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.ui.form.on('SWS Loan Application', {
	before_workflow_action: function(frm) {
		var message = "";
		if(frm.doc.as_per_eligibility == 1 && frm.doc.special_consideration == 1){
			frappe.throw("Approval cannot be based on both <b>Special Consideration</b> and <b>Eligibility</b>.")
		}
		if((frm.doc.amount_requested != frm.doc.sws_loan_amount) && frm.doc.special_consideration == 0){
			message = "Approve eligible amount only."
		}
		else{
			message = "Are you sure?"
		}

		let action = frm.selected_workflow_action;

		// Show confirmation only for Submit
		if (action !== 'Approve') {
			return;
		}

		frappe.dom.unfreeze();

		return new Promise((resolve, reject) => {
			frappe.confirm(
				message,
				() => resolve(),
				() => reject()
			);
		});
    },
    refresh: function (frm) {
      frappe.call({
          method: "get_default_loan_type",
          doc: frm.doc,
          callback: function (r) {
              frm.set_value("loan_type", r.message)
              frm.refresh_fields()
          }
      })
      if (frm.doc.workflow_state == "Submitted" && frm.doc.existing_loan) {
        frm.add_custom_button(__('Existing SWS Loan'), function () {
				frappe.route_options = {
					"SWS Loan.name": frm.doc.existing_loan,
				};
				frappe.set_route("List", "SWS Loan");
			}, __("View"));
      }
		frm.add_fetch("employee", "company", "company");
		// has_role cond. used to avoid pop-up message on Permission error when normal role opens the loan application
		if (frm.doc.workflow_state == "Ready For Disbursement" && frappe.user.has_role(["SWS Member Secretary"]) && frm.doc.application_type != "Closure") {
		// if (frm.doc.workflow_state == "Draft") {
			frappe.db.get_value("SWS Loan", {"loan_application": frm.doc.name, "docstatus": 1}, "name", (r) => {
				if (Object.keys(r).length === 0) {
					frm.add_custom_button(__('SWS Loan'), function() {
						frm.trigger('create_loan');
					},__('Create'))
				}
			});
		}
		// if(!frm.is_new()){
		// 	frm.set_df_property('years_in_service', 'read_only', 1)
		// }

		// if(frm.doc.docstatus == 0){
		// 	if(frm.doc.workflow_state == 'Waiting for Verification' && frappe.user.has_role(["SWS Assessment User"])) {
		// 		frm.page.clear_primary_action();
		// 		frm.add_custom_button(__("Get Basic Details"),
		// 			function() {
		// 				frm.events.get_basic_details(frm);
		// 			}, __("Activities")
		// 		).addClass("btn-primary");
		// 		frm.add_custom_button(__("Get Eligible Assessment"),
		// 			function() {
		// 				frm.events.get_eligible_assessment(frm);
		// 			}, __("Activities")
		// 		).addClass("btn-primary");
		// 		frm.add_custom_button(__("Calc. EMI"),
		// 			function() {
		// 				frm.events.get_emi_value(frm);
		// 			}, __("Activities")
		// 		).addClass("btn-primary");
		// 	}
		// }

		if (frm.is_new() || frm.doc.workflow_state == "Draft") {
			frm.events.set_editable(frm, 0);
		}
    },

  setup(frm) {
		if(frm.doc.docstatus < 1){
			const dashboard = frm.dashboard;
			const originalAfterRefresh = dashboard.after_refresh.bind(dashboard);

			dashboard.after_refresh = function () {
				originalAfterRefresh();
				dashboard.links_area.body
					.find('.btn-new[data-doctype="SWS Loan"]')
					.addClass("hidden");
			};
			if(frm.doc.docstatus < 1){
				frm.set_value("sc_loan_amount", frm.doc.amount_requested);
				frm.refresh_fields();
			}
		}
	},
	create_loan: function(frm) {
		frappe.model.open_mapped_doc({
			method: 'hrms.sws.doctype.sws_loan_application.sws_loan_application.create_loan',
			frm: frm
		});
	},
	// setup: function(frm) {
	// 	frm.set_query('salary_structure', ()=>{
	// 		return {
	// 			filters: {
	// 				employee: frm.doc.employee
	// 			}
	// 		}
	// 	});
	// },
	employee: function(frm) {
		frm.set_value("salary_structure", "");
		// let nowDate = (new Date()).toISOString().split('T')[0];;
		// console.log('The date: ', nowDate)
		// console.log('The date: ', frm.doc.initial_date_of_appointment)

		// if (!frm.doc.initial_date_of_appointment) return
		// frappe.call({
		// 	method: "calculate_years_between_dates",
		// 	doc: frm.doc,
		// 	args: {"appointment_date": frm.doc.initial_date_of_appointment},
		// 	callback: function(r){
		// 		console.log('year in services: ',r.message)
		// 		frm.set_value("years_in_service", r.message);
		// 		frm.refresh_field("years_in_service");
		// 	}
		// });

	},
	application_type: function(frm) {
		if (frm.doc.application_type === "New") return

		frappe.call({
			method: "hrms.sws.doctype.sws_loan_application.sws_loan_application.get_existing_loan_details",
			args: {
				"existing_loan": frm.doc.existing_loan,
				"posting_date": frm.doc.posting_date
			},
			callback: function(r) {
				if(r.message){
					let data = r.message;
					frm.set_value("outstanding_principal", data['outstanding_principal'] ?? 0);
					frm.set_value("outstanding_interest_accrued", data['outstanding_interest_accrued'] ?? 0);
					frm.set_value("estimated_loan_amount", flt(frm.doc.amount_requested - data['outstanding_principal'] + data['outstanding_interest_accrued']));

					frm.refresh_field("outstanding_principal");
					frm.refresh_field("outstanding_interest_accrued");
					frm.refresh_field("estimated_loan_amount");
				}

			}
		});
	},
	// amount_requested: function(frm) {
	// 	if (!frm.doc.amount_requested) return
	// 	frappe.call({
	// 		method: "check_threshold_amount",
	// 		doc: frm.doc,
	// 		args: {"years_in_service": frm.doc.years_in_service, "amount_requested": frm.doc.amount_requested},
	// 		callback: function(r) {
	// 			console.log(r.message);
	// 			frm.toggle_reqd('purpose_of_the_loan', r.message ?? 0);
	// 			frm.set_value("nature", r.message ? "Special Consideration" : "");
	// 		}
	// 	});
	// },
	calc_eligibility: function(frm) {
		// alert(`Employee: ${frm.doc.employee}`);
		frappe.call({
			method: "get_eligible_assessment",
			doc: frm.doc,
			args: {"employee": frm.doc.employee},
			callback: function(r){
				// console.log(r.message);
				let data = r.message;
				frm.set_value("gross_salary", data['gross_salary']);
				frm.set_value("statutory_deductions", data['statutory_deduction']);
				frm.set_value("net_take_home_pay", data['net_take_home_pay']);
				frm.set_value("take_home_pay", data['take_home_pay']);
				frm.set_value("amount_for_loans_payment", data['amount_for_loans_payment']);
				frm.set_value("loans_and_payments_amount", data['loans_and_payments_amount']);
				frm.set_value("eligible_repayment_amount", data['salary_eligible_for_repayment_amount']);
				/* referesh_field for Save button to appear */
				frm.refresh_field("gross_salary");
				frm.refresh_field("statutory_deductions");
				frm.refresh_field("net_take_home_pay");
				frm.refresh_field("take_home_pay");
				frm.refresh_field("amount_for_loans_payment");
				frm.refresh_field("loans_and_payments_amount");
				frm.refresh_field("eligible_repayment_amount");
			}
		});
	},
	get_emi_value: function(frm) {
		frappe.call({
			method: "get_emi_value",
			doc: frm.doc,
			args: {"loan_amount": frm.doc.amount_requested},
			callback: function(r) {
				if(r.message){
					let data = r.message;
					console.log(data);
					frm.set_value("repayment_term", data['repayment_term']);
					frm.set_value("interest_rate", data['interest_rate']);
					frm.set_value("amount_eligible_asper_service", data['amount_eligible_asper_service']);
					frm.set_value("emi", data['emi_amount']);
					frm.refresh_field("emi");
					frm.refresh_field("amount_eligible_asper_service");
					frm.refresh_field("repayment_term");
					frm.refresh_field("interest_rate");
				}
			}
		});
	},
	sws_loan_amount: function(frm) {
		if (!frm.doc.sws_loan_amount) {
			frm.set_value("monthly_loan_installment", 0);
			return;
		}

		frappe.call({
			method: "get_emi_value",
			doc: frm.doc,
			args: {"loan_amount": frm.doc.sws_loan_amount},
			callback: function(r) {
				if(r.message){
					let data = r.message;
					frm.set_value("monthly_loan_installment", data['emi_amount']);
					frm.refresh_field("monthly_loan_installment");
				}
			}
		});
	},
	sc_loan_amount: function(frm) {
		var loan_amount = frm.doc.sc_loan_amount
		if(!loan_amount){
			loan_amount = frm.doc.sws_loan_amount
		}
		frappe.call({
			method: "get_emi_value",
			doc: frm.doc,
			args: {"loan_amount": loan_amount},
			callback: function(r) {
				if(r.message){
					let data = r.message;
					frm.set_value("monthly_loan_installment", data['emi_amount']);
					frm.refresh_field("monthly_loan_installment");
				}
			}
		});
	},
	as_per_eligibility: function(frm) {
		if(frm.doc.as_per_eligibility == 1){
			var loan_amount = frm.doc.sws_loan_amount
			frappe.call({
				method: "get_emi_value",
				doc: frm.doc,
				args: {"loan_amount": loan_amount},
				callback: function(r) {
					if(r.message){
						let data = r.message;
						frm.set_value("monthly_loan_installment", data['emi_amount']);
						frm.refresh_field("monthly_loan_installment");
					}
				}
			});
		}

	},
	special_consideration: function(frm) {
		if(frm.doc.special_consideration == 1){
			var loan_amount = frm.doc.sc_loan_amount
			if(!loan_amount){
				loan_amount = frm.doc.sws_loan_amount
			}
			frappe.call({
				method: "get_emi_value",
				doc: frm.doc,
				args: {"loan_amount": loan_amount},
				callback: function(r) {
					if(r.message){
						let data = r.message;
						frm.set_value("monthly_loan_installment", data['emi_amount']);
						frm.refresh_field("monthly_loan_installment");
					}
				}
			});
		}

	},
	// get_basic_details: function(frm) {
	// 	frappe.call({
	// 		method: "get_basic_details",
	// 		doc: frm.doc,
	// 		args: {"employee": frm.doc.employee, "years_in_service": frm.doc.years_in_service},
	// 		callback: function(r) {
	// 			console.log(r.message);
	// 			let data = r.message;
	// 			frm.set_value("repayment_term", data['repayment_terms']);
	// 			frm.set_value("interest_rate", data['rate']);
	// 			frm.set_value("amount_eligible_asper_service", data['eligible_loan_amount']);
	// 			frm.refresh_field("eligible_loan_amount");
	// 		}
	// 	});
	// },
	loan_type: function(frm) {
		frm.events.validate_repayment_term_years(frm);
	},
	repayment_term_years: function(frm) {
		frm.events.validate_repayment_term_years(frm);
	},
	// Default the repayment term to the loan type's tenure when empty,
	// and cap it at the tenure when the user enters a larger value.
	validate_repayment_term_years: function(frm) {
		if (frm.doc.docstatus !== 0 || !frm.doc.loan_type) return;

		frappe.db.get_value("SWS Loan Type", frm.doc.loan_type, "tenure", (r) => {
			const tenure = flt(r && r.tenure);
			if (!tenure) return;

			const entered = flt(frm.doc.repayment_term_years);
			if (!entered) {
				frm.set_value("repayment_term_years", String(tenure));
			} else if (entered > tenure) {
				frappe.msgprint(__("Repayment Term ({0} years) cannot exceed the tenure of {1} years for Loan Type {2}. It has been set to {1}.",
					[entered, tenure, frm.doc.loan_type]));
				frm.set_value("repayment_term_years", String(tenure));
			}
		});
	},
	recovery_start_date: function(frm) {
		frappe.call({
			method: "get_recovery_end_date",
			doc: frm.doc,
			callback: function(r) {
				frm.refresh_field("recovery_end_date");
			}
		})
	},
	set_editable: function (frm, editable) {
		// no permission
		console.log(frm.perm[0])
		if (editable && !frm.perm[0].write) return;
		const commonFields = ["employee", "posting_date", "amount_requested", "purpose_of_the_loan", "cell_phone", "application_type", "loan_type", "is_old_loan", "old_loan_id"]
		$.each(frm.fields_dict, function(fieldname) {
			if (commonFields.includes(fieldname)){
				frm.toggle_display(fieldname, !editable)
				frm.set_df_property(fieldname, "read_only", editable);
			} else {
				// frm.toggle_display(fieldname, editable)
				frm.set_df_property(fieldname, "read_only", !editable);
			}
		});

	},
});
