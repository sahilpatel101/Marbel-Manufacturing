import frappe
from frappe import _
from frappe.utils import get_datetime, now_datetime

from marble_manufacturing.planning import get_downtime_entries


def validate(doc, method=None):
	"""Do not start work on a machine that is down (open Downtime Entry covering now)."""
	if doc.docstatus != 0 or doc.status != "Work In Progress" or not doc.workstation:
		return
	now = now_datetime()
	for d in get_downtime_entries(now.date(), now.date()):
		if d.workstation == doc.workstation and get_datetime(d.from_time) <= now < d.end and d.open:
			frappe.throw(_("Workstation {0} is down ({1}, {2}). Close the Downtime Entry or move the job to another workstation.")
						 .format(doc.workstation, d.mm_downtime_type or d.stop_reason, d.name), title=_("Machine not available"))
