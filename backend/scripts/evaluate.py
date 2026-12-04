"""Compare the active answer scorer and keyword baseline against labelled examples."""
import json
from pathlib import Path

from app.services.evaluation import evaluate_cases, load_cases
from app.services.llm import get_provider


def main():
    dataset = Path(__file__).parent.parent / "sample_data" / "evaluation_answers.json"
    cases = load_cases(dataset.read_text(encoding="utf-8"))
    results = evaluate_cases(cases, get_provider())
    print(json.dumps(results, indent=2))
    if results["provider"] == "mock":
        print("Note: mock scores are lexical and are not evidence of semantic grading quality.")


if __name__ == "__main__":
    main()
