frappe.pages["stone-capacity-dashboard"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Production Capacity Dashboard"), single_column: true });
	wrapper.capacity = new StoneCapacityDashboard(page);
};

frappe.pages["stone-capacity-dashboard"].on_page_show = function (wrapper) {
	wrapper.capacity && wrapper.capacity.refresh();
};

const MM_CSS = `
.mm-dash{--mm-a:#2f6fd6;--mm-b:#d89b1c;--mm-c:#9aa4b2;--mm-red:#d64545;--mm-org:#e07b24;--mm-grn:#2e9b57;
	--mm-card:var(--card-bg);--mm-bd:var(--border-color);--mm-mut:var(--text-muted);
	padding:4px 20px 48px;box-sizing:border-box;max-width:100%}
.mm-dash *{box-sizing:border-box}
.mm-dash .mm-note{font-size:12px;color:var(--mm-mut);margin:0 0 14px;line-height:1.5}
.mm-dash .mm-kgroup{margin-bottom:14px}
.mm-dash .mm-ktitle{font-size:11px;font-weight:600;color:var(--mm-mut);text-transform:uppercase;letter-spacing:.08em;margin:0 0 8px 2px}
.mm-dash .mm-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(190px,1fr));gap:12px}
.mm-dash .mm-kpi{background:var(--mm-card);border:1px solid var(--mm-bd);border-radius:10px;padding:12px 14px;min-width:0;
	min-height:96px;display:flex;flex-direction:column}
.mm-dash .mm-kpi.click{cursor:pointer;transition:border-color .15s,box-shadow .15s,transform .15s}
.mm-dash .mm-kpi.click:hover,.mm-dash .mm-kpi.click:focus{border-color:var(--text-muted);box-shadow:0 2px 8px rgba(0,0,0,.08);transform:translateY(-1px);outline:none}
.mm-dash .mm-kpi.click:hover .l::after{content:" →"}
.mm-dash .mm-flash{box-shadow:0 0 0 2px var(--mm-a);transition:box-shadow .3s}
.mm-dash .mm-kpi .l{font-size:11px;color:var(--mm-mut);text-transform:uppercase;letter-spacing:.04em;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.mm-dash .mm-kpi .v{font-size:22px;font-weight:700;margin-top:4px;line-height:1.2}
.mm-dash .mm-kpi .s{font-size:12px;color:var(--mm-mut);margin-top:auto;padding-top:4px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.mm-dash .mm-kpi.red .v{color:var(--mm-red)} .mm-dash .mm-kpi.orange .v{color:var(--mm-org)} .mm-dash .mm-kpi.green .v{color:var(--mm-grn)}
.mm-dash .mm-sec{background:var(--mm-card);border:1px solid var(--mm-bd);border-radius:10px;padding:14px;margin-bottom:16px}
.mm-dash .mm-sec h5{margin:0 0 10px;font-weight:600}
.mm-dash .mm-tabs{display:flex;gap:6px;margin-bottom:12px;flex-wrap:wrap}
.mm-dash .mm-tabs button{border:1px solid var(--mm-bd);background:var(--mm-card);border-radius:16px;padding:4px 12px;font-size:13px}
.mm-dash .mm-tabs button.active{background:var(--text-color);color:var(--bg-color)}
.mm-dash table.mm-t{width:100%;font-size:12.5px;border-collapse:collapse}
.mm-dash table.mm-t th{color:var(--mm-mut);font-weight:500;text-align:right;padding:5px 6px;border-bottom:1px solid var(--mm-bd);white-space:nowrap}
.mm-dash table.mm-t td{text-align:right;padding:5px 6px;border-bottom:1px solid var(--mm-bd);white-space:nowrap}
.mm-dash table.mm-t th:first-child,.mm-dash table.mm-t td:first-child{text-align:left}
.mm-dash .mm-bar{height:8px;border-radius:4px;background:var(--control-bg);overflow:hidden;display:flex;min-width:90px}
.mm-dash .mm-bar span{display:block;height:100%}
.mm-dash .mm-alert{padding:7px 10px;border-radius:6px;margin-bottom:6px;font-size:13px;border-left:4px solid}
.mm-dash .mm-alert.red{background:rgba(214,69,69,.08);border-color:var(--mm-red)}
.mm-dash .mm-alert.orange{background:rgba(224,123,36,.08);border-color:var(--mm-org)}
.mm-dash .mm-gantt{overflow-x:auto;border:1px solid var(--mm-bd);border-radius:8px}
.mm-dash .mm-g-row{display:flex;border-bottom:1px solid var(--mm-bd);min-height:30px}
.mm-dash .mm-g-lab{position:sticky;left:0;z-index:2;background:var(--mm-card);width:230px;min-width:230px;padding:5px 8px;font-size:12px;border-right:1px solid var(--mm-bd);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.mm-dash .mm-g-lane{position:relative;flex:none}
.mm-dash .mm-g-cell{position:absolute;top:0;bottom:0;border-right:1px solid rgba(128,128,128,.08)}
.mm-dash .mm-g-cell.off{background:repeating-linear-gradient(45deg,rgba(128,128,128,.10) 0 3px,transparent 3px 7px)}
.mm-dash .mm-g-cell.today{background:rgba(47,111,214,.10)}
.mm-dash .mm-g-bar{position:absolute;height:18px;border-radius:4px;font-size:10.5px;color:#fff;padding:1px 5px;overflow:hidden;white-space:nowrap;cursor:pointer;box-shadow:0 1px 2px rgba(0,0,0,.15)}
.mm-dash .mm-g-bar.A{background:var(--mm-a)} .mm-dash .mm-g-bar.B{background:var(--mm-b)}
.mm-dash .mm-g-bar.C{background:repeating-linear-gradient(45deg,#8a94a3 0 6px,#a3acb9 6px 12px)}
.mm-dash .mm-g-bar.done{background:var(--mm-grn)} .mm-dash .mm-g-bar.out{background:#7b5cc4}
.mm-dash .mm-g-bar.maint{height:6px;padding:0;background:repeating-linear-gradient(45deg,#d64545 0 5px,#ec8a8a 5px 10px);color:#fff}
.mm-dash .mm-g-head{display:flex;position:sticky;top:0;z-index:3;background:var(--mm-card);border-bottom:1px solid var(--mm-bd)}
.mm-dash .mm-g-head .mm-g-lane div{position:absolute;font-size:10px;color:var(--mm-mut);text-align:center;top:2px}
.mm-dash .mm-heat{position:absolute;top:3px;bottom:3px;border-radius:3px;font-size:9.5px;display:flex;align-items:center;justify-content:center;color:#fff}
.mm-dash .mm-due{position:absolute;top:0;bottom:0;width:2px;background:var(--mm-red)}
.mm-dash .mm-legend span{display:inline-flex;align-items:center;gap:4px;margin-right:12px;font-size:12px;color:var(--mm-mut)}
.mm-dash .mm-legend i{display:inline-block;width:14px;height:9px;border-radius:2px}
.mm-dash .pill{display:inline-block;padding:1px 8px;border-radius:10px;font-size:11px;background:var(--control-bg)}
.mm-dash .pill.red{background:rgba(214,69,69,.15);color:var(--mm-red)} .mm-dash .pill.green{background:rgba(46,155,87,.15);color:var(--mm-grn)}
`;

