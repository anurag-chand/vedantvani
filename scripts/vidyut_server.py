from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
import re, time, gc, ctypes, asyncio

from vidyut.prakriya import Vyakarana
from vidyut.lipi import transliterate, Scheme

app = FastAPI(title="VedantVani Vidyut API", version="0.4.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DATA_DIR = Path("/home/ubuntu/valmiki_ramayana/vidyut_data")

# Load Sutras map (~0.3 MB in memory)
sutras = {}
sutra_file = DATA_DIR / "prakriya" / "sutrapatha.tsv"
if sutra_file.exists():
    with open(sutra_file, "r", encoding="utf-8") as f:
        for line in f:
            parts = line.strip().split("\t")
            if len(parts) == 2:
                sutras[parts[0]] = parts[1]

# Lightweight core engine (~3 MB)
vyakarana = Vyakarana()

# Lazy-loaded heavier modules
_cheda = None
_kosha = None

IDLE_TIMEOUT_SECONDS = 15 * 60  # 15 minutes idle threshold
_last_activity_time = time.time()

def record_activity():
    global _last_activity_time
    _last_activity_time = time.time()

def flush_memory():
    global _cheda, _kosha
    flushed = False
    if _cheda is not None or _kosha is not None:
        _cheda = None
        _kosha = None
        gc.collect()
        try:
            libc = ctypes.CDLL("libc.so.6")
            libc.malloc_trim(0)
        except Exception:
            pass
        flushed = True
    return flushed

@app.on_event("startup")
async def startup_event():
    async def idle_cleanup_watchdog():
        while True:
            await asyncio.sleep(60)
            idle_time = time.time() - _last_activity_time
            if idle_time >= IDLE_TIMEOUT_SECONDS and (_cheda is not None or _kosha is not None):
                flush_memory()
                print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Auto-flushed inactive modules from RAM. Idle: {round(idle_time/60, 1)}m. RAM: {get_rss_mb()} MB", flush=True)
    asyncio.create_task(idle_cleanup_watchdog())

def get_cheda_engine():
    global _cheda
    record_activity()
    if _cheda is None:
        from vidyut.cheda import Chedaka
        _cheda = Chedaka(DATA_DIR)
    return _cheda

def get_kosha_engine():
    global _kosha
    record_activity()
    if _kosha is None:
        from vidyut.kosha import Kosha
        _kosha = Kosha(DATA_DIR / "kosha")
    return _kosha

def get_rss_mb():
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return round(int(line.split()[1]) / 1024, 2)
    except Exception:
        pass
    return 0

def detect_scheme(text):
    if re.search(r"[\u0900-\u097F]", text):
        return Scheme.Devanagari
    if re.search(r"[āīūṛṝḷḹñṅṇṭḍśṣṃḥ]", text):
        return Scheme.Iast
    return Scheme.Slp1

def clean_input_to_slp(text):
    text = text.strip()
    scheme = detect_scheme(text)
    if scheme == Scheme.Devanagari:
        clean = re.sub(r"[^\u0900-\u097F\s]", " ", text)
        clean = re.sub(r"[।॥०-९\s]+", " ", clean).strip()
        slp = transliterate(clean, Scheme.Devanagari, Scheme.Slp1)
    elif scheme == Scheme.Iast:
        slp = transliterate(text, Scheme.Iast, Scheme.Slp1)
    else:
        slp = text
    slp = re.sub(r"[^a-zA-Z~/\\s]+", " ", slp)
    return re.sub(r"\s+", " ", slp).strip()

def build_prakriya_steps(history):
    steps = []
    for s in history:
        code = str(s.code)
        s_slp = sutras.get(code, "")
        rule_dev = transliterate(s_slp, Scheme.Slp1, Scheme.Devanagari) if s_slp else ""
        rule_iast = transliterate(s_slp, Scheme.Slp1, Scheme.Iast) if s_slp else ""
        
        res_str = " + ".join(s.result)
        res_dev = transliterate(res_str, Scheme.Slp1, Scheme.Devanagari)
        res_iast = transliterate(res_str, Scheme.Slp1, Scheme.Iast)
        
        code_url_part = code.replace(".", "/")
        steps.append({
            "source": "Ashtadhyayi",
            "code": code,
            "rule_dev": rule_dev,
            "rule_iast": rule_iast,
            "result_dev": res_dev,
            "result_iast": res_iast,
            "url": f"https://ashtadhyayi.com/sutraani/{code_url_part}"
        })
    return steps

@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "service": "vidyut-api",
        "sutras_loaded": len(sutras),
        "engine": "vidyut-prakriya-0.4.0",
        "ram_rss_mb": get_rss_mb(),
        "cheda_loaded": _cheda is not None,
        "kosha_loaded": _kosha is not None,
        "idle_minutes": round((time.time() - _last_activity_time) / 60, 2),
        "auto_flush_timeout_min": round(IDLE_TIMEOUT_SECONDS / 60, 1)
    }

