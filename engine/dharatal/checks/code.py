"""Evaluates the rule pack (IRC / MoRTH limits) against extracted values."""

from __future__ import annotations

import ast
import re
import operator
from typing import Any

from ..extract.lexicon import load_pack
from ..models import Record, Requirement
from .base import ReviewContext, ev, fmt, km

_BIN = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Pow: operator.pow, ast.Mod: operator.mod,
}
_CMP = {
    ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge,
    ast.Eq: operator.eq, ast.NotEq: operator.ne,
}
_FUNCS = {"abs": abs, "min": min, "max": max, "round": round}


def safe_eval(expr: str, env: dict[str, Any]) -> Any:
    """Evaluate a rule expression. Only arithmetic, comparisons and and/or/not are allowed."""

    def visit(node: ast.AST) -> Any:
        if isinstance(node, ast.Expression):
            return visit(node.body)
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            if node.id not in env:
                raise KeyError(node.id)
            return env[node.id]
        if isinstance(node, ast.BinOp) and type(node.op) in _BIN:
            return _BIN[type(node.op)](visit(node.left), visit(node.right))
        if isinstance(node, ast.UnaryOp):
            if isinstance(node.op, ast.USub):
                return -visit(node.operand)
            if isinstance(node.op, ast.Not):
                return not visit(node.operand)
        if isinstance(node, ast.BoolOp):
            values = [visit(v) for v in node.values]
            return all(values) if isinstance(node.op, ast.And) else any(values)
        if isinstance(node, ast.Compare):
            left = visit(node.left)
            for op, right_node in zip(node.ops, node.comparators):
                right = visit(right_node)
                if type(op) not in _CMP or not _CMP[type(op)](left, right):
                    return False
                left = right
            return True
        if isinstance(node, ast.IfExp):
            return visit(node.body) if visit(node.test) else visit(node.orelse)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS:
            return _FUNCS[node.func.id](*[visit(a) for a in node.args])
        raise ValueError(f"Expression not allowed in a rule: {ast.dump(node)[:80]}")

    return visit(ast.parse(expr, mode="eval"))


def load_rules(name: str = "irc_nh_core.yaml") -> dict[str, Any]:
    return load_pack(name)


def _env(rec: Record) -> dict[str, Any]:
    env = {k: v for k, v in rec.attrs.items() if not k.startswith("_")}
    length = rec.get("total_length_m") or rec.get("span_total_m")
    if length is not None:
        env["length"] = length
    if rec.get("pipe_dia_m") is not None:
        env["pipe_dia_mm"] = int(round(rec.get("pipe_dia_m") * 1000))
    return env


_EDITION = re.compile(r"\bIRC[:\s][A-Z:\s]*\d+[-:](\d{4})\b")


def in_force_from(rule: dict[str, Any]) -> str | None:
    """First date the rule's clause is in force: an explicit ``in_force.from``, else the January of the earliest
    edition year among the codes the clause cites (a rule citing two codes holds as soon as either is issued)."""
    explicit = (rule.get("in_force") or {}).get("from")
    if explicit:
        return str(explicit)
    years = [int(y) for y in _EDITION.findall(str(rule.get("clause", {}).get("code", "")))]
    return f"{min(years)}-01-01" if years else None


def in_force_to(rule: dict[str, Any]) -> str | None:
    value = (rule.get("in_force") or {}).get("to")
    return str(value) if value else None


def not_in_force(rule: dict[str, Any], dpr_date: str | None) -> str | None:
    """Why the rule does not bind a DPR of this date (YYYY-MM-DD), or None when it does or the date is unknown."""
    if not dpr_date:
        return None
    explicit = (rule.get("in_force") or {}).get("from")
    start, end = in_force_from(rule), in_force_to(rule)
    if start and explicit and dpr_date < start:
        return f"Not in force on the DPR's date ({dpr_date}): applies from {start}."
    if start and not explicit and dpr_date[:4] < start[:4]:
        # An edition known only by its year binds DPRs dated in that year or later.
        return f"Not in force on the DPR's date ({dpr_date}): {rule['clause']['code']} was issued in {start[:4]}."
    if end and dpr_date > end:
        return f"Not in force on the DPR's date ({dpr_date}): replaced on {end}."
    return None


def _applies(rule: dict[str, Any], ctx: ReviewContext) -> bool:
    for key, allowed in (rule.get("applies") or {}).items():
        value = ctx.particulars.get(key)
        if value is None:
            continue
        if value not in allowed:
            return False
    return True


_DEVIATION = re.compile(r"deviat|absolute\s+minimum|relax", re.I)


