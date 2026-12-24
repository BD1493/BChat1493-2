# B-Chat1493 tests

One command runs everything:

```bash
pip install -r requirements.txt        # the app's own dependencies
cd tests && npm install && cd ..       # once: jsdom, used by the browser-simulation tests
python tests/run_all.py                # all suites (≈1 minute) — prints a table and exits non-zero on any failure
python tests/run_all.py s16 creator    # only suites whose file name contains one of these words
```

| Folder | What it is |
|---|---|
| `tests/harness.py` | Builds an isolated app (temporary data folder) with an admin, two adults, a teen, a guest and an anonymous client. Every Python suite starts from it. |
| `tests/py/sNN.py` | Server suites: sign-up/login, assistant, economy & gifts, passes & refunds, media/uploads/review queue, arcade & luck games, news/hub, **s11** engagement, **s13** Games Pack 2, **s14** Scratch packager (needs Node + `tools/packager` installed), **s15** every page renders, **s16** Apps Pack 2. (There is no s05: that suite described the old free radio/Gutenberg behaviour.) |
| `tests/js/*.js` | Pure-logic tests (games, apps, creator tools) and browser-simulation tests (jsdom) that mount the real templates/scripts with mocked network, canvas, camera and audio. |

Notes
- The browser-simulation tests **don't** render real WebGL, play real audio, use a real camera or call real third-party services (YouTube, Archive.org, MyMemory, …). Check those by hand after deploying.
- jsdom is pinned to 31.x because the tests rely on `File.arrayBuffer()` and pointer events.
- Tests that depend on randomness use seeded generators so they can't flake.
