# Keyvora — Minimal Typing Speed Test

Keyvora is a fast, distraction-free typing speed test inspired by Monkeytype. It pairs a server-rendered FastAPI + Jinja2 backend (for clean URLs and SEO) with a zero-latency vanilla JavaScript client-side typing engine.

## Features

- **Zero-latency client-side typing engine**: Smooth animated caret, live WPM/accuracy/timer, backspace within current word, extra-character error highlighting, `Tab + Enter` restart, and `Esc` reset.
- **Fixed timer presets (60s to 300s)**: `60, 90, 120, 150, 180, 210, 240, 270, 300` seconds (5 minutes max), remembered in `localStorage`.
- **Three curated levels + Custom text**:
  - **Beginner**: 500+ short everyday lowercase words (2–5 letters).
  - **Learner**: 500+ medium words (4–8 letters) with occasional capitals, commas, and full stops.
  - **Master**: 500+ long/uncommon words with full punctuation, numbers, and mixed capitalization.
  - **Custom text**: Paste any passage (sanitized, whitespace-collapsed, capped at 10,000 chars).
- **Results & Personal Bests**: Net WPM, Raw WPM, Accuracy %, Consistency %, character breakdown, custom `<canvas>` WPM-over-time chart, and `localStorage` personal bests per level + duration.
- **SEO-ready**: Dedicated landing pages, unique metadata, Open Graph/Twitter tags, JSON-LD (`WebSite`, `WebApplication`, `FAQPage`), `/sitemap.xml`, `/robots.txt`, gzip compression, and custom 404.

## Project Structure

```text
keyvora/
├── app/
│   ├── routes/
│   │   ├── api.py
│   │   └── pages.py
│   ├── calculations.py
│   ├── config.py
│   ├── database.py
│   ├── main.py
│   ├── models.py
│   ├── seo.py
│   └── word_service.py
├── data/
│   ├── beginner.json
│   ├── learner.json
│   └── master.json
├── static/
│   ├── css/style.css
│   ├── img/favicon.svg
│   └── js/
│       ├── chart.js
│       ├── theme.js
│       └── typing-engine.js
├── templates/
│   ├── 404.html
│   ├── about.html
│   ├── base.html
│   ├── how_wpm.html
│   └── index.html
├── tests/
│   └── test_keyvora.py
├── .env.example
├── Dockerfile
├── requirements.txt
└── README.md
```

## Local Setup & Run

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000` in your browser.

## Run Tests

```bash
.venv/bin/pytest -v
```

## Docker Deployment

```bash
docker build -t keyvora .
docker run -p 8000:8000 --env-file .env.example keyvora
```
