#!/usr/bin/env python3
"""MCP server for fetching and searching verses from Vedantvani scriptures.

Reads local static JSON files from /home/anurag/Projects/vedantvani/public/data
by default (override with VEDANTVANI_DATA_DIR), and can optionally fall back to
HTTP via VEDANTVANI_BASE_URL (default: https://vedantvani.pages.dev/data).
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "public" / "data"
DATA_DIR = Path(os.environ.get("VEDANTVANI_DATA_DIR", str(DEFAULT_DATA_DIR)))
BASE_URL = os.environ.get("VEDANTVANI_BASE_URL", "https://vedantvani.pages.dev/data").rstrip("/")
USE_HTTP_FALLBACK = os.environ.get("VEDANTVANI_HTTP_FALLBACK", "1") != "0"

mcp = FastMCP(
    "vedantvani",
    instructions=(
        "Access canonical Sanskrit scriptures from Vedantvani (37+ texts including "
        "Bhagavad Gita, Upanishads, Brahma Sutras, Prakarana Granthas, Yoga Sutras, "
        "Sri Rudram, Adhyatma Ramayana, and Valmiki Ramayana). "
        "Use list_scriptures to discover valid scripture IDs, get_verse for a specific "
        "verse, get_chapter for a range of verses, and search_verses to find verses by keyword. "
        "For valmiki-ramayana and adhyatma-ramayana, pass kanda number as `chapter` and sarga number as `sarga`."
    ),
)

_json_cache: dict[str, Any] = {}


def _load_json(rel_path: str) -> Any:
    """Load a JSON file from DATA_DIR (cached), falling back to HTTP if enabled."""
    if rel_path in _json_cache:
        return _json_cache[rel_path]

    local_path = DATA_DIR / rel_path
    if local_path.is_file():
        data = json.loads(local_path.read_text(encoding="utf-8"))
        _json_cache[rel_path] = data
        return data

    if USE_HTTP_FALLBACK:
        url = f"{BASE_URL}/{rel_path}"
        req = urllib.request.Request(url, headers={"User-Agent": "vedantvani-mcp/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                _json_cache[rel_path] = data
                return data
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise FileNotFoundError(f"Not found: {rel_path} (local or {url})") from exc
            raise

    raise FileNotFoundError(f"Not found locally: {local_path}")


def _list_available_ids() -> list[str]:
    """Return all scripture IDs known in scriptures.json plus local folders."""
    ids: list[str] = []
    seen: set[str] = set()

    try:
        catalog = _load_json("scriptures.json")
        for entry in catalog:
            sid = entry.get("id")
            if sid and sid not in seen:
                ids.append(sid)
                seen.add(sid)
    except Exception:
        pass

    if DATA_DIR.is_dir():
        for p in sorted(DATA_DIR.iterdir()):
            if p.is_dir() and p.name not in seen:
                if (p / "chapters").is_dir() or (p / "kandas").is_dir() or (p / "sargas").is_dir():
                    ids.append(p.name)
                    seen.add(p.name)
    return ids


def _format_standard_verse(
    v: dict[str, Any],
    include_commentaries: bool = False,
    include_word_by_word: bool = False,
) -> dict[str, Any]:
    meta = v.get("metadata") or {}
    out: dict[str, Any] = {
        "id": v.get("id"),
        "scripture": meta.get("scripture_slug") or meta.get("scripture_name"),
        "chapter": meta.get("chapter_number") or v.get("chapter_number"),
        "verse": meta.get("verse_number") or v.get("verse_number"),
        "sanskrit": v.get("sanskrit_shloka") or v.get("text") or "",
        "transliteration": v.get("transliteration") or "",
        "translation": v.get("translation") or "",
    }
    if meta.get("chapter_name"):
        out["chapter_name"] = meta["chapter_name"]
    if meta.get("sutra_ref"):
        out["sutra_ref"] = meta["sutra_ref"]
    if meta.get("mantra_ref"):
        out["mantra_ref"] = meta["mantra_ref"]
    if v.get("section_title"):
        out["section_title"] = v["section_title"]
    if v.get("summary_line"):
        out["summary_line"] = v["summary_line"]
    if not out["translation"] and isinstance(v.get("translations"), list) and v["translations"]:
        out["translations"] = v["translations"]
    if v.get("alternative_meanings"):
        out["alternative_meanings"] = v["alternative_meanings"]
    if v.get("comparative_note"):
        out["comparative_note"] = v["comparative_note"]
    if v.get("audio_link"):
        out["audio_link"] = v["audio_link"]
    if include_word_by_word and v.get("word_by_word"):
        out["word_by_word"] = v["word_by_word"]
    if include_commentaries:
        if v.get("commentaries"):
            out["commentaries"] = v["commentaries"]
        if v.get("commentary_faqs"):
            out["commentary_faqs"] = v["commentary_faqs"]
    return out


def _format_adhyatma_verse(
    v: dict[str, Any],
    event_meta: dict[str, Any] | None = None,
    include_commentaries: bool = False,
    include_word_by_word: bool = False,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "scripture": "adhyatma-ramayana",
        "kanda": v.get("kanda_number"),
        "sarga": v.get("sarga_number"),
        "verse": v.get("verse_number"),
        "coordinate": v.get("verse_coordinate"),
        "sanskrit": v.get("sanskrit") or "",
        "transliteration": v.get("transliteration") or "",
        "translation": v.get("translation_english") or v.get("translation") or "",
    }
    if v.get("translation_hindi"):
        out["hindi_translation"] = v["translation_hindi"]
    if event_meta:
        ev = event_meta.get("event") or {}
        if ev.get("title"):
            out["event_title"] = ev["title"]
        if event_meta.get("segment_id"):
            out["segment_id"] = event_meta["segment_id"]
    if include_word_by_word and v.get("word_by_word"):
        out["word_by_word"] = v["word_by_word"]
    if include_commentaries and v.get("commentary"):
        out["commentary"] = v["commentary"]
    return out


def _format_valmiki_verse(
    v: dict[str, Any],
    sarga_data: dict[str, Any],
    include_commentaries: bool = False,
    include_word_by_word: bool = False,
) -> dict[str, Any]:
    padas = v.get("padas") or []
    padas_iast = v.get("padas_iast") or []
    out: dict[str, Any] = {
        "scripture": "valmiki-ramayana",
        "kanda": sarga_data.get("kanda"),
        "kanda_name": sarga_data.get("kanda_name"),
        "sarga": sarga_data.get("sarga"),
        "verse": v.get("num"),
        "sanskrit": "\n".join(padas) if isinstance(padas, list) else str(padas),
        "transliteration": "\n".join(padas_iast) if isinstance(padas_iast, list) else str(padas_iast),
        "translation": v.get("translation") or "",
    }
    if v.get("hindi_translation"):
        out["hindi_translation"] = v["hindi_translation"]
    if v.get("meter"):
        out["meter"] = v["meter"]
    if v.get("anvaya_dev"):
        out["anvaya_dev"] = v["anvaya_dev"]
    if v.get("anvaya_iast"):
        out["anvaya_iast"] = v["anvaya_iast"]
    if include_word_by_word:
        if v.get("word_study"):
            out["word_study"] = v["word_study"]
        if v.get("grammar"):
            out["grammar"] = v["grammar"]
    if include_commentaries and v.get("commentaries"):
        out["commentaries"] = v["commentaries"]
    return out


def _iter_adhyatma_verses(kanda: int, sarga: int | None = None):
    kdata = _load_json(f"adhyatma-ramayana/kandas/kanda_{kanda}.json")
    for s in kdata.get("sargas", []):
        if sarga is not None and s.get("sarga_number") != sarga:
            continue
        for ev in s.get("events", []):
            for v in ev.get("verses", []):
                yield v, ev


def _text_of_verse(out: dict[str, Any]) -> str:
    parts = [
        str(out.get("translation") or ""),
        str(out.get("sanskrit") or ""),
        str(out.get("transliteration") or ""),
        str(out.get("hindi_translation") or ""),
    ]
    if isinstance(out.get("translations"), list):
        for t in out["translations"]:
            if isinstance(t, dict):
                parts.append(str(t.get("description") or t.get("text") or ""))
    return " ".join(parts).lower()


@mcp.tool()
def list_scriptures(category: str | None = None) -> list[dict[str, Any]]:
    """List available scriptures from Vedantvani.

    Args:
        category: Optional substring filter on category (e.g. "Upanishad", "Prakarana", "Core").
    """
    catalog = _load_json("scriptures.json")
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    cat_filter = category.lower() if category else None

    for item in catalog:
        sid = item.get("id", "")
        seen.add(sid)
        if cat_filter and cat_filter not in str(item.get("category", "")).lower():
            continue
        results.append(
            {
                "id": sid,
                "name": item.get("name"),
                "name_sanskrit": item.get("name_sanskrit"),
                "category": item.get("category"),
                "chapters_count": item.get("chapters_count"),
                "total_verses": item.get("total_verses"),
            }
        )

    # Include any extra folders present locally (e.g. valmiki-ramayana if not in scriptures.json)
    if DATA_DIR.is_dir():
        for p in sorted(DATA_DIR.iterdir()):
            if p.is_dir() and p.name not in seen and (p / "sargas").is_dir():
                if cat_filter and "itihasa" not in cat_filter and "ramayana" not in cat_filter:
                    continue
                results.append(
                    {
                        "id": p.name,
                        "name": p.name.replace("-", " ").title(),
                        "category": "Itihasa (sarga layout)",
                        "note": "Requires `chapter` (kanda) and `sarga`",
                    }
                )
    return results


@mcp.tool()
def get_scripture_info(scripture: str) -> dict[str, Any]:
    """Get metadata and structure (chapters/kandas/sargas) for a scripture.

    Args:
        scripture: Scripture ID slug (from list_scriptures).
    """
    sid = scripture.strip()
    if sid == "adhyatma-ramayana":
        summary = _load_json("adhyatma-ramayana/summary.json")
        return {"id": sid, "layout": "kanda/sarga", "summary": summary}

    if sid == "valmiki-ramayana":
        summary = _load_json("valmiki-ramayana/summary.json")
        return {"id": sid, "layout": "kanda/sarga", "summary": summary}

    catalog = _load_json("scriptures.json")
    entry = next((x for x in catalog if x.get("id") == sid), None)
    if not entry:
        raise ValueError(f"Unknown scripture '{sid}'. Call list_scriptures() to see valid IDs.")

    info: dict[str, Any] = dict(entry)
    info["layout"] = "chapter"
    ch_dir = DATA_DIR / sid / "chapters"
    if ch_dir.is_dir():
        info["chapter_files"] = sorted(
            f.stem for f in ch_dir.glob("chapter_*.json")
        )
    return info


@mcp.tool()
def get_verse(
    scripture: str,
    chapter: int,
    verse: int,
    sarga: int | None = None,
    include_commentaries: bool = False,
    include_word_by_word: bool = False,
) -> dict[str, Any]:
    """Fetch a single verse from any Vedantvani scripture.

    Args:
        scripture: Scripture ID slug (e.g. "bhagavad-gita", "upanishad-isha", "yogasutras",
            "adhyatma-ramayana", "valmiki-ramayana").
        chapter: Chapter number (or Kanda number for Ramayanas).
        verse: Verse / shloka / mantra / sutra number (1-indexed).
        sarga: Sarga number (required for "valmiki-ramayana"; optional/recommended for "adhyatma-ramayana").
        include_commentaries: Include classical commentaries & FAQs (increases response size).
        include_word_by_word: Include word-by-word grammatical breakdown (increases response size).
    """
    sid = scripture.strip()

    if sid == "valmiki-ramayana":
        if sarga is None:
            raise ValueError("`sarga` is required for valmiki-ramayana (chapter = kanda number).")
        sdata = _load_json(f"valmiki-ramayana/sargas/sarga_{chapter}_{sarga}.json")
        for v in sdata.get("verses", []):
            if v.get("num") == verse:
                return _format_valmiki_verse(v, sdata, include_commentaries, include_word_by_word)
        raise ValueError(f"Verse {verse} not found in valmiki-ramayana kanda {chapter}, sarga {sarga}.")

    if sid == "adhyatma-ramayana":
        for v, ev in _iter_adhyatma_verses(chapter, sarga):
            if v.get("verse_number") == verse:
                return _format_adhyatma_verse(v, ev, include_commentaries, include_word_by_word)
        target = f"kanda {chapter}" + (f", sarga {sarga}" if sarga is not None else "")
        raise ValueError(f"Verse {verse} not found in adhyatma-ramayana {target}.")

    verses = _load_json(f"{sid}/chapters/chapter_{chapter}.json")
    for idx, v in enumerate(verses, start=1):
        meta = v.get("metadata") or {}
        vnum = meta.get("verse_number") or v.get("verse_number") or idx
        if int(vnum) == verse:
            return _format_standard_verse(v, include_commentaries, include_word_by_word)

    raise ValueError(f"Verse {verse} not found in {sid} chapter {chapter} (total: {len(verses)}).")


@mcp.tool()
def get_chapter(
    scripture: str,
    chapter: int,
    sarga: int | None = None,
    start_verse: int = 1,
    end_verse: int | None = None,
    include_sanskrit: bool = True,
    include_transliteration: bool = False,
) -> dict[str, Any]:
    """Fetch a range of verses from a chapter, kanda, or sarga in a compact format.

    Args:
        scripture: Scripture ID slug.
        chapter: Chapter number (or Kanda number for Ramayanas).
        sarga: Sarga number (required for "valmiki-ramayana"; optional for "adhyatma-ramayana").
        start_verse: First verse number to include (default 1).
        end_verse: Last verse number to include (default: start_verse + 19, capped at 50 per call).
        include_sanskrit: Include Sanskrit text (default True).
        include_transliteration: Include IAST transliteration (default False).
    """
    sid = scripture.strip()
    if end_verse is None:
        end_verse = start_verse + 19
    if end_verse - start_verse > 49:
        end_verse = start_verse + 49

    items: list[dict[str, Any]] = []

    if sid == "valmiki-ramayana":
        if sarga is None:
            raise ValueError("`sarga` is required for valmiki-ramayana.")
        sdata = _load_json(f"valmiki-ramayana/sargas/sarga_{chapter}_{sarga}.json")
        total = len(sdata.get("verses", []))
        for v in sdata.get("verses", []):
            vn = v.get("num")
            if isinstance(vn, int) and start_verse <= vn <= end_verse:
                row = _format_valmiki_verse(v, sdata)
                if not include_sanskrit:
                    row.pop("sanskrit", None)
                if not include_transliteration:
                    row.pop("transliteration", None)
                items.append(row)
        return {"scripture": sid, "kanda": chapter, "sarga": sarga, "total_verses": total, "verses": items}

    if sid == "adhyatma-ramayana":
        all_v = list(_iter_adhyatma_verses(chapter, sarga))
        total = len(all_v)
        for v, ev in all_v:
            vn = v.get("verse_number")
            if isinstance(vn, int) and start_verse <= vn <= end_verse:
                row = _format_adhyatma_verse(v, ev)
                if not include_sanskrit:
                    row.pop("sanskrit", None)
                if not include_transliteration:
                    row.pop("transliteration", None)
                items.append(row)
        return {"scripture": sid, "kanda": chapter, "sarga": sarga, "total_verses": total, "verses": items}

    verses = _load_json(f"{sid}/chapters/chapter_{chapter}.json")
    total = len(verses)
    for idx, v in enumerate(verses, start=1):
        meta = v.get("metadata") or {}
        vn = int(meta.get("verse_number") or v.get("verse_number") or idx)
        if start_verse <= vn <= end_verse:
            row = _format_standard_verse(v)
            if not include_sanskrit:
                row.pop("sanskrit", None)
            if not include_transliteration:
                row.pop("transliteration", None)
            items.append(row)
    return {"scripture": sid, "chapter": chapter, "total_verses": total, "verses": items}


@mcp.tool()
def search_verses(
    query: str,
    scripture: str | None = None,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Search verses by case-insensitive substring across translation, Sanskrit, and transliteration.

    Args:
        query: Search text (English, IAST, or Devanagari).
        scripture: Optional scripture ID to restrict search to (much faster).
        limit: Maximum number of results to return (default 10, max 50).
    """
    q = query.strip().lower()
    if not q:
        raise ValueError("Search query must not be empty.")
    max_results = max(1, min(limit, 50))
    matches: list[dict[str, Any]] = []

    target_ids = [scripture.strip()] if scripture else _list_available_ids()

    for sid in target_ids:
        if len(matches) >= max_results:
            break

        if sid == "adhyatma-ramayana":
            kdir = DATA_DIR / sid / "kandas"
            if not kdir.is_dir():
                continue
            for kf in sorted(kdir.glob("kanda_*.json")):
                if len(matches) >= max_results:
                    break
                kdata = _load_json(f"{sid}/kandas/{kf.name}")
                for s in kdata.get("sargas", []):
                    for ev in s.get("events", []):
                        for v in ev.get("verses", []):
                            row = _format_adhyatma_verse(v, ev)
                            if q in _text_of_verse(row):
                                matches.append(row)
                                if len(matches) >= max_results:
                                    break
                        if len(matches) >= max_results:
                            break
                    if len(matches) >= max_results:
                        break
            continue

        if sid == "valmiki-ramayana":
            sdir = DATA_DIR / sid / "sargas"
            if not sdir.is_dir():
                continue
            for sf in sorted(sdir.glob("sarga_*.json")):
                if len(matches) >= max_results:
                    break
                sdata = _load_json(f"{sid}/sargas/{sf.name}")
                for v in sdata.get("verses", []):
                    row = _format_valmiki_verse(v, sdata)
                    if q in _text_of_verse(row):
                        matches.append(row)
                        if len(matches) >= max_results:
                            break
            continue

        cdir = DATA_DIR / sid / "chapters"
        if not cdir.is_dir():
            continue
        for cf in sorted(cdir.glob("chapter_*.json"), key=lambda p: p.name):
            if len(matches) >= max_results:
                break
            verses = _load_json(f"{sid}/chapters/{cf.name}")
            for v in verses:
                row = _format_standard_verse(v)
                if q in _text_of_verse(row):
                    matches.append(row)
                    if len(matches) >= max_results:
                        break

    return matches


if __name__ == "__main__":
    mcp.run()
