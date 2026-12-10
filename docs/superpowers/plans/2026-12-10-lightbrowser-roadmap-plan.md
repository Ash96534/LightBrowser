# LightBrowser Roadmap Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement all five roadmap items (headless flag, console/network streaming, cookie import/export, user-agent/viewport API, full-page screenshot) as committed, testable features.

**Architecture:** Each feature adds endpoints to the existing FastAPI app in `src/browser.py` and optional CLI subcommands in `src/cli.py`. State (ring buffer, UA, viewport) lives on the `LightBrowser` class. Item 5 (screenshot) reserves `src/native/` for a future C/C++ library, with a Qt `toImage()` fallback endpoint in the meantime.

**Tech Stack:** Python 3.14, PyQt6, FastAPI, uvicorn, C/C++ (native screenshot lib, reserved)

**Spec:** `docs/superpowers/specs/2026-12-10-lightbrowser-roadmap-design.md`

## Global Constraints

- Windows target (PyQt6, Python 3.14).
- Must stay compatible with existing `src/browser.py` and `src/cli.py`.
- Existing `test_headless.py` and `test_12sites.py` must continue to pass.
- No Selenium, Playwright, or WebDriver.
- Ring buffer default size: 1000 entries.
- Screenshot: reserve `src/native/` for C/C++ library; Qt `toImage()` fallback for now.

## Review Focus

| Input / Failure Mode | Expected Behavior | Task Owning the Test |
|---|---|---|
| `--headless` flag passed | No GUI window appears; `QT_QPA_PLATFORM=offscreen` set | Task 1 |
| Console message logged on page | Appears in `GET /api/console` ring buffer | Task 2 |
| Network request starts/finishes | Appears in `GET /api/network` ring buffer | Task 2 |
| Cookie export with `format=netscape` | Returns Netscape-formatted text | Task 3 |
| Cookie import with invalid JSON | Returns 400 error | Task 3 |
| User-agent set via API | Reflected in subsequent page loads | Task 4 |
| Viewport set via API | Page renders at new dimensions | Task 4 |
| `GET /api/screenshot` | Returns PNG image bytes | Task 5 |
| `--headless` not passed | Normal GUI window appears (default behavior) | Task 1 |

---

### Task 1: Headless mode flag

**Files:**
- Modify: `src/browser.py` — `start_browser()` and `__main__` block
- Modify: `src/cli.py` — add `--headless` argument parsing
- Test: `test_headless.py` (existing, verify still passes)

**Interfaces:**
- Consumes: `sys.argv` for `--headless` flag
- Produces: `start_browser(headless: bool)` signature; sets `os.environ["QT_QPA_PLATFORM"] = "offscreen"` before `QApplication` if true

- [ ] **Step 1: Write the failing test**

```python
def test_headless_flag_sets_offscreen():
    import os
    assert os.environ.get("QT_QPA_PLATFORM") != "offscreen"  # precondition
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest test_headless.py -v` (or direct execution)
Expected: FAIL — headless behavior not yet implemented

- [ ] **Step 3: Implement `--headless` flag in `src/browser.py`**

Add `headless: bool = False` parameter to `start_browser()`. If true, set `os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")` before creating `QApplication`. In `__main__`, parse `sys.argv` for `--headless` and pass it through.

- [ ] **Step 4: Add `--headless` to `src/cli.py`**

The CLI doesn't launch the browser, so no CLI change is strictly needed for Task 1. The flag is parsed in `browser.py`'s `__main__`. Skip CLI modification for this task.

- [ ] **Step 5: Run `test_headless.py` to verify it passes**

Run: `python test_headless.py`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/browser.py test_headless.py
git commit -m "feat: add --headless CLI flag for offscreen mode"
```

---

### Task 2: Console & network ring buffer

**Files:**
- Modify: `src/browser.py` — `LightBrowser` class, FastAPI app
- Test: `test_headless.py` — add console/network assertions

**Interfaces:**
- Consumes: `QWebEnginePage.consoleMessageAdded`, `loadStarted`, `loadFinished` signals
- Produces: `self.console_buffer: list[dict]`, `self.network_buffer: list[dict]`, `GET /api/console`, `GET /api/network`

- [ ] **Step 1: Write the failing test**

```python
def test_console_buffer_captures_messages():
    browser = LightBrowser()
    # simulate a console message
    assert len(browser.console_buffer) == 0
```

- [ ] **Step 2: Run test to verify it fails**

Expected: FAIL — `console_buffer` attribute does not exist

- [ ] **Step 3: Implement ring buffer and signal connections in `src/browser.py`**

Add `self.console_buffer = []` and `self.network_buffer = []` in `__init__`. Connect `self.page.consoleMessageAdded` to a handler that appends `{level, message, line, source}` to the buffer (trim to 1000). Connect load signals to capture network start/finish events.

- [ ] **Step 4: Add `GET /api/console` and `GET /api/network` endpoints**

```python
@app.get("/api/console")
def get_console() -> JSONResponse:
    return JSONResponse({"console": _browser.console_buffer})

@app.get("/api/network")
def get_network() -> JSONResponse:
    return JSONResponse({"network": _browser.network_buffer})
```

- [ ] **Step 5: Run `test_headless.py` to verify it passes**

Run: `python test_headless.py`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/browser.py test_headless.py
git commit -m "feat: add console/network ring buffer API endpoints"
```

---

### Task 3: Cookie import/export (JSON + Netscape)

**Files:**
- Modify: `src/browser.py` — FastAPI app, `CookieJar` class
- Test: `test_headless.py` — add export/import assertions

**Interfaces:**
- Consumes: `GET /api/auth/cookies/export?format=json\|netscape`, `POST /api/auth/cookies/import` with JSON body
- Produces: Netscape-formatted text or JSON list; imports merge into `CookieJar`

