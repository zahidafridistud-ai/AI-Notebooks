"""Gemini wrapper: text, JSON, embeddings, text-to-speech and image generation."""
import io
import json
import re
import time
import wave

from . import config


class LLMError(Exception):
    """Friendly, user-displayable error."""


def friendly(e):
    s = str(e)
    if any(k in s for k in ("API key not valid", "API_KEY_INVALID", "401", "403", "PERMISSION_DENIED")):
        return "Gemini rejected the API key. Check that it is correct and has access to the model."
    if any(k in s for k in ("429", "RESOURCE_EXHAUSTED", "quota")):
        return "Gemini rate limit / quota reached. Wait a minute and try again (or use a billing-enabled key)."
    if any(k in s for k in ("503", "UNAVAILABLE", "overloaded")):
        return "Gemini is busy right now. Please try again shortly."
    if "SAFETY" in s.upper() or "blocked" in s.lower():
        return "Gemini blocked this request for safety reasons."
    return f"Gemini error: {s[:300]}"


def parse_json(text):
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"(\{.*\}|\[.*\])", text, re.S)
        if m:
            try:
                return json.loads(m.group(1))
            except json.JSONDecodeError:
                pass
    raise LLMError("The AI returned an unreadable answer. Please try again.")


def pcm_to_wav(pcm, rate=24000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


VOICES = {"Alex": "Kore", "Sam": "Puck"}


class Gemini:
    def __init__(self, api_key):
        from google import genai
        self.client = genai.Client(api_key=api_key)

    # ---- helper with retries ----
    def _call(self, fn, retries=3):
        for attempt in range(retries):
            try:
                return fn()
            except Exception as e:  # noqa
                s = str(e)
                transient = any(k in s for k in ("429", "503", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "timed out"))
                if transient and attempt < retries - 1:
                    time.sleep(2 ** (attempt + 1))
                    continue
                raise LLMError(friendly(e))

    def generate(self, prompt, system=None, history=None, json_mode=False, temperature=0.4, task=""):
        from google.genai import types
        contents = [types.Content(role="user" if m["role"] == "user" else "model",
                                  parts=[types.Part(text=m["content"])]) for m in (history or [])]
        contents.append(types.Content(role="user", parts=[types.Part(text=prompt)]))
        cfg = types.GenerateContentConfig(
            system_instruction=system, temperature=temperature,
            response_mime_type="application/json" if json_mode else None)
        resp = self._call(lambda: self.client.models.generate_content(
            model=config.TEXT_MODEL, contents=contents, config=cfg))
        if not resp.text:
            raise LLMError("Gemini returned an empty answer (possibly blocked). Try rephrasing.")
        return resp.text

    def generate_json(self, prompt, system=None, task=""):
        return parse_json(self.generate(prompt, system=system, json_mode=True, temperature=0.3, task=task))

    def embed(self, texts, task_type="RETRIEVAL_DOCUMENT"):
        from google.genai import types
        out = []
        for i in range(0, len(texts), 90):
            batch = texts[i:i + 90]
            res = self._call(lambda: self.client.models.embed_content(
                model=config.EMBED_MODEL, contents=batch,
                config=types.EmbedContentConfig(task_type=task_type)))
            out += [e.values for e in res.embeddings]
        return out

    # ---- speech ----
    def tts_dialogue(self, turns):
        """turns=[{speaker:'Alex'|'Sam', text}] -> (audio_bytes, ext)."""
        try:
            return self._gemini_dialogue(turns), "wav"
        except Exception as e:  # noqa  -> fall back to gTTS
            return self._gtts_dialogue(turns, e), "mp3"

    def _gemini_dialogue(self, turns):
        from google.genai import types
        sp = [types.SpeakerVoiceConfig(speaker=n, voice_config=types.VoiceConfig(
            prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=v))) for n, v in VOICES.items()]
        cfg = types.GenerateContentConfig(response_modalities=["AUDIO"], speech_config=types.SpeechConfig(
            multi_speaker_voice_config=types.MultiSpeakerVoiceConfig(speaker_voice_configs=sp)))
        pcm, chunk, size = b"", [], 0
        groups = []
        for t in turns:
            chunk.append(t)
            size += len(t["text"])
            if size > 1500:
                groups.append(chunk)
                chunk, size = [], 0
        if chunk:
            groups.append(chunk)
        for g in groups:
            text = "Read this conversation naturally:\n" + "\n".join(f"{t['speaker']}: {t['text']}" for t in g)
            r = self._call(lambda: self.client.models.generate_content(model=config.TTS_MODEL, contents=text, config=cfg))
            pcm += r.candidates[0].content.parts[0].inline_data.data
        return pcm_to_wav(pcm)

    def _gtts_dialogue(self, turns, original):
        try:
            from gtts import gTTS
        except ImportError:
            raise LLMError(friendly(original))
        out = io.BytesIO()
        try:
            for t in turns:
                tld = "com" if t["speaker"] == "Alex" else "co.uk"
                gTTS(t["text"], lang="en", tld=tld).write_to_fp(out)
        except Exception as e:  # noqa
            raise LLMError(f"Speech generation failed (Gemini: {friendly(original)}; fallback: {e})")
        return out.getvalue()

    def tts_single(self, text, voice="Kore"):
        from google.genai import types
        try:
            cfg = types.GenerateContentConfig(response_modalities=["AUDIO"], speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice))))
            r = self._call(lambda: self.client.models.generate_content(model=config.TTS_MODEL, contents=text, config=cfg))
            return pcm_to_wav(r.candidates[0].content.parts[0].inline_data.data), "wav"
        except Exception as e:  # noqa
            try:
                from gtts import gTTS
                buf = io.BytesIO()
                gTTS(text, lang="en").write_to_fp(buf)
                return buf.getvalue(), "mp3"
            except Exception:
                raise LLMError(f"Speech generation failed: {e}")

    def generate_image(self, prompt):
        """Optional illustration. Returns PNG/JPEG bytes or None (never raises)."""
        from google.genai import types
        try:
            r = self.client.models.generate_content(
                model=config.IMAGE_MODEL, contents=prompt,
                config=types.GenerateContentConfig(response_modalities=["TEXT", "IMAGE"]))
            for part in r.candidates[0].content.parts:
                if part.inline_data and part.inline_data.data:
                    return part.inline_data.data
        except Exception:  # noqa
            pass
        return None
