---
name: vedantvani
description: Fetch, read, and explain verses from 38 canonical Sanskrit scriptures hosted on VedāntVāṇī (Bhagavad Gītā, Brahma Sūtras, 11 Mukhya Upaniṣads, 18 Advaita Prakaraṇa Granthas, Yoga Sūtras, Haṭha Yoga Pradīpikā, Gheraṇḍa Saṁhitā, Śiva Saṁhitā, Śrī Rudram, Adhyātma Rāmāyaṇa, and Vālmīki Rāmāyaṇa). Use when the user asks for a specific verse, shloka, mantra, sutra, commentary, transliteration, or translation from any of these scriptures.
---

# VedāntVāṇī Scripture Reader

Retrieve exact Sanskrit verses, IAST transliterations, English/Hindi translations, word-by-word breakdowns, and classical commentaries from the live static JSON API at VedāntVāṇī.

## Base URLs

- Primary: `https://vedantvani.pages.dev/data`
- Mirror: `https://vedantvani.qzz.io/data`
- Reader web link: `https://vedantvani.pages.dev/read/{scripture_id}?c={chapter}&v={verse}`

## How to Fetch Any Verse

Always match the scripture ID to one of the three data layouts below:

### 1. Standard Scriptures (36 texts)
```text
GET https://vedantvani.pages.dev/data/{scripture_id}/chapters/chapter_{chapter_number}.json
```
- Returns a JSON **array** of verse objects for that chapter.
- Find the requested verse where `metadata.verse_number == verse` (or `verse_number == verse`).
- Key fields:
  - `sanskrit_shloka` (or `text`) — Devanagari verse
  - `transliteration` — IAST transliteration
  - `translation` (or `translations` array) — English meaning
  - `alternative_meanings`, `comparative_note` — edition nuances (when available)
  - `word_by_word` — grammatical breakdown
  - `commentaries` — classical Bhāṣyas (Advaita, Viśiṣṭādvaita, Dvaita, Vyāsa, etc.)
  - `commentary_faqs` — Q&A insights

### 2. Adhyātma Rāmāyaṇa (`adhyatma-ramayana`)
```text
GET https://vedantvani.pages.dev/data/adhyatma-ramayana/summary.json
GET https://vedantvani.pages.dev/data/adhyatma-ramayana/kandas/kanda_{kanda_number}.json
```
- Each kanda JSON has `sargas[]` → `events[]` → `verses[]`.
- Match `sarga_number == sarga` and `verse_number == verse`.
- Key fields: `sanskrit`, `transliteration`, `translation_english`, `translation_hindi`, `verse_coordinate`.

### 3. Vālmīki Rāmāyaṇa (`valmiki-ramayana`)
```text
GET https://vedantvani.pages.dev/data/valmiki-ramayana/summary.json
GET https://vedantvani.pages.dev/data/valmiki-ramayana/sargas/sarga_{kanda_number}_{sarga_number}.json
```
- Each sarga JSON has `verses[]`.
- Match `num == verse`.
- Key fields: `padas` (Sanskrit lines), `padas_iast` (IAST lines), `translation`, `hindi_translation`, `anvaya_dev`, `anvaya_iast`, `word_study`, `grammar`, `meter`, `commentaries`.

### Master Catalog
```text
GET https://vedantvani.pages.dev/data/scriptures.json
```

## Response Formatting Guidelines

When presenting a verse to the user:
1. Show the **scripture name & coordinate** (e.g., `Bhagavad Gītā 2.47`) with a link to `https://vedantvani.pages.dev/read/{scripture_id}?c={chapter}&v={verse}`.
2. Present the **Sanskrit (Devanagari)**, **IAST transliteration**, and **English translation** cleanly.
3. Include **word-by-word meanings** or **classical commentaries** when asked or helpful for philosophical clarity.
4. Keep quotes faithful to the fetched JSON — do not invent verse numbers or Sanskrit text. If a chapter JSON cannot be fetched or is truncated, tell the user and share the direct URL.

## Complete Scripture ID Catalog

