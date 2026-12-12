# Sample outputs

These files are the output of one review of a **synthetic** DPR package. No NHAI sample material is used here.

The package is written by `dharatal synth` (seed 7): a Main Report, Schedules A to D, a cost estimate with BOQ,
a curve report and an alignment on the open-map centre line of NH-753B. The 36 planted errors
include a formation wider than the proposed ROW, a missing ROW stretch and an overstated acquisition area.

| File | What it is |
|---|---|
| [observation-register.xlsx](observation-register.xlsx) | The register an officer works from: one row per observation with severity, evidence location, requirement, clause status, action and a decision column. Further sheets give the summary, the checks run, the documents read and the map crossings. |
| [observation-letter.docx](observation-letter.docx) | A draft letter to the consultant with the observations grouped by severity. |
| [result.json](result.json) | The full machine-readable result: observations with evidence, checks with items examined, documents read, structures linked across documents, crossings, alignment and ground layer. |

To reproduce:

```bash
cd engine
.venv/bin/dharatal synth ../data/demo
.venv/bin/dharatal review ../data/demo -o ../samples/result.json --xlsx ../samples/observation-register.xlsx --docx ../samples/observation-letter.docx
```

Map data in `result.json` is © OpenStreetMap contributors, available under the Open Database Licence.