class StoneCapacityDashboard {
	constructor(page) {
		this.page = page;
		this.view = "machine";
		if (!document.getElementById("mm-dash-css")) {
			$(`<style id="mm-dash-css">${MM_CSS}</style>`).appendTo("head");
		}
		this.from = page.add_field({ fieldname: "from_date", label: __("From"), fieldtype: "Date",
			default: frappe.datetime.get_today(), change: () => this.refresh() });
		this.to = page.add_field({ fieldname: "to_date", label: __("To"), fieldtype: "Date",
			default: frappe.datetime.add_days(frappe.datetime.get_today(), 30), change: () => this.refresh() });
		page.set_primary_action(__("Replan Now"), () =>
			frappe.call({ method: "marble_manufacturing.planning.replan_now", freeze: true }).then(() => this.refresh()), "refresh");
		page.add_inner_button(__("New Feasibility Check"), () => frappe.new_doc("Capacity Feasibility Check"));
		page.add_inner_button(__("Record Downtime"), () => frappe.new_doc("Downtime Entry"));
		this.$body = $(`<div class="mm-dash"></div>`).appendTo(page.main);
	}

	refresh() {
		const f = this.from.get_value(), t = this.to.get_value();
		if (!f || !t) return;
		frappe.call({ method: "marble_manufacturing.dashboard.get_data", args: { from_date: f, to_date: t } }).then((r) => {
			this.data = r.message;
			this.render();
		});
	}

