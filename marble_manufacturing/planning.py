"""Finite-capacity planning engine for the stone factory.

One model is used everywhere (release checks, dynamic replanning, the feasibility check, the
capacity dashboard and the Gantt), so every screen agrees on the numbers.

The model is a day-bucket calendar. For each machine and each skill category it knows how many
effective hours exist on each day (shifts x units x efficiency, minus planned maintenance and
recorded downtime, zero on weekly off / holidays). Work Orders are then loaded operation by
operation (vanilla Work Order Operations), in priority order, onto those buckets: a stage starts no earlier than the day the previous
stage finished and consumes machine hours and labour hours proportionally each day until done.
"""

import math
from collections import defaultdict
from datetime import datetime, timedelta

import frappe
from frappe.model.document import Document
from frappe import _
from frappe.utils import add_days, cint, flt, get_datetime, getdate, now_datetime, today

PRIORITY_RANK = {"Urgent": 0, "High": 1, "Medium": 2, "Low": 3}
CATEGORY_RANK = {"A - Confirmed": 0, "B - Planned": 1, "C - Tentative": 2}
OPEN_STATUSES = ("Draft", "Not Started", "In Process", "Stock Reserved", "Stock Partially Reserved")
LABOUR_COMPONENT = "Operator Labour"
EPS = 1e-6
WEEKDAYS = {"Monday": 0, "Tuesday": 1, "Wednesday": 2, "Thursday": 3, "Friday": 4, "Saturday": 5, "Sunday": 6}


# --------------------------------------------------------------------------- settings
def get_settings():
	s = frappe.get_cached_doc("Marble Manufacturing Settings")
	return frappe._dict(
		doc=s,
		shift_hours=flt(s.shift_hours) or 8.0,
		shifts=cint(s.shifts_per_day) or 1,
		weekly_off=s.weekly_off or "Sunday",
		holiday_list=s.holiday_list,
		attendance=(flt(s.attendance_factor) or 100.0) / 100.0,
		horizon=cint(s.planning_horizon_days) or 180,
		ot_hours=flt(s.overtime_hours_per_day) or 2.0,
		ot_mult=flt(s.overtime_multiplier) or 1.5,
		shift_premium=flt(s.additional_shift_premium) / 100.0,
		temp_workers=cint(s.temp_workers_per_skill) or 2,
		rental_units=cint(s.rental_machine_units) or 1,
		threshold=flt(s.utilization_alert_threshold) or 85.0,
		overlap=cint(s.allow_stage_overlap),
		lag=max(cint(s.stage_transfer_lag_days), 0),
	)


class Scenario(frappe._dict):
	"""Capacity levers applied on top of current resources."""

	def __init__(self, name="Current Resources", **kw):
		super().__init__(
			name=name,
			overtime_hours=0.0,  # extra hours per day for every machine unit and worker
			extra_shifts=0,  # additional full shifts (machines run longer, a new crew is hired)
			extra_machine_units={},  # machine -> additional units (rented / bought)
			extra_workers={},  # skill -> additional temporary workers
			outsourced_stages=set(),  # stage names sent to a subcontractor for the candidate order
		)
		self.update(kw)


