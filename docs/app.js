const BASE = "http://127.0.0.1:8765";
const output = document.getElementById("demoOutput");

function log(title, data) {
  const ts = new Date().toLocaleTimeString();
  let body;
  if (typeof data === "string") {
    body = data;
  } else if (data instanceof Error) {
    body = data.message;
  } else {
    try { body = JSON.stringify(data, null, 2); } catch (e) { body = String(data); }
  }
  output.textContent = `[${ts}] ${title}\n${body}\n\n${output.textContent}`;
}

async function request(path, opts = {}) {
  try {
    const res = await fetch(BASE + path, {
      method: opts.method || "GET",
      headers: opts.body ? { "Content-Type": "application/json" } : {},
      body: opts.body ? JSON.stringify(opts.body) : undefined,
    });
    const ct = res.headers.get("content-type") || "";
    if (ct.includes("image/png")) {
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      log(path, `PNG image (${res.status}) — view in new tab: ${url}`);
      return { ok: true, imageUrl: url };
    }
    const text = await res.text();
    let parsed;
    try { parsed = JSON.parse(text); } catch (e) { parsed = text; }
    log(path, { status: res.status, body: parsed });
    return { ok: res.ok, status: res.status, body: parsed };
  } catch (err) {
    log(path, err);
    return { ok: false, error: err.message };
  }
}

async function demoNavigate() {
  const url = document.getElementById("demoUrl").value.trim() || "https://example.com";
  await request("/api/navigate", { method: "POST", body: { url } });
}

async function demoPage() {
  await request("/api/page");
}

async function demoScreenshot() {
  const res = await request("/api/screenshot");
  if (res.ok && res.imageUrl) {
    const img = document.createElement("img");
    img.src = res.imageUrl;
    img.style.maxWidth = "100%";
    img.style.border = "1px solid var(--border)";
    img.style.borderRadius = "var(--radius)";
    img.style.marginTop = "12px";
    const wrapper = document.createElement("div");
    wrapper.appendChild(img);
    output.parentElement.insertBefore(wrapper, output.nextSibling);
    URL.revokeObjectURL(res.imageUrl);
  }
}

async function demoEval() {
  const script = document.getElementById("demoJs").value.trim() || "document.title";
  await request("/api/eval", { method: "POST", body: { script } });
}

async function demoMediaAll() {
  await request("/api/media/download", { method: "POST", body: { url: null, all: true } });
}

async function demoMediaCache() {
  await request("/api/media/cache");
}
