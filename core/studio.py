"""Studio generators: audio, slides, video, mind map, report, flashcards, quiz, infographic."""
import csv
import io
import re
import subprocess
import tempfile
import textwrap
import wave
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

JSON_RULES = "Return ONLY valid JSON, no commentary."
THEMES = {  # background, text, accent
    "Ocean": ("0B3C5D", "FFFFFF", "62B6CB"),
    "Forest": ("1B4332", "FFFFFF", "95D5B2"),
    "Sunset": ("5F0F40", "FFFFFF", "FB8B24"),
    "Light": ("FFFFFF", "1F2937", "2563EB"),
}


def _rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _font(size, bold=False):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    for p in (f"/usr/share/fonts/truetype/dejavu/{name}", name, "Arial.ttf"):
        try:
            return ImageFont.truetype(p, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _wrap(draw, text, font, maxw):
    lines, cur = [], ""
    for w in str(text).split():
        t = f"{cur} {w}".strip()
        if draw.textlength(t, font=font) <= maxw:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    return lines + ([cur] if cur else [])


def _src(corpus):
    return f"\n\nSOURCES:\n{corpus}"


# ============ 1. AUDIO OVERVIEW ============
def audio_overview(llm, corpus, style="Deep dive", minutes=5, focus="", turns_only=False):
    words = int(minutes * 140)
    prompt = (f"Write a {style.lower()} podcast script about the sources: a lively conversation between two hosts, "
              f"Alex (curious) and Sam (expert). About {words} words in total. Simple English, natural, with "
              f"examples, a short intro and outro. {('Focus on: ' + focus) if focus else ''}\n"
              f'Return a JSON list like [{{"speaker":"Alex","text":"..."}},{{"speaker":"Sam","text":"..."}}]. '
              f"Speakers must be exactly Alex or Sam." + _src(corpus))
    script = llm.generate_json(prompt, task="audio")
    script = [{"speaker": "Sam" if str(t.get("speaker")).lower().startswith("s") else "Alex", "text": str(t.get("text", "")).strip()}
              for t in script if t.get("text")]
    if not script:
        raise ValueError("The AI returned an empty script.")
    audio, ext = llm.tts_dialogue(script)
    return {"script": script, "audio": f"podcast.{ext}"}, {f"podcast.{ext}": audio}


# ============ 2. SLIDES ============
def _deck(llm, corpus, n, with_narration=False):
    extra = ' Each slide also needs "narration": 2-3 spoken sentences explaining it.' if with_narration else ""
    prompt = (f"Create a presentation of exactly {n} slides from the sources: slide 1 is a title slide. "
              f'Return JSON {{"title": str, "slides":[{{"title": str, "bullets":[3-4 short bullets], "notes": str}}]}}.'
              f"{extra} {JSON_RULES}" + _src(corpus))
    deck = llm.generate_json(prompt, task="video" if with_narration else "slides")
    if not deck.get("slides"):
        raise ValueError("The AI returned no slides.")
    return deck


def build_pptx(deck, theme="Ocean"):
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.util import Inches, Pt
    bg, fg, ac = (RGBColor.from_string(c) for c in THEMES[theme])
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)

    def rect(s, x, y, w, h, color):
        r = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, x, y, w, h)
        r.fill.solid(); r.fill.fore_color.rgb = color; r.line.fill.background()
        return r

    def text(s, x, y, w, h, t, size, color, bold=False):
        tb = s.shapes.add_textbox(x, y, w, h); tf = tb.text_frame; tf.word_wrap = True
        p = tf.paragraphs[0]; p.text = t; p.font.size = Pt(size); p.font.bold = bold; p.font.color.rgb = color
        return tf

    for i, sl in enumerate(deck["slides"]):
        s = prs.slides.add_slide(prs.slide_layouts[6])
        rect(s, 0, 0, prs.slide_width, prs.slide_height, bg)
        if i == 0:
            rect(s, Inches(0.8), Inches(3.6), Inches(2), Inches(0.08), ac)
            text(s, Inches(0.8), Inches(1.8), Inches(11.5), Inches(1.8), sl["title"], 44, fg, True)
            sub = " • ".join(sl.get("bullets", [])[:1]) or deck.get("title", "")
            text(s, Inches(0.8), Inches(3.9), Inches(11.5), Inches(1.5), sub, 22, ac)
        else:
            rect(s, 0, 0, Inches(0.25), prs.slide_height, ac)
            text(s, Inches(0.8), Inches(0.5), Inches(11.7), Inches(1.2), sl["title"], 34, ac, True)
            tf = text(s, Inches(0.8), Inches(1.9), Inches(11.7), Inches(5), "", 24, fg)
            for j, b in enumerate(sl.get("bullets", [])):
                p = tf.paragraphs[0] if j == 0 else tf.add_paragraph()
                p.text = "•  " + b; p.font.size = Pt(24); p.font.color.rgb = fg; p.space_after = Pt(14)
        if sl.get("notes"):
            s.notes_slide.notes_text_frame.text = sl["notes"]
    buf = io.BytesIO(); prs.save(buf)
    return buf.getvalue()