	render() {
		const d = this.data, k = d.kpi;
		const kpi = (l, v, s, cls = "", act = "") => `<div class="mm-kpi ${cls} ${act ? "click" : ""}" ${act ? `data-kpi="${act}" role="button" tabindex="0"` : ""}><div class="l" title="${l}">${l}</div><div class="v">${v}</div><div class="s" title="${frappe.utils.escape_html(String(s || ""))}">${s || "&nbsp;"}</div></div>`;
		const list = (a) => (a.length ? a.map((x) => frappe.utils.escape_html(x)).join(", ") : __("None"));
		const h = [];
		h.push(`<div class="mm-note">${__("Window {0} → {1}. Finite-capacity schedule of all open orders (A confirmed → B planned → C tentative, by priority & delivery). Last replanned: {2}",
			[frappe.datetime.str_to_user(d.from_date), frappe.datetime.str_to_user(d.to_date), d.last_replan ? frappe.datetime.str_to_user(d.last_replan) : "-"])}</div>`);
		h.push(`<div class="mm-kgroup"><div class="mm-ktitle">${__("Machine Capacity")}</div><div class="mm-grid">
			${kpi(__("Total machine capacity"), fmt(k.machine_capacity) + " h", __("effective hours in window"), "", "mreport")}
			${kpi(__("Used (confirmed + planned)"), fmt(k.machine_used) + " h", "", "", "mtable")}
			${kpi(__("Available"), fmt(k.machine_available) + " h", "", k.machine_available < 0 ? "red" : "green", "mtable")}
			${kpi(__("Overall utilization"), k.machine_util + "%", "", k.machine_util >= d.threshold ? "orange" : "", "mreport")}
			${kpi(__("Overloaded machines"), k.overloaded.length, list(k.overloaded), k.overloaded.length ? "red" : "green", "overloaded")}
			${kpi(__("Under maintenance / down"), k.under_maintenance.length, list(k.under_maintenance), k.under_maintenance.length ? "orange" : "", "down")}
			${kpi(__("Downtime / maintenance"), k.downtime_hours + " / " + k.maintenance_hours + " h", __("machine hours lost"), "", "downtime")}
		</div></div>`);
		h.push(`<div class="mm-kgroup"><div class="mm-ktitle">${__("Manpower Capacity")}</div><div class="mm-grid">
			${kpi(__("Workers (active / total)"), k.available_workers + " / " + k.total_workers, __("{0} allocated in window", [k.allocated_workers]), "", "workers")}
			${kpi(__("Available labour hours"), fmt(k.labour_available) + " h", "", "", "stable")}
			${kpi(__("Committed labour hours"), fmt(k.labour_committed) + " h", "", "", "stable")}
			${kpi(__("Labour utilization"), k.labour_util + "%", "", k.labour_util >= d.threshold ? "orange" : "", "stable")}
			${kpi(__("Overtime hours logged"), k.overtime_hours, __("view labour productivity"), "", "overtime")}
			${kpi(__("Skill shortages"), k.skill_shortages.length, list(k.skill_shortages), k.skill_shortages.length ? "red" : "green", "shortage")}
		</div></div>`);
		h.push(`<div class="mm-kgroup"><div class="mm-ktitle">${__("Production Capacity")}</div><div class="mm-grid">
			${kpi(__("Confirmed (A)"), k.confirmed, __("{0} in progress", [k.in_progress]), "", "cat:A - Confirmed")}
			${kpi(__("Planned (B)"), k.planned, "", "", "cat:B - Planned")}
			${kpi(__("Tentative (C)"), k.tentative, __("forecast only"), "", "cat:C - Tentative")}
			${kpi(__("Delayed (past delivery)"), k.delayed, "", k.delayed ? "red" : "green", "delayed")}
			${kpi(__("Capacity-constrained"), k.constrained, __("cannot finish in horizon"), k.constrained ? "red" : "", "constrained")}
			${kpi(__("Projects at delivery risk"), k.at_risk, "", k.at_risk ? "red" : "green", "risk")}
			${kpi(__("Awaiting QC"), k.qc_pending, "", "", "qc")}
		</div></div>`);
		h.push(`<div class="mm-sec"><h5>${__("Alerts")}</h5>${d.alerts.length ? d.alerts.map((a) =>
			`<div class="mm-alert ${a.level}">${frappe.utils.escape_html(a.text)}</div>`).join("") : `<div class="text-muted">${__("No capacity alerts in this window.")}</div>`}</div>`);

		h.push(`<div class="mm-sec"><h5>${__("Production Loading Calendar")}</h5>
			<div class="mm-tabs">${[["machine", __("By Machine")], ["order", __("By Production Order")], ["skill", __("By Skill Category")]]
				.map(([v, l]) => `<button data-view="${v}" class="${this.view === v ? "active" : ""}">${l}</button>`).join("")}</div>
			<div class="mm-legend" style="margin-bottom:8px">
				<span><i style="background:var(--mm-a)"></i>${__("Confirmed (A)")}</span><span><i style="background:var(--mm-b)"></i>${__("Planned (B)")}</span>
				<span><i style="background:#9aa4b2"></i>${__("Tentative (C)")}</span><span><i style="background:var(--mm-grn)"></i>${__("Completed stage")}</span>
				<span><i style="background:#7b5cc4"></i>${__("Outsourced")}</span><span><i style="background:#d64545"></i>${__("Maintenance / downtime")}</span>
				<span><i style="background:var(--mm-red);width:3px"></i>${__("Delivery date")}</span></div>
			<div class="mm-gantt"></div></div>`);

		h.push(`<div class="mm-sec" id="mm-machines"><h5>${__("Machine Capacity & Loading")}</h5><div style="overflow-x:auto">${this.machine_table()}</div></div>`);
		h.push(`<div class="mm-sec" id="mm-skills"><h5>${__("Manpower Capacity by Skill")}</h5><div style="overflow-x:auto">${this.skill_table()}</div></div>`);
		h.push(`<div class="mm-sec"><h5>${__("Confirmed & Planned Production Load")}</h5><div style="overflow-x:auto">${this.order_table()}</div></div>`);
		this.$body.html(h.join(""));
		this.$body.find(".mm-tabs button").on("click", (e) => { this.view = $(e.currentTarget).data("view"); this.render(); });
		this.render_gantt();
		this.$body.find("[data-kpi]").on("click keydown", (e) => {
			if (e.type === "keydown" && e.key !== "Enter") return;
			this.kpi_action($(e.currentTarget).attr("data-kpi"));
		});
		this.$body.find(".mm-machine-link").on("click", (e) => { e.preventDefault(); marble_manufacturing.show_machine_breakdown($(e.currentTarget).attr("data-machine"), this.data.from_date, this.data.to_date); });
		this.$body.find("[data-order]").on("click", (e) => frappe.set_route("Form", "Work Order", $(e.currentTarget).attr("data-order")));
	}