# --------------------------------------------------------------------------- model
class CapacityModel:
	def __init__(self, start=None, days=None, scenario=None, settings=None):
		self.settings = settings or get_settings()
		self.scenario = scenario or Scenario()
		self.start = getdate(start or today())
		self.days = cint(days) or self.settings.horizon
		self.dates = [add_days(self.start, i) for i in range(self.days)]
		self.end = self.dates[-1]
		self._load_calendar()
		self._load_machines()
		self._load_skills()
		self.machine_bookings = defaultdict(list)  # machine -> [(idx, hours, order, stage, category)]
		self.skill_bookings = defaultdict(list)

	# ---- calendar
	def _load_calendar(self):
		holidays = set()
		if self.settings.holiday_list:
			holidays = {
				getdate(d)
				for d in frappe.get_all(
					"Holiday",
					filters={"parent": self.settings.holiday_list, "holiday_date": ("between", [self.start, self.end])},
					pluck="holiday_date",
				)
			}
		off = WEEKDAYS.get(self.settings.weekly_off)
		self.working = [not (d in holidays or (off is not None and d.weekday() == off)) for d in self.dates]

	def idx(self, d):
		return (getdate(d) - self.start).days

	@property
	def day_hours(self):
		"""Clock hours a machine runs on a working day under this scenario."""
		s = self.settings
		return s.shift_hours * (s.shifts + cint(self.scenario.extra_shifts)) + flt(self.scenario.overtime_hours)

	# ---- machines (vanilla Workstation + Downtime Entry)
	def _load_machines(self):
		self.machines = {
			m.name: m
			for m in frappe.get_all(
				"Workstation",
				filters={"disabled": 0},
				fields=[
					"name", "workstation_name", "workstation_type", "status", "production_capacity", "hour_rate",
					"mm_efficiency_percent", "mm_rental_cost_per_hour", "mm_skill", "mm_operators_per_unit",
					"mm_capacity_per_shift", "mm_capacity_uom",
				],
			)
		}
		costs = defaultdict(dict)
		for r in frappe.get_all("Workstation Cost", filters={"parenttype": "Workstation"},
								fields=["parent", "operating_component", "operating_cost"]):
			costs[r.parent][r.operating_component] = flt(r.operating_cost)
		for name, m in self.machines.items():
			c = costs.get(name, {})
			m.number_of_units = max(cint(m.production_capacity), 1)
			m.machine_cost = sum(v for k, v in c.items() if k != LABOUR_COMPONENT) or flt(m.hour_rate)
			m.labour_cost = c.get(LABOUR_COMPONENT, 0.0)
			m.operators_per_unit = flt(m.mm_operators_per_unit) or 1.0

		maint, down = defaultdict(list), defaultdict(list)
		for r in get_downtime_entries(self.start, self.end):
			(maint if r.mm_downtime_type == "Planned Maintenance" else down)[r.workstation].append(r)
		self.maintenance = maint
		self.downtime = down
		self.m_theoretical, self.m_maint, self.m_down, self.m_cap, self.m_free = {}, {}, {}, {}, {}
		for name, m in self.machines.items():
			units = m.number_of_units + cint(self.scenario.extra_machine_units.get(name))
			eff = (flt(m.mm_efficiency_percent) or 100.0) / 100.0
			theo, mlost, dlost, cap = [], [], [], []
			for i, d in enumerate(self.dates):
				if not self.working[i]:
					theo.append(0.0), mlost.append(0.0), dlost.append(0.0), cap.append(0.0)
					continue
				t = units * self.day_hours
				ml = self._lost(maint[name], d)
				dl = self._lost(down[name], d)
				ml, dl = min(ml, t), min(dl, max(t - ml, 0))
				theo.append(t), mlost.append(ml), dlost.append(dl)
				cap.append(max(t - ml - dl, 0.0) * eff)
			self.m_theoretical[name], self.m_maint[name], self.m_down[name] = theo, mlost, dlost
			self.m_cap[name], self.m_free[name] = cap, list(cap)

	def _lost(self, entries, d):
		"""Machine-hours lost on day `d` (clock overlap capped at a working day, times units affected)."""
		lost = 0.0
		day_start = datetime.combine(d, datetime.min.time())
		day_end = day_start + timedelta(days=1)
		for r in entries:
			ov = (min(r.end, day_end) - max(get_datetime(r.from_time), day_start)).total_seconds() / 3600.0
			if ov > 0:
				lost += min(ov, self.day_hours) * max(cint(r.mm_units_affected), 1)
		return lost

	# ---- labour (vanilla Designation + Employee)
	def _load_skills(self):
		self.skills = {
			s.name: s
			for s in frappe.get_all(
				"Designation", filters={"mm_is_production_skill": 1},
				fields=["name", "mm_cost_per_hour as cost_per_hour", "mm_overtime_multiplier as overtime_multiplier"],
			)
		}
		counts = defaultdict(int)
		for w in frappe.get_all("Employee", filters={"status": "Active", "designation": ("in", list(self.skills) or [""])},
								fields=["designation"]):
			counts[w.designation] += 1
		self.worker_count = counts
		s = self.settings
		per_worker = (s.shift_hours + flt(self.scenario.overtime_hours)) * s.attendance
		self.s_cap, self.s_free = {}, {}
		for name in self.skills:
			crews = 1 + cint(self.scenario.extra_shifts)  # an additional shift brings its own crew
			workers = counts.get(name, 0) * crews + cint(self.scenario.extra_workers.get(name))
			cap = [workers * per_worker if self.working[i] else 0.0 for i in range(self.days)]
			self.s_cap[name], self.s_free[name] = cap, list(cap)

	# ---- loading
	def schedule(self, spec, record=True):
		"""Load one order (see `order_spec`) onto the calendar. Returns its schedule.

		With stage overlap on, material moves to the next stage in batches: a stage may start
		`lag` days after the previous stage starts, but its cumulative progress can never run
		ahead of what the previous stage had finished `lag` days earlier. With overlap off, a
		stage waits for the whole lot to clear the previous stage.
		"""
		overlap, lag = self.settings.overlap, self.settings.lag
		cursor = max(self.idx(spec.start), 0)
		result = frappe._dict(name=spec.name, stages=[], completion=None, scheduled=True, start=None)
		unconstrained_day = self.day_hours
		prev = None  # (start_idx, end_idx, {idx: cumulative fraction})

		def prev_done(j):
			if prev is None:
				return 1.0
			ps, pe, cum = prev
			if j >= pe:
				return 1.0
			best = 0.0
			for k, v in cum.items():
				if k <= j and v > best:
					best = v
			return best

		for st in spec.stages:
			row = frappe._dict(key=st.key, stage=st.stage, machine=st.machine, skill=st.skill, start=None, end=None)
			result.stages.append(row)
			if not result.scheduled:
				continue
			if prev is not None:
				cursor = max(cursor, prev[0] + lag) if overlap else max(cursor, prev[1])
			if st.stage in (self.scenario.outsourced_stages or set()) and spec.get("is_candidate"):
				lead = max(cint(st.get("lead_days")), 1)
				s_idx = cursor if prev is None else (prev[1] if not overlap else max(cursor, prev[1]))
				row.start, row.end, row.outsourced = self.dates_at(s_idx), self.dates_at(s_idx + lead), True
				prev = (s_idx, s_idx + lead, {s_idx + lead: 1.0})
				if s_idx + lead >= self.days:
					result.scheduled = False
				continue
			mh0, lh0 = flt(st.mh), flt(st.lh)
			mh, lh = mh0, lh0
			machine = st.machine if st.machine in self.m_free else None
			skill = st.skill if st.skill in self.s_free else None
			if mh <= EPS and lh <= EPS:
				e = cursor if prev is None else max(cursor, prev[1] + (lag if overlap else 0))
				row.start = row.end = self.dates_at(e)
				prev = (e, e, {e: 1.0})
				continue
			i, first, done, cum = cursor, None, 0.0, {}
			free_unc = {}
			while i < self.days:
				fr = 1.0
				if mh > EPS:
					avail = self.m_free[machine][i] if machine else (unconstrained_day if self.working[i] else 0.0) - free_unc.get(("m", i), 0.0)
					fr = min(fr, avail / mh)
				if lh > EPS:
					avail = self.s_free[skill][i] if skill else (unconstrained_day if self.working[i] else 0.0) - free_unc.get(("l", i), 0.0)
					fr = min(fr, avail / lh)
				if overlap and prev is not None:
					allowed = prev_done(i - lag) - done
					fr = min(fr, max(allowed, 0.0) / max(1.0 - done, EPS))
				if fr > EPS:
					um, ul = mh * fr, lh * fr
					if um > EPS:
						if machine:
							self.m_free[machine][i] -= um
							if record:
								self.machine_bookings[machine].append((i, um, spec.name, st.stage, spec.category))
						else:
							free_unc[("m", i)] = free_unc.get(("m", i), 0.0) + um
					if ul > EPS:
						if skill:
							self.s_free[skill][i] -= ul
							if record:
								self.skill_bookings[skill].append((i, ul, spec.name, st.stage, spec.category))
						else:
							free_unc[("l", i)] = free_unc.get(("l", i), 0.0) + ul
					mh, lh = mh - um, lh - ul
					done = 1.0 - (mh / mh0 if mh0 > EPS else lh / lh0)
					cum[i] = done
					if first is None:
						first = i
				if mh <= EPS and lh <= EPS:
					break
				i += 1
			if mh > EPS or lh > EPS:
				result.scheduled = False
				row.start = self.dates_at(first) if first is not None else None
				row.blocked_by = machine if (mh > EPS and machine) else skill
				continue
			first = first if first is not None else cursor
			row.start, row.end = self.dates_at(first), self.dates_at(i)
			cum[i] = 1.0
			prev = (first, i, cum)
			cursor = first if overlap else i
		if result.scheduled:
			ends = [s.end for s in result.stages if s.end]
			result.completion = max(ends) if ends else getdate(spec.start)
		starts = [s.start for s in result.stages if s.start]
		result.start = min(starts) if starts else None
		result.on_time = bool(result.scheduled and spec.delivery and result.completion <= getdate(spec.delivery))
		return result

	def dates_at(self, i):
		return add_days(self.start, i)

	# ---- window helpers
	def window(self, from_date, to_date):
		a = max(self.idx(from_date), 0)
		b = min(self.idx(to_date), self.days - 1)
		return a, b

	def machine_window(self, machine, from_date, to_date, categories=None):
		a, b = self.window(from_date, to_date)
		rng = range(a, b + 1) if b >= a else range(0)
		out = frappe._dict(
			theoretical=sum(self.m_theoretical[machine][i] for i in rng),
			maintenance=sum(self.m_maint[machine][i] for i in rng),
			downtime=sum(self.m_down[machine][i] for i in rng),
			effective=sum(self.m_cap[machine][i] for i in rng),
		)
		out.by_category = defaultdict(float)
		for i, h, _o, _s, cat in self.machine_bookings.get(machine, []):
			if a <= i <= b:
				out.by_category[cat] += h
		return out

	def skill_window(self, skill, from_date, to_date):
		a, b = self.window(from_date, to_date)
		rng = range(a, b + 1) if b >= a else range(0)
		out = frappe._dict(available=sum(self.s_cap[skill][i] for i in rng))
		out.by_category = defaultdict(float)
		for i, h, _o, _s, cat in self.skill_bookings.get(skill, []):
			if a <= i <= b:
				out.by_category[cat] += h
		return out


