"""Ask the review graph a question in plain words, in English or an Indian language.

A question goes one of two ways:

- A **suggested question** runs a fixed Cypher query. No model is involved.
- A **free question** is turned into Cypher by the language model (Sarvam
  ``sarvam-105b`` by default, see ``llm.py``), given the graph schema.

The query runs only if it reads: it must not contain a writing clause or a
procedure call, it runs in a read-only transaction with a time limit, and it
returns at most 100 rows. The rows are shown as they are. A one-paragraph
answer is then drafted from the rows and kept only if every number in it is in
the rows or the question; otherwise the answer is the row count.
"""

from __future__ import annotations

import json
import re
from typing import Any

from . import graph, lang, llm

MAX_ROWS = 100
TIMEOUT_S = 8.0

SCHEMA = """Nodes and properties:
(:Project {id, name, nh_number, consultant})
(:Consultant {name})
(:Review {id, revision, label, generated_at, total})
(:Document {key, doc_id, name, kind, kind_label, format, pages, records})
(:Finding {key, oid, project_id, check_id, category, severity, title, chainage, status})
  category is one of arithmetic, cross_document, code, completeness, ground
  severity is one of critical, major, minor, advisory
  status is one of pending_review, accepted, rejected, referred
  chainage is in metres along the road (km 12.5 is 12500)
  cost_low, cost_high: rupees an omitted structure would cost at the DPR's own rates (null if none); 1 crore = 10000000
  reply_position: the consultant's reply, one of complied, partly_complied, not_agreed, clarified (null if none)
  reply_to_revision: the revision the reply answered
(:Check {id, category})
(:Clause {ref, text, status})
(:Structure {key, entity_id, type, label, scope, chainage})
  type examples: minor_bridge, major_bridge, box_culvert, pipe_culvert, vup, lvup, svup, rob, rub, flyover
(:Crossing {key, kind, subtype, name, chainage, status, lat, lon})
  kind is waterway, railway or road; status is provided, missing or not_checked

Relationships:
(:Consultant)-[:PREPARED]->(:Project)
(:Project)-[:HAS_REVIEW]->(:Review)
(:Review)-[:INCLUDES]->(:Document)
(:Review)-[:RAISED]->(:Finding)
(:Finding)-[:FAILS]->(:Check)
(:Finding)-[:UNDER]->(:Clause)
(:Finding)-[:CITES {page, sheet, cell, row, value}]->(:Document)
(:Review)-[:PROPOSES]->(:Structure)
(:Structure)-[:LISTED_IN {page, sheet, row, span, chainage}]->(:Document)
(:Finding)-[:CONCERNS]->(:Structure)
(:Review)-[:CROSSES]->(:Crossing)
(:Crossing)-[:SERVED_BY]->(:Structure)
A Finding is shared by every review of its project that raised it."""

SYSTEM = (
    "You write one read-only Cypher query for Neo4j that answers a question about highway DPR reviews.\n"
    + SCHEMA
    + "\n\nRules:\n"
    "- Only MATCH, OPTIONAL MATCH, WHERE, WITH, UNWIND, RETURN, ORDER BY, SKIP and LIMIT. Never create, merge, set, delete, remove, load or call anything.\n"
    "- When a review is given, start from (r:Review {id: $review}). Do not invent ids.\n"
    "- Return named columns with readable aliases, at most 100 rows.\n"
    "- The question may be in an Indian language; the query uses the English values above.\n"
    "- Reply with the query only, in a ```cypher block."
)

ANSWER_SYSTEM = (
    "You state the answer to a question from the rows a database returned. One short paragraph, at most 70 words. "
    "Use only the rows. Do not add any number that is not in the rows or the question. "
    "If the rows are empty, say that nothing was found. Reply in {language}."
)

