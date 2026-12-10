"""Headless functional test for LightBrowser (media + auth)."""
import json
import os
import sys
import threading
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import uvicorn  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))
import browser as bmod  # noqa: E402
from browser import LightBrowser, run_api  # noqa: E402

import requests  # noqa: E402

# keep references so the QApplication / LightBrowser created in tests stay
# alive for the process lifetime (main() reuses QApplication.instance())
_keepalive: list = []


def test_start_browser_headless_sets_offscreen() -> None:
    """start_browser(headless=True) sets QT_QPA_PLATFORM=offscreen before
    QApplication is created; headless=False leaves the variable untouched."""
    from unittest.mock import patch

    os.environ.pop("QT_QPA_PLATFORM", None)

    captured: dict[str, str | None] = {}

    def fake_qapp(argv: list[str]) -> object:
        captured["at_creation"] = os.environ.get("QT_QPA_PLATFORM")
        return object()

    with patch.object(bmod, "QApplication", side_effect=fake_qapp), \
         patch.object(bmod, "LightBrowser") as mock_browser:
        mock_browser.return_value.show = lambda: None
        app = bmod.start_browser(headless=True)

    assert app is not None
    assert os.environ.get("QT_QPA_PLATFORM") == "offscreen"
    assert captured["at_creation"] == "offscreen", (
        "QT_QPA_PLATFORM must be offscreen before QApplication creation"
    )

    # headless=False (default) must not set the variable
    os.environ.pop("QT_QPA_PLATFORM", None)
    with patch.object(bmod, "QApplication", side_effect=fake_qapp), \
         patch.object(bmod, "LightBrowser") as mock_browser:
        mock_browser.return_value.show = lambda: None
        bmod.start_browser()
    assert os.environ.get("QT_QPA_PLATFORM") is None

    bmod._browser = None
    print("PASS: unit test start_browser(headless=...) env handling")


def test_console_network_buffers_start_empty() -> None:
    """LightBrowser exposes console_buffer and network_buffer, both starting
    empty (ring buffer, max 1000 entries)."""
    qapp = QApplication.instance() or QApplication(sys.argv)
    browser = LightBrowser()
    assert hasattr(browser, "console_buffer"), "missing console_buffer attribute"
    assert hasattr(browser, "network_buffer"), "missing network_buffer attribute"
    assert browser.console_buffer == [], "console_buffer must start empty"
    assert browser.network_buffer == [], "network_buffer must start empty"
    print("PASS: console_buffer and network_buffer exist and start empty")
    # keep alive: main() reuses QApplication.instance() after this test
    _keepalive.extend([qapp, browser])


