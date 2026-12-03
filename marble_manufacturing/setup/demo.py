"""Demo data for the POC. Idempotent: re-running skips what already exists."""

import frappe
from frappe import _
from frappe.utils import add_days, add_to_date, flt, get_datetime, now_datetime, nowdate, today

from marble_manufacturing.setup.install import seed_masters, set_default_settings

ITEMS = [
	# code, name, group, uom, valuation, is fg
	("RM-SLB-STA", "Statuario Marble Slab 18mm", "Raw Material", "Square Meter", 4500, 0),
	("RM-SLB-KAT", "Katni Beige Marble Slab 20mm", "Raw Material", "Square Meter", 1800, 0),
	("RM-BLK-KAT", "Katni Beige Marble Block", "Raw Material", "Cubic Meter", 55000, 0),
	("RM-PCS-SND", "Dholpur Sandstone Piece", "Raw Material", "Nos", 2500, 0),
	("RM-CON-EPX", "Epoxy Resin", "Raw Material", "Kg", 450, 0),
	("RM-CON-ABR", "Polishing Abrasive Set", "Raw Material", "Nos", 300, 0),
	("RM-CON-CRT", "Wooden Packing Crate", "Raw Material", "Nos", 900, 0),
	("SFG-KAT-SAWN", "Katni Beige Sawn Slab (from block)", "Sub Assemblies", "Square Meter", 0, 0),
	("SFG-KAT-CUT", "Katni Beige Slab Cut to Size", "Sub Assemblies", "Square Meter", 0, 0),
	("FG-TILE-STA", "Statuario Floor Tile 600x600 Polished", "Products", "Square Meter", 0, 1),
	("FG-SLB-KAT", "Katni Beige Slab 18mm Polished", "Products", "Square Meter", 0, 1),
	("FG-JALI-SND", "Carved Sandstone Jali Panel", "Products", "Nos", 0, 1),
	("FG-INLAY-MED", "Waterjet Inlay Medallion 1200 dia", "Products", "Nos", 0, 1),
]

# BOM quantity, operations (operation, workstation, machine hours per BOM qty), materials per BOM qty
ROUTINGS = [
	{
		"routing_name": "Statuario Tile 600x600", "item_code": "FG-TILE-STA", "quantity": 100,
		"description": "Slab → Normal Cutting → Profiling (chamfer) → Polishing → Packing",
		"ops": [("Normal Cutting", "Bridge Cutting", 32), ("Profiling", "Profile Machine", 10),
				("Polishing", "Tile Polishing Machine", 16), ("Packing", "Packing Area", 5)],
		"materials": [("RM-SLB-STA", 100), ("RM-CON-ABR", 1), ("RM-CON-CRT", 3)],
	},
	# FRD Example Flow 1 as a 3-level BOM: Block → Sawn Slab → Cut Slab → Polished & packed slab
	{
		"routing_name": "Katni Block Sawing", "item_code": "SFG-KAT-SAWN", "quantity": 100,
		"description": "Level 2 sub-assembly: Block → Gang Saw → sawn slabs",
		"ops": [("Gang Saw", "Gang Saw Machine", 5)],
		"materials": [("RM-BLK-KAT", 2.5)],
	},
	{
		"routing_name": "Katni Slab Cutting", "item_code": "SFG-KAT-CUT", "quantity": 100,
		"description": "Level 1 sub-assembly: sawn slab → Normal Cutting to size",
		"ops": [("Normal Cutting", "Bridge Cutting", 32)],
		"materials": [("SFG-KAT-SAWN", 100)],
	},
	{
		"routing_name": "Katni Slab Polished (Block Route)", "item_code": "FG-SLB-KAT", "quantity": 100,
		"description": "FRD Example Flow 1 (multi-level BOM): cut slab → Polishing → Packing",
		"ops": [("Polishing", "Slabs Polishing Machine", 5.3), ("Packing", "Packing Area", 5)],
		"materials": [("SFG-KAT-CUT", 100), ("RM-CON-ABR", 2), ("RM-CON-CRT", 2)],
	},
	{
		"routing_name": "Waterjet Inlay Medallion", "item_code": "FG-INLAY-MED", "quantity": 1,
		"description": "FRD Example Flow 2: Slab → Waterjet → Profiling → Treatment → Finishing → Packing",
		"ops": [("Waterjet Cutting", "Water Jet", 2.4), ("Profiling", "Profile Machine", 0.64),
				("Treatment", "Treatment Area", 0.5), ("Finishing", "Finishing Station", 1.5),
				("Packing", "Packing Area", 0.3)],
		"materials": [("RM-SLB-STA", 1.3), ("RM-CON-EPX", 0.5), ("RM-CON-CRT", 1)],
	},
	{
		"routing_name": "Carved Sandstone Jali", "item_code": "FG-JALI-SND", "quantity": 10,
		"description": "FRD Example Flow 3: Stone Piece → Carving → Polishing → QC → Packing",
		"ops": [("Carving", "CNC", 40), ("Polishing", "Manual Polishing Machine", 8), ("Packing", "Packing Area", 2.5)],
		"materials": [("RM-PCS-SND", 10), ("RM-CON-ABR", 2), ("RM-CON-CRT", 5)],
	},
]

