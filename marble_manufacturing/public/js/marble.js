// Shared "how is this calculated" dialog for a machine (Workstation) — used by the
// Machine Utilization report and the Capacity Dashboard.
frappe.provide("marble_manufacturing");

marble_manufacturing.show_machine_breakdown = function (machine, from_date, to_date) {
	frappe.call({
		method: "marble_manufacturing.dashboard.machine_breakdown",
		args: { machine, from_date, to_date },
		freeze: true,
		freeze_message: __("Calculating..."),
	}).then((r) => {
		const d = r.message;
		const dlg = new frappe.ui.Dialog({
			title: __("{0}: how the numbers are calculated", [machine]),
			size: "extra-large",
			fields: [{ fieldtype: "HTML", fieldname: "body" }],
		});
		dlg.fields_dict.body.$wrapper.html(render(d));
		dlg.show();
	});

	const e = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
	const n = (v, p = 2) => format_number(v || 0, null, p);
	const dt = (v) => (v ? frappe.datetime.str_to_user(v) : "-");
	const link = (doctype, name, label) =>
		name ? `<a href="${frappe.utils.get_form_link(doctype, name)}" target="_blank">${e(label || name)}</a>` : "-";

	function step(no, title, formula, value, source) {
		return `<tr><td class="mm-no">${no}</td><td><b>${title}</b><div class="mm-f">${formula}</div>
			${source ? `<div class="mm-src">${__("Source")}: ${source}</div>` : ""}</td>
			<td class="text-right mm-val">${value}</td></tr>`;
	}

	function render(d) {
		const w = d.workstation, s = d.settings, row = d.row;
		const sum = (arr) => arr.reduce((a, x) => a + x.hours, 0);
		const by = (cat) => d.bookings.filter((b) => b.category === cat).reduce((a, b) => a + b.in_window, 0);
		const maint = sum(d.maintenance), down = sum(d.downtime);
		const cost = w.costs.map((c) => `${e(c.operating_component)} ${format_currency(c.operating_cost)}`).join(" + ");

		const css = `<style>
			.mm-bd table{width:100%;border-collapse:collapse;margin-bottom:14px;font-size:12.5px}
			.mm-bd th,.mm-bd td{border-bottom:1px solid var(--border-color);padding:6px 8px;vertical-align:top}
			.mm-bd th{background:var(--subtle-fg);font-weight:600;text-align:left}
			.mm-bd .mm-no{width:28px;color:var(--text-muted)} .mm-bd .mm-val{font-weight:600;white-space:nowrap;font-size:14px}
			.mm-bd .mm-f{font-family:var(--font-stack-monospace,monospace);color:var(--text-color);margin-top:2px}
			.mm-bd .mm-src{color:var(--text-muted);font-size:11.5px;margin-top:2px}
			.mm-bd h6{margin:16px 0 6px;font-weight:600} .mm-bd .mm-head{display:flex;flex-wrap:wrap;gap:8px 24px;margin-bottom:12px}
			.mm-bd .mm-head div span{color:var(--text-muted);margin-right:4px}
			.mm-bd .neg{color:var(--red-600)} .mm-bd .pos{color:var(--green-600)}
		</style>`;

		const head = `<div class="mm-head">
			<div><span>${__("Workstation")}</span>${link("Workstation", w.name)}</div>
			<div><span>${__("Type")}</span>${e(w.type)}</div><div><span>${__("Status")}</span>${e(w.status)}</div>
			<div><span>${__("Units")}</span>${w.units}</div><div><span>${__("Efficiency")}</span>${w.efficiency}%</div>
			<div><span>${__("Operator skill")}</span>${e(w.skill || "-")} × ${w.operators}</div>
			<div><span>${__("Rated capacity")}</span>${w.capacity_per_shift || "-"} ${e(w.capacity_uom || "")} / ${__("shift / unit")}</div>
			<div><span>${__("Period")}</span>${dt(d.from_date)} → ${dt(d.to_date)}</div></div>`;

		const settings_link = `<a href="/desk/marble-manufacturing-settings" target="_blank">${__("Marble Manufacturing Settings")}</a>`;
		const steps = `<table><tbody>
			${step(1, __("Working days in period"),
				`${d.days.total} ${__("calendar days")} − ${d.days.off.length} ${__("off days")} = ${d.days.working}`,
				d.days.working,
				`${__("Weekly off")}: ${e(s.weekly_off)}${s.holiday_list ? `, ${__("Holiday List")} ${link("Holiday List", s.holiday_list)}` : ""} (${settings_link})`)}
			${step(2, __("Machine hours per working day"),
				`${s.shift_hours} h/shift × ${s.shifts} shift(s) = ${s.day_hours} h`, n(s.day_hours, 1) + " h", settings_link)}
			${step(3, __("Theoretical capacity"),
				`${w.units} units × ${s.day_hours} h × ${d.days.working} days = ${n(w.units * s.day_hours * d.days.working, 1)}`,
				n(row.theoretical, 1) + " h", `${__("Units = Workstation 'Production Capacity'")} (${link("Workstation", w.name)})`)}
			${step(4, __("Planned maintenance lost"), d.maintenance.length
				? d.maintenance.map((x) => `${x.hours} h (${e(x.name)})`).join(" + ") + ` = ${n(maint, 1)}` : __("no planned maintenance in period"),
				"− " + n(row.maintenance, 1) + " h", __("Downtime Entry with type 'Planned Maintenance' (table below)"))}
			${step(5, __("Breakdown / downtime lost"), d.downtime.length
				? d.downtime.map((x) => `${x.hours} h (${e(x.name)})`).join(" + ") + ` = ${n(down, 1)}` : __("no breakdown in period"),
				"− " + n(row.downtime, 1) + " h", __("Downtime Entry (overlap with each working day, capped at a working day, × units affected)"))}
			${step(6, __("Effective capacity"),
				`(${n(row.theoretical, 1)} − ${n(row.maintenance, 1)} − ${n(row.downtime, 1)}) × ${w.efficiency}% efficiency`,
				n(row.effective, 1) + " h", `${__("Efficiency = Workstation 'Machine Efficiency %'")}`)}
			${step(7, __("Confirmed load (A)"), `${__("sum of hours scheduled in period for category A Work Orders")} = ${n(by("A - Confirmed"), 1)}`,
				n(row.confirmed, 1) + " h", __("Work Order operations (table below)"))}
			${step(8, __("Planned load (B)"), `${__("sum for category B Work Orders")} = ${n(by("B - Planned"), 1)}`, n(row.planned, 1) + " h", "")}
			${step(9, __("Tentative load (C, not counted in utilization)"), `${__("sum for category C Work Orders")} = ${n(by("C - Tentative"), 1)}`,
				n(row.tentative, 1) + " h", "")}
			${step(10, __("Remaining capacity"), `${n(row.effective, 1)} − ${n(row.confirmed, 1)} − ${n(row.planned, 1)}`,
				`<span class="${row.remaining < 0 ? "neg" : "pos"}">${n(row.remaining, 1)} h</span>`, "")}
			${step(11, __("Utilization"), `(${n(row.confirmed, 1)} + ${n(row.planned, 1)}) ÷ ${n(row.effective, 1)} × 100`,
				`<span class="${row.utilization >= d.threshold ? "neg" : ""}">${row.utilization}%</span>`,
				`${__("Alert above")} ${d.threshold}% (${settings_link})`)}
			${step(12, __("Overload against delivery dates"),
				__("max over delivery dates D of (A/B work due by D on this machine − effective capacity from today to D)"),
				row.overload > 0 ? `<span class="neg">${n(row.overload, 1)} h</span>` : "0", __("table 'Overload check' below"))}
			${step(13, __("Actual run hours (logged)"), `${__("sum of Job Card time-log windows on this workstation in period")}`,
				n(row.logged, 1) + " h", __("Job Card time logs (table below)"))}
		</tbody></table>`;

		const bookings = d.bookings.length ? `<h6>${__("Load on this machine: Work Order operations")}</h6>
			<table><thead><tr><th>${__("Work Order")}</th><th>${__("Operation")}</th><th>${__("Cat.")}</th><th>${__("Priority")}</th>
			<th class="text-right">${__("Qty")}</th><th class="text-right">${__("Op. time (min)")}</th><th class="text-right">${__("Done qty")}</th>
			<th>${__("Remaining hours = op. time ÷ 60 × (1 − done ÷ qty)")}</th><th class="text-right">${__("Hours in period")}</th>
			<th>${__("Scheduled")}</th><th>${__("Delivery")}</th></tr></thead><tbody>
			${d.bookings.map((b) => `<tr><td>${link("Work Order", b.order)}<div class="mm-src">${e(b.item)} · ${link("BOM", b.bom)}</div></td>
				<td>${e(b.operation)}</td><td>${e(b.category.charAt(0))}</td><td>${e(b.priority)}</td>
				<td class="text-right">${n(b.qty, 0)}</td><td class="text-right">${n(b.op_minutes, 0)}</td><td class="text-right">${n(b.completed_qty, 0)}</td>
				<td class="mm-f">${n(b.op_minutes / 60, 2)} × (1 − ${n(b.completed_qty, 0)}/${n(b.qty, 0)}) = <b>${n(b.remaining, 2)}</b></td>
				<td class="text-right"><b>${n(b.in_window, 2)}</b></td><td>${dt(b.first)} → ${dt(b.last)}</td><td>${dt(b.delivery)}</td></tr>`).join("")}
			</tbody></table>
			<div class="mm-src">${__("Op. time comes from the BOM operation (minutes per BOM quantity) scaled to the Work Order qty. Orders are loaded in order A → B → C, then priority, then delivery date; hours beyond this period appear in later periods.")}</div>`
			: `<h6>${__("No Work Order operations scheduled on this machine in the period")}</h6>`;

		const entries = (title, list) => list.length ? `<h6>${title}</h6><table><thead><tr><th>${__("Downtime Entry")}</th><th>${__("Type")}</th>
			<th>${__("From")}</th><th>${__("To")}</th><th class="text-right">${__("Units")}</th><th class="text-right">${__("Hours lost in period")}</th><th>${__("Remarks")}</th></tr></thead><tbody>
			${list.map((x) => `<tr><td>${link("Downtime Entry", x.name)}</td><td>${e(x.type)}</td><td>${e(x.from_time)}</td>
				<td>${x.open_ended ? `<i>${__("open (assumed 2 days)")}</i>` : e(x.to_time)}</td><td class="text-right">${x.units}</td>
				<td class="text-right"><b>${n(x.hours, 2)}</b></td><td>${e(x.remarks)}</td></tr>`).join("")}</tbody></table>` : "";

		const steps_ov = d.overload_steps.length ? `<h6>${__("Overload check (A/B orders due in period)")}</h6>
			<table><thead><tr><th>${__("Work Order")}</th><th>${__("Delivery")}</th><th class="text-right">${__("Remaining h")}</th>
			<th class="text-right">${__("Cumulative due")}</th><th class="text-right">${__("Capacity until delivery")}</th><th class="text-right">${__("Gap")}</th></tr></thead><tbody>
			${d.overload_steps.map((x) => `<tr><td>${link("Work Order", x.order)}</td><td>${dt(x.delivery)}</td><td class="text-right">${n(x.hours)}</td>
				<td class="text-right">${n(x.cumulative)}</td><td class="text-right">${n(x.capacity)}</td>
				<td class="text-right ${x.gap > 0 ? "neg" : "pos"}"><b>${x.gap > 0 ? n(x.gap) + " " + __("short") : __("OK")}</b></td></tr>`).join("")}</tbody></table>` : "";

		const logs = d.logs.length ? `<h6>${__("Actual run: Job Card time logs")}</h6><table><thead><tr><th>${__("Job Card")}</th><th>${__("Work Order")}</th>
			<th>${__("Operation")}</th><th>${__("From")}</th><th>${__("To")}</th><th class="text-right">${__("Hours")}</th></tr></thead><tbody>
			${d.logs.map((x) => `<tr><td>${link("Job Card", x.job_card)}</td><td>${link("Work Order", x.work_order)}</td><td>${e(x.operation)}</td>
				<td>${e(x.from_time)}</td><td>${e(x.to_time)}</td><td class="text-right">${n(x.hours)}</td></tr>`).join("")}</tbody></table>` : "";

		const daily = `<details><summary style="cursor:pointer;font-weight:600;margin:14px 0 6px">${__("Day-by-day capacity vs booked")}</summary>
			<table><thead><tr><th>${__("Date")}</th><th class="text-right">${__("Effective capacity h")}</th><th class="text-right">${__("Booked h")}</th><th class="text-right">%</th></tr></thead><tbody>
			${d.daily.map((x) => `<tr><td>${dt(x.date)}${x.working ? "" : ` <span class="text-muted">(${__("off")})</span>`}</td>
				<td class="text-right">${n(x.capacity)}</td><td class="text-right">${n(x.booked)}</td>
				<td class="text-right">${x.capacity ? Math.round((x.booked / x.capacity) * 100) + "%" : "-"}</td></tr>`).join("")}</tbody></table></details>`;

		const costs = `<div class="mm-src" style="margin-top:10px">${__("Hourly cost (Workstation Operating Components)")}: ${cost || "-"} = ${format_currency(w.hour_rate)} / h</div>`;
		return `${css}<div class="mm-bd">${head}${steps}${bookings}${entries(__("Planned maintenance"), d.maintenance)}${entries(__("Breakdowns / downtime"), d.downtime)}${steps_ov}${logs}${daily}${costs}</div>`;
	}
};
