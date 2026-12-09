"""Live check of your Gemini key and every model the app uses.
Usage:  GEMINI_API_KEY=xxxx python scripts/check_gemini.py
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import config
from core.llm import Gemini

key = os.getenv("GEMINI_API_KEY")
if not key:
    sys.exit("Set GEMINI_API_KEY first.")
g = Gemini(key)

def check(name, fn):
    try:
        out = fn(); print(f"✅ {name}: OK {out or ''}")
    except Exception as e:
        print(f"❌ {name}: {e}")

check(f"text ({config.TEXT_MODEL})", lambda: g.generate("Say hi in 3 words")[:40])
check(f"embeddings ({config.EMBED_MODEL})", lambda: f"dim={len(g.embed(['hello'])[0])}")
check(f"speech ({config.TTS_MODEL})", lambda: f"{len(g._gemini_dialogue([{'speaker':'Alex','text':'Hi Sam!'},{'speaker':'Sam','text':'Hi Alex!'}]))} bytes")
r = g.generate_image("a red circle, flat icon")
print("✅ image: OK" if r else f"⚠️ image ({config.IMAGE_MODEL}): unavailable (app skips illustrations; infographic still works)")
