"""Data for the Production Capacity Dashboard / loading Gantt page."""

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, getdate, today

from marble_manufacturing.planning import get_settings, run_schedule

CATS = ("A - Confirmed", "B - Planned", "C - Tentative")
DOWN = ("Problem", "Maintenance")


def _ranges(days_flags):
	"""[(start_idx, end_idx)] for contiguous True runs."""
	out, start = [], None
	for i, f in enumerate(days_flags + [False]):
		if f and start is None:
			start = i
		elif not f and start is not None:
			out.append((start, i - 1))
			start = None
	return out


@frappe.whitelist()
def get_data(from_date=None, to_date=None):
	frappe.has_permission("Work Order", "read", throw=True)
	settings = get_settings()
	t0 = getdate(today())
	from_date = getdate(from_date or t0)
	to_date = getdate(to_date or add_days(t0, 30))
	if to_date < from_date:
		frappe.throw(_("To Date must be after From Date"))
	days = max(settings.horizon, (to_date - t0).days + 1)
	model, results, docs = run_schedule(days=days)
	w_from = max(from_date, t0)
	a, b = model.window(w_from, to_date)
	n = b - a + 1 if b >= a else 0
	dates = [str(add_days(w_from, i)) for i in range(n)]

	from marble_manufacturing.setup.install import MACHINES

	ws_order = {m[0]: i for i, m in enumerate(MACHINES)}

	# ---- demand due inside the window (for overload / shortage)
	due_m, due_s = defaultdict(list), defaultdict(list)
	for res in results.values():
		sp = res.spec
		if sp.category == "C - Tentative" or not sp.delivery or sp.delivery > to_date:
			continue
		for st in sp.stages:
			if st.machine:
				due_m[st.machine].append((sp.delivery, st.mh))
			if st.skill:
				due_s[st.skill].append((sp.delivery, st.lh))

	def worst_gap(dues, cap):
		"""Largest (work due by D) - (capacity from today to D) over every delivery date D."""
		worst, cum = 0.0, 0.0
		for due, hrs in sorted(dues):
			cum += hrs
			upto = min(model.idx(due), model.days - 1)
			avail = sum(cap[: upto + 1]) if upto >= 0 else 0.0
			worst = max(worst, cum - avail)
		return worst

	logged = defaultdict(float)
	# actual machine hours from vanilla Job Card time logs (one window per job card, however many workers)
	for r in frappe.db.sql(
		"""select t.workstation, sum(timestampdiff(minute, t.from_time, t.to_time)) / 60 as h from (
			select distinct jc.workstation, tl.parent, tl.from_time, tl.to_time
			from `tabJob Card Time Log` tl join `tabJob Card` jc on jc.name = tl.parent
			where jc.docstatus < 2 and tl.to_time is not null and date(tl.from_time) between %s and %s) t
		group by t.workstation""",
		(from_date, to_date),
		as_dict=True,
	):
		if r.workstation:
			logged[r.workstation] = flt(r.h)

	machines = []
	for name, m in sorted(model.machines.items(), key=lambda x: (ws_order.get(x[0], 99), x[0])):
		w = model.machine_window(name, w_from, to_date)
		conf, plan, tent = (w.by_category.get(c, 0.0) for c in CATS)
		eff = w.effective
		util = (conf + plan) / eff * 100 if eff else (100.0 if conf + plan else 0.0)
		overload = worst_gap(due_m.get(name, []), model.m_cap[name])
		daily = []
		for i in range(a, b + 1):
			cap = model.m_cap[name][i]
			used = cap - model.m_free[name][i]
			daily.append(round(used / cap * 100, 0) if cap else (-1 if model.working[i] else -2))
		machines.append(dict(
			name=name, machine_name=m.workstation_name, stage=m.workstation_type, status=m.status,
			units=m.number_of_units, theoretical=round(w.theoretical, 1), effective=round(eff, 1),
			maintenance=round(w.maintenance, 1), downtime=round(w.downtime, 1), confirmed=round(conf, 1),
			planned=round(plan, 1), tentative=round(tent, 1), remaining=round(eff - conf - plan, 1),
			utilization=round(util, 1), overload=round(overload, 1), logged=round(logged.get(name, 0), 1),
			daily=daily,
		))

	ot_hours = defaultdict(float)
	for r in frappe.db.sql(
		"""select e.designation, sum(tl.time_in_mins) / 60 h from `tabJob Card Time Log` tl
		join `tabJob Card` jc on jc.name = tl.parent join `tabEmployee` e on e.name = tl.employee
		where jc.docstatus < 2 and tl.mm_overtime = 1 and date(tl.from_time) between %s and %s group by e.designation""",
		(from_date, to_date), as_dict=True,
	):
		ot_hours[r.designation] = flt(r.h)

	skills = []
	for name in sorted(model.skills):
		w = model.skill_window(name, w_from, to_date)
		conf, plan, tent = (w.by_category.get(c, 0.0) for c in CATS)
		util = (conf + plan) / w.available * 100 if w.available else (100.0 if conf + plan else 0.0)
		short = worst_gap(due_s.get(name, []), model.s_cap[name])
		daily = []
		for i in range(a, b + 1):
			cap = model.s_cap[name][i]
			used = cap - model.s_free[name][i]
			daily.append(round(used / cap * 100, 0) if cap else (-1 if model.working[i] and used == 0 else -2))
		skills.append(dict(
			name=name, workers=model.worker_count.get(name, 0), available=round(w.available, 1),
			confirmed=round(conf, 1), planned=round(plan, 1), tentative=round(tent, 1),
			remaining=round(w.available - conf - plan, 1), utilization=round(util, 1), shortage=round(short, 1),
			overtime=round(ot_hours.get(name, 0), 1), daily=daily,
		))

	# ---- orders (FRD 28.1)
	so_customer = dict(frappe.get_all("Sales Order", filters={"name": ("in", [d.sales_order for d in docs.values()
																		   if d.sales_order] or [""])},
									  fields=["name", "customer"], as_list=True))
	orders = []
	for name, res in results.items():
		d = docs.get(name)
		if not d:
			continue
		stages = []
		row_by_name = {r.name: r for r in d.operations}
		for st in res.stages:
			r = row_by_name.get(st.key)
			stages.append(dict(stage=st.stage, machine=st.machine, start=str(st.start) if st.start else None,
							   end=str(st.end) if st.end else None, status=r.status if r else "",
							   outsourced=st.get("outsourced")))
		for r in reversed(d.operations):
			if r.status == "Completed" or (flt(d.qty) and flt(r.completed_qty) >= flt(d.qty)):
				stages.insert(0, dict(stage=r.operation, machine=r.workstation, status="Completed",
									  start=str(getdate(r.actual_start_time)) if r.actual_start_time else None,
									  end=str(getdate(r.actual_end_time)) if r.actual_end_time else None, done=1))
		ops = d.operations or []
		pct = (sum(min(flt(r.completed_qty) / flt(d.qty), 1) for r in ops) / len(ops) * 100) if ops and flt(d.qty) else 0
		orders.append(dict(
			name=name, title=d.mm_project_site or d.item_name, customer=so_customer.get(d.sales_order),
			item=d.production_item, qty=d.qty, uom=d.stock_uom,
			category=d.mm_capacity_category, priority=d.mm_priority, status=d.status, sales_order=d.sales_order,
			delivery=str(d.expected_delivery_date) if d.expected_delivery_date else None,
			start=str(res.start) if res.start else None,
			completion=str(res.completion) if res.completion else None, on_time=res.on_time or not res.spec.delivery,
			scheduled=res.scheduled, percent=round(pct, 1),
			rem_m=round(sum(s.mh for s in res.spec.stages), 1), rem_l=round(sum(s.lh for s in res.spec.stages), 1),
			req_m=round(sum(flt(r.time_in_mins) for r in ops) / 60, 1),
			req_l=round(sum(flt(r.time_in_mins) / 60 * (flt(frappe.get_cached_value(
				"Workstation", r.workstation, "mm_operators_per_unit")) or 1) for r in ops if r.workstation), 1),
			stages=stages,
		))
	orders.sort(key=lambda o: (CATS.index(o["category"]) if o["category"] in CATS else 9, o["delivery"] or "9999"))

	# ---- gantt by machine
	gantt = []
	for mrow in machines:
		name = mrow["name"]
		agg = {}
		for i, h, order, stage, cat in model.machine_bookings.get(name, []):
			if a <= i <= b:
				k = (order, stage)
				x = agg.setdefault(k, dict(order=order, stage=stage, category=cat, s=i, e=i, hours=0))
				x["s"], x["e"] = min(x["s"], i), max(x["e"], i)
				x["hours"] += h
		bars = [dict(order=x["order"], stage=x["stage"], category=x["category"], start=x["s"] - a, end=x["e"] - a,
					 hours=round(x["hours"], 1), title=((docs[x["order"]].mm_project_site or docs[x["order"]].item_name) if x["order"] in docs else x["order"]))
				for x in agg.values()]
		maint = _ranges([model.m_maint[name][i] > 0 for i in range(a, b + 1)])
		down = _ranges([model.m_down[name][i] > 0 for i in range(a, b + 1)])
		gantt.append(dict(machine=name, label=mrow["machine_name"], bars=bars,
						  maintenance=[dict(start=s, end=e) for s, e in maint],
						  downtime=[dict(start=s, end=e) for s, e in down]))

	# ---- KPIs and alerts (FRD 40)
	th = settings.threshold
	total_eff = sum(m["effective"] for m in machines)
	used = sum(m["confirmed"] + m["planned"] for m in machines)
	lab_av = sum(s["available"] for s in skills)
	lab_used = sum(s["confirmed"] + s["planned"] for s in skills)
	skill_names = list(model.skills) or [""]
	all_workers = frappe.db.count("Employee", {"designation": ("in", skill_names)})
	active_workers = frappe.db.count("Employee", {"designation": ("in", skill_names), "status": "Active"})
	allocated = frappe.db.sql(
		"""select count(distinct tl.employee) from `tabJob Card Time Log` tl join `tabJob Card` jc on jc.name = tl.parent
		where jc.docstatus < 2 and tl.employee is not null and date(tl.from_time) between %s and %s""",
		(from_date, to_date))[0][0]
	open_orders = orders
	kpi = dict(
		machine_capacity=round(total_eff, 0), machine_used=round(used, 0),
		machine_available=round(total_eff - used, 0),
		machine_util=round(used / total_eff * 100, 1) if total_eff else 0,
		overloaded=[m["machine_name"] for m in machines if m["overload"] > 0 or m["utilization"] >= th],
		under_maintenance=[m["machine_name"] for m in machines if m["status"] in DOWN],
		downtime_hours=round(sum(m["downtime"] for m in machines), 1),
		maintenance_hours=round(sum(m["maintenance"] for m in machines), 1),
		total_workers=all_workers, available_workers=active_workers, allocated_workers=allocated,
		labour_available=round(lab_av, 0), labour_committed=round(lab_used, 0),
		overtime_hours=round(sum(s["overtime"] for s in skills), 1),
		labour_util=round(lab_used / lab_av * 100, 1) if lab_av else 0,
		skill_shortages=[s["name"] for s in skills if s["shortage"] > 0],
		confirmed=sum(1 for o in open_orders if o["category"] == "A - Confirmed"),
		in_progress=sum(1 for o in open_orders if o["status"] == "In Process"),
		planned=sum(1 for o in open_orders if o["category"] == "B - Planned"),
		tentative=sum(1 for o in open_orders if o["category"] == "C - Tentative"),
		delayed=sum(1 for o in open_orders if o["category"] != "C - Tentative" and o["delivery"]
					and getdate(o["delivery"]) < t0),
		constrained=sum(1 for o in open_orders if not o["scheduled"]),
		at_risk=sum(1 for o in open_orders if not o["on_time"] and o["category"] != "C - Tentative"),
		qc_pending=frappe.db.count("Work Order", {"mm_qc_status": "Pending", "docstatus": 1}),
	)

	alerts = []
	for m in machines:
		if m["overload"] > 0:
			alerts.append(dict(level="red", text=_("{0} capacity exceeded by {1} hours against confirmed delivery dates").format(
				m["machine_name"], m["overload"])))
		elif m["utilization"] >= th:
			alerts.append(dict(level="orange", text=_("{0} utilization {1}% is above the {2}% threshold").format(
				m["machine_name"], m["utilization"], th)))
		if m["status"] in DOWN:
			affected = sorted({b["order"] for g in gantt if g["machine"] == m["name"] for b in g["bars"]})
			alerts.append(dict(level="red", text=_("{0} is {1}{2}").format(
				m["machine_name"], m["status"],
				_(" — affects confirmed production {0}").format(", ".join(affected)) if affected else "")))
		elif m["downtime"] or m["maintenance"]:
			affected = sorted({b["order"] for g in gantt if g["machine"] == m["name"] for b in g["bars"]})
			if affected:
				alerts.append(dict(level="orange", text=_("{0}: {1} h maintenance / downtime in period affecting {2}").format(
					m["machine_name"], round(m["maintenance"] + m["downtime"], 1), ", ".join(affected))))
	for s in skills:
		if s["shortage"] > 0:
			alerts.append(dict(level="red", text=_("{0} shortage: {1} labour hours short against delivery dates ({2} workers)").format(
				s["name"], s["shortage"], s["workers"])))
	for o in orders:
		if o["category"] != "C - Tentative" and not o["on_time"]:
			alerts.append(dict(level="red", text=_("{0} ({1}) delivery {2} at risk — expected {3}").format(
				o["name"], o["customer"] or o["item"], frappe.format(o["delivery"], "Date"),
				frappe.format(o["completion"], "Date") if o["completion"] else _("beyond horizon"))))

	return dict(
		from_date=str(w_from), to_date=str(to_date), dates=dates,
		working=[model.working[i] for i in range(a, b + 1)], today=str(t0),
		machines=machines, skills=skills, orders=orders, gantt=gantt, kpi=kpi, alerts=alerts,
		threshold=th, last_replan=frappe.db.get_single_value("Marble Manufacturing Settings", "last_replan_on"),
	)


