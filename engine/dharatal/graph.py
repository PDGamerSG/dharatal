"""Review graph in Neo4j: how findings, documents, structures and rules connect, across reviews and projects.

One review answers "what is wrong with this DPR". The graph answers the
questions that need many reviews or many links at once:

- Which checks fail across projects, and for which consultants again and again?
- Which findings did the consultant carry from one revision to the next without a correction?
- Which documents hold most of the findings of a review?
- For one structure: every document that lists it, and every finding about it.

The SQLite store stays the record of the review. The graph is a projection of
it, rebuilt from the store at any time (``POST /api/graph/sync``), so losing it
loses nothing.

Model::

    (:Consultant)-[:PREPARED]->(:Project)-[:HAS_REVIEW]->(:Review)
    (:Review)-[:INCLUDES]->(:Document)
    (:Review)-[:RAISED]->(:Finding)-[:FAILS]->(:Check)
    (:Finding)-[:UNDER]->(:Clause)
    (:Finding)-[:CITES {page, sheet, cell, row, value}]->(:Document)
    (:Review)-[:PROPOSES]->(:Structure)-[:LISTED_IN {page, sheet, row, span}]->(:Document)
    (:Finding)-[:CONCERNS]->(:Structure)
    (:Review)-[:CROSSES]->(:Crossing)-[:SERVED_BY]->(:Structure)

A finding also carries the cost of an omitted structure at the DPR's rates
(``cost_low``, ``cost_high``) and the consultant's latest reply
(``reply_position``, ``reply_to_revision``) when there is one.

A finding keeps one node per project (keyed by its stable observation id), so
a defect raised in R1 and again in R2 is one node with two RAISED edges.

The layer is off unless ``NEO4J_URI`` is set (with ``NEO4J_USERNAME``,
``NEO4J_PASSWORD`` and optionally ``NEO4J_DATABASE``). On Render the Blueprint
gives ``NEO4J_HOST`` of the private Neo4j service instead; the URI is then
``bolt://<host>:7687`` (port from ``NEO4J_PORT``).
"""

from __future__ import annotations

import os
import threading
from typing import Any

STRUCTURE_REACH_M = 60.0  # a finding within this distance of a structure, citing a list it is in, concerns it
CROSSING_REACH_M = 200.0

_driver = None
_lock = threading.Lock()

SCHEMA = [
    "CREATE CONSTRAINT project_id IF NOT EXISTS FOR (n:Project) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT review_id IF NOT EXISTS FOR (n:Review) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT document_key IF NOT EXISTS FOR (n:Document) REQUIRE n.key IS UNIQUE",
    "CREATE CONSTRAINT finding_key IF NOT EXISTS FOR (n:Finding) REQUIRE n.key IS UNIQUE",
    "CREATE CONSTRAINT check_id IF NOT EXISTS FOR (n:Check) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT clause_ref IF NOT EXISTS FOR (n:Clause) REQUIRE n.ref IS UNIQUE",
    "CREATE CONSTRAINT structure_key IF NOT EXISTS FOR (n:Structure) REQUIRE n.key IS UNIQUE",
    "CREATE CONSTRAINT crossing_key IF NOT EXISTS FOR (n:Crossing) REQUIRE n.key IS UNIQUE",
    "CREATE CONSTRAINT consultant_name IF NOT EXISTS FOR (n:Consultant) REQUIRE n.name IS UNIQUE",
]


class GraphError(RuntimeError):
    """The graph is off or did not answer."""


def uri() -> str | None:
    if os.environ.get("NEO4J_URI"):
        return os.environ["NEO4J_URI"]
    if os.environ.get("NEO4J_HOST"):
        return f"bolt://{os.environ['NEO4J_HOST']}:{os.environ.get('NEO4J_PORT', '7687')}"
    return None


def configured() -> bool:
    return uri() is not None


def _database() -> str:
    return os.environ.get("NEO4J_DATABASE", "neo4j")


