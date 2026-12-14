# Seeded-error benchmark

Produced by `dharatal benchmark`. Each run writes a clean synthetic DPR and a copy with known errors,
reviews both, and scores the result. See `engine/dharatal/synth` for the generator and the answer key.

## What this shows, and what it does not

- It shows that each check finds the error it is designed to find, and stays silent on a consistent package.
- It does not measure accuracy on a real DPR. Real documents vary in layout and wording.
  Accuracy on real documents must be measured from findings that an officer confirms or rejects.

## Result

| Measure | Value |
|---|---|
| Seeds | 7, 11, 23, 42 |
| Seeded errors | 256 |
| Detected | 256 |
| Recall | 100.0% |
| Detected with evidence in the document that holds the error | 256 |
| Observations raised on the clean packages (false alarms) | 0 |

| Seed | Files | Records | Items examined | Seeded | Detected | Observations | Review time (s) |
|---|---|---|---|---|---|---|---|
| 7 | 9 | 560 | 2095 | 64 | 64 | 78 | 0.99 |
| 11 | 9 | 554 | 2058 | 64 | 64 | 78 | 0.95 |
| 23 | 9 | 537 | 1954 | 64 | 64 | 77 | 0.98 |
| 42 | 9 | 545 | 2014 | 64 | 64 | 78 | 0.95 |

An error usually raises more than one observation. A bridge whose length is wrong in Schedule B is reported
by the span arithmetic check and again by the comparison with the Main Report and the estimate.
These further observations are true findings, counted above under Observations.

## Seeded errors, seed 7

