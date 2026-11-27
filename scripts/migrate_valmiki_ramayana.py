#!/usr/bin/env python3
import os
import json
import glob
import re

SOURCE_DIR = "/home/anurag/Projects/Mega Datahub/shlokam/valmiki ramayana"
TARGET_DIR = "/home/anurag/Projects/vedantvani/data/valmiki-ramayana"
SARGAS_DIR = os.path.join(TARGET_DIR, "sargas")
AUDIO_TARGET_DIR = os.path.join(TARGET_DIR, "audio")

os.makedirs(SARGAS_DIR, exist_ok=True)
os.makedirs(AUDIO_TARGET_DIR, exist_ok=True)

KANDAS = [
    (1, "balakanda", "Bālakāṇḍa", "बालकाण्डम्", 77),
    (2, "ayodhyakanda", "Ayodhyākāṇḍa", "अयोध्याकाण्डम्", 119),
    (3, "aranyakanda", "Araṇyakāṇḍa", "अरण्यकाण्डम्", 75),
    (4, "kishkindhakanda", "Kiṣkindhākāṇḍa", "किष्किन्धाकाण्डम्", 67),
    (5, "sundarakanda", "Sundarakāṇḍa", "सुन्दरकाण्डम्", 68),
    (6, "yuddhakanda", "Yuddhakāṇḍa", "युद्धकाण्डम्", 131),
    (7, "uttarakanda", "Uttarakāṇḍa", "उत्तरकाण्डम्", 111),
]

# Read manifest.json
with open(os.path.join(SOURCE_DIR, "manifest.json"), "r", encoding="utf-8") as f:
    manifest = json.load(f)

summary = {
    "id": "valmiki-ramayana",
    "title": "Śrīmad Vālmīki Rāmāyaṇam",
    "title_sanskrit": "श्रीमद्वाल्मीकिरामायणम्",
    "category": "Canonical Sanskrit Epics (Ādikāvya)",
    "tradition": "itihasa",
    "author": "Maharṣi Vālmīki (महर्षि वाल्मीकिः)",
    "source": "Southern Recension collated with Baroda Critical Edition",
    "total_kandas": 7,
    "total_sargas": 648,
    "total_verses": 23504,
    "description": "The foundational epic (Ādikāvya) of classical Sanskrit literature composed by Maharṣi Vālmīki in 24,000 verses. Presented in complete 7 Kāṇḍas and 648 Sargas, collated line-by-line against the Baroda Critical Edition, complete with first-principles metrical scansion (Chando-vimarśaḥ), textual variants (Pāṭhabhedaḥ), word-by-word Pāṇinian grammar (Vyākaraṇam), exegesis from the Three Classical Commentaries (Tilaka, Bhūṣaṇa, and Śiromaṇi), and metered Sanskrit chant audio powered by Vāgdhenu (IISc).",
    "description_hindi": "महर्षि वाल्मीकि द्वारा प्रणीत संस्कृत साहित्य का परम आदि काव्य—श्रीमद्वाल्मीकिरामायणम्। सम्पूर्ण ७ काण्ड, ६४८ सर्ग एवं २४,००० श्लोकों का प्रामाणिक पाठ, बड़ौदा क्रिटिकल एडिशन के साथ पाठ-संवाद, छन्दोविमर्श, व्याकरण, तीन प्रमुख शास्त्रीय टीकाओं (तिलक, भूषण, शिरोमणि) का सार तथा वाग्धेनु द्वारा प्रस्तुत स्वर-बद्ध छन्दोमय मन्त्र-गान।",
    "kandas": []
}

total_processed_sargas = 0
total_processed_verses = 0

print("Processing sargas and building clean data structure...")

for k_num, k_slug, k_title, k_sanskrit, k_sargas_count in KANDAS:
    k_dir = os.path.join(SOURCE_DIR, f"kanda_{k_num}_{k_slug}")
    sargas_meta = manifest.get(str(k_num), [])
    
    kanda_verses_count = 0
    kanda_sargas_list = []
    
    # Symlink audio files for this kanda into AUDIO_TARGET_DIR
    k_audio_dir = os.path.join(k_dir, "audio")
    if os.path.exists(k_audio_dir):
        for af in os.listdir(k_audio_dir):
            src_af = os.path.join(k_audio_dir, af)
            dst_af = os.path.join(AUDIO_TARGET_DIR, af)
            if not os.path.exists(dst_af):
                os.symlink(src_af, dst_af)
    
    for s_idx, s_meta in enumerate(sargas_meta):
        s_num = s_meta["sarga"]
        t_dev = s_meta["title_dev"]
        t_iast = s_meta["title_iast"]
        v_count = s_meta["verse_count"]
        
        json_file = os.path.join(k_dir, f"sarga_{s_num:03d}_data.json")
        verses = []
        if os.path.exists(json_file):
            with open(json_file, "r", encoding="utf-8") as f:
                raw_sarga = json.load(f)
            
            for v_str in sorted(raw_sarga.keys(), key=lambda x: int(x) if x.isdigit() else 9999):
                v_data = raw_sarga[v_str]
                v_core = v_data.get("verse", {})
                
                # Format commentaries cleanly
                comms = []
                for c in v_data.get("commentaries", []):
                    comms.append({
                        "heading": c.get("heading_plain", "") or c.get("heading_html", ""),
                        "body_html": c.get("body_html", "")
                    })
                
                verses.append({
                    "num": int(v_str) if v_str.isdigit() else 0,
                    "ce_status": v_core.get("ce_status", ""),
                    "padas": v_core.get("padas", []),
                    "padas_iast": v_core.get("padas_iast", []),
                    "translation": v_core.get("eng_plain", "") or v_core.get("eng_html", ""),
                    "grammar": v_data.get("grammar", []),
                    "meter": v_data.get("meter_html", ""),
                    "concordance": v_data.get("concordance_html", ""),
                    "variants": v_data.get("variants", []),
                    "commentaries": comms,
                    "audio_file": f"{k_num}.{s_num}.{v_str}.m4a"
                })
        
        actual_v_count = len(verses) if verses else v_count
        kanda_verses_count += actual_v_count
        total_processed_verses += actual_v_count
        total_processed_sargas += 1
        
        sarga_payload = {
            "kanda": k_num,
            "kanda_name": k_title,
            "kanda_sanskrit": k_sanskrit,
            "sarga": s_num,
            "title_dev": t_dev,
            "title_iast": t_iast,
            "verse_count": actual_v_count,
            "verses": verses
        }
        
        sarga_out_file = os.path.join(SARGAS_DIR, f"sarga_{k_num}_{s_num}.json")
        with open(sarga_out_file, "w", encoding="utf-8") as f:
            json.dump(sarga_payload, f, ensure_ascii=False)
            
        kanda_sargas_list.append({
            "sarga": s_num,
            "title_dev": t_dev,
            "title_iast": t_iast,
            "verse_count": actual_v_count
        })
        
    summary["kandas"].append({
        "kanda": k_num,
        "name": k_title,
        "name_sanskrit": k_sanskrit,
        "total_sargas": len(kanda_sargas_list),
        "total_verses": kanda_verses_count,
        "sargas": kanda_sargas_list
    })
    print(f"  • Kanda {k_num}: {k_title} ({len(kanda_sargas_list)} sargas, {kanda_verses_count} verses)")

with open(os.path.join(TARGET_DIR, "summary.json"), "w", encoding="utf-8") as f:
    json.dump(summary, f, ensure_ascii=False, indent=2)

print(f"\nMigration Complete! Processed {total_processed_sargas} sargas and {total_processed_verses} verses.")
