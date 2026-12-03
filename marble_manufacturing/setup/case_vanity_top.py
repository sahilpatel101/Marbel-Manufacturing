"""Worked case: Makrana White vanity tops, a 3-level BOM run end to end on vanilla ERPNext.

Sales Order → Production Plan → Work Orders (FG + sub-assemblies) → Material Request → Purchase Order →
Purchase Receipt → Purchase Invoice → Material Transfer → Job Cards (operators, overtime) →
Manufacture per level → Quality Inspection → Delivery Note → Sales Invoice, with cost roll-up.

All transactions are back-dated to November 2026 so the order is complete as of today.
Idempotent: does nothing if the Sales Order (PO no. PRD/VT/2026/118) already exists.
"""

from datetime import datetime, timedelta

import frappe
from frappe.utils import flt, get_datetime, getdate

CUSTOMER = "Prestige Residency Developers"
SUPPLIER = "Makrana Marble Quarry Co."
CUSTOMER_PO = "PRD/VT/2026/118"
QTY = 80
RATE = 16500

ITEMS = [
	# code, name, group, uom, valuation, batch
	("RM-BLK-MKR", "Makrana White Marble Block (Grade A)", "Raw Material", "Cubic Meter", 240000, 0),
	("SFG-MKR-RAW", "Makrana White Raw Slab 20mm (gang-sawn)", "Sub Assemblies", "Square Meter", 0, 0),
	("SFG-MKR-POL", "Makrana White Polished & Resined Slab 20mm", "Sub Assemblies", "Square Meter", 0, 0),
	("FG-VT-MKR", "Makrana White Vanity Top 1500x600x20 with Bowl Cut-out", "Products", "Nos", 0, 1),
	# scrap: recovered and sold, valued at realisable price
	("SCRAP-MKR-KHANDA", "Makrana White Khanda (block trims & edge pieces)", "Raw Material", "Kg", 3.5, 0),
	("SCRAP-MKR-OFFCUT", "Makrana White Offcuts 20mm (bowl cut-outs, edge strips)", "Raw Material", "Square Meter", 1800, 0),
]

# level 3 → level 1. time = machine hours per BOM quantity; scrap = (item, qty) recovered per BOM quantity
BOMS = [
	# 100 m² of 20 mm slab is 2 m³ of stone: of the 3.6 m³ block, ~1.2 m³ goes to blade kerf (slurry, no value)
	# and ~0.4 m³ (≈1,050 kg) to trims and edge pieces sold as khanda
	("SFG-MKR-RAW", 100, [("Gang Saw", "Gang Saw Machine", 5.5)], [("RM-BLK-MKR", 3.6)],
	 [("SCRAP-MKR-KHANDA", 1050)]),
	("SFG-MKR-POL", 100, [("Polishing", "Slabs Polishing Machine", 5.5), ("Treatment", "Treatment Area", 12)],
	 [("SFG-MKR-RAW", 100), ("RM-CON-EPX", 15), ("RM-CON-ABR", 2)], []),
	# per 4 tops: cut to size 9 min/top, bowl cut-out 12 min, bullnose 2 edges 24 min, finish 18 min, pack 6 min
	("FG-VT-MKR", 4, [("Normal Cutting", "Bridge Cutting", 0.6), ("Waterjet Cutting", "Water Jet", 0.8),
					  ("Profiling", "Profile Machine", 1.6), ("Finishing", "Finishing Station", 1.2),
					  ("Packing", "Packing Area", 0.4)],
	 [("SFG-MKR-POL", 3.8), ("RM-CON-EPX", 0.2), ("RM-CON-CRT", 1)],
	 # 4 tops = 3.6 m² gross; 4 oval bowl cut-outs (0.72 m²) + edge strips (0.18 m²) are reusable offcuts
	 [("SCRAP-MKR-OFFCUT", 0.9)]),
]


def D(s):
	return getdate(s)


