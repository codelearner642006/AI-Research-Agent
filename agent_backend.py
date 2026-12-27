"""Command-line entry point for the AI Research Agent 3.0 backend."""
import json
from server import load_env, run_research


def main() -> None:
    load_env()
    query = input("Enter a research question: ").strip()
    if not query:
        print("Please enter a question.")
        return
    result = run_research(query)
    print("\n" + result["report_markdown"])
    print("\n--- PIPELINE LOGS ---")
    print(json.dumps(result["logs"], indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
