from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = ROOT.parent
sys.path.insert(0, str(ROOT))

from app.retrieval.context_builder import build_context


def evaluate_claims(eval_path: Path, output: Path | None = None) -> dict:
    cases = [json.loads(line) for line in eval_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    rows = []
    for case in cases:
        claims = [item["text"] for item in case.get("claims", [])]
        expected = {item["text"]: bool(item["supported"]) for item in case.get("claims", [])}
        context = build_context(
            {
                "task": case["task"],
                "claims": claims,
                "budget_tokens": int(case.get("budget_tokens", 3500)),
                "top_k": int(case.get("top_k", 8)),
                "ragflow_top_k": int(case.get("ragflow_top_k", 5)),
                "use_ragflow": bool(case.get("use_ragflow", True)),
                "use_codegraph": bool(case.get("use_codegraph", True)),
            }
        )
        gate = context["evidence_gate"]
        support_rows = []
        for item in gate.get("claim_support", []):
            truth = expected.get(item["claim"], False)
            predicted = bool(item["supported"])
            support_rows.append(
                {
                    "claim": item["claim"],
                    "expected_supported": truth,
                    "predicted_supported": predicted,
                    "correct": truth == predicted,
                    "score": item["score"],
                    "evidence_ids": item["evidence_ids"],
                }
            )
        rows.append(
            {
                "task": case["task"],
                "evidence_sufficient": gate["evidence_sufficient"],
                "hallucination_rate": gate["hallucination_rate"],
                "unsupported_claims": gate["unsupported_claims"],
                "claim_support": support_rows,
                "retrieval_backends": context.get("retrieval_backends", []),
                "ragflow_evidence_count": len(context.get("ragflow_evidence", [])),
            }
        )
    payload = _summarize(rows)
    payload["results"] = rows
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        _write_markdown(payload, output.with_suffix(".md"))
    return payload


def _summarize(rows: list[dict]) -> dict:
    total_claims = 0
    correct = 0
    expected_unsupported = 0
    unsupported_rejected = 0
    false_supported = 0
    for row in rows:
        for item in row["claim_support"]:
            total_claims += 1
            correct += int(item["correct"])
            if not item["expected_supported"]:
                expected_unsupported += 1
                unsupported_rejected += int(not item["predicted_supported"])
                false_supported += int(item["predicted_supported"])
    return {
        "cases": len(rows),
        "claims": total_claims,
        "claim_judgement_accuracy": round(correct / max(total_claims, 1), 4),
        "unsupported_claim_reject_rate": round(unsupported_rejected / max(expected_unsupported, 1), 4),
        "post_gate_hallucination_rate": round(false_supported / max(total_claims, 1), 4),
        "evidence_sufficient_count": sum(1 for row in rows if row["evidence_sufficient"]),
    }


def _write_markdown(payload: dict, path: Path) -> None:
    lines = [
        "# Evidence Gate Evaluation",
        "",
        f"- Cases: {payload['cases']}",
        f"- Claims: {payload['claims']}",
        f"- Claim judgement accuracy: {payload['claim_judgement_accuracy']}",
        f"- Unsupported claim reject rate: {payload['unsupported_claim_reject_rate']}",
        f"- Post-gate hallucination rate: {payload['post_gate_hallucination_rate']}",
        "",
        "| Task | Evidence Sufficient | Hallucination Rate | Unsupported Claims |",
        "|---|---:|---:|---|",
    ]
    for row in payload["results"]:
        unsupported = "<br>".join(row["unsupported_claims"]) if row["unsupported_claims"] else ""
        lines.append(
            f"| {row['task']} | {row['evidence_sufficient']} | {row['hallucination_rate']} | {unsupported} |"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--eval", default="tests/claim_eval_cases.jsonl")
    parser.add_argument("--output", default=str(PROJECT_ROOT / "reports" / "W13_EVIDENCE_GATE_EVAL.json"))
    args = parser.parse_args()
    payload = evaluate_claims(ROOT / args.eval, Path(args.output))
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
