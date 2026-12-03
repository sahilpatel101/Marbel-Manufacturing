"""Customisations on top of the vanilla Work Order (the FRD "Production Order")."""

import math

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, today

from erpnext.manufacturing.doctype.bom.bom import get_bom_items_as_dict
from erpnext.manufacturing.doctype.work_order.work_order import find_bom_item


def before_validate(doc, method=None):
	s = frappe.get_cached_doc("Marble Manufacturing Settings")
	if doc.is_new() and doc.production_plan and not doc.mm_wastage_percent:  # made by a Production Plan
		doc.mm_wastage_percent = frappe.db.get_value("Production Plan", doc.production_plan, "mm_wastage_percent")
	if doc.production_plan_sub_assembly_item and not doc.mm_parent_work_order:
		from marble_manufacturing.planning import parent_work_order

		doc.mm_parent_work_order = parent_work_order(doc)
	if doc.mm_wastage_percent is None or (doc.is_new() and not doc.mm_wastage_percent):
		doc.mm_wastage_percent = flt(s.default_wastage_percent)
	doc.mm_priority = doc.mm_priority or s.default_priority or "Medium"
	doc.mm_capacity_category = doc.mm_capacity_category or "A - Confirmed"
	doc.wip_warehouse = doc.wip_warehouse or s.wip_warehouse
	doc.fg_warehouse = doc.fg_warehouse or s.fg_warehouse
	doc.scrap_warehouse = doc.scrap_warehouse or s.get("scrap_warehouse")  # BOM scrap rows (offcuts, khanda)
	doc.source_warehouse = doc.source_warehouse or s.raw_material_warehouse
	if doc.sales_order and not doc.expected_delivery_date:  # e.g. Work Orders made by a Production Plan
		doc.expected_delivery_date = frappe.db.get_value(
			"Sales Order Item", {"parent": doc.sales_order, "item_code": doc.production_item}, "delivery_date"
		) or frappe.db.get_value("Sales Order", doc.sales_order, "delivery_date")
	if doc.is_new() and doc.sales_order and not doc.mm_project_site:
		doc.mm_project_site = frappe.db.get_value("Sales Order", doc.sales_order, "project") or frappe.db.get_value(
			"Sales Order", doc.sales_order, "customer_name")
	apply_wastage(doc)  # also before vanilla's validate: its whole-number check runs on required_qty


def validate(doc, method=None):
	apply_wastage(doc)
	summarise_cutting_list(doc)


def apply_wastage(doc):
	"""FRD 6: required raw material = BOM qty x (1 + wastage %). Recomputed from the BOM every time,
	so it stays idempotent with vanilla's own reset of required_qty."""
	if not (doc.bom_no and doc.qty) or doc.docstatus == 2:
		return
	w = flt(doc.mm_wastage_percent) / 100.0
	items = get_bom_items_as_dict(doc.bom_no, doc.company, qty=doc.qty, fetch_exploded=doc.use_multi_level_bom)
	for d in doc.get("required_items"):
		bom_item = find_bom_item(items, d)
		if not bom_item:
			continue
		base = flt(bom_item.get("qty"))
		qty = base * (1 + w)
		if cint(frappe.get_cached_value("UOM", d.stock_uom, "must_be_whole_number")):
			qty = math.ceil(qty - 1e-9)
		d.mm_planned_qty = base
		d.mm_wastage_qty = qty - base
		d.required_qty = flt(qty, d.precision("required_qty"))
		if d.rate:
			d.amount = flt(d.rate) * d.required_qty


def summarise_cutting_list(doc):
	rows = doc.get("mm_cutting_list") or []
	if not rows:
		return
	total = 0.0
	for r in rows:
		if flt(r.length_mm) and flt(r.width_mm):
			r.area_sqm = flt(r.length_mm) * flt(r.width_mm) / 1e6 * (cint(r.pieces) or 1)
		total += flt(r.area_sqm)
	pieces = sum(cint(r.pieces) or 1 for r in rows)
	doc.mm_estimation_details = _("{0} pieces, {1} m² net cut area; with {2}% wastage: {3} m² gross").format(
		pieces, flt(total, 3), flt(doc.mm_wastage_percent), flt(total * (1 + flt(doc.mm_wastage_percent) / 100), 3))


def before_submit(doc, method=None):
	"""FRD 13 & 38: release only when finite capacity can meet the order (management may override)."""
	if doc.mm_capacity_category == "C - Tentative":
		frappe.throw(_("A Tentative (category C) order is a forecast only. Change Capacity Category to A or B to release it."))
	if doc.mm_allow_capacity_override:
		frappe.msgprint(_("Capacity check overridden by management."), indicator="orange", alert=True)
		return
	from marble_manufacturing.planning import check_release

	problems = list(check_release(doc))
	if problems:
		frappe.throw(
			"<br>".join(["• " + p for p in problems])
			+ "<br><br>" + _("Run a Capacity Feasibility Check, change priority / delivery date, or tick "
							 "'Management Override' in the Stone Planning tab."),
			title=_("Cannot release: insufficient capacity"),
		)


def after_insert(doc, method=None):
	"""FRD 5: technical documents attached to the Sales Order travel to the Work Order."""
	if not doc.sales_order:
		return
	for f in frappe.get_all("File", filters={"attached_to_doctype": "Sales Order", "attached_to_name": doc.sales_order},
							fields=["file_url", "file_name", "is_private"]):
		frappe.get_doc({"doctype": "File", "file_url": f.file_url, "file_name": f.file_name, "is_private": f.is_private,
						"attached_to_doctype": "Work Order", "attached_to_name": doc.name}).insert(ignore_permissions=True)
