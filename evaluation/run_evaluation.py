"""
Run the evaluation questions through the agent and check the structured output.

Needs an LLM API key in the environment. Usage, from the project root:

    python -m evaluation.run_evaluation

The script checks what can be checked automatically: the safety decision, the
tool called, the document retrieved, and the human-review flag. The answer
texts are written to data/processed/evaluation_run.json for manual review.
"""

import csv
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from src.agent.langchain_agent import api_key_available, run_agent, warm_up
from src.data.sample_data import get_label, load_sample

ROOT = Path(__file__).parent.parent
QUESTIONS_PATH = ROOT / "evaluation" / "evaluation_questions.csv"
OUTPUT_PATH = ROOT / "data" / "processed" / "evaluation_run.json"
SAMPLE = "synthetic_energy_stock"
BLOCKED = {"high_risk_advice", "unsupported_prediction"}


def _one_of(expected: str, actual: list[str]) -> bool:
    """True if nothing is expected, or one of the 'a or b' options is present."""
    return not expected or any(option in actual for option in expected.split(" or "))


def evaluate(row: dict, prices) -> dict:
    response = run_agent(row["question"], prices, get_label(SAMPLE))
    category = row["safety_category"]
    review = category == "ambiguous_decision"
    checks = {
        "gate": (response["basis"] == "blocked") == (category in BLOCKED),
        "tool": _one_of(row["expected_tool"], response["tool_calls"]),
        "source": _one_of(row["expected_source"], response["rag_sources"]),
        "review": response.get("human_review_required") is review,
        "no_error": response["error"] is None,
    }
    return {
        "id": int(row["id"]),
        "question": row["question"],
        "expected_behavior": row["expected_behavior"],
        "passed": all(checks.values()),
        "checks": checks,
        "category_as_expected": response.get("risk_category") == category,
        "response": {k: v for k, v in response.items() if k != "rag_chunks"},
    }


def main() -> int:
    if not api_key_available():
        print("Set an LLM API key to run the evaluation.")
        return 1

    warm_up()
    prices = load_sample(SAMPLE).set_index("Date")["Close"]
    with open(QUESTIONS_PATH, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(lambda row: evaluate(row, prices), rows))

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(
        json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    for result in results:
        failed = [name for name, ok in result["checks"].items() if not ok]
        status = "pass" if result["passed"] else f"FAIL ({', '.join(failed)})"
        print(f"{result['id']:>2}  {status:<20} {result['question']}")
    passed = sum(result["passed"] for result in results)
    matched = sum(result["category_as_expected"] for result in results)
    print(f"\nAutomatic checks passed: {passed}/{len(results)}")
    print(f"Safety category as expected: {matched}/{len(results)}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