# --------------------------------------------------------------------------- order specs
def get_downtime_entries(start, end):
	"""Vanilla Downtime Entries overlapping [start, end]. Open entries (no end) block until day after tomorrow."""
	out = []
	for r in frappe.get_all(
		"Downtime Entry",
		filters={"docstatus": ("<", 2), "from_time": ("<=", f"{end} 23:59:59")},
		fields=["name", "workstation", "from_time", "to_time", "stop_reason", "remarks", "mm_downtime_type",
				"mm_units_affected"],
	):
		r.end = get_datetime(r.to_time) if r.to_time else datetime.combine(
			add_days(max(getdate(r.from_time), getdate(today())), 2), datetime.min.time())
		r.open = not r.to_time or get_datetime(r.to_time) > now_datetime()
		if getdate(r.end) >= getdate(start) and r.name != frappe.flags.mm_deleting_downtime:
			out.append(r)
	return out


def operation_skill(operation, workstation):
	return (frappe.get_cached_value("Operation", operation, "mm_skill") if operation else None) or (
		frappe.get_cached_value("Workstation", workstation, "mm_skill") if workstation else None)


def make_stage(key, operation, workstation, hours, lead_days=None):
	ops = flt(frappe.get_cached_value("Workstation", workstation, "mm_operators_per_unit")) if workstation else 0
	return frappe._dict(
		key=key, stage=operation, machine=workstation, skill=operation_skill(operation, workstation),
		mh=hours if workstation else 0.0, lh=hours * (ops or 1.0),
		lead_days=lead_days if lead_days is not None else frappe.get_cached_value(
			"Operation", operation, "mm_outsourcing_lead_days"),
	)


