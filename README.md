# B-Chat1493

A real-time community site: chat, video rooms, StreamHub, BC Videos, SoundStation, Reading, Book Store, Creator Studio, DevLab, Games & Arcade, Apps, Gallery, News — all running on an internal, **no-cash-value** currency called **BC Coins**.

Flask + Flask-SocketIO (gevent) · JSON database (encrypted at rest) with optional Upstash / Postgres storage · Backblaze B2 for uploads · Render for hosting.

> **Docs:** `docs/DISCORD_SETUP.md` (beginner guide to creating the Discord server) · `docs/VIDEO_SCRIPT.md` (promo video script).

---
## 1. Quick start (local)
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                    # fill in what you have; everything is optional except the secrets below
python app.py                                           # http://localhost:5000
```
Minimum to run: `FLASK_SECRET_KEY` (any long random string) and `ADMIN_SIGNUP_KEY` (the secret code that turns a signup into the admin account). Features whose keys are missing hide themselves or tell the user clearly why they're off.

## 2. Deploy on Render
1. Push the repo to GitHub. In Render: **New → Web Service** → pick the repo. Start command (already in `Procfile`/`render.yaml`): `gunicorn --worker-class geventwebsocket.gunicorn.workers.GeventWebSocketWorker -w 1 app:app`
2. **Environment → add `PYTHON_VERSION = 3.11.9`** (only Blueprint deploys read `render.yaml` automatically).
3. Put secrets in **Environment → Secret Files → `.env`** (or as normal env vars). Priority: real env vars › Render secret file `/etc/secrets/.env` › git-ignored `config.py` › `.env`. **Never commit secrets.**
4. Keep `-w 1` (one worker): rooms, calls and sessions live in memory.

## 3. Environment variables
| Variable | What for | Needed? |
|---|---|---|
| `FLASK_SECRET_KEY`, `ADMIN_SIGNUP_KEY` | sessions; admin signup code | **yes** |
| `STORAGE_BACKEND` = `file` \| `upstash` \| `postgres` (+ `UPSTASH_*` / `DATABASE_URL`) | where the database lives. On Render's free tier files are wiped on deploy → use Upstash/Postgres | recommended |
| `BREVO_API_KEY`, `BREVO_SENDER_EMAIL`, `BREVO_SMS_SENDER` | email + SMS verification (SMS needs Brevo credits & an approved sender) | optional |
| `B2_KEY_ID`, `B2_APPLICATION_KEY`, `B2_BUCKET_NAME`, `B2_ENDPOINT_URL` | **face-photo** bucket (admin-only view) | optional |
| `B2_UPLOADS_KEY_ID`, `B2_UPLOADS_APPLICATION_KEY`, `B2_UPLOADS_BUCKET_NAME`, `B2_UPLOADS_ENDPOINT_URL` | **uploads** bucket (books, tracks, gallery, game files) — a *separate* key/bucket. Keep the bucket **private** | needed for uploads |
| `YOUTUBE_API_KEY` | BC Videos search/trending/Shorts (+ music search). Free quota 10,000 units/day; a search costs 100 | for BC Videos |
| `JAMENDO_CLIENT_ID` | Jamendo music (free API is non-commercial) | optional |
| `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_CLAIMS_EMAIL` | push notifications (`python scripts/generate_vapid_keys.py`) | optional |
| `VERIPHONE_API_KEY` | pre-filter fake phone numbers | optional |
| `ANTHROPIC_API_KEY` / `AI_API_KEY` (+`AI_BASE_URL`, `AI_MODEL`) | **optional**: hand the assistant's Q&A to a real model. Not needed — the built-in assistant works without any key | optional |
Ads need **no env var** — enter your AdSense publisher id + slot id in *Admin → Hub & Passes → StreamHub*.

## 4. The economy (all prices are editable in Admin)
**BC Coins** are internal rewards. They **cannot be bought with or cashed out for real money**, and nothing on the site accepts real money. (If you ever sell coins for cash, get legal advice first — it changes the rules for TV, movies, downloads and the luck games.)
- **Earn:** tasks, daily login streak (day 7 pays most), surveys, trivia/arcade/app rewards (all with daily caps), selling books, gifts from friends.
- **Spend:** passes, in-game items, app unlocks, gifts, Book Store, collab sessions, BC OS.
- **Transactions tab** (Dashboard) shows every coin in/out and why. **Leaderboards:** richest users + per-game high scores (users can hide themselves).
- **Gifts:** same age tier (or family-linked), accounts ≥24h old, per-gift/daily limits, optional fee; admin can reverse abuse.

### Passes (default prices, 30 days unless noted)
| Pass | Unlocks |
|---|---|
| BC TV Pass 150 · BC Movies Pass 150 | live TV · Internet Archive films |
| **BC-Entertainment Pass** 250 (with ads) | TV + Movies |
| **BC-Entertainment Pass PREMIUM** 400 | TV + Movies, **no site ads**, film downloads |
| No-Ads add-on 100 · Downloads add-on 100 | hides *our* ad slots · downloads of public-domain films |
| BC Reader Pass 100 · Reader + Downloads 200 | Gutenberg/Open Library reading · EPUB downloads |
| BC Radio Pass 100 · SoundStation Premium 180 | radio/Audius/Jamendo/community tracks · + neon visualizer |
| Host Pass 80 | host Listen/Read-together sessions (guests join free) |
| **BC OS Experience** 1000 (lifetime) | the desktop/terminal experience |
**Refunds:** the *first* purchase of a pass can be refunded by the buyer on the same day (24 h) from the Dashboard or the **“Not working?”** button in StreamHub. Buying it again later is not refundable. 3 automatic refunds per user per 30 days; after that (or if it's still broken) the user contacts the admin, who can refund/fix manually (*Admin → Hub & Passes → Passes & refunds*). BC OS is non-refundable.

## 5. What's on the site
- **BC StreamHub** — live TV from public GitHub m3u playlists (**iptv-org** and **Free-TV/IPTV**, plus any GitHub-hosted playlist you add), played with **Video.js**; free & public-domain films from the **Internet Archive** (search, licence shown, optional downloads); YouTube's official free-movie channels (play in YouTube's player with YouTube's ads); ad slots (AdSense). *We only link to third-party streams — nothing is hosted or proxied.* Streams that aren't https or don't allow browsers simply won't play; users can report a channel (5 reports hide it automatically; admin can block/unblock).
- **BC Videos** (`/videos`) — our own YouTube-style site: trending, search and a Shorts feed via the **YouTube Data API**, videos/Shorts play in YouTube's **official embedded player** (privacy-enhanced domain; **YouTube's ads still appear and cannot be removed**). **Comments, likes and dislikes live only on BC Videos** — nothing is sent to YouTube. Saved list. Quota-aware (cached, per-user limits, daily cap you set).
- **BC SoundStation** — radio-browser.info stations (incl. Icecast/Shoutcast streams) + paste any https stream, Audius, Jamendo, YouTube links, your own files (never uploaded), admin Library, **community tracks** (admin-approved), favorites/playlists/shuffle/repeat, **neon visualizer** (real analysis for your own files and community tracks; decorative for third-party streams that block analysis), listen-together.
- **BC Reading & Studying** — Project Gutenberg (Gutendex), Open Library (read public-domain scans on the Internet Archive), **ePUB.js** reader, text reader with bookmarks/read-aloud, **community Book Store** (PDF/EPUB; sellers set the price; **10%** system cut, editable; buyers can read/download; every listing is approved first; reports/takedowns), and the study apps.
- **BC Creator Studio** — voice/webcam/screen recorder (saved only to the user's computer; 3-min free clips), Tone.js **Beat Studio** with WAV export, collab sessions. **BC DevLab** — Monaco editor + live preview, Pro themes/snippets/console, collab sessions (host pays 10 coins, guests free).
- **Games & Arcade** — Tic-Tac-Toe/Connect Four (online via room code), Snake, Checkers, Snakes & Ladders, 2048, Minesweeper, Memory, Hangman, Word Guess, Pong, Tetris, premium Road Rush/Duel/Video Poker; **arcade** Neon Flap, Dino Dash, Brick Breaker, Tower Stack, Neon Dash, Jetpack Escape, Block Blast (entry fee, in-game items, leaderboards, particles/shake/sound); Plinko, Wheel of Fortune, Higher/Lower and coin Word Guess (**decided on the server**, bet limits and a **daily loss cap**, half for teens, “for fun — no cash value” everywhere). Community/admin HTML games run in a locked sandbox.
- **Games Pack 2** — **Helix Smash** and **Neon Parkour** (real 3D with Three.js; need WebGL — the entry fee is *not* charged if your browser can't do 3D), **Ragdoll Hoops** (25-coin match vs a hard bot, a good win pays back double), **Fruit Merge** (own circle-physics engine, shake/delete items), a **Balatro-style Poker Roguelike** (8 rounds, joker shop), **Horde Survivors** (permanent upgrades you buy with coins), **Rocket Hook Climber** and **Cyber Ninja Rope** (rope-swing physics), **Retro Drift Racer** (cars and an icy track you can unlock) and **Connections** (word-grouping puzzle; the answers live on the server; daily puzzle free). All run through the same entry-fee / server-checked-score / leaderboard system as the rest of the arcade.
- **Creator Studio 2** (`/creator`) — a browser **Video Editor** (trim, join, titles; ffmpeg.wasm runs on the visitor's own computer, nothing is uploaded; Pro adds 1080p, music mixing, colour filters and fading titles), a hand-drawn-style infinite **Whiteboard** (shapes, arrows, sticky notes, zoom/pan, collaborative; Pro adds ×3 PNG, SVG and a laser pointer), a **Poster Maker** (thumbnails, banners, posters; Pro adds premium fonts, neon glow, transparent PNG) and **3D Blocks** (build in 3D, export OBJ/PNG; Pro adds a 32³ grid and glass/metal). **DevLab → Scratch → HTML** packages a Scratch 3 `.sb3` into one offline HTML file with the official TurboWarp packager (see the setup note at the bottom). Pro prices are editable in Admin: Video 75, Whiteboard 20, Poster 30, 3D Blocks 40, Scratch Turbo & Widescreen 35, Scratch Exporter 50.
- **Apps Pack 2** (27 more tools, with a search box on the Apps page) — *utilities:* Image Compressor, PDF merge/extract, Graphing Calculator (own safe parser, no `eval`), JSON/CSV tools, Password maker, Translator (MyMemory), Text Diff, Unit converter, Colour Lab with WCAG contrast, Text tools, Markdown preview, Regex tester, Encoders/SHA hashes, Clocks + stopwatch + timer, Split-the-Bill (exact to the cent); *creative:* Soundboard (synthesised sounds), Meme Maker, Photo Booth, Tier List, Solar System, Gamepad Tester, Typing Test (earns up to 3 coins, 3×/day), Dice/Coin/Wheel; *social/economy:* **Room Decorator** (saved on your account; friends of the same age group can visit; furniture packs unlock with coins), **Message in a Bottle** (anonymous, every bottle approved by an admin first, only delivered within the same age group), **Gacha** (collectible creatures; odds published; daily loss limit shared with the arcade) and a pretend **Stock Market** (made-up companies, fees each way, daily loss limit). Prices and limits are editable in Admin → Hub & Passes → Apps Pack 2 settings.
- **Apps** — study timer + ambient mixer, gamified to-do, pixel art, beat maker, QR maker (free = logo watermark), trivia (server-checked), flashcards, notes, speed reader, TTS, dictionary + Wikipedia, weather, currency, earthquakes, ISS + the originals.
- **BC OS** (`/os`) — windows, taskbar, start menu and a **terminal** (`help`, `open music`, `theme linux`, `coins`, …) in a Windows- or Linux-style skin; any page opens in a window.
- **News** (home page + popup) — news, updates, auto price-change notes, **surveys** (admin creates; users can *request* one for a fee + reason), **forms**, and **banner applications** (users apply to feature a book/work; admin approves or rejects).
- **Gallery** — share art (admin-approved, stored in the uploads bucket).
- **Quests, Avatar & Pet** (`/engage`) — **daily quests** (3 a day, small coin rewards) with a **Daily Chest** (coins, or sometimes a free 24-hour TV + Movies pass); **21 trophies** (explore every hub, record a clip, export a beat, hold #1 on a leaderboard, 7-day login streak, …) with one-time coin rewards; **6 purchasable site themes** (Cyberpunk Neon, Retro Windows 95, Cozy Lo-Fi, Matrix Terminal, Sunset Synthwave, Arctic Aurora); an **Avatar & Banner Studio** (free basics, paid extras up to 500 coins such as the golden crown, laser eyes and animated backgrounds; avatars show on leaderboards and the dashboard); a **virtual pet** (4 species, food, play, sleep, hats, a 7-happy-days-in-a-row Pet Master badge, and an optional pet that walks along the bottom of the screen). Prices/rewards are editable in *Admin → Hub & Passes → Engagement prices*. Users can also **submit their own single-file HTML games** (≤300 KB) — they wait in the review queue and run sandboxed.
- **Assistant** (🤖, no API key) — answers from a Q&A knowledge base you teach it (*Admin → Library & AI*); unanswered questions are saved for you.

## 6. Admin guide — where things are
`/admin` → **Hub & Passes**: review queue (approve/reject uploads — gallery, tracks, books, community games) · pass prices/refunds · news · surveys/forms/banners · TV sources, ads, free-YouTube-films · BC Videos quota/topics/blocks/reported comments · Book Store reports · **arcade & app prices, reward amounts, loss/earn limits** · **engagement prices (themes, avatar items, pets, trophy rewards)**. Other tabs: Library & AI (songs, books, game files, assistant), Economy (gift limits, store cut), users, bans, security log, etc.

## 7. Uploads & moderation
Every community upload (gallery, tracks, books, games) is **pending until you approve it**; rejected files are deleted from B2. Uploaders must confirm they own the rights. File types are checked by their real content (not the file name), sizes are capped, and files are served only through the server (never public). **Copyright:** keep an email for takedown requests (the footer/About show bdmovies1493@gmail.com); act on Book Store *Reports* quickly.

## 8. Safety
13+ only. Adults and teens can't DM/call/mail/gift/collab with each other (except a parent-created family link). Guests have limited features. IPs are logged for security; probing for secret files bans the IP. Teens get lower luck-game limits.

## 9. Honest limits / what is *not* included
- **No yt-dlp / YouTube downloading, no “ad-free YouTube”**: it violates YouTube's terms, and the privacy-enhanced embed does not remove ads. Downloads exist only for public-domain Internet Archive films and Gutenberg EPUBs.
- **YouTube access is free** (no pass): charging for access to YouTube content/API features may breach YouTube's API terms — check their current Developer Policies before ever charging.
- **No Free Music Archive** (its API was discontinued) and no Shoutcast directory (needs a developer key) — radio-browser already lists Icecast/Shoutcast streams and any stream URL can be pasted.
- **Live TV legality is your call:** playlists are community-maintained links to third-party streams; some may be geo-restricted or unlicensed. Remove channels you aren't comfortable with (report/block tools exist). Passes are priced in no-cash-value coins.
- **Browser games can't be 100% cheat-proof.** Scores are sanity-checked, rewards capped, and you can delete scores.
- **Still to build:** Chess and Ludo, and OS-level call ringing when the mobile app is fully closed.

## 10. Desktop & mobile apps
Electron (Windows/macOS/Linux) and Capacitor (Android/iOS) wrappers are built by the GitHub Actions in `.github/workflows` and published to Releases (`bchat1493-windows-setup.exe`, `-mac.dmg`, `-linux.deb`, `-android.apk`, `-ios.ipa`, `-windows.msix`). Builds are unsigned/debug-signed, so OSes will warn. Set the repo variable `BCHAT_SITE_URL`.

## 11. To-do before you launch
- [ ] Replace the Discord invite in `templates/_base.html` and the Trustpilot link in `templates/index.html`.
- [ ] Fill secrets (Brevo, B2 ×2, YouTube, VAPID) and set `PYTHON_VERSION=3.11.9` on Render.
- [ ] Add your AdSense ids (or leave ads off), add a few free YouTube films, TV sources, and teach the assistant.
- [ ] Read the pass prices and arcade rewards once and adjust to taste.


## Scratch packager setup (DevLab → Scratch → HTML)
The packager is the official [TurboWarp packager](https://github.com/TurboWarp/packager) (MPL-2.0) run by a small Node script on the server (`tools/packager`). On Render the build command runs `npm ci` there; if Node isn't available the build still succeeds and DevLab simply shows "the packager isn't installed yet". To enable it locally run `cd tools/packager && npm ci`. Projects are unpacked and checked (size, file count, path traversal, zip-bomb limit), packaged in a temporary folder and never stored; each user can package 8 projects an hour. Leave the licence notices inside the generated HTML intact, and only package projects people made or may share.

### Things worth knowing about the Creator tools
- The video editor downloads ffmpeg.wasm (~25 MB) from unpkg the first time it exports, and 3D Blocks / the 3D games download Three.js from cdnjs. Both need those CDNs to be reachable.
- Large videos are limited by the visitor's browser memory (the editor warns above ~200 MB).


## Admin control centre (new)
- **🚀 Rollout Center** (Admin → Rollout): every hub, game, tool and feature has a state — **Off** · **Admin preview** · **Beta** (usernames and/or a percentage) · **Live** — plus an audience (everyone / adults / teens) and an optional **go-live time**. Features that aren't live disappear from the menus, the home page, the sitemap, the About page and their own URLs/APIs, and reappear by themselves when they go live (a News post is optional). **Take back** hides a feature but people keep what they bought; **Retire** removes it for good and refunds everyone automatically (what they actually paid). **New installs start with everything Off** — you switch things on. To keep an existing site fully open while you migrate, set `ROLLOUT_DEFAULT=live` on the server (remove it when you're ready to manage rollout by hand).
- **🛡 Security Center** (Admin → Security Center): request-rate limiting per IP, automatic escalating bans for attack-style URLs and scanner tools (text people type or upload — code, HTML games, SQL homework — is logged but never causes a ban), per-account login lockouts, an IP allow-list, **lockdown mode** (pause sign-ups/uploads, or read-only), **log everyone out**, optional **authenticator-app two-factor for admins** with backup codes, a configuration **check-up**, top offenders, active bans and a full **admin audit trail**. IP bans now cover the whole site (the ban page used to redirect to itself).
- **💰 Price desk** (Admin → Prices): every price and fee is tracked; any change made anywhere in the admin is recorded and announced in the News (📉 drops, 📈 rises, 🆕 new shop items; quick repeat edits are merged; a *silent mode* skips the announcement). **Price protection** (refund the difference if something gets cheaper within N days of buying it) is built but starts in *Admin preview*, where it only logs what it would refund.
- **Adults can always sign up**: if SMS isn't configured, a text can't be sent, or the code never arrives (after two tries), adults can continue without phone verification (admin switch: Feature Flags → `phone_fallback`).


## Running the tests
`python tests/run_all.py` runs all 34 suites (about 1,050 checks): server logic with a temporary database, plus browser-simulation tests for every page's scripts. See `tests/README.md`. A GitHub Actions workflow (`.github/workflows/tests.yml`) runs them on every push.
