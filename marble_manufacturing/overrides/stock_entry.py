"""Production costing (FRD 18-20) and wastage (FRD 6) from vanilla stock entries and job cards."""

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import flt, fmt_money

from marble_manufacturing.planning import LABOUR_COMPONENT, enqueue_replan


def on_change(doc, method=None):
	if not doc.work_order:
		return
	if doc.purpose == "Manufacture":
		update_cost(doc.work_order)
		if method == "on_submit":
			make_quality_inspection(doc)
		else:
			frappe.db.set_value("Work Order", doc.work_order, "mm_qc_status", None)
	enqueue_replan()


# --------------------------------------------------------------------------- wastage
def is_consumed(d):
	return bool(d.s_warehouse) and not d.is_finished_item and not d.secondary_item_type


def is_scrap(d):
	return bool(d.t_warehouse) and not d.s_warehouse and not d.is_finished_item and bool(
		d.secondary_item_type or d.get("bom_secondary_item"))


def standard_qty(se):
	"""BOM quantity of each raw material for the finished qty of this entry (no wastage allowance)."""
	from erpnext.manufacturing.doctype.bom.bom import get_bom_items_as_dict

	exploded = se.use_multi_level_bom
	if se.work_order:
		exploded = frappe.db.get_value("Work Order", se.work_order, "use_multi_level_bom")
	out = defaultdict(float)
	for d in (get_bom_items_as_dict(se.bom_no, se.company, qty=flt(se.fg_completed_qty), fetch_exploded=exploded) or {}).values():
		out[d.item_code] += flt(d.qty)
	return out


def set_wastage(doc, method=None):
	"""Manufacture entry: for every consumed row, standard qty (BOM) vs consumed qty = wastage qty and value;
	scrap rows received from the BOM (offcuts / khanda) are the recovered part of it."""
	fields = ("mm_standard_qty", "mm_wastage_qty", "mm_wastage_percent", "mm_wastage_value")
	if doc.purpose != "Manufacture" or not doc.bom_no or not flt(doc.fg_completed_qty):
		return
	std = standard_qty(doc)
	consumed = defaultdict(float)
	for d in doc.items:
		if is_consumed(d):
			consumed[d.original_item or d.item_code] += flt(d.transfer_qty)
	standard_value = wastage_value = scrap_value = 0.0
	lines = []
	for d in doc.items:
		for f in fields:
			d.set(f, 0)
		if is_scrap(d):
			scrap_value += flt(d.basic_amount)
			lines.append(_("{0}: {1} {2} recovered to {3} ({4})").format(
				d.item_code, flt(d.transfer_qty, 3), d.stock_uom, d.t_warehouse, fmt_money(d.basic_amount, currency=None)))
			continue
		if not is_consumed(d):
			continue
		item = d.original_item or d.item_code
		share = flt(d.transfer_qty) / consumed[item] if consumed[item] else 0
		d.mm_standard_qty = flt(std.get(item, 0) * share, d.precision("transfer_qty"))
		d.mm_wastage_qty = flt(d.transfer_qty) - d.mm_standard_qty
		d.mm_wastage_percent = d.mm_wastage_qty / d.mm_standard_qty * 100 if d.mm_standard_qty else 0
		rate = flt(d.valuation_rate) or flt(d.basic_rate)
		d.mm_wastage_value = d.mm_wastage_qty * rate
		standard_value += d.mm_standard_qty * rate
		wastage_value += d.mm_wastage_value
		if abs(d.mm_wastage_qty) > 1e-9:
			lines.append(_("{0}: consumed {1} vs BOM {2} {3} → wastage {4} ({5}%) = {6}").format(
				item, flt(d.transfer_qty, 3), flt(d.mm_standard_qty, 3), d.stock_uom, flt(d.mm_wastage_qty, 3),
				flt(d.mm_wastage_percent, 2), fmt_money(d.mm_wastage_value, currency=None)))
	doc.mm_standard_material_value = standard_value
	doc.mm_wastage_value = wastage_value
	doc.mm_wastage_percent = wastage_value / standard_value * 100 if standard_value else 0
	doc.mm_scrap_value = scrap_value
	doc.mm_wastage_details = "\n".join(lines)