@frappe.whitelist()
def machine_breakdown(machine, from_date=None, to_date=None):
	"""Every number of one machine's row, with the formula and the source records behind it."""
	frappe.has_permission("Workstation", "read", throw=True)
	data = get_data(from_date, to_date)
	row = next((m for m in data["machines"] if m["name"] == machine), None)
	if not row:
		frappe.throw(_("Workstation {0} is not part of capacity planning (disabled?)").format(machine))
	settings = get_settings()
	t0 = getdate(today())
	w_from, w_to = getdate(data["from_date"]), getdate(data["to_date"])
	model, results, docs = run_schedule(days=max(settings.horizon, (w_to - t0).days + 1))
	m = model.machines[machine]
	a, b = model.window(w_from, w_to)
	idx = range(a, b + 1) if b >= a else range(0)
	working = [i for i in idx if model.working[i]]
	off_days = [str(model.dates[i]) for i in idx if not model.working[i]]

	costs = frappe.get_all("Workstation Cost", filters={"parent": machine, "parenttype": "Workstation"},
						   fields=["operating_component", "operating_cost"])

	def entry_rows(entries):
		out = []
		for r in entries:
			lost = sum(model._lost([r], model.dates[i]) for i in working)
			if lost:
				out.append(dict(name=r.name, type=r.mm_downtime_type or r.stop_reason, from_time=str(r.from_time),
								to_time=str(r.to_time or ""), units=max(cint(r.mm_units_affected), 1),
								hours=round(lost, 2), remarks=r.remarks or "", open_ended=not r.to_time))
		return out

	# loading per order / operation inside the window
	agg = {}
	for i, h, order, stage, cat in model.machine_bookings.get(machine, []):
		if a <= i <= b:
			x = agg.setdefault((order, stage), dict(order=order, operation=stage, category=cat, hours=0.0,
													first=i, last=i))
			x["hours"] += h
			x["first"], x["last"] = min(x["first"], i), max(x["last"], i)
	bookings = []
	for (order, stage), x in agg.items():
		d = docs.get(order)
		op = next((o for o in (d.operations if d else []) if o.operation == stage and o.workstation == machine), None)
		res = results.get(order)
		spec_stage = next((s for s in res.spec.stages if s.stage == stage and s.machine == machine), None) if res else None
		bookings.append(dict(
			order=order, operation=stage, category=x["category"],
			item=d.production_item if d else "", qty=flt(d.qty) if d else 0, status=d.status if d else "",
			bom=d.bom_no if d else "", priority=d.mm_priority if d else "",
			delivery=str(d.expected_delivery_date) if d and d.expected_delivery_date else None,
			op_minutes=flt(op.time_in_mins) if op else 0, completed_qty=flt(op.completed_qty) if op else 0,
			remaining=round(spec_stage.mh, 2) if spec_stage else 0, in_window=round(x["hours"], 2),
			first=str(model.dates[x["first"]]), last=str(model.dates[x["last"]]),
		))
	bookings.sort(key=lambda r: (CATS.index(r["category"]) if r["category"] in CATS else 9, r["first"]))

	# overload: work due by each delivery date vs capacity until then (same rule as the dashboard)
	due = []
	for res in results.values():
		sp = res.spec
		if sp.category == "C - Tentative" or not sp.delivery or sp.delivery > w_to:
			continue
		for st in sp.stages:
			if st.machine == machine:
				due.append((sp.delivery, st.mh, sp.name))
	steps, cum, cap = [], 0.0, model.m_cap[machine]
	for dd, hrs, name in sorted(due):
		cum += hrs
		upto = min(model.idx(dd), model.days - 1)
		avail = sum(cap[: upto + 1]) if upto >= 0 else 0.0
		steps.append(dict(order=name, delivery=str(dd), hours=round(hrs, 2), cumulative=round(cum, 2),
						  capacity=round(avail, 2), gap=round(cum - avail, 2)))

	logs = frappe.db.sql(
		"""select distinct tl.parent as job_card, jc.work_order, jc.operation, tl.from_time, tl.to_time,
			round(timestampdiff(minute, tl.from_time, tl.to_time) / 60, 2) as hours
		from `tabJob Card Time Log` tl join `tabJob Card` jc on jc.name = tl.parent
		where jc.workstation = %s and jc.docstatus < 2 and tl.to_time is not null
			and date(tl.from_time) between %s and %s order by tl.from_time""",
		(machine, data["from_date"], data["to_date"]), as_dict=True)
	seen, uniq = set(), []
	for r in logs:
		k = (r.job_card, str(r.from_time), str(r.to_time))
		if k not in seen:
			seen.add(k)
			uniq.append(r)

	daily = [dict(date=str(model.dates[i]), working=model.working[i], capacity=round(model.m_cap[machine][i], 2),
				  booked=round(model.m_cap[machine][i] - model.m_free[machine][i], 2)) for i in idx]

	return dict(
		row=row, from_date=data["from_date"], to_date=data["to_date"], threshold=data["threshold"],
		workstation=dict(name=machine, type=m.workstation_type, status=m.status, units=m.number_of_units,
						 efficiency=flt(m.mm_efficiency_percent) or 100, capacity_per_shift=m.mm_capacity_per_shift,
						 capacity_uom=m.mm_capacity_uom, skill=m.mm_skill, operators=m.operators_per_unit,
						 hour_rate=flt(m.hour_rate), costs=costs),
		settings=dict(shift_hours=settings.shift_hours, shifts=settings.shifts, weekly_off=settings.weekly_off,
					  holiday_list=settings.holiday_list, day_hours=model.day_hours, overlap=settings.overlap,
					  lag=settings.lag),
		days=dict(total=len(idx), working=len(working), off=off_days),
		maintenance=entry_rows(model.maintenance.get(machine, [])),
		downtime=entry_rows(model.downtime.get(machine, [])),
		bookings=bookings, overload_steps=steps, logs=uniq, daily=daily,
	)
