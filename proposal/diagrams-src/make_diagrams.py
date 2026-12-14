"""Writes the Dharatal proposal diagrams as .excalidraw scenes (black ink, hand-drawn font).

Run: python3 make_diagrams.py <out-dir>
Then export.mjs renders each scene to PNG through excalidraw.com.
"""
import os
import sys

sys.path.insert(0, "/Users/admin/.claude/skills/excalidraw/scripts")
from excal import Scene  # noqa: E402

OUT = sys.argv[1] if len(sys.argv) > 1 else "."
os.makedirs(OUT, exist_ok=True)
W, H = 270, 110


def fits(s):
    """Warn when a label line is wider than its box."""
    for e in s.elements:
        if e["type"] != "text" or not e.get("containerId"):
            continue
        box = next(b for b in s.elements if b["id"] == e["containerId"])
        for line in e["text"].split("\n"):
            need = len(line) * e["fontSize"] * 0.55
            if need > box["width"] - 16:
                print(f"  wide: '{line}' needs {need:.0f} in {box['width']}")


def save(s, name):
    fits(s)
    n = s.save(f"{OUT}/{name}.excalidraw", f"{OUT}/{name}.clip.json")
    print(name, n, "elements")


def note(s, x, y, text, size=20):
    s.text(x, y, text, size=size)


# 1. Architecture: one review, end to end
s = Scene(seed=11)
officer = s.box(0, 300, 220, H, "1. Officer\nbrowser")
s.group(280, 0, 1020, 700, "Dharatal web service: one Docker image")
wb = s.box(320, 80, W, H, "2. Workbench\nReact, TypeScript")
api = s.box(320, 300, W, H, "3. HTTP API\nFastAPI")
store = s.box(320, 540, W, H, "SQLite store\ndecisions, hash chain")
rd = s.box(660, 80, W, H, "4. Readers\nPDF, XLSX, PPTX, KMZ")
ex = s.box(990, 80, W, H, "5. Records\nfile, page, row, cell")
ck = s.box(990, 300, W, H, "6. 83 checks\nDPR, codes, ground")
ob = s.box(660, 300, W, H, "7. Observations\nevidence, severity")
xp = s.box(660, 540, W, H, "8. Exports\nXLSX, DOCX, KML")
rp = s.box(990, 540, W, H, "Rule packs\nYAML, clause, status")
neo = s.box(1380, 80, 260, H, "Neo4j\nreview graph", dashed=True)
sar = s.box(1380, 300, 260, H, "Sarvam AI\n10 languages, OCR", dashed=True)
osm = s.box(1380, 540, 260, H, "Map server\nbounding box only", dashed=True)
s.arrow([(110, 292), (110, 135), (312, 135)], officer, wb)
s.arrow_down(wb, api)
s.arrow([(598, 330), (630, 330), (630, 135), (652, 135)], api, rd)
s.arrow_right(rd, ex)
s.arrow_down(ex, ck)
s.arrow([(982, 355), (938, 355)], ck, ob)
s.arrow([(652, 385), (598, 385)], ob, api)
s.arrow_down(api, store)
s.arrow_down(ob, xp)
s.arrow_up(rp, ck)
for b in (neo, sar, osm):
    y = b["y"] + b["height"] / 2
    s.arrow([(1300, y), (1372, y)], None, b, dashed=True)
note(s, 280, 740, "Today: all of this runs as one Render service. Dashed: optional; the checks run without them.")
save(s, "architecture")

# 2. Process flow: from files to an issued letter
s = Scene(seed=12)
a = s.box(0, 0, W, H, "1. Read\nPDF, XLSX, PPTX, KMZ")
b = s.box(330, 0, W, H, "2. Classify\nSchedule A-D, report")
c = s.box(660, 0, W, H, "3. Extract\nrecords with source")
d = s.box(990, 0, W, H, "4. Chainage\nexisting and design")
e = s.box(0, 230, W, H, "5. Check\n83 deterministic checks")
f = s.box(330, 230, W, H, "6. Locate\nalignment on the ground")
g = s.box(660, 230, W, H, "7. Report\nobservations, coverage")
dec = s.diamond(990, 205, 270, 160, "8. Officer\naccepts?")
iss = s.box(1330, 230, W, H, "9. Issue letter\nSHA-256 in the log")
rej = s.box(990, 450, W, H, "Rejected with remark\nleft out of the letter")
s.arrow_right(a, b)
s.arrow_right(b, c)
s.arrow_right(c, d)
s.arrow([(1125, 118), (1125, 170), (135, 170), (135, 222)], d, e)
s.arrow_right(e, f)
s.arrow_right(f, g)
s.arrow([(938, 285), (982, 285)], g, dec)
s.arrow([(1268, 285), (1322, 285)], dec, iss)
s.text(1275, 250, "yes", size=18)
s.arrow_down(dec, rej)
s.text(1135, 385, "no", size=18)
s.arrow([(982, 505), (135, 505), (135, 348)], rej, e, dashed=True)
s.text(330, 470, "officer agreement per check tunes the checks", size=18)
note(s, 0, 600, "Steps 1-7 are code: every number is read from the DPR or recomputed from it.\nA language model is optional and only words, translates or reads scanned pages.")
save(s, "process-flow")

