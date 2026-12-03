"""Install: custom fields on vanilla ERPNext doctypes + seed vanilla masters from the FRD.

Vanilla ERPNext is the system of record:
  Operation (production stages) · Workstation / Workstation Type (machinery, Appendix A) ·
  Workstation Operating Component (machine / power / labour cost split) · Designation (skill category) ·
  Employee (workers) · Routing + BOM (standard times & raw material) · Work Order (production order) ·
  Job Card (stage execution) · Downtime Entry (breakdown / maintenance) · Quality Inspection (QC).
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

SKILLS = [
	# designation, cost/hour
	("Machine Operator", 150),
	("Waterjet Operator", 200),
	("Skilled Technician", 180),
	("Polishing Worker", 120),
	("Skilled Carver", 250),
	("Finishing Team", 110),
	("Packing Staff", 90),
	("Forklift Driver / Loader", 130),
	("General Labour", 80),
]

STAGES = [
	# operation, seq, group, skill, outsourcing allowed, outsourcing cost/hr, lead days
	("Normal Cutting", 1, "Cutting", "Machine Operator", 1, 1800, 3),
	("Waterjet Cutting", 2, "Cutting", "Waterjet Operator", 1, 3500, 4),
	("Profiling", 3, "Shaping", "Skilled Technician", 1, 1500, 3),
	("Wire Saw", 4, "Cutting", "Machine Operator", 0, 0, 0),
	("Gang Saw", 5, "Cutting", "Machine Operator", 0, 0, 0),
	("Treatment", 6, "Surface", "General Labour", 0, 0, 0),
	("Polishing", 7, "Surface", "Polishing Worker", 1, 900, 3),
	("Carving", 8, "Shaping", "Skilled Carver", 1, 2500, 5),
	("Finishing", 9, "Finishing", "Finishing Team", 0, 0, 0),
	("Packing", 10, "Logistics", "Packing Staff", 0, 0, 0),
	("Transportation", 11, "Logistics", "Forklift Driver / Loader", 1, 1200, 1),
]

# Appendix A (Marble and Soft Raw Material) + the stage resources of FRD section 12
MACHINES = [
	# workstation, type, stage, units, capacity/8h, uom, purpose, machine cost/h, power/h, skill, rental/h
	("Bridge Cutting", "Bridge Cutter Machine", "Normal Cutting", 3, 25, "m²", "Random size cutting", 450, 250, "Machine Operator", 900),
	("Profile Machine", "Profiling Machine", "Profiling", 4, 50, "LM", "Profiling design", 300, 150, "Skilled Technician", 600),
	("Slabs Polishing Machine", "Polishing Line Machine", "Polishing", 1, 150, "m²", "Surface polish", 600, 400, "Polishing Worker", 1200),
	("Tile Polishing Machine", "Polishing Line Machine", "Polishing", 1, 50, "m²", "Surface polish", 350, 200, "Polishing Worker", 700),
	("Manual Polishing Machine", "Manual Polisher", "Polishing", 1, 5, "m²", "Surface polish", 80, 40, "Polishing Worker", 150),
	("Gang Saw Machine", "Gang Saw Machine", "Gang Saw", 1, 5.5, "m³", "Cutting block to slabs", 1200, 900, "Machine Operator", 2500),
	("Block Cutter", "Block Cutter", "Gang Saw", 1, 6, "m²", "Cutting block to slabs", 700, 450, "Machine Operator", 1400),
	("CNC", "CNC Carving Machine", "Carving", 1, 8, "hrs", "Complicated design", 900, 350, "Skilled Carver", 1800),
	("Water Jet", "Waterjet Machine", "Waterjet Cutting", 2, 50, "LM", "Cutting slabs to specific design pieces", 1100, 600, "Waterjet Operator", 2200),
	("Wire Saw", "Wire Saw Machine", "Wire Saw", 4, 3.5, "m²", "Cutting block to thickness", 500, 350, "Machine Operator", 1000),
	("Split Machine", "Split Face Machine", "Finishing", 1, 18, "m²", "Split face design", 250, 120, "Finishing Team", 500),
	("Tumbled Machine", "Tumbler", "Treatment", 1, 1, "Ton", "Tumbled product", 300, 200, "General Labour", 600),
	("Treatment Area", "Treatment Area / Machine", "Treatment", 2, 40, "m²", "Resin / epoxy treatment", 100, 50, "General Labour", 200),
	("Finishing Station", "Finishing Station", "Finishing", 3, 20, "m²", "Edge finishing, touch-up", 60, 20, "Finishing Team", 120),
	("Packing Area", "Packing Area", "Packing", 2, 60, "m²", "Crating and packing", 40, 10, "Packing Staff", 80),
	("Forklift / Transport Vehicle", "Forklift / Transport Vehicle", "Transportation", 2, 80, "m²", "Loading & dispatch", 400, 300, "Forklift Driver / Loader", 900),
]

COMPONENTS = ("Machine Running", "Power", "Operator Labour")


def _sec(fieldname, label, insert_after, collapsible=0):
	return dict(fieldname=fieldname, label=label, fieldtype="Section Break", insert_after=insert_after, collapsible=collapsible)


CUSTOM_FIELDS = {
	"Designation": [
		_sec("mm_section", "Stone Factory Skill", "description"),
		dict(fieldname="mm_is_production_skill", label="Production Skill Category", fieldtype="Check", insert_after="mm_section",
			 description="Used for manpower capacity planning. Workers are not interchangeable across skills."),
		dict(fieldname="mm_cost_per_hour", label="Labour Cost per Hour", fieldtype="Currency", insert_after="mm_is_production_skill"),
		dict(fieldname="mm_overtime_multiplier", label="Overtime Multiplier", fieldtype="Float", default="1.5", insert_after="mm_cost_per_hour"),
	],
	"Employee": [
		dict(fieldname="mm_labour_cost_per_hour", label="Labour Cost per Hour (override)", fieldtype="Currency",
			 insert_after="designation", description="Leave empty to use the Designation rate."),
	],
	"Operation": [
		_sec("mm_section", "Stone Production Stage", "quality_inspection_template"),
		dict(fieldname="mm_sequence", label="Default Sequence", fieldtype="Int", insert_after="mm_section"),
		dict(fieldname="mm_stage_group", label="Stage Group", fieldtype="Select", insert_after="mm_sequence",
			 options="\nCutting\nShaping\nSurface\nFinishing\nLogistics"),
		dict(fieldname="mm_skill", label="Default Skill (Designation)", fieldtype="Link", options="Designation", insert_after="mm_stage_group"),
		dict(fieldname="mm_cb", fieldtype="Column Break", insert_after="mm_skill"),
		dict(fieldname="mm_outsourcing_allowed", label="Outsourcing Allowed", fieldtype="Check", insert_after="mm_cb"),
		dict(fieldname="mm_outsourcing_cost_per_hour", label="Outsourcing Cost per Machine Hour", fieldtype="Currency",
			 insert_after="mm_outsourcing_allowed", depends_on="mm_outsourcing_allowed"),
		dict(fieldname="mm_outsourcing_lead_days", label="Outsourcing Lead Time (Days)", fieldtype="Int", default="3",
			 insert_after="mm_outsourcing_cost_per_hour", depends_on="mm_outsourcing_allowed"),
	],
	"Workstation": [
		_sec("mm_section", "Stone Machine Capacity", "production_capacity"),
		dict(fieldname="mm_capacity_per_shift", label="Capacity per 8-Hour Shift (per unit)", fieldtype="Float", insert_after="mm_section"),
		dict(fieldname="mm_capacity_uom", label="Capacity Unit", fieldtype="Select", options="\nm²\nLM\nm³\nhrs\nTon\nNos",
			 insert_after="mm_capacity_per_shift"),
		dict(fieldname="mm_efficiency_percent", label="Machine Efficiency %", fieldtype="Percent", default="85",
			 insert_after="mm_capacity_uom"),
		dict(fieldname="mm_material_category", label="Raw Material Category", fieldtype="Select",
			 options="\nMarble and Soft Raw Material\nGranite and Hard Raw Material\nGeneral", insert_after="mm_efficiency_percent"),
		dict(fieldname="mm_cb", fieldtype="Column Break", insert_after="mm_material_category"),
		dict(fieldname="mm_skill", label="Operator Skill (Designation)", fieldtype="Link", options="Designation", insert_after="mm_cb"),
		dict(fieldname="mm_operators_per_unit", label="Operators per Machine", fieldtype="Float", default="1", insert_after="mm_skill"),
		dict(fieldname="mm_rental_cost_per_hour", label="Rental / Additional Machine Cost per Hour", fieldtype="Currency",
			 insert_after="mm_operators_per_unit"),
		dict(fieldname="mm_purpose", label="Purpose", fieldtype="Data", insert_after="mm_rental_cost_per_hour"),
	],
	"Downtime Entry": [
		dict(fieldname="mm_downtime_type", label="Downtime Type", fieldtype="Select", insert_after="workstation",
			 options="Breakdown\nPlanned Maintenance\nPower Failure\nNo Operator\nOther", default="Breakdown", in_list_view=1),
		dict(fieldname="mm_units_affected", label="Machine Units Affected", fieldtype="Int", default="1", insert_after="mm_downtime_type"),
	],
	"Job Card Time Log": [
		dict(fieldname="mm_overtime", label="Overtime", fieldtype="Check", insert_after="employee", in_list_view=1, columns=1),
	],
	"Production Plan": [
		dict(fieldname="mm_wastage_percent", label="Wastage % (all levels)", fieldtype="Percent",
			 insert_after="consider_process_loss",
			 description="Sub-assembly quantities and raw materials for purchase include this wastage on every BOM level; "
						 "the Work Orders made from this plan carry it"),
	],
	"Production Plan Sub Assembly Item": [
		dict(fieldname="mm_wastage_qty", label="Wastage Qty (added)", fieldtype="Float", read_only=1, no_copy=1,
			 insert_after="qty", description="Extra quantity the parent order issues for its wastage %"),
	],
	"Work Order Item": [
		dict(fieldname="mm_planned_qty", label="Planned Qty (before wastage)", fieldtype="Float", read_only=1, insert_after="required_qty"),
		dict(fieldname="mm_wastage_qty", label="Planned Wastage Qty", fieldtype="Float", read_only=1, insert_after="mm_planned_qty"),
		dict(fieldname="mm_actual_wastage_qty", label="Actual Wastage Qty", fieldtype="Float", read_only=1,
			 allow_on_submit=1, no_copy=1, insert_after="mm_wastage_qty"),
		dict(fieldname="mm_actual_wastage_percent", label="Actual Wastage %", fieldtype="Percent", read_only=1,
			 allow_on_submit=1, no_copy=1, insert_after="mm_actual_wastage_qty"),
		dict(fieldname="mm_wastage_value", label="Actual Wastage Value", fieldtype="Currency", read_only=1,
			 allow_on_submit=1, no_copy=1, insert_after="mm_actual_wastage_percent"),
	],
	# FRD 6 & 19: wastage on the Manufacture entry = consumed qty - BOM (standard) qty for the qty produced
	"Stock Entry Detail": [
		_sec("mm_wastage_section", "Stone Wastage (vs BOM)", "amount"),
		dict(fieldname="mm_standard_qty", label="Standard Qty (BOM)", fieldtype="Float", read_only=1, no_copy=1,
			 insert_after="mm_wastage_section"),
		dict(fieldname="mm_wastage_qty", label="Wastage Qty (consumed - standard)", fieldtype="Float", read_only=1,
			 no_copy=1, insert_after="mm_standard_qty"),
		dict(fieldname="mm_wastage_cb", fieldtype="Column Break", insert_after="mm_wastage_qty"),
		dict(fieldname="mm_wastage_percent", label="Wastage %", fieldtype="Percent", read_only=1, no_copy=1,
			 insert_after="mm_wastage_cb"),
		dict(fieldname="mm_wastage_value", label="Wastage Value", fieldtype="Currency", read_only=1, no_copy=1,
			 insert_after="mm_wastage_percent"),
	],
	"Stock Entry": [
		dict(fieldname="mm_wastage_section", label="Stone Wastage & Scrap", fieldtype="Section Break",
			 insert_after="value_difference", depends_on="eval:doc.purpose=='Manufacture'"),
		dict(fieldname="mm_standard_material_value", label="Standard Material Value (BOM)", fieldtype="Currency",
			 read_only=1, no_copy=1, insert_after="mm_wastage_section"),
		dict(fieldname="mm_wastage_value", label="Wastage Value (consumed over BOM)", fieldtype="Currency", read_only=1,
			 no_copy=1, insert_after="mm_standard_material_value"),
		dict(fieldname="mm_wastage_percent", label="Wastage %", fieldtype="Percent", read_only=1, no_copy=1,
			 insert_after="mm_wastage_value"),
		dict(fieldname="mm_wastage_cb", fieldtype="Column Break", insert_after="mm_wastage_percent"),
		dict(fieldname="mm_scrap_value", label="Scrap / Offcuts Recovered", fieldtype="Currency", read_only=1, no_copy=1,
			 insert_after="mm_wastage_cb"),
		dict(fieldname="mm_wastage_details", label="Wastage Details", fieldtype="Small Text", read_only=1, no_copy=1,
			 insert_after="mm_scrap_value"),
	],
	"Work Order": [
		dict(fieldname="mm_tab", label="Stone Planning", fieldtype="Tab Break", insert_after="mps"),
		_sec("mm_plan_section", "Capacity & Priority", "mm_tab"),
		dict(fieldname="mm_capacity_category", label="Capacity Category", fieldtype="Select", allow_on_submit=1,
			 options="A - Confirmed\nB - Planned\nC - Tentative", default="A - Confirmed", in_standard_filter=1,
			 description="A consumes committed capacity, B is planned load, C is forecast only."),
		dict(fieldname="mm_priority", label="Production Priority", fieldtype="Select", options="Urgent\nHigh\nMedium\nLow",
			 default="Medium", allow_on_submit=1, insert_after="mm_capacity_category", in_standard_filter=1),
		dict(fieldname="mm_allow_capacity_override", label="Management Override: Allow Release over Capacity",
			 fieldtype="Check", insert_after="mm_priority", no_copy=1),
		dict(fieldname="mm_parent_work_order", label="Parent Work Order (this is a sub-assembly for)", fieldtype="Link",
			 options="Work Order", insert_after="mm_allow_capacity_override", allow_on_submit=1, search_index=1,
			 description="Multi-level BOM: the parent cannot start before this order is finished. "
						 "Filled automatically for sub-assembly Work Orders from a Production Plan."),
		dict(fieldname="mm_cb1", fieldtype="Column Break", insert_after="mm_parent_work_order"),
		dict(fieldname="mm_expected_completion", label="Expected Completion (Finite Capacity)", fieldtype="Date",
			 read_only=1, allow_on_submit=1, no_copy=1, insert_after="mm_cb1"),
		dict(fieldname="mm_delivery_risk", label="Delivery at Risk", fieldtype="Check", read_only=1, allow_on_submit=1,
			 no_copy=1, insert_after="mm_expected_completion", in_standard_filter=1),
		dict(fieldname="mm_remaining_machine_hours", label="Remaining Machine Hours", fieldtype="Float", read_only=1,
			 allow_on_submit=1, no_copy=1, insert_after="mm_delivery_risk"),
		dict(fieldname="mm_remaining_labour_hours", label="Remaining Labour Hours", fieldtype="Float", read_only=1,
			 allow_on_submit=1, no_copy=1, insert_after="mm_remaining_machine_hours"),
		dict(fieldname="mm_schedule_remarks", label="Scheduling Notes", fieldtype="Small Text", read_only=1,
			 allow_on_submit=1, no_copy=1, insert_after="mm_remaining_labour_hours"),
		_sec("mm_spec_section", "Stone Specification & Wastage", "mm_schedule_remarks"),
		dict(fieldname="mm_wastage_percent", label="Wastage %", fieldtype="Percent", insert_after="mm_spec_section",
			 description="Raw material required qty is increased by this percentage."),
		dict(fieldname="mm_stone_type", label="Stone Type", fieldtype="Data", insert_after="mm_wastage_percent"),
		dict(fieldname="mm_finish_type", label="Finish", fieldtype="Select", insert_after="mm_stone_type",
			 options="\nPolished\nHoned\nLeather\nFlamed\nBrushed\nSandblasted\nNatural"),
		dict(fieldname="mm_cb2", fieldtype="Column Break", insert_after="mm_finish_type"),
		dict(fieldname="mm_thickness_mm", label="Thickness (mm)", fieldtype="Float", insert_after="mm_cb2"),
		dict(fieldname="mm_size", label="Size", fieldtype="Data", insert_after="mm_thickness_mm"),
		dict(fieldname="mm_project_site", label="Project / Site", fieldtype="Data", insert_after="mm_size"),
		_sec("mm_tech_section", "Technical Documents", "mm_project_site"),
		dict(fieldname="mm_drawing", label="Technical Drawing", fieldtype="Attach", insert_after="mm_tech_section"),
		dict(fieldname="mm_cutting_plan", label="Cutting Plan", fieldtype="Attach", insert_after="mm_drawing"),
		dict(fieldname="mm_cb3", fieldtype="Column Break", insert_after="mm_cutting_plan"),
		dict(fieldname="mm_technical_instructions", label="Technical Instructions", fieldtype="Attach", insert_after="mm_cb3"),
		dict(fieldname="mm_material_specification", label="Material Specification", fieldtype="Attach",
			 insert_after="mm_technical_instructions"),
		_sec("mm_cut_section", "Cutting List", "mm_material_specification"),
		dict(fieldname="mm_cutting_list", label="Cutting List", fieldtype="Table", options="Stone Cutting List Item",
			 insert_after="mm_cut_section"),
		dict(fieldname="mm_estimation_details", label="Estimation Details", fieldtype="Small Text", insert_after="mm_cutting_list"),
		_sec("mm_cost_section", "Production Cost & QC", "mm_estimation_details"),
		dict(fieldname="mm_raw_material_cost", label="Raw Material Cost", fieldtype="Currency", read_only=1,
			 allow_on_submit=1, no_copy=1, insert_after="mm_cost_section"),
		dict(fieldname="mm_machine_cost", label="Machinery Cost (machine + power)", fieldtype="Currency", read_only=1,
			 allow_on_submit=1, no_copy=1, insert_after="mm_raw_material_cost"),
		dict(fieldname="mm_labour_cost", label="Manpower Cost", fieldtype="Currency", read_only=1, allow_on_submit=1,
			 no_copy=1, insert_after="mm_machine_cost"),
		dict(fieldname="mm_overtime_cost", label="Overtime Premium", fieldtype="Currency", read_only=1, allow_on_submit=1,
			 no_copy=1, insert_after="mm_labour_cost"),
		dict(fieldname="mm_scrap_recovered_value", label="Less: Scrap / Offcuts Recovered", fieldtype="Currency",
			 read_only=1, allow_on_submit=1, no_copy=1, insert_after="mm_overtime_cost"),
		dict(fieldname="mm_cb4", fieldtype="Column Break", insert_after="mm_scrap_recovered_value"),
		dict(fieldname="mm_total_cost", label="Total Production Cost", fieldtype="Currency", read_only=1, allow_on_submit=1,
			 no_copy=1, bold=1, insert_after="mm_cb4"),
		dict(fieldname="mm_cost_per_unit", label="Cost per Unit", fieldtype="Currency", read_only=1, allow_on_submit=1,
			 no_copy=1, insert_after="mm_total_cost"),
		dict(fieldname="mm_qc_status", label="QC Status", fieldtype="Select", options="\nPending\nApproved\nRejected",
			 read_only=1, allow_on_submit=1, no_copy=1, insert_after="mm_cost_per_unit", in_standard_filter=1),
		_sec("mm_rollup_section", "Multi-Level Cost Roll-up (this order + its sub-assembly orders)", "mm_quality_inspection", collapsible=1),
		dict(fieldname="mm_rollup_raw_material", label="Base Raw Material (all levels)", fieldtype="Currency", read_only=1,
			 allow_on_submit=1, no_copy=1, insert_after="mm_rollup_section"),
		dict(fieldname="mm_rollup_machine", label="Machinery (all levels)", fieldtype="Currency", read_only=1,
			 allow_on_submit=1, no_copy=1, insert_after="mm_rollup_raw_material"),
		dict(fieldname="mm_rollup_cb", fieldtype="Column Break", insert_after="mm_rollup_machine"),
		dict(fieldname="mm_rollup_labour", label="Manpower incl. Overtime (all levels)", fieldtype="Currency", read_only=1,
			 allow_on_submit=1, no_copy=1, insert_after="mm_rollup_cb"),
		dict(fieldname="mm_rollup_per_unit", label="Rolled-up Cost per Unit", fieldtype="Currency", read_only=1,
			 allow_on_submit=1, no_copy=1, bold=1, insert_after="mm_rollup_labour"),
		_sec("mm_wastage_section", "Wastage & Scrap (actual vs planned)", "mm_rollup_per_unit"),
		dict(fieldname="mm_standard_material_value", label="Standard Material Value (BOM, qty produced)",
			 fieldtype="Currency", read_only=1, allow_on_submit=1, no_copy=1, insert_after="mm_wastage_section"),
		dict(fieldname="mm_planned_wastage_value", label="Planned Wastage Value", fieldtype="Currency", read_only=1,
			 allow_on_submit=1, no_copy=1, insert_after="mm_standard_material_value"),
		dict(fieldname="mm_actual_wastage_value", label="Actual Wastage Value", fieldtype="Currency", read_only=1,
			 allow_on_submit=1, no_copy=1, insert_after="mm_planned_wastage_value"),
		dict(fieldname="mm_wastage_variance_value", label="Wastage Variance (actual - planned)", fieldtype="Currency",
			 read_only=1, allow_on_submit=1, no_copy=1, bold=1, insert_after="mm_actual_wastage_value"),
		dict(fieldname="mm_wastage_cb", fieldtype="Column Break", insert_after="mm_wastage_variance_value"),
		dict(fieldname="mm_actual_wastage_percent", label="Actual Wastage % (on value)", fieldtype="Percent",
			 read_only=1, allow_on_submit=1, no_copy=1, insert_after="mm_wastage_cb"),
		dict(fieldname="mm_wastage_details", label="Wastage Details", fieldtype="Small Text", read_only=1,
			 allow_on_submit=1, no_copy=1, insert_after="mm_actual_wastage_percent"),
		dict(fieldname="mm_quality_inspection", label="Quality Inspection", fieldtype="Link", options="Quality Inspection",
			 read_only=1, allow_on_submit=1, no_copy=1, insert_after="mm_qc_status"),
	],
}
# fix: first field of the Work Order plan section must follow it
CUSTOM_FIELDS["Work Order"][2]["insert_after"] = "mm_plan_section"


def after_install():
	make_custom_fields()
	seed_masters()
	set_default_settings()
	frappe.db.commit()


def after_migrate():
	make_custom_fields()


def make_custom_fields():
	create_custom_fields(CUSTOM_FIELDS, update=True)


def seed_masters():
	for name, rate in SKILLS:
		if not frappe.db.exists("Designation", name):
			frappe.get_doc({"doctype": "Designation", "designation_name": name}).insert(ignore_permissions=True)
		frappe.db.set_value("Designation", name, {"mm_is_production_skill": 1, "mm_cost_per_hour": rate,
												 "mm_overtime_multiplier": 1.5})
	for comp in COMPONENTS:
		if not frappe.db.exists("Workstation Operating Component", comp):
			frappe.get_doc({"doctype": "Workstation Operating Component", "component_name": comp}).insert(ignore_permissions=True)
	for name, mtype, stage, units, cap, uom, purpose, mcost, power, skill, rent in MACHINES:
		if not frappe.db.exists("Workstation Type", mtype):
			frappe.get_doc({"doctype": "Workstation Type", "workstation_type": mtype}).insert(ignore_permissions=True)
		if frappe.db.exists("Workstation", name):
			continue
		labour = dict(SKILLS).get(skill, 0)
		frappe.get_doc({
			"doctype": "Workstation", "workstation_name": name, "workstation_type": mtype, "production_capacity": units,
			"status": "Idle", "description": purpose,
			"working_hours": [{"start_time": "08:00:00", "end_time": "16:00:00", "enabled": 1}],
			"workstation_costs": [
				{"operating_component": "Machine Running", "operating_cost": mcost},
				{"operating_component": "Power", "operating_cost": power},
				{"operating_component": "Operator Labour", "operating_cost": labour},
			],
			"mm_capacity_per_shift": cap, "mm_capacity_uom": uom, "mm_efficiency_percent": 85,
			"mm_material_category": "Marble and Soft Raw Material", "mm_skill": skill, "mm_operators_per_unit": 1,
			"mm_rental_cost_per_hour": rent, "mm_purpose": purpose,
		}).insert(ignore_permissions=True)
	first_ws = {m[2]: m[0] for m in reversed(MACHINES)}
	for name, seq, group, skill, out, out_rate, lead in STAGES:
		if not frappe.db.exists("Operation", name):
			frappe.get_doc({"doctype": "Operation", "name": name, "__newname": name, "workstation": first_ws.get(name)}
						   ).insert(ignore_permissions=True, set_name=name)
		frappe.db.set_value("Operation", name, {
			"mm_sequence": seq, "mm_stage_group": group, "mm_skill": skill, "mm_outsourcing_allowed": out,
			"mm_outsourcing_cost_per_hour": out_rate, "mm_outsourcing_lead_days": lead,
		})
	if not frappe.db.exists("Quality Inspection Template", "Marble Finished Goods"):
		params = ["Thickness tolerance", "Polish gloss level", "Edge chipping", "Shade / veining match", "Dimensions"]
		for p in params:
			if not frappe.db.exists("Quality Inspection Parameter", p):
				frappe.get_doc({"doctype": "Quality Inspection Parameter", "parameter": p}).insert(ignore_permissions=True)
		frappe.get_doc({
			"doctype": "Quality Inspection Template", "quality_inspection_template_name": "Marble Finished Goods",
			"item_quality_inspection_parameter": [{"specification": p, "numeric": 0, "value": "OK"} for p in params],
		}).insert(ignore_permissions=True)


def set_component_accounts(company):
	account = frappe.db.get_value(
		"Account", {"company": company, "account_type": "Expenses Included In Valuation", "is_group": 0}, "name")
	if not account:
		return
	for comp in COMPONENTS:
		doc = frappe.get_doc("Workstation Operating Component", comp)
		if not any(a.company == company for a in doc.accounts):
			doc.append("accounts", {"company": company, "expense_account": account})
			doc.save(ignore_permissions=True)


def set_default_settings():
	s = frappe.get_single("Marble Manufacturing Settings")
	company = s.company or frappe.defaults.get_global_default("company") or frappe.db.get_value("Company", {}, "name")
	s.company = company
	if company:
		abbr = frappe.get_cached_value("Company", company, "abbr")

		def wh(name):
			n = f"{name} - {abbr}"
			return n if frappe.db.exists("Warehouse", n) else None

		factory = f"Marble Factory - {abbr}"
		if not frappe.db.exists("Warehouse", factory):
			parent = frappe.db.get_value("Warehouse", {"company": company, "is_group": 1}, "name")
			frappe.get_doc({"doctype": "Warehouse", "warehouse_name": "Marble Factory", "company": company,
							"parent_warehouse": parent}).insert(ignore_permissions=True)
		s.raw_material_warehouse = s.raw_material_warehouse or wh("Stores")
		s.factory_warehouse = s.factory_warehouse or factory
		s.wip_warehouse = s.wip_warehouse or wh("Work In Progress")
		s.fg_warehouse = s.fg_warehouse or factory
		scrap = f"Stone Scrap Yard - {abbr}"
		if not frappe.db.exists("Warehouse", scrap):
			parent = frappe.db.get_value("Warehouse", {"company": company, "is_group": 1}, "name")
			frappe.get_doc({"doctype": "Warehouse", "warehouse_name": "Stone Scrap Yard", "company": company,
							"parent_warehouse": parent}).insert(ignore_permissions=True)
		s.scrap_warehouse = s.scrap_warehouse or scrap
		s.additional_cost_account = s.additional_cost_account or frappe.db.get_value(
			"Account", {"company": company, "account_type": "Expenses Included In Valuation", "is_group": 0}, "name")
		set_component_accounts(company)
	defaults = dict(default_wastage_percent=5, default_priority="Medium", shift_hours=8, shifts_per_day=1,
					weekly_off="Sunday", attendance_factor=95, planning_horizon_days=180, overtime_hours_per_day=2,
					overtime_multiplier=1.5, additional_shift_premium=10, temp_workers_per_skill=2,
					rental_machine_units=1, utilization_alert_threshold=85, allow_stage_overlap=1,
					stage_transfer_lag_days=1)
	for k, v in defaults.items():
		if not s.get(k):
			s.set(k, v)
	s.flags.ignore_mandatory = True
	s.save(ignore_permissions=True)
	# The finite-capacity planner of this app schedules operations; vanilla slot planning would fight it.
	frappe.db.set_single_value("Manufacturing Settings", {"disable_capacity_planning": 1,
														  "make_serial_no_batch_from_work_order": 1,
														  # consume what was actually issued (BOM qty + wastage), not the bare BOM qty
														  "backflush_raw_materials_based_on": "Material Transferred for Manufacture"})