def update_wastage(work_order):
	"""Work Order level: actual wastage of all submitted Manufacture entries against the planned wastage %."""
	wo = frappe.get_doc("Work Order", work_order)
	rows = frappe.db.sql(
		"""select coalesce(nullif(d.original_item, ''), d.item_code) item, sum(d.transfer_qty) qty,
		sum(d.mm_standard_qty) std, sum(d.mm_wastage_qty) wq, sum(d.mm_wastage_value) wv,
		sum(d.mm_standard_qty * coalesce(nullif(d.valuation_rate, 0), d.basic_rate)) sv
		from `tabStock Entry Detail` d join `tabStock Entry` se on se.name = d.parent
		where se.work_order = %s and se.purpose = 'Manufacture' and se.docstatus = 1
		and ifnull(d.s_warehouse, '') != '' and d.is_finished_item = 0 and ifnull(d.secondary_item_type, '') = ''
		group by item""", work_order, as_dict=True)
	by_item = {r.item: r for r in rows}
	scrap = frappe.db.sql(
		"""select coalesce(sum(d.basic_amount), 0) from `tabStock Entry Detail` d
		join `tabStock Entry` se on se.name = d.parent
		where se.work_order = %s and se.purpose = 'Manufacture' and se.docstatus = 1
		and ifnull(d.t_warehouse, '') != '' and ifnull(d.s_warehouse, '') = '' and d.is_finished_item = 0
		and (ifnull(d.secondary_item_type, '') != '' or ifnull(d.bom_secondary_item, '') != '')""", work_order)[0][0]
	w = flt(wo.mm_wastage_percent) / 100.0
	planned = standard = actual = 0.0
	lines = []
	for d in wo.required_items:
		r = by_item.get(d.item_code)
		qty = r and flt(r.wq) or 0
		pct = qty / flt(r.std) * 100 if r and flt(r.std) else 0
		frappe.db.set_value("Work Order Item", d.name, {
			"mm_actual_wastage_qty": qty, "mm_actual_wastage_percent": pct, "mm_wastage_value": r and flt(r.wv) or 0,
		}, update_modified=False)
		if not r:
			continue
		standard += flt(r.sv)
		planned += flt(r.sv) * w
		actual += flt(r.wv)
		if flt(r.std):
			lines.append(_("{0}: BOM {1}, planned wastage {2} ({3}%), actual {4} ({5}%)").format(
				d.item_code, flt(r.std, 3), flt(flt(r.std) * w, 3), flt(wo.mm_wastage_percent), flt(qty, 3), flt(pct, 2)))
	frappe.db.set_value("Work Order", work_order, {
		"mm_standard_material_value": standard, "mm_planned_wastage_value": planned,
		"mm_actual_wastage_value": actual, "mm_wastage_variance_value": actual - planned,
		"mm_actual_wastage_percent": actual / standard * 100 if standard else 0,
		"mm_scrap_recovered_value": flt(scrap),
		"mm_wastage_details": "\n".join(lines),
	}, update_modified=False)
	return flt(scrap)


def overtime_premium(work_order):
	rows = frappe.db.sql(
		"""select tl.employee, tl.time_in_mins from `tabJob Card Time Log` tl
		join `tabJob Card` jc on jc.name = tl.parent
		where jc.work_order = %s and jc.docstatus = 1 and tl.mm_overtime = 1""", work_order, as_dict=True)
	total = 0.0
	for r in rows:
		rate, mult = labour_rate(r.employee)
		total += flt(r.time_in_mins) / 60.0 * rate * max(mult - 1, 0)
	return total


def labour_rate(employee):
	if not employee:
		return 0.0, 1.5
	override, designation = frappe.db.get_value("Employee", employee, ["mm_labour_cost_per_hour", "designation"]) or (0, None)
	rate, mult = (frappe.db.get_value("Designation", designation, ["mm_cost_per_hour", "mm_overtime_multiplier"])
				  if designation else (0, 1.5)) or (0, 1.5)
	return flt(override) or flt(rate), flt(mult) or 1.5


