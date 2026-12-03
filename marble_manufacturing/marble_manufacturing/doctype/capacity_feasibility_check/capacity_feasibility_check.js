// Copyright (c) 2026, Sanskar Technolab and contributors
// For license information, please see license.txt

const RATING = {
	GREEN: ["#d8eedc", "#1e6b33", __("Feasible with current resources")],
	YELLOW: ["#fff1c2", "#7a5a00", __("Feasible with overtime / additional shift")],
	ORANGE: ["#fbdcc4", "#9a4a00", __("Feasible with additional temporary resources")],
	RED: ["#f6d3d3", "#a11d1d", __("Additional machinery / outsourcing required, or not feasible")],
};

frappe.ui.form.on("Capacity Feasibility Check", {
	setup(frm) {
		frm.set_query("production_order", () => ({ filters: { docstatus: ["<", 2], status: ["in", ["Draft", "Not Started", "In Process"]] } }));
		frm.set_query("bom_no", () => ({ filters: { is_active: 1, docstatus: 1, item: frm.doc.item_code || undefined, with_operations: 1 } }));
	},
	refresh(frm) {
		render_summary(frm);
		if (frm.is_new()) return;
		frm.add_custom_button(__("Run Feasibility Check"), () => {
			const go = () => frm.call({ method: "run_check", doc: frm.doc, freeze: true,
				freeze_message: __("Simulating factory capacity...") }).then(() => frm.reload_doc());
			frm.is_dirty() ? frm.save().then(go) : go();
		}).addClass("btn-primary");
		if (frm.doc.result_rating && frm.doc.decision === "Pending") {
			frm.add_custom_button(__("Accept Project"), () => decide(frm, "Accepted"), __("Decision"));
			frm.add_custom_button(__("Reject Project"), () => decide(frm, "Rejected"), __("Decision"));
		}
		if (frm.doc.created_production_order) {
			frm.add_custom_button(__("Open Work Order"), () =>
				frappe.set_route("Form", "Work Order", frm.doc.created_production_order));
		}
	},
	production_order(frm) {
		if (!frm.doc.production_order) return;
		frappe.db.get_doc("Work Order", frm.doc.production_order).then((wo) => {
			frm.set_value({ project_name: wo.mm_project_site || wo.project || wo.name, company: wo.company,
				item_code: wo.production_item, qty: wo.qty, bom_no: wo.bom_no, wastage_percent: wo.mm_wastage_percent,
				required_delivery_date: wo.expected_delivery_date, priority: wo.mm_priority });
		});
	},
	item_code(frm) {
		if (!frm.doc.item_code) return;
		frappe.db.get_value("Item", frm.doc.item_code, "default_bom").then((r) => {
			if (r.message && r.message.default_bom) frm.set_value("bom_no", r.message.default_bom);
		});
	},
});

function decide(frm, decision) {
	const opts = (frm.doc.scenarios || []).map((s) => s.scenario);
	frappe.prompt([
		{ fieldname: "scenario", fieldtype: "Select", label: __("Approved Scenario"), options: opts,
			default: (frm.doc.scenarios || []).find((s) => s.feasible)?.scenario, depends_on: `eval:${decision === "Accepted"}` },
		{ fieldname: "remarks", fieldtype: "Small Text", label: __("Remarks") },
	], (v) => frm.call({ method: "record_decision", doc: frm.doc, args: { decision, scenario: v.scenario, remarks: v.remarks } })
		.then((r) => {
			frm.reload_doc();
			if (r.message) frappe.show_alert({ message: __("Work Order {0} created / confirmed (Category A)", [r.message]), indicator: "green" });
		}), decision === "Accepted" ? __("Accept Project") : __("Reject Project"));
}

function render_summary(frm) {
	const f = frm.get_field("summary_html");
	if (!f) return;
	const d = frm.doc;
	if (!d.result_rating) {
		f.$wrapper.html(`<div class="text-muted">${__("Save, then click <b>Run Feasibility Check</b>.")}</div>`);
		return;
	}
	const [bg, fg, meaning] = RATING[d.result_rating] || RATING.RED;
	const q = (ok, text) => `<li style="margin:3px 0">${ok ? "✅" : "❌"} ${text}</li>`;
	const date = (x) => (x ? frappe.datetime.str_to_user(x) : __("beyond horizon"));
	f.$wrapper.html(`
		<div style="border-radius:10px;padding:14px 18px;background:${bg};color:${fg};margin-bottom:12px">
			<div style="font-size:12px;letter-spacing:.08em;font-weight:600">${d.result_rating}</div>
			<div style="font-size:20px;font-weight:700">${frappe.utils.escape_html(d.result || "")}</div>
			<div style="opacity:.85">${meaning}</div>
		</div>
		<div class="row">
			<div class="col-md-6"><ol style="padding-left:18px">
				${q(d.material_ok, __("Do we have sufficient material?"))}
				${q(d.machine_ok, __("Do we have sufficient machine capacity?"))}
				${q(d.labour_ok, __("Do we have sufficient skilled manpower?"))}
				${q(d.delivery_ok, __("Can we meet the requested delivery date ({0})?", [date(d.required_delivery_date)]))}
			</ol></div>
			<div class="col-md-6">
				<div><span class="text-muted">${__("Completion with current resources")}:</span> <b>${date(d.expected_completion_date)}</b></div>
				<div><span class="text-muted">${__("Best achievable completion")}:</span> <b>${date(d.revised_delivery_date)}</b></div>
				${d.bottleneck ? `<div><span class="text-muted">${__("Bottleneck")}:</span> <b style="color:#a11d1d">${frappe.utils.escape_html(d.bottleneck)}</b></div>` : ""}
				<div style="margin-top:6px"><span class="text-muted">${__("5. Best corrective action")}:</span><br>${frappe.utils.escape_html(d.recommended_action || "")}</div>
			</div>
		</div>`);
}
