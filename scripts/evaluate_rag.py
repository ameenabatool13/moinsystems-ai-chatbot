"""Day 3 Step 6 / Day 8 task 8.3: measure retrieval quality and pick the threshold.

Needs REAL embeddings and an ingested database, so run it after:
  EMBEDDING_PROVIDER=local (or openai) in .env, then python -m scripts.ingest_rag
The retrieval evaluation does not call the chat LLM, so no LLM key is needed.

Usage (from the repo root, with .venv active):
  python -m scripts.evaluate_rag
  python -m scripts.evaluate_rag --eval-file data/MoinSystems_RAG_Dataset_v2.xlsx   (reads the original workbook instead)

Outputs docs/rag_evaluation_report.md and docs/rag_evaluation_results.csv.
The retriever is only read from, nothing is written to the database.
"""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

DEFAULT_EVAL_FILE = Path("eval/rag_eval_approved.jsonl")
DEFAULT_EXTRA = Path("eval/rag_eval_extra.jsonl")
DEFAULT_ALIASES = Path("eval/rag_eval_aliases.json")
EVAL_SHEET = "RAG_Evaluation"
SWEEP = [round(0.10 + 0.05 * i, 2) for i in range(17)]  # 0.10 .. 0.90 (local models often score higher than OpenAI)

# Records the lead has not confirmed yet. Reported separately, never hidden.
CRM_WORDING_RECORDS = {"phase2_pricing_001", "phase2_lead_capture_001", "phase2_email_001"}
SOURCE_GAP_RECORDS = {"phase2_portfolio_001", "phase2_techstack_001"}


@dataclass
class EvalCase:
    id: str
    query: str
    expected: str | None  # None means the question is out of scope
    kind: str = "approved"
    history: list[dict] = field(default_factory=list)
    expected_intent: str | None = None


@dataclass
class EvalResult:
    case: EvalCase
    ranked: list[tuple[str, float]]  # (record_id, score), best first
    acceptable: set[str]

    @property
    def out_of_scope(self) -> bool:
        return self.case.expected is None

    @property
    def top_score(self) -> float:
        return self.ranked[0][1] if self.ranked else 0.0

    def rank_of(self, ids: set[str]) -> int | None:
        for position, (record_id, _) in enumerate(self.ranked, start=1):
            if record_id in ids:
                return position
        return None

    @property
    def strict_rank(self) -> int | None:
        return self.rank_of({self.case.expected}) if self.case.expected else None

    @property
    def topic_rank(self) -> int | None:
        return self.rank_of(self.acceptable) if self.case.expected else None

    def answerable_at(self, threshold: float) -> bool:
        """True if an acceptable record scores at or above the threshold."""
        return any(rid in self.acceptable and score >= threshold for rid, score in self.ranked)

    def anything_kept_at(self, threshold: float) -> bool:
        return any(score >= threshold for _, score in self.ranked)


def _cases_from_jsonl(path: Path, default_kind: str) -> list[EvalCase]:
    cases = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        data = json.loads(line)
        cases.append(
            EvalCase(
                id=data["id"],
                query=data["query"],
                expected=data.get("expected"),
                kind=data.get("kind", default_kind),
                history=data.get("history", []),
                expected_intent=data.get("expected_intent"),
            )
        )
    return cases


