"""Compare keyword and embedding retrieval on 10 questions.

1. python evaluate.py run    -> writes results.csv (needs internet + optional packages)
2. Type 1 (relevant) or 0 in the 'relevant' column of every row.
3. python evaluate.py score  -> prints average precision@5 per method
"""
import copy
import csv
import sys

import server

QUESTIONS = [
    "explainable AI in credit risk assessment",
    "retrieval augmented generation hallucination",
    "machine learning for crop disease detection",
    "transformer models for Telugu translation",
    "deep learning for diabetic retinopathy",
    "SHAP feature attribution limitations",
    "multi agent LLM systems",
    "neural network pruning methods",
    "history of Tirupati temple",
    "history of Anantapur district",
]


def keyword_rank(query, chunks):
    terms = set(server.tokenize(query))
    def score(chunk):
        words = set(server.tokenize(chunk["content"]))
        overlap = len(terms & words)
        return 0.75 * overlap / max(1, len(terms)) + 0.25 * overlap / max(1, len(words))
    return sorted(chunks, key=score, reverse=True)[:5]


def run():
    server.load_env()
    rows = []
    for query in QUESTIONS:
        docs = []
        for search in (server.search_arxiv, server.search_semantic_scholar,
                       server.search_crossref, server.search_wikipedia):
            try:
                docs += search(query, limit=5)
            except Exception as exc:
                print(f"{search.__name__} failed for '{query}': {exc}")
        chunks = server.split_chunks(docs)
        dense, method = server.retrieve_chunks(query, copy.deepcopy(chunks), top_k=5)
        if not method.startswith("sentence-transformers"):
            sys.exit("Embeddings are not active. Run: pip install -r requirements-optional.txt")
        for name, top in (("keyword", keyword_rank(query, chunks)), ("embedding", dense)):
            rows += [[query, name, c["title"], c["content"][:300], ""] for c in top]
        print("done:", query)
    with open("results.csv", "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(["question", "method", "title", "excerpt", "relevant"])
        writer.writerows(rows)


def score():
    with open("results.csv", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    if any(r["relevant"].strip() not in ("0", "1") for r in rows):
        sys.exit("Fill every 'relevant' cell with 0 or 1 first.")
    for method in ("keyword", "embedding"):
        marks = [int(r["relevant"]) for r in rows if r["method"] == method]
        print(f"{method}: precision@5 = {sum(marks) / len(marks):.2f} ({len(marks)} results)")


if __name__ == "__main__":
    {"run": run, "score": score}.get(sys.argv[-1], lambda: print(__doc__))()
