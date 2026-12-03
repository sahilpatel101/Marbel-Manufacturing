"""FRD 18-20: production cost per Work Order — raw material from the Manufacture entry, machinery and
manpower from the vanilla operating-cost components, plus the overtime premium from Job Card time logs."""

import frappe
from frappe import _
from frappe.utils import flt


def execute(filters=None):
	f = frappe._dict(filters or {})
	cond, vals = ["wo.docstatus = 1"], {}
	if f.from_date:
		cond.append("date(wo.planned_start_date) >= %(from_date)s"); vals["from_date"] = f.from_date
	if f.to_date:
		cond.append("date(wo.planned_start_date) <= %(to_date)s"); vals["to_date"] = f.to_date
	if f.item_code:
		cond.append("wo.production_item = %(item_code)s"); vals["item_code"] = f.item_code
	if f.status:
		cond.append("wo.status = %(status)s"); vals["status"] = f.status
	if f.customer:
		cond.append("so.customer = %(customer)s"); vals["customer"] = f.customer
	rows = frappe.db.sql(f"""
		select wo.name, wo.production_item as item, wo.qty, wo.produced_qty, wo.status, so.customer,
			wo.mm_project_site as project, wo.mm_raw_material_cost as raw, wo.mm_machine_cost as machine,
			wo.mm_labour_cost as labour, wo.mm_overtime_cost as overtime, wo.mm_total_cost as total,
			wo.mm_cost_per_unit as per_unit, wo.planned_operating_cost as planned_op, wo.mm_qc_status as qc,
			wo.mm_parent_work_order as parent, wo.mm_rollup_raw_material as r_raw, wo.mm_rollup_machine as r_machine,
			wo.mm_rollup_labour as r_labour, wo.mm_rollup_per_unit as r_unit
		from `tabWork Order` wo left join `tabSales Order` so on so.name = wo.sales_order
		where {' and '.join(cond)} order by wo.planned_start_date desc""", vals, as_dict=True)
	for r in rows:
		r.selling_rate = flt(frappe.db.get_value("Sales Order Item", {"parent": frappe.db.get_value("Work Order", r.name, "sales_order"),
																	   "item_code": r.item}, "base_rate")) if r.customer else 0
		r.margin = (r.selling_rate - flt(r.r_unit or r.per_unit)) / r.selling_rate * 100 if r.selling_rate and (r.r_unit or r.per_unit) else None
	c = lambda label, fn, ft="Currency", w=120, **kw: dict(label=_(label), fieldname=fn, fieldtype=ft, width=w, **kw)
	cols = [
		c("Work Order", "name", "Link", 160, options="Work Order"), c("Item", "item", "Link", 150, options="Item"),
		c("Customer", "customer", "Link", 140, options="Customer"), c("Project / Site", "project", "Data", 160),
		c("Status", "status", "Data", 100), c("Qty", "qty", "Float", 70), c("Produced", "produced_qty", "Float", 80),
		c("Raw Material", "raw"), c("Machinery", "machine"), c("Manpower", "labour"), c("Overtime Premium", "overtime"),
		c("Total Cost", "total"), c("Cost / Unit", "per_unit"), c("Selling Rate", "selling_rate"),
		c("Margin %", "margin", "Percent", 90), c("Planned Op. Cost", "planned_op"), c("QC", "qc", "Data", 90),
		c("Sub-assembly of", "parent", "Link", 150, options="Work Order"),
		c("Roll-up: Base Raw Material", "r_raw", w=170), c("Roll-up: Machinery", "r_machine", w=150),
		c("Roll-up: Manpower", "r_labour", w=150), c("Roll-up Cost / Unit", "r_unit", w=150),
	]
	done = [r for r in rows if flt(r.total)]
	chart = {"data": {"labels": [r.name for r in done], "datasets": [
		{"name": _("Raw Material"), "values": [flt(r.raw) for r in done]},
		{"name": _("Machinery"), "values": [flt(r.machine) for r in done]},
		{"name": _("Manpower"), "values": [flt(r.labour) + flt(r.overtime) for r in done]}]},
		"type": "bar", "barOptions": {"stacked": 1}} if done else None
	return cols, rows, None, chart
