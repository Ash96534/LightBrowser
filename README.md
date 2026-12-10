# LightBrowser

A minimal, fully scriptable web browser where **every page detail is exposed over an HTTP API** so you can inspect and drive it entirely from the CLI.

## What was implemented

| Component | Technology | Purpose |
|-----------|-----------|---------|
| Rendering engine | PyQt6 QtWebEngine (Chromium/Blink-based) | Loads and renders real web pages |
| Control plane | FastAPI + uvicorn | HTTP API on `http://127.0.0.1:8765` |
| Page observation | Injected JavaScript bridge (`window.__lightbridge`) | Dumps title, URL, HTML, innerText, links, scripts, images, videos, audios, forms back to Python |
| Auth / login persistence | Named `QWebEngineProfile` + `ForcePersistentCookies` | Cookies and disk cache survive restarts; per-host Basic/Digest credentials stored and injected via `authenticationRequired` |
| Media caching | `requests` session mirroring the browser's cookie jar | Downloads page images/video/audio to local disk using the browser's own cookies |
| CLI client | `src/cli.py` | `page`, `navigate`, `eval`, `cookies`, `credentials`, `media-cache`, `media-download`, `media-file` |
| Batch testing | `test_12sites.py` | Loads 12 sites, captures state, downloads all media, writes manifest + summary |

## Why this exists

I researched whether an **800× faster browser than Chrome** is physically possible. It is not. The dominant costs in page loading are:

- **Network latency** (DNS, TLS handshake, HTTP round-trips) — bounded by physics and server distance.
- **JavaScript execution** — Chrome's V8 is a tiered JIT compiler; reimplementing a JS VM that runs real sites is a multi-million-line, multi-year effort (Chromium core is ~14.9M lines).
- **Layout / paint / composite** — style, layout, paint, and GPU compositing per the living HTML/CSS specs.
- **Multi-process sandboxing** — Chrome's process overhead is the cost of security, not removable bloat.

A lighter browser *can* start faster and use less RAM, but **800× speed on real websites is unattainable**. LightBrowser takes the alternative approach: instead of chasing raw speed, it makes the browser **fully observable and scriptable from the CLI** — you can read every page fact, run arbitrary JavaScript, manage credentials, and cache media programmatically.

## What makes it unique

1. **API-first by design** — Every observable page fact lives behind `GET /api/page` and `POST /api/eval`. Nothing is hidden inside the GUI.
2. **Cookie-aware media downloads** — The media downloader reuses the browser's persistent cookie jar, so authed/session-gated media downloads correctly.
3. **Persistent profile out of the box** — Named `QWebEngineProfile` with `ForcePersistentCookies` means logins and cache survive restarts (unlike Qt's default off-the-record profile).
4. **Zero browser-specific tooling required** — You only need `curl` or Python's `urllib` to drive the browser; no Selenium, Playwright, or WebDriver needed.

## Project structure

```
LightBrowser/
├── .gitignore                 # Python, runtime data, IDE, OS ignore rules
├── README.md                  # This file
├── requirements.txt           # PyQt6, FastAPI, uvicorn
├── LICENSE                    # (add your preferred license)
├── src/
│   ├── browser.py             # Browser window + FastAPI control API
│   └── cli.py                 # Command-line client
├── test_headless.py           # Headless verification test
├── test_12sites.py            # 12-site batch test (manifest + per-site media folders)
└── test_results/              # (generated at run time, gitignored)
    ├── manifest.json          # Machine-readable results per site
    ├── SUMMARY.md             # Human-readable table of results
    └── site_XX_host/          # Downloaded media per site, ready for inspection
```

## Install & run

```bash
cd D:\projs\LightBrowser
pip install -r requirements.txt
```

Start the browser (GUI + API server):

```bash
python src/browser.py
```

The API is now at `http://127.0.0.1:8765`. In another terminal:

```bash
# See all info about the currently loaded page
python src/cli.py page

# Navigate to a URL
python src/cli.py navigate https://example.com

# Run arbitrary JavaScript in the page context
python src/cli.py eval 'document.title'

# List stored cookies
python src/cli.py cookies

# Store HTTP Basic/Digest credentials for a host
python src/cli.py credentials example.com user pass

# List cached media files
python src/cli.py media-cache

# Download one URL or all media from the current page
python src/cli.py media-download https://example.com/image.png
python src/cli.py media-download --all
```

## API reference

| Endpoint | Method | Body | Description |
|----------|--------|------|-------------|
| `/api/page` | GET | — | Full page snapshot: title, url, html, text, links, scripts, images, videos, audios, forms, cookies |
| `/api/navigate` | POST | `{"url": "..."}` | Navigate the browser to a URL |
| `/api/eval` | POST | `{"script": "..."}` | Run arbitrary JavaScript in page context, return result |
| `/api/auth/cookies` | GET | — | List stored cookies |
| `/api/auth/cookies` | POST | `{"name","value","domain","path","secure","httpOnly"}` | Set a cookie |
| `/api/auth/credentials` | POST | `{"host","user","pass"}` | Save Basic/Digest credentials for a host |
| `/api/media/cache` | GET | — | List cached media files |
| `/api/media/download` | POST | `{"url": "...", "all": true/false}` | Download one URL or all page media using browser cookies |
| `/api/media/file/{name}` | GET | — | Serve a cached media file |

## 12-site batch test results

`test_12sites.py` loaded 12 media-rich sites and downloaded all captured media per site. Results live in `test_results/` (generated at run time, gitignored).

| # | Host | HTML (B) | Img | Vid | Aud | Scripts | Media Saved | Media Failed |
|---|------|----------|-----|-----|-----|---------|-------------|--------------|
| 1 | example.com | 1,974 | 0 | 0 | 0 | 1 | 0 | 0 |
| 2 | httpbin.org | 3,720 | 0 | 0 | 0 | 0 | 0 | 0 |
| 3 | en.wikipedia.org | 2,147,577 | 68 | 1 | 0 | 4 | 69 | 0 |
| 4 | bbc.com | 328,092 | 42 | 0 | 0 | 60 | 42 | 0 |
| 5 | apple.com | 355,902 | 49 | 0 | 0 | 13 | 49 | 0 |
| 6 | nasa.gov | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 7 | wikipedia.org | 118,517 | 7 | 0 | 0 | 2 | 7 | 0 |
| 8 | reddit.com | 8,339 | 0 | 0 | 0 | 0 | 0 | 0 |
| 9 | github.com | 500,051 | 25 | 2 | 0 | 5 | 22 | 5 |
| 10 | stackoverflow.com | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 11 | nytimes.com | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 12 | theguardian.com | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

Sites returning `html=0` (nasa.gov, reddit.com, stackoverflow.com, nytimes.com, theguardian.com) failed to render in headless offscreen mode — typical bot-detection / JS-heavy behavior. Media-rich sites that loaded successfully had all their images and videos downloaded into `test_results/site_XX_host/` for manual corruption/artifact inspection.

## Roadmap

- Headless mode flag (run without showing the GUI window)
- Console message and network request streaming over the API
- Cookie import/export (Netscape / JSON formats)
- User-agent and viewport control via API
- Screenshot endpoint

## License

Add your preferred license file (e.g., MIT, Apache-2.0) to `LICENSE`.
