"""Vanilla Production Plan (Sales Order → sub-assembly Work Orders → Material Request) with stone wastage.

Vanilla explodes the BOM at its bare ratio. Every Work Order of this app issues BOM qty x (1 + wastage %)
(FRD 6), so each level needs more of the level below. Here the plan's sub-assembly quantities and its
raw materials for purchase are grossed up level by level, with the same rounding the Work Order uses.
Stock that vanilla already netted off ("Skip Available Sub Assembly Item") stays netted off.
"""

import json
import math
from collections import defaultdict

import frappe
from frappe.utils import cint, flt


def wastage_percent(doc):
	if doc.get("mm_wastage_percent") is None or (not doc.get("name") and not doc.get("mm_wastage_percent")):
		return flt(frappe.get_cached_doc("Marble Manufacturing Settings").default_wastage_percent)
	return flt(doc.get("mm_wastage_percent"))


def _whole_item(item_code):
	uom = frappe.get_cached_value("Item", item_code, "stock_uom")
	return cint(frappe.get_cached_value("UOM", uom, "must_be_whole_number")) if uom else 0


def bom_ratios(bom_no):
	"""item -> stock qty per one unit of the BOM's item"""
	bom = frappe.get_cached_doc("BOM", bom_no)
	out = defaultdict(float)
	for it in bom.items:
		out[it.item_code] += flt(it.stock_qty) / (flt(bom.quantity) or 1)
	return out


def gross(qty, ratio, w, item_code):
	need = flt(qty) * ratio * (1 + w)
	return math.ceil(need - 1e-9) if _whole_item(item_code) else need


def _po_for(row, po_items):
	"""Plan row a sub-assembly row belongs to (vanilla leaves the link empty if fetched before the first save)."""
	by_name = {p.get("name"): p for p in po_items}
	if row.get("production_plan_item") in by_name:
		return by_name[row.production_plan_item]
	for p in po_items:
		if p.get("bom_no") and row.production_item in bom_ratios(p.get("bom_no")):
			return p
	return po_items[0] if len(po_items) == 1 else None


def validate(doc, method=None):
	if doc.get("mm_wastage_percent") is None or (doc.is_new() and not doc.mm_wastage_percent):
		doc.mm_wastage_percent = wastage_percent(doc)
	if not doc.sub_assembly_items or doc.combine_sub_items:
		return
	w = flt(doc.mm_wastage_percent) / 100.0
	po_items = [p for p in doc.po_items if p.bom_no]
	made = {}  # indent -> (bom, qty) of the latest row at that level
	for r in doc.sub_assembly_items:
		base = flt(r.qty) - flt(r.mm_wastage_qty)  # what vanilla (or the planner) set
		indent = cint(r.indent)
		if indent == 0:
			po = _po_for(r, po_items)
			parent = (po.bom_no, flt(po.planned_qty)) if po else None
		else:
			parent = made.get(indent - 1)
		if r.type_of_manufacturing != "In House" or not parent or not w:
			r.mm_wastage_qty = 0
			r.qty = r.stock_qty = base
			made[indent] = (r.bom_no, base)
			continue
		need = gross(parent[1], bom_ratios(parent[0]).get(r.production_item, 0), w, r.production_item)
		netted = max(0.0, flt(r.required_qty) - base)  # stock vanilla already counted as available
		qty = max(0.0, need - netted) if base > 0 else 0.0
		qty = flt(max(qty, base), r.precision("qty"))
		r.mm_wastage_qty = flt(qty - base, r.precision("qty"))
		r.qty = r.stock_qty = qty
		made[indent] = (r.bom_no, qty)


def raw_needs(doc):
	"""(sales order, BOM, item) -> raw material the Work Orders of the plan will issue, incl. wastage."""
	w = wastage_percent(doc) / 100.0
	rows = [frappe._dict(r) for r in (doc.get("sub_assembly_items") or [])]
	in_house = {r.production_item for r in rows if (r.type_of_manufacturing or "In House") == "In House"}
	made = [(p.get("sales_order"), p.get("bom_no"), flt(p.get("planned_qty")))
			for p in (doc.get("po_items") or []) if p.get("bom_no")]
	made += [(r.sales_order, r.bom_no, flt(r.qty)) for r in rows
			 if r.bom_no and (r.type_of_manufacturing or "In House") == "In House"]
	out = defaultdict(float)
	for so, bom_no, qty in made:
		for item, ratio in bom_ratios(bom_no).items():
			if item not in in_house:
				out[(so or None, bom_no, item)] += gross(qty, ratio, w, item)
	return out


@frappe.whitelist()
def get_items_for_material_requests(doc, warehouses=None, get_parent_warehouse_data=None):
	"""Vanilla "Get Raw Materials for Purchase", plus the wastage every Work Order will issue on top."""
	from erpnext.manufacturing.doctype.production_plan.production_plan import (
		get_items_for_material_requests as vanilla,
	)

	items = vanilla(doc, warehouses, get_parent_warehouse_data)
	d = frappe._dict(json.loads(doc) if isinstance(doc, str) else doc)
	if not flt(wastage_percent(d)):
		return items
	needs = raw_needs(d)
	for it in items:
		target = needs.get((it.get("sales_order") or None, it.get("from_bom"), it.get("item_code")))
		delta = flt(target) - flt(it.get("required_bom_qty"))
		if not target or delta <= 1e-9:
			continue
		cf = flt(it.get("conversion_factor")) or 1
		if flt(it.get("quantity")) > 0:  # already short: the extra issue is short as well
			qty = flt(it.get("quantity")) + delta / cf
		else:
			stock = flt(it.get("actual_qty") if d.get("ignore_existing_ordered_qty") else it.get("projected_qty"))
			qty = max(0.0, target - stock) / cf
		uom = it.get("uom")
		if uom and cint(frappe.get_cached_value("UOM", uom, "must_be_whole_number")):
			qty = math.ceil(qty - 1e-9)
		it["required_bom_qty"] = target
		it["quantity"] = qty
	return items