def stage_remaining(row, qty):
	"""Remaining machine hours of a Work Order Operation (pro-rata on completed qty from Job Cards)."""
	if row.status == "Completed":
		return 0.0
	total = flt(row.time_in_mins) / 60.0
	done = min(flt(row.completed_qty) / flt(qty), 1.0) if flt(qty) else 0.0
	return max(total * (1 - done), 0.0)


def order_spec(doc, candidate=False):
	"""Planning view of a Work Order (doc or dict with `operations`)."""
	stages = []
	for row in sorted(doc.get("operations") or [], key=lambda r: (cint(r.get("sequence_id")), cint(r.get("idx")))):
		row = frappe._dict(row.as_dict() if isinstance(row, Document) else row)
		h = stage_remaining(row, doc.get("qty"))
		if h <= EPS:
			continue
		stages.append(make_stage(row.get("name") or row.get("idx"), row.operation, row.workstation, h))
	start = getdate(today())
	if doc.get("planned_start_date") and getdate(doc.get("planned_start_date")) > start:
		start = getdate(doc.get("planned_start_date"))
	return frappe._dict(
		name=doc.get("name") or "NEW",
		label="{0} × {1}".format(flt(doc.get("qty")), doc.get("item_name") or doc.get("production_item")),
		category=doc.get("mm_capacity_category") or "A - Confirmed",
		priority=doc.get("mm_priority") or "Medium",
		delivery=getdate(doc.get("expected_delivery_date")) if doc.get("expected_delivery_date") else None,
		start=start,
		stages=stages,
		is_candidate=candidate,
		creation=doc.get("creation") or now_datetime(),
	)