def update_cost(work_order):
	raw = frappe.db.sql(
		"""select coalesce(sum(d.basic_amount), 0) from `tabStock Entry Detail` d
		join `tabStock Entry` se on se.name = d.parent
		where se.work_order = %s and se.purpose = 'Manufacture' and se.docstatus = 1
		and ifnull(d.s_warehouse, '') != '' and d.is_finished_item = 0""", work_order)[0][0]
	machine = labour = other = 0.0
	for c in frappe.db.sql(
		"""select c.operating_component, c.amount from `tabLanded Cost Taxes and Charges` c
		join `tabStock Entry` se on se.name = c.parent
		where c.parenttype = 'Stock Entry' and se.work_order = %s and se.purpose = 'Manufacture' and se.docstatus = 1""",
		work_order, as_dict=True):
		if c.operating_component == LABOUR_COMPONENT:
			labour += flt(c.amount)
		elif c.operating_component:
			machine += flt(c.amount)
		else:
			other += flt(c.amount)
	ot = overtime_premium(work_order)
	scrap = update_wastage(work_order)
	produced = flt(frappe.db.get_value("Work Order", work_order, "produced_qty"))
	# scrap / offcuts received into the scrap yard are credited, as vanilla does in the FG valuation
	total = flt(raw) - scrap + machine + labour + other + ot
	frappe.db.set_value("Work Order", work_order, {
		"mm_raw_material_cost": raw, "mm_machine_cost": machine + other, "mm_labour_cost": labour,
		"mm_overtime_cost": ot, "mm_total_cost": total, "mm_cost_per_unit": total / produced if produced else 0,
	}, update_modified=False)
	r = rolled_cost(work_order)
	frappe.db.set_value("Work Order", work_order, {
		"mm_rollup_raw_material": r.raw, "mm_rollup_machine": r.machine, "mm_rollup_labour": r.labour,
		"mm_rollup_per_unit": (r.raw + r.machine + r.labour) / produced if produced else 0,
	}, update_modified=False)


def rolled_cost(work_order, depth=0):
	"""Multi-level BOM: split the value of consumed sub-assemblies back into base raw material, machinery
	and manpower of the sub-assembly Work Orders that produced them (pro rata on quantity)."""
	out = frappe._dict(raw=0.0, machine=0.0, labour=0.0)
	wo = frappe.db.get_value("Work Order", work_order, ["mm_machine_cost", "mm_labour_cost", "mm_overtime_cost", "mm_scrap_recovered_value"], as_dict=True)
	out.machine, out.labour = flt(wo.mm_machine_cost), flt(wo.mm_labour_cost) + flt(wo.mm_overtime_cost)
	out.raw = -flt(wo.mm_scrap_recovered_value)  # raw material is net of the scrap this level recovered
	children = {c.production_item: c for c in frappe.get_all(
		"Work Order", filters={"mm_parent_work_order": work_order, "docstatus": 1},
		fields=["name", "production_item", "produced_qty"])} if depth < 10 else {}
	for d in frappe.db.sql(
		"""select d.item_code, sum(d.transfer_qty) qty, sum(d.basic_amount) amount from `tabStock Entry Detail` d
		join `tabStock Entry` se on se.name = d.parent
		where se.work_order = %s and se.purpose = 'Manufacture' and se.docstatus = 1
		and ifnull(d.s_warehouse, '') != '' and d.is_finished_item = 0 group by d.item_code""", work_order, as_dict=True):
		child = children.get(d.item_code)
		if child and flt(child.produced_qty):
			share = flt(d.qty) / flt(child.produced_qty)
			c = rolled_cost(child.name, depth + 1)
			out.raw += c.raw * share
			out.machine += c.machine * share
			out.labour += c.labour * share
		else:
			out.raw += flt(d.amount)
	return out


def make_quality_inspection(se):
	"""FRD 22: finished goods go to QC. A draft Quality Inspection is prepared on the Manufacture entry."""
	fg = next((d for d in se.items if d.is_finished_item), None)
	if not fg or frappe.db.exists("Quality Inspection", {"reference_type": "Stock Entry", "reference_name": se.name,
														 "docstatus": ("<", 2)}):
		return
	template = "Marble Finished Goods" if frappe.db.exists("Quality Inspection Template", "Marble Finished Goods") else None
	qi = frappe.get_doc({
		"doctype": "Quality Inspection", "inspection_type": "In Process", "reference_type": "Stock Entry",
		"reference_name": se.name, "item_code": fg.item_code, "batch_no": fg.get("batch_no"), "sample_size": 1,
		"inspected_by": frappe.session.user if frappe.session.user != "Guest" else "Administrator",
		"quality_inspection_template": template, "company": se.company, "status": "Accepted",
		"remarks": "Auto-created for Work Order {0}".format(se.work_order),
	})
	qi.flags.ignore_mandatory = True
	if template:
		qi.get_item_specification_details()
		for r in qi.readings:  # pre-filled with the expected value; the inspector edits what differs
			r.reading_value = r.value
	qi.manual_inspection = 1
	qi.insert(ignore_permissions=True)
	frappe.db.set_value("Work Order", se.work_order, {"mm_qc_status": "Pending", "mm_quality_inspection": qi.name})
