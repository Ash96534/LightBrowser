"""CLI client for LightBrowser control API.
Usage:
  python src/cli.py page
  python src/cli.py navigate https://example.com
  python src/cli.py eval 'document.title'
  python src/cli.py cookies
  python src/cli.py credentials example.com user pass
  python src/cli.py user-agent "Mozilla/5.0 ..."
  python src/cli.py viewport 1280 720
  python src/cli.py media-cache
  python src/cli.py media-download [url] [--all]
  python src/cli.py media-file <name>
"""
from __future__ import annotations

import json
import sys
from urllib import request, error

BASE = "http://127.0.0.1:8765"


def _get(path: str) -> object:
    with request.urlopen(BASE + path, timeout=10) as r:
        return json.loads(r.read().decode())


def _post(path: str, data: dict) -> object:
    body = json.dumps(data).encode()
    req = request.Request(
        BASE + path, data=body, headers={"Content-Type": "application/json"}
    )
    with request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode())


def cmd_page() -> None:
    print(json.dumps(_get("/api/page"), indent=2, ensure_ascii=False))


def cmd_navigate(url: str) -> None:
    print(json.dumps(_post("/api/navigate", {"url": url}), indent=2))


def cmd_eval(script: str) -> None:
    print(json.dumps(_post("/api/eval", {"script": script}), indent=2, ensure_ascii=False))


def cmd_cookies() -> None:
    print(json.dumps(_get("/api/auth/cookies"), indent=2, ensure_ascii=False))


def cmd_user_agent(user_agent: str) -> None:
    print(json.dumps(_post("/api/browser/user-agent", {"user_agent": user_agent}), indent=2))


def cmd_viewport(args: list[str]) -> None:
    if len(args) < 2:
        print("Usage: python src/cli.py viewport <width> <height>")
        sys.exit(2)
    width, height = int(args[0]), int(args[1])
    print(json.dumps(
        _post("/api/browser/viewport", {"width": width, "height": height}),
        indent=2,
    ))


def cmd_credentials(args: list[str]) -> None:
    if len(args) < 3:
        print("Usage: python src/cli.py credentials <host> <user> <pass>")
        sys.exit(2)
    host, user, password = args[0], args[1], args[2]
    print(json.dumps(_post("/api/auth/credentials", {"host": host, "user": user, "pass": password}), indent=2))


def cmd_media_cache() -> None:
    print(json.dumps(_get("/api/media/cache"), indent=2, ensure_ascii=False))


def cmd_media_download(args: list[str]) -> None:
    all_page = False
    url = None
    if "--all" in args:
        all_page = True
        args = [a for a in args if a != "--all"]
    if args:
        url = args[0]
    print(json.dumps(_post("/api/media/download", {"url": url, "all": all_page}), indent=2, ensure_ascii=False))


def cmd_media_file(name: str) -> None:
    # just report where it lives; actual fetch is via GET /api/media/file/{name}
    print(json.dumps({"path": str(__import__("pathlib").Path.home() / ".lightbrowser" / "media" / name)}, indent=2))


def main() -> None:
    if len(sys.argv) < 2:
        print(
            "Usage: python src/cli.py <page|navigate|eval|cookies|credentials|user-agent|viewport|media-cache|media-download|media-file> [args]"
        )
        sys.exit(2)
    cmd = sys.argv[1]
    rest = sys.argv[2:]
    if cmd == "page":
        cmd_page()
    elif cmd == "navigate" and rest:
        cmd_navigate(rest[0])
    elif cmd == "eval" and rest:
        cmd_eval(rest[0])
    elif cmd == "cookies":
        cmd_cookies()
    elif cmd == "user-agent" and rest:
        cmd_user_agent(rest[0])
    elif cmd == "viewport" and len(rest) >= 2:
        cmd_viewport(rest)
    elif cmd == "credentials":
        cmd_credentials(rest)
    elif cmd == "media-cache":
        cmd_media_cache()
    elif cmd == "media-download":
        cmd_media_download(rest)
    elif cmd == "media-file" and rest:
        cmd_media_file(rest[0])
    else:
        print("Unknown command or missing argument")
        sys.exit(2)


if __name__ == "__main__":
    main()