def bom_spec(bom_no, qty, name="CANDIDATE", category="A - Confirmed", priority="High", delivery=None, start=None,
			 candidate=True, multi_level=True):
	"""Planning view of an order that does not exist yet. Operations are built by vanilla
	Work Order logic, so a multi-level BOM brings its sub-assembly operations (scaled) as well."""
	bom = frappe.get_cached_doc("BOM", bom_no)
	wo = frappe.new_doc("Work Order")
	wo.update({"production_item": bom.item, "bom_no": bom_no, "qty": qty, "company": bom.company,
			   "use_multi_level_bom": 1 if multi_level else 0})
	wo.set_work_order_operations()
	stages = [
		make_stage(f"{name}-{op.idx}", op.operation, op.workstation, flt(op.time_in_mins) / 60.0)
		for op in wo.operations
	]
	return frappe._dict(name=name, label=f"{flt(qty)} × {bom.item_name or bom.item}", category=category,
						priority=priority, delivery=getdate(delivery) if delivery else None,
						start=max(getdate(start or today()), getdate(today())), stages=stages, is_candidate=candidate,
						creation=now_datetime())


def parent_work_order(doc):
	"""Multi-level BOM with separate sub-assembly Work Orders: the Work Order this one feeds."""
	if doc.get("mm_parent_work_order"):
		return doc.mm_parent_work_order
	if doc.get("production_plan") and doc.get("production_plan_sub_assembly_item"):
		row = frappe.db.get_value("Production Plan Sub Assembly Item", doc.production_plan_sub_assembly_item,
								  ["parent_item_code"], as_dict=True)
		if row and row.parent_item_code:
			return frappe.db.get_value("Work Order", {"production_plan": doc.production_plan, "docstatus": ("<", 2),
													   "production_item": row.parent_item_code}, "name")


def dependency_order(specs, docs):
	"""Keep priority order, but always load a sub-assembly before the order it feeds."""
	children = {}
	for d in docs:
		parent = parent_work_order(d)
		if parent:
			children.setdefault(parent, []).append(d.name)
	by_name = {sp.name: sp for sp in specs}
	out, seen = [], set()

	def visit(sp, stack=()):
		if sp.name in seen or sp.name in stack:
			return
		for c in children.get(sp.name, []):
			if c in by_name:
				visit(by_name[c], stack + (sp.name,))
		seen.add(sp.name)
		out.append(sp)

	for sp in specs:
		sp.depends_on = [c for c in children.get(sp.name, []) if c in by_name]
		visit(sp)
	return out


