"""AI Notebook — a self-hosted NotebookLM-style study app (Streamlit + Gemini + LangChain + FAISS + SQLite)."""
import io
import os
import sys
from pathlib import Path

import streamlit as st

st.set_page_config(page_title="AI Notebook", page_icon="📓", layout="wide", initial_sidebar_state="auto")

# Make sure the project folder is importable, and give a clear message if files were uploaded wrongly to GitHub.
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
_missing = [f"core/{n}.py" for n in ("config", "db", "ingest", "llm", "rag", "chat", "research", "studio")
            if not (ROOT / "core" / f"{n}.py").exists()]
if _missing:
    st.error("Some project files are missing from your GitHub repository, so the app cannot start.")
    st.markdown("**Missing files** (they must be inside a folder named `core`, in the same place as `app.py`):")
    st.code("\n".join(_missing))
    st.caption(f"app.py is located at: {ROOT}")
    st.stop()

from core import chat, config, db, ingest, rag, research, studio  # noqa: E402
from core.llm import LLMError  # noqa: E402
db.init()

# ------------------------------------------------------------------ theme
def inject_theme(dark):
    c = dict(bg="#0e1117", fg="#e6e8ec", card="#171b24", border="#2a3040", acc="#8ab4f8", btn="#2563eb") if dark else \
        dict(bg="#ffffff", fg="#1f2328", card="#f4f6fa", border="#d8dee9", acc="#1a73e8", btn="#1a73e8")
    st.markdown(f"""<style>
    .stApp, [data-testid="stHeader"] {{ background:{c['bg']}; color:{c['fg']}; }}
    [data-testid="stSidebar"] {{ background:{c['card']}; }}
    .stApp p, .stApp label, .stApp span, .stApp li, .stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp div[data-testid="stMarkdownContainer"] {{ color:{c['fg']}; }}
    .stApp textarea, .stApp input, div[data-baseweb="select"] > div {{ background:{c['card']} !important; color:{c['fg']} !important; border-color:{c['border']} !important; }}
    .stApp .stButton>button, .stApp .stDownloadButton>button {{ background:{c['card']}; color:{c['fg']}; border:1px solid {c['border']}; border-radius:12px; }}
    .stApp .stButton>button:hover, .stApp .stDownloadButton>button:hover {{ border-color:{c['acc']}; color:{c['acc']}; }}
    .stApp .stButton>button[kind="primary"] {{ background:{c['btn']} !important; color:#fff !important; border:none; }}
    .stApp .stButton>button[kind="primary"] * {{ color:#fff !important; }}
    [data-testid="stExpander"], [data-testid="stChatMessage"], [data-testid="stForm"] {{ background:{c['card']}; border:1px solid {c['border']}; border-radius:14px; }}
    .stTabs [data-baseweb="tab-list"] {{ gap:6px; overflow-x:auto; }}
    .stTabs [data-baseweb="tab"] {{ border-radius:10px 10px 0 0; padding:8px 18px; }}
    [data-testid="stPopover"] button, [data-testid="stFileUploaderDropzone"], [data-testid="stFileUploaderDropzone"] button,
    [data-testid="stAlert"], [data-testid="stAlertContainer"], [data-testid="stAlert"] > div, [data-testid="stPopoverBody"], div[data-baseweb="popover"] > div, ul[role="listbox"], [data-testid="stVerticalBlockBorderWrapper"] {{
        background:{c['card']} !important; color:{c['fg']} !important; border-color:{c['border']} !important; }}
    [data-testid="stAlert"] *, [data-testid="stFileUploaderDropzone"] *, [data-testid="stPopover"] button *, li[role="option"] {{ color:{c['fg']} !important; }}
    .stApp {{ color-scheme:{'dark' if dark else 'light'}; }}
    .block-container {{ padding-top:2rem; max-width:1250px; }}
    @media (max-width:640px) {{ .stApp h1 {{ font-size:1.6rem !important; }} .block-container {{ padding:1rem .6rem; }} .stTabs [data-baseweb="tab"] {{ padding:6px 10px; font-size:.9rem; }} }}
    </style>""", unsafe_allow_html=True)


# ------------------------------------------------------------------ AI client
def _secret(name):
    try:
        return st.secrets.get(name)
    except Exception:  # no secrets file
        return None


@st.cache_resource(show_spinner=False)
def make_llm(key, demo):
    if demo:
        from core.fake import FakeLLM
        return FakeLLM()
    from core.llm import Gemini
    return Gemini(key)