def main() -> None:
    test_start_browser_headless_sets_offscreen()
    test_console_network_buffers_start_empty()
    qapp = QApplication.instance() or QApplication(sys.argv)
    browser = LightBrowser()
    bmod._browser = browser

    t = threading.Thread(
        target=run_api, kwargs={"host": "127.0.0.1", "port": 8766}, daemon=True
    )
    t.start()

    browser.navigate("https://example.com")

    # wait for DOM dump
    deadline = time.time() + 20
    info = {}
    while time.time() < deadline:
        info = bmod._browser.page_info
        if info.get("html"):
            break
        qapp.processEvents()
        time.sleep(0.2)

    assert info.get("html"), "page did not load"
    print("TITLE:", repr(info.get("title")))
    print("URL:", info.get("url"))
    print("HTML len:", len(info.get("html", "")))
    print("IMAGES:", info.get("images"))
    print("VIDEOS:", info.get("videos"))
    print("COOKIES count:", len(info.get("cookies", [])))

    # HTTP /api/page
    r = requests.get("http://127.0.0.1:8766/api/page", timeout=10)
    assert r.status_code == 200, r.status_code
    assert r.json().get("title"), "HTTP page title empty"

    # /api/auth/cookies
    r = requests.get("http://127.0.0.1:8766/api/auth/cookies", timeout=10)
    print("cookies endpoint:", r.status_code, r.json())

    # ---- cookie import/export (Task 3) ----
    # set a cookie, then export in Netscape + JSON formats
    r = requests.post(
        "http://127.0.0.1:8766/api/auth/cookies",
        json={
            "name": "test_cookie",
            "value": "test_value",
            "domain": "example.com",
            "path": "/",
            "secure": False,
            "httpOnly": True,
        },
        timeout=10,
    )
    assert r.status_code == 200, r.status_code

    r = requests.get(
        "http://127.0.0.1:8766/api/auth/cookies/export?format=netscape", timeout=10
    )
    assert r.status_code == 200, r.status_code
    assert r.text.startswith("# Netscape HTTP Cookie File"), r.text
    assert "test_cookie" in r.text and "test_value" in r.text, r.text
    print("netscape export:", r.text.strip())

    r = requests.get(
        "http://127.0.0.1:8766/api/auth/cookies/export?format=json", timeout=10
    )
    assert r.status_code == 200, r.status_code
    cookies = r.json()
    assert isinstance(cookies, list), cookies
    assert any(c.get("name") == "test_cookie" for c in cookies), cookies
    print("json export:", cookies)

    # import a cookie via JSON body (list of cookie dicts)
    r = requests.post(
        "http://127.0.0.1:8766/api/auth/cookies/import",
        json=[
            {
                "name": "imported_cookie",
                "value": "imported_value",
                "domain": "example.com",
                "path": "/",
                "secure": False,
                "httpOnly": False,
            }
        ],
        timeout=10,
    )
    assert r.status_code == 200, r.status_code

    # import Netscape text
    netscape_text = (
        "# Netscape HTTP Cookie File\n"
        "example.com\tFALSE\t/\tFALSE\t0\tnetscape_imported\tnetscape_value\n"
    )
    r = requests.post(
        "http://127.0.0.1:8766/api/auth/cookies/import",
        data=netscape_text,
        headers={"Content-Type": "text/plain"},
        timeout=10,
    )
    assert r.status_code == 200, r.status_code

    # re-export Netscape and confirm both imported cookies are present
    r = requests.get(
        "http://127.0.0.1:8766/api/auth/cookies/export?format=netscape", timeout=10
    )
    assert r.status_code == 200, r.status_code
    assert "imported_cookie" in r.text and "imported_value" in r.text, r.text
    assert "netscape_imported" in r.text and "netscape_value" in r.text, r.text

    print("PASS: cookie import/export (JSON + Netscape)")

    # /api/auth/credentials
    r = requests.post(
        "http://127.0.0.1:8766/api/auth/credentials",
        json={"host": "example.com", "user": "u", "pass": "p"},
        timeout=10,
    )
    print("credentials endpoint:", r.status_code, r.json())

    # /api/media/cache (empty at start)
    r = requests.get("http://127.0.0.1:8766/api/media/cache", timeout=10)
    print("media cache:", r.status_code, r.json())

    # /api/media/download a real image
    r = requests.post(
        "http://127.0.0.1:8766/api/media/download",
        json={"url": "https://httpbin.org/image/png", "all": False},
        timeout=60,
    )
    print("media download:", r.status_code)
    dl = r.json()
    print(json.dumps(dl, indent=2))
    assert dl.get("downloaded"), "no downloaded items"
    item = dl["downloaded"][0]
    assert item.get("saved") and os.path.exists(item["saved"]), "file not saved"
    assert os.path.getsize(item["saved"]) > 0, "empty file"

    # /api/media/cache now non-empty
    r = requests.get("http://127.0.0.1:8766/api/media/cache", timeout=10)
    cache = r.json()
    print("media cache after download:", r.status_code, json.dumps(cache, indent=2))
    assert len(cache["media"]) >= 1, "media cache not populated"

    # /api/console and /api/network ring buffer endpoints
    r = requests.get("http://127.0.0.1:8766/api/console", timeout=10)
    assert r.status_code == 200, r.status_code
    assert isinstance(r.json().get("console"), list), "console payload not a list"
    print("console endpoint:", r.status_code, "entries:", len(r.json()["console"]))

    r = requests.get("http://127.0.0.1:8766/api/network", timeout=10)
    assert r.status_code == 200, r.status_code
    assert isinstance(r.json().get("network"), list), "network payload not a list"
    print("network endpoint:", r.status_code, "entries:", len(r.json()["network"]))

    # ---- user-agent (Task 4) ----
    ua = "Mozilla/5.0 (LightBrowser Task-4 Test)"
    r = requests.post(
        "http://127.0.0.1:8766/api/browser/user-agent",
        json={"user_agent": ua},
        timeout=10,
    )
    assert r.status_code == 200, r.status_code
    # the handler applies the change on the GUI thread via a queued
    # connection; pump the event loop until the profile reflects it
    deadline = time.time() + 5
    while time.time() < deadline and browser.profile.httpUserAgent() != ua:
        qapp.processEvents()
        time.sleep(0.05)
    assert browser.profile.httpUserAgent() == ua, (
        "profile user-agent not applied: " + browser.profile.httpUserAgent()
    )
    print("user-agent set:", browser.profile.httpUserAgent())

    # ---- viewport (Task 4) ----
    r = requests.post(
        "http://127.0.0.1:8766/api/browser/viewport",
        json={"width": 1280, "height": 720},
        timeout=10,
    )
    assert r.status_code == 200, r.status_code
    deadline = time.time() + 5
    while time.time() < deadline and not (
        browser.view.size().width() == 1280
        and browser.view.size().height() == 720
    ):
        qapp.processEvents()
        time.sleep(0.05)
    size = browser.view.size()
    assert size.width() == 1280 and size.height() == 720, (
        "viewport not resized: %dx%d" % (size.width(), size.height())
    )
    print("viewport size:", size.width(), size.height())

    # ---- screenshot (Task 5) ----
    r = requests.get("http://127.0.0.1:8766/api/screenshot", timeout=30)
    assert r.status_code == 200, r.status_code
    assert r.headers.get("content-type", "").startswith("image/png"), (
        r.headers.get("content-type")
    )
    assert r.content.startswith(b"\x89PNG"), "response is not a PNG"
    print("screenshot endpoint:", r.status_code, "bytes:", len(r.content))
    print("PASS: screenshot endpoint returns PNG bytes")

    print("PASS: page, cookies, credentials, media cache + download all work via API")


if __name__ == "__main__":
    main()
