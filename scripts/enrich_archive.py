#!/usr/bin/env python3
"""
Valmiki Ramayana Archive Enrichment Script (Optimized & Resumable)
Enriches raw sarga JSONs and produces clean Astro-ready JSONs.
Powered by requests.Session() with connection pooling and strict timeouts.
"""

import os
import sys
import json
import time
import socket
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# Strict global socket timeout to prevent any hanging connections
socket.setdefaulttimeout(12.0)

BASE_DIR = Path("/data/home/itihasa_archive")
LOG_FILE = BASE_DIR / "enrichment.log"
SARGAS_OUT_DIR = BASE_DIR / "sargas"
SARGAS_OUT_DIR.mkdir(parents=True, exist_ok=True)

KANDAS = [
    (1, "balakanda", "Bālakāṇḍa", "बालकाण्डम्", 77),
    (2, "ayodhyakanda", "Ayodhyākāṇḍa", "अयोध्याकाण्डम्", 119),
    (3, "aranyakanda", "Araṇyakāṇḍa", "अरण्यकाण्डम्", 75),
    (4, "kishkindhakanda", "Kiṣkindhākāṇḍa", "किष्किन्धाकाण्डम्", 67),
    (5, "sundarakanda", "Sundarakāṇḍa", "सुन्दरकाण्डम्", 68),
    (6, "yuddhakanda", "Yuddhakāṇḍa", "युद्धकाण्डम्", 131),
    (7, "uttarakanda", "Uttarakāṇḍa", "उत्तरकाण्डम्", 111),
]

def log(msg):
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    out = f"[{ts}] {msg}"
    print(out, flush=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(out + "\n")

# Thread-local session factory for high performance connection pooling
def create_session():
    s = requests.Session()
    retries = Retry(
        total=3,
        backoff_factor=0.5,
        status_forcelist=[429, 500, 502, 503, 504],
        raise_on_status=False
    )
    adapter = HTTPAdapter(max_retries=retries, pool_connections=10, pool_maxsize=10)
    s.mount("https://", adapter)
    s.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
        "Accept": "application/json",
    })
    return s

def fetch_json(session, url):
    try:
        r = session.get(url, timeout=(4.0, 9.0))
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return None

def fetch_verse_data(session, kanda, sarga, verse_num):
    ws_url = f"https://itihasa.io/api/word-study?k={kanda}&s={sarga}&v={verse_num}"
    pr_url = f"https://itihasa.io/api/prakriya?kanda={kanda}&sarga={sarga}&verse={verse_num}"
    return {
        "num": verse_num,
        "ws": fetch_json(session, ws_url),
        "pr": fetch_json(session, pr_url),
    }