def get_llm():
    if config.DEMO_MODE:
        return make_llm("", True)
    key = os.getenv("GEMINI_API_KEY") or _secret("GEMINI_API_KEY") or st.session_state.get("user_key", "")
    return make_llm(key, False) if key else None


def safe(fn, *a, **kw):
    """Run an AI/IO call and show friendly errors instead of stack traces."""
    try:
        return fn(*a, **kw)
    except (LLMError, ingest.IngestError, research.ResearchError, ValueError) as e:
        st.error(str(e))
    except Exception as e:  # noqa
        st.error(f"Something went wrong: {e}")
    return None


# ------------------------------------------------------------------ sidebar
def cb_new():
    name = st.session_state.get("new_name", "").strip() or "Untitled notebook"
    st.session_state.nb_id = db.create_notebook(name)
    st.session_state.new_name = ""


def cb_rename():
    db.rename_notebook(st.session_state.nb_id, st.session_state.get("rename_to", ""))


def cb_delete():
    db.delete_notebook(st.session_state.nb_id)
    left = db.list_notebooks()
    st.session_state.nb_id = left[0]["id"] if left else db.create_notebook("My first notebook")


def sidebar():
    with st.sidebar:
        st.markdown("## 📓 AI Notebook")
        st.toggle("🌙 Dark mode", key="dark")
        nbs = db.list_notebooks() or [{"id": db.create_notebook("My first notebook"), "name": "My first notebook"}]
        names = {n["id"]: n["name"] for n in nbs}
        if st.session_state.get("nb_id") not in names:
            st.session_state.nb_id = nbs[0]["id"]
        st.selectbox("Notebook", list(names), format_func=names.get, key="nb_id")
        with st.popover("➕ New notebook", use_container_width=True):
            st.text_input("Name", key="new_name")
            st.button("Create", on_click=cb_new, key="b_new", type="primary")
        with st.popover("✏️ Rename", use_container_width=True):
            st.text_input("New name", value=names[st.session_state.nb_id], key=f"rename_to")
            st.button("Save name", on_click=cb_rename, key="b_ren", type="primary")
        with st.popover("🗑️ Delete", use_container_width=True):
            st.warning("Deletes this notebook with all sources, chats and Studio files.")
            if st.checkbox("I understand", key="del_ok"):
                st.button("Delete notebook", on_click=cb_delete, key="b_del")
        st.divider()
        if config.DEMO_MODE:
            st.info("Demo mode: fake offline AI.")
        elif not (os.getenv("GEMINI_API_KEY") or _secret("GEMINI_API_KEY")):
            st.text_input("Gemini API key", type="password", key="user_key",
                          help="Kept only in this browser session, never saved to disk. "
                               "Get a free key at aistudio.google.com/apikey")
        st.caption(f"Model: {config.TEXT_MODEL}")


# ------------------------------------------------------------------ SOURCES
def add_items(nb, llm, items):
    """items: list of dict(name, kind, origin, pages). Saves + indexes."""
    for it in items:
        db.add_source(nb, it["name"], it["kind"], it["origin"], it["pages"])
    with st.spinner("Indexing sources for search…"):
        try:
            rag.ensure_index(nb, llm)
        except LLMError as e:
            st.warning(f"Saved, but indexing failed ({e}). It will be retried automatically on your next question.")


