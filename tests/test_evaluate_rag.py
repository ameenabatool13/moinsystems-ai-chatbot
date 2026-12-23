"""Offline tests for scripts/evaluate_rag.py. No database, no API key."""

import json

import openpyxl

from scripts.evaluate_rag import (
    EvalCase,
    evaluate,
    load_aliases,
    load_approved_cases,
    load_extra_cases,
    render_report,
    summarize,
    write_csv,
)

ALIASES = {"service_007": ["faq_006"]}


def fake_retrieve(table):
    def _retrieve(query, history, top_k):
        return table[query][:top_k]

    return _retrieve


def test_loader_skips_blank_rows_and_reads_columns(tmp_path):
    path = tmp_path / "eval.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "RAG_Evaluation"
    ws.append(["ID", "Query", "Expected Record", "Expected Intent"])
    ws.append(["EVAL-001", "What does MoinSystems AI do?", "company_001", "company_overview"])
    ws.append(["EVAL-002", "Do you build AI chatbots?", "service_007", "ai_chatbots"])
    for _ in range(50):
        ws.append([None, None, None, None])
    wb.save(path)

    cases = load_approved_cases(path)
    assert [c.id for c in cases] == ["EVAL-001", "EVAL-002"]
    assert cases[1].expected == "service_007"
    assert cases[1].expected_intent == "ai_chatbots"


def test_extra_cases_and_aliases_load(tmp_path):
    extra = tmp_path / "extra.jsonl"
    extra.write_text(
        json.dumps({"id": "X1", "kind": "out_of_scope", "query": "Capital of Australia?", "expected": None}) + "\n"
        + json.dumps(
            {
                "id": "X2",
                "kind": "multi_turn",
                "query": "How much?",
                "expected": "phase2_pricing_001",
                "history": [{"role": "user", "content": "Do you build chatbots?"}],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    cases = load_extra_cases(extra)
    assert cases[0].expected is None
    assert cases[1].history[0]["content"] == "Do you build chatbots?"

    aliases = tmp_path / "aliases.json"
    aliases.write_text(json.dumps({"_note": "x", "service_007": ["faq_006"]}), encoding="utf-8")
    assert load_aliases(aliases) == {"service_007": ["faq_006"]}
    assert load_aliases(tmp_path / "missing.json") == {}


def build_results():
    cases = [
        EvalCase("E1", "q1", "service_007"),
        EvalCase("E2", "q2", "service_007"),
        EvalCase("E3", "q3", "company_001"),
        EvalCase("O1", "q4", None, kind="out_of_scope"),
        EvalCase("O2", "q5", None, kind="out_of_scope"),
    ]
    table = {
        "q1": [("service_007", 0.80), ("faq_006", 0.70)],
        "q2": [("faq_006", 0.75), ("service_007", 0.60)],  # topic hit at rank 1, strict hit at rank 2
        "q3": [("tech_001", 0.40), ("faq_001", 0.35), ("faq_002", 0.30)],  # miss
        "q4": [("tech_001", 0.20)],
        "q5": [("service_001", 0.45)],  # leaks context at 0.30
    }
    return evaluate(cases, fake_retrieve(table), ALIASES, top_k=5)


def test_strict_and_topic_ranks():
    results = {r.case.id: r for r in build_results()}
    assert results["E1"].strict_rank == 1
    assert results["E2"].strict_rank == 2
    assert results["E2"].topic_rank == 1
    assert results["E3"].strict_rank is None


def test_summary_counts_and_threshold_behaviour():
    summary = summarize(build_results(), current_threshold=0.30)
    assert summary["n_scoped"] == 3 and summary["n_oos"] == 2
    assert summary["strict_top1"] == 1
    assert summary["strict_top3"] == 2
    assert summary["topic_top1"] == 2
    # at 0.30: E1 and E2 answerable, E3 not; O1 rejected, O2 leaks
    assert summary["current_kept"] == 2
    assert summary["current_rejected"] == 1
    # at 0.50 the out-of-scope leak is gone
    row_050 = next(s for s in summary["sweep"] if s["threshold"] == 0.50)
    assert row_050["out_scope_rejected"] == 2


def test_report_mentions_failures_leaks_and_flagged_records():
    results = build_results()
    summary = summarize(results, 0.30)
    report = render_report(results, summary, "Embedding model: test.")
    assert "E3" in report and "expected company_001" in report
    assert "LEAKS CONTEXT" in report and "REJECTED" in report
    assert "Threshold sweep" in report


def test_report_flags_crm_and_source_gap_records():
    cases = [EvalCase("E1", "p", "phase2_pricing_001"), EvalCase("E2", "g", "phase2_portfolio_001")]
    table = {"p": [("phase2_pricing_001", 0.7)], "g": [("phase2_portfolio_001", 0.6)]}
    results = evaluate(cases, fake_retrieve(table), {}, top_k=5)
    report = render_report(results, summarize(results, 0.30), "note")
    assert "CRM wording, unconfirmed" in report
    assert "source gap placeholder" in report


def test_csv_is_written(tmp_path):
    results = build_results()
    out = tmp_path / "results.csv"
    write_csv(results, out)
    text = out.read_text(encoding="utf-8")
    assert text.splitlines()[0].startswith("id,kind,query")
    assert "E1" in text and "O2" in text


def test_empty_candidates_do_not_crash():
    cases = [EvalCase("E1", "q", "service_007"), EvalCase("O1", "o", None, kind="out_of_scope")]
    results = evaluate(cases, lambda q, h, k: [], {}, top_k=5)
    summary = summarize(results, 0.30)
    assert summary["strict_top5"] == 0
    assert summary["current_rejected"] == 1


def test_approved_jsonl_file_loads_like_the_workbook(tmp_path):
    path = tmp_path / "approved.jsonl"
    path.write_text(
        json.dumps({"id": "EVAL-001", "kind": "approved", "query": "What does MoinSystems AI do?", "expected": "company_001", "expected_intent": "company_overview"}) + "\n\n",
        encoding="utf-8",
    )
    cases = load_approved_cases(path)
    assert len(cases) == 1 and cases[0].kind == "approved" and cases[0].expected_intent == "company_overview"


def test_sweep_reaches_high_thresholds_for_local_models():
    from scripts.evaluate_rag import SWEEP

    assert SWEEP[0] == 0.10 and SWEEP[-1] == 0.90