| ID | Name | Category | Chapters | Verses |
| --- | --- | --- | --- | --- |
| `bhagavad-gita` | Bhagavad Gita | Core Scriptures | 18 | 701 |
| `brahmasutra` | Brahma Sutras | Prasthanatrayi | 16 | 555 |
| `upanishad-isha` | Isha Upanishad | Sringeri Upanishads | 1 | 18 |
| `upanishad-kena-pada` | Kena Upanishad (Pada Bhashya) | Sringeri Upanishads | 4 | 35 |
| `upanishad-kena-vakya` | Kena Upanishad (Vakya Bhashya) | Sringeri Upanishads | 4 | 35 |
| `upanishad-kathaka` | Katha Upanishad | Sringeri Upanishads | 2 | 120 |
| `upanishad-prashna` | Prashna Upanishad | Sringeri Upanishads | 6 | 67 |
| `upanishad-mundaka` | Mundaka Upanishad | Sringeri Upanishads | 3 | 65 |
| `upanishad-mandukya` | Mandukya Upanishad | Sringeri Upanishads | 4 | 227 |
| `upanishad-taitiriya` | Taittiriya Upanishad | Sringeri Upanishads | 3 | 53 |
| `upanishad-aitareya` | Aitareya Upanishad | Sringeri Upanishads | 3 | 33 |
| `upanishad-chandogya` | Chandogya Upanishad | Sringeri Upanishads | 8 | 629 |
| `upanishad-brha` | Brhadaranyaka Upanishad | Sringeri Upanishads | 6 | 434 |
| `yogasutras` | Patanjali Yoga Sutras | Core Scriptures | 4 | 205 |
| `rudram` | Sri Rudram | Core Scriptures | 1 | 80 |
| `prakarana-atmabodha` | Atmabodha | Advaita Prakarana Texts | 2 | 69 |
| `prakarana-aparokshanubhuti` | Aparokshanubhuti | Advaita Prakarana Texts | 3 | 145 |
| `prakarana-ashtavakra-gita` | Ashtavakra Gita | Advaita Prakarana Texts | 20 | 298 |
| `prakarana-brahma-jnanavali-mala` | Brahma Jnanavali Mala | Advaita Prakarana Texts | 1 | 21 |
| `prakarana-dasa-shloki` | Dasa Shloki | Advaita Prakarana Texts | 1 | 11 |
| `prakarana-hastamalaka-stotram` | Hastamalaka Stotram | Advaita Prakarana Texts | 1 | 13 |
| `prakarana-hastamalakiya-bhashya` | Hastamalakiya Bhashya | Advaita Prakarana Texts | 1 | 12 |
| `prakarana-kaupina-panchakam` | Kaupina Panchakam | Advaita Prakarana Texts | 1 | 5 |
| `prakarana-manisha-panchakam` | Manisha Panchakam | Advaita Prakarana Texts | 1 | 11 |
| `prakarana-nyayarakshamani` | Nyayarakshamani | Advaita Prakarana Texts | 5 | 42 |
| `prakarana-saddarshanam` | Saddarshanam | Advaita Prakarana Texts | 1 | 44 |
| `prakarana-sadhana-panchakam` | Sadhana Panchakam | Advaita Prakarana Texts | 1 | 5 |
| `prakarana-shatashloki` | Shatashloki | Advaita Prakarana Texts | 3 | 101 |
| `prakarana-tattvabodha` | Tattvabodha | Advaita Prakarana Texts | 1 | 42 |
| `prakarana-upadesa-saaram` | Upadesa Saaram | Advaita Prakarana Texts | 1 | 30 |
| `prakarana-vakya-vritti` | Vakya Vritti | Advaita Prakarana Texts | 2 | 54 |
| `prakarana-vivekachudamani` | Vivekachudamani | Advaita Prakarana Texts | 12 | 580 |
| `sankhya-karika-gaudapada` | Sāṅkhyakārikā (Gauḍapāda Bhāṣya) | Advaita Prakarana Texts | 1 | 70 |
| `hatha-yoga-pradipika` | Hatha Yoga Pradipika | Yoga Scriptures | 4 | 387 |
| `gheranda-samhita` | Gheranda Samhita | Yoga Scriptures | 8 | 369 |
| `shiva-samhita` | Shiva Samhita | Yoga Scriptures | 5 | 518 |
| `adhyatma-ramayana` | Adhyātma Rāmāyaṇa | Itihāsas & Epics | 65 sargas | 4247 |
| `valmiki-ramayana` | Vālmīki Rāmāyaṇa | Itihāsas & Epics | kanda/sarga layout | — |
