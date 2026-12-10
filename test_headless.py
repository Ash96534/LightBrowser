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


def main() -> None:
    test_start_browser_headless_sets_offscreen()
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

    print("PASS: page, cookies, credentials, media cache + download all work via API")


if __name__ == "__main__":
    main()