	kpi_action(act) {
		const d = this.data, k = d.kpi;
		const SPO = "Work Order";
		const open = ["in", ["Draft", "Not Started", "In Process", "Stock Reserved", "Stock Partially Reserved"]];
		const list = (dt, filters) => { frappe.route_options = filters; frappe.set_route("List", dt); };
		const report = (name, filters) => { frappe.route_options = filters; frappe.set_route("query-report", name); };
		const scroll = (id) => {
			const el = document.getElementById(id);
			if (el) { el.scrollIntoView({ behavior: "smooth", block: "start" }); el.classList.add("mm-flash"); setTimeout(() => el.classList.remove("mm-flash"), 1200); }
		};
		const orders = (fn) => {
			const names = d.orders.filter(fn).map((o) => o.name);
			if (!names.length) return frappe.show_alert({ message: __("No matching orders"), indicator: "green" });
			list(SPO, { name: ["in", names] });
		};
		const win = { from_date: d.from_date, to_date: d.to_date };
		if (act.startsWith("cat:")) return list(SPO, { mm_capacity_category: act.slice(4), docstatus: ["<", 2], status: open });
		const map = {
			mreport: () => report("Machine Utilization", win),
			mtable: () => scroll("mm-machines"),
			stable: () => scroll("mm-skills"),
			overloaded: () => k.overloaded.length ? list("Workstation", { workstation_name: ["in", k.overloaded] }) : scroll("mm-machines"),
			down: () => list("Workstation", { status: ["in", ["Problem", "Maintenance"]] }),
			downtime: () => list("Downtime Entry", { from_time: ["<=", d.to_date + " 23:59:59"] }),
			workers: () => list("Employee", { designation: ["in", d.skills.map((s) => s.name)], status: "Active" }),
			overtime: () => report("Labour Productivity", win),
			shortage: () => k.skill_shortages.length ? list("Employee", { designation: ["in", k.skill_shortages] }) : scroll("mm-skills"),
			delayed: () => orders((o) => o.category !== "C - Tentative" && o.delivery && o.delivery < d.today),
			constrained: () => orders((o) => !o.scheduled),
			risk: () => orders((o) => !o.on_time && o.category !== "C - Tentative"),
			qc: () => list(SPO, { mm_qc_status: "Pending", docstatus: 1 }),
		};
		map[act] && map[act]();
	}

