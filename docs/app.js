/* LightBrowser GitHub Pages demo — SIMULATED outputs only.
   GitHub Pages is static; this cannot connect to a real LightBrowser instance.
   All data below is example output showing what the real API returns.
*/

const output = document.getElementById("demoOutput");
const curlCode = document.getElementById("curlCode");
let currentSim = null;

// Simulated site data — mirrors what the real API returns
const SIMS = {
  example: {
    title: "Example Domain",
    url: "https://example.com/",
    html: "<!doctype html><html><head><title>Example Domain</title></head><body><div><h1>Example Domain</h1><p>This domain is for use in illustrative examples in documents. You may use this domain in literature without prior coordination or asking for permission.</p><p><a href=\"https://iana.org/help/example-domains\">More information...</a></p></div></body></html>",
    text: "Example Domain\nThis domain is for use in illustrative examples in documents. You may use this domain in literature without prior coordination or asking for permission.\nMore information...",
    links: [{ text: "More information", href: "https://iana.org/help/example-domains" }],
    scripts: [],
    images: [],
    videos: [],
    audios: [],
    forms: [],
    cookies: [],
    media: [],
    screenshot: "https://via.placeholder.com/600x400.png?text=Example+Domain",
  },
  wikipedia: {
    title: "Solar System - Wikipedia",
    url: "https://en.wikipedia.org/wiki/Solar_System",
    html: "<!doctype html><html><head><title>Solar System - Wikipedia</title></head><body>... (2.1 MB of HTML) ...</body></html>",
    text: "Solar System - Wikipedia\nFrom Wikipedia, the free encyclopedia\nThe Solar System is the gravitationally bound system of the Sun and the objects that orbit it...",
    links: [
      { text: "Jump to content", href: "#bodyContent" },
      { text: "Main Page", href: "/wiki/Main_Page" },
      { text: "Sun", href: "/wiki/Sun" },
      { text: "Earth", href: "/wiki/Earth" },
      { text: "Mars", href: "/wiki/Mars" },
    ],
    scripts: ["https://en.wikipedia.org/static/javascript/..."],
    images: [
      { src: "https://upload.wikimedia.org/wikipedia/commons/thumb/9/9c/Solar_system.jpg/320px-Solar_system.jpg", alt: "Solar System" },
      { src: "https://upload.wikimedia.org/wikipedia/commons/thumb/2/2f/Sun.jpg/320px-Sun.jpg", alt: "The Sun" },
    ],
    videos: [
      { src: "https://upload.wikimedia.org/wikipedia/commons/transcoded/6/6b/Solar_System.ogg/Solar_System.ogg.mp3", poster: "" },
    ],
    audios: [],
    forms: [{ action: "", method: "GET", id: "searchform" }],
    cookies: [
      { name: "centralauth_Session", value: "abc123", domain: ".wikipedia.org", path: "/", secure: true, httpOnly: true },
      { name: "wikiUserID", value: "42", domain: ".wikipedia.org", path: "/", secure: false, httpOnly: false },
    ],
    media: [
      { name: "solar_system.jpg", bytes: 34567, url: "https://upload.wikimedia.org/wikipedia/commons/thumb/9/9c/Solar_system.jpg/320px-Solar_system.jpg" },
      { name: "sun.jpg", bytes: 12345, url: "https://upload.wikimedia.org/wikipedia/commons/thumb/2/2f/Sun.jpg/320px-Sun.jpg" },
    ],
    screenshot: "https://via.placeholder.com/1200x800.png?text=Wikipedia+Solar+System",
  },
  github: {
    title: "GitHub · Change is constant. GitHub keeps you ahead. · GitHub",
    url: "https://github.com/",
    html: "<!doctype html><html><head><title>GitHub · Change is constant...</title></head><body>... (500 KB of HTML) ...</body></html>",
    text: "GitHub · Change is constant. GitHub keeps you ahead. · GitHub\nSkip to content\nJoin us live\nGitHub Copilot Day 2026...",
    links: [
      { text: "Skip to content", href: "#start-of-content" },
      { text: "Join us live", href: "/events/github-copilot-day/2026-12" },
      { text: "Sign up", href: "/signup" },
    ],
    scripts: ["https://github.githubassets.com/assets/framework-..."],
    images: [
      { src: "https://github.githubassets.com/assets/platform-025c223913033b6d.webp", alt: "" },
      { src: "https://github.githubassets.com/assets/copilot-200a1ebea10c78ed.webp", alt: "" },
    ],
    videos: [
      { src: "https://github.githubassets.com/assets/hero-light-402fcc3b21efb4cd.mp4", poster: "" },
      { src: "https://videos.ctfassets.net/8aevphvgewt8/2JnqcWo7XnsQEtzWTW5lGu/3c0f537b6d0be0a46609467369fc7b66/copilot-fusion-light-av1-crf60.mp4", poster: "" },
    ],
    audios: [],
    forms: [{ action: "/session", method: "POST", id: "login" }],
    cookies: [
      { name: "user_session", value: "def456", domain: ".github.com", path: "/", secure: true, httpOnly: true },
      { name: "_ga", value: "GA1.2.789", domain: ".github.com", path: "/", secure: false, httpOnly: false },
    ],
    media: [
      { name: "hero-light.mp4", bytes: 4567890, url: "https://github.githubassets.com/assets/hero-light-402fcc3b21efb4cd.mp4" },
      { name: "platform.webp", bytes: 2858, url: "https://github.githubassets.com/assets/platform-025c223913033b6d.webp" },
      { name: "copilot.webp", bytes: 3486, url: "https://github.githubassets.com/assets/copilot-200a1ebea10c78ed.webp" },
    ],
    screenshot: "https://via.placeholder.com/1400x900.png?text=GitHub+Homepage",
  },
};

