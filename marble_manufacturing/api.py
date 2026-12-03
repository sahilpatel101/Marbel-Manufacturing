import frappe
from frappe import _
from frappe.utils import flt, getdate, now_datetime, today


def has_app_permission():
	roles = set(frappe.get_roles())
	return bool(roles & {"System Manager", "Manufacturing Manager", "Manufacturing User", "Quality Manager"})


@frappe.whitelist()
def material_availability(work_order):
	"""FRD 14: required (incl. wastage) vs. available in the source warehouse and company-wide."""
	wo = frappe.get_doc("Work Order", work_order)
	wo.check_permission("read")
	rows = []
	for d in wo.required_items:
		pending = max(flt(d.required_qty) - flt(d.transferred_qty), 0)
		at_source = flt(frappe.db.get_value("Bin", {"item_code": d.item_code, "warehouse": d.source_warehouse}, "actual_qty"))
		total = flt(frappe.db.sql("select sum(actual_qty) from tabBin where item_code=%s", d.item_code)[0][0])
		rows.append({"item_code": d.item_code, "item_name": d.item_name, "uom": d.stock_uom,
					 "bom_qty": flt(d.mm_planned_qty) or flt(d.required_qty), "wastage_qty": flt(d.mm_wastage_qty),
					 "required_qty": flt(d.required_qty), "transferred_qty": flt(d.transferred_qty), "pending_qty": pending,
					 "source_warehouse": d.source_warehouse, "available_at_source": at_source, "available_total": total,
					 "shortage": max(pending - at_source, 0)})
	return rows


@frappe.whitelist()
def make_shortage_material_request(work_order):
	"""Vanilla Material Request (Purchase) for every raw material short at the source warehouse."""
	wo = frappe.get_doc("Work Order", work_order)
	short = [r for r in material_availability(work_order) if r["shortage"] > 0]
	if not short:
		frappe.throw(_("No material shortage for {0}").format(work_order))
	mr = frappe.new_doc("Material Request")
	mr.material_request_type = "Purchase"
	mr.company = wo.company
	mr.transaction_date = today()
	mr.schedule_date = wo.planned_start_date and str(wo.planned_start_date)[:10] or today()
	if str(mr.schedule_date) < today():
		mr.schedule_date = today()
	for r in short:
		mr.append("items", {"item_code": r["item_code"], "qty": r["shortage"], "warehouse": r["source_warehouse"],
							"schedule_date": mr.schedule_date, "work_order": wo.name if mr.meta.get_field("work_order") else None})
	mr.insert()
	return mr.name


@frappe.whitelist()
def make_sub_assembly_work_orders(work_order):
	"""Multi-level BOM without exploding: one draft Work Order per sub-assembly (BOM item that has its own
	BOM), linked to the parent so the planner schedules it first. Sub-assemblies of sub-assemblies follow."""
	parent = frappe.get_doc("Work Order", work_order)
	parent.check_permission("write")
	if parent.use_multi_level_bom:
		frappe.throw(_("This Work Order already includes sub-assembly operations (Use Multi-Level BOM is ticked)."))
	created = []

	def make(parent_wo, bom_no, qty):
		for it in frappe.get_doc("BOM", bom_no).items:
			if not it.bom_no:
				continue
			# what the parent will actually draw (BOM qty + the parent's wastage %), not the bare BOM qty
			row = next((r for r in parent_wo.get("required_items") or [] if r.item_code == it.item_code), None)
			need = flt(row.required_qty) if row else flt(it.stock_qty) / flt(
				frappe.db.get_value("BOM", bom_no, "quantity") or 1) * flt(qty)
			if frappe.db.exists("Work Order", {"mm_parent_work_order": parent_wo.name, "production_item": it.item_code,
											   "docstatus": ("<", 2)}):
				continue
			wo = frappe.new_doc("Work Order")
			wo.update({
				"production_item": it.item_code, "bom_no": it.bom_no, "qty": need, "company": parent_wo.company,
				"stock_uom": frappe.db.get_value("Item", it.item_code, "stock_uom"),
				"item_name": frappe.db.get_value("Item", it.item_code, "item_name"),
				"use_multi_level_bom": 0, "mm_parent_work_order": parent_wo.name,
				"mm_capacity_category": parent_wo.mm_capacity_category, "mm_priority": parent_wo.mm_priority,
				"mm_project_site": parent_wo.mm_project_site, "sales_order": None, "project": parent_wo.project,
				"planned_start_date": now_datetime(),
				"expected_delivery_date": getdate(parent_wo.planned_start_date) if parent_wo.planned_start_date else None,
				"fg_warehouse": parent_wo.source_warehouse or parent_wo.wip_warehouse,
			})
			wo.set_work_order_operations()
			wo.insert()
			created.append(wo.name)
			make(wo, it.bom_no, need)

	make(parent, parent.bom_no, parent.qty)
	if not created:
		frappe.msgprint(_("No sub-assembly (BOM item with its own BOM) needs a Work Order."))
	from marble_manufacturing.planning import enqueue_replan

	enqueue_replan()
	return created
