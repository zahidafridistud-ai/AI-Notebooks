"""Offline stand-in for Gemini. Used by tests and AI_NOTEBOOK_DEMO=1 to exercise the whole UI without an API key."""
import hashlib
import io
import wave

import numpy as np

from .llm import pcm_to_wav

DECK = {"title": "Demo Deck", "slides": [
    {"title": f"Slide {i}", "bullets": ["First point about the topic", "Second point with more detail", "Third point"],
     "narration": "This is the narration for the slide, explaining the main idea in simple words.", "notes": "Speaker notes"}
    for i in range(1, 4)]}
TREE = {"name": "Main Topic", "children": [
    {"name": f"Branch {i}", "children": [{"name": f"Detail {i}.{j} is a longer label"} for j in range(1, 3)]} for i in range(1, 4)]}


class FakeLLM:
    def generate(self, prompt, system=None, history=None, json_mode=False, temperature=0.4, task=""):
        if task in ("quiz", "flashcards", "slides", "mindmap", "infographic", "audio", "plan"):
            raise AssertionError("use generate_json")
        return f"(demo answer for task '{task}') According to the sources, this is the answer [demo.txt, p.1]."

    def generate_json(self, prompt, system=None, task=""):
        if task == "quiz":
            return [{"question": f"Question {i}?", "options": ["A", "B", "C", "D"], "answer_index": i % 4,
                     "explanation": "Because.", "page_ref": "p.1"} for i in range(5)]
        if task == "flashcards":
            return [{"q": f"Term {i}?", "a": f"Answer {i}"} for i in range(8)]
        if task in ("slides", "video"):
            return DECK
        if task == "mindmap":
            return TREE
        if task == "infographic":
            return {"title": "Demo Infographic", "subtitle": "A visual summary",
                    "stats": [{"value": "42%", "label": "Example statistic"}, {"value": "3x", "label": "Another one"}],
                    "sections": [{"heading": f"Section {i}", "points": ["A key point worth remembering", "Another point"]} for i in range(3)],
                    "takeaway": "The main takeaway in one sentence.", "image_prompt": "abstract science illustration"}
        if task == "audio":
            return [{"speaker": "Alex" if i % 2 == 0 else "Sam", "text": f"This is line number {i} of the podcast."} for i in range(6)]
        if task == "plan":
            return ["query one", "query two"]
        return {}

    def embed(self, texts, task_type=""):
        out = []
        for t in texts:
            seed = int(hashlib.md5(t.encode()).hexdigest()[:8], 16)
            out.append(list(np.random.RandomState(seed).rand(32).astype("float32")))
        return out

    def _silence(self, text):
        secs = max(2, len(text.split()) / 3)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000)
            w.writeframes(b"\x00\x00" * int(24000 * secs))
        return buf.getvalue()

    def tts_dialogue(self, turns):
        return self._silence(" ".join(t["text"] for t in turns)), "wav"

    def tts_single(self, text, voice="Kore"):
        return self._silence(text), "wav"

    def generate_image(self, prompt):
        return None