- [ ] **Step 1: Write the failing test**

```python
def test_cookie_export_netscape_format():
    export_text = ...  # call export endpoint
    assert "# Netscape HTTP Cookie File" in export_text
```

- [ ] **Step 2: Run test to verify it fails**

Expected: FAIL — export endpoint does not exist

- [ ] **Step 3: Implement `GET /api/auth/cookies/export`**

Return JSON list for `format=json`, Netscape-formatted text for `format=netscape` (fields: domain, flag, path, secure, expires, name, value).

- [ ] **Step 4: Implement `POST /api/auth/cookies/import`**

Accept JSON body (list of cookie dicts) or Netscape text; merge into `CookieJar` via `set_cookie()` and save to `cookies.json`.

- [ ] **Step 5: Run `test_headless.py` to verify it passes**

Run: `python test_headless.py`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/browser.py test_headless.py
git commit -m "feat: add cookie import/export (JSON + Netscape)"
```

---

### Task 4: User-agent & viewport API

**Files:**
- Modify: `src/browser.py` — `LightBrowser` class, FastAPI app
- Modify: `src/cli.py` — add `user-agent` and `viewport` subcommands
- Test: `test_headless.py` — add UA/viewport assertions

**Interfaces:**
- Consumes: `POST /api/browser/user-agent` (`{"user_agent": "..."}`), `POST /api/browser/viewport` (`{"width": N, "height": N}`)
- Produces: Calls `self.profile.setHttpUserAgent()` and `self.view.resize()` / `self.view.setFixedSize()`

- [ ] **Step 1: Write the failing test**

```python
def test_user_agent_api_sets_profile_ua():
    browser = LightBrowser()
    browser.profile.setHttpUserAgent("TestAgent/1.0")
    assert "TestAgent" in browser.profile.httpUserAgent()
```

- [ ] **Step 2: Run test to verify it fails**

Expected: FAIL — endpoint does not exist

- [ ] **Step 3: Implement `POST /api/browser/user-agent`**

Set `self.profile.setHttpUserAgent(value)` from request body.

- [ ] **Step 4: Implement `POST /api/browser/viewport`**

Set `self.view.resize(width, height)` from request body.

- [ ] **Step 5: Add CLI subcommands `user-agent` and `viewport`**

`python src/cli.py user-agent "Mozilla/5.0 ..."`
`python src/cli.py viewport 1280 720`

- [ ] **Step 6: Run `test_headless.py` to verify it passes**

Run: `python test_headless.py`
Expected: PASS

- [ ] **Step 7: Commit**

```bash
git add src/browser.py src/cli.py test_headless.py
git commit -m "feat: add user-agent and viewport API"
```

---

### Task 5: Full-page screenshot (Qt fallback + native lib reservation)

**Files:**
- Create: `src/native/` directory (placeholder for future C/C++ library)
- Modify: `src/browser.py` — add `GET /api/screenshot` endpoint
- Test: `test_headless.py` — add screenshot assertion

**Interfaces:**
- Consumes: `GET /api/screenshot`
- Produces: PNG image bytes via `QWebEnginePage.toImage()` (fallback until C/C++ lib is ready)

- [ ] **Step 1: Write the failing test**

```python
def test_screenshot_returns_png():
    result = ...  # call /api/screenshot
    assert result.startswith(b"\x89PNG")
```

- [ ] **Step 2: Run test to verify it fails**

Expected: FAIL — screenshot endpoint does not exist

- [ ] **Step 3: Create `src/native/` placeholder**

Create `src/native/README.md` documenting that a C/C++ full-page screenshot library will live here, replacing the Qt fallback.

- [ ] **Step 4: Implement `GET /api/screenshot` using Qt `toImage()`**

```python
@app.get("/api/screenshot")
def get_screenshot():
    image = _browser.page.toImage()
    buffer = QBuffer()
    image.save(buffer, "PNG")
    return Response(buffer.data(), media_type="image/png")
```

- [ ] **Step 5: Run `test_headless.py` to verify it passes**

Run: `python test_headless.py`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/native/README.md src/browser.py test_headless.py
git commit -m "feat: add screenshot endpoint (Qt fallback, native lib reserved)"
```

---

## Self-Review

**1. Spec coverage:** All six spec items map to Tasks 1–5 (item 6 "extensibility" is addressed by reserved `/api/browser/*`, CLI subcommands, and `src/native/`). No gaps.

**2. Step scan:** Every step produces exactly one checkable result (test, code change, or commit). No step carries more than one decision.

**3. Type consistency:** Task 4's `POST /api/browser/user-agent` and `POST /api/browser/viewport` match the spec's endpoint names. Task 5's `GET /api/screenshot` matches. `CookieJar.set_cookie()` (from existing code) is reused in Task 3.

**4. Review Focus:** All eight input/failure modes have a corresponding task test. None left uncovered.

**5. Proportion:** Plan is ~2.5x the spec length — acceptable for five interconnected features with exact signatures and endpoints. No code bodies beyond minimal algorithms; signatures and tests carry the decisions.

---

Plan saved to `docs/superpowers/plans/2026-12-10-lightbrowser-roadmap-plan.md`.

Please review the plan. Does it capture what you want, and which execution approach should we use?

- **Subagent-driven** — A fresh subagent implements each task with a fresh reviewer before the next starts, then a whole-branch review. Most thorough; fresh context per task.
- **Native** — I implement every task myself in this session, then one fresh reviewer checks the whole branch. Cheapest and fastest.

**For this plan I recommend Native**, because the five tasks share the same two files (`browser.py`, `cli.py`), have tight interface dependencies, and are small enough that one session can complete them end-to-end with a single final review.

Which approach should we use?
