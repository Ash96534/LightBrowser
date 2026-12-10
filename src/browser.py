"""Lightweight browser: PyQt6 WebEngine GUI + FastAPI control API.

Adds:
  * Persistent profile (cookies + disk cache survive restarts) -> login/auth state.
  * Basic/digest auth credential store + authenticationRequired handler.
  * Media capture (img/video/audio/source) + local download cache via requests
    using the browser's own cookies (so authed media downloads work).
  * All page info, cookies, credentials, and media cache exposed over HTTP API.
"""
from __future__ import annotations

import asyncio
import json
import mimetypes
import os
import re
import sys
import threading
import time
from pathlib import Path
from typing import Any

import requests
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, FileResponse, PlainTextResponse, Response
from PyQt6.QtCore import Q_ARG, QBuffer, QIODevice, QMetaObject, QTimer, QUrl, Qt, pyqtSlot
from PyQt6.QtNetwork import QAuthenticator, QNetworkCookie
from PyQt6.QtGui import QImage
from PyQt6.QtWebEngineCore import (
    QWebEngineCookieStore,
    QWebEngineDownloadRequest,
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineSettings,
)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QApplication, QMainWindow


# --------------------------------------------------------------------------- #
# directories (persistent user data)
# --------------------------------------------------------------------------- #
APP_DIR = Path(os.environ.get("LIGHTBROWSER_DATA", Path.home() / ".lightbrowser"))
CACHE_DIR = APP_DIR / "cache"
MEDIA_DIR = APP_DIR / "media"
COOKIES_FILE = APP_DIR / "cookies.json"
CREDENTIALS_FILE = APP_DIR / "credentials.json"
for d in (APP_DIR, CACHE_DIR, MEDIA_DIR):
    d.mkdir(parents=True, exist_ok=True)


# ring buffer size for console / network event capture
RING_BUFFER_MAX_SIZE = 1000


def sanitize_filename(url: str, default: str = "media") -> str:
    name = Path(url.split("?")[0]).name or default
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    if not name or name in ("_", "."):
        name = default
    return name


# --------------------------------------------------------------------------- #
# cookie jar bridge: Qt <-> requests
# --------------------------------------------------------------------------- #
class CookieJar:
    """Python-side mirror of the browser's cookies.

    Qt's QWebEngineCookieStore in this PyQt6 build does not expose a working
    synchronous cookie-enumeration API (``loadAllCookies`` returns None and
    takes no callback), so we keep a dict mirror here that is populated via
    ``/api/auth/cookies`` and kept in sync with Qt's store via ``setCookie``.
    """

    def __init__(self, store: QWebEngineCookieStore):
        self.store = store
        # key -> (domain, path, name, value, secure, httpOnly)
        self._cookies: dict[tuple[str, str, str], dict[str, Any]] = {}

    def _key(self, item: dict[str, Any]) -> tuple[str, str, str]:
        return (
            item.get("domain", ""),
            item.get("path", "/"),
            item.get("name", ""),
        )

    def set_cookie(self, item: dict[str, Any]) -> None:
        key = self._key(item)
        self._cookies[key] = {
            "name": item.get("name", ""),
            "value": item.get("value", ""),
            "domain": item.get("domain", ""),
            "path": item.get("path", "/"),
            "secure": bool(item.get("secure", False)),
            "httpOnly": bool(item.get("httpOnly", False)),
        }
        # push into Qt's persistent store on the GUI thread (QWebEngine
        # cookie-store calls crash WebEngine when made from the FastAPI
        # worker thread once a page has loaded); the Python mirror above is
        # updated synchronously so ``to_dict_list``/export see it at once.
        QTimer.singleShot(0, lambda: self._push_cookie_to_qt(item))

    def _push_cookie_to_qt(self, item: dict[str, Any]) -> None:
        """Push one cookie into Qt's store (runs on the GUI thread)."""
        try:
            cookie = QNetworkCookie()
            cookie.setName(item.get("name", "").encode())
            cookie.setValue(item.get("value", "").encode())
            cookie.setDomain(item.get("domain", ""))
            cookie.setPath(item.get("path", "/"))
            cookie.setSecure(bool(item.get("secure", False)))
            cookie.setHttpOnly(bool(item.get("httpOnly", False)))
            self.store.setCookie(cookie)
        except Exception:  # pragma: no cover - defensive (store may be gone)
            pass

    def load_json(self) -> None:
        if not COOKIES_FILE.exists():
            return
        try:
            data = json.loads(COOKIES_FILE.read_text(encoding="utf-8"))
            for item in data:
                self.set_cookie(item)
        except Exception as exc:  # pragma: no cover - defensive
            print("cookie load failed:", exc)

    def to_requests_jar(self) -> requests.cookies.RequestsCookieJar:
        jar = requests.cookies.RequestsCookieJar()
        for item in self._cookies.values():
            jar.set(
                item["name"],
                item["value"],
                domain=item["domain"],
                path=item["path"],
                secure=item["secure"],
            )
        return jar

    def to_dict_list(self) -> list[dict[str, Any]]:
        return list(self._cookies.values())

    def save_json(self) -> None:
        try:
            COOKIES_FILE.write_text(
                json.dumps(self.to_dict_list(), indent=2), encoding="utf-8"
            )
        except Exception as exc:  # pragma: no cover - defensive
            print("cookie save failed:", exc)


