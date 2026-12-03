app_name = "marble_manufacturing"
app_title = "Marble Manufacturing"
app_publisher = "Sanskar Technolab"
app_description = "Stone factory production & finite-capacity planning on top of vanilla ERPNext Manufacturing"
app_email = "info@sanskartechnolab.com"
app_license = "mit"

required_apps = ["frappe/erpnext"]

add_to_apps_screen = [
	{
		"name": "marble_manufacturing",
		"logo": "/assets/marble_manufacturing/images/marble_manufacturing.svg",
		"title": "Marble Manufacturing",
		"route": "/desk/marble-manufacturing",
		"has_permission": "marble_manufacturing.api.has_app_permission",
	}
]

app_include_js = ["/assets/marble_manufacturing/js/marble.js"]

doctype_js = {
	"Sales Order": "public/js/sales_order.js",
	"Work Order": "public/js/work_order.js",
}

after_install = "marble_manufacturing.setup.install.after_install"
after_migrate = "marble_manufacturing.setup.install.after_migrate"

_replan = "marble_manufacturing.planning.enqueue_replan"

doc_events = {
	"Work Order": {
		"before_validate": "marble_manufacturing.overrides.work_order.before_validate",
		"validate": "marble_manufacturing.overrides.work_order.validate",
		"before_submit": "marble_manufacturing.overrides.work_order.before_submit",
		"after_insert": "marble_manufacturing.overrides.work_order.after_insert",
		"on_submit": _replan,
		"on_cancel": _replan,
		"on_update_after_submit": _replan,
	},
	"Production Plan": {
		"validate": "marble_manufacturing.overrides.production_plan.validate",
	},
	"Job Card": {
		"validate": "marble_manufacturing.overrides.job_card.validate",
		"on_submit": _replan,
		"on_cancel": _replan,
	},
	"Stock Entry": {
		"validate": "marble_manufacturing.overrides.stock_entry.set_wastage",
		"on_submit": "marble_manufacturing.overrides.stock_entry.on_change",
		"on_cancel": "marble_manufacturing.overrides.stock_entry.on_change",
	},
	"Quality Inspection": {
		"on_submit": "marble_manufacturing.overrides.quality.on_submit",
		"on_cancel": "marble_manufacturing.overrides.quality.on_cancel",
	},
	"Downtime Entry": {
		"on_update": "marble_manufacturing.overrides.downtime.sync",
		"on_trash": "marble_manufacturing.overrides.downtime.sync",
	},
	"Workstation": {"on_update": _replan},
	"Employee": {"on_update": _replan},
	"Holiday List": {"on_update": _replan},
}

override_whitelisted_methods = {
	"erpnext.manufacturing.doctype.production_plan.production_plan.get_items_for_material_requests":
		"marble_manufacturing.overrides.production_plan.get_items_for_material_requests",
}

scheduler_events = {
	"daily": [
		"marble_manufacturing.overrides.downtime.daily_sync",
		"marble_manufacturing.planning.daily_replan",
	],
}

fixtures = []
