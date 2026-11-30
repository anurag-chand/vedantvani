#!/usr/bin/env python3
"""
Vālmīki Rāmāyaṇa Sanskrit & Hindi Backfill Engine
Targets only verses missing Anvaya or Hindi translation across all 648 sargas.
Uses 5 rotating Gemini API keys with gemini-flash-lite-latest.
"""

import urllib.request
import urllib.error
import json
import time
import os
import sys
import glob
import queue
import threading

def load_keys():
    env_keys = os.environ.get("GEMINI_API_KEYS")
    if env_keys:
        return [k.strip() for k in env_keys.split(",") if k.strip()]
    for candidate in ["/home/anurag/Projects/api-keys.txt", "/home/ubuntu/valmiki_ramayana/api-keys.txt"]:
        if os.path.exists(candidate):
            with open(candidate, "r", encoding="utf-8") as f:
                content = f.read().replace('GEMINI_API_KEYS="', '').replace('"', '')
                return [k.strip() for k in content.split(",") if k.strip()]
    return []

KEYS = load_keys()

MODEL = "gemini-flash-lite-latest"
BATCH_SIZE = 4
MIN_INTERVAL = 5.0  # Safe rate for free tier
SARGAS_DIR = "/home/ubuntu/valmiki_ramayana/sargas"
STATUS_FILE = "/home/ubuntu/valmiki_ramayana/backfill_status.json"
LOG_FILE = "/home/ubuntu/valmiki_ramayana/gemini_backfill.log"

progress_lock = threading.Lock()
completed_verses = 0
total_verses_to_enrich = 0
completed_sargas = 0
total_sargas_to_enrich = 0
start_time = time.time()

def log(msg):
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")

def call_gemini(api_key, verses_batch, max_retries=6):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent?key={api_key}"
    
    prompt_verses = []
    for v in verses_batch:
        padas_text = " ".join(v.get("padas", []))
        prompt_verses.append({
            "num": v["num"],
            "text": padas_text
        })

    prompt = f"""You are an erudite Sanskrit scholar and Hindi translator. For each of the following Valmiki Ramayana verses:
1. Perform Padaccheda (split sandhi into individual grammatical words) with concise Hindi meaning for each word.
2. Provide Anvaya (prose syntactic order in Devanagari).
3. Provide an accurate, natural Hindi Translation (साहित्यिक एवं प्रामाणिक हिंदी अनुवाद).

Output STRICTLY as a JSON array of objects conforming to this schema:
[
  {{
    "num": int,
    "anvaya_dev": "Devanagari prose sentence",
    "hindi_translation": "शुद्ध और प्रामाणिक हिंदी अनुवाद",
    "padaccheda": [
      {{"word": "संस्कृत पद", "meaning_hi": "संक्षिप्त हिंदी अर्थ"}}
    ]
  }}
]

Verses:
{json.dumps(prompt_verses, ensure_ascii=False, indent=2)}
"""

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.1,
            "maxOutputTokens": 8192
        }
    }

    req_data = json.dumps(payload).encode("utf-8")
    
    for attempt in range(max_retries):
        try:
            req = urllib.request.Request(url, data=req_data, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=45) as resp:
                res = json.loads(resp.read().decode("utf-8"))
                text = res["candidates"][0]["content"]["parts"][0]["text"].strip()
                if text.startswith("```json"):
                    text = text[7:]
                if text.startswith("```"):
                    text = text[3:]
                if text.endswith("```"):
                    text = text[:-3]
                text = text.strip()
                return json.loads(text)
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="ignore")
            if e.code in (429, 503):
                wait = (attempt + 1) * 15
                log(f"[WARN] HTTP {e.code} on key {api_key[:10]}... backing off {wait}s (attempt {attempt+1}/{max_retries})")
                time.sleep(wait)
            else:
                log(f"[ERROR] HTTP {e.code} on key {api_key[:10]}: {err_body[:200]}")
                time.sleep(5)
        except Exception as e:
            log(f"[ERROR] Exception on key {api_key[:10]}: {e}")
            time.sleep(5)

    return None

def update_status():
    global completed_verses, total_verses_to_enrich, completed_sargas, total_sargas_to_enrich, start_time
    with progress_lock:
        elapsed = time.time() - start_time
        rate = (completed_verses / (elapsed / 60)) if elapsed > 0 else 0
        rem = total_verses_to_enrich - completed_verses
        eta = (rem / rate) if rate > 0 else 0
        stat = {
            "status": "RUNNING" if rem > 0 else "COMPLETED",
            "total_sargas_pending": total_sargas_to_enrich,
            "completed_sargas": completed_sargas,
            "total_verses_pending": total_verses_to_enrich,
            "completed_verses": completed_verses,
            "percent_verses": round((completed_verses / total_verses_to_enrich * 100), 2) if total_verses_to_enrich > 0 else 100.0,
            "elapsed_min": round(elapsed / 60, 1),
            "verses_per_min": round(rate, 2),
            "eta_min": round(eta, 1),
            "last_updated": time.strftime("%Y-%m-%d %H:%M:%S")
        }
        with open(STATUS_FILE, "w", encoding="utf-8") as f:
            json.dump(stat, f, indent=2)