def driver():
    """The one driver of the process, created on first use, with the schema in place."""
    global _driver
    if not configured():
        raise GraphError("The review graph is off (set NEO4J_URI or NEO4J_HOST).")
    with _lock:
        if _driver is None:
            from neo4j import GraphDatabase

            d = GraphDatabase.driver(
                uri(),
                auth=(os.environ.get("NEO4J_USERNAME", "neo4j"), os.environ.get("NEO4J_PASSWORD", "")),
                connection_timeout=10,
                notifications_min_severity="OFF",
                max_connection_lifetime=1800,
            )
            try:
                d.verify_connectivity()
                for statement in SCHEMA:
                    d.execute_query(statement, database_=_database())
            except Exception as exc:
                d.close()
                raise GraphError(f"The review graph did not answer ({type(exc).__name__}).") from exc
            _driver = d
    return _driver


def close() -> None:
    global _driver
    with _lock:
        if _driver is not None:
            _driver.close()
            _driver = None


def _write(query: str, **params: Any) -> Any:
    return driver().execute_query(query, parameters_=params, database_=_database()).summary


def _read(query: str, **params: Any) -> list[dict[str, Any]]:
    from neo4j import RoutingControl

    records, _, _ = driver().execute_query(query, parameters_=params, database_=_database(), routing_=RoutingControl.READ)
    return [r.data() for r in records]


def status() -> dict[str, Any]:
    if not configured():
        return {"enabled": False, "connected": False}
    try:
        counts = _read(
            "CALL () { MATCH (p:Project) RETURN count(p) AS projects } "
            "CALL () { MATCH (r:Review) RETURN count(r) AS reviews } "
            "CALL () { MATCH (f:Finding) RETURN count(f) AS findings } "
            "CALL () { MATCH (s:Structure) RETURN count(s) AS structures } "
            "RETURN projects, reviews, findings, structures"
        )[0]
    except GraphError as exc:
        return {"enabled": True, "connected": False, "error": str(exc)}
    except Exception as exc:
        return {"enabled": True, "connected": False, "error": f"{type(exc).__name__}"}
    return {"enabled": True, "connected": True, **counts}


# ---- writing ----

def _near(a: float | None, b: float | None, reach: float) -> bool:
    return a is not None and b is not None and abs(a - b) <= reach