WORKERS = {
	"Machine Operator": ["Ramesh Yadav", "Suresh Patel", "Mahesh Gurjar", "Dinesh Meena", "Kailash Jat", "Bhavesh Rathod"],
	"Waterjet Operator": ["Anil Sharma", "Vikas Chauhan"],
	"Skilled Technician": ["Prakash Solanki", "Hitesh Parmar", "Jignesh Vora"],
	"Polishing Worker": ["Raju Bhil", "Mukesh Damor", "Sanjay Vasava", "Arjun Rabari"],
	"Skilled Carver": ["Govind Sompura"],
	"Finishing Team": ["Lalit Prajapati", "Naresh Mali", "Kamlesh Kumhar"],
	"Packing Staff": ["Babulal Gamit", "Shankar Koli", "Rohit Thakor"],
	"Forklift Driver / Loader": ["Imran Shaikh", "Salim Pathan"],
	"General Labour": ["Manoj Bhabhor", "Ravi Baria", "Sunil Nayak", "Vijay Pargi"],
}

CUSTOMERS = ["Skyline Builders", "Aurum Hospitality", "Heritage Temple Trust", "Vista Villas", "Grand Arcade Mall"]


@frappe.whitelist()
def create_demo_data():
	frappe.only_for(("System Manager", "Manufacturing Manager"))
	frappe.flags.mm_no_replan = True
	try:
		seed_masters()
		set_default_settings()
		s = frappe.get_single("Marble Manufacturing Settings")
		if not s.company:
			frappe.throw(_("Create a Company first"))
		_items()
		_workers(s.company)
		_routings(s.company)
		_customers()
		_stock(s)
		log = _orders(s)
		log += _multilevel(s)
		_downtime()
		_feasibility(s)
	finally:
		frappe.flags.mm_no_replan = False
	from marble_manufacturing.planning import replan

	res = replan(notify=False)
	frappe.db.commit()
	return _("Demo data ready: {0}. Replanned {1} orders ({2} at risk). Open the Capacity Dashboard.").format(
		", ".join(log) or _("already present"), res["orders"], res["at_risk"])