def render_slide(deck, idx, theme="Ocean", size=(1280, 720)):
    bg, fg, ac = (_rgb(c) for c in THEMES[theme])
    img = Image.new("RGB", size, bg); d = ImageDraw.Draw(img)
    sl = deck["slides"][idx]; W, H = size
    if idx == 0:
        f = _font(56, True)
        y = H // 3
        for line in _wrap(d, sl["title"], f, W - 160):
            d.text((80, y), line, font=f, fill=fg); y += 70
        d.rectangle((80, y + 10, 260, y + 16), fill=ac)
        sub = (sl.get("bullets") or [deck.get("title", "")])[0]
        for line in _wrap(d, sub, _font(28), W - 160):
            y += 40; d.text((80, y + 20), line, font=_font(28), fill=ac)
    else:
        d.rectangle((0, 0, 18, H), fill=ac)
        y = 50
        for line in _wrap(d, sl["title"], _font(42, True), W - 160):
            d.text((80, y), line, font=_font(42, True), fill=ac); y += 54
        y += 30
        for b in sl.get("bullets", []):
            lines = _wrap(d, b, _font(30), W - 220)
            d.ellipse((84, y + 12, 98, y + 26), fill=ac)
            for ln in lines:
                d.text((120, y), ln, font=_font(30), fill=fg); y += 42
            y += 18
        d.text((W - 80, H - 50), str(idx + 1), font=_font(22), fill=ac)
    return img


def slide_deck(llm, corpus, n=8, theme="Ocean"):
    deck = _deck(llm, corpus, n)
    deck["theme"] = theme
    return deck, {"slides.pptx": build_pptx(deck, theme)}


# ============ 3. VIDEO ============
def _ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def _silent_wav(secs):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000)
        w.writeframes(b"\x00\x00" * int(24000 * secs))
    return buf.getvalue()


def _run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("Video encoding failed: " + r.stderr[-400:])


def video_overview(llm, corpus, n=6, theme="Ocean", progress=lambda m: None):
    deck = _deck(llm, corpus, n, with_narration=True)
    ff = _ffmpeg()
    warn = None
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp); clips = []
        for i, sl in enumerate(deck["slides"]):
            progress(f"Rendering scene {i + 1}/{len(deck['slides'])}…")
            img = tmp / f"s{i}.png"; render_slide(deck, i, theme).save(img)
            narr = sl.get("narration") or " ".join(sl.get("bullets", []))
            try:
                audio, ext = llm.tts_single(narr)
            except Exception as e:  # noqa  -> keep going with silent narration
                warn = f"Narration unavailable ({e}); video has silent scenes."
                audio, ext = _silent_wav(max(4, len(narr.split()) / 2.5)), "wav"
            aud = tmp / f"a{i}.{ext}"; aud.write_bytes(audio)
            out = tmp / f"c{i}.mp4"
            _run([ff, "-y", "-loop", "1", "-framerate", "24", "-i", str(img), "-i", str(aud),
                  "-c:v", "libx264", "-tune", "stillimage", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                  "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2", "-shortest", str(out)])
            clips.append(out)
        lst = tmp / "list.txt"; lst.write_text("".join(f"file '{c}'\n" for c in clips))
        final = tmp / "video.mp4"
        progress("Joining scenes…")
        _run([ff, "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", "-movflags", "+faststart", str(final)])
        data = final.read_bytes()
    deck["theme"] = theme
    deck["warning"] = warn
    return deck, {"video.mp4": data}


# ============ 4. MIND MAP ============
def mind_map(llm, corpus):
    prompt = ('Create a mind map of the sources as a JSON tree: {"name": central topic, "children":[{"name":..., '
              '"children":[...]}]}. 4-6 main branches, each with 2-4 children, max depth 3, labels under 8 words. '
              + JSON_RULES + _src(corpus))
    tree = llm.generate_json(prompt, task="mindmap")
    if "name" not in tree:
        raise ValueError("The AI returned an invalid mind map.")
    return tree, {"mindmap.png": render_mindmap(tree)}