@frappe.whitelist()
def run():
	frappe.only_for(("System Manager", "Manufacturing Manager"))
	if frappe.db.exists("Sales Order", {"po_no": CUSTOMER_PO, "docstatus": 1}):
		return "Vanity-top case already exists"
	frappe.flags.mm_no_replan = True
	try:
		log = _run()
	finally:
		frappe.flags.mm_no_replan = False
	from marble_manufacturing.planning import replan

	replan(notify=False)
	frappe.db.commit()
	return log


def _run():
	s = frappe.get_single("Marble Manufacturing Settings")
	log = []
	_masters(s)
	p = _parties(s.company)

	# 1. Sales Order (9 Nov) – 80 vanity tops, delivery 12 Dec
	so = frappe.new_doc("Sales Order")
	so.update({"customer": CUSTOMER, "company": s.company, "transaction_date": D("2026-11-09"),
			   "delivery_date": D("2026-12-12"), "po_no": CUSTOMER_PO, "po_date": D("2026-11-07"),
			   "ignore_pricing_rule": 1, "customer_address": p.cust_bill, "shipping_address_name": p.cust_ship,
			   "contact_person": p.cust_buyer, "company_address": p.factory, "dispatch_address_name": p.factory})
	so.append("items", {"item_code": "FG-VT-MKR", "qty": QTY, "rate": RATE, "delivery_date": so.delivery_date,
						"warehouse": s.fg_warehouse})
	so.insert(ignore_permissions=True)
	so.submit()
	log.append(f"Sales Order {so.name}")

	# 2. Production Plan (vanilla) from the Sales Order: FG + sub-assembly rows (grossed up for 5% wastage
	#    per level), raw material for purchase, then the Work Orders and the Material Request
	from marble_manufacturing.overrides.production_plan import get_items_for_material_requests

	pp = frappe.new_doc("Production Plan")
	pp.update({"company": s.company, "get_items_from": "Sales Order", "posting_date": D("2026-11-09"),
			   "mm_wastage_percent": 5, "sub_assembly_warehouse": s.raw_material_warehouse,
			   "for_warehouse": s.raw_material_warehouse})
	pp.append("sales_orders", {"sales_order": so.name, "sales_order_date": so.transaction_date,
							   "customer": so.customer, "grand_total": so.grand_total})
	pp.get_items()
	for r in pp.po_items:
		r.planned_start_date = get_datetime("2026-11-17 08:00:00")
	pp.insert(ignore_permissions=True)
	pp.get_sub_assembly_items()
	pp.save()
	for it in get_items_for_material_requests(pp.as_dict()):
		if not flt(it.get("quantity")):
			continue  # in stock
		if it.get("item_code") == "RM-BLK-MKR":
			it["quantity"] = 3.2  # quarry blocks come whole: 3.2 m³ covers the plan's 3.17 m³
		pp.append("mr_items", it)
	pp.save()
	pp.submit()
	log.append("Production Plan {0}: {1}; raw material {2}".format(pp.name, ", ".join(
		f"{r.production_item} {flt(r.qty, 2)} (BOM {flt(r.required_qty, 2)})" for r in pp.sub_assembly_items),
		", ".join(f"{r.item_code} {flt(r.quantity, 3)}" for r in pp.mr_items)))

	pp.make_work_order()
	wos = {w.production_item: frappe.get_doc("Work Order", w.name) for w in frappe.get_all(
		"Work Order", {"production_plan": pp.name, "docstatus": 0}, ["name", "production_item"])}
	fg, pol, raw = wos["FG-VT-MKR"], wos["SFG-MKR-POL"], wos["SFG-MKR-RAW"]
	fg.update({"planned_start_date": "2026-11-17 08:00:00", "expected_delivery_date": so.delivery_date,
			   "mm_priority": "High", "mm_project_site": "Prestige Lakeside – Tower B bathrooms", "mm_thickness_mm": 20,
			   "mm_size": "1500 x 600", "mm_finish_type": "Polished", "mm_stone_type": "Makrana White",
			   "mm_allow_capacity_override": 1,
			   "mm_cutting_list": [{"piece_ref": "VT-1", "description": "Vanity top with oval bowl cut-out, 2 edges bullnose",
									"length_mm": 1500, "width_mm": 600, "thickness_mm": 20, "pieces": QTY}]})
	pol.update({"planned_start_date": "2026-11-14 08:00:00", "expected_delivery_date": D("2026-11-16"),
				"mm_allow_capacity_override": 1, "mm_priority": "High"})
	raw.update({"planned_start_date": "2026-11-13 08:00:00", "expected_delivery_date": D("2026-11-13"),
				"mm_allow_capacity_override": 1, "mm_priority": "High"})
	for wo in (fg, pol, raw):
		wo.save()
	for wo in (raw, pol, fg):
		wo.reload()
		wo.submit()
	log.append(f"Work Orders {fg.name} (FG {fg.qty}) ← {pol.name} (polished slab {pol.qty}) ← {raw.name} (raw slab {raw.qty})")

	# 3. Material Request from the plan → Purchase Order → Receipt → Invoice
	pp.reload()
	pp.make_material_request()
	mr = frappe.get_doc("Material Request", frappe.get_all(
		"Material Request Item", {"production_plan": pp.name, "docstatus": 0}, pluck="parent", limit=1)[0])
	mr.transaction_date = D("2026-11-09")
	mr.schedule_date = D("2026-11-12")
	for it in mr.items:
		it.schedule_date = D("2026-11-12")
	mr.save()
	mr.submit()
	from erpnext.stock.doctype.material_request.material_request import make_purchase_order

	po = frappe.get_doc(make_purchase_order(mr.name))
	po.update({"supplier": SUPPLIER, "transaction_date": D("2026-11-10"), "schedule_date": D("2026-11-12"),
			   "ignore_pricing_rule": 1, "supplier_address": p.supp, "contact_person": p.supp_contact,
			   "billing_address": p.factory, "shipping_address": p.factory})
	for it in po.items:
		it.rate = 240000 if it.item_code == "RM-BLK-MKR" else flt(frappe.db.get_value("Item", it.item_code, "valuation_rate"))
		it.schedule_date = D("2026-11-12")
	po.insert(ignore_permissions=True)
	po.submit()
	from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_receipt

	pr = frappe.get_doc(make_purchase_receipt(po.name))
	pr.update({"posting_date": D("2026-11-12"), "posting_time": "11:00:00", "set_posting_time": 1,
			   "supplier_delivery_note": "MMQ/DN/2611/0457", "lr_no": "RJ19-GA-4471"})
	pr.insert(ignore_permissions=True)
	pr.submit()
	log.append(f"Purchase: {mr.name} → {po.name} → {pr.name}")
	try:
		from erpnext.stock.doctype.purchase_receipt.purchase_receipt import make_purchase_invoice

		pi = frappe.get_doc(make_purchase_invoice(pr.name))
		pi.update({"posting_date": D("2026-11-13"), "set_posting_time": 1, "bill_no": "MMQ/INV/2611/0219",
				   "bill_date": D("2026-11-12"), "due_date": D("2026-12-13")})
		pi.insert(ignore_permissions=True)
		pi.submit()
		log.append(f"Purchase Invoice {pi.name}")
	except Exception as e:  # accounting setup of a test company may be incomplete; stock flow does not depend on it
		frappe.log_error("Vanity-top case: purchase invoice skipped")
		log.append(f"Purchase Invoice skipped ({str(e)[:80]})")

	emp = lambda skill: frappe.get_all("Employee", {"designation": skill, "status": "Active"}, pluck="name",
										  order_by="name desc")

	# 4. Level 3 – raw slabs (13 Nov)
	# the quarry block cannot be split: the whole 3.2 m³ block goes to the gang saw (BOM 3.02 + 5% = 3.17)
	_transfer(raw, "2026-11-13 07:30:00", {"RM-BLK-MKR": 3.2})
	_jobs(raw, {"Gang Saw": ("2026-11-13", emp("Machine Operator")[:1], False)})
	_manufacture(raw, "2026-11-13 17:30:00", "2026-11-14")

	# 5. Level 2 – polished & resined slabs (14–16 Nov)
	_transfer(pol, "2026-11-14 07:30:00")
	_jobs(pol, {"Polishing": ("2026-11-14", emp("Polishing Worker")[:2], False),
				"Treatment": ("2026-11-16", emp("General Labour")[:1], True)})
	_manufacture(pol, "2026-11-16 18:30:00", "2026-11-17")

	# 6. Level 1 – vanity tops (17–26 Nov); profiling runs 2 h overtime per day
	_transfer(fg, "2026-11-17 07:30:00")
	# crew = operators per machine (Workstation setting); logged time = machine running time
	_jobs(fg, {"Normal Cutting": ("2026-11-17", emp("Machine Operator")[1:2], False),
			   "Waterjet Cutting": ("2026-11-18", emp("Waterjet Operator")[:1], False),
			   "Profiling": ("2026-11-19", emp("Skilled Technician")[:1], True),
			   "Finishing": ("2026-11-23", emp("Finishing Team")[:1], False),
			   "Packing": ("2026-11-26", emp("Packing Staff")[:2], False)})
	# tight nesting on the bridge saw: 78.9 m² polished slab actually cut (BOM 76 + 5% = 79.8); 0.9 m² goes back
	_manufacture(fg, "2026-11-26 17:30:00", "2026-11-27", {"SFG-MKR-POL": 78.9})
	from erpnext.manufacturing.doctype.work_order.work_order import make_stock_return_entry

	ret = make_stock_return_entry(fg.name)
	if ret:
		ret.update({"posting_date": D("2026-11-26"), "posting_time": "18:00:00", "set_posting_time": 1,
					"remarks": "Unused polished slab returned to stores after cutting"})
		ret.insert(ignore_permissions=True)
		ret.submit()
		log.append(f"Return of unused material {ret.name}")
	log.append("Executed: transfers, job cards, manufacture and QC on all 3 levels")

	# 7. Dispatch and billing (28 Nov)
	from erpnext.selling.doctype.sales_order.sales_order import make_delivery_note

	dn = frappe.get_doc(make_delivery_note(so.name))
	batch = frappe.db.get_value("Batch", {"item": "FG-VT-MKR", "reference_name": fg.name}) or frappe.db.get_value(
		"Batch", {"item": "FG-VT-MKR"})
	dn.update({"posting_date": D("2026-11-28"), "posting_time": "10:00:00", "set_posting_time": 1,
			   "lr_no": "RJ01-GB-9032", "transporter_name": "Shree Ram Roadlines",
			   "customer_address": p.cust_bill, "shipping_address_name": p.cust_ship, "contact_person": p.cust_site,
			   "company_address": p.factory, "dispatch_address_name": p.factory})
	from frappe.contacts.doctype.contact.contact import get_contact_details

	dn.update(get_contact_details(p.cust_site))  # site engineer receives the goods
	for it in dn.items:
		it.warehouse = s.fg_warehouse
		it.use_serial_batch_fields = 1
		it.batch_no = batch
	dn.insert(ignore_permissions=True)
	dn.submit()
	from erpnext.stock.doctype.delivery_note.delivery_note import make_sales_invoice

	si = frappe.get_doc(make_sales_invoice(dn.name))
	si.update({"posting_date": D("2026-11-28"), "set_posting_time": 1, "due_date": D("2026-12-28")})
	si.insert(ignore_permissions=True)
	si.submit()
	log.append(f"Dispatch: {dn.name} (batch {batch}) → {si.name}")

	for wo in (raw, pol, fg):
		from marble_manufacturing.overrides.stock_entry import update_cost

		update_cost(wo.name)
	return log


