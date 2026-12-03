# Keyvora — Minimal Typing Speed Test

Keyvora is a fast, distraction-free typing speed test inspired by Monkeytype. It pairs a server-rendered FastAPI + Jinja2 backend (for clean URLs and SEO) with a zero-latency vanilla JavaScript client-side typing engine.

## Features

- **Zero-latency client-side typing engine**: Smooth animated caret, live WPM/accuracy/timer, backspace within current word, extra-character error highlighting, `Tab + Enter` restart, and `Esc` reset.
- **Fixed timer presets (15s to 300s)**: `15, 30, 45, 60, 90, 120, 150, 180, 210, 240, 270, 300` seconds (5 minutes max, `60s` default), remembered in `localStorage`.
- **Skill Levels & Developer Mode**:
  - **Beginner**: 500+ short everyday lowercase words (2–5 letters).
  - **Learner**: 500+ medium words (4–8 letters) with occasional capitals, commas, and full stops.
  - **Master**: 500+ long/uncommon words with full punctuation, numbers, and mixed capitalization.
  - **Developer Mode**: Code snippets for **Python**, **JavaScript**, **Java**, **C++**, **SQL**, **HTML/CSS**, and **Terminal & Git** with indentation (`Tab`), newlines (`Enter`), and **Symbol Accuracy** tracking.
  - **Custom text**: Paste any passage (sanitized, whitespace-collapsed, capped at 10,000 chars).
- **Live Typing Heatmap**: Per-key accuracy and speed (ms) computed client-side with an interactive QWERTY keyboard heatmap on the results screen and cumulative heatmap on **My Progress**.
- **Typing RPG (XP, Levels, Streaks & Badges)**: Earn XP based on WPM, accuracy, difficulty, and duration (with anti-farming guards), track your daily streak, and unlock 14 achievement badges (including **Certificate Master** and **Survivor**).
- **Verified Typing Certificates (`/verify/{verification_id}`)**: Signed-in users can issue tamper-proof certificates for any saved `>= 60s` test, complete with an HMAC-signed verification ID, a public verification page, and a downloadable black + neon PNG with an embedded QR code.
- **Survival Typing Mode**: Falling-words arcade mode across Beginner / Learner / Master difficulty with 5 lives, wave speed ramping, `x1`–`x5` combos, `Esc` pause/resume, high-score tracking, and guest-merge support.
- **1v1 Typing Battle (`/battle`, `/typing-battle`)**: Real-time private room battles over FastAPI WebSockets supporting Race to Finish and Timed (30s/60s) modes across Beginner, Learner, Master, and Developer levels, with live opponent progress bars, 3-2-1 countdown, authoritative anti-cheat, 15s reconnect grace period, rematch voting, and battle XP/badges (**First Blood**, **Battle Ready**, **Undefeated**).
- **My Progress Page (`/progress`)**: Daily/Weekly/Monthly WPM & accuracy timeline charts, GitHub-style 16-week activity calendar, personal bests, cumulative key heatmap, badges, and recent tests. Works for both guests (`localStorage`) and signed-in users (SQLite).
- **Low-Friction Authentication**:
  - **Guest mode** (default): No login required; full features stored locally.
  - **Continue with Google**: One-click Google OAuth 2.0 / OpenID Connect via Authlib.
  - **Username + Password**: Simple 2-field sign-up/login with Argon2id hashing, CSRF protection, rate limiting, and automatic guest-progress merging on sign-in.

## Local Setup & Run

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open `http://localhost:8000` in your browser.

## Environment Variables (`.env`)

| Variable | Description | Default |
|---|---|---|
| `SECRET_KEY` | Signing secret for `HttpOnly` session cookies & CSRF tokens | dev fallback (change in prod) |
| `BASE_URL` | Public base URL used for OAuth redirects and canonical links | `http://localhost:8000` |
| `GOOGLE_CLIENT_ID` | Google OAuth 2.0 Client ID | empty (disables Google button gracefully) |
| `GOOGLE_CLIENT_SECRET` | Google OAuth 2.0 Client Secret | empty |
| `KEYVORA_DATABASE_URL` | SQLAlchemy database URL | `sqlite:///./keyvora.db` |

## Setting up Google Sign-In

1. Go to the [Google Cloud Console](https://console.cloud.google.com/) and create a new project (or select an existing one).
2. Navigate to **APIs & Services → OAuth consent screen**:
   - Choose **External** (or Internal for Workspace), enter an app name (`Keyvora`), support email, and developer contact email.
   - Add the scopes `openid`, `email`, and `profile`.
3. Navigate to **APIs & Services → Credentials → Create Credentials → OAuth client ID**:
   - Select **Web application** as the application type.
   - Under **Authorized redirect URIs**, add:
     - Local development: `http://localhost:8000/auth/google/callback`
     - Production: `https://your-production-domain.com/auth/google/callback`
4. Copy the generated **Client ID** and **Client Secret** into your `.env` file:
   ```env
   GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com
   GOOGLE_CLIENT_SECRET=your-client-secret
   BASE_URL=http://localhost:8000
   SECRET_KEY=replace-with-a-strong-random-secret
   ```
5. Restart the Uvicorn server. The **Continue with Google** button will automatically become active.

## Run Tests

```bash
.venv/bin/python -m pytest -v
```

## Docker Deployment

```bash
docker build -t keyvora .
docker run -p 8000:8000 --env-file .env keyvora
```

## 1v1 Typing Battle & Hosting Notes

- **Single-Worker Requirement**: Active battle rooms (`RoomManager`) and WebSocket connections (`ConnectionManager`) are stored in server memory. Run Uvicorn/Gunicorn with a **single worker** (`--workers 1`) so both players in a room connect to the same process. Scaling horizontally across multiple workers requires adding Redis pub/sub for room state and WebSocket fan-out.
- **WebSocket Proxy / Reverse Proxy**: Your host and reverse proxy must support WebSocket upgrades (`Upgrade` and `Connection` headers) and `wss://` when served over HTTPS. Example Nginx configuration:

```nginx
location /ws/ {
    proxy_pass http://127.0.0.1:8000;
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_read_timeout 86400;
}
```