def render_mindmap(tree):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    nodes, edges, counter = [], [], [0]
    palette = ["#2563EB", "#16A34A", "#DC2626", "#D97706", "#7C3AED", "#0891B2", "#DB2777"]

    def place(n, depth, color, parent=None):
        ch = n.get("children") or []
        idx = len(nodes); nodes.append(None)
        if not ch:
            y = counter[0]; counter[0] += 1
        else:
            ys = []
            for k, c in enumerate(ch):
                col = palette[k % len(palette)] if depth == 0 else color
                ys.append(place(c, depth + 1, col, idx))
            y = sum(ys) / len(ys)
        nodes[idx] = (depth, y, n["name"], color)
        if parent is not None:
            edges.append((parent, idx))
        return y

    place(tree, 0, "#111827")
    maxd = max(n[0] for n in nodes)
    fig, ax = plt.subplots(figsize=(3.6 * (maxd + 1) + 1, max(4, counter[0] * 0.8 + 1)), dpi=110)
    t = np.linspace(0, 1, 30)
    for a, b in edges:
        x0, y0, x1, y1 = nodes[a][0], nodes[a][1], nodes[b][0], nodes[b][1]
        ax.plot(x0 + (x1 - x0) * t, y0 + (y1 - y0) * (3 * t ** 2 - 2 * t ** 3), color=nodes[b][3], lw=2, alpha=.7, zorder=1)
    for depth, y, name, color in nodes:
        label = textwrap.fill(str(name), 24 if depth else 18)
        ax.text(depth, y, label, ha="center", va="center", fontsize=11 if depth else 13, color="white", weight="bold" if depth < 2 else "normal",
                bbox=dict(boxstyle="round,pad=0.5", fc=color if depth else "#111827", ec="none"), zorder=3)
    ax.set_xlim(-0.6, maxd + 0.6); ax.set_ylim(counter[0] - 0.4, -0.6); ax.axis("off")
    buf = io.BytesIO(); fig.savefig(buf, format="png", bbox_inches="tight", facecolor="white"); plt.close(fig)
    return buf.getvalue()


# ============ 5. REPORTS ============
REPORT_TYPES = {
    "Study guide": "a study guide: learning objectives, key concepts with definitions, summary of each section, 10 review questions with short answers, and a glossary",
    "Detailed report": "a detailed report: executive summary, background, in-depth analysis by theme, key findings, conclusion",
    "Briefing document": "a one-page briefing document: purpose, key points, risks, recommended actions",
    "FAQ": "an FAQ with the 15 most important questions and clear answers",
    "Timeline": "a chronological timeline of events with dates and short explanations",
}


def report(llm, corpus, rtype="Study guide", simple=True):
    prompt = (f"Write {REPORT_TYPES[rtype]}. Use Markdown with a # title and ## sections. "
              f"{'Use simple English. ' if simple else ''}Cite pages like [Source, p.N] where possible." + _src(corpus))
    md = llm.generate(prompt, task="report", temperature=0.5)
    return {"markdown": md}, {"report.md": md.encode(), "report.docx": md_to_docx(md)}


def md_to_docx(md):
    import docx
    d = docx.Document()

    def runs(par, text):
        for i, part in enumerate(re.split(r"\*\*(.+?)\*\*", text)):
            if part:
                par.add_run(part).bold = bool(i % 2)

    for line in md.splitlines():
        s = line.rstrip()
        if not s.strip():
            continue
        if m := re.match(r"^(#{1,4})\s+(.*)", s):
            d.add_heading(m.group(2), level=min(len(m.group(1)), 4))
        elif m := re.match(r"^\s*[-*•]\s+(.*)", s):
            runs(d.add_paragraph(style="List Bullet"), m.group(1))
        elif m := re.match(r"^\s*\d+[.)]\s+(.*)", s):
            runs(d.add_paragraph(style="List Number"), m.group(1))
        else:
            runs(d.add_paragraph(), s)
    buf = io.BytesIO(); d.save(buf)
    return buf.getvalue()


# ============ 6. FLASHCARDS ============
def flashcards(llm, corpus, n=15):
    prompt = (f'Create {n} flashcards covering the most important facts and concepts. Return JSON list '
              f'[{{"q": question, "a": short answer}}]. Simple English. ' + JSON_RULES + _src(corpus))
    cards = [c for c in llm.generate_json(prompt, task="flashcards") if c.get("q") and c.get("a")]
    if not cards:
        raise ValueError("The AI returned no flashcards.")
    buf = io.StringIO(); w = csv.writer(buf, delimiter="\t")
    for c in cards:
        w.writerow([c["q"], c["a"]])
    return {"cards": cards}, {"flashcards_anki.tsv": buf.getvalue().encode()}


# ============ 7. QUIZ ============
def quiz(llm, corpus, n=10, difficulty="Medium"):
    prompt = (f'Create {n} {difficulty.lower()} multiple-choice questions. Return JSON list [{{"question": str, '
              f'"options": [4 strings], "answer_index": 0-3, "explanation": str, "page_ref": "Source, p.N"}}]. '
              + JSON_RULES + _src(corpus))
    qs = [q for q in llm.generate_json(prompt, task="quiz")
          if len(q.get("options", [])) >= 2 and isinstance(q.get("answer_index"), int) and q["answer_index"] < len(q["options"])]
    if not qs:
        raise ValueError("The AI returned no valid questions.")
    md = "\n\n".join(f"{i+1}. {q['question']}\n" + "\n".join(f"   {'ABCD'[j]}) {o}" for j, o in enumerate(q["options"]))
                     + f"\n   Answer: {'ABCD'[q['answer_index']]} — {q.get('explanation', '')}" for i, q in enumerate(qs))
    return {"questions": qs}, {"quiz.txt": md.encode()}


