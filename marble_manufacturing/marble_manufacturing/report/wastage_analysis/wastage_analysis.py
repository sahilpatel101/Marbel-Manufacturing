"""FRD 6: wastage per Work Order and raw material - planned (BOM qty x wastage %) vs actual on the
Manufacture entries (consumed - BOM qty for the qty produced), with its value and the scrap recovered."""

import frappe
from frappe import _
from frappe.utils import flt


def execute(filters=None):
	f = frappe._dict(filters or {})
	cond, vals = ["wo.docstatus = 1"], {}
	if f.work_order:
		cond.append("wo.name = %(wo)s"); vals["wo"] = f.work_order
	if f.production_item:
		cond.append("wo.production_item = %(fg)s"); vals["fg"] = f.production_item
	if f.from_date:
		cond.append("date(wo.planned_start_date) >= %(from)s"); vals["from"] = f.from_date
	if f.to_date:
		cond.append("date(wo.planned_start_date) <= %(to)s"); vals["to"] = f.to_date
	where = " and ".join(cond)
	wos = frappe.db.sql(f"""select wo.name, wo.production_item, wo.status, wo.qty, wo.produced_qty,
		wo.mm_wastage_percent from `tabWork Order` wo where {where} order by wo.name desc""", vals, as_dict=True)
	if not wos:
		return columns(), []
	names = [w.name for w in wos]
	planned = {}
	for r in frappe.db.sql("""select parent, item_code, stock_uom, mm_planned_qty, mm_wastage_qty, required_qty, idx
		from `tabWork Order Item` where parent in %(n)s order by idx""", {"n": names}, as_dict=True):
		planned.setdefault(r.parent, []).append(r)
	actual = {(r.work_order, r.item): r for r in frappe.db.sql("""
		select se.work_order, coalesce(nullif(d.original_item, ''), d.item_code) item, sum(d.transfer_qty) consumed,
			sum(d.mm_standard_qty) std, sum(d.mm_wastage_qty) wq, sum(d.mm_wastage_value) wv,
			sum(d.basic_amount) / nullif(sum(d.transfer_qty), 0) rate
		from `tabStock Entry Detail` d join `tabStock Entry` se on se.name = d.parent
		where se.work_order in %(n)s and se.purpose = 'Manufacture' and se.docstatus = 1
			and ifnull(d.s_warehouse, '') != '' and d.is_finished_item = 0 and ifnull(d.secondary_item_type, '') = ''
		group by se.work_order, item""", {"n": names}, as_dict=True)}
	scrap = frappe.db.sql("""
		select se.work_order, d.item_code, d.stock_uom, d.secondary_item_type, d.t_warehouse,
			sum(d.transfer_qty) qty, sum(d.basic_amount) amount
		from `tabStock Entry Detail` d join `tabStock Entry` se on se.name = d.parent
		where se.work_order in %(n)s and se.purpose = 'Manufacture' and se.docstatus = 1
			and ifnull(d.s_warehouse, '') = '' and d.is_finished_item = 0
			and (ifnull(d.secondary_item_type, '') != '' or ifnull(d.bom_secondary_item, '') != '')
		group by se.work_order, d.item_code, d.stock_uom, d.secondary_item_type, d.t_warehouse""", {"n": names}, as_dict=True)
	data = []
	for w in wos:
		pct = flt(w.mm_wastage_percent)
		for p in planned.get(w.name, []):
			a = actual.get((w.name, p.item_code))
			row = frappe._dict(work_order=w.name, production_item=w.production_item, status=w.status,
							   row_type=_("Consumed"), item_code=p.item_code, uom=p.stock_uom, wastage_pct=pct)
			if a:  # produced: compare on the qty actually produced
				row.update(bom_qty=a.std, planned_wastage=flt(a.std) * pct / 100, consumed=a.consumed,
						   actual_wastage=a.wq, actual_pct=flt(a.wq) / flt(a.std) * 100 if flt(a.std) else 0,
						   wastage_value=a.wv, planned_value=flt(a.std) * pct / 100 * flt(a.rate))
				row.variance_qty = flt(row.actual_wastage) - flt(row.planned_wastage)
				row.variance_value = flt(row.wastage_value) - flt(row.planned_value)
			else:  # not produced yet: plan only
				row.update(bom_qty=p.mm_planned_qty, planned_wastage=p.mm_wastage_qty)
			data.append(row)
		for s in (x for x in scrap if x.work_order == w.name):
			data.append(frappe._dict(work_order=w.name, production_item=w.production_item, status=w.status,
									 row_type=_("{0} recovered").format(s.secondary_item_type or _("Scrap")),
									 item_code=s.item_code, uom=s.stock_uom, scrap_qty=s.qty, scrap_value=s.amount,
									 scrap_warehouse=s.t_warehouse))
	return columns(), data, None, chart(data), summary(data)


def columns():
	c = lambda label, fn, ft="Float", w=110, **kw: dict(label=_(label), fieldname=fn, fieldtype=ft, width=w, **kw)
	return [
		c("Work Order", "work_order", "Link", 160, options="Work Order"),
		c("Product", "production_item", "Link", 130, options="Item"), c("Status", "status", "Data", 90),
		c("Row", "row_type", "Data", 120), c("Item", "item_code", "Link", 140, options="Item"), c("UOM", "uom", "Data", 90),
		c("BOM Qty (for qty produced)", "bom_qty", "Float", 150), c("Wastage % (plan)", "wastage_pct", "Percent", 100),
		c("Planned Wastage", "planned_wastage"), c("Consumed", "consumed"), c("Actual Wastage", "actual_wastage"),
		c("Actual Wastage %", "actual_pct", "Percent"), c("Variance Qty", "variance_qty"),
		c("Planned Wastage Value", "planned_value", "Currency", 140), c("Actual Wastage Value", "wastage_value", "Currency", 140),
		c("Variance Value", "variance_value", "Currency", 120),
		c("Scrap Qty", "scrap_qty"), c("Scrap Value", "scrap_value", "Currency", 120),
		c("Scrap Warehouse", "scrap_warehouse", "Link", 150, options="Warehouse"),
	]


def chart(data):
	by_wo = {}
	for r in data:
		v = by_wo.setdefault(r.work_order, [0, 0, 0])
		v[0] += flt(r.planned_value); v[1] += flt(r.wastage_value); v[2] += flt(r.scrap_value)
	if not any(any(v) for v in by_wo.values()):
		return None
	keys = list(by_wo)[:15]
	return {"data": {"labels": keys, "datasets": [
		{"name": _("Planned Wastage"), "values": [by_wo[k][0] for k in keys]},
		{"name": _("Actual Wastage"), "values": [by_wo[k][1] for k in keys]},
		{"name": _("Scrap Recovered"), "values": [by_wo[k][2] for k in keys]}]},
		"type": "bar", "fieldtype": "Currency", "colors": ["#7cd6fd", "#ff5858", "#28a745"]}


def summary(data):
	p = sum(flt(r.planned_value) for r in data)
	a = sum(flt(r.wastage_value) for r in data)
	s = sum(flt(r.scrap_value) for r in data)
	return [
		{"label": _("Planned Wastage Value"), "value": p, "datatype": "Currency", "indicator": "blue"},
		{"label": _("Actual Wastage Value"), "value": a, "datatype": "Currency", "indicator": "red" if a > p else "green"},
		{"label": _("Variance"), "value": a - p, "datatype": "Currency", "indicator": "red" if a > p else "green"},
		{"label": _("Scrap Recovered"), "value": s, "datatype": "Currency", "indicator": "green"},
	]
