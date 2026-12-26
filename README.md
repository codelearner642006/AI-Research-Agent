# 🤖 AI Research Agent (Prototype)

A student project that takes a research topic, fetches related papers from **arXiv**, and shows them as a simple report with references.

## ✨ What works

- 🔎 Live paper search using the arXiv API
- 📝 Report with excerpts from paper abstracts, numbered by source
- 📚 Reference list with PDF links
- 📤 Export the report as Markdown and references as BibTeX
- 🖥️ Web interface with a step-by-step pipeline view

## 🚧 Not implemented yet

- Vector embeddings and semantic retrieval (RAG)
- Automatic citation verification
- LLM-generated summaries in the web app (the pipeline steps are a simulation)
- Semantic Scholar and vector database integration
- Benchmark comparison and analysis

If the live search fails, the app shows built-in **sample data** and says so in the log.

## 🛠️ Tech stack

Python (standard library HTTP server), JavaScript, HTML, CSS, arXiv API

## ▶️ How to run

1. Install Python 3.
2. Download or clone this repository.
3. In the project folder, run:

```bash
python server.py
```

4. Open `http://localhost:8000` in your browser.

## 📂 Project structure

| File | Purpose |
|---|---|
| `index.html` | Web interface |
| `style.css` | Styling |
| `app.js` | Search, pipeline view and report |
| `server.py` | Local web server and arXiv proxy |
| `agent_backend.py` | Experimental Python version of the pipeline (not used by the web app) |

## 🗺️ Next steps

1. Add embeddings and similarity search
2. Add LLM summaries
3. Check each claim against its source