	machine_table() {
		const rows = this.data.machines.map((m) => {
			const tot = Math.max(m.effective, m.confirmed + m.planned + m.tentative, 1);
			const pct = (x) => (x / tot) * 100;
			const cls = m.overload > 0 ? "text-danger" : m.utilization >= this.data.threshold ? "text-warning" : "";
			return `<tr><td><a class="mm-machine-link" data-machine="${frappe.utils.escape_html(m.name)}" title="${__("How is this calculated?")}">${frappe.utils.escape_html(m.machine_name)} ⓘ</a>
				<div class="text-muted small">${frappe.utils.escape_html(m.stage || "")} · ${m.units} ${__("unit(s)")} ${["Problem", "Maintenance"].includes(m.status) ? `<span class="pill red">${m.status}</span>` : ""}</div></td>
				<td>${m.theoretical}</td><td>${m.maintenance}</td><td>${m.downtime}</td><td><b>${m.effective}</b></td>
				<td>${m.confirmed}</td><td>${m.planned}</td><td>${m.tentative}</td><td>${m.remaining}</td>
				<td style="width:130px"><div class="mm-bar"><span style="width:${pct(m.confirmed)}%;background:var(--mm-a)"></span>
					<span style="width:${pct(m.planned)}%;background:var(--mm-b)"></span><span style="width:${pct(m.tentative)}%;background:var(--mm-c)"></span></div></td>
				<td class="${cls}"><b>${m.utilization}%</b></td><td class="${m.overload > 0 ? "text-danger" : ""}">${m.overload ? "<b>" + m.overload + "</b>" : "-"}</td>
				<td>${m.logged}</td></tr>`;
		}).join("");
		return `<table class="mm-t"><thead><tr><th>${__("Machine")}</th><th>${__("Theoretical")}</th><th>${__("Maint.")}</th><th>${__("Downtime")}</th>
			<th>${__("Effective")}</th><th>${__("Confirmed")}</th><th>${__("Planned")}</th><th>${__("Tentative")}</th><th>${__("Remaining")}</th>
			<th>${__("Load")}</th><th>${__("Util.")}</th><th>${__("Overload h")}</th><th>${__("Actual h")}</th></tr></thead><tbody>${rows}</tbody></table>
			<div class="text-muted small">${__("Hours. Overload = worst gap between A/B work due by a delivery date and effective capacity from today until that date.")}</div>`;
	}

	skill_table() {
		const rows = this.data.skills.map((s) => `<tr><td>${frappe.utils.escape_html(s.name)}</td><td>${s.workers}</td><td>${s.available}</td>
			<td>${s.confirmed}</td><td>${s.planned}</td><td>${s.tentative}</td><td>${s.remaining}</td>
			<td class="${s.utilization >= this.data.threshold ? "text-warning" : ""}"><b>${s.utilization}%</b></td>
			<td class="${s.shortage > 0 ? "text-danger" : ""}">${s.shortage ? "<b>" + s.shortage + "</b>" : "-"}</td><td>${s.overtime}</td></tr>`).join("");
		return `<table class="mm-t"><thead><tr><th>${__("Skill Category")}</th><th>${__("Workers")}</th><th>${__("Available h")}</th>
			<th>${__("Confirmed")}</th><th>${__("Planned")}</th><th>${__("Tentative")}</th><th>${__("Remaining")}</th><th>${__("Util.")}</th>
			<th>${__("Shortage h")}</th><th>${__("OT h")}</th></tr></thead><tbody>${rows}</tbody></table>
			<div class="text-muted small">${__("Available = active workers × shift hours × attendance factor on working days. Workers are not interchangeable across skills.")}</div>`;
	}

