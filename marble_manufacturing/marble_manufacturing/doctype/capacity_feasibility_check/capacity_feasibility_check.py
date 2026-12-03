# Copyright (c) 2026, Sanskar Technolab and contributors
# For license information, please see license.txt
"""FRD 29–36 & 41: production capacity feasibility check, bottlenecks, what-if scenarios and the
management decision for a new / tentative project."""

import math

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, cint, flt, getdate, now_datetime, today

from erpnext.manufacturing.doctype.bom.bom import get_bom_items_as_dict
from marble_manufacturing.planning import (
	Scenario,
	bom_spec,
	get_open_orders,
	get_settings,
	order_spec,
	run_schedule,
)

RATING_COLOR = {"GREEN": "green", "YELLOW": "yellow", "ORANGE": "orange", "RED": "red"}


class CapacityFeasibilityCheck(Document):
	def validate(self):
		if self.production_order and not self.item_code:
			self.fill_from_order()
		if not self.bom_no and self.item_code:
			self.bom_no = frappe.db.get_value("Item", self.item_code, "default_bom") or frappe.db.get_value(
				"BOM", {"item": self.item_code, "is_active": 1, "is_default": 1, "docstatus": 1})
		if self.item_code and not self.bom_no:
			frappe.throw(_("No active BOM (with operations) found for {0}").format(self.item_code))
		if self.wastage_percent is None:
			self.wastage_percent = frappe.db.get_single_value("Marble Manufacturing Settings", "default_wastage_percent")
		if getdate(self.required_delivery_date) < getdate(self.planned_start_date):
			frappe.throw(_("Required delivery date is before the start date"))
		if self.decision != "Pending" and not self.result_rating:
			frappe.throw(_("Run the feasibility check before recording a decision"))

	def fill_from_order(self):
		wo = frappe.get_doc("Work Order", self.production_order)
		customer = frappe.db.get_value("Sales Order", wo.sales_order, "customer") if wo.sales_order else None
		self.update({
			"customer": customer, "project_name": wo.mm_project_site or wo.project or wo.name, "company": wo.company,
			"item_code": wo.production_item, "qty": wo.qty, "bom_no": wo.bom_no, "wastage_percent": wo.mm_wastage_percent,
			"required_delivery_date": wo.expected_delivery_date or self.required_delivery_date, "priority": wo.mm_priority,
		})

	# ------------------------------------------------------------------ candidate
	def candidate(self):
		"""(planning spec, material requirement rows) for the project being evaluated."""
		if self.production_order:
			wo = frappe.get_doc("Work Order", self.production_order)
			d = wo.as_dict()
			d.update(name="CANDIDATE", planned_start_date=self.planned_start_date,
					 expected_delivery_date=self.required_delivery_date)
			spec = order_spec(frappe._dict(d), candidate=True)
			materials = [frappe._dict(item_code=r.item_code, uom=r.stock_uom,
									  required_qty=max(flt(r.required_qty) - flt(r.transferred_qty), 0))
						 for r in wo.required_items]
		else:
			spec = bom_spec(self.bom_no, self.qty, priority=self.priority, delivery=self.required_delivery_date,
							start=self.planned_start_date, multi_level=bool(self.use_multi_level_bom))
			w = 1 + flt(self.wastage_percent) / 100.0
			materials = []
			for it in get_bom_items_as_dict(self.bom_no, self.company or frappe.defaults.get_global_default("company"),
											qty=self.qty, fetch_exploded=cint(self.use_multi_level_bom)).values():
				q = flt(it.qty) * w
				if cint(frappe.get_cached_value("UOM", it.stock_uom, "must_be_whole_number")):
					q = math.ceil(q - 1e-9)
				materials.append(frappe._dict(item_code=it.item_code, uom=it.stock_uom, required_qty=q))
		spec.category = "Z"  # loaded after every committed order
		return spec, materials

	def base_docs(self):
		cats = ["A - Confirmed"] + (["B - Planned"] if self.include_planned_load else [])
		return get_open_orders(cats, exclude=self.production_order)

	# ------------------------------------------------------------------ main
	@frappe.whitelist()
	def run_check(self):
		settings = get_settings()
		cand_spec, cand_materials = self.candidate()
		base = self.base_docs()
		start, due = getdate(self.planned_start_date), getdate(self.required_delivery_date)
		horizon = max(settings.horizon, (due - getdate(today())).days + 60)

		def simulate(scenario):
			spec = frappe._dict(cand_spec, stages=[frappe._dict(x) for x in cand_spec.stages])
			model, results, _docs = run_schedule(scenario=scenario, extra=[spec], docs=base, days=horizon)
			return model, results["CANDIDATE"], spec

		model, res, spec = simulate(Scenario("A – Current Resources"))

		# ---- requirement vs capacity in the delivery window (FRD 29/30/31/32)
		self.set("requirements", [])
		mach_req, skill_req, stage_of = {}, {}, {}
		for st in spec.stages:
			if st.machine:
				mach_req[st.machine] = mach_req.get(st.machine, 0) + st.mh
				stage_of.setdefault(st.machine, st.stage)
			if st.skill:
				skill_req[st.skill] = skill_req.get(st.skill, 0) + st.lh
				stage_of.setdefault(("s", st.skill), st.stage)
		shortages = []
		for m, req in mach_req.items():
			w = model.machine_window(m, start, due)
			committed = sum(h for c, h in w.by_category.items() if c != "Z")
			remaining = w.effective - committed
			gap = remaining - req
			row = self.append("requirements", {
				"resource_type": "Machine", "resource": m,
				"production_stage": stage_of.get(m), "required": req, "available": w.effective,
				"committed": committed, "remaining": remaining, "shortfall": gap, "unit": "Machine hrs",
				"status": "OK" if gap >= 0 else "Short",
			})
			if gap < 0:
				shortages.append(("Machine", m, -gap, row))
		for s, req in skill_req.items():
			w = model.skill_window(s, start, due)
			committed = sum(h for c, h in w.by_category.items() if c != "Z")
			remaining = w.available - committed
			gap = remaining - req
			row = self.append("requirements", {
				"resource_type": "Skill", "resource": s, "production_stage": stage_of.get(("s", s)),
				"required": req, "available": w.available, "committed": committed, "remaining": remaining,
				"shortfall": gap, "unit": "Labour hrs", "status": "OK" if gap >= 0 else "Short",
			})
			if gap < 0:
				shortages.append(("Skill", s, -gap, row))

		material_ok = True
		reserved = self.reserved_material(base)
		for m in cand_materials:
			stock = flt(frappe.db.sql("select sum(actual_qty) from tabBin where item_code=%s", m.item_code)[0][0])
			avail = stock - reserved.get(m.item_code, 0)
			gap = avail - flt(m.required_qty)
			self.append("requirements", {
				"resource_type": "Material", "resource": m.item_code, "required": m.required_qty,
				"available": stock, "committed": reserved.get(m.item_code, 0), "remaining": avail,
				"shortfall": gap, "unit": m.uom or "", "status": "OK" if gap >= 0 else "Short",
			})
			if gap < 0:
				material_ok = False

		# bottleneck = biggest shortfall, else the resource that blocked scheduling
		bottleneck = None
		if shortages:
			kind, res_name, hrs, row = max(shortages, key=lambda x: x[2])
			row.status = "Bottleneck"
			bottleneck = frappe._dict(kind=kind, name=res_name, hours=hrs, label=row.resource)
		elif not res.scheduled:
			blk = next((s for s in res.stages if s.get("blocked_by")), None)
			if blk:
				bottleneck = frappe._dict(kind="Machine" if blk.blocked_by in model.machines else "Skill",
										  name=blk.blocked_by, hours=0, label=blk.blocked_by)

		self.append("requirements", {
			"resource_type": "Delivery", "resource": _("Finite-capacity completion"),
			"required": 0, "remaining": 0, "shortfall": (due - res.completion).days if res.completion else -999,
			"unit": "days slack", "status": "OK" if res.on_time else "Short",
		})

		# ---- costs
		base_cost = self.internal_cost(spec, model)
		self.estimated_cost = base_cost
		revenue = flt(self.estimated_revenue)
		m_short = {n: h for k, n, h, _r in shortages if k == "Machine"}
		s_short = {n: h for k, n, h, _r in shortages if k == "Skill"}
		window_days = max(sum(1 for i in range(*self._idx_range(model, start, due)) if model.working[i]), 1)

		def mrate(m):
			return flt((model.machines.get(m) or {}).get("machine_cost"))

		def srate(s):
			return flt((model.skills.get(s) or {}).get("cost_per_hour"))

		scenarios = []

		def add_scenario(key, desc, scenario, cost, workers=0, machines=0, extra_hours=0):
			_m, r, _s = simulate(scenario) if key != "A" else (model, res, spec)
			scenarios.append(frappe._dict(
				key=key, scenario=scenario.name, description=desc, completion_date=r.completion,
				feasible=1 if r.on_time else 0, additional_hours=extra_hours, additional_workers=workers,
				additional_machines=machines, additional_cost=flt(cost, 2),
				profit_impact=flt(revenue - base_cost - cost, 2) if revenue else 0,
			))

		add_scenario("A", _("Current machines, current workers and normal working hours."), Scenario("A – Current Resources"), 0)

		ot = settings.ot_hours
		ot_cost = sum(h * mrate(m) for m, h in m_short.items()) + sum(h * srate(s) * settings.ot_mult for s, h in s_short.items())
		ot_cost += sum(h * srate(model.machines[m].mm_skill) * settings.ot_mult for m, h in m_short.items()
					   if model.machines.get(m) and model.machines[m].mm_skill)
		ot_workers = sum(math.ceil(h / (ot * window_days)) for h in s_short.values()) if ot else 0
		add_scenario("B", _("{0} approved overtime hours per day on all machines and workers.").format(ot),
					 Scenario("B – Overtime", overtime_hours=ot), ot_cost, ot_workers,
					 extra_hours=sum(m_short.values()) + sum(s_short.values()))

		used_skills = set(skill_req)
		crew_skills = set(s_short) | {model.machines[m].mm_skill for m in m_short
									  if model.machines.get(m) and model.machines[m].mm_skill}
		crew = sum(model.worker_count.get(s, 0) for s in (crew_skills or used_skills))
		shift_cost = sum(h * mrate(m) for m, h in m_short.items()) + sum(
			h * srate(s) * (1 + settings.shift_premium) for s, h in s_short.items())
		shift_cost += sum(h * srate(model.machines[m].mm_skill) * (1 + settings.shift_premium)
						  for m, h in m_short.items() if model.machines.get(m) and model.machines[m].mm_skill)
		add_scenario("C", _("One additional {0}-hour shift with its own crew ({1} workers: {2}).").format(
			settings.shift_hours, crew, ", ".join(sorted(crew_skills or used_skills))), Scenario("C – Additional Shift", extra_shifts=1), shift_cost, crew,
			extra_hours=sum(m_short.values()) + sum(s_short.values()))

		temp = {s: settings.temp_workers for s in (s_short or used_skills)}
		temp_cost = sum(h * srate(s) for s, h in s_short.items())
		add_scenario("T", _("Temporary manpower: {0} extra worker(s) for {1}.").format(
			settings.temp_workers, ", ".join(temp) or "-"), Scenario("Temporary Manpower", extra_workers=temp),
			temp_cost, sum(temp.values()), extra_hours=sum(s_short.values()))

		machines_to_add = {m: settings.rental_units for m in (m_short or ([bottleneck.name] if bottleneck and bottleneck.kind == "Machine" else []))}
		if not machines_to_add:
			machines_to_add = {m: settings.rental_units for m in mach_req}
		rent_cost = sum(h * (flt(model.machines[m].mm_rental_cost_per_hour) or mrate(m) * 1.5) for m, h in m_short.items() if m in model.machines)
		op_workers = {model.machines[m].mm_skill: settings.rental_units for m in machines_to_add
					  if model.machines.get(m) and model.machines[m].mm_skill}
		rent_cost += sum(h * srate(model.machines[m].mm_skill) for m, h in m_short.items()
						 if model.machines.get(m) and model.machines[m].mm_skill)
		add_scenario("D", _("Additional / rented machine units: {0} (with operators).").format(
			", ".join(f"{m} +{n}" for m, n in machines_to_add.items())),
			Scenario("D – Additional Machinery", extra_machine_units=machines_to_add, extra_workers=op_workers),
			rent_cost, sum(op_workers.values()), sum(machines_to_add.values()), extra_hours=sum(m_short.values()))

		outsource_stages = set()
		for kind, name, _h, row in shortages:
			if row.production_stage and frappe.db.get_value("Operation", row.production_stage, "mm_outsourcing_allowed"):
				outsource_stages.add(row.production_stage)
		out_cost = 0
		for st in spec.stages:
			if st.stage in outsource_stages:
				rate = flt(frappe.db.get_value("Operation", st.stage, "mm_outsourcing_cost_per_hour"))
				out_cost += st.mh * rate - st.mh * mrate(st.machine) - st.lh * srate(st.skill)
		add_scenario("E", _("Outsource: {0}.").format(", ".join(outsource_stages) or _("no stage allowed for outsourcing")),
					 Scenario("E – Outsourcing", outsourced_stages=outsource_stages), max(out_cost, 0))

		combo = Scenario("All Measures Combined", overtime_hours=ot, extra_shifts=1, extra_workers=temp,
						 extra_machine_units=machines_to_add, outsourced_stages=outsource_stages)
		add_scenario("F", _("Overtime + additional shift + temporary manpower + extra machines + outsourcing."), combo,
					 ot_cost + shift_cost + temp_cost + rent_cost + max(out_cost, 0))

		self.set("scenarios", [])
		for s in scenarios:
			self.append("scenarios", {k: s[k] for k in ("scenario", "description", "completion_date", "feasible",
														 "additional_hours", "additional_workers",
														 "additional_machines", "additional_cost", "profit_impact")})

		# ---- rating & answers (FRD 34 & 41)
		by = {s.key: s for s in scenarios}
		self.expected_completion_date = res.completion
		dates = [s.completion_date for s in scenarios if s.completion_date]
		self.revised_delivery_date = min(dates) if dates else None
		self.material_ok = 1 if material_ok else 0
		self.machine_ok = 0 if m_short else 1
		self.labour_ok = 0 if s_short else 1
		self.delivery_ok = 1 if res.on_time else 0
		self.bottleneck = (f"{bottleneck.label} ({bottleneck.kind}, short {flt(bottleneck.hours, 1)} hrs)"
						   if bottleneck else "")

		ladder = [
			("A", "GREEN", _("Feasible – Current Capacity Available")),
			("B", "YELLOW", _("Feasible – Overtime Required")),
			("C", "YELLOW", _("Feasible – Additional Shift Required")),
			("T", "ORANGE", _("Feasible – Temporary Manpower Required")),
			("D", "RED", _("Feasible – Additional Machinery Required")),
			("E", "RED", _("Feasible – Outsourcing Required")),
		]
		chosen = None
		for key, rating, text in ladder:
			s = by.get(key)
			if s and s.feasible:
				if key in ("B", "C") and by["B"].feasible and by["C"].feasible:
					s = min((by["B"], by["C"]), key=lambda x: x.additional_cost)
					key, text = s.key, dict((k, t) for k, _r, t in ladder)[s.key]
				chosen = (key, rating, text, s)
				break
		if chosen:
			key, rating, text, s = chosen
			self.result_rating, self.result = rating, text
			if key == "A":
				self.recommended_action = _("Accept. Current resources complete the project on {0}.").format(
					frappe.format(s.completion_date, "Date"))
			else:
				self.recommended_action = _("{0}: {1} Estimated additional cost {2}; completion {3}.").format(
					s.scenario, s.description, frappe.format(s.additional_cost, "Currency"),
					frappe.format(s.completion_date, "Date"))
		else:
			self.result_rating, self.result = "RED", _("Not Feasible – Delivery Date Cannot Be Met")
			best = min((s for s in scenarios if s.completion_date), key=lambda s: s.completion_date, default=None)
			reason = _("Bottleneck: {0}.").format(self.bottleneck) if self.bottleneck else ""
			if not material_ok:
				reason += " " + _("Material is also short.")
			self.recommended_action = (reason + " " + (
				_("Earliest achievable completion is {0} with {1}; negotiate the delivery date or phase the delivery.").format(
					frappe.format(best.completion_date, "Date"), best.scenario) if best else
				_("Not achievable within the planning horizon."))).strip()
		if not material_ok and chosen:
			self.recommended_action += " " + _("Raise purchase / transfer for the short material.")
		self.management_approval_required = 0 if self.result_rating == "GREEN" and material_ok else 1
		self.save()
		return self.as_dict()

	def _idx_range(self, model, start, due):
		a, b = model.window(start, due)
		return a, b + 1

	def reserved_material(self, base):
		out = {}
		for d in base:
			for m in d.required_items:
				out[m.item_code] = out.get(m.item_code, 0) + max(flt(m.required_qty) - flt(m.transferred_qty), 0)
		return out

	def internal_cost(self, spec, model):
		cost = 0
		for st in spec.stages:
			m = model.machines.get(st.machine) or {}
			s = model.skills.get(st.skill) or {}
			cost += st.mh * flt(m.get("machine_cost"))
			cost += st.lh * flt(s.get("cost_per_hour"))
		for mat in self.candidate()[1]:
			cost += flt(mat.required_qty) * flt(frappe.db.get_value("Item", mat.item_code, "valuation_rate"))
		return flt(cost, 2)

	# ------------------------------------------------------------------ decision
	@frappe.whitelist()
	def record_decision(self, decision, scenario=None, remarks=None):
		frappe.only_for(("System Manager", "Manufacturing Manager"))
		if not self.result_rating:
			frappe.throw(_("Run the feasibility check first"))
		self.decision = decision
		self.selected_scenario = scenario
		self.decision_remarks = remarks
		self.decision_by = frappe.session.user
		self.decision_on = now_datetime()
		if decision == "Accepted":
			self.created_production_order = self.confirm_production()
		self.save()
		return self.created_production_order

	def confirm_production(self):
		"""Accepted: the project becomes a confirmed (category A) vanilla Work Order."""
		frappe.flags.mm_no_replan = True
		try:
			if self.production_order:
				wo = frappe.get_doc("Work Order", self.production_order)
				wo.mm_capacity_category = "A - Confirmed"
				wo.mm_priority = self.priority or wo.mm_priority
				wo.mm_allow_capacity_override = 1 if self.result_rating != "GREEN" else wo.mm_allow_capacity_override
				if wo.docstatus == 1:
					wo.flags.ignore_validate_update_after_submit = True
				wo.save()
			else:
				s = frappe.get_cached_doc("Marble Manufacturing Settings")
				wo = frappe.new_doc("Work Order")
				wo.update({
					"production_item": self.item_code, "bom_no": self.bom_no, "qty": self.qty,
					"company": self.company or s.company, "planned_start_date": f"{self.planned_start_date} 08:00:00",
					"expected_delivery_date": self.required_delivery_date, "mm_priority": self.priority,
					"mm_capacity_category": "A - Confirmed", "mm_wastage_percent": self.wastage_percent,
					"mm_project_site": self.project_name, "use_multi_level_bom": cint(self.use_multi_level_bom),
					"mm_allow_capacity_override": 1 if self.result_rating != "GREEN" else 0,
				})
				wo.set_work_order_operations()
				wo.insert()
		finally:
			frappe.flags.mm_no_replan = False
		from marble_manufacturing.planning import enqueue_replan

		enqueue_replan()
		return wo.name
