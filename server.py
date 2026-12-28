"""AI Research Agent 3.0 - local HTTP server and research API.

The server uses only Python's standard library. Optional LLM and semantic
embedding features are enabled through environment variables / optional packages.
"""
from __future__ import annotations

import functools
import base64
import binascii
import io
import http.server
import json
import os
import re
import socketserver
import textwrap
import urllib.parse
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from html import unescape
from typing import Any

PORT = int(os.environ.get("PORT", "8000"))
DIRECTORY = os.path.dirname(os.path.abspath(__file__))
PUBLIC_FILES = {"/", "/index.html", "/app.js", "/style.css"}
APP_VERSION = "3.2"
MAX_PDF_BYTES = 10 * 1024 * 1024
USER_AGENT = f"AIResearchAgent/{APP_VERSION} (student research project)"


def load_env() -> None:
    env_path = os.path.join(DIRECTORY, ".env")
    if not os.path.exists(env_path):
        return
    with open(env_path, "r", encoding="utf-8") as handle:
        for raw in handle:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def http_get(url: str, timeout: int = 15) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read()


def classify_query(query: str) -> str:
    q = query.lower()
    academic_terms = (
        "research paper", "research papers", "literature review", "arxiv", "benchmark",
        "academic", "scholarly", "journal", "citation", "cite", "paper on", "studies on",
        "state of the art", "deep learning", "machine learning", "neural network", "llm",
        "rag", "transformer", "algorithm", "model architecture", "compare models", "explainable ai", "retrieval augmented generation",
    )
    historical_terms = ("history of", "historical", "heritage", "ancient", "temple", "village", "town", "city", "place", "tourist", "population", "famous places", "near me")
    if any(re.search(rf"\b{re.escape(term)}s?\b", q) for term in academic_terms):
        return "academic"
    if any(term in q for term in historical_terms):
        return "general"
    return "general"


def plan_query(query: str, query_type: str) -> list[str]:
    if query_type == "academic":
        return [
            f"What are the main concepts and methods related to {query}?",
            f"What evidence, findings, and evaluations are reported about {query}?",
            f"What limitations and open research questions remain for {query}?",
        ]
    return [
        f"What is the background and meaning of {query}?",
        f"What are the important facts, places, people, or events related to {query}?",
        f"What reliable sources support the information about {query}?",
    ]


def search_arxiv(query: str, limit: int = 6) -> list[dict[str, Any]]:
    limit = max(1, min(int(limit), 10))
    terms = [w for w in re.findall(r"[A-Za-z0-9-]+", query) if len(w) > 2]
    stop = {"what", "about", "latest", "explain", "find", "research", "papers", "paper", "using", "with", "from", "into", "the", "and", "for"}
    terms = [w for w in terms if w.lower() not in stop][:5]
    if not terms:
        terms = [query[:40]]
    search = " AND ".join(f'all:"{t}"' for t in terms)
    url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode({"search_query": search, "start": 0, "max_results": limit, "sortBy": "relevance", "sortOrder": "descending"})
    raw = http_get(url, timeout=20)
    root = ET.fromstring(raw)
    ns = {"a": "http://www.w3.org/2005/Atom"}
    papers = []
    for entry in root.findall("a:entry", ns):
        get_text = lambda path: (entry.findtext(path, default="", namespaces=ns) or "").strip()
        paper_url = get_text("a:id")
        paper_id = paper_url.rstrip("/").split("/")[-1]
        title = re.sub(r"\s+", " ", get_text("a:title"))
        summary = re.sub(r"\s+", " ", get_text("a:summary"))
        authors = [a.findtext("a:name", default="", namespaces=ns) for a in entry.findall("a:author", ns)]
        published = get_text("a:published")[:10]
        categories = [c.attrib.get("term", "") for c in entry.findall("a:category", ns)]
        if title and summary:
            papers.append({
                "id": paper_id, "title": title, "authors": authors, "summary": summary,
                "published": published, "url": paper_url,
                "pdf_url": f"https://arxiv.org/pdf/{paper_id}.pdf",
                "source": "arXiv", "categories": categories,
            })
    return papers