# --------------------------------------------------------------------------- helpers
# fictitious parties: addresses and contacts as an Indian stone factory would hold them
ADDRESSES = [
	# key, link doctype, link name (None = company), title, type, line1, line2, city, state, pincode, phone, email, flags
	("factory", "Company", None, "Kishangarh Factory", "Billing", "Plot No. G-42, RIICO Industrial Area",
	 "Marble Mandi Road, Madanganj", "Kishangarh", "Rajasthan", "305801", "+91 1463 250 142",
	 "factory@cttest.example", {"is_your_company_address": 1, "is_primary_address": 1, "is_shipping_address": 1}),
	("cust_bill", "Customer", CUSTOMER, "Prestige Residency – Head Office", "Billing", "Office 802, Sai Corporate Park",
	 "Baner Road", "Pune", "Maharashtra", "411045", "+91 20 6720 1180", "accounts@prestigeresidency.example",
	 {"is_primary_address": 1}),
	("cust_ship", "Customer", CUSTOMER, "Prestige Lakeside – Tower B Site", "Shipping", "Survey No. 118/2, Prestige Lakeside",
	 "Near Maan Gaon, Hinjewadi Phase 3", "Pune", "Maharashtra", "411057", "+91 90110 45118",
	 "site.lakeside@prestigeresidency.example", {"is_shipping_address": 1}),
	("supp", "Supplier", SUPPLIER, "Makrana Marble Quarry Co.", "Billing", "Quarry Office, Khasra No. 311",
	 "Ulodi Quarry Belt, Station Road", "Makrana", "Rajasthan", "341505", "+91 1588 242 311",
	 "sales@makranaquarry.example", {"is_primary_address": 1, "is_shipping_address": 1}),
]
CONTACTS = [
	# key, link doctype, link name, first, last, designation, email, mobile, primary
	("cust_buyer", "Customer", CUSTOMER, "Rohit", "Deshmukh", "Purchase Manager", "rohit.deshmukh@prestigeresidency.example",
	 "+91 98220 41118", 1),
	("cust_site", "Customer", CUSTOMER, "Amol", "Patil", "Site Engineer – Tower B", "amol.patil@prestigeresidency.example",
	 "+91 90110 45118", 0),
	("supp_contact", "Supplier", SUPPLIER, "Sanjay", "Kumawat", "Sales Head", "sanjay@makranaquarry.example", "+91 94141 23311", 1),
]