def load_approved_cases(path: Path) -> list[EvalCase]:
    if path.suffix.lower() == ".jsonl":
        return _cases_from_jsonl(path, "approved")
    import openpyxl

    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    if EVAL_SHEET not in workbook.sheetnames:
        raise SystemExit(f"Sheet {EVAL_SHEET!r} not found in {path}. Sheets: {workbook.sheetnames}")
    rows = workbook[EVAL_SHEET].iter_rows(values_only=True)
    header = [str(c).strip() if c is not None else "" for c in next(rows)]
    needed = ["ID", "Query", "Expected Record"]
    missing = [name for name in needed if name not in header]
    if missing:
        raise SystemExit(f"Missing columns {missing} in {EVAL_SHEET}. Found: {header}")
    col = {name: header.index(name) for name in header if name}
    cases = []
    for row in rows:
        query = row[col["Query"]] if col["Query"] < len(row) else None
        if not query or not str(query).strip():
            continue  # the sheet has hundreds of empty trailing rows
        expected = row[col["Expected Record"]]
        cases.append(
            EvalCase(
                id=str(row[col["ID"]]).strip(),
                query=str(query).strip(),
                expected=str(expected).strip() if expected else None,
                kind="approved",
                expected_intent=(
                    str(row[col["Expected Intent"]]).strip()
                    if "Expected Intent" in col and row[col["Expected Intent"]]
                    else None
                ),
            )
        )
    return cases


def load_extra_cases(path: Path) -> list[EvalCase]:
    if not path.exists():
        return []
    return _cases_from_jsonl(path, "extra")


def load_aliases(path: Path) -> dict[str, list[str]]:
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if not k.startswith("_")}


def evaluate(
    cases: list[EvalCase],
    retrieve_fn: Callable[..., list[tuple[str, float]]],
    aliases: dict[str, list[str]],
    top_k: int = 5,
) -> list[EvalResult]:
    """retrieve_fn(query, history, top_k) -> [(record_id, score), ...] best first."""
    results = []
    for case in cases:
        ranked = retrieve_fn(case.query, case.history, top_k)
        acceptable = {case.expected, *aliases.get(case.expected, [])} if case.expected else set()
        results.append(EvalResult(case=case, ranked=ranked, acceptable=acceptable))
    return results


def _pct(part: int, whole: int) -> str:
    return f"{100 * part / whole:.0f}%" if whole else "n/a"


def summarize(results: list[EvalResult], current_threshold: float) -> dict:
    scoped = [r for r in results if not r.out_of_scope]
    oos = [r for r in results if r.out_of_scope]

    def hits(rs, attr, k):
        return sum(1 for r in rs if (getattr(r, attr) or 99) <= k)

    sweep = []
    for t in SWEEP:
        kept = sum(1 for r in scoped if r.answerable_at(t))
        rejected = sum(1 for r in oos if not r.anything_kept_at(t))
        sweep.append(
            {
                "threshold": t,
                "in_scope_kept": kept,
                "in_scope_total": len(scoped),
                "out_scope_rejected": rejected,
                "out_scope_total": len(oos),
            }
        )

    def recommend():
        # Highest threshold that still keeps >= 95% of in-scope questions answerable,
        # then check how many out-of-scope questions it rejects.
        ok = [s for s in sweep if s["in_scope_total"] and s["in_scope_kept"] / s["in_scope_total"] >= 0.95]
        return max(ok, key=lambda s: s["threshold"]) if ok else None

    return {
        "n_scoped": len(scoped),
        "n_oos": len(oos),
        "strict_top1": hits(scoped, "strict_rank", 1),
        "strict_top3": hits(scoped, "strict_rank", 3),
        "strict_top5": hits(scoped, "strict_rank", 5),
        "topic_top1": hits(scoped, "topic_rank", 1),
        "topic_top3": hits(scoped, "topic_rank", 3),
        "topic_top5": hits(scoped, "topic_rank", 5),
        "current_threshold": current_threshold,
        "current_kept": sum(1 for r in scoped if r.answerable_at(current_threshold)),
        "current_rejected": sum(1 for r in oos if not r.anything_kept_at(current_threshold)),
        "sweep": sweep,
        "recommended": recommend(),
    }