	order_table() {
		const rows = this.data.orders.map((o) => `<tr style="cursor:pointer" data-order="${o.name}">
			<td><b>${o.name}</b><div class="text-muted small">${frappe.utils.escape_html(o.customer || "")} · ${frappe.utils.escape_html(o.item)}</div></td>
			<td>${o.category.charAt(0)}</td><td>${o.priority}</td><td>${o.status}</td><td>${o.qty} ${o.uom || ""}</td>
			<td>${o.req_m}</td><td>${o.rem_m}</td><td>${o.req_l}</td><td>${o.rem_l}</td><td>${o.percent}%</td>
			<td>${o.start ? frappe.datetime.str_to_user(o.start) : "-"}</td>
			<td>${o.completion ? frappe.datetime.str_to_user(o.completion) : `<span class="pill red">${__("beyond horizon")}</span>`}</td>
			<td>${o.delivery ? frappe.datetime.str_to_user(o.delivery) : "-"}</td>
			<td>${o.on_time ? `<span class="pill green">${__("On time")}</span>` : `<span class="pill red">${__("At risk")}</span>`}</td></tr>`).join("");
		return `<table class="mm-t"><thead><tr><th>${__("Production Order")}</th><th>${__("Cat.")}</th><th>${__("Priority")}</th><th>${__("Status")}</th>
			<th>${__("Qty")}</th><th>${__("Req. M/c h")}</th><th>${__("Rem. M/c h")}</th><th>${__("Req. Lab h")}</th><th>${__("Rem. Lab h")}</th><th>${__("Done")}</th>
			<th>${__("Planned Start")}</th><th>${__("Expected Finish")}</th><th>${__("Delivery")}</th><th></th></tr></thead><tbody>${rows}</tbody></table>`;
	}