def _parties(company):
	"""Addresses and contacts for company, customer and supplier (idempotent on title / email)."""
	out = frappe._dict()
	frappe.db.set_value("Customer", CUSTOMER, "territory", "India" if frappe.db.exists("Territory", "India") else None)
	for key, dt, name, title, typ, l1, l2, city, state, pin, phone, email, flags in ADDRESSES:
		name = name or company
		existing = frappe.db.get_value("Address", {"address_title": title, "address_type": typ})
		if existing:
			out[key] = existing
			continue
		doc = frappe.get_doc(dict({
			"doctype": "Address", "address_title": title, "address_type": typ, "address_line1": l1,
			"address_line2": l2, "city": city, "state": state, "pincode": pin, "country": "India", "phone": phone,
			"email_id": email, "links": [{"link_doctype": dt, "link_name": name}]}, **flags))
		doc.insert(ignore_permissions=True)
		out[key] = doc.name
	for key, dt, name, first, last, desig, email, mobile, primary in CONTACTS:
		existing = frappe.db.get_value("Contact Email", {"email_id": email}, "parent")
		if existing:
			out[key] = existing
			continue
		doc = frappe.get_doc({
			"doctype": "Contact", "first_name": first, "last_name": last, "designation": desig,
			"company_name": name, "is_primary_contact": primary,
			"email_ids": [{"email_id": email, "is_primary": 1}],
			"phone_nos": [{"phone": mobile, "is_primary_mobile_no": 1}],
			"links": [{"link_doctype": dt, "link_name": name}]})
		doc.insert(ignore_permissions=True)
		out[key] = doc.name
	frappe.db.set_value("Customer", CUSTOMER, {"customer_primary_address": out.cust_bill,
											   "customer_primary_contact": out.cust_buyer})
	frappe.db.set_value("Supplier", SUPPLIER, {"supplier_primary_address": out.supp, "supplier_primary_contact": out.supp_contact})
	return out


