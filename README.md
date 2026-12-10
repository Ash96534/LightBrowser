# LightBrowser

A minimal, fully scriptable browser. Every page fact is exposed over an HTTP API so you can inspect the DOM, links, scripts, images, forms, title, URL, and HTML from the CLI.

## Why "800x faster than Chrome" is not possible

This was researched before any code was written. The short answer: **speed is not the knob that matters here.**

### What actually limits browser speed

Modern browsers spend most of their time on work a lightweight clone cannot skip:

1. **Network latency.** DNS resolution, TCP/TLS handshake, and HTTP request/response are bound by the network stack and round-trip time to the server. No browser engine can make a distant server respond faster. Chrome uses speculative DNS prefetch, preconnect, HTTP/2, QUIC, and a dedicated network service process — all of which *reduce* perceived latency but cannot eliminate physics.

2. **HTML/CSS parsing.** HTML must be tokenized and tree-built incrementally per the living HTML spec; CSS must be parsed and cascaded. This is CPU-bound but a small fraction of total page load on most sites.

3. **JavaScript execution.** The modern web runs on JS. Chrome's V8 engine is a highly optimizing JIT compiler with tiered compilation (Ignition interpreter + TurboFan optimizing compiler). Reimplementing a JS VM that runs real-world sites at comparable speed is a multi-year, multi-million-line effort. Ladybird, a from-scratch engine, is ~314k lines and still not feature-complete; Chromium is ~14.9M lines of core engine (~35M full repo).

4. **Layout / paint / composite.** Calculating geometry for every element, handling floats, flexbox, grid, text shaping, painting layers, and GPU compositing is expensive and spec-heavy. A single geometry change can trigger a full reflow. Chrome's renderer main thread handles style, layout, and paint while JS runs on the same thread.

5. **Multi-process architecture.** Chrome runs separate renderer, GPU, network, and utility processes per tab/site for sandboxing and stability. That process overhead is the cost of security, not a bug you can delete to get 800x speed.

### The numbers

| Engine | Core lines of code | Status |
|--------|-------------------|--------|
| Blink (Chromium) | ~14.9M | shipping |
| Gecko (Firefox) | ~5.4M | shipping |
| WebKit | ~4.6M | shipping |
| Ladybird (from scratch) | ~314k | in development |

A new engine from scratch is measured in hundreds of thousands of lines and still takes years to reach basic compatibility. Even Cursor's agent experiment produced 3M+ lines and "kind of works."

### What "lightweight" actually buys you

You *can* build a browser that:
- starts faster (less baseline memory, fewer background processes)
- uses less RAM (no multi-process sandboxing, no extension ecosystem)
- loads simple pages quickly (no preconnect speculation, no service workers)

But you cannot make it 800x faster than Chrome on real websites, because the dominant costs (network round-trips, JS execution, layout) are fundamentally similar across engines. A lighter browser is nicer for RAM and startup, not an order-of-magnitude speed miracle.

## What this project does instead

- **PyQt6 WebEngine** GUI window (renders real web pages via Qt/WebEngine).
- **FastAPI** control API on `http://127.0.0.1:8765`.
- **JS bridge** injected into every page that dumps title, URL, HTML, innerText, links, scripts, images, videos, audios, and forms back to Python.
- **Persistent profile** — cookies + disk cache live under `~/.lightbrowser` (or `$LIGHTBROWSER_DATA`), so login/session state survives restarts.
- **Auth handling** — HTTP Basic/Digest credentials stored per-host and supplied via `QWebEnginePage.authenticationRequired`; cookies settable via API and mirrored into the browser profile.
- **Media caching** — images/video/audio captured from the DOM are downloaded to `~/.lightbrowser/media` using the browser's own cookies (so authed media downloads work); the cache is listable and files are servable over the API.
- **CLI client** (`src/cli.py`) to query page info, navigate, run JS, manage cookies/credentials, and download/list cached media from the terminal.

## Files

- `src/browser.py` — browser window + FastAPI API
- `src/cli.py` — command-line client
- `test_headless.py` — headless verification test
- `requirements.txt` — Python dependencies

## Install & run

```bash
cd D:\projs\lightbrowser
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

API endpoints:
- `GET /api/page` — full page snapshot (title, url, html, text, links, scripts, images, videos, audios, forms)
- `POST /api/navigate` — `{"url": "..."}`
- `POST /api/eval` — `{"script": "..."}` returns the JS result
- `GET /api/auth/cookies` — stored cookies
- `POST /api/auth/cookies` — `{"name","value","domain","path","secure","httpOnly"}`
- `POST /api/auth/credentials` — `{"host","user","pass"}` (Basic/Digest auth)
- `GET /api/media/cache` — list cached media files
- `POST /api/media/download` — `{"url": "...", "all": true/false}`
- `GET /api/media/file/{name}` — fetch a cached media file

## Open to API connections

Everything observable about the page is exposed via `/api/page` and `/api/eval`. The JS bridge runs `window.__lightbridge.dump()` on every load, capturing the full DOM tree as HTML plus structured lists of links, scripts, images, videos, audios, and forms. Arbitrary JavaScript can be injected and its return value read back, so no page detail is hidden from the CLI.
