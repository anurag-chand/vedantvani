#!/usr/bin/env python3
import os
import glob
from pathlib import Path

BASE_DIR = Path("/data/home/itihasa_archive")
LOG_FILE = BASE_DIR / "enrichment.log"

print("=" * 60)
print("Valmiki Ramayana Enrichment Progress on Instabox")
print("=" * 60)

# Check running process
res = os.popen("pgrep -fl enrich_archive.py").read().strip()
if res:
    print(f"[STATUS] Running: {res}")
else:
    print("[STATUS] Not currently running.")

# Count ready clean sarga files
clean_files = list(BASE_DIR.glob("sargas/sarga_*.json"))
print(f"[OUTPUT] {len(clean_files)} / 648 clean sargas generated in sargas/")

# Show last 15 log lines
if LOG_FILE.exists():
    print("\n--- Recent Log Lines ---")
    lines = LOG_FILE.read_text(encoding="utf-8").strip().splitlines()
    for l in lines[-15:]:
        print(l)
print("=" * 60)