def render_report(results: list[EvalResult], summary: dict, dataset_note: str) -> str:
    s = summary
    n, o = s["n_scoped"], s["n_oos"]
    lines = [
        "# RAG retrieval evaluation",
        "",
        dataset_note,
        "",
        "## Headline numbers",
        "",
        f"In-scope questions: {n}. Out-of-scope questions: {o}.",
        "",
        "| Measure | Top 1 | Top 3 | Top 5 |",
        "|---|---|---|---|",
        f"| Strict (the one approved record) | {_pct(s['strict_top1'], n)} | {_pct(s['strict_top3'], n)} | {_pct(s['strict_top5'], n)} |",
        f"| Topic level (approved record or a same-topic record) | {_pct(s['topic_top1'], n)} | {_pct(s['topic_top3'], n)} | {_pct(s['topic_top5'], n)} |",
        "",
        "Strict is the SRS measure. Topic level exists because the dataset has overlapping records",
        "(for example service_007, faq_006 and service_detail_007 all describe AI chatbots), so a correct",
        "answer can come from a sibling record. The topic groups are a draft in eval/rag_eval_aliases.json",
        "and need lead review.",
        "",
        f"At the current threshold ({s['current_threshold']}): {s['current_kept']}/{n} in-scope questions keep a",
        f"relevant record, and {s['current_rejected']}/{o} out-of-scope questions return no context.",
        "",
        "## Threshold sweep",
        "",
        "| Threshold | In-scope answerable | Out-of-scope rejected |",
        "|---|---|---|",
    ]
    for row in s["sweep"]:
        lines.append(
            f"| {row['threshold']:.2f} | {row['in_scope_kept']}/{row['in_scope_total']} "
            f"({_pct(row['in_scope_kept'], row['in_scope_total'])}) | "
            f"{row['out_scope_rejected']}/{row['out_scope_total']} "
            f"({_pct(row['out_scope_rejected'], row['out_scope_total'])}) |"
        )
    rec = s["recommended"]
    lines += [""]
    if rec:
        lines.append(
            f"Suggested starting point: the highest threshold that keeps at least 95% of in-scope questions "
            f"answerable is **{rec['threshold']:.2f}** (rejects {rec['out_scope_rejected']}/{rec['out_scope_total']} "
            "out-of-scope). This is a suggestion from a small set. Review the failures below before changing "
            "RETRIEVAL_MIN_SCORE."
        )
    else:
        lines.append("No threshold keeps 95% of in-scope questions answerable. Fix retrieval before tuning the threshold.")

    lines += ["", "## Failures", ""]
    strict_fail = [r for r in results if not r.out_of_scope and (r.strict_rank is None or r.strict_rank > 5)]
    topic_fail = [r for r in results if not r.out_of_scope and (r.topic_rank is None or r.topic_rank > 5)]
    lines.append(f"Not in top 5 (strict): {len(strict_fail)}. Not in top 5 (topic level): {len(topic_fail)}.")
    lines.append("")
    for r in strict_fail:
        top3 = ", ".join(f"{rid} ({sc:.2f})" for rid, sc in r.ranked[:3])
        lines.append(f"- {r.case.id} [{r.case.kind}] \"{r.case.query}\" expected {r.case.expected}; got {top3}")

    lines += ["", "## Out-of-scope questions (top score should be below the threshold)", ""]
    for r in results:
        if r.out_of_scope:
            flag = "REJECTED" if not r.anything_kept_at(s["current_threshold"]) else "LEAKS CONTEXT"
            best = f"{r.ranked[0][0]} ({r.top_score:.2f})" if r.ranked else "none"
            lines.append(f"- {r.case.id} \"{r.case.query}\": top {best} -> {flag}")

    lines += ["", "## Multi-turn follow-ups", ""]
    for r in results:
        if r.case.kind == "multi_turn":
            lines.append(
                f"- {r.case.id} \"{r.case.query}\" (after \"{r.case.history[0]['content']}\"): "
                f"expected {r.case.expected}, strict rank {r.strict_rank}, topic rank {r.topic_rank}"
            )

    flagged = [r for r in results if r.case.expected in CRM_WORDING_RECORDS | SOURCE_GAP_RECORDS]
    lines += ["", "## Records that need a lead decision", ""]
    for r in flagged:
        tag = "CRM wording, unconfirmed" if r.case.expected in CRM_WORDING_RECORDS else "source gap placeholder"
        lines.append(f"- {r.case.id} expects {r.case.expected} ({tag}); strict rank {r.strict_rank}")
    lines.append("")
    return "\n".join(lines)