# ============ 8. INFOGRAPHIC ============
def infographic(llm, corpus, theme="Ocean", with_image=True):
    prompt = ('Create an infographic summary as JSON: {"title": str, "subtitle": str, "stats":[{"value": "short number/word", '
              '"label": str}] (2-3 items), "sections":[{"heading": str, "points":[2-3 short points]}] (3-5 items), '
              '"takeaway": one sentence, "image_prompt": prompt for a simple flat illustration}. ' + JSON_RULES + _src(corpus))
    info = llm.generate_json(prompt, task="infographic")
    pic = llm.generate_image(f"Flat vector illustration, no text: {info.get('image_prompt', info.get('title', ''))}") if with_image else None
    return info, {"infographic.png": render_infographic(info, theme, pic)}


def render_infographic(info, theme="Ocean", pic=None):
    bg, fg, ac = (_rgb(c) for c in THEMES[theme])
    W = 1080
    canvas = Image.new("RGB", (W, 6000), (247, 249, 252)); d = ImageDraw.Draw(canvas)
    # header (measure first, then paint band, then text)
    tl = _wrap(d, info.get("title", ""), _font(50, True), W - 120)
    sl_ = _wrap(d, info.get("subtitle", ""), _font(26), W - 120)
    hh = 50 + len(tl) * 62 + len(sl_) * 34 + 50
    d.rectangle((0, 0, W, hh), fill=bg)
    y = 50
    for ln in tl:
        d.text((60, y), ln, font=_font(50, True), fill=fg); y += 62
    for ln in sl_:
        d.text((60, y + 6), ln, font=_font(26), fill=ac); y += 34
    y = hh + 30
    if pic:
        try:
            im = Image.open(io.BytesIO(pic)).convert("RGB"); im.thumbnail((W - 120, 380))
            canvas.paste(im, ((W - im.width) // 2, y + 10)); y += im.height + 40
        except Exception:  # noqa
            pass
    y += 20
    stats = info.get("stats", [])[:3]
    if stats:
        cw = (W - 120 - 30 * (len(stats) - 1)) // len(stats)
        for i, s in enumerate(stats):
            x = 60 + i * (cw + 30)
            d.rounded_rectangle((x, y, x + cw, y + 170), 24, fill=ac)
            d.text((x + cw // 2, y + 50), str(s.get("value", "")), font=_font(54, True), fill=(255, 255, 255), anchor="mm")
            for k, ln in enumerate(_wrap(d, s.get("label", ""), _font(22), cw - 30)[:3]):
                d.text((x + cw // 2, y + 105 + k * 28), ln, font=_font(22), fill=(255, 255, 255), anchor="mm")
        y += 210
    for n, sec in enumerate(info.get("sections", [])):
        lines = [(p, _wrap(d, p, _font(26), W - 190)) for p in sec.get("points", [])]
        h = 90 + sum(len(l) * 34 + 12 for _, l in lines) + 20
        d.rounded_rectangle((60, y, W - 60, y + h), 24, fill=(255, 255, 255), outline=(220, 226, 236), width=2)
        d.ellipse((85, y + 25, 135, y + 75), fill=bg)
        d.text((110, y + 50), str(n + 1), font=_font(26, True), fill=fg, anchor="mm")
        d.text((155, y + 50), sec.get("heading", ""), font=_font(32, True), fill=bg, anchor="lm")
        yy = y + 95
        for _, l in lines:
            d.ellipse((90, yy + 11, 102, yy + 23), fill=ac)
            for ln in l:
                d.text((120, yy), ln, font=_font(26), fill=(40, 48, 62)); yy += 34
            yy += 12
        y += h + 30
    if info.get("takeaway"):
        ls = _wrap(d, info["takeaway"], _font(30, True), W - 160)
        h = 80 + len(ls) * 40
        d.rounded_rectangle((60, y, W - 60, y + h), 24, fill=bg)
        for k, ln in enumerate(ls):
            d.text((W // 2, y + 55 + k * 40), ln, font=_font(30, True), fill=fg, anchor="mm")
        y += h + 30
    d.text((W // 2, y + 10), "Made with AI Notebook", font=_font(20), fill=(130, 140, 155), anchor="mm")
    out = canvas.crop((0, 0, W, y + 50)); buf = io.BytesIO(); out.save(buf, "PNG")
    return buf.getvalue()