# 3. Three tests and the blind spot
s = Scene(seed=13)
dpr = s.box(430, 0, 420, H, "DPR submission\nreport, schedules, drawings,\nestimate, alignment KMZ", size=18)
t1 = s.box(0, 240, 360, H, "1. Against itself\nvolumes agree, sums right?")
t2 = s.box(460, 240, 360, H, "2. Against the codes\nIRC, MoRTH rule pack")
t3 = s.box(920, 240, 360, H, "3. Against the ground\nalignment over map data")
s.arrow([(560, 118), (180, 232)], dpr, t1)
s.arrow_down(dpr, t2, x=640)
s.arrow([(720, 118), (1100, 232)], dpr, t3)
s.text(10, 380, "Schedule B: 3 x 25 m bridge\nestimate prices 3 x 20 m", size=18)
s.text(470, 380, "curve radius 180 m\nabsolute minimum 250 m", size=18)
s.text(930, 380, "river crossed at km 51.3\nno structure within 150 m", size=18)
s.group(-30, 200, 880, 270, "")
s.group(890, 200, 420, 270, "")
s.text(-20, 490, "What the manual process and other public\nentries check", size=18)
s.text(900, 490, "New: if the survey missed a stream, every\nvolume is wrong together and agrees", size=18)
save(s, "three-tests")

# 4. User interaction
s = Scene(seed=14)
s.group(0, 0, 1530, 210, "Reviewing officer")
u1 = s.box(30, 70, W, H, "1. Upload\nfiles or one zip")
u2 = s.box(330, 70, W, H, "2. Read findings\nby severity, chainage")
u3 = s.box(630, 70, W, H, "3. Open evidence\npage, row outlined")
u4 = s.box(930, 70, W, H, "4. Decide\naccept, reject, refer")
u5 = s.box(1230, 70, W, H, "5. Issue letter\nnumbered, hashed")
for x, y in ((u1, u2), (u2, u3), (u3, u4), (u4, u5)):
    s.arrow_right(x, y)
s.group(0, 260, 1530, 210, "DPR consultant")
c1 = s.box(30, 330, W, H, "Self-check\nbefore submitting", dashed=True)
c2 = s.box(630, 330, W, H, "Resubmit R2\nwith replies")
c3 = s.box(1230, 330, W, H, "Reply in register\nper observation")
s.arrow_up(c1, u1)
s.arrow_down(u5, c3)
s.arrow([(1222, 385), (908, 385)], c3, c2)
s.arrow([(622, 385), (465, 385), (465, 188)], c2, u2)
s.text(480, 300, "R2: resolved, open, new", size=18)
s.group(0, 520, 1530, 210, "Approving officer, site engineer, other systems")
o1 = s.box(630, 590, W, H, "Note for approval\nCritical first")
o2 = s.box(930, 590, W, H, "Site sheet\nverify on the ground")
o3 = s.box(1230, 590, W, H, "KML, webhook, API\nGIS, other systems")
s.arrow([(1065, 188), (1065, 582)], u4, o2)
s.arrow([(1065, 560), (765, 560), (765, 582)], None, o1)
s.arrow([(1065, 560), (1365, 560), (1365, 582)], None, o3)
note(s, 0, 760, "Every finding waits for the officer. Dashed: optional for the consultant.")
save(s, "user-interaction")