ROLE_CLUES = {
    "wife": r"married|wife|wedding", "husband": r"married|husband|wedding",
    "hero": r"starring|stars", "heroine": r"starring|stars",
    "actor": r"starring|stars", "actress": r"starring|stars",
    "director": r"directed", "father": r"son of|daughter of|father",
    "mother": r"son of|daughter of|mother",
}
ROLES = "|".join(ROLE_CLUES)


def asked_role(query: str) -> str:
    match = re.search(rf"^\s*who\b.*\b({ROLES})\b", query, re.I)
    return match.group(1).lower() if match else ""


def best_line(query: str, chunks: list[dict[str, Any]]) -> str:
    """Pick the sentence about the topic that mentions what was asked."""
    role = asked_role(query)
    if not role:
        return ""
    topic = wiki_topic(query).lower()
    for chunk in chunks:
        if chunk["title"].lower() != topic:
            continue
        for sentence in re.split(r"(?<=[.!?])\s+", chunk["content"]):
            if re.search(rf"\b(?:{ROLE_CLUES[role]})\b", sentence, re.I):
                return sentence.strip()
    return ""


def wiki_topic(query: str) -> str:
    """Turn 'What is the history of Tirupati?' into 'Tirupati'."""
    who = r"^\s*who(?:\s+is|\s+was|'s)\s+(?:the\s+)?"
    for pattern in (rf"{who}(?:{ROLES})\s+(?:of|in)\s+(.+)", rf"{who}(.+?)(?:'s)?\s+(?:{ROLES})\s*\??$", rf"{who}(.+)"):
        match = re.match(pattern, query, re.I)
        if match:
            return match.group(1).strip(" ?.!") or query
    topic = re.sub(r"^\s*(what is|what's|tell me|explain|give me)?\s*(about\s+)?(the\s+)?(history of\s+)?", "", query, flags=re.I)
    return topic.strip(" ?.!") or query


def fetch_wiki_text(title: str, want_history: bool, want_personal: bool = False) -> str:
    """Return the introduction, plus the History section when it is asked for."""
    url = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "prop": "extracts", "explaintext": 1,
        "titles": title, "format": "json", "redirects": 1,
    })
    pages = json.loads(http_get(url).decode("utf-8")).get("query", {}).get("pages", {})
    text = next(iter(pages.values()), {}).get("extract", "")
    intro = text.split("\n==", 1)[0].strip()
    if want_history:
        match = re.search(r"^== *(?:History|Etymology and history) *== *$(.*?)(?=^== [^=]|\Z)", text, re.M | re.S)
        if match:
            history = re.sub(r"^=+.*?=+ *$", "", match.group(1), flags=re.M).strip()
            intro = f"{intro}\n\n{history[:5000]}"
    if want_personal:
        match = re.search(r"^== *(?:Personal life|Marriage) *== *$(.*?)(?=^== [^=]|\Z)", text, re.M | re.S)
        if match:
            personal = re.sub(r"^=+.*?=+ *$", "", match.group(1), flags=re.M).strip()
            intro = f"{intro}\n\n{personal[:3000]}"
    return intro


