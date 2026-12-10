# LightBrowser Roadmap Design Document

**Date:** 2026-12-10  
**Status:** Approved  
**Repo:** D:\projs\LightBrowser

## Intent & Why

LightBrowser is a scriptable, API-first browser where every page detail is exposed over an HTTP API. The roadmap adds observability (console/network streaming), persistence portability (cookie import/export), environment control (headless, user-agent, viewport), and page capture (full-page screenshot) so it can be driven entirely from CLI/CI without a GUI.

## Goals

1. `--headless` CLI flag runs Qt offscreen with no window.
2. Console messages and network events are captured in a ring buffer and exposed via `GET /api/console` and `GET /api/network`.
3. Cookies can be exported/imported in JSON and Netscape formats via API.
4. User-agent and viewport are settable via API at the profile/view level.
5. Full-page screenshot captured via a custom native function (C/C++), not just viewport.
6. Future API endpoints and CLI points are left as open extension points.

## Non-Goals

- Real-time WebSocket/SSE streaming (polling endpoints only).
- Full-page screenshot via pure Python/Qt scrolling stitch (using native C/C++ as requested).
- A separate public library repo yet — that happens *after* local testing is complete.

## Anti-Goals

- Blocking the GUI thread during screenshot capture.
- Requiring Selenium, Playwright, or WebDriver.
- Publishing anything to GitHub until local tests pass.

## Constraints

- Must run on Windows (PyQt6, Python 3.14).
- Must stay compatible with existing `src/browser.py` and `src/cli.py`.
- Existing 12-site test and headless test must continue to pass.

## Decisions & Reasons

| # | Feature | Decision | Reason |
|---|---------|----------|--------|
| 1 | Headless mode | `--headless` CLI flag → `QT_QPA_PLATFORM=offscreen` before `QApplication` | Discoverable UX, no env var needed, one-line change |
| 2 | Console/network | In-memory ring buffer (last N entries) + `GET /api/console`, `GET /api/network` | Low complexity, works with existing FastAPI, no second protocol |
| 3 | Cookie import/export | `GET /api/auth/cookies/export?format=json\|netscape` + `POST /api/auth/cookies/import` | Netscape is the curl/browser standard; JSON matches current internal format |
| 4 | User-agent + viewport | `POST /api/browser/user-agent`, `POST /api/browser/viewport` applied to `QWebEngineProfile` / `QWebEngineView` | Profile-level UA persists; viewport resize controls rendering dimensions |
| 5 | Screenshot | Custom C/C++ function for full-page capture, exposed via `GET /api/screenshot` | Per request — native lib for full-page, not just viewport |
| 6 | Extensibility | Reserve `/api/browser/*` and CLI subcommands as open extension points | Leaves room for future features without breaking changes |

## Build Order

1. Headless flag (item 1)
2. Console/network streaming ring buffer (item 2)
3. Cookie import/export (item 3)
4. User-agent + viewport (item 4)
5. Full-page screenshot via native C/C++ (item 5)

## What's Left to the Builder

- Exact ring buffer size (default 1000, configurable).
- Netscape export field ordering (domain, flag, path, secure, expires, name, value).
- Viewport default dimensions.
- C/C++ screenshot library build steps on Windows.
- Whether future CLI subcommands go in `src/cli.py` or a new module.

## Open Extension Points (for future features)

- `GET/POST /api/browser/*` — reserved for browser-level controls.
- CLI subcommands under `src/cli.py` — reserved for new commands.
- `src/native/` — reserved for future C/C++ helper libraries.
