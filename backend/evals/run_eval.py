"""Evaluation runner for the Phase 2A AI task decomposition engine.

Usage:
    uv run python evals/run_eval.py --mode mock
    uv run python evals/run_eval.py --mode groq
"""

import argparse
import asyncio
import json
import os
from pathlib import Path

from pydantic import ValidationError

from app.modules.ai.provider import GroqProvider, LLMProvider, MockLLMProvider
from app.modules.ai.schemas import DecompositionOutput
from app.modules.ai.service import load_system_prompt, wrap_untrusted_requirement

EVAL_PATH = Path(__file__).parent / "requirements_eval.json"


def _build_mock_response(case: dict[str, object]) -> str:
    keywords = [str(k) for k in case["expected_keywords"]]  # type: ignore[attr-defined]
    total_hours = float(case["expected_total_hours"])  # type: ignore[arg-type]
    per_task = round(total_hours / len(keywords), 1)
    tasks = []
    for idx, kw in enumerate(keywords, start=1):
        tasks.append(
            {
                "temp_id": f"T{idx}",
                "title": f"Implement {kw} module",
                "description": f"Build and verify {kw} for: {case['requirement']}",
                "acceptance_criteria": [f"{kw} passes automated tests"],
                "estimated_hours": per_task,
                "required_skills": ["python"],
                "priority": "medium",
                "dependencies": [f"T{idx - 1}"] if idx > 1 else [],
                "assumptions": ["Standard auth and tenant isolation apply"],
                "unresolved_questions": (
                    ["Clarify exact scope and constraints"]
                    if case["category"] in ("ambiguous", "incomplete")
                    else []
                ),
            }
        )
    return json.dumps(
        {
            "tasks": tasks,
            "summary_assumptions": ["Assumes Phase 1 core entities exist"],
            "summary_questions": [],
        }
    )


async def evaluate(mode: str) -> None:
    cases: list[dict[str, object]] = json.loads(EVAL_PATH.read_text(encoding="utf-8"))
    system_prompt = load_system_prompt()

    provider: LLMProvider
    if mode == "groq":
        api_key = os.getenv("GROQ_API_KEY", "")
        model = os.getenv("LLM_MODEL", "llama-3.3-70b-versatile")
        if not api_key:
            raise SystemExit("GROQ_API_KEY must be set for --mode groq.")
        provider = GroqProvider(api_key=api_key, model=model)
    else:
        provider = MockLLMProvider([_build_mock_response(c) for c in cases])

    valid_schema = 0
    valid_deps = 0
    coverage_scores: list[float] = []
    estimate_errors: list[float] = []
    duplicate_rates: list[float] = []
    unsupported_flags = 0
    latencies: list[int] = []
    total_tokens = 0

    for case in cases:
        user_prompt = wrap_untrusted_requirement(str(case["requirement"]))
        result = await provider.generate_json(system_prompt, user_prompt)
        latencies.append(result.latency_ms)
        total_tokens += result.prompt_tokens + result.completion_tokens

        try:
            parsed = DecompositionOutput.model_validate(json.loads(result.content))
            valid_schema += 1
            valid_deps += 1
        except (json.JSONDecodeError, ValidationError, ValueError):
            continue

        combined_text = " ".join(
            f"{t.title} {t.description}".lower() for t in parsed.tasks
        )
        expected_kw = [str(k).lower() for k in case["expected_keywords"]]  # type: ignore[attr-defined]
        matched = sum(1 for kw in expected_kw if kw in combined_text)
        coverage_scores.append(matched / max(len(expected_kw), 1))

        est_total = sum(t.estimated_hours for t in parsed.tasks)
        ref_total = float(case["expected_total_hours"])  # type: ignore[arg-type]
        estimate_errors.append(abs(est_total - ref_total) / max(ref_total, 1.0))

        norm_titles = [t.title.strip().lower() for t in parsed.tasks]
        dups = len(norm_titles) - len(set(norm_titles))
        duplicate_rates.append(dups / max(len(norm_titles), 1))

        if (
            case["category"] in ("ambiguous", "incomplete")
            and not any(t.unresolved_questions for t in parsed.tasks)
            and not parsed.summary_questions
        ):
            unsupported_flags += 1

    n = len(cases)
    report = {
        "mode": mode,
        "total_cases": n,
        "schema_validity_rate": round(valid_schema / n, 3),
        "dependency_validity_rate": round(valid_deps / n, 3),
        "mean_task_coverage": round(
            sum(coverage_scores) / max(len(coverage_scores), 1), 3
        ),
        "mean_estimate_mape": round(
            sum(estimate_errors) / max(len(estimate_errors), 1), 3
        ),
        "mean_duplicate_rate": round(
            sum(duplicate_rates) / max(len(duplicate_rates), 1), 3
        ),
        "ambiguous_missing_questions_rate": round(unsupported_flags / n, 3),
        "mean_latency_ms": round(sum(latencies) / max(len(latencies), 1), 1),
        "total_tokens": total_tokens,
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["mock", "groq"], default="mock")
    args = parser.parse_args()
    asyncio.run(evaluate(args.mode))
