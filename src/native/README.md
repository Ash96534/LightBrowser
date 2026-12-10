# src/native/

This directory is reserved for a future C/C++ full-page screenshot library.

Until that library is implemented, `GET /api/screenshot` uses the Qt fallback:
`QWebEnginePage.toImage()` -> `QBuffer` (PNG) -> raw image bytes returned by the
FastAPI control API with media type `image/png`.

See `src/browser.py` for the current Qt fallback implementation.