	render_gantt() {
		const d = this.data, n = d.dates.length;
		const cw = Math.max(16, Math.min(34, Math.floor(1100 / Math.max(n, 1))));
		const W = n * cw;
		const tIdx = d.dates.indexOf(d.today);
		const cells = () => d.dates.map((x, i) =>
			`<div class="mm-g-cell ${d.working[i] ? "" : "off"} ${i === tIdx ? "today" : ""}" style="left:${i * cw}px;width:${cw}px"></div>`).join("");
		const idxOf = (s) => {
			if (!s) return null;
			return frappe.datetime.get_day_diff(s, d.from_date);
		};
		const head = `<div class="mm-g-head"><div class="mm-g-lab"><b>${this.view === "machine" ? __("Machine") : this.view === "order" ? __("Production Order / Stage") : __("Skill")}</b></div>
			<div class="mm-g-lane" style="width:${W}px;height:30px">${d.dates.map((x, i) => {
				const dt = frappe.datetime.str_to_obj(x);
				const show = cw >= 22 || i % 2 === 0;
				return show ? `<div style="left:${i * cw}px;width:${cw}px">${dt.getDate()}<br>${dt.getDate() === 1 || i === 0 ? dt.toLocaleString(undefined, { month: "short" }) : ""}</div>` : "";
			}).join("")}</div></div>`;
		const rows = [];
		const bar = (cls, s, e, top, text, title, order) => {
			const st = Math.max(s, 0), en = Math.min(e, n - 1);
			if (en < 0 || st > n - 1) return "";
			return `<div class="mm-g-bar ${cls}" ${order ? `data-order="${order}"` : ""} title="${frappe.utils.escape_html(title)}"
				style="left:${st * cw + 1}px;width:${(en - st + 1) * cw - 2}px;top:${top}px">${frappe.utils.escape_html(text)}</div>`;
		};
		if (this.view === "machine") {
			d.gantt.forEach((g) => {
				// lane packing so overlapping bars stack
				const lanes = [];
				const items = g.bars.slice().sort((a, b) => a.start - b.start).map((b) => {
					let l = lanes.findIndex((end) => end < b.start);
					if (l === -1) { lanes.push(b.end); l = lanes.length - 1; } else lanes[l] = b.end;
					return { ...b, lane: l };
				});
				const hgt = Math.max(1, lanes.length) * 21 + 8;
				const html = items.map((b) => bar(b.category.charAt(0), b.start, b.end, 4 + b.lane * 21,
					`${b.order} · ${b.stage}`, `${b.order} ${b.title}\n${b.stage}: ${b.hours} h`, b.order)).join("")
					+ g.maintenance.map((m) => bar("maint", m.start, m.end, hgt - 8, "", __("Planned maintenance"))).join("")
					+ g.downtime.map((m) => bar("maint", m.start, m.end, hgt - 8, "", __("Downtime / breakdown"))).join("");
				const util = (d.machines.find((m) => m.machine === g.machine || m.name === g.machine) || {});
				rows.push(`<div class="mm-g-row"><div class="mm-g-lab" title="${frappe.utils.escape_html(g.label)}">${frappe.utils.escape_html(g.label)}
					<span class="text-muted small">${util.utilization != null ? util.utilization + "%" : ""}</span></div>
					<div class="mm-g-lane" style="width:${W}px;height:${hgt}px">${cells()}${this.heat(util.daily, cw, hgt)}${html}</div></div>`);
			});
		} else if (this.view === "order") {
			d.orders.forEach((o) => {
				const cat = o.category.charAt(0);
				const s = idxOf(o.start), e = idxOf(o.completion);
				const due = idxOf(o.delivery);
				const dueMark = due != null && due >= 0 && due < n ? `<div class="mm-due" style="left:${(due + 1) * cw - 1}px"></div>` : "";
				rows.push(`<div class="mm-g-row" style="background:var(--control-bg)"><div class="mm-g-lab"><a data-order="${o.name}">${o.name}</a>
					${o.on_time ? "" : `<span class="pill red">${__("risk")}</span>`}<div class="text-muted small">${frappe.utils.escape_html(o.customer || o.item)}</div></div>
					<div class="mm-g-lane" style="width:${W}px;height:34px">${cells()}${s != null ? bar(cat, s, e != null ? e : n - 1, 8, `${o.percent}% · ${o.item}`, o.title, o.name) : ""}${dueMark}</div></div>`);
				o.stages.forEach((st) => {
					const a = idxOf(st.start), b = idxOf(st.end);
					const cls = st.done ? "done" : st.outsourced ? "out" : cat;
					rows.push(`<div class="mm-g-row"><div class="mm-g-lab" style="padding-left:22px">${frappe.utils.escape_html(st.stage)}
						<span class="text-muted small">${frappe.utils.escape_html(st.machine || "")} · ${st.status || ""}</span></div>
						<div class="mm-g-lane" style="width:${W}px;height:26px">${cells()}${a != null ? bar(cls, a, b != null ? b : n - 1, 4, st.machine || st.stage,
							`${st.stage} ${st.start || ""} → ${st.end || __("unscheduled")}`, o.name) : ""}${dueMark}</div></div>`);
				});
			});
		} else {
			d.skills.forEach((s) => {
				rows.push(`<div class="mm-g-row"><div class="mm-g-lab">${frappe.utils.escape_html(s.name)} <span class="text-muted small">${s.workers} ${__("workers")} · ${s.utilization}%</span></div>
					<div class="mm-g-lane" style="width:${W}px;height:30px">${cells()}${this.heat(s.daily, cw, 30, true)}</div></div>`);
			});
		}
		this.$body.find(".mm-gantt").html(head + rows.join(""));
		this.$body.find(".mm-gantt [data-order]").on("click", (e) =>
			frappe.set_route("Form", "Work Order", $(e.currentTarget).attr("data-order")));
	}

	heat(daily, cw, hgt, labels) {
		if (!daily) return "";
		return daily.map((p, i) => {
			if (p < 0) return p === -1 ? `<div class="mm-heat" style="left:${i * cw + 1}px;width:${cw - 2}px;background:rgba(214,69,69,.55)" title="${__("No capacity (down / no workers)")}"></div>` : "";
			if (!p) return "";
			const col = p >= 100 ? "rgba(214,69,69,.30)" : p >= this.data.threshold ? "rgba(224,123,36,.25)" : "rgba(46,155,87,.16)";
			const solid = p >= 100 ? "#d64545" : p >= this.data.threshold ? "#e07b24" : "#2e9b57";
			return labels
				? `<div class="mm-heat" style="left:${i * cw + 1}px;width:${cw - 2}px;background:${solid};opacity:${0.35 + Math.min(p, 100) / 160}" title="${p}%">${cw >= 26 ? p : ""}</div>`
				: `<div class="mm-heat" style="left:${i * cw}px;width:${cw}px;top:0;bottom:0;border-radius:0;background:${col}" title="${p}% booked"></div>`;
		}).join("");
	}
}

function fmt(v) {
	return format_number(v, null, 0);
}
