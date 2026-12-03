frappe.query_reports["Production Cost Analysis"] = {
	filters: [
		{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date" },
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date" },
		{ fieldname: "customer", label: __("Customer"), fieldtype: "Link", options: "Customer" },
		{ fieldname: "item_code", label: __("Item"), fieldtype: "Link", options: "Item" },
		{ fieldname: "status", label: __("Status"), fieldtype: "Select", options: "\nNot Started\nIn Process\nCompleted\nStopped\nClosed" },
	],
};
