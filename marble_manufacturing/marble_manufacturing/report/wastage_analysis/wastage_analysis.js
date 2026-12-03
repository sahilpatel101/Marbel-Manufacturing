frappe.query_reports["Wastage Analysis"] = {
	filters: [
		{ fieldname: "work_order", label: __("Work Order"), fieldtype: "Link", options: "Work Order" },
		{ fieldname: "production_item", label: __("Product"), fieldtype: "Link", options: "Item" },
		{ fieldname: "from_date", label: __("From (planned start)"), fieldtype: "Date" },
		{ fieldname: "to_date", label: __("To"), fieldtype: "Date" },
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (data && ["variance_qty", "variance_value"].includes(column.fieldname) && data[column.fieldname]) {
			const bad = data[column.fieldname] > 0.0001;
			value = `<span style="color:${bad ? "var(--red-600)" : "var(--green-600)"}">${value}</span>`;
		}
		if (data && column.fieldname === "row_type" && data.scrap_value) {
			value = `<span style="color:var(--green-600)">${value}</span>`;
		}
		return value;
	},
};