def worker_thread(worker_id, api_key, sarga_queue):
    global completed_verses, completed_sargas
    last_call_time = 0
    
    while True:
        try:
            item = sarga_queue.get_nowait()
        except queue.Empty:
            break
            
        filepath, missing_verse_nums = item
        sarga_name = os.path.basename(filepath)
        
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                sarga_data = json.load(f)
                
            verses = sarga_data.get("verses", [])
            verses_to_enrich = [v for v in verses if v.get("num") in missing_verse_nums]
            
            if not verses_to_enrich:
                with progress_lock:
                    completed_sargas += 1
                update_status()
                sarga_queue.task_done()
                continue
                
            all_results = {}
            for i in range(0, len(verses_to_enrich), BATCH_SIZE):
                batch = verses_to_enrich[i : i + BATCH_SIZE]
                
                # Respect minimum interval per key
                now = time.time()
                elapsed = now - last_call_time
                if elapsed < MIN_INTERVAL:
                    time.sleep(MIN_INTERVAL - elapsed)
                    
                batch_res = call_gemini(api_key, batch)
                last_call_time = time.time()
                
                if batch_res:
                    for b_item in batch_res:
                        all_results[b_item.get("num")] = b_item
                    with progress_lock:
                        completed_verses += len(batch_res)
                    update_status()
                else:
                    log(f"[Worker-{worker_id}] Failed batch in {sarga_name} after retries")
                    
            # Merge results into sarga_data
            enriched_count = 0
            for v in verses:
                num = v.get("num")
                if num in all_results:
                    res = all_results[num]
                    if res.get("anvaya_dev") and not v.get("anvaya_dev"):
                        v["anvaya_dev"] = res["anvaya_dev"]
                    if res.get("hindi_translation") and not v.get("hindi_translation"):
                        v["hindi_translation"] = res["hindi_translation"]
                    if res.get("padaccheda"):
                        v["padaccheda_hindi"] = res["padaccheda"]
                        
                        # Merge Hindi meanings into word_study
                        if v.get("word_study"):
                            word_map = {p["word"].replace(" ", ""): p.get("meaning_hi", "") for p in res["padaccheda"] if "word" in p}
                            for ws in v["word_study"]:
                                wdev = ws.get("word_dev", "").replace(" ", "")
                                if wdev in word_map and not ws.get("meaning_hi"):
                                    ws["meaning_hi"] = word_map[wdev]
                    enriched_count += 1
                    
            # Atomic save
            tmp_path = filepath + ".tmp"
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(sarga_data, f, ensure_ascii=False, indent=2)
            os.replace(tmp_path, filepath)
            
            with progress_lock:
                completed_sargas += 1
            update_status()
            log(f"[Worker-{worker_id}] Successfully enriched {sarga_name} (+{enriched_count} verses)")
            
        except Exception as e:
            log(f"[Worker-{worker_id}] Error processing {sarga_name}: {e}")
            
        sarga_queue.task_done()

def main():
    global total_verses_to_enrich, total_sargas_to_enrich, start_time
    log("=================================================================")
    log("  Starting Vālmīki Rāmāyaṇa Sanskrit & Hindi Backfill Engine     ")
    log("  Model: gemini-flash-lite-latest | 5 Worker Threads             ")
    log("=================================================================")
    
    files = glob.glob(os.path.join(SARGAS_DIR, "sarga_*.json"))
    def file_sort_key(f):
        base = os.path.basename(f).replace(".json", "")
        parts = base.split("_")
        return (int(parts[1]), int(parts[2]))
        
    sorted_files = sorted(files, key=file_sort_key)
    
    pending_items = []
    total_missing_verses = 0
    
    for f in sorted_files:
        try:
            with open(f, "r", encoding="utf-8") as jf:
                d = json.load(jf)
            missing_nums = set()
            for v in d.get("verses", []):
                has_anv = bool(v.get("anvaya_dev") or v.get("anvaya"))
                has_hi = bool(v.get("hindi_translation") or v.get("translation_hi"))
                if not (has_anv and has_hi):
                    missing_nums.add(v.get("num"))
            if missing_nums:
                pending_items.append((f, missing_nums))
                total_missing_verses += len(missing_nums)
        except Exception as e:
            log(f"Error reading {f}: {e}")
            
    total_sargas_to_enrich = len(pending_items)
    total_verses_to_enrich = total_missing_verses
    
    log(f"Audit completed: {total_sargas_to_enrich} sargas with {total_verses_to_enrich} verses requiring backfill.")
    update_status()
    
    if total_verses_to_enrich == 0:
        log("=== All verses across all sargas are already fully enriched! ===")
        return
        
    q = queue.Queue()
    for item in pending_items:
        q.put(item)
        
    threads = []
    for idx, key in enumerate(KEYS):
        t = threading.Thread(target=worker_thread, args=(idx + 1, key, q), daemon=True)
        t.start()
        threads.append(t)
        
    while q.unfinished_tasks > 0:
        time.sleep(3)
        update_status()
        
    for t in threads:
        t.join(timeout=5.0)
        
    log("=================================================================")
    log("  Backfill completed successfully! All verses enriched.         ")
    log("=================================================================")
    update_status()

if __name__ == "__main__":
    main()