SUGGESTIONS: list[dict[str, Any]] = [
    {
        "id": "serious-by-document",
        "question": "Which documents hold the critical and major findings?",
        "scope": "review",
        "cypher": (
            "MATCH (r:Review {id: $review})-[:RAISED]->(f:Finding)-[:CITES]->(d:Document)<-[:INCLUDES]-(r) "
            "WHERE f.severity IN ['critical', 'major'] "
            "RETURN d.name AS document, count(DISTINCT f) AS findings, "
            "sum(CASE WHEN f.severity = 'critical' THEN 1 ELSE 0 END) AS critical "
            "ORDER BY findings DESC"
        ),
    },
    {
        "id": "structures-many-findings",
        "question": "Which structures have more than one finding?",
        "scope": "review",
        "cypher": (
            "MATCH (r:Review {id: $review})-[:PROPOSES]->(s:Structure)<-[:CONCERNS]-(f:Finding)<-[:RAISED]-(r) "
            "WITH s, count(DISTINCT f) AS findings, collect(DISTINCT f.check_id) AS checks WHERE findings > 1 "
            "RETURN s.label AS structure, s.chainage AS chainage_m, findings, checks ORDER BY findings DESC, chainage_m"
        ),
    },
    {
        "id": "crossings-missing",
        "question": "Which crossings on the ground have no structure in the DPR?",
        "scope": "review",
        "cypher": (
            "MATCH (r:Review {id: $review})-[:CROSSES]->(x:Crossing {status: 'missing'}) "
            "RETURN x.kind AS kind, x.subtype AS subtype, x.name AS name, x.chainage AS chainage_m, x.lat AS lat, x.lon AS lon "
            "ORDER BY chainage_m"
        ),
    },
    {
        "id": "carried-over",
        "question": "Which findings were carried over from the previous submission?",
        "scope": "review",
        "cypher": (
            "MATCH (p:Project)-[:HAS_REVIEW]->(r:Review {id: $review})-[:RAISED]->(f:Finding) "
            "MATCH (p)-[:HAS_REVIEW]->(earlier:Review)-[:RAISED]->(f) WHERE earlier.revision < r.revision "
            "RETURN f.check_id AS check, f.severity AS severity, f.title AS finding, f.status AS decision, "
            "collect(DISTINCT earlier.revision) AS also_in_revisions ORDER BY severity, check"
        ),
    },
    {
        "id": "pending-critical",
        "question": "Which critical findings still wait for a decision?",
        "scope": "review",
        "cypher": (
            "MATCH (r:Review {id: $review})-[:RAISED]->(f:Finding {severity: 'critical', status: 'pending_review'}) "
            "RETURN f.check_id AS check, f.title AS finding, f.chainage AS chainage_m ORDER BY chainage_m"
        ),
    },
    {
        "id": "clauses-unverified",
        "question": "Which findings rely on a clause that is still to be verified?",
        "scope": "review",
        "cypher": (
            "MATCH (r:Review {id: $review})-[:RAISED]->(f:Finding)-[:UNDER]->(k:Clause {status: 'to_verify'}) "
            "RETURN k.ref AS clause, count(f) AS findings, collect(f.title)[..3] AS examples ORDER BY findings DESC"
        ),
    },
    {
        "id": "costly-omissions",
        "question": "Which crossings without a structure would cost most to add later?",
        "scope": "review",
        "cypher": (
            "MATCH (r:Review {id: $review})-[:RAISED]->(f:Finding) WHERE f.cost_high IS NOT NULL "
            "RETURN f.title AS finding, f.chainage AS chainage_m, round(f.cost_low / 1e5) / 100 AS from_crore, "
            "round(f.cost_high / 1e5) / 100 AS to_crore ORDER BY to_crore DESC"
        ),
    },
    {
        "id": "claims-not-borne-out",
        "question": "Which findings did the consultant reply as complied that are still found?",
        "scope": "review",
        "cypher": (
            "MATCH (r:Review {id: $review})-[:RAISED]->(f:Finding {reply_position: 'complied'}) "
            "WHERE f.reply_to_revision < r.revision "
            "RETURN f.check_id AS check, f.severity AS severity, f.title AS finding, f.reply_to_revision AS replied_to_revision "
            "ORDER BY severity, check"
        ),
    },
    {
        "id": "consultant-repeats",
        "question": "Which checks fail on more than one project of the same consultant?",
        "scope": "all",
        "cypher": (
            "MATCH (c:Consultant)-[:PREPARED]->(p:Project)-[:HAS_REVIEW]->(:Review)-[:RAISED]->(f:Finding)-[:FAILS]->(k:Check) "
            "WITH c, k, count(DISTINCT p) AS projects, count(DISTINCT f) AS findings WHERE projects > 1 "
            "RETURN c.name AS consultant, k.id AS check, projects, findings ORDER BY projects DESC, findings DESC"
        ),
    },
]