def _masters(s):
	from marble_manufacturing.setup.demo import _items as _base_items

	_base_items()
	for code, name, group, uom, val, batch in ITEMS:
		if frappe.db.exists("Item", code):
			continue
		frappe.get_doc({
			"doctype": "Item", "item_code": code, "item_name": name, "description": name, "stock_uom": uom,
			"item_group": group if frappe.db.exists("Item Group", group) else "All Item Groups",
			"is_stock_item": 1, "include_item_in_manufacturing": 1, "valuation_rate": val,
			"has_batch_no": batch, "create_new_batch": batch,
			"batch_number_series": f"{code}-.#####" if batch else None,
		}).insert(ignore_permissions=True)
	for code, bom_qty, ops, mats, scrap in BOMS:
		if frappe.db.get_value("Item", code, "default_bom"):
			continue
		bom = frappe.get_doc({
			"doctype": "BOM", "item": code, "quantity": bom_qty, "company": s.company, "is_active": 1,
			"is_default": 1, "with_operations": 1, "rm_cost_as_per": "Valuation Rate",
			"operations": [{"operation": op, "workstation": ws, "time_in_mins": h * 60, "sequence_id": i,
							"hour_rate": frappe.db.get_value("Workstation", ws, "hour_rate")}
						   for i, (op, ws, h) in enumerate(ops, 1)],
			"items": [{"item_code": i, "qty": q, "bom_no": frappe.db.get_value("Item", i, "default_bom")}
					  for i, q in mats],
			"secondary_items": [{"secondary_item_type": "Scrap", "item_code": i, "qty": q, "stock_qty": q,
								 "uom": frappe.db.get_value("Item", i, "stock_uom"), "conversion_factor": 1,
								 "valuation_type": "Valuation Rate"} for i, q in scrap],
		})
		bom.insert(ignore_permissions=True)
		bom.submit()
	# a two-person station (slab polishing line, packing) costs two operators per machine hour
	for ws in frappe.get_all("Workstation", {"mm_operators_per_unit": (">", 1)}, ["name", "mm_skill", "mm_operators_per_unit"]):
		rate = flt(frappe.db.get_value("Designation", ws.mm_skill, "mm_cost_per_hour")) * flt(ws.mm_operators_per_unit)
		doc = frappe.get_doc("Workstation", ws.name)
		row = next((c for c in doc.workstation_costs if c.operating_component == "Operator Labour"), None)
		if row and flt(row.operating_cost) != rate:
			row.operating_cost = rate
			doc.save(ignore_permissions=True)
	if not frappe.db.exists("Customer", CUSTOMER):
		frappe.get_doc({"doctype": "Customer", "customer_name": CUSTOMER, "customer_type": "Company",
						"customer_group": frappe.db.get_value("Customer Group", {"is_group": 0}) or "All Customer Groups",
						"territory": frappe.db.get_value("Territory", {"is_group": 0}) or "All Territories"}
					   ).insert(ignore_permissions=True)
	if not frappe.db.exists("Supplier", SUPPLIER):
		frappe.get_doc({"doctype": "Supplier", "supplier_name": SUPPLIER, "supplier_type": "Company",
						"supplier_group": frappe.db.get_value("Supplier Group", {"is_group": 0}) or "All Supplier Groups"}
					   ).insert(ignore_permissions=True)
	_parties(s.company)
	# consumables for this order
	# consumables received at the start of November, so they are in stock on the back-dated production days
	short = {"RM-CON-EPX": 25, "RM-CON-ABR": 5, "RM-CON-CRT": 25}
	if not frappe.db.exists("Stock Entry", {"remarks": "Consumables top-up (Nov)", "docstatus": 1}):
		se = frappe.new_doc("Stock Entry")
		se.update({"stock_entry_type": "Material Receipt", "purpose": "Material Receipt", "company": s.company,
				   "posting_date": D("2026-11-02"), "set_posting_time": 1, "remarks": "Consumables top-up (Nov)"})
		for k, v in short.items():
			se.append("items", {"item_code": k, "qty": v, "t_warehouse": s.raw_material_warehouse,
								"basic_rate": frappe.db.get_value("Item", k, "valuation_rate"), "set_basic_rate_manually": 1})
		se.insert(ignore_permissions=True)
		se.submit()