@app.get("/api/flush")
def trigger_flush():
    flushed = flush_memory()
    return {
        "flushed": flushed,
        "ram_rss_mb": get_rss_mb(),
        "cheda_loaded": _cheda is not None,
        "kosha_loaded": _kosha is not None
    }

@app.get("/api/prakriya")
def get_prakriya(word: str = Query(..., description="Sanskrit word in Devanagari, IAST, or SLP1")):
    record_activity()
    t0 = time.time()
    slp_text = clean_input_to_slp(word)
    if not slp_text:
        return {"input": word, "words": [], "time_ms": 0}
        
    try:
        ch = get_cheda_engine()
        tokens = ch.run(slp_text)
    except Exception:
        tokens = []

    words_out = []
    for t in tokens:
        w_dev = transliterate(t.text, Scheme.Slp1, Scheme.Devanagari)
        w_iast = transliterate(t.text, Scheme.Slp1, Scheme.Iast)
        l_dev = transliterate(t.lemma, Scheme.Slp1, Scheme.Devanagari) if t.lemma else ""
        l_iast = transliterate(t.lemma, Scheme.Slp1, Scheme.Iast) if t.lemma else ""
        
        item = {
            "surface_dev": w_dev,
            "surface_iast": w_iast,
            "lemma_dev": l_dev,
            "lemma_iast": l_iast,
            "meta": str(t.data) if t.data else "",
            "derivations": []
        }
        
        if t.data:
            try:
                derivations = vyakarana.derive(t.data)
                for d in derivations:
                    item["derivations"].append({
                        "derived_dev": transliterate(d.text, Scheme.Slp1, Scheme.Devanagari),
                        "derived_iast": transliterate(d.text, Scheme.Slp1, Scheme.Iast),
                        "steps": build_prakriya_steps(d.history)
                    })
            except Exception:
                pass
                
        words_out.append(item)
        
    return {
        "input": word,
        "count": len(words_out),
        "words": words_out,
        "time_ms": round((time.time() - t0) * 1000, 2)
    }

@app.get("/api/cheda")
def get_cheda(text: str = Query(..., description="Sanskrit hemistich or sentence to split")):
    record_activity()
    t0 = time.time()
    slp_text = clean_input_to_slp(text)
    if not slp_text:
        return {"input": text, "tokens": [], "time_ms": 0}
        
    try:
        ch = get_cheda_engine()
        tokens = ch.run(slp_text)
    except Exception:
        tokens = []
        
    out_tokens = []
    for t in tokens:
        out_tokens.append({
            "word_dev": transliterate(t.text, Scheme.Slp1, Scheme.Devanagari),
            "word_iast": transliterate(t.text, Scheme.Slp1, Scheme.Iast),
            "lemma_dev": transliterate(t.lemma, Scheme.Slp1, Scheme.Devanagari) if t.lemma else "",
            "lemma_iast": transliterate(t.lemma, Scheme.Slp1, Scheme.Iast) if t.lemma else "",
            "info": str(t.data) if t.data else ""
        })
        
    return {
        "input": text,
        "count": len(out_tokens),
        "tokens": out_tokens,
        "time_ms": round((time.time() - t0) * 1000, 2)
    }

@app.get("/api/kosha")
def get_kosha(word: str = Query(..., description="Root or word to search in Kosha")):
    record_activity()
    t0 = time.time()
    slp_text = clean_input_to_slp(word)
    if not slp_text:
        return {"input": word, "entries": [], "time_ms": 0}
        
    entries = []
    try:
        k = get_kosha_engine()
        raw_entries = k.get(slp_text)
        if raw_entries:
            for e in raw_entries[:10]:
                entries.append({
                    "raw": str(e),
                    "lemma": transliterate(e.lemma, Scheme.Slp1, Scheme.Devanagari) if hasattr(e, "lemma") and e.lemma else "",
                    "info": str(type(e).__name__)
                })
    except Exception:
        pass
        
    return {
        "input": word,
        "count": len(entries),
        "entries": entries,
        "time_ms": round((time.time() - t0) * 1000, 2)
    }