# 5. Deployment workflow
s = Scene(seed=15)
p1 = s.box(0, 80, 260, H, "1. Push a branch\none per feature")
p2 = s.box(320, 80, 260, H, "2. Pull request\nGitHub")
s.group(630, 0, 620, 340, "3. CI on every pull request")
j1 = s.box(650, 60, 280, H, "engine\npytest, benchmark gate")
j2 = s.box(950, 60, 280, H, "web\nlint and build")
j3 = s.box(650, 200, 280, H, "image\nDocker, /api/health")
j4 = s.box(950, 200, 280, H, "e2e\nPlaywright, real server")
dg = s.diamond(1320, 60, 240, 160, "all green?")
s.arrow_right(p1, p2)
s.arrow([(588, 135), (622, 135)], p2, None)
s.arrow([(1258, 140), (1312, 140)], None, dg)
s.arrow([(1440, 52), (1440, -40), (450, -40), (450, 72)], dg, p2, dashed=True)
s.text(800, -75, "no: fix and push again", size=18)
mg = s.box(1310, 440, 260, H, "4. Squash merge\nto main")
s.arrow_down(dg, mg)
s.text(1450, 330, "yes", size=18)
s.group(630, 400, 620, 200, "5. Render Blueprint, auto deploy")
r1 = s.box(650, 460, 280, H, "Web service\nDocker, disk /var/data")
r2 = s.box(950, 460, 280, H, "Neo4j\nprivate service")
s.arrow([(1302, 495), (1258, 495)], mg, None)
site = s.box(320, 460, 260, H, "6. Live site\ndharatal.pallabdas.me", size=17)
usr = s.box(0, 460, 260, H, "Officer\nbrowser")
s.arrow([(622, 515), (588, 515)], None, site)
s.arrow_right(usr, site)
s.box(0, 660, 580, 100, "Same image on one machine\ndocker compose up --build", dashed=True)
s.box(630, 660, 620, 100, "NHAI server without internet\nplanned: checks need no outside service", dashed=True)
note(s, 0, 800, "Today: steps 1-6 run for every change. Dashed: other ways to run the same image.")
save(s, "deployment")

# 6. Scaling
s = Scene(seed=16)
q1 = s.box(0, 200, 250, H, "1. Officers and\nconsultants")
q2 = s.box(310, 200, 250, H, "2. Gateway, SSO\nNHAI login", dashed=True)
q3 = s.box(620, 200, 230, H, "3. Load\nbalancer", dashed=True)
s.group(900, 90, 290, 330, "4. API, stateless")
for i, y in enumerate((150, 230, 310)):
    s.box(925, y, 240, 64, ["API 1", "API 2", "API n"][i], dashed=i > 0)
q5 = s.box(1250, 200, 250, H, "5. Review queue\none job per DPR", dashed=True)
s.group(1560, 90, 290, 330, "6. Review workers")
for i, y in enumerate((150, 230, 310)):
    s.box(1585, y, 240, 64, ["worker 1", "worker 2", "worker n"][i], dashed=i > 0)
s.arrow_right(q1, q2)
s.arrow_right(q2, q3)
s.arrow([(858, 255), (892, 255)], q3, None)
s.arrow([(1198, 255), (1242, 255)], None, q5)
s.arrow([(1508, 255), (1552, 255)], q5, None)
pg = s.box(900, 530, 290, H, "PostgreSQL\nprojects, decisions, log", dashed=True)
ob = s.box(1230, 530, 290, H, "Object storage\nuploads, page images", dashed=True)
ng = s.box(1560, 530, 290, H, "Neo4j\ngraph, rebuilt any time")
s.arrow([(1045, 428), (1045, 522)], None, pg)
s.arrow([(1640, 428), (1375, 522)], None, ob)
s.arrow([(1760, 428), (1760, 522)], None, ng)
rk = s.box(1250, -40, 250, H, "Rule packs in Git\nYAML, dated")
s.arrow([(1508, 15), (1705, 15), (1705, 82)], rk, None)
note(s, 0, 470, "Today: one Render service, one process,\nSQLite, a background job per review.\nThe NHAI sample (15 files, ~650 pages)\nreviews in about 2 minutes on a laptop.\nDashed: planned for many users.", size=19)
save(s, "scaling")

# 7. Monitoring
s = Scene(seed=17)
s.group(0, 0, 640, 830, "What is measured today")
labels = [
    "1. Health and Services page\n/api/health, each service tested",
    "2. Coverage of each review\nitems examined, unread pages",
    "3. Officer agreement per check\naccepted over decided",
    "4. Proof benchmark\n256 of 256, re-run on change",
    "5. Decision log\nhash chain verified",
    "6. Server logs, run time\nRender logs, review duration",
]
src = [s.box(30, 60 + i * 125, 580, 100, t) for i, t in enumerate(labels)]
dash = s.box(740, 250, 320, 120, "Dashboards today\nServices, Proof, Dashboard")
alert = s.box(740, 470, 320, 120, "Metrics and alerts\nplanned: Prometheus", dashed=True)
for b in src:
    y = b["y"] + 50
    s.arrow([(618, y), (732, 310 if y < 420 else 530)], b, dash if y < 420 else alert)
outs = [
    "Service down\nplatform team paged",
    "Check precision falls\nrule-pack owner reviews",
    "Pages unread, 0 items\nofficer checks by hand",
    "Chain does not verify\naudit is told",
]
for i, t in enumerate(outs):
    o = s.box(1160, 60 + i * 200, 340, 120, t)
    s.arrow([(1068, 530), (1152, o["y"] + 60)], alert, o, dashed=True)
s.arrow_down(dash, alert)
note(s, 0, 870, "Solid: runs today. Dashed: planned alerting on the same signals.")
save(s, "monitoring")