def _entry(wo, purpose, qty, when, actual=None):
	"""actual: item -> quantity really issued / consumed (instead of the proposed one)"""
	from erpnext.manufacturing.doctype.work_order.work_order import make_stock_entry

	se = frappe.get_doc(make_stock_entry(wo.name, purpose, qty))
	for d in se.items:
		if d.s_warehouse and d.item_code in (actual or {}):
			d.qty = actual[d.item_code]
	when = get_datetime(when)
	se.update({"posting_date": when.date(), "posting_time": when.strftime("%H:%M:%S"), "set_posting_time": 1})
	se.insert(ignore_permissions=True)
	se.submit()
	return se


def _transfer(wo, when, actual=None):
	_entry(wo, "Material Transfer for Manufacture", wo.qty, when, actual)


def _manufacture(wo, when, qc_date, actual=None):
	wo.reload()
	se = _entry(wo, "Manufacture", wo.qty, when, actual)
	qi_name = frappe.db.get_value("Quality Inspection", {"reference_type": "Stock Entry", "reference_name": se.name,
														 "docstatus": 0})
	if qi_name:
		qi = frappe.get_doc("Quality Inspection", qi_name)
		qi.update({"report_date": D(qc_date), "status": "Accepted", "sample_size": min(flt(wo.qty), 5),
				   "remarks": "Thickness 20 ±0.5 mm, gloss ≥ 85 GU, no chipping, veining matched to approved sample"})
		qi.submit()