def rows(project: dict[str, Any], review: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    """The review as flat rows for UNWIND. Pure, so that it can be tested without a database."""
    pid, rid = project["id"], review["id"]
    docs = [
        {"key": f"{rid}:{d['id']}", "doc_id": d["id"], "name": d["name"], "kind": d["kind"], "kind_label": d.get("kind_label", d["kind"]),
         "format": d["format"], "sha256": d.get("sha256"), "pages": d.get("pages", 0), "records": d.get("records", 0)}
        for d in result.get("documents", [])
    ]
    structures, listed = [], []
    for e in result.get("entities", []):
        key = f"{rid}:{e['id']}"
        structures.append({"key": key, "entity_id": e["id"], "type": e["type"], "label": e["label"], "scope": e.get("scope"),
                           "chainage": e.get("chainage")})
        for m in e.get("mentions", []):
            listed.append({"structure": key, "doc": f"{rid}:{m['doc_id']}", "page": m.get("page"), "sheet": m.get("sheet"),
                           "row": m.get("row"), "span": m.get("span"), "chainage": m.get("chainage")})
    docs_of = {s["key"]: {x["doc"] for x in listed if x["structure"] == s["key"]} for s in structures}

    findings, cites, concerns = [], [], []
    for o in result.get("observations", []):
        key = f"{pid}:{o['id']}"
        req = o.get("requirement") or {}
        findings.append({
            "key": key, "oid": o["id"], "check_id": o["check_id"], "category": o["category"], "severity": o["severity"],
            "title": o["title"], "chainage": o.get("chainage"), "status": o.get("status", "pending_review"),
            "clause": req.get("ref"), "clause_text": req.get("text"), "clause_status": req.get("status"),
            "cost_low": (o.get("cost") or {}).get("low"), "cost_high": (o.get("cost") or {}).get("high"),
            "reply_position": (o.get("reply") or {}).get("position"), "reply_to_revision": (o.get("reply") or {}).get("to_revision"),
        })
        cited = set()
        for e in o.get("evidence", []):
            if e.get("kind") != "document" or not e.get("doc_id"):
                continue
            doc = f"{rid}:{e['doc_id']}"
            cited.add(doc)
            cites.append({"finding": key, "doc": doc, "page": e.get("page"), "sheet": e.get("sheet"), "cell": e.get("cell"),
                          "row": e.get("row"), "value": None if e.get("value") is None else str(e["value"])[:120]})
        for s in structures:
            if _near(o.get("chainage"), s["chainage"], STRUCTURE_REACH_M) and (cited & docs_of[s["key"]] or o["category"] == "ground"):
                concerns.append({"finding": key, "structure": s["key"]})

    crossings, served = [], []
    for c in result.get("crossings", []):
        key = f"{rid}:{c['feature_id']}:{round(c['chainage'])}"
        crossings.append({"key": key, "kind": c["kind"], "subtype": c["subtype"], "name": c.get("name") or c.get("ref") or "",
                          "chainage": c["chainage"], "status": c["status"], "lat": c.get("lat"), "lon": c.get("lon"), "url": c.get("url")})
        if c["status"] == "provided" and c.get("matched"):
            best = min(
                (s for s in structures if s["scope"] != "existing" and _near(c["chainage"], s["chainage"], CROSSING_REACH_M)
                 and c["matched"].lower().startswith(s["label"].lower())),
                key=lambda s: abs(s["chainage"] - c["chainage"]),
                default=None,
            )
            if best:
                served.append({"crossing": key, "structure": best["key"]})

    particulars = project.get("particulars") or {}
    return {
        "project": {"id": pid, "name": project["name"], "nh_number": str(particulars.get("nh_number") or ""),
                    "consultant": str(particulars.get("consultant") or "").strip()},
        "review": {"id": rid, "revision": review["revision"], "label": review.get("label") or f"R{review['revision']}",
                   "generated_at": result.get("generated_at"), "total": result.get("summary", {}).get("total", 0),
                   "critical": result.get("summary", {}).get("by_severity", {}).get("critical", 0),
                   "estimate_amount": (result.get("summary", {}).get("estimate") or {}).get("amount"),
                   "omission_low": (result.get("summary", {}).get("omission_cost") or {}).get("low"),
                   "omission_high": (result.get("summary", {}).get("omission_cost") or {}).get("high")},
        "documents": docs, "structures": structures, "listed": listed,
        "findings": findings, "cites": cites, "concerns": concerns,
        "crossings": crossings, "served": served,
    }


def sync_review(project: dict[str, Any], review: dict[str, Any], result: dict[str, Any], decisions: dict[str, dict[str, Any]] | None = None) -> dict[str, int]:
    """Write one review into the graph, replacing what an earlier sync of it wrote."""
    data = rows(project, review, result)
    for f in data["findings"]:
        d = (decisions or {}).get(f["oid"])
        if d:
            f["status"] = d["status"]

    def work(tx) -> None:
        p, r = data["project"], data["review"]
        tx.run("MERGE (p:Project {id: $p.id}) SET p.name = $p.name, p.nh_number = $p.nh_number, p.consultant = $p.consultant", p=p)
        tx.run("MATCH (p:Project {id: $id}) OPTIONAL MATCH (c:Consultant)-[x:PREPARED]->(p) DELETE x", id=p["id"])
        if p["consultant"]:
            tx.run("MATCH (p:Project {id: $id}) MERGE (c:Consultant {name: $name}) MERGE (c)-[:PREPARED]->(p)", id=p["id"], name=p["consultant"])
        # Replace this review's own nodes; findings are shared across revisions and lose only this review's edges.
        tx.run(
            "MATCH (r:Review {id: $rid}) "
            "OPTIONAL MATCH (r)-[:INCLUDES|PROPOSES|CROSSES]->(n) DETACH DELETE n",
            rid=r["id"],
        )
        tx.run("MATCH (r:Review {id: $rid}) DETACH DELETE r", rid=r["id"])
        tx.run(
            "MATCH (p:Project {id: $pid}) CREATE (p)-[:HAS_REVIEW]->(r:Review) SET r = $r",
            pid=p["id"], r=r,
        )
        tx.run(
            "MATCH (r:Review {id: $rid}) UNWIND $rows AS d CREATE (r)-[:INCLUDES]->(n:Document) SET n = d",
            rid=r["id"], rows=data["documents"],
        )
        tx.run(
            "MATCH (r:Review {id: $rid}) UNWIND $rows AS s CREATE (r)-[:PROPOSES]->(n:Structure) SET n = s",
            rid=r["id"], rows=data["structures"],
        )
        tx.run(
            "UNWIND $rows AS l MATCH (s:Structure {key: l.structure}), (d:Document {key: l.doc}) "
            "CREATE (s)-[:LISTED_IN {page: l.page, sheet: l.sheet, row: l.row, span: l.span, chainage: l.chainage}]->(d)",
            rows=data["listed"],
        )
        tx.run(
            "MATCH (r:Review {id: $rid}) UNWIND $rows AS f "
            "MERGE (n:Finding {key: f.key}) "
            "SET n.oid = f.oid, n.project_id = $pid, n.check_id = f.check_id, n.category = f.category, n.severity = f.severity, "
            "    n.title = f.title, n.chainage = f.chainage, n.status = f.status, "
            "    n.cost_low = f.cost_low, n.cost_high = f.cost_high, "
            "    n.reply_position = f.reply_position, n.reply_to_revision = f.reply_to_revision "
            "CREATE (r)-[:RAISED]->(n) "
            "MERGE (c:Check {id: f.check_id}) ON CREATE SET c.category = f.category "
            "MERGE (n)-[:FAILS]->(c) "
            "WITH n, f WHERE f.clause IS NOT NULL "
            "MERGE (k:Clause {ref: f.clause}) SET k.text = f.clause_text, k.status = f.clause_status "
            "MERGE (n)-[:UNDER]->(k)",
            rid=r["id"], pid=p["id"], rows=data["findings"],
        )
        tx.run(
            "UNWIND $rows AS c MATCH (f:Finding {key: c.finding}), (d:Document {key: c.doc}) "
            "CREATE (f)-[:CITES {page: c.page, sheet: c.sheet, cell: c.cell, row: c.row, value: c.value}]->(d)",
            rows=data["cites"],
        )
        tx.run(
            "UNWIND $rows AS c MATCH (f:Finding {key: c.finding}), (s:Structure {key: c.structure}) MERGE (f)-[:CONCERNS]->(s)",
            rows=data["concerns"],
        )
        tx.run(
            "MATCH (r:Review {id: $rid}) UNWIND $rows AS c CREATE (r)-[:CROSSES]->(n:Crossing) SET n = c",
            rid=r["id"], rows=data["crossings"],
        )
        tx.run(
            "UNWIND $rows AS c MATCH (x:Crossing {key: c.crossing}), (s:Structure {key: c.structure}) MERGE (x)-[:SERVED_BY]->(s)",
            rows=data["served"],
        )
        # A finding that no review raises any more (its review was replaced) is removed.
        tx.run("MATCH (f:Finding {project_id: $pid}) WHERE NOT (f)<-[:RAISED]-() DETACH DELETE f", pid=p["id"])

    with driver().session(database=_database()) as session:
        session.execute_write(work)
    return {k: len(v) for k, v in data.items() if isinstance(v, list)}


def set_status(project_id: str, observation_id: str, status: str) -> None:
    _write("MATCH (f:Finding {key: $key}) SET f.status = $status", key=f"{project_id}:{observation_id}", status=status)


def delete_project(project_id: str) -> None:
    _write(
        "MATCH (p:Project {id: $pid}) "
        "OPTIONAL MATCH (p)-[:HAS_REVIEW]->(r:Review) "
        "OPTIONAL MATCH (r)-[:INCLUDES|PROPOSES|CROSSES]->(n) "
        "DETACH DELETE n, r, p",
        pid=project_id,
    )
    _write("MATCH (f:Finding {project_id: $pid}) DETACH DELETE f", pid=project_id)
    _write("MATCH (c:Consultant) WHERE NOT (c)-->() DELETE c")


# ---- reading ----

def insights(limit: int = 12, project_id: str | None = None) -> dict[str, Any]:
    """Patterns across every project in the graph. ``project_id`` narrows the carried-over findings to one project."""
    recurring = _read(
        "MATCH (p:Project)-[:HAS_REVIEW]->(:Review)-[:RAISED]->(f:Finding)-[:FAILS]->(c:Check) "
        "WITH c, count(DISTINCT p) AS projects, count(DISTINCT f) AS findings, "
        "     sum(CASE WHEN f.severity IN ['critical', 'major'] THEN 1 ELSE 0 END) AS serious, "
        "     head(collect(f.title)) AS example "
        "RETURN c.id AS check_id, c.category AS category, projects, findings, serious, example "
        "ORDER BY projects DESC, findings DESC LIMIT $limit",
        limit=limit,
    )
    carried = _read(
        "MATCH (p:Project)-[:HAS_REVIEW]->(r:Review)-[:RAISED]->(f:Finding) "
        "WHERE $pid IS NULL OR p.id = $pid "
        "WITH p, f, collect(r.revision) AS revisions "
        "WHERE size(revisions) > 1 "
        "MATCH (p)-[:HAS_REVIEW]->(latest:Review) WITH p, f, revisions, max(latest.revision) AS last "
        "WHERE last IN revisions "
        "RETURN p.id AS project_id, p.name AS project, f.oid AS observation_id, f.check_id AS check_id, f.severity AS severity, "
        "       f.title AS title, f.chainage AS chainage, f.status AS status, size(revisions) AS revisions "
        "ORDER BY CASE f.severity WHEN 'critical' THEN 0 WHEN 'major' THEN 1 WHEN 'minor' THEN 2 ELSE 3 END, revisions DESC "
        "LIMIT $limit",
        limit=limit * 2 if project_id is None else 500, pid=project_id,
    )
    consultants = _read(
        "MATCH (c:Consultant)-[:PREPARED]->(p:Project)-[:HAS_REVIEW]->(:Review)-[:RAISED]->(f:Finding)-[:FAILS]->(k:Check) "
        "WITH c, k, count(DISTINCT p) AS projects, count(DISTINCT f) AS findings "
        "WITH c, collect({check_id: k.id, projects: projects, findings: findings}) AS checks, sum(findings) AS total "
        "MATCH (c)-[:PREPARED]->(p:Project) "
        "RETURN c.name AS consultant, count(DISTINCT p) AS projects, total AS findings, "
        "       [x IN checks WHERE x.projects > 1 | x.check_id] AS repeated "
        "ORDER BY findings DESC LIMIT $limit",
        limit=limit,
    )
    scorecard = consultant_scorecard(limit)
    clauses = _read(
        "MATCH (f:Finding)-[:UNDER]->(k:Clause) "
        "RETURN k.ref AS clause, k.status AS status, count(f) AS findings, count(DISTINCT f.project_id) AS projects "
        "ORDER BY findings DESC LIMIT $limit",
        limit=limit,
    )
    return {"recurring_checks": recurring, "carried_over": carried, "consultants": consultants, "clauses": clauses,
            "scorecard": scorecard}


def consultant_scorecard(limit: int = 20) -> list[dict[str, Any]]:
    """Indicators per consultant from the reviews in the graph. Not a rating: the officer reads them with the findings.

    For each consultant: projects and submissions reviewed; findings and critical findings per submission; findings
    carried from one submission to the next; replies of compliance that the next submission did not bear out; and the
    cost of structures the DPRs omit, as a share of the DPRs' own estimates (the latest submission of each project).
    """
    return _read(
        "MATCH (c:Consultant)-[:PREPARED]->(p:Project)-[:HAS_REVIEW]->(r:Review) "
        "WITH c, p, r ORDER BY r.revision "
        "WITH c, p, collect(r) AS reviews "
        "WITH c, p, reviews, last(reviews) AS latest "
        "OPTIONAL MATCH (p)-[:HAS_REVIEW]->(:Review)-[:RAISED]->(f:Finding) "
        "WITH c, p, reviews, latest, f, COUNT { (f)<-[:RAISED]-(:Review) } AS raised_in "
        "WITH c, p, reviews, latest, "
        "     count(DISTINCT CASE WHEN raised_in > 1 AND EXISTS { (latest)-[:RAISED]->(f) } THEN f END) AS carried, "
        "     count(DISTINCT CASE WHEN f.reply_position = 'complied' AND EXISTS { (latest)-[:RAISED]->(f) } "
        "          AND f.reply_to_revision < latest.revision THEN f END) AS not_borne_out "
        "WITH c, count(p) AS projects, sum(size(reviews)) AS submissions, "
        "     sum(reduce(t = 0, r IN reviews | t + coalesce(r.total, 0))) AS findings, "
        "     sum(reduce(t = 0, r IN reviews | t + coalesce(r.critical, 0))) AS critical, "
        "     sum(carried) AS carried, sum(not_borne_out) AS not_borne_out, "
        "     sum(coalesce(latest.omission_high, 0)) AS omission_high, sum(coalesce(latest.omission_low, 0)) AS omission_low, "
        "     sum(CASE WHEN latest.estimate_amount > 0 THEN latest.estimate_amount ELSE 0 END) AS estimate "
        "RETURN c.name AS consultant, projects, submissions, findings, critical, "
        "       round(toFloat(findings) / submissions, 1) AS findings_per_submission, carried, not_borne_out, "
        "       omission_low, omission_high, estimate, "
        "       CASE WHEN estimate > 0 THEN round(toFloat(omission_high) / estimate, 4) END AS omission_share "
        "ORDER BY critical DESC, findings DESC LIMIT $limit",
        limit=limit,
    )


def review_overview(review_id: str) -> dict[str, Any]:
    documents = _read(
        "MATCH (r:Review {id: $rid})-[:INCLUDES]->(d:Document) "
        "OPTIONAL MATCH (f:Finding)-[:CITES]->(d) WHERE EXISTS { (r)-[:RAISED]->(f) } "
        "OPTIONAL MATCH (s:Structure)-[:LISTED_IN]->(d) "
        "WITH d, count(DISTINCT f) AS findings, count(DISTINCT s) AS structures, "
        "     count(DISTINCT CASE WHEN f.severity IN ['critical', 'major'] THEN f END) AS serious "
        "RETURN d.doc_id AS doc_id, d.name AS name, d.kind_label AS kind, findings, serious, structures "
        "ORDER BY findings DESC, name",
        rid=review_id,
    )
    structures = _read(
        "MATCH (r:Review {id: $rid})-[:PROPOSES]->(s:Structure)<-[:CONCERNS]-(f:Finding)<-[:RAISED]-(r) "
        "OPTIONAL MATCH (s)-[:LISTED_IN]->(d:Document) "
        "RETURN s.entity_id AS entity_id, s.label AS label, s.chainage AS chainage, count(DISTINCT f) AS findings, "
        "       count(DISTINCT d) AS documents "
        "ORDER BY findings DESC, chainage LIMIT 15",
        rid=review_id,
    )
    return {"documents": documents, "structures": structures}


def structure_trace(review_id: str, entity_id: str) -> dict[str, Any] | None:
    rows_ = _read(
        "MATCH (r:Review {id: $rid})-[:PROPOSES]->(s:Structure {entity_id: $eid}) "
        "OPTIONAL MATCH (s)-[l:LISTED_IN]->(d:Document) "
        "WITH r, s, collect(CASE WHEN d IS NULL THEN NULL ELSE {doc_id: d.doc_id, name: d.name, page: l.page, sheet: l.sheet, "
        "     row: l.row, span: l.span, chainage: l.chainage} END) AS listed "
        "OPTIONAL MATCH (r)-[:RAISED]->(f:Finding)-[:CONCERNS]->(s) "
        "WITH r, s, listed, collect(CASE WHEN f IS NULL THEN NULL ELSE {id: f.oid, check_id: f.check_id, severity: f.severity, "
        "     title: f.title, status: f.status} END) AS findings "
        "OPTIONAL MATCH (r)-[:CROSSES]->(x:Crossing)-[:SERVED_BY]->(s) "
        "RETURN s.label AS label, s.type AS type, s.chainage AS chainage, s.scope AS scope, listed, findings, "
        "       collect(CASE WHEN x IS NULL THEN NULL ELSE {kind: x.kind, subtype: x.subtype, name: x.name, chainage: x.chainage} END) AS crossings",
        rid=review_id, eid=entity_id,
    )
    return rows_[0] if rows_ else None


def review_network(review_id: str, limit: int = 160) -> dict[str, Any]:
    """Nodes and relationships of one review, for drawing: documents, findings, checks and the structures they concern."""
    found = _read(
        "MATCH (r:Review {id: $rid})-[:RAISED]->(f:Finding) "
        "WITH r, f ORDER BY CASE f.severity WHEN 'critical' THEN 0 WHEN 'major' THEN 1 WHEN 'minor' THEN 2 ELSE 3 END LIMIT $limit "
        "OPTIONAL MATCH (f)-[:CITES]->(d:Document) "
        "OPTIONAL MATCH (f)-[:FAILS]->(c:Check) "
        "OPTIONAL MATCH (f)-[:CONCERNS]->(s:Structure) "
        "RETURN f.oid AS id, f.title AS title, f.severity AS severity, f.check_id AS check_id, f.status AS status, "
        "       collect(DISTINCT d.doc_id) AS docs, collect(DISTINCT {id: s.entity_id, label: s.label, chainage: s.chainage}) AS structures",
        rid=review_id, limit=limit,
    )
    docs = _read(
        "MATCH (r:Review {id: $rid})-[:INCLUDES]->(d:Document) RETURN d.doc_id AS id, d.name AS name, d.kind AS kind",
        rid=review_id,
    )
    nodes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, str]] = []
    for d in docs:
        nodes[f"d:{d['id']}"] = {"id": f"d:{d['id']}", "type": "document", "label": d["name"], "ref": d["id"]}
    for f in found:
        fid = f"f:{f['id']}"
        nodes[fid] = {"id": fid, "type": "finding", "label": f["title"], "ref": f["id"], "severity": f["severity"], "status": f["status"]}
        cid = f"c:{f['check_id']}"
        nodes.setdefault(cid, {"id": cid, "type": "check", "label": f["check_id"], "ref": f["check_id"]})
        edges.append({"from": fid, "to": cid, "type": "FAILS"})
        for doc in f["docs"]:
            if f"d:{doc}" in nodes:
                edges.append({"from": fid, "to": f"d:{doc}", "type": "CITES"})
        for s in f["structures"]:
            if s.get("id"):
                sid = f"s:{s['id']}"
                nodes.setdefault(sid, {"id": sid, "type": "structure", "label": s["label"], "ref": s["id"], "chainage": s["chainage"]})
                edges.append({"from": fid, "to": sid, "type": "CONCERNS"})
    return {"nodes": list(nodes.values()), "edges": edges}