def search_wikipedia(query: str, limit: int = 5) -> list[dict[str, Any]]:
    search_url = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "list": "search", "srsearch": wiki_topic(query),
        "format": "json", "srlimit": limit, "srinfo": "suggestion",
    })
    data = json.loads(http_get(search_url).decode("utf-8"))
    found = data.get("query", {})
    suggestion = found.get("searchinfo", {}).get("suggestion")
    if not found.get("search") and suggestion and suggestion.lower() != query.lower():
        return search_wikipedia(suggestion, limit)  # spelling correction
    results = []
    for item in found.get("search", []):
        title = item.get("title", "")
        page_url = "https://en.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_"))
        summary_url = "https://en.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(title.replace(" ", "_"))
        try:
            summary_data = json.loads(http_get(summary_url).decode("utf-8"))
            extract = summary_data.get("extract", "")
            if len(results) < 2:
                try:
                    extract = fetch_wiki_text(title, "history" in query.lower(), asked_role(query) in ("wife", "husband")) or extract
                except Exception:
                    pass  # keep the short summary
            canonical = summary_data.get("content_urls", {}).get("desktop", {}).get("page", page_url)
            if extract:
                results.append({
                    "id": f"wiki:{item.get('pageid', title)}", "title": title,
                    "summary": extract, "authors": [], "published": "",
                    "url": canonical, "pdf_url": "", "source": "Wikipedia",
                    "categories": [],
                })
        except Exception:
            # Keep search results only if the summary endpoint is temporarily unavailable.
            snippet = re.sub(r"<[^>]+>", "", unescape(item.get("snippet", "")))
            if snippet:
                results.append({
                    "id": f"wiki:{item.get('pageid', title)}", "title": title,
                    "summary": snippet, "authors": [], "published": "",
                    "url": page_url, "pdf_url": "", "source": "Wikipedia search snippet",
                    "categories": [],
                })
    return results



def search_semantic_scholar(query: str, limit: int = 5) -> list[dict[str, Any]]:
    """Search Semantic Scholar's public graph API for scholarly papers."""
    limit = max(1, min(int(limit), 10))
    params = {
        "query": query, "limit": limit,
        "fields": "title,abstract,authors,year,url,openAccessPdf,externalIds,publicationDate,fieldsOfStudy",
    }
    url = "https://api.semanticscholar.org/graph/v1/paper/search?" + urllib.parse.urlencode(params)
    data = json.loads(http_get(url, timeout=20).decode("utf-8"))
    papers = []
    for item in data.get("data", []):
        title = (item.get("title") or "").strip()
        abstract = (item.get("abstract") or "").strip()
        if not title or not abstract:
            continue
        authors = [a.get("name", "") for a in item.get("authors", []) if a.get("name")]
        pdf = (item.get("openAccessPdf") or {}).get("url", "")
        papers.append({
            "id": item.get("paperId", ""), "title": title, "authors": authors,
            "summary": abstract, "published": item.get("publicationDate") or str(item.get("year") or ""),
            "url": item.get("url") or "https://www.semanticscholar.org/",
            "pdf_url": pdf, "source": "Semantic Scholar",
            "categories": item.get("fieldsOfStudy") or [],
        })
    return papers


def search_crossref(query: str, limit: int = 5) -> list[dict[str, Any]]:
    """Search Crossref works; abstracts are included when publishers provide them."""
    limit = max(1, min(int(limit), 10))
    url = "https://api.crossref.org/works?" + urllib.parse.urlencode({
        "query": query, "rows": limit, "select": "DOI,title,author,abstract,published,URL,type,subject",
    })
    data = json.loads(http_get(url, timeout=20).decode("utf-8"))
    papers = []
    for item in data.get("message", {}).get("items", []):
        titles = item.get("title") or []
        title = (titles[0] if titles else "").strip()
        abstract = re.sub(r"<[^>]+>", " ", item.get("abstract") or "")
        abstract = re.sub(r"\s+", " ", unescape(abstract)).strip()
        if not title or not abstract:
            continue
        authors = [" ".join(x for x in (a.get("given"), a.get("family")) if x) for a in item.get("author", [])]
        date_parts = (item.get("published", {}).get("date-parts") or [[]])[0]
        published = "-".join(str(x) for x in date_parts) if date_parts else ""
        doi = item.get("DOI", "")
        papers.append({
            "id": doi, "title": title, "authors": authors, "summary": abstract,
            "published": published, "url": item.get("URL") or (f"https://doi.org/{doi}" if doi else ""),
            "pdf_url": "", "source": "Crossref", "categories": item.get("subject") or [],
        })
    return papers