def tab_sources(nb, llm):
    left, right = st.columns([5, 6], gap="large")
    with left:
        st.subheader("➕ Add sources")
        ver = st.session_state.setdefault("up_ver", 0)
        files = st.file_uploader("Upload PDF, Word, text or Markdown files", type=["pdf", "docx", "txt", "md"],
                                 accept_multiple_files=True, key=f"up{ver}")
        if st.button("Add uploaded files", disabled=not files, type="primary", key="b_up"):
            items = []
            for f in files:
                try:
                    kind, pages = ingest.parse_file(f.name, f.getvalue())
                    items.append({"name": f.name, "kind": kind, "origin": "upload", "pages": pages})
                except ingest.IngestError as e:
                    st.error(f"{f.name}: {e}")
            if items:
                add_items(nb, llm, items)
                st.session_state.up_ver += 1
                st.rerun()
        nv = st.session_state.setdefault("nv", 0)   # versioned keys let us clear inputs after saving
        url = st.text_input("Website link", placeholder="https://example.com/article", key=f"url_in{nv}")
        if st.button("Add website", disabled=not url.strip(), key="b_url"):
            with st.spinner("Fetching page…"):
                item = safe(ingest.fetch_url, url)
            if item:
                add_items(nb, llm, [item])
                st.session_state.nv += 1
                st.rerun()
        with st.expander("📝 Create a note"):
            nt = st.text_input("Note title", key=f"note_t{nv}")
            nb_text = st.text_area("Note text", height=140, key=f"note_x{nv}")
            if st.button("Save note", disabled=not nb_text.strip(), key="b_note"):
                add_items(nb, llm, [{"name": "📝 " + (nt.strip() or "Untitled note"), "kind": "note", "origin": "note",
                                     "pages": [{"page": 1, "text": nb_text.strip()}]}])
                st.session_state.nv += 1
                st.rerun()

    with right:
        srcs = db.list_sources(nb)
        st.subheader(f"📚 Sources ({len(srcs)})")
        if not srcs:
            st.info("No sources yet. Upload a file, paste a link, write a note, or run a web search below.")
        icons = {"pdf": "📕", "docx": "📘", "text": "📄", "web": "🌐", "note": "📝"}
        for s in srcs:
            c1, c2, c3 = st.columns([6, 2, 1])
            on = c1.checkbox(f"{icons.get(s['kind'], '📄')} {s['name']}", value=bool(s["active"]), key=f"act{s['id']}",
                             help="Untick to exclude this source from chat and Studio.")
            if on != bool(s["active"]):
                db.set_active(s["id"], on); st.rerun()
            c2.caption("✅ indexed" if s["indexed"] else "⏳ pending")
            if c3.button("🗑️", key=f"del{s['id']}", help="Remove source"):
                rag.remove_source(nb, s["id"], llm); db.delete_source(s["id"]); st.rerun()
            with st.expander("Preview / edit", expanded=False):
                full = next(x for x in db.list_sources(nb, True) if x["id"] == s["id"])
                if s["kind"] == "note":
                    t = st.text_area("Edit", full["pages"][0]["text"], key=f"edit{s['id']}", height=160)
                    if st.button("Save changes", key=f"sv{s['id']}"):
                        rag.remove_source(nb, s["id"], llm); db.update_source(s["id"], s["name"], t)
                        add_items(nb, llm, []); st.rerun()
                else:
                    st.caption(s["origin"] if s["kind"] == "web" else f"{len(full['pages'])} page(s)")
                    st.text("\n\n".join(p["text"] for p in full["pages"][:2])[:1500] + " …")

    st.divider()
    st.subheader("🔎 Search the web for new sources")
    mode = st.radio("Mode", ["⚡ Fast Research", "🔬 Deep Research"], horizontal=True, key="rmode",
                    help="Fast: quick search + overview. Deep: plans several searches, reads pages and writes a cited report.")
    topic = st.text_input("What do you want to research?", key="rtopic")
    if st.button("Run research", disabled=not topic.strip(), type="primary", key="b_res"):
        if mode.startswith("⚡"):
            with st.spinner("Searching…"):
                st.session_state.research = {"kind": "fast", "topic": topic, **(safe(research.fast_research, llm, topic) or {})}
        else:
            with st.status("Deep research in progress…", expanded=True) as stt:
                res = safe(research.deep_research, llm, topic, lambda m: stt.write(m))
                stt.update(label="Done" if res else "Failed", state="complete" if res else "error")
            st.session_state.research = {"kind": "deep", "topic": topic, **(res or {})}
    r = st.session_state.get("research")
    if r and (r.get("results") or r.get("report")):
        if r["kind"] == "fast":
            st.markdown(r["summary"])
            picks = []
            for i, x in enumerate(r["results"]):
                if st.checkbox(f"**{x['title']}** — {x['url']}", key=f"pick{i}", help=x["snippet"]):
                    picks.append(x)
            if st.button("Add selected as sources", disabled=not picks, key="b_addpicks"):
                got = []
                for x in picks:
                    it = safe(ingest.fetch_url, x["url"])
                    if it:
                        got.append(it)
                if got:
                    add_items(nb, llm, got); st.session_state.research = None; st.rerun()
        else:
            st.markdown(r["report"])
            st.caption(f"Read {len(r['sources'])} pages. Queries: " + "; ".join(r["queries"]))
            if st.button("Add report + all pages as sources", key="b_adddeep", type="primary"):
                items = [{"name": f"🔬 Deep research: {r['topic'][:50]}", "kind": "note", "origin": "research",
                          "pages": ingest.paginate(r["report"])}] + r["sources"]
                add_items(nb, llm, items); st.session_state.research = None; st.rerun()


