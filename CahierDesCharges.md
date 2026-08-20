<!-- Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier -->
<!-- Development period: 1 July 2026 - 21 August 2026 -->

## Maintenance Intervention Tracking & KPI Platform

# 

### Digitalization of the maintenance intervention logging and KPI reporting process

**Software Requirements Specification**
Version 1.3

---

## Table of Contents

| Section | Page |
| --- | --- |
| 1. Project Context & Background | 3 |
| 2. Objectives | 3 |
| 3. Scope | 3 |
| 4. Stakeholders & Responsibilities | 4 |
| 5. System Actors & Roles | 4 |
| 6. Functional Requirements | 5 |
| 7. KPI Specifications | 5 |
| 8. Data Model | 6 |
| 9. Non-Functional Requirements | 7 |
| 10. Technology Stack | 7 |
| 11. Hosting & Deployment | 8 |
| 12. Development Roadmap | 9 |
| 13. Development Roadmap | 10 |

---

## 1. Project Context & Background

The maintenance department currently records every machine breakdown (intervention) manually and stores the data in Excel workbooks, with some processing handled through VBA macros. Each week, KPI tables such as availability, MTTR and MTBF are rebuilt by hand from these sheets.

This approach has reached its limits. It is slow, error-prone, and difficult to query or consolidate. The current files contain inconsistent equipment and project names, mixed date formats, blank and corrupted rows, and duplicated aggregation sheets that must be recomputed manually on every reporting cycle.

The objective of this project is to replace that manual process with a centralized, multi-user web platform in which technicians log interventions through a simple interface, and all maintenance KPIs are computed automatically and presented on live dashboards for supervisors.

---

## 2. Objectives

- Provide a single, centralized web application to record all maintenance interventions.
- Replace free-text Excel entry with structured input based on a controlled equipment catalogue, eliminating naming inconsistencies and invalid data.
- Automatically compute maintenance KPIs (availability, MTTR, MTBF, downtime rate) from the recorded data, removing all manual weekly recalculation.
- Enforce role-based access so that each user only performs the actions relevant to their responsibility.
- Give supervisors real-time dashboards, filtering, trend analysis and export capability.
- Preserve full historical data with reliable storage and backups, on infrastructure controlled by the company.

---

## 3. Scope

### 3.1 In Scope (Current Phase)

- User authentication and role-based access control (Technician, Administrator).
- Management of the equipment catalogue: projects, production lines and equipment.
- Recording, editing and consultation of maintenance interventions, either live (chronometer) or by **manual entry** of a completed intervention, including shift hand-over of an in-progress repair between technicians and a log of the spare parts consumed.
- Automatic computation of availability, MTTR, MTBF and downtime rate per equipment, line and project.
- Administrator dashboards with filtering by week, project and equipment, Pareto, failure-type and spare-parts analysis (including spare-parts consumption per machine with drill-down), weekly trend charts, plus data export.
- Import of the existing Excel data (equipment list and intervention history, with the spare-parts columns) as initial data, plus a dated trace of every import/export and access to the automatic database backups.
- User self-service profiles (personal statistics, contact details, avatar) and an administrator-managed catalogue of standard failure types.
- Machine identity in the equipment catalogue (serial number, manufacturer, model, notes) and in-place renaming of projects, lines and equipment.

### 3.2 Out of Scope (Future Phases)

- Spare-parts **stock management** and intervention cost tracking (deferred to a later phase). The current phase only *logs* which parts were consumed per intervention — quantities on hand, reorder levels and costs are not tracked. The parts log is designed to later link to a real stock system.
- Automatic runtime capture from machine sensors / PLC integration (real availability instead of planned availability).
- Integration with external ERP / MES systems.
- Mobile native application (the web application is expected to be responsive, but no dedicated mobile app is planned).

---

## 4. Stakeholders & Responsibilities

The table below lists every party involved in the project and their responsibilities. It covers both the project stakeholders (who deliver and govern the system) and the end users (who operate it).

| Stakeholder Type | Responsibilities |
| --- | --- |
| **Maintenance Manager**  | **Validate the cahier des charges and formally sign off on each phase** |
| **Developer (Intern)** (Delivery) | Analyses the existing process and data; designs the data model and architecture; develops, tests and documents the application; supports deployment. Uses anonymized data during development. |
| **IT / Security Department** (Governance) | Decides where the application and database are hosted; provides the infrastructure; enforces security and data-protection policy; sets up automated backups; grants network access. |
| **Maintenance Technicians** (End user) | Record each intervention accurately and promptly (equipment, times, problem, action); consult and correct their own entries before validation. |
| **Administrator / Maintenance Supervisor** (End user) | Maintains the equipment catalogue, failure-type catalogue and user accounts; sets KPI targets; monitors dashboards; validates data; imports historical data; exports reports for management. |