def declared_deviations(ctx: ReviewContext) -> list[tuple[float, float, Record]]:
    """Stretches that the schedules list as a deviation from the manual, in design chainage."""
    out = []
    for r in ctx.of_kind("segment"):
        if r.is_total or r.doc_kind not in ("schedule_d", "schedule_b"):
            continue
        src = r.src()
        if not _DEVIATION.search(" ".join(filter(None, [src.caption, r.group]))):
            continue
        a, b = ctx.pos(r, "design", "ch_from"), ctx.pos(r, "design", "ch_to")
        if a is not None and b is not None and b > a:
            out.append((a, b, r))
    return out


def code_compliance(ctx: ReviewContext) -> None:
    pack = ctx.rule_pack or load_rules()
    assumed_terrain = ctx.particulars.get("terrain_assumed", False)
    deviations = declared_deviations(ctx)
    ctx.particulars["declared_deviations"] = len(deviations)
    for rule in pack["rules"]:
        run = ctx.start(rule["id"], rule["title"], "code")
        if not _applies(rule, ctx):
            run.skipped_reason = "Not applicable to this project (terrain or lane configuration)."
            continue
        dated = not_in_force(rule, ctx.particulars.get("dpr_date"))
        if dated:
            run.skipped_reason = dated
            continue
        if rule["target"] == "param":
            pool = [r for r in ctx.of_kind("param") if r.get("name") == rule["param"]]
        else:
            pool = ctx.of_kind(rule["target"])
        clause = rule["clause"]
        requirement = Requirement(
            ref=f"{clause['code']}, {clause['ref']}",
            text=clause["text"],
            basis="code",
            status=rule.get("status", "to_verify"),
            rule_id=rule["id"],
        )
        seen_values: set[Any] = set()
        for rec in pool:
            if rule["target"] == "structure" and rec.scope == "existing":
                continue
            env = _env(rec)
            if any(k not in env for k in rule.get("need", [])):
                continue
            if rule["target"] in ("curve", "vcurve", "gradient"):
                at = ctx.pos(rec, "design") if rec.get("chainage") is not None else ctx.pos(rec, "design", "ch_from")
                # True when a schedule lists this place as a deviation from the manual.
                env["declared"] = at is not None and any(a - 1.0 <= at <= b + 1.0 for a, b, _ in deviations)
            try:
                if rule.get("where") and not safe_eval(rule["where"], env):
                    continue
                passed = bool(safe_eval(rule["test"], env))
            except KeyError:
                continue
            run.examined += 1
            if passed:
                continue
            if rule["target"] == "param":
                # One observation per distinct failing value, not one per mention.
                if env["value"] in seen_values:
                    continue
                seen_values.add(env["value"])
            shown = dict(env)
            for k in ("chainage", "ch_from", "ch_to"):
                if k in shown:
                    shown[k] = km(shown[k])
            for k, v in list(shown.items()):
                if isinstance(v, float):
                    shown[k] = fmt(v, 2)
            message = rule["message"].format_map(_Missing(shown))
            attrs = rule.get("need") or ["value"]
            labels = rule.get("labels") or {}
            evidence = [ev(labels.get(a) or a.replace("_", " ").capitalize(), rec, a if a != "length" else "span_text")
                        for a in attrs]
            if rule["target"] != "param" and not rec.sources.get(attrs[0] if attrs[0] != "length" else "span_text"):
                evidence = [ev("Row as printed", rec)]
            if rec.get("chainage") is not None:
                chainage = ctx.pos(rec, "design")
            elif rec.get("ch_from") is not None:
                chainage = ctx.pos(rec, "design", "ch_from")
            else:
                chainage = None
            if rule["target"] == "structure":
                # One observation per structure, however many documents repeat it.
                key = [rec.get("type"), round(chainage or 0, -1)]
                for e in evidence:
                    e.label = f"{e.label} in {rec.doc_name}"
            else:
                key = [rec.doc_id, rec.ltable, rec.row, rec.get("name"), env.get("value")]
            ctx.flag(
                run,
                key=key,
                severity=rule["severity"],
                title=message,
                detail=message
                + (" Terrain was not stated by the officer and is taken as plain and rolling." if assumed_terrain and rule.get("applies", {}).get("terrain") else ""),
                evidence=evidence,
                requirement=requirement,
                action=rule["action"],
                subject=rule["title"],
                chainage=chainage,
                confidence=0.75 if assumed_terrain and rule.get("applies", {}).get("terrain") else 0.95,
            )


class _Missing(dict):
    def __missing__(self, key: str) -> str:
        return "-"


ALL = [code_compliance]
