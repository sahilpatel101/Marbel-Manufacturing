frappe.query_reports["Production Load Register"] = {
	filters: [
		{ fieldname: "category", label: __("Capacity Category"), fieldtype: "Select", options: "\nA - Confirmed\nB - Planned\nC - Tentative" },
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (column.fieldname === "risk" && data && data.risk !== __("On time")) value = `<b style="color:#d64545">${value}</b>`;
		return value;
	},
};