def _items():
	if not frappe.db.get_single_value("Stock Settings", "enable_serial_and_batch_no_for_item"):
		frappe.db.set_single_value("Stock Settings", "enable_serial_and_batch_no_for_item", 1)
	for code, name, group, uom, val, fg in ITEMS:
		if frappe.db.exists("Item", code):
			if fg:
				frappe.db.set_value("Item", code, {"has_batch_no": 1, "create_new_batch": 1,
												   "batch_number_series": f"{code}-.#####"})
			continue
		if not frappe.db.exists("Item Group", group):
			group = "All Item Groups"
		frappe.get_doc({
			"doctype": "Item", "item_code": code, "item_name": name, "item_group": group, "stock_uom": uom,
			"is_stock_item": 1, "include_item_in_manufacturing": 1, "valuation_rate": val,
			"has_batch_no": fg, "create_new_batch": fg, "batch_number_series": f"{code}-.#####" if fg else None,
			"description": name,
		}).insert(ignore_permissions=True)


def _workers(company):
	"""Workers are vanilla Employees; their Designation is the skill category."""
	frappe.db.set_value("Workstation", "Packing Area", "mm_operators_per_unit", 2)
	frappe.db.set_value("Workstation", "Slabs Polishing Machine", "mm_operators_per_unit", 2)
	if frappe.db.count("Employee", {"designation": ("in", list(WORKERS)), "company": company}):
		return
	dept = frappe.db.get_value("Department", {"department_name": "Production", "company": company}) or frappe.db.get_value(
		"Department", {"company": company, "is_group": 0})
	for skill, names in WORKERS.items():
		for n in names:
			first, last = (n.split(" ", 1) + [""])[:2]
			frappe.get_doc({
				"doctype": "Employee", "first_name": first, "last_name": last, "gender": "Male",
				"date_of_birth": "1990-01-01", "date_of_joining": add_days(today(), -400), "company": company,
				"status": "Active", "designation": skill, "department": dept,
			}).insert(ignore_permissions=True)


def _routings(company):
	"""Vanilla Routing + BOM (with operations) per finished product."""
	for r in ROUTINGS:
		ops = [{"operation": op, "workstation": ws, "time_in_mins": h * 60, "sequence_id": i}
			   for i, (op, ws, h) in enumerate(r["ops"], 1)]
		if not frappe.db.exists("Routing", r["routing_name"]):
			frappe.get_doc({"doctype": "Routing", "routing_name": r["routing_name"], "operations": ops}
						   ).insert(ignore_permissions=True)
		else:
			rt = frappe.get_doc("Routing", r["routing_name"])
			if [o.operation for o in rt.operations] != [o["operation"] for o in ops]:
				rt.set("operations", ops)
				rt.save(ignore_permissions=True)
		current = frappe.db.get_value("Item", r["item_code"], "default_bom")
		if current and {i.item_code for i in frappe.get_doc("BOM", current).items} == {i for i, _q in r["materials"]}:
			continue
		bom = frappe.get_doc({
			"doctype": "BOM", "item": r["item_code"], "quantity": r["quantity"], "company": company,
			"is_active": 1, "is_default": 1, "with_operations": 1, "routing": r["routing_name"],
			"rm_cost_as_per": "Valuation Rate", "description": r["description"],
			"operations": [{"operation": op, "workstation": ws, "time_in_mins": h * 60, "sequence_id": i,
							"hour_rate": frappe.db.get_value("Workstation", ws, "hour_rate")}
						   for i, (op, ws, h) in enumerate(r["ops"], 1)],
			"items": [{"item_code": i, "qty": q, "bom_no": frappe.db.get_value("Item", i, "default_bom")}
					  for i, q in r["materials"]],
		})
		bom.insert(ignore_permissions=True)
		bom.submit()


def _customers():
	for c in CUSTOMERS:
		if not frappe.db.exists("Customer", c):
			frappe.get_doc({"doctype": "Customer", "customer_name": c, "customer_type": "Company",
							"customer_group": frappe.db.get_value("Customer Group", {"is_group": 0}, "name") or "All Customer Groups",
							"territory": frappe.db.get_value("Territory", {"is_group": 0}, "name") or "All Territories"}
						   ).insert(ignore_permissions=True)


