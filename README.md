# 📓 AI Notebook

Your own NotebookLM-style app: upload PDFs, Word files, text and web links, then chat with them, and generate podcasts, slides, videos, mind maps, reports, flashcards, quizzes and infographics.

**Stack:** Python · Streamlit · Gemini API · PyMuPDF · LangChain · FAISS · SQLite · python-pptx · python-docx · Pillow · matplotlib · ffmpeg (via imageio-ffmpeg) · gTTS (speech fallback) · ddgs (web search)

## Features
| Section | What works |
|---|---|
| **Sources** | Multi-file upload (PDF/DOCX/TXT/MD), website links, editable notes, enable/disable/delete sources, web search with **Fast Research** (search + overview + pick results) and **Deep Research** (plans searches, reads pages, writes a cited report) |
| **Chat** | RAG answers with **page references**, follow-up questions, *simple English* toggle, one-click Summary / Detailed notes / Explain every topic / Podcast, save answers as notes |
| **Studio** | Audio Overview (2 speakers), Slide Deck (.pptx), Video Overview (.mp4), Mind Map (.png), Reports (.docx/.md), Flashcards (flip cards + Anki export), Quiz (auto-scored), Infographic (.png) |
| **App** | Create/rename/delete notebooks, everything saved in SQLite, preview + download every output, dark/light theme, mobile-friendly |

## 1. Run locally
```bash
git clone https://github.com/<you>/ai-notebook.git && cd ai-notebook
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
export GEMINI_API_KEY=your_key  # Windows PowerShell: $env:GEMINI_API_KEY="your_key"
python scripts/check_gemini.py  # verifies key + every model
streamlit run app.py
```
Get a free key at <https://aistudio.google.com/apikey>. No key? Run `AI_NOTEBOOK_DEMO=1 streamlit run app.py` to explore the UI with a fake offline AI.

## GitHub file names (important)
Folders and names must match exactly (lowercase, no spaces). `app.py` sits at the top level; the `core` folder sits next to it:
```
app.py   requirements.txt   packages.txt   README.md   Dockerfile   .gitignore
core/__init__.py  core/config.py  core/db.py  core/ingest.py  core/llm.py
core/rag.py  core/chat.py  core/research.py  core/studio.py  core/fake.py
```
Creating a file inside a folder on github.com: *Add file → Create new file*, then type the **full path** in the name box, e.g. `core/db.py` (typing `/` creates the folder), paste the code, *Commit*.
Required to run: `app.py`, `requirements.txt` and the `core/` files. Optional: `Dockerfile`, `tests/`, `scripts/`, `.streamlit/`, `.env.example`.

## 2. Put it on GitHub
```bash
git init && git add . && git commit -m "AI Notebook"
git branch -M main
git remote add origin https://github.com/<you>/ai-notebook.git
git push -u origin main
```
`.gitignore` already keeps your `.env`, secrets and `data/` out of the repo. **Never commit your API key.**

## 3. Deploy
**Option A — Streamlit Community Cloud (easiest, free)**
1. <https://share.streamlit.io> → *New app* → pick your repo, branch `main`, file `app.py`.
2. *Advanced settings → Secrets*: `GEMINI_API_KEY = "your_key"`.
3. Deploy. ⚠️ Storage there is **not permanent**: notebooks can reset when the app restarts. Fine for demos.

**Option B — Docker on Render / Railway / Fly.io / any VPS (recommended for real use)**
Use the included `Dockerfile`, set env var `GEMINI_API_KEY`, and attach a **persistent disk mounted at `/data`** (SQLite, indexes and generated files live there).
```bash
docker build -t ai-notebook .
docker run -p 8501:8501 -e GEMINI_API_KEY=your_key -v ainotebook_data:/data ai-notebook
```

**Option C — Hugging Face Spaces** → create a *Docker* Space, push this repo, add `GEMINI_API_KEY` as a secret, enable persistent storage.

> Public deployment tip: this app has **no user login**. Anyone with the URL uses your key and sees the notebooks. Keep it private (or don't set the key, so each visitor pastes their own), or add auth before sharing publicly.

## Configuration
Environment variables: `GEMINI_API_KEY`, `GEMINI_TEXT_MODEL`, `GEMINI_EMBED_MODEL`, `GEMINI_TTS_MODEL`, `GEMINI_IMAGE_MODEL`, `AI_NOTEBOOK_DATA`, `MAX_CORPUS_CHARS`.
Google renames models often; if a feature errors with "model not found", change the matching variable.

## Project layout
```
app.py              Streamlit UI (Sources / Chat / Studio)
core/db.py          SQLite storage
core/ingest.py      PDF (PyMuPDF), DOCX, TXT, safe web fetching
core/rag.py         LangChain splitter + FAISS index per notebook
core/chat.py        Grounded answers with page citations
core/research.py    Fast / Deep research
core/studio.py      The 8 Studio generators
core/llm.py         Gemini wrapper (text, embeddings, TTS, images, retries, friendly errors)
core/fake.py        Offline fake AI for tests/demo
tests/              pytest suite (AI_NOTEBOOK_DEMO=1 pytest -q)
```

## Security notes
API key comes from env/secrets (or is typed into the sidebar and kept only in session memory). Website fetching blocks private/internal addresses (SSRF), limits download size, and uploads are size-limited. Add authentication before exposing publicly.

## Limits
Scanned PDFs without text need OCR first. Very large notebooks are truncated to ~400k characters for Studio generation. Free Gemini keys have rate limits; the app retries and shows a clear message.
