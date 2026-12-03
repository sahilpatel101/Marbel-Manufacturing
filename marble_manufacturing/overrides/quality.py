"""Quality Inspection (vanilla) on the Manufacture entry closes the loop on the Work Order (FRD 22-25)."""

import frappe
from frappe import _


def _work_order(doc):
	if doc.reference_type == "Stock Entry":
		return frappe.db.get_value("Stock Entry", doc.reference_name, "work_order")


def on_submit(doc, method=None):
	wo = _work_order(doc)
	if not wo:
		return
	status = "Approved" if doc.status == "Accepted" else "Rejected"
	frappe.db.set_value("Work Order", wo, {"mm_qc_status": status, "mm_quality_inspection": doc.name})
	if status == "Rejected":
		from marble_manufacturing.planning import manufacturing_managers
		from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification

		enqueue_create_notification(manufacturing_managers(), {
			"type": "Alert", "document_type": "Work Order", "document_name": wo,
			"subject": _("QC rejected for {0}: create a corrective Job Card for rework").format(wo),
		})


def on_cancel(doc, method=None):
	wo = _work_order(doc)
	if wo:
		frappe.db.set_value("Work Order", wo, {"mm_qc_status": "Pending", "mm_quality_inspection": None})
