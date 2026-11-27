#!/usr/bin/env python3
"""
Memory-safe, resumable batch uploader for Valmiki Ramayana audio chants to Hugging Face.
Uploads in small commits of 250 files to keep RAM usage low (~150MB) and prevent system freeze.
"""

import os
import gc
import sys
import time
from pathlib import Path
from huggingface_hub import HfApi, CommitOperationAdd

REPO_ID = "anurag-chand/valmiki-ramayana-audio"
AUDIO_ROOT = Path(__file__).resolve().parent.parent / "data" / "valmiki-ramayana" / "audio"
BATCH_SIZE = 250

def get_existing_files(api):
    print("Fetching list of already uploaded files on Hugging Face...")
    try:
        files = api.list_repo_files(repo_id=REPO_ID, repo_type="dataset")
        return set(files)
    except Exception as e:
        print(f"Warning: could not fetch existing files: {e}")
        return set()

def upload_batches(start_kanda=1, end_kanda=7):
    api = HfApi()
    existing_files = get_existing_files(api)
    print(f"Found {len(existing_files)} files already present in {REPO_ID}.\n")

    for k in range(start_kanda, end_kanda + 1):
        kanda_dir = AUDIO_ROOT / f"kanda_{k}"
        if not kanda_dir.exists():
            continue

        all_files = sorted(list(kanda_dir.glob("*.m4a")))
        # Filter out files that already exist in repo
        pending_files = [f for f in all_files if f"kanda_{k}/{f.name}" not in existing_files]
        total_kanda = len(all_files)
        total_pending = len(pending_files)

        print(f"==================================================")
        print(f"📖 KĀṆḌA {k}: {total_pending}/{total_kanda} pending upload")
        print(f"==================================================")

        if not pending_files:
            print(f"✅ Kāṇḍa {k} is already fully uploaded. Skipping.\n")
            continue

        # Upload in small batches of BATCH_SIZE
        for i in range(0, total_pending, BATCH_SIZE):
            batch = pending_files[i : i + BATCH_SIZE]
            operations = [
                CommitOperationAdd(path_in_repo=f"kanda_{k}/{f.name}", path_or_fileobj=str(f))
                for f in batch
            ]

            batch_num = (i // BATCH_SIZE) + 1
            total_batches = (total_pending + BATCH_SIZE - 1) // BATCH_SIZE
            percent = min(100.0, ((i + len(batch)) / total_pending) * 100)

            print(f"  → Kāṇḍa {k} [Batch {batch_num}/{total_batches}] Uploading {len(batch)} files ({percent:.1f}%)...", end="", flush=True)

            retries = 3
            while retries > 0:
                try:
                    api.create_commit(
                        repo_id=REPO_ID,
                        repo_type="dataset",
                        operations=operations,
                        commit_message=f"Upload Kāṇḍa {k} audio chants (batch {batch_num}/{total_batches})"
                    )
                    print(" ✓ Done")
                    break
                except Exception as e:
                    retries -= 1
                    print(f"\n  [WARN] Commit failed: {e}. Retrying ({retries} left)...")
                    time.sleep(3)
                    if retries == 0:
                        print(f"  [ERROR] Skipping batch {batch_num} due to repeated errors.")

            # Free memory explicitly after every batch
            del operations
            del batch
            gc.collect()
            time.sleep(0.5)

        print(f"✅ Finished Kāṇḍa {k}!\n")

    print("\n🎉 All Kāṇḍa audio batches processed successfully!")

if __name__ == "__main__":
    k_start = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    k_end = int(sys.argv[2]) if len(sys.argv) > 2 else 7
    upload_batches(k_start, k_end)
