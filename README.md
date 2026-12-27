# AI Research Agent 3.0

A multi-source research assistant that classifies a question, selects a relevant retrieval path, collects source material, ranks evidence chunks, links excerpts to source URLs, and produces a research report.

## What works in this version

- **Question classification:** routes academic/research questions to arXiv and general/history/place questions to Wikipedia.
- **Multi-source academic search:** retrieves paper metadata and abstracts from arXiv, Semantic Scholar, and Crossref. Provider failures are isolated so one unavailable API does not stop the remaining research pipeline.
- **General knowledge retrieval:** searches Wikipedia pages and fetches their summaries. This is useful for questions such as “What is the history of Tirupati?”
- **Text chunking and retrieval:** splits retrieved source text into overlapping chunks and ranks them for the query.
- **Optional dense semantic retrieval:** when `sentence-transformers` and `scikit-learn` are installed, it creates sentence embeddings and ranks chunks with cosine similarity. Otherwise, it clearly reports that keyword retrieval is being used.
- **Optional LLM synthesis:** supports OpenAI or Gemini API keys. Without a key, it produces an extractive evidence report rather than pretending an LLM generated it.
- **Evidence linking:** connects excerpts to their original source URLs. This is source linking, not proof that every claim is true; no fake grounding score is displayed.
- **PDF paper analysis:** upload a text-based PDF (up to 10 MB / 80 pages); extracted text is added to retrieval alongside live sources. OCR for scanned PDFs is not included.
- **Research synthesis:** prompts the configured LLM to identify methods, limitations, and potential research gaps, while distinguishing evidence from cautious inference. This is not a novelty guarantee or independent fact-check.
- **Markdown and BibTeX export** from the web interface.
- **Browser voice input and read-aloud:** uses the browser Web Speech API when supported (usually Chrome/Edge; microphone access requires localhost or HTTPS).

## Requirements

- Python 3.10+ (Python 3.11 recommended)
- Internet connection for live source retrieval
- A modern browser

The core application uses only Python's standard library.

### Optional semantic embeddings

To enable dense embeddings, install:

```bash
pip install -r requirements-optional.txt
```

The optional dependencies also include `pypdf` for PDF text extraction. Install them with the command above.

The first semantic search may download the configured model from Hugging Face. If the model cannot load, the app falls back to keyword relevance and reports that fact in the result.

## Setup

1. Download or clone this repository.
2. Open a terminal in the project folder.
3. (Optional) Copy `.env.example` to `.env` and add **your own** OpenAI or Gemini API key. Never commit `.env` to GitHub.
4. Start the app:

```bash
python server.py
```

5. Open `http://localhost:8000`.

## Example questions

- `What is the history of Tirupati?` — general/history route (Wikipedia sources).
- `What is the history of my village, Anantapur district?` — general route; source coverage depends on available pages.
- `Find research papers about explainable AI in healthcare` — academic route (arXiv plus background sources).
- `Compare retrieval augmented generation and long-context language models` — academic route.

## API

### Health check

`GET /api/health`

### Run research

`POST /api/research`

```json
{"query": "What is the history of Tirupati?"}
```

### Direct arXiv search

`GET /api/arxiv?search_query=machine%20learning&max_results=5`

## Project structure

| File | Purpose |
|---|---|
| `index.html` | Web interface |
| `style.css` | Interface styling |
| `app.js` | Frontend, API calls, report rendering, voice controls |
| `server.py` | HTTP server, classifier, multi-provider source search, chunking, retrieval and report pipeline |
| `tests/` | Offline unit tests for query classification, planning, chunking and validation |
| `agent_backend.py` | Command-line entry point for the same pipeline |
| `.env.example` | Optional API configuration template |
| `requirements-optional.txt` | Optional semantic embedding packages |

## Important limitations

- General knowledge search currently uses Wikipedia, not a full commercial web search engine. Some villages or local places may have little or no coverage.
- Academic retrieval uses arXiv, Semantic Scholar, and Crossref. PubMed and Google Scholar are not integrated. Crossref and Semantic Scholar may omit abstracts for some records, so those records are skipped when no usable abstract is available.
- Source excerpts are linked to their pages, but an independent fact-checking model is not implemented. The UI therefore does not label excerpts as “verified claims” and does not invent a grounding score.
- The optional LLM writes from retrieved evidence; it can still make mistakes. Check important facts against the original sources.
- Voice support depends on browser speech APIs and browser permissions.
- PDF extraction works for text-based PDFs; scanned/image-only PDFs require OCR, which is not included.
- Research-gap suggestions are evidence-based prompts for further investigation, not proof of novelty. Independent claim-level fact verification and genuinely autonomous multi-agent execution are not implemented.

## Security

- Keep API keys in `.env` only.
- Do not upload `.env` to GitHub.
- The local server binds to `127.0.0.1` by default and is intended for local development.