# ------------------------------------------------------------------ CHAT
def render_msg(m):
    with st.chat_message(m["role"]):
        st.markdown(m["content"])
        if m["refs"]:
            with st.expander(f"📄 Page references ({len(m['refs'])})"):
                for r in m["refs"]:
                    st.markdown(f"**{r['source']}** · page {r['page']}")
                    st.caption(r["snippet"] + "…")


def tab_chat(nb, llm):
    top = st.columns([3, 1])
    simple = top[0].toggle("🧒 Explain in simple English", value=True, key="simple")
    if top[1].button("Clear chat", key="b_clr"):
        db.clear_messages(nb); st.rerun()
    qa = st.columns(4)
    quick = None
    if qa[0].button("📋 Summary", key="q_sum", use_container_width=True): quick = ("Summarize all my sources.", "summary")
    if qa[1].button("🗒️ Detailed notes", key="q_notes", use_container_width=True): quick = ("Create detailed study notes.", "notes")
    if qa[2].button("💡 Explain every topic", key="q_exp", use_container_width=True): quick = ("Explain every topic in simple English.", "explain")
    if qa[3].button("🎙️ Podcast", key="q_pod", use_container_width=True): quick = ("podcast", "podcast")

    msgs = db.get_messages(nb)
    if not msgs:
        st.info("Ask anything about your sources — answers include page references. Follow-up questions work too.")
    for i, m in enumerate(msgs):
        render_msg(m)
        if m["role"] == "assistant" and st.button("💾 Save to notes", key=f"sn{m['id']}"):
            add_items(nb, llm, [{"name": f"📝 Chat note #{m['id']}", "kind": "note", "origin": "chat",
                                 "pages": [{"page": 1, "text": m["content"]}]}])
            st.toast("Saved as a note source"); st.rerun()

    prompt = st.chat_input("Ask a question about your sources…")
    if not (prompt or quick):
        return
    if not db.list_sources(nb):
        st.warning("Add a source first (Sources tab)."); return
    if quick and quick[1] == "podcast":
        with st.spinner("Recording podcast… (this can take a minute)"):
            res = safe(run_studio, "audio", llm, nb, {"style": "Deep dive", "minutes": 4, "focus": ""})
        if res:
            db.add_message(nb, "assistant", "🎙️ Your podcast is ready — find it in **Studio → Audio Overview**.")
            st.rerun()
        return
    text, mode = (prompt, "qa") if prompt else quick
    db.add_message(nb, "user", text)
    with st.chat_message("user"):
        st.markdown(text)
    with st.chat_message("assistant"), st.spinner("Thinking…"):
        out = safe(chat.ask, llm, nb, text, simple, mode)
    if out:
        db.add_message(nb, "assistant", out[0], out[1])
    st.rerun()


# ------------------------------------------------------------------ STUDIO
TOOLS = [("audio", "🎙️", "Audio Overview"), ("slides", "📊", "Slide Deck"), ("video", "🎬", "Video Overview"),
         ("mindmap", "🧠", "Mind Map"), ("report", "📑", "Reports"), ("flashcards", "🃏", "Flashcards"),
         ("quiz", "❓", "Quiz"), ("infographic", "🖼️", "Infographic")]


def run_studio(kind, llm, nb, o, progress=lambda m: None):
    corpus = db.corpus(nb)
    if not corpus:
        raise ValueError("Add at least one active source first.")
    if kind == "audio":
        data, files = studio.audio_overview(llm, corpus, o["style"], o["minutes"], o["focus"]); title = f"Podcast · {o['style']}"
    elif kind == "slides":
        data, files = studio.slide_deck(llm, corpus, o["n"], o["theme"]); title = data.get("title", "Slide deck")
    elif kind == "video":
        data, files = studio.video_overview(llm, corpus, o["n"], o["theme"], progress); title = data.get("title", "Video overview")
    elif kind == "mindmap":
        data, files = studio.mind_map(llm, corpus); title = f"Mind map · {data['name']}"
    elif kind == "report":
        data, files = studio.report(llm, corpus, o["rtype"], o["simple"]); title = o["rtype"]
    elif kind == "flashcards":
        data, files = studio.flashcards(llm, corpus, o["n"]); title = f"{len(data['cards'])} flashcards"
    elif kind == "quiz":
        data, files = studio.quiz(llm, corpus, o["n"], o["diff"]); title = f"{len(data['questions'])}-question quiz"
    else:
        data, files = studio.infographic(llm, corpus, o["theme"], o["img"]); title = data.get("title", "Infographic")
    return db.save_artifact(nb, kind, title, data, files)