def _jobs(wo, plan):
	"""plan: operation -> (start date, employees, overtime). Spreads the operation's machine time over
	8-hour days (Sundays off), shared by the employees; with overtime each day also gets 2 h after 16:00."""
	for jc_name in frappe.get_all("Job Card", {"work_order": wo.name, "docstatus": 0}, pluck="name",
								   order_by="sequence_id asc, name asc"):
		jc = frappe.get_doc("Job Card", jc_name)
		start, employees, overtime = plan[jc.operation]
		total_h = flt(frappe.db.get_value("Work Order Operation", jc.operation_id, "time_in_mins")) / 60.0
		per_emp = total_h  # the whole crew works the machine for its full running time
		day = datetime.combine(D(start), datetime.min.time())
		left = per_emp
		chunks = []
		while left > 1e-6:
			if day.weekday() == 6:
				day += timedelta(days=1)
				continue
			normal = min(8.0, left)
			chunks.append((day + timedelta(hours=8), normal, 0))
			left -= normal
			if overtime and left > 1e-6:
				ot = min(2.0, left)
				chunks.append((day + timedelta(hours=16), ot, 1))
				left -= ot
			day += timedelta(days=1)
		jc.posting_date = D(start)
		for e_i, emp in enumerate(employees):
			for c_i, (t0, hrs, ot) in enumerate(chunks):
				last = e_i == 0 and c_i == len(chunks) - 1
				jc.append("time_logs", {"from_time": t0, "to_time": t0 + timedelta(hours=hrs), "employee": emp,
										"completed_qty": flt(jc.for_quantity) if last else 0, "mm_overtime": ot})
		jc.save(ignore_permissions=True)
		jc.submit()
