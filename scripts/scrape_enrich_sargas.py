#!/usr/bin/env python3
"""
Scrape and enrich Valmiki Ramayana Sarga JSONs with:
1. Padaccheda (word-by-word sandhi breakdown, roots, pos, grammar, meanings)
2. Anvaya (Devanagari and IAST prose syntax)
3. Pāṇinian Derivations (vidyut-prakriya Aṣṭādhyāyī derivations & sūtras)

Directly embeds into public/data/valmiki-ramayana/sargas/sarga_{k}_{s}.json.
Resumable: skips verses that already have anvaya and word_study.
"""

import os
import sys
import json
import time
import argparse
import urllib.request
import urllib.error
import concurrent.futures
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SARGAS_DIR = BASE_DIR / "public" / "data" / "valmiki-ramayana" / "sargas"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json",
}

def fetch_json(url, max_retries=3, delay=1.0):
    for attempt in range(max_retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=15) as resp:
                if resp.status == 200:
                    return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if e.code == 429:
                time.sleep(delay * (attempt + 2) * 2)
            else:
                time.sleep(delay * (attempt + 1))
        except Exception:
            time.sleep(delay * (attempt + 1))
    return None

def fetch_verse_data(kanda, sarga, verse_num):
    ws_url = f"https://itihasa.io/api/word-study?k={kanda}&s={sarga}&v={verse_num}"
    pr_url = f"https://itihasa.io/api/prakriya?kanda={kanda}&sarga={sarga}&verse={verse_num}"
    
    ws_data = fetch_json(ws_url)
    pr_data = fetch_json(pr_url)
    
    return {
        "num": verse_num,
        "ws": ws_data,
        "pr": pr_data,
    }

def enrich_sarga(kanda, sarga, max_workers=4):
    filepath = SARGAS_DIR / f"sarga_{kanda}_{sarga}.json"
    if not filepath.exists():
        print(f"[!] Sarga file not found: {filepath}")
        return

    with open(filepath, "r", encoding="utf-8") as f:
        sarga_data = json.load(f)

    verses = sarga_data.get("verses", [])
    needed_verses = []
    
    for v in verses:
        # Check if already enriched
        has_anvaya = bool(v.get("anvaya_dev"))
        has_words = bool(v.get("word_study"))
        has_prakriya = bool(v.get("prakriya"))
        if not (has_anvaya and has_words and has_prakriya):
            needed_verses.append(v["num"])

    if not needed_verses:
        print(f"[*] Sarga {kanda}.{sarga} ({len(verses)} verses) is already fully enriched. Skipping.")
        return

    print(f"[+] Sarga {kanda}.{sarga}: Enriching {len(needed_verses)}/{len(verses)} verses...")

    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_v = {
            executor.submit(fetch_verse_data, kanda, sarga, v_num): v_num
            for v_num in needed_verses
        }
        for future in concurrent.futures.as_completed(future_to_v):
            v_num = future_to_v[future]
            try:
                data = future.result()
                results[v_num] = data
            except Exception as e:
                print(f"    Error on {kanda}.{sarga}.{v_num}: {e}")

    # Merge into verses
    updated_count = 0
    for v in verses:
        num = v["num"]
        if num in results:
            res = results[num]
            ws = res.get("ws")
            pr = res.get("pr")

            if ws:
                if ws.get("anvaya_dev"):
                    v["anvaya_dev"] = ws["anvaya_dev"]
                if ws.get("anvaya_iast"):
                    v["anvaya_iast"] = ws["anvaya_iast"]
                if ws.get("words"):
                    v["word_study"] = ws["words"]

            if pr and pr.get("words"):
                v["prakriya"] = {
                    "verified_count": pr.get("verified_count", 0),
                    "total_count": pr.get("total_count", 0),
                    "words": pr.get("words", []),
                }
            updated_count += 1

    # Atomic write to file
    tmp_path = filepath.with_suffix(".tmp")
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(sarga_data, f, ensure_ascii=False, indent=2)
    tmp_path.replace(filepath)

    print(f"[✓] Sarga {kanda}.{sarga} saved! ({updated_count} verses enriched)")

def main():
    parser = argparse.ArgumentParser(description="Enrich Valmiki Ramayana Sargas with Padaccheda, Anvaya & Prakriya")
    parser.add_argument("--kanda", type=int, default=1, help="Kanda number (1-7)")
    parser.add_argument("--sarga", type=str, default="2", help="Sarga number (e.g. 2 or 'all')")
    parser.add_argument("--workers", type=int, default=4, help="Concurrent worker threads (default: 4)")
    args = parser.parse_args()

    if args.sarga.lower() == "all":
        # Find all sargas for this kanda
        sarga_files = sorted(SARGAS_DIR.glob(f"sarga_{args.kanda}_*.json"), key=lambda p: int(p.stem.split("_")[2]))
        print(f"Enriching {len(sarga_files)} sargas in Kanda {args.kanda}...")
        for p in sarga_files:
            s_num = int(p.stem.split("_")[2])
            enrich_sarga(args.kanda, s_num, max_workers=args.workers)
            time.sleep(0.5)
    else:
        s_num = int(args.sarga)
        enrich_sarga(args.kanda, s_num, max_workers=args.workers)

if __name__ == "__main__":
    main()
