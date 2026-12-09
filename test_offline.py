"""Offline tests (no API key needed). Run: AI_NOTEBOOK_DEMO=1 pytest -q"""
import io
import os
import tempfile

os.environ["AI_NOTEBOOK_DEMO"] = "1"
os.environ["AI_NOTEBOOK_DATA"] = tempfile.mkdtemp()

import pymupdf
from streamlit.testing.v1 import AppTest

from core import db, ingest, studio
from core.fake import FakeLLM


def make_pdf():
    doc = pymupdf.open()
    for t in ("Photosynthesis converts light into sugar.", "Mitochondria produce ATP."):
        doc.new_page().insert_text((72, 72), t)
    return doc.tobytes()


def test_pdf_pages():
    kind, pages = ingest.parse_file("bio.pdf", make_pdf())
    assert kind == "pdf" and [p["page"] for p in pages] == [1, 2]


def test_docx_and_txt():
    import docx
    d = docx.Document(); d.add_paragraph("Hello world"); b = io.BytesIO(); d.save(b)
    assert ingest.parse_file("a.docx", b.getvalue())[0] == "docx"
    assert ingest.parse_file("a.txt", b"hello")[0] == "text"


def test_ssrf_blocked():
    import pytest
    with pytest.raises(ingest.IngestError):
        ingest.fetch_url("http://127.0.0.1:8000/secret")


def test_report_docx():
    d, f = studio.report(FakeLLM(), "x", "Study guide")
    assert len(f["report.docx"]) > 1000


def test_full_app_flow():
    at = AppTest.from_file(os.path.join(os.path.dirname(__file__), "..", "app.py"), default_timeout=60).run()
    assert not at.exception, at.exception
    # note -> source
    at.text_area(key="note_x0").set_value("Cells are the basic unit of life."); at.run()
    at.button(key="b_note").click().run()
    assert not at.exception and len(db.list_sources(at.session_state.nb_id)) == 1
    # chat
    at.chat_input[0].set_value("What are cells?").run()
    assert not at.exception
    msgs = db.get_messages(at.session_state.nb_id)
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    # every Studio tool
    for k in ("audio", "slides", "video", "mindmap", "report", "flashcards", "quiz", "infographic"):
        at.button(key=f"tool_{k}").click().run()
        at.button(key=f"gen_{k}").click().run()
        assert not at.exception, (k, at.exception)
        assert not at.error, (k, [e.value for e in at.error])
        assert len(db.list_artifacts(at.session_state.nb_id, k)) == 1, k
    # notebook create / rename / delete
    at.text_input(key="new_name").set_value("Second"); at.run()
    at.button(key="b_new").click().run()
    assert len(db.list_notebooks()) == 2
    at.button(key="b_ren").click().run()
    at.checkbox(key="del_ok").check().run()
    at.button(key="b_del").click().run()
    assert len(db.list_notebooks()) == 1 and not at.exception
