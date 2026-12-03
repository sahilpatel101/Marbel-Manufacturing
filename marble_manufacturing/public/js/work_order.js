// Stone-factory additions on the vanilla Work Order form.
frappe.ui.form.on("Work Order", {
	refresh(frm) {
		if (frm.is_new()) return;
		const d = frm.doc;
		if (d.mm_delivery_risk) {
			frm.dashboard.set_headline_alert(`<div class="text-danger">${__("Delivery at risk")}: ${frappe.utils.escape_html(d.mm_schedule_remarks || "")}</div>`);
		} else if (d.mm_expected_completion) {
			frm.dashboard.set_headline_alert(`<div class="text-success">${__("Finite-capacity completion")}: ${frappe.datetime.str_to_user(d.mm_expected_completion)}</div>`);
		}
		if (d.docstatus < 2 && !["Completed", "Closed"].includes(d.status)) {
			frm.add_custom_button(__("Material Availability"), () => show_availability(frm), __("Stone Planning"));
			frm.add_custom_button(__("Capacity Feasibility Check"), () =>
				frappe.new_doc("Capacity Feasibility Check", { production_order: d.name, company: d.company,
					planned_start_date: frappe.datetime.get_today(), required_delivery_date: d.expected_delivery_date }), __("Stone Planning"));
		}
		if (d.docstatus < 2 && !d.use_multi_level_bom && !["Completed", "Closed"].includes(d.status)) {
			frm.add_custom_button(__("Create Sub-Assembly Work Orders"), () =>
				frappe.call({ method: "marble_manufacturing.api.make_sub_assembly_work_orders", args: { work_order: d.name }, freeze: true })
					.then((r) => {
						if ((r.message || []).length) {
							frappe.show_alert({ message: __("Created {0}", [r.message.join(", ")]), indicator: "green" });
							frappe.set_route("List", "Work Order", { mm_parent_work_order: d.name });
						}
					}), __("Stone Planning"));
		}
		if (d.mm_parent_work_order) {
			frm.dashboard.add_comment(__("Sub-assembly for {0}: the parent order is scheduled after this one finishes.",
				[`<a href="/desk/work-order/${encodeURIComponent(d.mm_parent_work_order)}">${d.mm_parent_work_order}</a>`]), "blue", true);
		}
		frm.add_custom_button(__("Sub-Assembly Orders"), () =>
			frappe.set_route("List", "Work Order", { mm_parent_work_order: d.name }), __("Stone Planning"));
		frm.add_custom_button(__("Capacity Dashboard"), () => frappe.set_route("stone-capacity-dashboard"), __("Stone Planning"));
		if (d.mm_quality_inspection) {
			frm.add_custom_button(__("Quality Inspection"), () => frappe.set_route("Form", "Quality Inspection", d.mm_quality_inspection), __("Stone Planning"));
		}
		if (d.mm_standard_material_value) {
			const fmt = (v) => format_currency(v, frappe.defaults.get_default("currency"));
			const over = d.mm_wastage_variance_value > 0.5;
			frm.dashboard.add_comment(__("Wastage {0}% (planned {1}%): {2} vs planned {3} → variance {4}. Scrap recovered {5}.",
				[flt(d.mm_actual_wastage_percent, 2), flt(d.mm_wastage_percent), fmt(d.mm_actual_wastage_value),
					fmt(d.mm_planned_wastage_value), fmt(d.mm_wastage_variance_value), fmt(d.mm_scrap_recovered_value)]),
				over ? "red" : "green", true);
			frm.add_custom_button(__("Wastage Analysis"), () =>
				frappe.set_route("query-report", "Wastage Analysis", { work_order: d.name }), __("Stone Planning"));
		}
	},
});

function show_availability(frm) {
	frappe.call({ method: "marble_manufacturing.api.material_availability", args: { work_order: frm.doc.name } }).then((r) => {
		const rows = r.message || [];
		const f = (v) => format_number(v, null, 2);
		const short = rows.some((x) => x.shortage > 0);
		const html = `<table class="table table-bordered table-sm"><thead><tr>
			<th>${__("Item")}</th><th class="text-right">${__("BOM Qty")}</th><th class="text-right">${__("Wastage")}</th>
			<th class="text-right">${__("Required")}</th><th class="text-right">${__("Transferred")}</th>
			<th class="text-right">${__("At Source")}</th><th class="text-right">${__("Shortage")}</th></tr></thead><tbody>
			${rows.map((x) => `<tr><td>${frappe.utils.escape_html(x.item_code)}<div class="small text-muted">${frappe.utils.escape_html(x.source_warehouse || "")}</div></td>
				<td class="text-right">${f(x.bom_qty)}</td><td class="text-right">${f(x.wastage_qty)}</td><td class="text-right">${f(x.required_qty)} ${x.uom}</td>
				<td class="text-right">${f(x.transferred_qty)}</td><td class="text-right">${f(x.available_at_source)}</td>
				<td class="text-right ${x.shortage > 0 ? "text-danger" : "text-success"}">${x.shortage > 0 ? f(x.shortage) : "✓"}</td></tr>`).join("")}
			</tbody></table>`;
		const dlg = new frappe.ui.Dialog({ title: __("Material Availability"), size: "large",
			fields: [{ fieldtype: "HTML", options: html }],
			primary_action_label: short ? __("Create Material Request for Shortage") : __("Close"),
			primary_action() {
				dlg.hide();
				if (!short) return;
				frappe.call({ method: "marble_manufacturing.api.make_shortage_material_request", args: { work_order: frm.doc.name } })
					.then((m) => frappe.set_route("Form", "Material Request", m.message));
			} });
		dlg.show();
	});
}
