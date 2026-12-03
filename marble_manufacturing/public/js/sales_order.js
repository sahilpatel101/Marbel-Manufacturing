// Vanilla "Create → Work Order" is used for production; this adds the finite-capacity check.
frappe.ui.form.on("Sales Order", {
	refresh(frm) {
		if (frm.doc.docstatus > 1 || ["Closed", "Completed"].includes(frm.doc.status)) return;
		frm.add_custom_button(__("Capacity Feasibility Check"), () => {
			const it = (frm.doc.items || [])[0] || {};
			frappe.new_doc("Capacity Feasibility Check", { customer: frm.doc.customer, project_name: frm.doc.project || frm.doc.customer_name,
				company: frm.doc.company, item_code: it.item_code, qty: it.stock_qty || it.qty, bom_no: it.bom_no,
				required_delivery_date: frm.doc.delivery_date, estimated_revenue: frm.doc.net_total });
		}, __("Create"));
	},
});
