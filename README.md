# Marble Manufacturing

Stone factory production and finite-capacity planning (FRD "Stone Factory Production Process Flow V1.0"),
built **on top of vanilla ERPNext Manufacturing**. Standard doctypes hold the data; this app adds custom fields,
hooks, a planning engine, a feasibility check, a dashboard and reports.

## FRD → ERPNext mapping

| FRD concept | ERPNext (vanilla) | Added by this app |
|---|---|---|
| Production stages (11) | Operation | sequence, stage group, default skill, outsourcing cost/lead |
| Machinery (Appendix A) | Workstation, Workstation Type, Workstation Operating Component | capacity/shift, unit, efficiency, operator skill, rental cost |
| Skill categories / workers | Designation / Employee | production-skill flag, labour & overtime rates |
| Routing, std. times, raw material | Routing + BOM (with operations) | — |
| Multi-level BOM | BOM items with their own BOM; Work Order "Use Multi-Level BOM"; Production Plan sub-assembly Work Orders | parent link on Work Order, planner schedules sub-assemblies first, feasibility explodes the tree, "Create Sub-Assembly Work Orders" button |
| Production Order | Work Order (from Sales Order) | Stone Planning tab: category A/B/C, priority, wastage %, specs, drawings, cutting list, finite-capacity dates, risk, cost split, QC status |
| Wastage % | Work Order Item required qty | required qty = BOM qty × (1 + wastage %) |
| Production planning (multi-level) | vanilla Production Plan | Sales Order → PP → FG + sub-assembly Work Orders + Material Request; sub-assembly qty and raw material for purchase grossed up by the PP's Wastage % on every level |
| Actual wastage (Stock Entry) | Manufacture entry rows | per consumed row: BOM qty for the qty produced, wastage qty / % / value; header totals + scrap recovered |
| Actual wastage (Work Order) | Work Order Item + Stone Planning tab | actual vs planned wastage qty & value, variance; Wastage Analysis report |
| Scrap / offcuts | vanilla BOM Secondary Items (Scrap) | received by the Manufacture entry into the Scrap / Offcuts warehouse (settings) and credited to the cost |
| Material issue / transfer | Material Transfer for Manufacture, Material Request | availability dialog + shortage Material Request |
| Stage execution, manpower | Job Card + time logs | overtime flag; job cards blocked on machines that are down |
| Breakdown / maintenance | Downtime Entry | type (breakdown / planned maintenance), units affected; drives workstation status |
| Costing | Manufacture entry operating-cost components | raw material / machinery / manpower / overtime premium on the Work Order |
| Batch, FG inventory | Batch from Work Order, Manufacture entry | — |
| QC | Quality Inspection (auto draft on Manufacture) | Accept → Approved, Reject → alert for corrective Job Card |

## Custom parts
- `planning.py` – day-bucket finite-capacity engine (machines, skills, maintenance, downtime, holidays, overlap); writes planned dates back to Work Order Operations and Job Cards; release gate on Work Order submit; daily + event-driven replanning; delivery-risk notifications.
- Capacity Feasibility Check – requirement vs capacity, bottleneck, scenarios (overtime, extra shift, temp manpower, extra machine, outsourcing, combined), GREEN/YELLOW/ORANGE/RED, Accept → Work Order.
- Capacity Dashboard & Gantt page, reports: Machine Utilization, Production Cost Analysis, Wastage Analysis, Labour Productivity, Production Load Register (plus vanilla Job Card Summary, Downtime Analysis, etc. in the workspace).

Demo data: Marble Manufacturing Settings → Load Demo Data.