| Id | Seeded error | Document | Expected check | Detected | Observation raised |
|---|---|---|---|---|---|
| S34 | Forest crossing omitted from the environmental assessment | main_report | GT-05 | Yes | No forest clearance reference for mapped forest from 2+100 to 2+500 |
| S35 | No wildlife clearance discussion for a sanctuary within 1 km | main_report | GT-06 | Yes | No wildlife clearance reference within 1 km of Synthetic wildlife sanctuary at 40+200 |
| S36 | Bridge across an irrigation tank omitted from every volume | all | GT-07 | Yes | No bridge or culvert for the water body crossing from 36+480 to 36+520 |
| S26 | Bridge at a river crossing left out of every document | all | GT-01 | Yes | No cross-drainage structure within 150 m of the river crossing at 51+308 (unnamed river) |
| S27 | Culvert at a stream crossing left out of every document | all | GT-01 | Yes | No cross-drainage structure within 100 m of the stream crossing at 10+181 (unnamed stream) |
| S28 | Junction with a classified road left out of every document | all | GT-03 | Yes | No junction or grade separator within 150 m of the crossing with SH65 at 14+373 |
| S22 | 75 m bridge listed as a minor bridge in every document | all | STR-04 | Yes | The minor bridge at 1+550 has a total length of 75 m. A bridge longer than 60 m is a major bridge. |
| S01 | Length of a cross-section stretch does not equal end minus start | schedule_b | AR-01 | Yes | Stated length 2,560 m does not match 14+210 to 16+620 (2,410 m) |
| S02 | 120 m gap between two cross-section stretches | schedule_b | AR-02 | Yes | 120 m gap between 35+900 and 36+020 |
| S03 | Sub-total of BOQ section D does not equal the sum of its items | cost_estimate | AR-03 | Yes | Printed total amount 5,01,97,16,225 differs from the sum of rows 4,81,84,12,225 |
| S04 | BOQ amount is not quantity x rate (item C.2) | cost_estimate | AR-04 | Yes | Amount 76,61,44,764 is not quantity × rate (69,64,95,240): Wet Mix Macadam (WMM), 250 mm thick |
| S05 | BOQ item repeated with the same rate (item I.3 as I.5) | cost_estimate | AR-05 | Yes | BOQ item appears twice with the same rate: Retro-reflective traffic signs |
| S06 | Bridge length does not equal spans x span length | schedule_b | AR-06 | Yes | Length 60 m at 11+560 does not match span arrangement 2 x 25.0 (50 m) |
| S07 | #REF! error cell in the abstract of cost | cost_estimate | AR-07 | Yes | 1 formula error cell in sheet 'Abstract' of Cost Estimate and BOQ.xlsx |
| S08 | Culvert chainage mistyped, out of sequence | main_report | AR-08, XD-02 | Yes | Pipe culvert at 11+700 is in Main Report but not in Schedule B |
| S09 | Project length differs between Schedule A and the other volumes | schedule_a | XD-01 | Yes | Project length is stated as 57.008 and 57.408 km |
| S10 | BC thickness is 50 mm in Schedule D and 40 mm elsewhere | schedule_d | XD-01 | Yes | Bituminous Concrete (BC) thickness is stated as 40 and 50 mm |
| S11 | Underpass missing from the Main Report list | main_report | XD-02 | Yes | Light vehicular underpass (LVUP) at 17+512 is in Schedule B but not in Main Report |
| S12 | Culvert in the estimate that is in no schedule | cost_estimate | XD-02 | Yes | Box culvert at 19+350 is in Cost Estimate / BOQ but not in Schedule B |
| S13 | Span arrangement of a major bridge differs in the estimate | cost_estimate | XD-03 | Yes | Major bridge at 32+168: Schedule B and Cost Estimate / BOQ disagree on span arrangement, total length |
| S14 | Underpass is an LVUP in Schedule B and an SVUP in the Main Report | main_report | XD-03 | Yes | Light vehicular underpass (LVUP) at 3+123: Schedule B and Main Report disagree on structure type |
| S15 | Summary count of pipe culverts is one more than the list | schedule_b | XD-04 | Yes | Pipe culvert: Schedule B states 32 but lists 31 |
| S16 | Executive summary states two more box culverts than Schedule B lists | main_report | XD-04 | Yes | Box culvert: Main Report states 5, Schedule B lists 3 |
| S17 | Cross-section lengths differ between the Main Report and Schedule B | main_report | XD-05 | Yes | Length of cross-section TCS-1 is 23,280 m in Main Report and 23,080 m in Schedule B |
| S18 | Curve radius of 180 m, below the absolute minimum | curve_report | GEO-01 | Yes | Radius 180 m at 9+250 is below the absolute minimum of 250 m for plain and rolling terrain, and no schedule lists this place as a deviation. |
| S19 | Superelevation of 8% | curve_report | GEO-05, GEO-13 | Yes | Superelevation 8% at 20+900 is above the maximum of 7%. |
| S20 | Gradient of 4.2% | curve_report | GEO-07 | Yes | Gradient 4.20% from 16+200 to 17+400 is steeper than the limiting gradient of 3.3%. |
| S21 | VUP vertical clearance of 5.0 m | schedule_b | STR-01 | Yes | Vertical clearance 5 m of the VUP at 5+293 is below 5.5 m. |
| S29 | Pavement design life of 15 years | main_report | PAR-03 | Yes | A pavement design life of 15 years is stated. National Highways are designed for 20 years. |
| S40 | Design traffic of 30 msa is below the 54 msa its own inputs give | main_report | TR-01 | Yes | Design traffic of 30 msa is below the 54 msa that the DPR's own traffic inputs give |
| S41 | Lane distribution factor of 0.5 used for a divided four-lane road | main_report | TR-02 | Yes | Lane distribution factor 0.5 is used; IRC:37 sets 0.75 for a divided 4-lane road (2 lanes each way) |
| S48 | Crest vertical curve of 60 m, too short for the stopping sight distance | curve_report | GEO-11 | Yes | Crest curve of 60 m at 17+400 is shorter than the 280 m needed to see 180 m ahead at 100 km/h |
| S58 | Granular sub-base of 125 mm in every volume | all | PV-02 | Yes | A granular sub-base (GSB) of 125 mm is stated. A single filter-cum-drainage layer shall be at least 150 mm thick. |
| S42 | Base-case EIRR of 15.2% stated; the cost and benefit stream gives 11.4% | main_report | EC-01 | Yes | Base-case EIRR of 15.2% is stated; the DPR's own cost and benefit stream gives 11.4% |
| S62 | Economic analysis extended to 30 operating years | main_report | EC-02, EC-01 | Yes | Economic analysis covers 30 operating years after construction |
| S63 | Economic cost factor of 1.00 applied to civil cost | main_report | EC-03, EC-01 | Yes | Economic cost factor is above 0.90 (rounded value 1.00) |
| S43 | Major bridge soffit 0.6 m above HFL; 1800 cumecs needs 1.2 m | main_report | HY-01 | Yes | Soffit of the major bridge at 32+168 is 600 mm above the HFL; IRC:5 requires 1,200 mm for a design discharge of 1,800 cumecs |
| S44 | New pipe culvert of 900 mm diameter | schedule_b | STR-07 | Yes | The new pipe culvert at 11+000 has pipes of 900 mm diameter. New pipe culverts need a diameter of at least 1,200 mm. |
| S45 | PCU total of one traffic count station overstated by 8% | main_report | TR-03 | Yes | Traffic count at TVC-1 (Ch. 8+400) totals 15,874 PCU per day; its vehicle counts give 14,698 PCU (8% more) |
| S46 | Design-year traffic above the six-lane warrant of the proposed four lanes | main_report | TR-04 | Yes | Design-year traffic of 65,024 PCU per day is above the 60,000 PCU per day at which a four-lane road is to be widened to six lanes |
| S49 | State Highway crossing provided as an at-grade junction | all | GT-08 | Yes | Crossing with SH205 at 47+037 is an at-grade junction; a VUP or VOP is required |
| S50 | Median opening 1.2 km from the previous one in open country | schedule_b | MO-01 | Yes | Median openings at 10+760 and 11+960 are 1,200 m apart; open country needs 2,000 m |
| S51 | SVUP beside a school left out of every document | all | GT-09 | Yes | No SVUP or foot over bridge within 200 m of Synthetic school (school) at 50+567 |
| S52 | A 100 m stretch at its own grade between two grade changes | curve_report | GEO-12 | Yes | Grade changes at 8+600 and 8+700 are 100 m apart; the manual needs 150 m |
| S53 | Village road junction 1.5 km from a major junction | all | JN-01 | Yes | Village road junction at 10+050 is 1,500 m from the junction at 8+550; the manual needs 3 km |
| S54 | Commercial traffic growth of 4% a year used for the design traffic | main_report | TR-05 | Yes | Commercial traffic growth of 4% a year is used; IRC:37 sets a minimum of 5% |
| S55 | Pavement designed on a subgrade CBR of 4% for more than 450 CVPD | main_report | TR-06 | Yes | Subgrade CBR of 4% is designed for; IRC:37 needs more than 5% for 2,650 CVPD |
| S60 | Traffic volume counts carried out for three days | main_report | TR-07 | Yes | Traffic count covers only 3 days of the seven days required |
| S61 | Base-year traffic of 32,000 PCU per day without six-lane provision for new bridges | main_report | STR-08 | Yes | No six-lane width shown for new bridges at 32,000 PCU per day |
| S23 | No Road Safety Audit in the submission | all | CP-01 | Yes | Road Safety Audit is not in the submission |
| S24 | Span arrangement left blank for two culverts | schedule_b | CP-03 | Yes | 2 rows with blank or undecided cells in 'Table 5.3: Culverts to be constructed' of Schedule B (Development of the Project Highway).pdf |
| S25 | Broken cross-reference text left in the report | main_report | CP-04 | Yes | 1 placeholder or broken reference left in DPR Main Report.pdf |
| S30 | Another highway's number left in the text | schedule_c | XD-07 | Yes | NH-48 is named once in a DPR for NH-753B |
| S31 | BOQ describes GSB as 150 mm against 200 mm in the pavement design | cost_estimate | QT-01 | Yes | BOQ describes Granular Sub-Base (GSB) as 150 mm; the pavement design gives 125 mm. |
| S32 | DBM quantity 15% short of the area the BC covers | cost_estimate | QT-02 | Yes | BC and DBM quantities imply different pavement areas: 10,26,150 sqm and 8,72,221 sqm. |
| S33 | Prime coat area 40% short of the base it seals | cost_estimate | QT-03 | Yes | Prime coat of 6,15,686 sqm against 10,26,144 sqm of WMM it seals. |
| S37 | Proposed ROW of 40 m cannot fit the 45 m formation | schedule_a | LA-01 | Yes | Proposed ROW of 40 m cannot fit the 45 m formation at 14+210 |
| S38 | A stretch is missing from the ROW schedule | schedule_a | LA-02 | Yes | 3,880 m gap in ROW coverage from 39+790 to 43+670 |
| S39 | Acquisition area overstated by 50% on one stretch | schedule_a | LA-03 | Yes | Land area from 9+600 to 14+210 is 23.5110 ha against 15.6740 ha calculated |
| S56 | Superelevation of 6% on a curve of 1000 m radius | curve_report | GEO-13 | Yes | Superelevation 6% on the curve of radius 1,000 m at 0+700. Above the desirable minimum radius of 400 m it is limited to 5%. |
| S57 | Paved shoulders of 1.5 m on a four-lane highway | schedule_b | PAR-04 | Yes | Paved shoulders of 1.50 m are stated. In open country the four-lane manual requires 2.5 m paved and 1.5 m earthen shoulder. |
| S59 | Median opening 35 m long | schedule_b | MO-02 | Yes | Median opening at 7+670 is 35 m long; the manual sets 18 to 20 m |
| S64 | Span arrangement in the GAD differs from Schedule B | drawings | XD-03 | Yes | Minor bridge at 1+550: Schedule B and Drawings disagree on span arrangement |
| S65 | Pipe culvert drawn on a plan and profile sheet but missing from Schedule B | drawings | XD-02 | Yes | Pipe culvert at 45+550 is in Drawings but not in Schedule B |
