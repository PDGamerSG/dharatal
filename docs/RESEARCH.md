# Research notes: NHAI Innovation Hackathon 8.0

Research done on 9 December 2026. Each claim has its source. Where a source did not support a claim, this note says so.

## 1. The problem statement

Source: NHAI public notice for Hackathon 8.0 and the [hackathon portal](https://hackathon.nhai.org/Hackathon/).

- **Objective.** AI-enabled solutions that automate the checks in the review and validation of Detailed Project Reports (DPRs) for National Highway projects, to improve the efficiency, consistency and traceability of DPR appraisal.
- **Why.** A DPR runs to several thousand pages. Review is manual and sample-based. Its quality depends on the officer. Compliance with IRC codes, MoRTH specifications and circulars is checked by hand. Quantities and costs are checked on a sample, so errors and duplicated items surface at execution.
- **Areas invited.** (i) information extraction, (ii) technical validation against IRC and MoRTH requirements, (iii) technical schedule validation against reports and drawings, (iv) completeness and consistency checks, (v) generation of review observations.
- **What the notice asks a solution to be.** Reliable, explainable and of practical use. It says the focus is on validation results "rather than on a general-purpose document chatbot alone". A solution should:
  - link each observation to its evidence: document, chapter, page, table or drawing, the value extracted, the clause relied upon, and a suggested compliance action;
  - classify observations as Critical, Major, Minor or Advisory;
  - confine generated content to what the sources support;
  - assist the experts and committees, with every machine finding marked for review by the officer.
- **Deliverables.** Concept note; working prototype for technical schedule validation and cross-document consistency checking; sample outputs with references; technical documentation with accuracy assessment and limitations; source code.
- **Marks.** Innovation 30, feasibility 30, scalability and sustainability 20, presentation and documentation 20.
- **Dates.** Final submission 14 December 2026, 11:00 (extended; several public repositories still show the earlier date of 7 December).
- **Data rule.** The sample DPR is for the hackathon only and must not be shared or published. This repository therefore contains no sample material.

The sample package is the DPR for NH-753B, Sagbara to Netrang. It holds five archives: technical schedules, reports, typical cross sections, plan and profile with alignment data, and appraisal committee papers.

## 2. Past NHAI hackathons

NHAI publishes results as a ranked list of names and marks. The results do not describe the winning solutions, and no winner's source code was found. The search did not find a GitHub repository confirmed as a winning entry.

| Edition | Problem | Entries | First place | Source |
|---|---|---|---|---|
| 2025 | Real-time visualisation of Network Survey Vehicle reports | 42 | An entrant from Cube Highways (97 marks); second place KPMG with Dronamaps | [Results PDF](https://nhai.gov.in/nhai/sites/default/files/mix_file/Results_Real_time_Visualization_of_NSV_report.pdf) |
| 2025 (second) | Better maintenance of toilet blocks on National Highways | 138 | Team LOOMITRA (75 marks) | [Results PDF](https://nhai.gov.in/nhai/sites/default/files/mix_file/NHAI_2nd_Hackathon_2025_Result.pdf) |
| 4.0 (2026) | Street lighting monitoring | 137 | Individual entrant (79 marks) | [Results PDF](https://nhai.gov.in/nhai/sites/default/files/mix_file/NHAI_Hackathon_4-Results.pdf) |

What can be said from this, as inference and not as fact:

- The top places in the most technical edition went to people from a highway operator and from a consulting and mapping team. Entries that show knowledge of how highways are run appear to score well.
- Marks at the top are close (79, 78, 76 in edition 4.0). Documentation and presentation carry 20 marks, so they can decide the rank.
- The marking scheme rewards a working, deployable tool (feasibility 30) as much as a new idea (innovation 30).

## 3. What other teams are building for edition 8.0

Eight public repositories for this problem statement were read on 9 December 2026. This is not a ranking. None is known to be a winner; the result is not out.

| Repository | Approach as described in its README |
|---|---|
| [physicsisawesome7/NHAI-Dpr-Validation](https://github.com/physicsisawesome7/NHAI-Dpr-Validation) | Eight deterministic check suites, a standards knowledge base in a vector store, a language model whose quotes are verified, an officer workflow with revision comparison |
| [Aravkataria/DRISHTI](https://github.com/Aravkataria/DRISHTI) | Offline engine in Rust, local OCR and a local language model behind a citation verifier |
| [Zeeshan3h3/Nhai-reports](https://github.com/Zeeshan3h3/Nhai-reports) | Table reader, project graph linked by chainage, rule library, language model for a second opinion |
| [psywarrior1998/dpr-sentinel](https://github.com/psywarrior1998/dpr-sentinel) | 39 YAML rules including engineering formulas, PDF evidence viewer, chainage strip |
| [Monishwaran45/NHAI](https://github.com/Monishwaran45/NHAI) | Deterministic reconciliation and a YAML rule engine, officer review with audit trail |
| [Batchuttan/NHAI-Hackathon](https://github.com/Batchuttan/NHAI-Hackathon) | Seven validation modules, retrieval over uploaded reference documents |
| [sahelsasmal705/NHAI-DPR-review-assistant-prototype](https://github.com/sahelsasmal705/NHAI-DPR-review-assistant-prototype) | Rule groups for Schedules A and B, cross-document counts, geometry from the curve workbook and KMZ |
| [Arya202004/dpr-saarthi](https://github.com/Arya202004/dpr-saarthi) | Schedule-anchored cross-validation, four-level approval workflow, Hindi and English |

### What they have in common

1. **Numbers are decided by code, not by a language model.** Every team keeps arithmetic, chainage and limit checks deterministic.
2. **Evidence on every finding.** Document, page, table and value.
3. **The language model is fenced.** It rewords or explains, and its output is rejected if it adds a number or a quote that is not in the source.
4. **Officer in the loop.** Accept, reject, remark, audit trail.
5. **Exports.** Excel register and a PDF or Word report.
6. **No sample data in the repository**, and a synthetic or seeded benchmark in its place.

These six points follow directly from the notice. They are the entry ticket, not a difference. A new entry that has only these will look like the others.

### What none of them does

Every one of these tools checks the DPR **against itself** and **against the codes**. None checks the DPR **against the ground**.

A DPR can be perfectly consistent and still be wrong. If the consultant missed a stream, then Schedule B, the drawings and the estimate all agree, and all are wrong together. No cross-document check can find that. The error surfaces during construction, as a change of scope.

The sample package includes the alignment as a KMZ file. With the alignment, a program can compute what the road actually crosses, and compare that with what the schedules provide.

## 4. The project chosen

**Dharatal** (धरातल, "ground level"): a DPR review engine that tests every claim three ways.

1. **Against the DPR itself.** Arithmetic, chainage continuity, and agreement between schedules, report, drawings and estimate.
2. **Against the codes.** A rule pack of IRC and MoRTH limits, where every rule cites its clause and says whether the limit has been verified.
3. **Against the ground.** The submitted alignment is laid over map data. Every river, stream, railway and classified road it crosses must have a structure or junction in the schedules.

The third axis is the difference. It also fits the notice, which invites GIS technology providers by name, and it fits the Authority's own direction (section 5).

The first two axes are built to the same standard as the other entries, because the deliverables require them.

See [PRODUCT_PLAN.md](PRODUCT_PLAN.md) for scope, users and roadmap.

## 5. NHAI's digital systems and partners

These are the systems a production version would connect to.

| System | Owner or developer | Relevance | Source |
|---|---|---|---|
| Data Lake 3.0 | NHAI, developed and maintained by Digital India Corporation under an MoU | The project lifecycle platform. DPR consultants, contractors, engineers, PIUs, ROs and headquarters have role-based logins. DPR consultant proposals go through it. | [Digital India Corporation](https://dic.gov.in/datalake-3-0/), [NHAI announcement](https://x.com/NHAI_Official/status/1729479914133586412), [MoRTH circular](https://morth.nic.in/sites/default/files/circulars_document/change%20in%20RFP.pdf) |
| Platforms integrated with Data Lake | Various | Infracon, RAMS, iRAD/eDAR, ATMS, Bhoomirashi, e-Procurement, Parivesh and PM GatiShakti | [Digital India Corporation](https://dic.gov.in/datalake-3-0/) |
| PM GatiShakti National Master Plan | Platform built by BISAG-N | About 1,800 data layers. Highway proposals are examined against other infrastructure. This is the authoritative replacement for the open map data used in this prototype. | [News report](https://www.thehawk.in/news/economy-and-business/pm-gatishakti-integrates-over-1800-data-layers-in-five-years) |
| Infracon | MoRTH (NIC-hosted) | Register of consultants and key personnel; hosts DPR consultancy documents | [infracon.nic.in](https://infracon.nic.in) |

Not confirmed by the sources found: a named "DPR cell", and any published figure for how much cost overrun is caused by DPR errors. This note does not claim either.

## 6. Why DPR quality matters to the Authority

- NHAI rates DPR consultants. It has published ratings for 56 consultants on a 100-point scale, meant to influence future awards. [Source](https://www.devdiscourse.com/article/science-environment/3775304-nhai-names-chaitanya-pentacle-lt-as-top-highway-dpr-consultants)
- A 2025 policy sets penalties for lapses: for consultant firms, fines up to Rs 40 lakh and debarment up to two years. [Source](https://indiainfrahub.com/featured/new-nhai-policy-zero-tolerance-towards-faulty-contractors-penalty-up-to-rs-10-crore-and-debarment-from-nhai-projects/)
- DPR consultancy contracts provide for penal action, including debarment, for major deficiencies that cause time and cost overrun.
- The DPR consultancy terms of reference set an eight-stage checklist; technical schedules are stage 5, and payment depends on the checklist. [Example contract](https://infracon.nic.in/WriteReadData/consultantprojectsDPR/179_File6337423523.pdf)
- A CAG audit of rural roads found roads completed without the bridges and cross-drainage structures they needed. [Source](https://cag.gov.in/webroot/uploads/download_audit_report/2022/PERFOR~1-0639c1c254c0c28.63790710.pdf) That audit is about rural roads, not National Highways. It is cited only to show that a missing cross-drainage structure is a known kind of failure.

## 7. Code values used in the starter rule pack

IRC codes are priced publications. The rule pack marks each limit as `cross_checked` (compared on 9 December 2026 with a publicly available copy or summary) or `to_verify`.

| Limit | Value | Status | Source |
|---|---|---|---|
| Minimum radius, plain and rolling | Desirable 400 m, absolute 250 m | cross_checked | [IRC:SP:84-2019, Table 2.6](https://law.resource.org/pub/in/bis/irc/irc.gov.in.sp.084.2019.pdf) |
| Minimum radius, mountainous and steep | Desirable 150 m, absolute 75 m | cross_checked | Same |
| Underpass clearances | VUP 5.5 m vertical, 20 m lateral; LVUP 4 m, 12 m; SVUP 4 m, 7 m | cross_checked | Same |
| Design speed, plain and rolling | Ruling 100 km/h, minimum 80 km/h | cross_checked | [IRC:SP:73-2018](https://law.resource.org/pub/in/bis/irc/irc.gov.in.sp.073.2018.pdf) and secondary summaries |
| Gradient, plain and rolling | Ruling 2.5%, limiting 3.3% | cross_checked | Secondary summary of IRC:SP:73-2018 |
| Superelevation | 7% maximum | cross_checked | Secondary summary of IRC:SP:73-2018 |
| Lane and carriageway width | 3.5 m lane, 7.0 m two-lane carriageway | cross_checked | Secondary summary of IRC:SP:73-2018 |
| Radius for a design speed | R = V² / 127 (e + f) | to_verify | IRC:73-1980 |
| Bridge and culvert classes | Culvert up to 6 m, minor bridge up to 60 m | to_verify | IRC:5-2015 |
| Pavement design period | 20 years | to_verify | IRC:37-2018 |

"Cross-checked" means the value matched a public copy or a secondary summary. It is not a certification. Before operational use, the Authority's domain expert must verify the pack against licensed copies.