# --------------------------------------------------------------------------- #
# Netscape cookie file helpers
# --------------------------------------------------------------------------- #
NETSCAPE_HEADER = "# Netscape HTTP Cookie File"


def _cookie_to_netscape(item: dict[str, Any]) -> str:
    """Render one cookie dict as a single Netscape cookie-file line.

    Fields (tab-separated): domain, flag, path, secure, expires, name, value.
    ``expires`` is 0 for session cookies (this jar does not track expiry).
    """
    domain = str(item.get("domain", ""))
    flag = "TRUE" if domain.startswith(".") else "FALSE"
    path = str(item.get("path", "/"))
    secure = "TRUE" if bool(item.get("secure", False)) else "FALSE"
    try:
        expires = int(item.get("expires", 0) or 0)
    except (TypeError, ValueError):
        expires = 0
    name = str(item.get("name", ""))
    value = str(item.get("value", ""))
    return "\t".join([domain, flag, path, secure, str(expires), name, value])


def _parse_netscape(text: str) -> list[dict[str, Any]]:
    """Parse Netscape cookie-file text back into a list of cookie dicts."""
    items: list[dict[str, Any]] = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 7:
            continue
        domain, flag, path, secure, expires, name, value = parts[:7]
        items.append(
            {
                "name": name,
                "value": value,
                "domain": domain,
                "path": path,
                "secure": secure.strip().upper() == "TRUE",
                "httpOnly": False,
                "expires": expires,
            }
        )
    return items


# --------------------------------------------------------------------------- #
# browser window
# --------------------------------------------------------------------------- #
BRIDGE_JS = r"""
(function(){
  window.__lightbridge = {
    dump: function(){
      var links = Array.from(document.querySelectorAll('a')).map(function(a){
        return {text: a.innerText.trim(), href: a.href};
      });
      var scripts = Array.from(document.querySelectorAll('script[src]')).map(function(s){
        return s.src;
      });
      var images = Array.from(document.querySelectorAll('img')).map(function(img){
        return {src: img.src, alt: img.alt};
      });
      var videos = Array.from(document.querySelectorAll('video[src]')).map(function(v){
        return {src: v.src, poster: v.poster};
      });
      var audios = Array.from(document.querySelectorAll('audio[src]')).map(function(a){
        return {src: a.src};
      });
      var sources = Array.from(document.querySelectorAll('video source[src], audio source[src]')).map(function(s){
        return {src: s.src, parent: s.parentElement.tagName};
      });
      videos = videos.concat(sources);
      var forms = Array.from(document.querySelectorAll('form')).map(function(f){
        return {action: f.action, method: f.method, id: f.id};
      });
      return {
        title: document.title,
        url: location.href,
        html: document.documentElement.outerHTML,
        text: document.body ? document.body.innerText : '',
        links: links,
        scripts: scripts,
        images: images,
        videos: videos,
        audios: audios,
        forms: forms
      };
    }
  };
})();
"""