def _stock(s):
	if frappe.db.exists("Stock Entry", {"remarks": "Marble demo opening stock v2", "docstatus": 1}):
		return
	store = [("RM-SLB-STA", 1650), ("RM-SLB-KAT", 300), ("RM-BLK-KAT", 16), ("RM-PCS-SND", 70), ("RM-CON-EPX", 240),
			 ("RM-CON-ABR", 140), ("RM-CON-CRT", 210)]
	se = frappe.new_doc("Stock Entry")
	se.stock_entry_type = "Material Receipt"
	se.purpose = "Material Receipt"
	se.company = s.company
	se.remarks = "Marble demo opening stock v2"
	rate = {c: v for c, _n, _g, _u, v, _f in ITEMS}
	for code, qty in store:
		se.append("items", {"item_code": code, "qty": qty, "t_warehouse": s.raw_material_warehouse,
							"basic_rate": rate[code], "set_basic_rate_manually": 1})
	se.insert(ignore_permissions=True)
	se.submit()


def _so(s, customer, item, qty, rate, days):
	so = frappe.new_doc("Sales Order")
	so.customer = customer
	so.company = s.company
	so.transaction_date = nowdate()
	so.delivery_date = add_days(today(), days)
	so.ignore_pricing_rule = 1
	so.append("items", {"item_code": item, "qty": qty, "rate": rate, "delivery_date": so.delivery_date,
						"warehouse": s.fg_warehouse})
	so.insert(ignore_permissions=True)
	so.submit()
	return so


def _wo(s, item, qty, so=None, submit=True, start=None, **kw):
	"""Vanilla Work Order (optionally from a Sales Order line) with stone-planning fields."""
	wo = frappe.new_doc("Work Order")
	wo.update({
		"production_item": item, "bom_no": frappe.db.get_value("Item", item, "default_bom"), "qty": qty,
		"company": s.company, "planned_start_date": f"{start or today()} 08:00:00",
		"source_warehouse": s.raw_material_warehouse, "wip_warehouse": s.wip_warehouse, "fg_warehouse": s.fg_warehouse,
		"mm_allow_capacity_override": 1,
	})
	if so:
		wo.sales_order = so.name
		wo.sales_order_item = so.items[0].name
		wo.expected_delivery_date = so.delivery_date
	wo.update(kw)
	wo.set_work_order_operations()
	wo.insert(ignore_permissions=True)
	if submit:
		wo.submit()
	return wo


def _transfer(wo, qty):
	from erpnext.manufacturing.doctype.work_order.work_order import make_stock_entry

	se = frappe.get_doc(make_stock_entry(wo.name, "Material Transfer for Manufacture", qty))
	se.insert(ignore_permissions=True)
	se.submit()


def _log(jc_name, start, qty, employees, overtime=False, submit=True):
	"""Record execution on the vanilla Job Card: one time log per worker, then submit if complete."""
	jc = frappe.get_doc("Job Card", jc_name)
	hrs = flt(jc.time_required or 60) / 60.0 * qty / flt(jc.for_quantity) / max(len(employees), 1)
	t = get_datetime(start)
	for i, emp in enumerate(employees):
		jc.append("time_logs", {"from_time": t, "to_time": add_to_date(t, hours=max(hrs, 0.25)), "employee": emp,
								"completed_qty": qty if i == 0 else 0, "mm_overtime": 1 if overtime else 0})
	jc.save(ignore_permissions=True)
	if submit:
		jc.submit()
	return jc


def _job_cards(wo):
	return frappe.get_all("Job Card", {"work_order": wo.name, "docstatus": 0}, pluck="name", order_by="sequence_id asc, name asc")