def write_csv(results: list[EvalResult], path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            ["id", "kind", "query", "expected", "strict_rank", "topic_rank", "top1", "top1_score", "top2", "top3"]
        )
        for r in results:
            row = [r.case.id, r.case.kind, r.case.query, r.case.expected or "", r.strict_rank or "", r.topic_rank or ""]
            padded = r.ranked[:3] + [("", 0.0)] * (3 - len(r.ranked[:3]))
            row += [padded[0][0], f"{padded[0][1]:.3f}", f"{padded[1][0]} ({padded[1][1]:.2f})", f"{padded[2][0]} ({padded[2][1]:.2f})"]
            writer.writerow(row)


def _real_retrieve(query: str, history: list[dict], top_k: int) -> list[tuple[str, float]]:
    from app.rag.retriever import retrieve

    result = retrieve(query, history=history or None, top_k=top_k, min_score=0.0)
    return [(c.record_id, c.score) for c in result.candidates]


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate RAG retrieval quality.")
    parser.add_argument("--eval-file", type=Path, default=DEFAULT_EVAL_FILE)
    parser.add_argument("--extra", type=Path, default=DEFAULT_EXTRA)
    parser.add_argument("--aliases", type=Path, default=DEFAULT_ALIASES)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--out-dir", type=Path, default=Path("docs"))
    args = parser.parse_args()

    from app.core.config import get_settings

    settings = get_settings()
    if settings.embedding_provider == "fake":
        raise SystemExit(
            "EMBEDDING_PROVIDER is 'fake'. Fake vectors are random, so the numbers would be meaningless.\n"
            "Set EMBEDDING_PROVIDER=openai and OPENAI_API_KEY, re-run python -m scripts.ingest_rag, then retry."
        )

    cases = load_approved_cases(args.eval_file) + load_extra_cases(args.extra)
    aliases = load_aliases(args.aliases)
    print(f"Running {len(cases)} queries ({sum(1 for c in cases if c.kind == 'approved')} approved, "
          f"{sum(1 for c in cases if c.kind != 'approved')} extra)...")

    results = evaluate(cases, _real_retrieve, aliases, top_k=args.top_k)
    summary = summarize(results, settings.retrieval_min_score)
    note = (
        f"Embedding model: {settings.embedding_model}. Top-k: {args.top_k}. "
        f"Current RETRIEVAL_MIN_SCORE: {settings.retrieval_min_score}."
    )
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "rag_evaluation_report.md").write_text(render_report(results, summary, note), encoding="utf-8")
    write_csv(results, args.out_dir / "rag_evaluation_results.csv")

    n, o = summary["n_scoped"], summary["n_oos"]
    print(f"Strict   top1 {_pct(summary['strict_top1'], n)}  top3 {_pct(summary['strict_top3'], n)}  top5 {_pct(summary['strict_top5'], n)}")
    print(f"Topic    top1 {_pct(summary['topic_top1'], n)}  top3 {_pct(summary['topic_top3'], n)}  top5 {_pct(summary['topic_top5'], n)}")
    print(f"At threshold {summary['current_threshold']}: {summary['current_kept']}/{n} answerable, "
          f"{summary['current_rejected']}/{o} out-of-scope rejected")
    if summary["recommended"]:
        print(f"Suggested threshold: {summary['recommended']['threshold']:.2f}")
    print(f"Report: {args.out_dir / 'rag_evaluation_report.md'}")


if __name__ == "__main__":
    main()
