"""Batch test: load 12 media-rich sites, capture page state, download all media.
Uses the browser object directly (no HTTP) for stability in batch mode.
Outputs:
  test_results/manifest.json   - machine-readable results per site
  test_results/SUMMARY.md      - human-readable table for manual verification
  test_results/site_*/         - downloaded media per site (for corruption check)
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import uvicorn  # noqa: E402 (keep import to ensure package loads)
from PyQt6.QtWidgets import QApplication  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))
import browser as bmod  # noqa: E402
from browser import LightBrowser  # noqa: E402

RESULTS_DIR = Path("test_results")
SITES = [
    "https://example.com",
    "https://httpbin.org/html",
    "https://en.wikipedia.org/wiki/Solar_System",
    "https://www.bbc.com/news",
    "https://www.apple.com",
    "https://www.nasa.gov",
    "https://www.wikipedia.org",
    "https://www.reddit.com/r/pics",
    "https://www.github.com",
    "https://www.stackoverflow.com",
    "https://www.nytimes.com",
    "https://www.theguardian.com",
]


def slugify(url):
    host = urlparse(url).netloc.replace("www.", "").replace(".", "_")
    return host or "site"


def wait_for_load(browser, timeout=30):
    deadline = time.time() + timeout
    qapp = QApplication.instance()
    info = {}
    while time.time() < deadline:
        info = browser.page_info
        if info.get("html"):
            return info
        qapp.processEvents()
        time.sleep(0.2)
    return info


def main():
    RESULTS_DIR.mkdir(exist_ok=True)
    for d in RESULTS_DIR.glob("site_*"):
        if d.is_dir():
            shutil.rmtree(d)

    qapp = QApplication.instance() or QApplication(sys.argv)
    browser = LightBrowser()
    bmod._browser = browser

    manifest = {"sites": [], "generated_at": time.time()}

    for idx, url in enumerate(SITES, 1):
        site_dir = RESULTS_DIR / f"site_{idx:02d}_{slugify(url)}"
        site_dir.mkdir(parents=True, exist_ok=True)

        entry = {"index": idx, "url": url, "host": slugify(url)}
        print(f"\n[{idx}/12] {url}", flush=True)

        try:
            browser.navigate(url)
        except Exception as exc:
            entry["navigate_error"] = str(exc)
            print("  navigate failed:", exc, flush=True)
            manifest["sites"].append(entry)
            continue

        try:
            info = wait_for_load(browser, timeout=30)
        except Exception as exc:
            entry["load_error"] = str(exc)
            print("  load wait failed:", exc, flush=True)
            manifest["sites"].append(entry)
            continue

        entry["page_info"] = {
            "title": info.get("title", ""),
            "url": info.get("url", ""),
            "html_bytes": len(info.get("html", "") or ""),
            "text_bytes": len(info.get("text", "") or ""),
            "links": len(info.get("links", []) or []),
            "scripts": len(info.get("scripts", []) or []),
            "images": len(info.get("images", []) or []),
            "videos": len(info.get("videos", []) or []),
            "audios": len(info.get("audios", []) or []),
            "forms": len(info.get("forms", []) or []),
            "cookies": len(info.get("cookies", []) or []),
            "errors": info.get("errors", []),
        }
        entry["page_info"]["sample_links"] = (info.get("links") or [])[:3]
        entry["page_info"]["sample_images"] = (info.get("images") or [])[:5]
        entry["page_info"]["sample_videos"] = (info.get("videos") or [])[:3]

        print(
            f"  loaded: title={entry['page_info']['title']!r} "
            f"html={entry['page_info']['html_bytes']}B "
            f"img={entry['page_info']['images']} vid={entry['page_info']['videos']} "
            f"aud={entry['page_info']['audios']} scripts={entry['page_info']['scripts']}",
            flush=True,
        )

        # download all media from the page using browser's cookies
        try:
            downloaded = browser.download_media(url=None, all_page=True)
        except Exception as exc:
            downloaded = []
            entry["media_download_error"] = str(exc)
            print("  media download failed:", exc, flush=True)

        saved_files = []
        for i, item in enumerate(downloaded, 1):
            if "error" in item or not item.get("saved"):
                saved_files.append(
                    {"idx": i, "src": item.get("src"), "error": item.get("error")}
                )
                continue
            src_path = Path(item["saved"])
            ext = src_path.suffix or ".bin"
            dest = site_dir / f"media_{i:03d}{ext}"
            try:
                shutil.copy2(src_path, dest)
                saved_files.append(
                    {
                        "idx": i,
                        "src": item.get("src"),
                        "resolved": item.get("resolved"),
                        "saved_as": dest.name,
                        "bytes": dest.stat().st_size,
                        "content_type": item.get("content_type"),
                    }
                )
            except Exception as exc:
                saved_files.append(
                    {"idx": i, "src": item.get("src"), "copy_error": str(exc)}
                )

        entry["media"] = {
            "attempted": len(downloaded),
            "saved_ok": sum(1 for f in saved_files if "error" not in f),
            "failed": sum(1 for f in saved_files if "error" in f),
            "files": saved_files,
        }
        print(
            f"  media: attempted={entry['media']['attempted']} "
            f"saved={entry['media']['saved_ok']} failed={entry['media']['failed']}",
            flush=True,
        )

        manifest["sites"].append(entry)
        time.sleep(1.0)

    # write outputs
    manifest_path = RESULTS_DIR / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    lines = [
        "# LightBrowser 12-Site Media Test Manifest",
        "",
        "Each `site_XX_*/` folder under `test_results/` contains the downloaded media "
        "for that site, ready for manual corruption/artifact inspection.",
        "",
        "| # | Host | Title | HTML (B) | Img | Vid | Aud | Scripts | Media Saved | Media Failed | Cookies |",
        "|---|------|-------|----------|-----|-----|-----|---------|-------------|--------------|---------|",
    ]
    for s in manifest["sites"]:
        pi = s.get("page_info", {})
        md = s.get("media", {})
        lines.append(
            f"| {s['index']} | {s['host']} | {pi.get('title','')[:40]} | "
            f"{pi.get('html_bytes',0)} | {pi.get('images',0)} | {pi.get('videos',0)} | "
            f"{pi.get('audios',0)} | {pi.get('scripts',0)} | "
            f"{md.get('saved_ok','?')} | {md.get('failed','?')} | "
            f"{len(s.get('cookies',[]))} |"
        )

    lines.append("")
    lines.append("## Per-site errors")
    for s in manifest["sites"]:
        errs = []
        if s.get("navigate_error"):
            errs.append(f"navigate: {s['navigate_error']}")
        if s.get("load_error"):
            errs.append(f"load: {s['load_error']}")
        if s.get("media_download_error"):
            errs.append(f"media_download: {s['media_download_error']}")
        if errs:
            lines.append(f"- **{s['host']}**: " + "; ".join(errs))

    lines.append("")
    lines.append("## Sample links & images (captured by JS bridge)")
    for s in manifest["sites"]:
        pi = s.get("page_info", {})
        lines.append(f"### {s['index']}. {s['host']}")
        lines.append(f"- Title: {pi.get('title','')}")
        lines.append(f"- URL: {pi.get('url','')}")
        if pi.get("sample_links"):
            lines.append("- Links:")
            for l in pi["sample_links"]:
                lines.append(f"  - {l.get('text','')[:40]} -> {l.get('href','')}")
        if pi.get("sample_images"):
            lines.append("- Images:")
            for im in pi["sample_images"]:
                lines.append(f"  - {im.get('src','')} (alt={im.get('alt','')})")
        if pi.get("sample_videos"):
            lines.append("- Videos:")
            for v in pi["sample_videos"]:
                lines.append(f"  - {v.get('src','')} (poster={v.get('poster','')})")
        lines.append("")

    (RESULTS_DIR / "SUMMARY.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"\nDone. Results -> {RESULTS_DIR.resolve()}", flush=True)
    print(f"  manifest.json : {manifest_path}", flush=True)
    print(f"  SUMMARY.md    : {RESULTS_DIR / 'SUMMARY.md'}", flush=True)


if __name__ == "__main__":
    main()