def sort_key(spec):
	return (
		CATEGORY_RANK.get(spec.category, 9),
		PRIORITY_RANK.get(spec.priority, 9),
		spec.delivery or getdate("2999-12-31"),
		str(spec.creation),
	)


def get_open_orders(categories=None, exclude=None):
	filters = {"docstatus": ("<", 2), "status": ("in", OPEN_STATUSES)}
	if categories:
		filters["mm_capacity_category"] = ("in", list(categories))
	names = frappe.get_all("Work Order", filters=filters, pluck="name")
	return [frappe.get_doc("Work Order", n) for n in names if n != exclude]


def run_schedule(categories=("A - Confirmed", "B - Planned", "C - Tentative"), scenario=None, extra=None,
				 exclude=None, days=None, docs=None):
	"""Schedule all open orders of `categories` (plus `extra` specs, loaded last)."""
	settings = get_settings()
	model = CapacityModel(scenario=scenario, settings=settings, days=days or settings.horizon)
	docs = docs if docs is not None else get_open_orders(categories, exclude=exclude)
	specs = dependency_order(sorted([order_spec(d) for d in docs], key=sort_key), docs)
	results = {}
	for spec in specs + list(extra or []):
		blocked = None
		for child in spec.get("depends_on") or []:
			cres = results.get(child)
			if not cres:
				continue
			if not cres.scheduled:
				blocked = child
				continue
			ready = add_days(cres.completion, max(model.settings.lag, 1))
			if getdate(ready) > getdate(spec.start):
				spec.start = getdate(ready)
		if blocked:
			spec.start = model.end  # the sub-assembly itself does not fit in the horizon
		res = model.schedule(spec)
		res.depends_on = spec.get("depends_on") or []
		res.spec = spec
		results[spec.name] = res
	return model, results, {d.name: d for d in docs}


def at(d, hour):
	return datetime.combine(getdate(d), datetime.min.time()) + timedelta(hours=hour) if d else None


# --------------------------------------------------------------------------- dynamic replanning
def replan(notify=True):
	"""Recalculate every open Work Order's operation dates and expected completion (FRD 39).

	Writes back to vanilla fields (Work Order Operation planned start/end, Work Order planned end,
	Job Card expected start/end) so standard ERPNext screens show the finite-capacity plan."""
	model, results, docs = run_schedule()
	s = model.settings
	day_end = 8 + s.shift_hours * s.shifts
	newly_at_risk = []
	for name, res in results.items():
		doc = docs.get(name)
		if not doc:
			continue
		for st in res.stages:
			vals = {"planned_start_time": at(st.start, 8), "planned_end_time": at(st.end, day_end)}
			frappe.db.set_value("Work Order Operation", st.key, vals, update_modified=False)
			for jc in frappe.get_all("Job Card", filters={"operation_id": st.key, "docstatus": 0}, pluck="name"):
				frappe.db.set_value("Job Card", jc, {"expected_start_date": vals["planned_start_time"],
													 "expected_end_date": vals["planned_end_time"]}, update_modified=False)
		rem_m = sum(x.mh for x in res.spec.stages)
		rem_l = sum(x.lh for x in res.spec.stages)
		at_risk = 0 if res.on_time else 1
		if not res.scheduled:
			blocked = [x for x in res.stages if x.get("blocked_by")]
			note = _("Cannot be completed within the {0}-day planning horizon").format(model.days) + (
				_(" (blocked at {0} on {1})").format(blocked[0].stage, blocked[0].blocked_by) if blocked else "")
		elif not res.spec.delivery:
			note, at_risk = _("No delivery date"), 0
		elif not res.on_time:
			note = _("Expected completion {0} is after the delivery date {1}").format(
				frappe.format(res.completion, "Date"), frappe.format(res.spec.delivery, "Date"))
		else:
			note = _("On schedule")
		if res.depends_on:
			note += _(" — waits for sub-assembly {0}").format(", ".join(res.depends_on))
		if at_risk and not doc.mm_delivery_risk and res.spec.category != "C - Tentative":
			newly_at_risk.append((doc, note))
		vals = {
			"mm_expected_completion": res.completion,
			"mm_delivery_risk": at_risk,
			"mm_remaining_machine_hours": rem_m,
			"mm_remaining_labour_hours": rem_l,
			"mm_schedule_remarks": note + _(" (replanned {0})").format(frappe.format(now_datetime(), "Datetime")),
		}
		parent = parent_work_order(doc)
		if parent and parent != doc.mm_parent_work_order:
			vals["mm_parent_work_order"] = parent
		if res.completion:
			vals["planned_end_date"] = max(at(res.completion, day_end), get_datetime(doc.planned_start_date))
		frappe.db.set_value("Work Order", name, vals, update_modified=False)
	frappe.db.set_single_value("Marble Manufacturing Settings", "last_replan_on", now_datetime(), update_modified=False)
	if notify and newly_at_risk:
		for doc, reason in newly_at_risk:
			notify_delivery_risk(doc, reason)
	return {"orders": len(results), "at_risk": sum(1 for r in results.values() if r.spec.delivery and not r.on_time)}