---

## 5. System Actors & Roles

The application exposes two operational roles. Access is separated so that reference data (the catalogue) can only be modified by the Administrator, while day-to-day logging is performed by Technicians.

| Capability | Technician | Administrator |
| --- | --- | --- |
| Log an intervention (live chronometer) | Yes | Yes |
| Manual entry of a completed intervention | Yes | Yes |
| Hand over / take over an in-progress intervention | Yes | Yes |
| Log spare parts consumed | Yes | Yes |
| Edit / consult own interventions | Yes | Yes (all interventions) |
| Manage own profile (name, phone, password, photo) | Yes | Yes |
| Manage projects / lines / equipment | No | Yes |
| Manage failure-type catalogue | No | Yes |
| Manage user accounts & roles | No | Yes |
| Set KPI targets | No | Yes |
| View KPI dashboards | Personal MTTR & downtime (own interventions only) | Full |
| Import historical data / view data trace & backups | No | Yes |
| Export reports | No | Yes |

---

## 6. Functional Requirements

### 6.1 Authentication & Access (all users)

- Each user authenticates with individual credentials,
- Access to features and data is determined by the user's role.
- Passwords are stored in hashed form; sessions are long-lived (a full shift) so a technician is not logged out mid-shift.
- **Administrator** can activate or deactivate any user(employee) account at any time.
- Every user has a personal **profile**: they can update their display name, phone number and password, and upload or remove an avatar photo. The profile also shows their own personal statistics (total interventions, personal MTTR, total downtime, recent activity).

### 6.2 Technician Functions

- **Step 1 — Line:** The technician types the production line name in a search field (type-to-filter) and selects it, instead of scrolling through a long dropdown.
- **Step 2 — Equipment:** The equipment dropdown is automatically filtered to show only the machines belonging to the selected line, providing a short and relevant list. Because equipment is always scoped to its line, identical machine names on different lines are never confused.
- **Step 3 — Stop Time:** The technician enters the time the machine broke down using a simple AM/PM time picker. The date is automatically captured by the system based on the current day; the technician never enters the date manually.
- **Step 4 — Start Repair (Chronometer):** The technician presses the **"Start Repair"** button. This action:
    - Instantly saves the current timestamp to the database.
    - Starts a visible chronometer on the screen.
    - Marks the intervention as **"In Progress"** in the system.
- **Step 5 — Hand Over (shift change):** If the technician's shift ends before the repair is complete, they press **"Hand over"**. This closes their work stretch, leaves the intervention open but unassigned, and makes it appear in the **"waiting to be taken over"** notification (a bell with a count) visible to every technician. Another technician presses **"Take over"** to resume the same intervention — the timer restarts fresh for them. The machine is never marked repaired in between; it is one continuous breakdown handled by several people.
- **Step 6 — End Repair (Finish):** When the repair is complete, the technician on it presses the **"Finish"** button. To prevent accidental clicks, a confirmation dialog appears: **"Are you sure you want to finish?"** with **"Confirm"** and **"Cancel"** options. This ensures the end time is never registered by mistake.
- **Spare Parts:** During the repair the technician can log the spare parts consumed (free-text part name + quantity), mirroring the workbook's *PIECES DE RECHANGE / QTY* columns. This is a consumption log, **not** stock management.
- **Background Persistence:** The intervention workflow operates in the background. As soon as **"Start Repair"** is pressed, the timestamp is saved to the server. If the technician logs out, closes the browser, or switches applications, the in-progress intervention is preserved. Upon reconnection, the system detects the technician's open work stretch and automatically resumes the timer. The chronometer is **server-authoritative** — it displays the elapsed time since the saved start timestamp, so a reload, crash or dead battery can never skew it. The system enforces **at most one open repair per technician** at the database level.
- **Problem & Action:** The technician then describes the problem and the action taken using free text, and selects the failure category from a dropdown of administrator-defined standard failure types.
- **Automatic Computation:** *Durée d'arrêt* (downtime), *durée d'intervention* (repair time) and the *pause time* between technicians are computed automatically from the timestamps; they are never entered manually. Downtime is the whole breakdown (machine stop → final finish, counted as **one** failure for MTBF), repair time is the sum of every technician's hands-on work stretch (excluding the hand-over pause), and pause time is the total waiting gap between technicians. The per-technician contribution to each intervention is recorded.
- **Editing & Audit Trail:** Technicians can edit any time entry, spare-parts list or description if a mistake occurs. All modifications are fully audited: the system saves both the original data and the updated data (which field changed, who changed it and when), maintaining a complete history of changes for accountability.

### 6.2.1 Manual entry (bulk)