def options_ui(kind):
    o = {}
    if kind == "audio":
        a, b = st.columns(2)
        o["style"] = a.selectbox("Format", ["Deep dive", "Brief", "Critique", "Debate"], key="o_style")
        o["minutes"] = b.slider("Length (minutes)", 2, 10, 4, key="o_min")
        o["focus"] = st.text_input("Focus on (optional)", key="o_focus")
    elif kind in ("slides", "video"):
        a, b = st.columns(2)
        o["n"] = a.slider("Number of slides" if kind == "slides" else "Number of scenes", 3, 15 if kind == "slides" else 8, 6, key=f"o_n{kind}")
        o["theme"] = b.selectbox("Theme", list(studio.THEMES), key=f"o_th{kind}")
    elif kind == "report":
        o["rtype"] = st.selectbox("Report type", list(studio.REPORT_TYPES), key="o_rt")
        o["simple"] = st.toggle("Simple English", True, key="o_rs")
    elif kind == "flashcards":
        o["n"] = st.slider("Number of cards", 5, 40, 15, key="o_fc")
    elif kind == "quiz":
        a, b = st.columns(2)
        o["n"] = a.slider("Questions", 5, 25, 10, key="o_qn")
        o["diff"] = b.selectbox("Difficulty", ["Easy", "Medium", "Hard"], 1, key="o_qd")
    elif kind == "infographic":
        a, b = st.columns(2)
        o["theme"] = a.selectbox("Theme", list(studio.THEMES), key="o_ith")
        o["img"] = b.toggle("AI illustration (Gemini image)", True, key="o_iimg")
    return o


def dl(art, name, label, mime, key=None):
    data = db.read_file(art, name)
    if data:
        st.download_button(label, data, file_name=name, mime=mime, key=key or f"dl{art['id']}{name}")


