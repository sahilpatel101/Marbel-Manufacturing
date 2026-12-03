// Copyright (c) 2026, Sanskar Technolab and contributors
// For license information, please see license.txt

frappe.ui.form.on("Marble Manufacturing Settings", {
	setup(frm) {
		["raw_material_warehouse", "factory_warehouse", "wip_warehouse", "fg_warehouse"].forEach((f) =>
			frm.set_query(f, () => ({ filters: { company: frm.doc.company, is_group: 0 } })));
		frm.set_query("additional_cost_account", () => ({ filters: { company: frm.doc.company, is_group: 0 } }));
	},
	refresh(frm) {
		frm.get_field("tools_html").$wrapper.html(`<p class="text-muted">
			${__("Replanning runs automatically on every relevant change and daily. Masters live in standard ERPNext: Workstation (machines), Operation (stages), Designation (skill categories), Employee (workers), Routing / BOM, Work Order, Job Card, Downtime Entry and Quality Inspection. Demo data creates these for the selected company.")}</p>`);
		frm.add_custom_button(__("Run Replanning Now"), () =>
			frappe.call({ method: "marble_manufacturing.planning.replan_now", freeze: true }).then((r) => {
				frappe.msgprint(__("Replanned {0} open orders; {1} at delivery risk.", [r.message.orders, r.message.at_risk]));
				frm.reload_doc();
			}));
		frm.add_custom_button(__("Load Demo Data"), () =>
			frappe.confirm(__("Create demo items, BOMs, employees, stock and Work Orders for {0}?", [frm.doc.company]), () =>
				frappe.call({ method: "marble_manufacturing.setup.demo.create_demo_data", freeze: true,
					freeze_message: __("Creating demo data...") }).then((r) => {
						frappe.msgprint(r.message || __("Done"));
						frm.reload_doc();
					})));
		frm.add_custom_button(__("Capacity Dashboard"), () => frappe.set_route("stone-capacity-dashboard"));
	},
});
