"""FRD 9 & 18: worker hours, overtime and output from vanilla Job Card time logs."""

import frappe
from frappe import _
from frappe.utils import flt


def execute(filters=None):
	f = frappe._dict(filters or {})
	cond, vals = ["jc.docstatus < 2", "tl.employee is not null"], {}
	if f.from_date:
		cond.append("date(tl.from_time) >= %(from_date)s"); vals["from_date"] = f.from_date
	if f.to_date:
		cond.append("date(tl.from_time) <= %(to_date)s"); vals["to_date"] = f.to_date
	if f.designation:
		cond.append("e.designation = %(designation)s"); vals["designation"] = f.designation
	rows = frappe.db.sql(f"""
		select tl.employee, e.employee_name, e.designation,
			count(distinct jc.name) as job_cards, count(distinct jc.work_order) as work_orders,
			sum(tl.time_in_mins) / 60 as hours, sum(if(tl.mm_overtime = 1, tl.time_in_mins, 0)) / 60 as overtime,
			sum(tl.completed_qty) as completed_qty, group_concat(distinct jc.operation) as operations
		from `tabJob Card Time Log` tl join `tabJob Card` jc on jc.name = tl.parent
		join `tabEmployee` e on e.name = tl.employee
		where {' and '.join(cond)} group by tl.employee order by e.designation, hours desc""", vals, as_dict=True)
	for r in rows:
		override, rate, mult = (frappe.db.get_value("Employee", r.employee, "mm_labour_cost_per_hour"),
								*(frappe.db.get_value("Designation", r.designation, ["mm_cost_per_hour", "mm_overtime_multiplier"]) or (0, 1.5)))
		rate = flt(override) or flt(rate)
		r.cost = flt(r.hours) * rate + flt(r.overtime) * rate * max(flt(mult) - 1, 0)
	c = lambda label, fn, ft="Float", w=110, **kw: dict(label=_(label), fieldname=fn, fieldtype=ft, width=w, **kw)
	return [
		c("Employee", "employee", "Link", 130, options="Employee"), c("Name", "employee_name", "Data", 160),
		c("Skill (Designation)", "designation", "Link", 170, options="Designation"),
		c("Work Orders", "work_orders", "Int", 100), c("Job Cards", "job_cards", "Int", 90), c("Hours", "hours"),
		c("Overtime h", "overtime"), c("Completed Qty", "completed_qty"), c("Operations", "operations", "Data", 220),
		c("Labour Cost", "cost", "Currency", 120),
	], rows
