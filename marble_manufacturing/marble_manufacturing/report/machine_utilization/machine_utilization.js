frappe.query_reports["Machine Utilization"] = {
	filters: [
		{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1 },
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", default: frappe.datetime.add_days(frappe.datetime.get_today(), 30), reqd: 1 },
		{ fieldname: "machine", label: __("Machine"), fieldtype: "Link", options: "Workstation" },
	],
	onload(report) {
		// click a machine (or any cell of its row) to see how its numbers are calculated
		report.page.main.off("click.mm").on("click.mm", ".mm-machine-link", (e) => {
			e.preventDefault();
			e.stopPropagation();
			const f = report.get_values();
			marble_manufacturing.show_machine_breakdown($(e.currentTarget).attr("data-machine"), f.from_date, f.to_date);
		});
	},
	formatter(value, row, column, data, default_formatter) {
		if (column.fieldname === "name" && data && data.name) {
			return `<a class="mm-machine-link" data-machine="${frappe.utils.escape_html(data.name)}" title="${__("How is this calculated?")}">${frappe.utils.escape_html(data.name)} <span class="text-muted">ⓘ</span></a>`;
		}
		value = default_formatter(value, row, column, data);
		if (column.fieldname === "overload" && data && data.overload > 0) value = `<b style="color:#d64545">${value}</b>`;
		if (column.fieldname === "utilization" && data && data.utilization >= 85) value = `<b style="color:#e07b24">${value}</b>`;
		return value;
	},
};