def render_artifact(art):
    k, d, aid = art["kind"], art["data"], art["id"]
    if k == "audio":
        data = db.read_file(art, d["audio"])
        if data:
            st.audio(data, format="audio/wav" if d["audio"].endswith("wav") else "audio/mpeg")
        dl(art, d["audio"], "⬇️ Download audio", "audio/wav" if d["audio"].endswith("wav") else "audio/mpeg")
        with st.expander("Transcript"):
            for t in d["script"]:
                st.markdown(f"**{t['speaker']}:** {t['text']}")
    elif k == "slides":
        cols = st.columns(2)
        for i in range(len(d["slides"])):
            cols[i % 2].image(studio.render_slide(d, i, d.get("theme", "Ocean")), caption=f"Slide {i + 1}")
        dl(art, "slides.pptx", "⬇️ Download PowerPoint (.pptx)",
           "application/vnd.openxmlformats-officedocument.presentationml.presentation")
    elif k == "video":
        if d.get("warning"):
            st.warning(d["warning"])
        v = db.read_file(art, "video.mp4")
        if v:
            st.video(v)
        dl(art, "video.mp4", "⬇️ Download video (.mp4)", "video/mp4")
        with st.expander("Narration script"):
            for i, s in enumerate(d["slides"]):
                st.markdown(f"**{i + 1}. {s['title']}** — {s.get('narration', '')}")
    elif k == "mindmap":
        st.image(db.read_file(art, "mindmap.png"))
        dl(art, "mindmap.png", "⬇️ Download PNG", "image/png")
    elif k == "report":
        st.markdown(d["markdown"])
        c = st.columns(2)
        with c[0]: dl(art, "report.docx", "⬇️ Word (.docx)", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        with c[1]: dl(art, "report.md", "⬇️ Markdown (.md)", "text/markdown")
    elif k == "flashcards":
        cards = d["cards"]; ik, fk = f"fc_i{aid}", f"fc_f{aid}"
        i = st.session_state.setdefault(ik, 0); flipped = st.session_state.setdefault(fk, False)
        c = cards[i]
        st.markdown(f"##### Card {i + 1} / {len(cards)}")
        with st.container(border=True):
            st.markdown(f"### {'💡 ' + c['a'] if flipped else '❓ ' + c['q']}")
        b = st.columns(3)
        if b[0].button("⬅️ Prev", key=f"fp{aid}", disabled=i == 0):
            st.session_state[ik] = i - 1; st.session_state[fk] = False; st.rerun()
        if b[1].button("🔄 Flip", key=f"ff{aid}", use_container_width=True):
            st.session_state[fk] = not flipped; st.rerun()
        if b[2].button("Next ➡️", key=f"fn{aid}", disabled=i == len(cards) - 1):
            st.session_state[ik] = i + 1; st.session_state[fk] = False; st.rerun()
        dl(art, "flashcards_anki.tsv", "⬇️ Download for Anki (.tsv)", "text/tab-separated-values")
    elif k == "quiz":
        qs = d["questions"]
        with st.form(f"quiz{aid}"):
            answers = [st.radio(f"**{i + 1}. {q['question']}**", q["options"], index=None, key=f"qa{aid}_{i}")
                       for i, q in enumerate(qs)]
            done = st.form_submit_button("Submit answers", type="primary")
        if done:
            score = sum(a == q["options"][q["answer_index"]] for a, q in zip(answers, qs))
            pct = round(100 * score / len(qs))
            (st.success if pct >= 70 else st.warning)(f"Score: **{score} / {len(qs)}** ({pct}%)")
            for i, (a, q) in enumerate(zip(answers, qs)):
                ok = a == q["options"][q["answer_index"]]
                with st.expander(f"{'✅' if ok else '❌'} Question {i + 1}"):
                    st.write(f"Your answer: {a or '—'}")
                    st.write(f"Correct answer: **{q['options'][q['answer_index']]}**")
                    st.caption(f"{q.get('explanation', '')}  ({q.get('page_ref', '')})")
        dl(art, "quiz.txt", "⬇️ Download quiz with answers", "text/plain")
    elif k == "infographic":
        st.image(db.read_file(art, "infographic.png"))
        dl(art, "infographic.png", "⬇️ Download PNG", "image/png")


def tab_studio(nb, llm):
    st.session_state.setdefault("tool", "audio")
    cols = st.columns(4)
    for i, (k, ic, nm) in enumerate(TOOLS):
        if cols[i % 4].button(f"{ic} {nm}", key=f"tool_{k}", use_container_width=True,
                              type="primary" if st.session_state.tool == k else "secondary"):
            st.session_state.tool = k; st.rerun()
    kind = st.session_state.tool
    name = next(f"{ic} {nm}" for k, ic, nm in TOOLS if k == kind)
    st.subheader(name)
    o = options_ui(kind)
    if st.button(f"✨ Generate {name.split(' ', 1)[1]}", type="primary", key=f"gen_{kind}"):
        with st.status("Generating…", expanded=True) as stt:
            try:
                run_studio(kind, llm, nb, o, lambda m: stt.write(m))
                stt.update(label="Done!", state="complete")
            except (LLMError, ValueError, RuntimeError) as e:
                stt.update(label="Failed", state="error"); st.error(str(e))
            except Exception as e:  # noqa
                stt.update(label="Failed", state="error"); st.error(f"Unexpected error: {e}")
    arts = db.list_artifacts(nb, kind)
    st.markdown(f"#### Saved ({len(arts)})")
    if not arts:
        st.caption("Nothing generated yet.")
    for n, a in enumerate(arts):
        with st.expander(f"{a['title']}  ·  {a['created'][:16]}", expanded=n == 0):
            render_artifact(a)
            if st.button("🗑️ Delete", key=f"da{a['id']}"):
                db.delete_artifact(a); st.rerun()


# ------------------------------------------------------------------ main
st.session_state.setdefault("dark", False)
sidebar()
inject_theme(st.session_state.dark)
nb = st.session_state.nb_id
nb_name = next(n["name"] for n in db.list_notebooks() if n["id"] == nb)
st.title(f"📓 {nb_name}")
llm = get_llm()
if llm is None:
    st.info("👈 Enter your **Gemini API key** in the sidebar to start (free key: https://aistudio.google.com/apikey).")
    st.stop()
t1, t2, t3 = st.tabs(["📚 Sources", "💬 Chat", "🎬 Studio"])
with t1: tab_sources(nb, llm)
with t2: tab_chat(nb, llm)
with t3: tab_studio(nb, llm)
