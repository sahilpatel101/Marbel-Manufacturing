"""Downtime Entry (vanilla) drives the machine status and feeds finite-capacity planning."""

import frappe
from frappe.utils import get_datetime, now_datetime

from marble_manufacturing.planning import enqueue_replan, get_downtime_entries


def workstation_status(workstation):
	now = now_datetime()
	active = [d for d in get_downtime_entries(now.date(), now.date())
			  if d.workstation == workstation and get_datetime(d.from_time) <= now < d.end and d.open]
	if not active:
		return None
	return "Maintenance" if any(d.mm_downtime_type == "Planned Maintenance" for d in active) else "Problem"


def set_status(workstation):
	if not workstation or not frappe.db.exists("Workstation", workstation):
		return
	current = frappe.db.get_value("Workstation", workstation, "status")
	new = workstation_status(workstation)
	if new is None and current in ("Problem", "Maintenance"):
		new = "Off"
	if new and new != current:
		frappe.db.set_value("Workstation", workstation, "status", new)


def sync(doc, method=None):
	if method == "on_trash":
		frappe.flags.mm_deleting_downtime = doc.name
	set_status(doc.workstation)
	enqueue_replan()


def daily_sync():
	for ws in frappe.get_all("Workstation", pluck="name"):
		set_status(ws)