class _LightBrowserPage(QWebEnginePage):
    """QWebEnginePage subclass that routes console messages into the
    browser's ring buffer.

    Note: this PyQt6 build exposes the Qt5-style virtual method
    ``javaScriptConsoleMessage(level, message, lineNumber, sourceID)``
    rather than the ``consoleMessageAdded`` signal named in the task
    brief, so we intercept console output by overriding that virtual
    method. The buffer shape (``{level, message, line, source}``) is
    identical either way.
    """

    def __init__(
        self, profile: QWebEngineProfile, parent, browser: "LightBrowser"
    ) -> None:
        super().__init__(profile, parent)
        self._browser = browser

    def javaScriptConsoleMessage(self, level, message, line_number, source_id) -> None:
        self._browser._on_console_message(level, message, line_number, source_id)


class LightBrowser(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("LightBrowser")
        self.resize(1200, 800)

        # ---- persistent profile: cookies + disk cache survive restarts ----
        self.profile = QWebEngineProfile("lightbrowser", self)
        self.profile.setPersistentStoragePath(str(APP_DIR))
        self.profile.setCachePath(str(CACHE_DIR))
        self.profile.setHttpCacheType(
            QWebEngineProfile.HttpCacheType.DiskHttpCache
        )
        self.profile.setPersistentCookiesPolicy(
            QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies
        )
        self.profile.settings().setAttribute(
            QWebEngineSettings.WebAttribute.LocalStorageEnabled, True
        )

        self.cookie_store: QWebEngineCookieStore = self.profile.cookieStore()
        self.jar = CookieJar(self.cookie_store)
        self.jar.load_json()

        # requests session that mirrors the browser's cookies (for media downloads)
        self.session = requests.Session()
        self.session.headers.update(
            {"User-Agent": "LightBrowser/1.0 (+https://local)"}
        )
        self._sync_session_cookies()

        self.view = QWebEngineView(self)
        self.view.setPage(_LightBrowserPage(self.profile, self.view, self))
        self.setCentralWidget(self.view)
        self.page: QWebEnginePage = self.view.page()
        self._screenshot_bytes: bytes | None = None

        # console + network ring buffers (Task 2)
        self.console_buffer: list[dict[str, Any]] = []
        self.network_buffer: list[dict[str, Any]] = []

        self.page.titleChanged.connect(self._on_title)
        self.page.urlChanged.connect(self._on_url)
        self.page.authenticationRequired.connect(self._on_auth_required)
        self.page.loadStarted.connect(self._on_load_started)
        self.profile.downloadRequested.connect(self._on_download_requested)
        self.view.loadFinished.connect(self._on_load_finished)

        self.page_info: dict[str, Any] = {
            "url": "",
            "title": "",
            "html": "",
            "text": "",
            "links": [],
            "scripts": [],
            "images": [],
            "videos": [],
            "audios": [],
            "forms": [],
            "cookies": [],
            "media_cache": [],
            "errors": [],
        }

    # ---- auth / cookies ----
    def _sync_session_cookies(self) -> None:
        self.session.cookies = self.jar.to_requests_jar()

    def _load_credentials(self) -> dict[str, Any]:
        if CREDENTIALS_FILE.exists():
            try:
                return json.loads(CREDENTIALS_FILE.read_text(encoding="utf-8"))
            except Exception:
                return {}
        return {}

    def _save_credentials(self, creds: dict[str, Any]) -> None:
        CREDENTIALS_FILE.write_text(
            json.dumps(creds, indent=2), encoding="utf-8"
        )

    def set_credentials(self, host: str, user: str, password: str) -> None:
        creds = self._load_credentials()
        creds[host] = {"user": user, "pass": password}
        self._save_credentials(creds)

    def _on_auth_required(self, requestUrl: QUrl, authenticator: QAuthenticator) -> None:
        """Handle HTTP Basic/Digest challenges from the page."""
        creds = self._load_credentials()
        host = str(requestUrl.host())
        if host in creds:
            authenticator.setUser(creds[host].get("user", ""))
            authenticator.setPassword(creds[host].get("pass", ""))
        else:
            # no stored creds -> send blank so the server replies 401 cleanly
            authenticator.setUser("")
            authenticator.setPassword("")

    # ---- native downloads (clicking a file link in the page) ----
    def _on_download_requested(self, item: QWebEngineDownloadRequest) -> None:
        item.setDownloadDirectory(str(MEDIA_DIR))
        item.setDownloadFileName(sanitize_filename(item.url().toString()))
        item.accept()

    # ---- page observation ----
    def _on_title(self, title: str) -> None:
        self.page_info["title"] = title

    def _on_url(self, url: QUrl) -> None:
        self.page_info["url"] = url.toString()

    # ---- console / network ring buffer (Task 2) ----
    def _trim_ring_buffer(self, buffer: list[Any]) -> None:
        """Drop oldest entries once the buffer exceeds the max size."""
        if len(buffer) > RING_BUFFER_MAX_SIZE:
            del buffer[: len(buffer) - RING_BUFFER_MAX_SIZE]

    def _on_console_message(self, level, message, line, source_id) -> None:
        # this PyQt6 build exposes the Qt5-style javaScriptConsoleMessage
        # signal: (JavaScriptConsoleMessageLevel, str, int, str)
        level_name = getattr(level, "name", str(level))
        self.console_buffer.append(
            {
                "level": level_name,
                "message": str(message),
                "line": int(line),
                "source": str(source_id),
            }
        )
        self._trim_ring_buffer(self.console_buffer)

    def _on_load_started(self) -> None:
        self._network_event("load_started", None)

    def _network_event(self, event_type: str, status: int | None) -> None:
        self.network_buffer.append(
            {
                "type": event_type,
                "url": self.page.url().toString(),
                "status": status,
                "timestamp": time.time(),
            }
        )
        self._trim_ring_buffer(self.network_buffer)

    def _on_load_finished(self, ok: bool) -> None:
        if not ok:
            self.page_info["errors"].append({"stage": "load", "ok": False})
            self._network_event("load_finished", 0)
            return
        self._network_event("load_finished", 200)
        # inject bridge into live JS context, then dump DOM
        self.page.runJavaScript(BRIDGE_JS, lambda _: self._dump_dom())

    def _dump_dom(self) -> None:
        self.page.runJavaScript("window.__lightbridge.dump()", self._store_dump)

    def _store_dump(self, result: Any) -> None:
        if isinstance(result, dict):
            self.page_info.update(result)
        # keep cookies + session jar fresh after every navigation
        self.page_info["cookies"] = self.jar.to_dict_list()
        self._sync_session_cookies()
        self.jar.save_json()
        # keep a fresh full-page screenshot (Qt fallback) after each load
        self._capture_screenshot()

    # ---- public actions ----
    def navigate(self, url: str) -> None:
        self.page_info = {
            "url": url,
            "title": "",
            "html": "",
            "text": "",
            "links": [],
            "scripts": [],
            "images": [],
            "videos": [],
            "audios": [],
            "forms": [],
            "cookies": [],
            "media_cache": [],
            "errors": [],
        }
        self.view.setUrl(QUrl.fromUserInput(url))

    def evaluate_js(self, script: str) -> Any:
        holder: list[Any] = []
        self.page.runJavaScript(script, lambda r: holder.append(r))
        return holder

    def _capture_screenshot(self) -> None:
        """Capture a full-page screenshot on the GUI thread (Qt fallback).

        QWebEnginePage in this Qt build does not expose ``toImage()``, so we
        grab the view widget and encode the QPixmap as PNG. This runs on the
        GUI thread because WebEngine/widget rendering is thread-affine; the
        /api/screenshot handler serves the cached bytes instead of grabbing
        cross-thread (which would crash or deadlock).
        """
        pixmap = self.view.grab()
        image: QImage = pixmap.toImage()
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(buffer, "PNG")
        self._screenshot_bytes = bytes(buffer.data())

    # ---- user-agent / viewport (Task 4) ----
    # These slots run on the GUI thread. QWebEngineProfile.setHttpUserAgent
    # and QWebEngineView.resize are thread-affine (Chrome_UIThread only), so
    # the FastAPI handlers -- which run on the uvicorn worker thread -- must
    # not call them directly. They are invoked through these slots via a
    # queued connection instead (see the /api/browser/* handlers below).
    @pyqtSlot(str)
    def _api_set_user_agent(self, value: str) -> None:
        self.profile.setHttpUserAgent(value)

    @pyqtSlot(int, int)
    def _api_set_viewport(self, width: int, height: int) -> None:
        self.view.resize(width, height)

    # ---- media cache ----
    def _resolve_url(self, src: str) -> str | None:
        try:
            if src.startswith(("http://", "https://")):
                return src
            base = self.page_info.get("url", "")
            if not base:
                return None
            resolved = QUrl(src, QUrl(base)).toString()
            return resolved if resolved.startswith(("http://", "https://")) else None
        except Exception:
            return None

    def list_media_cache(self) -> list[dict[str, Any]]:
        files: list[dict[str, Any]] = []
        if MEDIA_DIR.exists():
            for p in sorted(MEDIA_DIR.iterdir()):
                if p.is_file():
                    files.append(
                        {
                            "name": p.name,
                            "path": str(p),
                            "bytes": p.stat().st_size,
                            "url": p.name,
                        }
                    )
        self.page_info["media_cache"] = files
        return files

    def download_media(
        self, url: str | None = None, all_page: bool = False
    ) -> list[dict[str, Any]]:
        targets: list[str] = []
        if all_page:
            for kind in ("images", "videos", "audios"):
                for item in self.page_info.get(kind, []):
                    src = item.get("src")
                    if src:
                        targets.append(src)
        elif url:
            targets = [url]

        jar = self.jar.to_requests_jar()
        downloaded: list[dict[str, Any]] = []
        for src in targets:
            abs_url = self._resolve_url(src)
            if not abs_url:
                downloaded.append({"src": src, "error": "could not resolve url"})
                continue
            try:
                resp = self.session.get(
                    abs_url, cookies=jar, timeout=40, stream=True
                )
                resp.raise_for_status()
                fname = sanitize_filename(abs_url)
                dest = MEDIA_DIR / fname
                if dest.exists():
                    stem = Path(fname).stem
                    suffix = Path(fname).suffix
                    dest = MEDIA_DIR / f"{stem}_{int(time.time()*1000)}{suffix}"
                with open(dest, "wb") as f:
                    for chunk in resp.iter_content(8192):
                        if chunk:
                            f.write(chunk)
                downloaded.append(
                    {
                        "src": src,
                        "resolved": abs_url,
                        "saved": str(dest),
                        "bytes": dest.stat().st_size,
                        "content_type": resp.headers.get("Content-Type"),
                    }
                )
            except Exception as exc:  # pragma: no cover - network
                downloaded.append({"src": src, "error": str(exc)})

        self.list_media_cache()
        return downloaded


# --------------------------------------------------------------------------- #
# FastAPI control API
# --------------------------------------------------------------------------- #
app = FastAPI(title="LightBrowser Control API")
_browser: LightBrowser | None = None
_loop: asyncio.AbstractEventLoop | None = None


@app.get("/api/page")
def get_page() -> JSONResponse:
    if _browser is None:
        return JSONResponse({"error": "browser not started"}, status_code=503)
    return JSONResponse(_browser.page_info)


@app.get("/api/screenshot")
def screenshot() -> Response:
    if _browser is None:
        return JSONResponse({"error": "browser not started"}, status_code=503)
    if _browser._screenshot_bytes is None:
        return JSONResponse({"error": "screenshot not available"}, status_code=503)
    return Response(_browser._screenshot_bytes, media_type="image/png")


@app.get("/api/console")
def get_console() -> JSONResponse:
    if _browser is None:
        return JSONResponse({"error": "browser not started"}, status_code=503)
    return JSONResponse({"console": _browser.console_buffer})


@app.get("/api/network")
def get_network() -> JSONResponse:
    if _browser is None:
        return JSONResponse({"error": "browser not started"}, status_code=503)
    return JSONResponse({"network": _browser.network_buffer})


@app.post("/api/navigate")
def navigate(payload: dict[str, str]) -> JSONResponse:
    if _browser is None:
        return JSONResponse({"error": "browser not started"}, status_code=503)
    url = payload.get("url", "")
    _browser.navigate(url)
    return JSONResponse({"status": "navigating", "url": url})


@app.post("/api/eval")
async def eval_js(payload: dict[str, str]) -> JSONResponse:
    if _browser is None:
        return JSONResponse({"error": "browser not started"}, status_code=503)
    script = payload.get("script", "")
    future: asyncio.Future = _loop.create_future()

    def callback(result: Any) -> None:
        if not future.done():
            _loop.call_soon_threadsafe(future.set_result, result)

    _browser.page.runJavaScript(script, callback)
    result = await future
    return JSONResponse({"result": result})


@app.post("/api/browser/user-agent")
def set_user_agent(payload: dict[str, str]) -> JSONResponse:
    if _browser is None:
        return JSONResponse({"error": "browser not started"}, status_code=503)
    user_agent = payload.get("user_agent", "")
    # Marshal onto the GUI thread via a queued connection; fire and forget so
    # the handler never blocks while the GUI thread is waiting on this very
    # HTTP response (the caller is expected to pump the event loop).
    QMetaObject.invokeMethod(
        _browser,
        "_api_set_user_agent",
        Qt.ConnectionType.QueuedConnection,
        Q_ARG(str, user_agent),
    )
    return JSONResponse({"status": "user-agent set", "user_agent": user_agent})


@app.post("/api/browser/viewport")
def set_viewport(payload: dict[str, int]) -> JSONResponse:
    if _browser is None:
        return JSONResponse({"error": "browser not started"}, status_code=503)
    width = int(payload.get("width", 0))
    height = int(payload.get("height", 0))
    QMetaObject.invokeMethod(
        _browser,
        "_api_set_viewport",
        Qt.ConnectionType.QueuedConnection,
        Q_ARG(int, width),
        Q_ARG(int, height),
    )
    return JSONResponse({"status": "viewport set", "width": width, "height": height})


@app.get("/api/auth/cookies")
def auth_cookies() -> JSONResponse:
    if _browser is None:
        return JSONResponse({"error": "browser not started"}, status_code=503)
    return JSONResponse({"cookies": _browser.jar.to_dict_list()})


@app.post("/api/auth/cookies")
def set_cookie(payload: dict[str, Any]) -> JSONResponse:
    if _browser is None:
        return JSONResponse({"error": "browser not started"}, status_code=503)
    _browser.jar.set_cookie(payload)
    _browser.jar.save_json()
    _browser._sync_session_cookies()
    return JSONResponse({"status": "cookie set"})


@app.get("/api/auth/cookies/export")
def export_cookies(format: str = "json") -> JSONResponse:
    if _browser is None:
        return JSONResponse({"error": "browser not started"}, status_code=503)
    cookies = _browser.jar.to_dict_list()
    if format == "netscape":
        lines = [NETSCAPE_HEADER]
        lines.extend(_cookie_to_netscape(c) for c in cookies)
        body = "\n".join(lines) + "\n"
        return PlainTextResponse(body, media_type="text/plain; charset=utf-8")
    # default: JSON list
    data = [
        {
            "name": c.get("name", ""),
            "value": c.get("value", ""),
            "domain": c.get("domain", ""),
            "path": c.get("path", "/"),
            "secure": bool(c.get("secure", False)),
            "httpOnly": bool(c.get("httpOnly", False)),
            "session": bool(c.get("session", True)),
        }
        for c in cookies
    ]
    return JSONResponse(data)


@app.post("/api/auth/cookies/import")
async def import_cookies(request: Request) -> JSONResponse:
    if _browser is None:
        return JSONResponse({"error": "browser not started"}, status_code=503)
    body = await request.body()
    text = body.decode("utf-8").strip()
    if not text:
        return JSONResponse({"error": "empty body"}, status_code=400)
    # Accept either a JSON body (list of cookie dicts, or a JSON-encoded
    # Netscape string) or raw Netscape cookie-file text.
    items: list[dict[str, Any]] = []
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        payload = None
    if isinstance(payload, list):
        items = [dict(item) for item in payload if isinstance(item, dict)]
    elif isinstance(payload, str):
        items = _parse_netscape(payload)
    elif payload is None:
        # not JSON -> treat the raw body as Netscape cookie-file text
        items = _parse_netscape(text)
    else:
        return JSONResponse(
            {"error": "expected a list of cookie dicts or Netscape text"},
            status_code=400,
        )
    for item in items:
        _browser.jar.set_cookie(item)
    _browser.jar.save_json()
    _browser._sync_session_cookies()
    return JSONResponse({"status": "cookies imported", "count": len(items)})


@app.post("/api/auth/credentials")
def set_credentials(payload: dict[str, str]) -> JSONResponse:
    if _browser is None:
        return JSONResponse({"error": "browser not started"}, status_code=503)
    host = payload.get("host", "")
    user = payload.get("user", "")
    password = payload.get("pass", "")
    _browser.set_credentials(host, user, password)
    return JSONResponse({"status": "credentials saved", "host": host})


@app.get("/api/media/cache")
def media_cache() -> JSONResponse:
    if _browser is None:
        return JSONResponse({"error": "browser not started"}, status_code=503)
    return JSONResponse({"media": _browser.list_media_cache()})


@app.post("/api/media/download")
def media_download(payload: dict[str, Any]) -> JSONResponse:
    if _browser is None:
        return JSONResponse({"error": "browser not started"}, status_code=503)
    url = payload.get("url")
    all_page = bool(payload.get("all", False))
    result = _browser.download_media(url=url, all_page=all_page)
    return JSONResponse({"downloaded": result})


@app.get("/api/media/file/{name}")
def media_file(name: str) -> FileResponse:
    path = MEDIA_DIR / name
    if not path.exists():
        return JSONResponse({"error": "not found"}, status_code=404)
    media_type = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
    return FileResponse(path, media_type=media_type, filename=name)


def start_browser(headless: bool = False) -> QApplication:
    global _browser
    if headless:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    qapp = QApplication(sys.argv)
    _browser = LightBrowser()
    _browser.show()
    return qapp


def run_api(host: str = "127.0.0.1", port: int = 8765) -> None:
    global _loop
    _loop = asyncio.new_event_loop()
    asyncio.set_event_loop(_loop)
    config = uvicorn.Config(app, host=host, port=port, log_level="warning")
    server = uvicorn.Server(config)
    _loop.run_until_complete(server.serve())


if __name__ == "__main__":
    headless = "--headless" in sys.argv
    api_thread = threading.Thread(target=run_api, daemon=True)
    api_thread.start()
    qapp = start_browser(headless=headless)
    sys.exit(qapp.exec())