def _orders(s):
	if frappe.db.count("Work Order", {"mm_project_site": ("is", "set")}):
		return []
	log = []
	emp = lambda skill: frappe.get_all("Employee", {"designation": skill, "status": "Active"}, pluck="name")

	# 1. Completed order: SO → WO → transfer → Job Cards → Manufacture (batch, costing) → QC (FRD 5-24)
	so = _so(s, "Skyline Builders", "FG-TILE-STA", 100, 9500, 5)
	wo = _wo(s, "FG-TILE-STA", 100, so, start=add_days(today(), -6), mm_priority="High",
			 mm_project_site="Skyline Tower – Sample Lobby", mm_thickness_mm=18, mm_size="600 x 600", mm_finish_type="Polished")
	_transfer(wo, 100)
	for day, jc in enumerate(_job_cards(wo)):
		op = frappe.db.get_value("Job Card", jc, "operation")
		skill = frappe.get_cached_value("Operation", op, "mm_skill")
		_log(jc, f"{add_days(today(), -6 + day)} 08:00:00", 100, emp(skill)[:2], overtime=(op == "Polishing"))
	from erpnext.manufacturing.doctype.work_order.work_order import make_stock_entry

	se = frappe.get_doc(make_stock_entry(wo.name, "Manufacture", 100))
	se.insert(ignore_permissions=True)
	se.submit()
	qi = frappe.db.get_value("Work Order", wo.name, "mm_quality_inspection")
	if qi:
		qi = frappe.get_doc("Quality Inspection", qi)
		qi.status = "Accepted"
		qi.remarks = "Shade matched to approved sample"
		qi.submit()
	log.append(wo.name + " (Completed + QC)")

	# 2. In progress, confirmed, high priority
	so = _so(s, "Skyline Builders", "FG-TILE-STA", 600, 9500, 24)
	wo = _wo(s, "FG-TILE-STA", 600, so, mm_priority="High", mm_project_site="Skyline Tower – Residential Floors",
			 mm_thickness_mm=18, mm_size="600 x 600", mm_finish_type="Polished",
			 mm_cutting_list=[{"piece_ref": "T1", "description": "Floor tile", "length_mm": 600, "width_mm": 600,
							   "thickness_mm": 18, "pieces": 1667}])
	_transfer(wo, 600)
	jcs = _job_cards(wo)
	_log(jcs[0], f"{add_days(today(), -2)} 08:00:00", 600, emp("Machine Operator")[:3])
	_log(jcs[1], f"{add_days(today(), -1)} 08:00:00", 180, emp("Skilled Technician")[:2], overtime=True, submit=False)
	log.append(wo.name)

	# 3. Urgent waterjet medallions (Flow 2)
	so = _so(s, "Aurum Hospitality", "FG-INLAY-MED", 60, 18000, 18)
	log.append(_wo(s, "FG-INLAY-MED", 60, so, mm_priority="Urgent", mm_project_site="Aurum Grand Hotel – Lobby").name)

	# 4. Carved jali (Flow 3): the skilled carver is the constraint
	so = _so(s, "Heritage Temple Trust", "FG-JALI-SND", 40, 32000, 28)
	log.append(_wo(s, "FG-JALI-SND", 40, so, mm_priority="Medium", mm_project_site="Temple Mandapam Screens").name)

	# 5. Planned (B): block route (Flow 1), draft
	log.append(_wo(s, "FG-SLB-KAT", 500, submit=False, mm_priority="Medium", mm_capacity_category="B - Planned",
				   expected_delivery_date=add_days(today(), 40), mm_project_site="Vista Villas Phase 2").name)

	# 6. Tentative (C): forecast only
	log.append(_wo(s, "FG-INLAY-MED", 80, submit=False, mm_priority="Low", mm_capacity_category="C - Tentative",
				   expected_delivery_date=add_days(today(), 35), mm_project_site="Grand Arcade Atrium (enquiry)").name)
	return log


