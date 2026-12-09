"""Web search plus Fast Research and Deep Research."""
from . import ingest


class ResearchError(Exception):
    pass


def web_search(query, n=6):
    try:
        try:
            from ddgs import DDGS
        except ImportError:
            from duckduckgo_search import DDGS
        res = list(DDGS().text(query, max_results=n))
    except Exception as e:  # noqa
        raise ResearchError(f"Web search failed: {e}")
    return [{"title": r.get("title", ""), "url": r.get("href") or r.get("url", ""), "snippet": r.get("body", "")}
            for r in res if (r.get("href") or r.get("url"))]


def fast_research(llm, topic):
    results = web_search(topic, 8)
    if not results:
        raise ResearchError("No results found.")
    snippets = "\n".join(f"[{i+1}] {r['title']}: {r['snippet']}" for i, r in enumerate(results))
    summary = llm.generate(f"Topic: {topic}\nUsing only these search snippets write a short overview (max 150 words) "
                           f"citing [n].\n\n{snippets}", task="fast_research")
    return {"summary": summary, "results": results}


def deep_research(llm, topic, progress=lambda m: None):
    progress("Planning research questions…")
    plan = llm.generate_json(f'Topic: "{topic}". Return a JSON list of 4 diverse web search queries that together '
                            f"cover this topic in depth.", task="plan")
    queries = [q for q in plan if isinstance(q, str)][:4] or [topic]
    seen, results = set(), []
    for q in queries:
        progress(f"Searching: {q}")
        try:
            for r in web_search(q, 5):
                if r["url"] not in seen:
                    seen.add(r["url"])
                    results.append(r)
        except ResearchError:
            continue
    if not results:
        raise ResearchError("No search results found.")
    pages = []
    for r in results[:10]:
        progress(f"Reading: {r['title'][:60]}")
        try:
            item = ingest.fetch_url(r["url"])
            pages.append(item)
        except Exception:  # noqa
            continue
        if len(pages) >= 7:
            break
    if not pages:
        raise ResearchError("Could not read any of the pages found.")
    progress("Writing the report…")
    material = "\n\n".join(
        f"[{i+1}] {p['name']} ({p['origin']})\n" + " ".join(x["text"] for x in p["pages"])[:6000]
        for i, p in enumerate(pages))
    report = llm.generate(
        f"Write a deep research report on: {topic}\nStructure: Overview, Key findings, Different viewpoints, "
        f"Conclusion. Cite sources as [n]. Use only the material below.\n\nMATERIAL:\n{material}", task="deep_report")
    return {"report": report, "sources": pages, "queries": queries}
