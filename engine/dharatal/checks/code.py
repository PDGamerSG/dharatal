"""Evaluates the rule pack (IRC / MoRTH limits) against extracted values."""

from __future__ import annotations

import ast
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
    return env


def _applies(rule: dict[str, Any], ctx: ReviewContext) -> bool:
    for key, allowed in (rule.get("applies") or {}).items():
        value = ctx.particulars.get(key)
        if value is None:
            continue
        if value not in allowed:
            return False
    return True


def code_compliance(ctx: ReviewContext) -> None:
    pack = ctx.rule_pack or load_rules()
    assumed_terrain = ctx.particulars.get("terrain_assumed", False)
    for rule in pack["rules"]:
        run = ctx.start(rule["id"], rule["title"], "code")
        if not _applies(rule, ctx):
            run.skipped_reason = "Not applicable to this project (terrain or lane configuration)."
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
            evidence = [ev(a.replace("_", " ").capitalize(), rec, a if a != "length" else "span_text") for a in attrs]
            if rule["target"] != "param" and not rec.sources.get(attrs[0] if attrs[0] != "length" else "span_text"):
                evidence = [ev("Row as printed", rec)]
            chainage = rec.get("chainage") or rec.get("ch_from")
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