def tokenize(text: str) -> list[str]:
    stop = {"the", "and", "for", "with", "that", "this", "from", "what", "when", "where", "which", "into", "about", "are", "was", "were", "how", "why", "does", "its", "their", "they", "has", "have", "had", "can", "could", "will", "would", "should", "a", "an", "of", "to", "in", "on", "by", "is", "as", "at"}
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2 and w not in stop]


def split_chunks(documents: list[dict[str, Any]], chunk_size: int = 850, overlap: int = 120) -> list[dict[str, Any]]:
    chunks = []
    for doc_index, doc in enumerate(documents):
        text = (doc.get("summary") or "").strip()
        if not text:
            continue
        pieces, current = [], ""
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            # Very long "sentences" are cut at word boundaries.
            parts = textwrap.wrap(sentence, chunk_size) if len(sentence) > chunk_size else [sentence]
            for unit in parts:
                if current and len(current) + len(unit) + 1 > chunk_size:
                    pieces.append(current)
                    tail = current[-overlap:].partition(" ")[2] if overlap else ""
                    current = tail if len(tail) + len(unit) + 1 <= chunk_size else ""
                current = f"{current} {unit}".strip()
        if current:
            pieces.append(current)
        for part, piece in enumerate(pieces, 1):
            chunks.append({
                "chunk_id": f"{doc.get('id', doc_index)}-{part}",
                "document_id": doc.get("id", str(doc_index)),
                "title": doc.get("title", "Untitled source"),
                "content": piece,
                "url": doc.get("url", ""),
                "source": doc.get("source", "Unknown"),
            })
    return chunks


@functools.lru_cache(maxsize=1)
def load_model(name: str):
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(name)


def retrieve_chunks(query: str, chunks: list[dict[str, Any]], top_k: int = 8) -> tuple[list[dict[str, Any]], str]:
    query_terms = set(tokenize(query))
    if not chunks:
        return [], "none"
    # Optional dense embeddings. If the package/model is unavailable, use a transparent lexical retriever.
    try:
        from sklearn.metrics.pairwise import cosine_similarity
        model_name = os.environ.get("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
        model = load_model(model_name)
        texts = [c["content"] for c in chunks]
        vectors = model.encode([query] + texts, normalize_embeddings=True)
        scores = cosine_similarity([vectors[0]], vectors[1:])[0]
        for chunk, score in zip(chunks, scores):
            chunk["score"] = round(float(score), 4)
        return sorted(chunks, key=lambda c: c["score"], reverse=True)[:top_k], "sentence-transformers cosine similarity"
    except Exception:
        for chunk in chunks:
            terms = tokenize(chunk["content"])
            term_set = set(terms)
            overlap = len(query_terms & term_set)
            coverage = overlap / max(1, len(query_terms))
            density = overlap / max(1, len(term_set))
            chunk["score"] = round(0.75 * coverage + 0.25 * density, 4)
        return sorted(chunks, key=lambda c: c["score"], reverse=True)[:top_k], "keyword relevance (embedding package not installed)"


def extract_pdf_text(pdf_bytes: bytes) -> str:
    """Extract text from a bounded, user-uploaded PDF using optional pypdf."""
    if not pdf_bytes or not pdf_bytes.startswith(b"%PDF-"):
        raise ValueError("The uploaded file is not a valid PDF.")
    if len(pdf_bytes) > MAX_PDF_BYTES:
        raise ValueError("PDF must be 10 MB or smaller.")
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise ValueError("PDF support is optional. Install it with: pip install pypdf") from exc
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes), strict=False)
        if reader.is_encrypted:
            raise ValueError("Encrypted PDFs are not supported. Upload an unlocked PDF.")
        if len(reader.pages) > 80:
            raise ValueError("PDFs are limited to 80 pages.")
        pages = []
        for page in reader.pages:
            pages.append(page.extract_text() or "")
        extracted = "\n\n".join(pages).strip()
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"Could not read this PDF: {exc}") from exc
    if len(extracted) < 80:
        raise ValueError("No readable text was found. This may be a scanned PDF; OCR is not included.")
    return extracted[:300_000]


