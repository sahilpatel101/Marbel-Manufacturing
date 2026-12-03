frappe.query_reports["Labour Productivity"] = {
	filters: [
		{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date", default: frappe.datetime.add_months(frappe.datetime.get_today(), -1) },
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", default: frappe.datetime.get_today() },
		{ fieldname: "designation", label: __("Skill (Designation)"), fieldtype: "Link", options: "Designation",
			get_query: () => ({ filters: { mm_is_production_skill: 1 } }) },
	],
};