Alongside the live chronometer flow, a dedicated **Manual entry** screen (its own menu item, available to technicians and administrators) lets the operator record a **completed** intervention by hand — useful for logging past interventions or catching up on ones that were not entered live. On one form the operator selects the machine (project → line → equipment), the date, the stop time, **one or several technicians** with their individual work windows (start → end), the failure type, the problem/action text and the spare parts consumed. From these inputs the system derives the same values as a live intervention (downtime, repair time as the sum of each technician's window, pause time between them, and per-technician contribution — one breakdown, one failure for MTBF), and shows a live preview before saving. After saving, the form keeps the machine and date so several interventions can be entered back-to-back.

### 6.3 Administrator Functions

- Catalogue management: add, **rename**, edit and deactivate projects, production lines and equipment. Equipment carries its shift configuration (number of shifts and shift length) and its **machine identity**: a globally-unique serial number, manufacturer, model and free-text notes. Renaming is done in place and, because interventions reference equipment by identifier, the change propagates to all history automatically.
- Failure-type management: maintain the catalogue of standard failure categories; renaming a type cascades to the interventions that already use it, so KPI grouping stays consistent; types already used are deactivated rather than deleted.
- User management: create user accounts, assign roles, and activate/deactivate accounts.
- Targets: define KPI target values (e.g. downtime rate target, MTTR target) at four scope levels — global, project, line or equipment — with the most specific target taking precedence.
- Dashboards: view all KPIs with filtering by calendar week (or a custom date range), project, line and equipment, and compare each result against its target. Additional analysis views include a **Pareto** of the machines causing the most downtime, a **failure-type breakdown**, a **spare-parts usage** analysis (which parts are consumed most, by quantity and by number of interventions), a **spare-parts-by-machine** analysis (which machines consume the most spare parts — aggregated to the machine level so it stays readable even with thousands of distinct parts, with click-to-drill into a single machine's parts), and a **weekly trend** over a selectable number of past weeks.
- Data management: import the existing Excel workbook (equipment catalogue + intervention history) or an equipment CSV; consult a dated, categorized **trace** of every import/export; and list, download or delete the automatic database backups. A guarded full data-reset is available for re-initialization.
- Export: export intervention data and KPI reports (Excel ).

### 6.4 Automatic System Functions

- Compute availability, MTTR, MTBF and downtime rate on demand from the recorded interventions and the equipment configuration.
- Aggregate KPIs at three levels: per equipment, per line and per project.
- Maintain a pre-computed weekly KPI view, refreshed automatically on a timer and after each import, to serve the trend charts quickly while raw interventions remain the source of truth.
- Highlight results that fall outside their target (visual red / green indication).
- Enforce data integrity: no orphan records, no free-text equipment names, consistent dates.

---

## 7. KPI Specifications

The following KPIs are the ones already used by the maintenance team. Their formulas were reverse-engineered from the existing workbook and verified against the team's own figures. The platform must compute them automatically.

| KPI | Formula | Meaning |
| --- | --- | --- |
| **Operating time** (Temps de fonctionnement) | N_shift × H_shift | Planned production hours for a machine. H_shift is configurable (e.g. 8 h or 7.67 h…) and must not be hardcoded. |
| **MTTR** | Σ repair time ÷ number of interventions | Average hands-on repair duration. Lower is better. |
| **MTBF** | Operating time ÷ number of failures | Average running time between two breakdowns. Higher is better. |
| **Availability (%)** (Disponibilité) | MTBF ÷ (MTBF + MTTR) | Share of in-service time during which the machine is actually working. The headline health indicator. |
| **Downtime rate** (DT rate) | Σ downtime ÷ operating time | Fraction of planned production time lost to breakdowns. Compared against a target (e.g. 6%). |

**Note on operating time.** Operating time is based on the planned number of shifts, not on measured machine runtime. The resulting availability is therefore "availability during planned production", an approximation. Measuring true runtime would require machine sensors, which are outside the scope of this project. This assumption should be stated clearly to management.

**Note on repair time with shift hand-over.** When a breakdown spans a shift change and is handled by more than one technician, the repair time (Σ repair time) used in MTTR is the sum of each technician's hands-on work stretches, **excluding** the pause between them. The breakdown still counts as a **single** failure for MTBF (the machine was down once, continuously). The pause between technicians is reported separately and does not inflate repair time.

---

## 8. Data Model

The data is organized as a hierarchy. A project contains production lines, a line contains equipment, and each intervention is recorded against a specific piece of equipment.

**Project → Line → Equipment → Intervention**

### Entity Main Attributes

| Entity | Main attributes |
| --- | --- |
| **User** | id, full name, matricule (badge number), email, phone, password hash, role (Technician / Administrator), active/inactive, avatar photo |
| **Project** | id, name (e.g. HSCA, SRS, MOLDING, ANTAYA) |
| **Line** | id, name, project (FK) |
| **Equipment** | id, name, line (FK), number of shifts, shift length, active/inactive, serial number (unique), manufacturer, model, notes |
| **Intervention** | id, equipment (FK), opening technician (FK), active technician (FK, null while waiting for take-over), calendar week, date, stop time, start time, end time, problem description, action taken, failure type |
| **Intervention Segment** | id, intervention (FK), technician (FK), started at, ended at — one technician's continuous hands-on work stretch |
| **Intervention Part** | id, intervention (FK), part name, quantity — a spare part consumed (usage log, not stock) |
| **Failure Type** | id, name, active/inactive |
| **KPI Target** | id, scope (global / project / line / equipment), availability / MTTR / MTBF / downtime-rate targets |
| **Intervention Audit** | id, intervention (FK), changed by (FK), changed at, field changed, old value, new value |
| **Data Operation** | id, action (import / export), category, filename, summary, user (FK), timestamp |

### Computed Fields

Downtime (end − stop), repair time (Σ work segments) and pause time (gaps between segments) are derived from the timestamps and are not stored as editable values. Because interventions reference equipment by identifier rather than by typed name, renaming a machine updates its history everywhere automatically. Interventions store the failure category as a name; renaming a failure type cascades to the interventions that use it. Interventions imported from the historical Excel have no segments, so their repair time falls back to (end − start); this keeps historical KPIs valid.

---

## 9. Non-Functional Requirements

### 9.1 Security

- **Application level** (built into the platform): user passwords are stored hashed with a strong algorithm, and role-based access is enforced on every request so each user only reaches what their role allows.
- **Hosting environment** (handled at deployment): secure access (HTTPS) and keeping the database off the public internet are configured at the level of the environment where the application is deployed, using the means available there. These are set up during deployment rather than coded into the application itself.

### 9.2 Data Privacy & Confidentiality

- Equipment and project data relate to OEM customer programs and are treated as confidential company data.
- Technician names constitute personal data and must be handled under the applicable data-protection rules; data-residency requirements are to be confirmed with IT.
- Real production data is only used once the hosting location is approved; anonymized data is used during development.

### 9.3 Performance

- At the expected volume (in the order of ten to fifteen thousand interventions per year), dashboards and queries respond in under one second.
- Heavy weekly aggregation is served by a pre-computed (materialized) weekly KPI view, refreshed on a timer and after each import, without changing the data model.

### 9.4 Reliability & Maintainability

- Automated, regular database backups (loss of maintenance history is unacceptable); the administrator can list, download and delete them from within the application.
- Data integrity guaranteed by foreign-key constraints and controlled input.
- Schema changes managed through versioned database migrations.

### 9.5 Portability & Usability

- The application is fully containerized so that it runs identically on a local machine, an on-premise server or a company cloud tenant, with no code change.
- Intervention logging is optimized for speed: minimal fields, dropdowns, and automatic computation.

---

## 10. Technology Stack

The stack below is chosen for its fit to relational data, developer productivity, and portability. It deliberately avoids big-data or NoSQL tooling, which the data volume and structure do not justify.

| Layer | Technology | Rationale |
| --- | --- | --- |
| Backend / API | FastAPI (Python) | High-performance, automatic API documentation, strong typing. |
| ORM & migrations | SQLAlchemy + Alembic | Robust object mapping and versioned schema evolution. |
| Database | PostgreSQL | Reliable relational database, ideal for this highly relational data. |
| Authentication | JWT + role-based access control | Stateless authentication with clear separation of roles. |
| Frontend | React + TypeScript | Modern, maintainable, type-safe user interface. |
| Charts / dashboards | Recharts | Lightweight charting for KPI visualization. |
| Excel import / export | openpyxl | Read the site's KPI workbook and generate report / interventions files. |
| Containerization | Docker + Docker Compose | Identical, portable deployment across environments. |
| Reverse proxy (deploy) | Nginx | TLS termination and serving of the frontend. |

---

## 11. Hosting & Deployment

The application is built to be deployment-agnostic (containerized), so it can run on whichever environment the company makes available. The developer builds, configures and deploys the application; the target environment — an internal server or a company cloud account — and its access are provided by the company, because the data is confidential and must run on company-controlled infrastructure. The recommended options are compared below.

| Option | Privacy | Notes |
| --- | --- | --- |
| **On-premise** (company server, not internet-facing) | Highest | Recommended for an internal factory tool; data never leaves the plant network. Preferred option. |
| **Company cloud tenant** (private, e.g. Azure / AWS / GCP) | High | Acceptable if the company already uses cloud; deployed in the company's own account under its security governance. |
| **Personal cloud account** | Low | Not permitted for real data. Usable only for demonstrations with anonymized / fake data. |

**Development approach:** during development the full stack runs locally via Docker Compose with anonymized data. Real data is loaded once the production environment is set up and approved by the company.

---

## 

---

##