const CURL_COMMANDS = {
  example: {
    page: 'curl http://127.0.0.1:8765/api/page',
    eval: 'curl -X POST http://127.0.0.1:8765/api/eval -H "Content-Type: application/json" -d \'{"script":"document.title"}\'',
    media: 'curl -X POST http://127.0.0.1:8765/api/media/download -H "Content-Type: application/json" -d \'{"all":true}\'',
    screenshot: 'curl http://127.0.0.1:8765/api/screenshot --output page.png',
    cookies: 'curl http://127.0.0.1:8765/api/auth/cookies',
  },
  wikipedia: {
    page: 'curl http://127.0.0.1:8765/api/page',
    eval: 'curl -X POST http://127.0.0.1:8765/api/eval -H "Content-Type: application/json" -d \'{"script":"document.title"}\'',
    media: 'curl -X POST http://127.0.0.1:8765/api/media/download -H "Content-Type: application/json" -d \'{"all":true}\'',
    screenshot: 'curl http://127.0.0.1:8765/api/screenshot --output page.png',
    cookies: 'curl http://127.0.0.1:8765/api/auth/cookies',
  },
  github: {
    page: 'curl http://127.0.0.1:8765/api/page',
    eval: 'curl -X POST http://127.0.0.1:8765/api/eval -H "Content-Type: application/json" -d \'{"script":"document.title"}\'',
    media: 'curl -X POST http://127.0.0.1:8765/api/media/download -H "Content-Type: application/json" -d \'{"all":true}\'',
    screenshot: 'curl http://127.0.0.1:8765/api/screenshot --output page.png',
    cookies: 'curl http://127.0.0.1:8765/api/auth/cookies',
  },
};

function loadSim(key) {
  currentSim = SIMS[key];
  // Update active button
  document.querySelectorAll('.choice-btn').forEach(b => b.classList.remove('active'));
  event.target.classList.add('active');

  document.getElementById("demoOutput").textContent = `Loaded simulated site: ${currentSim.title}\nURL: ${currentSim.url}\n\nClick an action above to see simulated API output.`;
  document.getElementById("curlExample").style.display = "none";
}

function esc(s) {
  return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function formatJson(obj) {
  return JSON.stringify(obj, null, 2);
}

function demoAction(action) {
  if (!currentSim) {
    document.getElementById("demoOutput").textContent = "Please choose a site first.";
    return;
  }
  const s = currentSim;
  let result;
  let curlKey = action;

  switch (action) {
    case "page":
      result = {
        title: s.title,
        url: s.url,
        html_bytes: s.html.length,
        text_bytes: s.text.length,
        links: s.links.length,
        scripts: s.scripts.length,
        images: s.images.length,
        videos: s.videos.length,
        audios: s.audios.length,
        forms: s.forms.length,
        cookies: s.cookies.length,
      };
      break;
    case "eval":
      result = { result: s.title };
      break;
    case "media":
      result = {
        downloaded: s.media.map(m => ({
          src: m.url,
          saved: `~/.lightbrowser/media/${m.name}`,
          bytes: m.bytes,
          content_type: m.url.endsWith(".mp4") ? "video/mp4" : m.url.endsWith(".webp") ? "image/webp" : "image/jpeg",
        })),
      };
      break;
    case "screenshot":
      result = {
        status: "screenshot captured",
        media_type: "image/png",
        bytes: 8212,
        preview: s.screenshot,
      };
      break;
    case "cookies":
      result = { cookies: s.cookies };
      break;
    default:
      result = { error: "unknown action" };
  }

  // Show curl command
  const curlCmd = CURL_COMMANDS[currentSim.title === "Solar System - Wikipedia" ? "wikipedia" : currentSim.title === "GitHub · Change is constant. GitHub keeps you ahead. · GitHub" ? "github" : "example"][action];
  document.getElementById("curlCode").textContent = curlCmd;
  document.getElementById("curlExample").style.display = "block";

  document.getElementById("demoOutput").textContent = `> Simulated API call: ${action}\nSite: ${s.title} (${s.url})\n\n${formatJson(result)}`;
}

// Initialize with the first site
loadSim("example");