_WRITE = re.compile(
    r"\b(CREATE|MERGE|DELETE|DETACH|SET|REMOVE|DROP|LOAD|FOREACH|CALL|ALTER|GRANT|REVOKE|DENY)\b",
    re.I,
)
_STRING = re.compile(r"'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"")


class AskError(RuntimeError):
    """The question could not be answered; the message says why, in plain words."""


def suggestions(review_id: str | None) -> list[dict[str, str]]:
    return [
        {"id": s["id"], "question": s["question"], "scope": s["scope"]}
        for s in SUGGESTIONS
        if review_id or s["scope"] == "all"
    ]


def extract_cypher(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    block = re.search(r"```(?:cypher)?\s*(.*?)```", text, flags=re.S | re.I)
    return (block.group(1) if block else text).strip().rstrip(";").strip()


def check_read_only(cypher: str) -> str:
    """The query, with a row limit, if it only reads. Raises AskError otherwise."""
    if not cypher:
        raise AskError("No query was written for the question.")
    if ";" in cypher:
        raise AskError("Only one query may run.")
    bare = _STRING.sub("''", cypher)  # words inside string values do not count
    bare = re.sub(r"//[^\n]*", "", bare)
    word = _WRITE.search(bare)
    if word:
        raise AskError(f"The query was refused: it contains {word.group(1).upper()}, and only reading is allowed.")
    if not re.match(r"^\s*(OPTIONAL\s+MATCH|MATCH|WITH|UNWIND)\b", bare, re.I):
        raise AskError("The query was refused: it must start with MATCH.")
    if not re.search(r"\bRETURN\b", bare, re.I):
        raise AskError("The query was refused: it returns nothing.")
    if not re.search(r"\bLIMIT\s+\d+\s*$", bare, re.I):
        cypher = f"{cypher}\nLIMIT {MAX_ROWS}"
    return cypher


def _plain(value: Any) -> Any:
    if isinstance(value, float):
        return round(value, 2)
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if value is None or isinstance(value, (str, int, bool)):
        return value
    return str(value)


def run_read(cypher: str, params: dict[str, Any]) -> tuple[list[str], list[list[Any]]]:
    import neo4j
    from neo4j import unit_of_work

    @unit_of_work(timeout=TIMEOUT_S, metadata={"app": "dharatal-ask"})
    def work(tx):
        result = tx.run(cypher, parameters=params)
        keys = list(result.keys())
        rows = [[_plain(record[k]) for k in keys] for record in result.fetch(MAX_ROWS)]
        return keys, rows

    try:
        with graph.driver().session(database=graph._database(), default_access_mode=neo4j.READ_ACCESS) as session:
            return session.execute_read(work)
    except graph.GraphError:
        raise
    except neo4j.exceptions.Neo4jError as exc:
        raise AskError(f"The graph refused the query: {(exc.message or exc.code or '')[:200]}") from exc


def _chat(system: str, user: str) -> str:
    end = llm._endpoint()
    if end is None:
        raise AskError("No language model is configured, so only the suggested questions can be asked.")
    import httpx

    base, key, model, extra = end
    try:
        response = httpx.post(
            base.rstrip("/") + "/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={"model": model, "temperature": 0, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}], **extra},
            timeout=90.0,
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"] or ""
    except httpx.HTTPError as exc:
        raise AskError(f"The language model did not answer ({type(exc).__name__}).") from exc


def _write_query(question: str, review_id: str | None, error: str | None = None, previous: str | None = None) -> str:
    user = f"Question: {question}\n" + (f"Review id is given as $review.\n" if review_id else "No review is given; answer across all projects.\n")
    if error:
        user += f"\nYour previous query failed.\nQuery:\n{previous}\nError: {error}\nWrite a corrected query."
    return extract_cypher(_chat(SYSTEM, user))


def _answer(question: str, columns: list[str], rows: list[list[Any]], language: str) -> dict[str, Any]:
    shown = rows[:40]
    facts = f"Question: {question}\nColumns: {json.dumps(columns, ensure_ascii=False)}\nRows ({len(rows)}):\n" + "\n".join(
        json.dumps(r, ensure_ascii=False) for r in shown
    )
    fallback = f"{len(rows)} row{'s' if len(rows) != 1 else ''} found." if rows else "Nothing was found."
    if not llm.configured():
        return {"text": fallback, "accepted": False, "reason": "No language model: the rows are shown as they are."}
    try:
        text = re.sub(r"<think>.*?</think>", "", _chat(ANSWER_SYSTEM.format(language=language), facts), flags=re.S).strip()
    except AskError as exc:
        return {"text": fallback, "accepted": False, "reason": str(exc)}
    allowed = set(lang.numbers(facts)) | {str(len(rows))}
    extra = sorted(set(lang.numbers(text)) - allowed)
    if extra or not text:
        return {"text": fallback, "accepted": False, "reason": f"The drafted answer was set aside: it had number(s) not in the rows ({', '.join(extra[:5])})."}
    return {"text": text, "accepted": True, "reason": "Every number in the answer is in the rows."}


def ask(question: str = "", review_id: str | None = None, suggestion: str | None = None, language_code: str = "en-IN") -> dict[str, Any]:
    """Answer a question about the graph; see the module docstring for the safeguards."""
    language = lang.LANGUAGES.get(language_code, "English")
    params: dict[str, Any] = {"review": review_id}
    if suggestion:
        found = next((s for s in SUGGESTIONS if s["id"] == suggestion), None)
        if found is None or (found["scope"] == "review" and not review_id):
            raise AskError("Unknown suggested question.")
        question, cypher, source = found["question"], found["cypher"], "suggested"
        cypher = check_read_only(cypher)
        columns, rows = run_read(cypher, params)
    else:
        question = (question or "").strip()
        if not question:
            raise AskError("Ask a question.")
        if len(question) > 500:
            raise AskError("The question is too long (500 characters at most).")
        source = "model"
        cypher = check_read_only(_write_query(question, review_id))
        try:
            columns, rows = run_read(cypher, params)
        except AskError as first:
            cypher = check_read_only(_write_query(question, review_id, str(first), cypher))
            columns, rows = run_read(cypher, params)
    answer = _answer(question, columns, rows, language)
    return {
        "question": question,
        "source": source,
        "cypher": cypher,
        "columns": columns,
        "rows": rows,
        "truncated": len(rows) >= MAX_ROWS,
        "answer": answer["text"],
        "answer_accepted": answer["accepted"],
        "answer_note": answer["reason"],
        "note": "Read-only query on the review graph. The rows are the answer; the sentence is a machine summary.",
    }
