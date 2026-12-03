import frappe
from frappe import _
from frappe.utils import add_days, flt, today

from marble_manufacturing.dashboard import get_data


def execute(filters=None):
	f = frappe._dict(filters or {})
	d = get_data(f.from_date or today(), f.to_date or add_days(today(), 30))
	cols = [
		{"label": _("Machine (click for calculation)"), "fieldname": "name", "fieldtype": "Data", "width": 200},
				{"label": _("Workstation Type"), "fieldname": "stage", "fieldtype": "Link", "options": "Workstation Type", "width": 150},
		{"label": _("Status"), "fieldname": "status", "width": 110},
		{"label": _("Units"), "fieldname": "units", "fieldtype": "Int", "width": 60},
		{"label": _("Theoretical h"), "fieldname": "theoretical", "fieldtype": "Float", "width": 110},
		{"label": _("Maintenance h"), "fieldname": "maintenance", "fieldtype": "Float", "width": 110},
		{"label": _("Downtime h"), "fieldname": "downtime", "fieldtype": "Float", "width": 100},
		{"label": _("Effective h"), "fieldname": "effective", "fieldtype": "Float", "width": 100},
		{"label": _("Confirmed Load h"), "fieldname": "confirmed", "fieldtype": "Float", "width": 120},
		{"label": _("Planned Load h"), "fieldname": "planned", "fieldtype": "Float", "width": 110},
		{"label": _("Tentative h"), "fieldname": "tentative", "fieldtype": "Float", "width": 100},
		{"label": _("Remaining h"), "fieldname": "remaining", "fieldtype": "Float", "width": 100},
		{"label": _("Utilization %"), "fieldname": "utilization", "fieldtype": "Percent", "width": 110},
		{"label": _("Overload h"), "fieldname": "overload", "fieldtype": "Float", "width": 100},
		{"label": _("Actual Run h (Job Cards)"), "fieldname": "logged", "fieldtype": "Float", "width": 140},
	]
	rows = [m for m in d["machines"] if not f.machine or m["name"] == f.machine]
	chart = {"data": {"labels": [r["machine_name"] for r in rows], "datasets": [
		{"name": _("Confirmed"), "values": [r["confirmed"] for r in rows]},
		{"name": _("Planned"), "values": [r["planned"] for r in rows]},
		{"name": _("Effective capacity"), "values": [r["effective"] for r in rows]}]},
		"type": "bar", "barOptions": {"stacked": 0}, "colors": ["#2f6fd6", "#d89b1c", "#c8cdd4"]}
	return cols, rows, None, chart