def call_llm(query: str, query_type: str, chunks: list[dict[str, Any]]) -> tuple[str, str]:
    context = "\n\n".join(
        f"[{i}] {c['title']} ({c['source']})\nURL: {c['url']}\nEvidence: {c['content']}"
        for i, c in enumerate(chunks, 1)
    )
    system = (
        "You are a careful research assistant. Use only the supplied evidence. "
        "Do not invent facts, dates, statistics, citations, or sources. If evidence is insufficient, say so. "
        "Cite factual paragraphs with [1], [2] matching the supplied evidence. Separate facts from uncertainty."
    )
    prompt = f"Research question: {query}\nResearch type: {query_type}\n\nEvidence:\n{context}\n\nWrite a structured research report with: overview, key findings, methods used in the cited studies (only when stated in evidence), limitations, potential research gaps, and conclusion. Distinguish explicitly stated gaps from your own cautious inferences. Do not claim a gap is novel or comprehensive. Cite every factual claim using the evidence numbers."
    openai_key = os.environ.get("OPENAI_API_KEY", "").strip()
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if openai_key:
        payload = json.dumps({
            "model": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            "temperature": 0.2,
        }).encode("utf-8")
        req = urllib.request.Request("https://api.openai.com/v1/chat/completions", data=payload, headers={
            "Content-Type": "application/json", "Authorization": f"Bearer {openai_key}",
        })
        data = json.loads(urllib.request.urlopen(req, timeout=45).read().decode("utf-8"))
        return data["choices"][0]["message"]["content"], "OpenAI"
    if gemini_key:
        model = os.environ.get("GEMINI_MODEL", "gemini-2.0-flash")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={urllib.parse.quote(gemini_key)}"
        payload = json.dumps({"systemInstruction": {"parts": [{"text": system}]}, "contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
        data = json.loads(urllib.request.urlopen(req, timeout=45).read().decode("utf-8"))
        return data["candidates"][0]["content"]["parts"][0]["text"], "Gemini"
    return "", "No LLM API key configured"


def make_extractive_answer(query: str, chunks: list[dict[str, Any]]) -> str:
    if not chunks:
        return "I could not find enough source material to answer this question. Try a more specific query or add another source provider."
    lines = [f"## Research overview\nThis response is based on {len(chunks)} retrieved source excerpts for: **{query}**. It is an extractive evidence summary, not an LLM-generated synthesis.\n"]
    for index, chunk in enumerate(chunks[:6], 1):
        lines.append(f"### {index}. {chunk['title']} [{index}]\n{chunk['content']}\n")
    lines.append("## Limitations\nThe available source excerpts may not cover every aspect of the question. Source-linking is provided, but this version does not independently prove that every statement in a source is true.")
    return "\n".join(lines)


def run_research(query: str, uploaded_pdf: dict[str, str] | None = None) -> dict[str, Any]:
    query = query.strip()
    if not query:
        raise ValueError("Please enter a research question.")
    if len(query) > 500:
        raise ValueError("Please keep the question under 500 characters.")

    query_type = classify_query(query)
    logs: list[dict[str, str]] = []
    def log(agent: str, message: str) -> None:
        logs.append({"agent": agent, "message": message, "time": datetime.now(timezone.utc).strftime("%H:%M:%S UTC")})

    log("Query Classifier", f"Classified this as {query_type} research.")
    sub_questions = plan_query(query, query_type)
    log("Planner Agent", f"Created {len(sub_questions)} research sub-questions.")

    documents: list[dict[str, Any]] = []
    errors = []
    if query_type == "academic":
        try:
            papers = search_arxiv(query)
            documents.extend(papers)
            log("Academic Search Agent", f"Retrieved {len(papers)} live records from arXiv.")
        except Exception as exc:
            errors.append(f"arXiv search failed: {exc}")
            log("Academic Search Agent", "arXiv search could not be completed.")
        # Broaden academic coverage beyond arXiv. These providers are independent
        # public APIs; each failure is isolated so one outage does not stop research.
        for provider_name, provider in (("Semantic Scholar", search_semantic_scholar), ("Crossref", search_crossref)):
            try:
                found = provider(query, limit=5)
                documents.extend(found)
                log(f"{provider_name} Search Agent", f"Retrieved {len(found)} records.")
            except Exception as exc:
                errors.append(f"{provider_name} search failed: {exc}")
                log(f"{provider_name} Search Agent", "Provider could not be reached; continuing with other sources.")
        try:
            wiki_docs = search_wikipedia(query, limit=2)
            documents.extend(wiki_docs)
            log("Web Research Agent", f"Retrieved {len(wiki_docs)} Wikipedia background sources.")
        except Exception as exc:
            errors.append(f"Wikipedia search failed: {exc}")
    else:
        try:
            documents = search_wikipedia(query, limit=6)
            log("Web Research Agent", f"Retrieved {len(documents)} Wikipedia reference pages.")
        except Exception as exc:
            errors.append(f"Wikipedia search failed: {exc}")
            log("Web Research Agent", "General web source retrieval failed.")

    if uploaded_pdf:
        pdf_text = uploaded_pdf.get("text", "").strip()
        if pdf_text:
            documents.append({
                "id": "uploaded-pdf", "title": uploaded_pdf.get("name") or "Uploaded research paper",
                "summary": pdf_text, "authors": [], "published": "",
                "url": "", "pdf_url": "", "source": "User-uploaded PDF",
                "categories": [],
            })
            log("PDF Analyzer", "Extracted text from the uploaded PDF and added it to evidence retrieval.")

    # Deduplicate by URL and remove empty source records.
    unique = []
    seen = set()
    for doc in documents:
        key = doc.get("url") or doc.get("id")
        if key and key not in seen and doc.get("summary"):
            seen.add(key)
            unique.append(doc)
    documents = unique
    if not documents:
        message = "No live sources were retrieved. Check your internet connection or try a more specific query."
        if errors:
            message += " Details: " + "; ".join(errors[:2])
        log("Search Agent", message)

    chunks = split_chunks(documents)
    relevant, retrieval_method = retrieve_chunks(query, chunks)
    if query_type == "general" and documents:
        topic = wiki_topic(query).lower()
        main = [c for c in chunks if c["title"].lower() == topic]
        if main:
            relevant = (main[:6] + [c for c in relevant if c not in main])[:8]
        hit = next((c for c in chunks if best_line(query, [c])), None)
        if hit and hit not in relevant:
            relevant = [hit] + relevant[:7]
    log("RAG Retrieval Agent", f"Created {len(chunks)} text chunks; selected {len(relevant)} using {retrieval_method}.")

    # Claims are source-linked excerpts, not automatically fact-verified claims.
    claims = []
    for index, chunk in enumerate(relevant, 1):
        claims.append({
            "citation_id": f"[{index}]", "claim": chunk["content"],
            "source_title": chunk["title"], "source": chunk["source"],
            "url": chunk["url"], "score": chunk.get("score", 0),
            "verification_status": "source-linked; factual truth not independently verified",
        })
    log("Evidence Linker", f"Linked {len(claims)} excerpts to their original source URLs; no truth score is claimed.")

    try:
        answer, llm_provider = call_llm(query, query_type, relevant)
    except Exception as exc:
        answer, llm_provider = "", "LLM request failed"
        errors.append(f"LLM request failed: {exc}")
    if not answer:
        answer = make_extractive_answer(query, relevant)
        line = best_line(query, relevant)
        if line:
            answer = f"**Most relevant line:** {line}\n\n{answer}"
    log("Report Writer", "Prepared an evidence-based report." if llm_provider not in ("No LLM API key configured", "LLM request failed") else "Prepared an extractive report; configure an LLM key for generated synthesis.")

    report_lines = [f"# AI Research Report: {query}\n", f"**Research type:** {query_type}  ", f"**Generated:** {datetime.now().astimezone().isoformat(timespec='minutes')}  ", f"**Synthesis engine:** {llm_provider}  ", f"**Retrieval:** {retrieval_method}\n", answer, "\n## Sources\n"]
    for index, chunk in enumerate(relevant, 1):
        link = f"[{chunk['title']}]({chunk['url']})" if chunk["url"] else chunk["title"]
        report_lines.append(f"- [{index}] {link} — {chunk['source']}")
    report_lines.append("\n> Evidence note: citations identify the retrieved source excerpts. They do not mean an independent fact-check has confirmed every claim.")

    return {
        "query": query, "query_type": query_type, "sub_questions": sub_questions,
        "documents": documents, "papers": [d for d in documents if d.get("source") == "arXiv"],
        "chunks": relevant, "claims": claims, "logs": logs,
        "answer_markdown": answer, "report_markdown": "\n".join(report_lines),
        "retrieval_method": retrieval_method, "llm_provider": llm_provider,
        "metrics": {"sources": len(documents), "chunks_created": len(chunks), "chunks_retrieved": len(relevant), "linked_excerpts": len(claims), "grounding_score": "Not calculated"},
        "errors": errors,
    }


class ResearchAgentHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DIRECTORY, **kwargs)

    def _json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/health":
            return self._json(200, {
                "ok": True, "version": APP_VERSION,
                "llm_configured": bool(os.environ.get("OPENAI_API_KEY") or os.environ.get("GEMINI_API_KEY")),
                "academic_sources": ["arXiv", "Semantic Scholar", "Crossref"],
                "general_sources": ["Wikipedia"],
            })
        if parsed.path == "/api/arxiv":
            params = urllib.parse.parse_qs(parsed.query)
            query = params.get("search_query", ["artificial intelligence"])[0]
            try:
                papers = search_arxiv(query, int(params.get("max_results", ["5"])[0]))
                return self._json(200, {"papers": papers})
            except Exception as exc:
                return self._json(502, {"error": str(exc), "papers": []})
        if parsed.path not in PUBLIC_FILES:
            return self._json(404, {"error": "Not found"})
        return super().do_GET()

    def do_HEAD(self) -> None:
        if urllib.parse.urlparse(self.path).path not in PUBLIC_FILES:
            return self._json(404, {"error": "Not found"})
        return super().do_HEAD()

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != "/api/research":
            return self._json(404, {"error": "Endpoint not found"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > MAX_PDF_BYTES * 2:
                return self._json(413, {"error": "Request is too large. PDF uploads are limited to 10 MB."})
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            uploaded_pdf = None
            encoded_pdf = payload.get("pdf_base64")
            if encoded_pdf:
                try:
                    pdf_bytes = base64.b64decode(encoded_pdf, validate=True)
                except (binascii.Error, ValueError):
                    return self._json(400, {"error": "The PDF upload data is invalid."})
                pdf_text = extract_pdf_text(pdf_bytes)
                uploaded_pdf = {"name": str(payload.get("pdf_name") or "Uploaded research paper")[:180], "text": pdf_text}
            result = run_research(str(payload.get("query", "")), uploaded_pdf=uploaded_pdf)
            return self._json(200, result)
        except ValueError as exc:
            return self._json(400, {"error": str(exc)})
        except Exception as exc:
            return self._json(500, {"error": f"Research pipeline failed: {exc}"})

    def log_message(self, fmt: str, *args: Any) -> None:
        print("[server] " + fmt % args)


def main() -> None:
    load_env()
    os.chdir(DIRECTORY)
    class ReusableThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
        allow_reuse_address = True
        daemon_threads = True
    with ReusableThreadingHTTPServer(("127.0.0.1", PORT), ResearchAgentHandler) as httpd:
        print("=" * 56)
        print(f"AI Research Agent {APP_VERSION} is running")
        print(f"Open: http://localhost:{PORT}")
        print(f"API:  http://localhost:{PORT}/api/health")
        print("Press Ctrl+C to stop")
        print("=" * 56)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nServer stopped.")


if __name__ == "__main__":
    main()