def manufacturing_managers():
	return [u for u in frappe.get_all("Has Role", filters={"role": "Manufacturing Manager", "parenttype": "User"},
									  pluck="parent", distinct=True)
			if u not in ("Administrator", "Guest") and frappe.db.get_value("User", u, "enabled")] or ["Administrator"]


def notify_delivery_risk(doc, reason):
	from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification

	enqueue_create_notification(manufacturing_managers(), {
		"type": "Alert", "document_type": "Work Order", "document_name": doc.name,
		"subject": _("Delivery at risk: {0} ({1})").format(doc.name, doc.item_name or doc.production_item),
		"email_content": reason,
	})


def enqueue_replan(doc=None, method=None):
	"""Hook target: trigger a background recalculation after a relevant change."""
	if frappe.flags.in_install or frappe.flags.in_migrate or frappe.flags.in_import or frappe.flags.mm_no_replan:
		return
	frappe.enqueue(
		"marble_manufacturing.planning.replan",
		queue="short",
		job_id="marble_manufacturing_replan",
		deduplicate=True,
		enqueue_after_commit=True,
	)


def daily_replan():
	replan(notify=True)


@frappe.whitelist()
def replan_now():
	frappe.only_for(("System Manager", "Manufacturing Manager", "Manufacturing User"))
	return replan(notify=True)


def check_release(doc):
	"""Release gate (FRD 13 & 38): refuse if the order cannot be met with finite capacity, or if it
	would push a confirmed order past its delivery date."""
	for row in doc.operations:
		if row.workstation and frappe.db.get_value("Workstation", row.workstation, "disabled"):
			yield _("Operation {0}: workstation {1} is disabled").format(row.operation, row.workstation)

	if doc.mm_capacity_category == "C - Tentative":
		return
	cats = ("A - Confirmed", "B - Planned")
	others = get_open_orders(cats, exclude=doc.name)
	_m0, before, _d0 = run_schedule(docs=others)
	model, after, _d1 = run_schedule(docs=others + [doc])
	mine = after.get(doc.name)
	if mine and not mine.scheduled:
		blocked = [x for x in mine.stages if x.get("blocked_by")]
		yield _("Not enough capacity within the planning horizon{0}").format(
			_(" — bottleneck: {0}").format(blocked[0].blocked_by) if blocked else "")
	elif mine and mine.spec.delivery and not mine.on_time:
		yield _("Finite-capacity completion {0} is after the delivery date {1}").format(
			frappe.format(mine.completion, "Date"), frappe.format(mine.spec.delivery, "Date"))
	for name, res in after.items():
		if name == doc.name or not res.spec.category.startswith("A"):
			continue
		if before.get(name) and before[name].on_time and not res.on_time:
			yield _("Releasing this order would delay confirmed order {0} (priority {1}) past its delivery date").format(
				name, res.spec.priority)


def ceil_div(a, b):
	return int(math.ceil(a / b)) if b else 0