def _downtime():
	if frappe.db.count("Downtime Entry", {"mm_downtime_type": ("is", "set")}):
		return
	op = lambda skill: frappe.db.get_value("Employee", {"designation": skill, "status": "Active"})
	start = get_datetime(f"{add_days(today(), 2)} 08:00:00")
	frappe.get_doc({"doctype": "Downtime Entry", "workstation": "Water Jet", "operator": op("Waterjet Operator"), "mm_downtime_type": "Breakdown",
					"stop_reason": "Machine malfunction", "mm_units_affected": 1, "from_time": start,
					"to_time": add_to_date(start, days=2), "remarks": "Pump seal replacement"}
				   ).insert(ignore_permissions=True)
	for d in (10, 11):
		m = get_datetime(f"{add_days(today(), d)} 08:00:00")
		frappe.get_doc({"doctype": "Downtime Entry", "workstation": "Slabs Polishing Machine", "operator": op("Polishing Worker"),
						"mm_downtime_type": "Planned Maintenance", "stop_reason": "Other", "mm_units_affected": 1,
						"from_time": m, "to_time": add_to_date(m, hours=4), "remarks": "Head and belt service"}
					   ).insert(ignore_permissions=True)


def _feasibility(s):
	if frappe.db.count("Capacity Feasibility Check"):
		return
	doc = frappe.get_doc({
		"doctype": "Capacity Feasibility Check", "customer": "Grand Arcade Mall",
		"project_name": "Grand Arcade – Atrium Medallions", "company": s.company, "item_code": "FG-INLAY-MED",
		"qty": 120, "bom_no": frappe.db.get_value("Item", "FG-INLAY-MED", "default_bom"), "wastage_percent": 8,
		"planned_start_date": today(), "required_delivery_date": add_days(today(), 30), "priority": "High",
		"estimated_revenue": 120 * 18000, "include_planned_load": 1,
	})
	doc.insert(ignore_permissions=True)
	doc.run_check()


def _multilevel(s):
	"""Multi-level BOM in both vanilla styles:
	1. one Work Order with 'Use Multi-Level BOM' (sub-assembly operations included), and
	2. a Production Plan that makes separate sub-assembly Work Orders (planner keeps them in sequence)."""
	if frappe.db.exists("Work Order", {"mm_project_site": "Vista Villas Phase 3"}):
		return []
	log = []
	bom = frappe.db.get_value("Item", "FG-SLB-KAT", "default_bom")
	name = frappe.db.get_value("Work Order", {"mm_project_site": "Vista Villas Phase 2", "docstatus": 0})
	if name:
		wo = frappe.get_doc("Work Order", name)
		if wo.bom_no != bom or not wo.use_multi_level_bom:
			wo.bom_no, wo.use_multi_level_bom = bom, 1
			wo.set_work_order_operations()
			wo.save(ignore_permissions=True)
			log.append(f"{wo.name} (multi-level BOM, {len(wo.operations)} operations)")

	so = _so(s, "Vista Villas", "FG-SLB-KAT", 300, 6500, 45)
	pp = frappe.new_doc("Production Plan")
	pp.update({"company": s.company, "get_items_from": "Sales Order", "posting_date": today(),
			   "for_warehouse": s.raw_material_warehouse, "sub_assembly_warehouse": s.wip_warehouse,
			   "skip_available_sub_assembly_item": 0})
	pp.append("sales_orders", {"sales_order": so.name, "sales_order_date": so.transaction_date,
							   "customer": so.customer, "grand_total": so.grand_total})
	pp.get_items()
	for row in pp.po_items:
		row.include_exploded_items = 0
		row.warehouse = s.fg_warehouse
		row.planned_start_date = f"{today()} 08:00:00"
	pp.get_sub_assembly_items()
	pp.insert(ignore_permissions=True)
	pp.submit()
	pp.make_work_order()
	for w in frappe.get_all("Work Order", {"production_plan": pp.name}, pluck="name"):
		frappe.db.set_value("Work Order", w, {"mm_project_site": "Vista Villas Phase 3", "mm_priority": "Medium",
											  "mm_capacity_category": "A - Confirmed"})
	log.append(f"{pp.name} → " + ", ".join(frappe.get_all("Work Order", {"production_plan": pp.name}, pluck="name")))
	return log
