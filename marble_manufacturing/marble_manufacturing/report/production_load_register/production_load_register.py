"""FRD 28.1 – consolidated view of confirmed and committed production load."""

import frappe
from frappe import _

from marble_manufacturing.dashboard import get_data


def execute(filters=None):
	f = frappe._dict(filters or {})
	d = get_data()
	rows = []
	for o in d["orders"]:
		if f.category and o["category"] != f.category:
			continue
		wo = frappe.db.get_value("Work Order", o["name"], ["sales_order", "project", "mm_project_site"], as_dict=True)
		rows.append(dict(
			name=o["name"], sales_order=wo.sales_order, customer=o["customer"],
			project=wo.project or wo.mm_project_site, priority=o["priority"], category=o["category"],
			delivery=o["delivery"], qty=o["qty"], stages=" → ".join(s["stage"] for s in o["stages"]),
			machines=", ".join(sorted({s["machine"] for s in o["stages"] if s.get("machine")})),
			req_m=o["req_m"], req_l=o["req_l"], start=o["start"], completion=o["completion"], status=o["status"],
			percent=o["percent"], remaining_qty=None, rem_m=o["rem_m"], rem_l=o["rem_l"],
			risk=_("At risk") if not o["on_time"] else _("On time"),
		))
	c = lambda label, fn, ft="Data", w=110, **kw: dict(label=_(label), fieldname=fn, fieldtype=ft, width=w, **kw)
	return [
		c("Work Order", "name", "Link", 160, options="Work Order"),
		c("Sales Order", "sales_order", "Link", 140, options="Sales Order"), c("Customer", "customer", "Link", 140, options="Customer"),
		c("Project / Site", "project", "Data", 160), c("Priority", "priority", "Data", 80), c("Category", "category", "Data", 110),
		c("Delivery", "delivery", "Date"), c("Planned Qty", "qty", "Float", 90), c("Operations", "stages", "Data", 260),
		c("Workstations", "machines", "Data", 160), c("Req. M/c h", "req_m", "Float"), c("Req. Lab h", "req_l", "Float"),
		c("Planned Start", "start", "Date"), c("Planned Completion", "completion", "Date", 130), c("Status", "status", "Data", 100),
		c("% Complete", "percent", "Percent", 90), c("Remaining M/c h", "rem_m", "Float", 120),
		c("Remaining Lab h", "rem_l", "Float", 120), c("Delivery Risk", "risk", "Data", 100),
	], rows