def enrich_sarga_file(kanda, k_slug, k_title, k_sanskrit, sarga, s_meta, max_workers=6):
    k_dir = BASE_DIR / f"kanda_{kanda}_{k_slug}"
    json_file = k_dir / f"sarga_{sarga:03d}_data.json"
    if not json_file.exists():
        return

    try:
        with open(json_file, "r", encoding="utf-8") as f:
            raw_sarga = json.load(f)
    except Exception as e:
        log(f"[!] Error loading {json_file}: {e}")
        return

    # Check which verses need enrichment
    needed_verses = []
    for v_str, v_data in raw_sarga.items():
        if not v_str.isdigit():
            continue
        v_num = int(v_str)
        has_anvaya = bool(v_data.get("anvaya_dev"))
        has_words = bool(v_data.get("word_study"))
        has_prakriya = bool(v_data.get("prakriya"))
        if not (has_anvaya and has_words and has_prakriya):
            needed_verses.append(v_num)

    needed_verses.sort()

    if needed_verses:
        log(f"-> Kanda {kanda} Sarga {sarga}: Enriching {len(needed_verses)}/{len(raw_sarga)} verses...")
        completed = 0
        total_needed = len(needed_verses)
        
        session = create_session()
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = {
                pool.submit(fetch_verse_data, session, kanda, sarga, v_num): v_num
                for v_num in needed_verses
            }
            for fut in as_completed(futures):
                v_num = futures[fut]
                completed += 1
                try:
                    res = fut.result()
                    v_str = str(v_num)
                    if v_str in raw_sarga:
                        ws = res.get("ws")
                        pr = res.get("pr")
                        if ws:
                            if ws.get("anvaya_dev"):
                                raw_sarga[v_str]["anvaya_dev"] = ws["anvaya_dev"]
                            if ws.get("anvaya_iast"):
                                raw_sarga[v_str]["anvaya_iast"] = ws["anvaya_iast"]
                            if ws.get("words"):
                                raw_sarga[v_str]["word_study"] = ws["words"]
                        if pr and pr.get("words"):
                            raw_sarga[v_str]["prakriya"] = {
                                "verified_count": pr.get("verified_count", 0),
                                "total_count": pr.get("total_count", 0),
                                "words": pr.get("words", []),
                            }
                except Exception as e:
                    log(f"    [WARN] Exception on {kanda}.{sarga}.{v_num}: {e}")

                if completed % 15 == 0 or completed == total_needed:
                    log(f"   [{kanda}.{sarga}] Progress: {completed}/{total_needed} verses ({int(completed/total_needed*100)}%)")

        # Write updated raw_sarga atomically
        tmp_file = json_file.with_suffix(".tmp")
        with open(tmp_file, "w", encoding="utf-8") as f:
            json.dump(raw_sarga, f, ensure_ascii=False, indent=2)
        tmp_file.replace(json_file)
    else:
        log(f"-> Kanda {kanda} Sarga {sarga}: Already fully enriched.")

    # Build the clean sarga format ready for Astro
    verses_list = []
    for v_str in sorted(raw_sarga.keys(), key=lambda x: int(x) if x.isdigit() else 9999):
        if not v_str.isdigit():
            continue
        v_data = raw_sarga[v_str]
        v_core = v_data.get("verse", {})

        comms = []
        for c in v_data.get("commentaries", []):
            comms.append({
                "heading": c.get("heading_plain", "") or c.get("heading_html", ""),
                "body_html": c.get("body_html", "")
            })

        verses_list.append({
            "num": int(v_str),
            "ce_status": v_core.get("ce_status", ""),
            "padas": v_core.get("padas", []),
            "padas_iast": v_core.get("padas_iast", []),
            "translation": v_core.get("eng_plain", "") or v_core.get("eng_html", ""),
            "anvaya_dev": v_data.get("anvaya_dev", ""),
            "anvaya_iast": v_data.get("anvaya_iast", ""),
            "word_study": v_data.get("word_study", []),
            "prakriya": v_data.get("prakriya", {}),
            "grammar": v_data.get("grammar", []),
            "meter": v_data.get("meter_html", ""),
            "concordance": v_data.get("concordance_html", ""),
            "variants": v_data.get("variants", []),
            "commentaries": comms,
            "audio_file": f"{kanda}.{sarga}.{v_str}.m4a"
        })

    clean_payload = {
        "kanda": kanda,
        "kanda_name": k_title,
        "kanda_sanskrit": k_sanskrit,
        "sarga": sarga,
        "title_dev": s_meta.get("title_dev", f"सर्गः {sarga}"),
        "title_iast": s_meta.get("title_iast", f"Sarga {sarga}"),
        "verse_count": len(verses_list),
        "verses": verses_list
    }

    out_clean_file = SARGAS_OUT_DIR / f"sarga_{kanda}_{sarga}.json"
    tmp_clean = out_clean_file.with_suffix(".tmp")
    with open(tmp_clean, "w", encoding="utf-8") as f:
        json.dump(clean_payload, f, ensure_ascii=False)
    tmp_clean.replace(out_clean_file)

    log(f"[✓] Kanda {kanda} Sarga {sarga}: {len(verses_list)} verses saved successfully.")

def main():
    manifest_path = BASE_DIR / "manifest.json"
    manifest = {}
    if manifest_path.exists():
        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)

    start_kanda = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    log(f"=== Starting Valmiki Ramayana Archive Enrichment from Kanda {start_kanda} ===")

    for k_num, k_slug, k_title, k_sanskrit, total_sargas in KANDAS:
        if k_num < start_kanda:
            continue
        log(f"\n==================== KĀṆḌA {k_num}: {k_title} ({total_sargas} Sargas) ====================")
        sargas_meta = manifest.get(str(k_num), [])
        
        for s_idx in range(1, total_sargas + 1):
            s_meta = {}
            for item in sargas_meta:
                if item.get("sarga") == s_idx:
                    s_meta = item
                    break
            enrich_sarga_file(k_num, k_slug, k_title, k_sanskrit, s_idx, s_meta, max_workers=6)
            time.sleep(0.3)

    log("=== Valmiki Ramayana Archive Enrichment COMPLETE across all 7 Kandas! ===")

if __name__ == "__main__":
    main()
