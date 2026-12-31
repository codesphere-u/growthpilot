(() => {
  "use strict";

  const AI_BOTS = ["OAI-SearchBot", "GPTBot", "ClaudeBot", "PerplexityBot", "Google-Extended"];
  const REPO_URL = "https://github.com/codesphere-u/growthpilot";

  const RULES = [
    ["MKT001", "Technical SEO", "high", 7, "Missing page <title>", "Add a 35-60 character <title> with your primary keyword and brand."],
    ["MKT002", "Technical SEO", "high", 6, "Missing or weak meta description (50-165 chars)", "Add a 110-155 character <meta name=\"description\"> stating a clear outcome."],
    ["MKT003", "Technical SEO", "medium", 3, "Missing canonical URL link", "Add <link rel=\"canonical\" href=\"...\"> to consolidate indexing signals."],
    ["MKT004", "Technical SEO", "medium", 2, "Missing sitemap.xml", "Publish /sitemap.xml and reference it in robots.txt."],
    ["MKT005", "Technical SEO", "low", 2, "Missing primary <h1> or images missing alt text", "Ensure one clear <h1> headline and descriptive alt attributes on all images."],
    ["MKT006", "GEO & AI Search", "high", 8, "Missing /llms.txt AI search index", "Deploy /llms.txt so ChatGPT Search, Perplexity, and Claude cite canonical pages."],
    ["MKT007", "GEO & AI Search", "medium", 4, "Missing /llms-full.txt deep context file", "Publish /llms-full.txt with product facts, routes, and FAQs."],
    ["MKT008", "GEO & AI Search", "medium", 5, "Missing robots.txt or explicit AI bot allow directives", "Add Allow rules for OAI-SearchBot, GPTBot, ClaudeBot, and PerplexityBot."],
    ["MKT009", "GEO & AI Search", "low", 3, "Low factual citability density", "Add quantified benchmarks, comparison tables, or FAQ blocks in SSR HTML."],
    ["MKT010", "Structured Data", "high", 11, "Missing Schema.org JSON-LD (application/ld+json)", "Embed Organization, WebSite, SoftwareApplication, or FAQPage JSON-LD."],
    ["MKT011", "Structured Data", "low", 4, "Missing web app manifest", "Link a valid manifest.webmanifest in <head>."],
    ["MKT012", "Social & Viral Graph", "high", 10, "Missing OpenGraph metadata (og:title, og:description, og:image)", "Add og:title, og:description, and a 1200x630 og:image for rich link cards."],
    ["MKT013", "Social & Viral Graph", "medium", 5, "Missing X / Twitter summary card metadata", "Add twitter:card=summary_large_image with title and image."],
    ["MKT014", "CRO & Copy Clarity", "high", 7, "Missing clear above-the-fold CTA", "Include an explicit action CTA (Start Free, Book Demo, Install, Get Started)."],
    ["MKT015", "CRO & Copy Clarity", "medium", 4, "AI-slop buzzwords detected in visible copy", "Replace vague hype (revolutionary, seamlessly, unleash, delve) with concrete metrics."],
    ["MKT016", "CRO & Copy Clarity", "medium", 4, "Low social proof density", "Surface benchmarks, user counts, customer quotes, or security guarantees."],
    ["MKT017", "Launch & Growth", "medium", 10, "Missing structured launch and programmatic SEO footprint", "Deploy llms.txt + llms-full.txt across multi-page canonical routes."],
    ["MKT018", "Launch & Growth", "low", 5, "No analytics or conversion attribution hook detected", "Add Plausible, PostHog, Umami, Fathom, or gtag."],
  ];

  const PILLARS_MAX = {
    "Technical SEO": 20,
    "GEO & AI Search": 20,
    "Structured Data": 15,
    "Social & Viral Graph": 15,
    "CRO & Copy Clarity": 15,
    "Launch & Growth": 15,
  };

  const SLOP_WORDS = [
    "revolutionary", "game-changing", "game changing", "unleash", "unlock the power",
    "seamlessly", "next-generation", "next-gen", "cutting-edge", "synergy",
    "delve", "tapestry", "elevate", "supercharge", "paradigm shift", "world-class", "transformative", "empowers",
  ];

  const CTA_RE = /\b(?:get started|start free|try free|book a demo|install|pip install|npx |uvx |brew install|sign up|launch|download|deploy now|join waitlist|run audit|scan now|scan url)\b/i;
  const PROOF_RE = /(?:\b\d+(?:\.\d+)?%|\b\d+x\b|\b\d+\s*(?:ms|seconds|minutes|users|teams|stars|tests|rules|checks|files)\b|\b(?:benchmark|case study|testimonial|trusted by|open-source|mit license|soc2|gdpr|zero-dependency)\b)/gi;
  const ANALYTICS_RE = /\b(?:plausible|posthog|gtag|googletagmanager|google-analytics|umami|fathom|mixpanel|amplitude|segment|clarity)\b/i;
  const PRIVATE_HOST_RE = /^(localhost|127\.|10\.|192\.168\.|169\.254\.|0\.|\[?::1\]?|172\.(1[6-9]|2\d|3[01])\.)/i;

  const INSTALL_CMDS = {
    cli: "uv tool install git+https://github.com/codesphere-u/growthpilot && growthpilot . --fix",
    skill: "npx skills add codesphere-u/growthpilot",
    mcp: "growthpilot --mcp",
    action: "uses: codesphere-u/growthpilot@v1",
    serve: "growthpilot --serve --port 8787",
  };

  function gradeFor(score) {
    if (score >= 95) return "A+";
    if (score >= 88) return "A";
    if (score >= 78) return "B";
    if (score >= 65) return "C";
    if (score >= 50) return "D";
    return "F";
  }

  function esc(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function showToastMsg(msg) {
    const t = document.getElementById("toast");
    if (!t) return;
    t.textContent = msg;
    t.classList.add("show");
    clearTimeout(t._timer);
    t._timer = setTimeout(() => t.classList.remove("show"), 2000);
  }

  async function copyText(text, label) {
    try {
      await navigator.clipboard.writeText(text);
      showToastMsg(label || "Copied to clipboard");
    } catch {
      showToastMsg("Select text and press Cmd+C");
    }
  }

  function downloadFile(filename, content) {
    const blob = new Blob([content], { type: "text/plain;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => {
      URL.revokeObjectURL(a.href);
      a.remove();
    }, 300);
  }

  function normalizeTargetUrl(raw) {
    let val = String(raw || "").trim();
    if (!val) throw new Error("Enter a public website URL such as https://funagigs.com.");
    if (!/^https?:\/\//i.test(val)) val = `https://${val}`;
    let parsed;
    try {
      parsed = new URL(val);
    } catch {
      throw new Error("Enter a valid public http:// or https:// URL.");
    }
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
      throw new Error("Only http:// and https:// URLs can be scanned.");
    }
    if (PRIVATE_HOST_RE.test(parsed.hostname) || parsed.hostname.endsWith(".local")) {
      throw new Error("Private or localhost URLs are blocked in public scan mode. Use the CLI with --allow-private-net locally.");
    }
    return parsed.toString();
  }

  function ghDeepAuditUrl(targetUrl) {
    if (!targetUrl) return `${REPO_URL}/issues/new?template=url-audit.yml`;
    const title = encodeURIComponent(`[Audit] ${targetUrl}`);
    const body = encodeURIComponent(`### Public Website URL\n\n${targetUrl}`);
    return `${REPO_URL}/issues/new?template=url-audit.yml&labels=live-audit&title=${title}&body=${body}`;
  }

  async function fetchWithTimeout(url, opts = {}, timeoutMs = 10000) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      return await fetch(url, { ...opts, signal: controller.signal });
    } finally {
      clearTimeout(timer);
    }
  }

  async function tryLocalServeApi(target) {
    // Only hits /api/audit when running locally via `growthpilot --serve` (localhost)
    const host = window.location.hostname;
    if (host !== "localhost" && host !== "127.0.0.1" && !window.GROWTHPILOT_API_URL) {
      return null;
    }
    const base = (window.GROWTHPILOT_API_URL || "").replace(/\/+$/, "");
    const endpoint = base ? `${base}/api/audit` : "/api/audit";
    try {
      const res = await fetchWithTimeout(
        endpoint,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ target, max_pages: 8, include_html: true }),
        },
        18000
      );
      if (!res.ok) return null;
      const ct = res.headers.get("content-type") || "";
      if (!ct.includes("application/json")) return null;
      return await res.json();
    } catch {
      return null;
    }
  }

  async function fetchTextBrowser(url, opts = {}) {
    const started = performance.now();
    // 1. Always try direct browser fetch first (instant for same-origin and CORS-enabled sites like funagigs.com)
    try {
      const res = await fetchWithTimeout(url, { mode: "cors" }, opts.directTimeoutMs || 5500);
      const latencyMs = Math.round(performance.now() - started);
      if (res.ok) {
        return { ok: true, status: res.status, text: await res.text(), latencyMs, mode: "direct" };
      }
      // Server responded with valid CORS headers (e.g. 404 on /llms.txt) — no need to hit relays
      return { ok: false, status: res.status, text: "", latencyMs, mode: "direct" };
    } catch {
      // Blocked by target CORS policy or network error — fall through to relays
    }

    if (opts.skipRelays) {
      return { ok: false, status: 0, text: "", latencyMs: Math.round(performance.now() - started), mode: "none" };
    }

    const relayTimeout = opts.relayTimeoutMs || 6000;
    const relayAttempts = [
      async () => {
        const res = await fetchWithTimeout(`https://api.allorigins.win/raw?url=${encodeURIComponent(url)}`, {}, relayTimeout);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const text = await res.text();
        if (!text) throw new Error("empty");
        return text;
      },
      async () => {
        const res = await fetchWithTimeout(`https://api.allorigins.win/get?url=${encodeURIComponent(url)}`, {}, relayTimeout);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const payload = await res.json();
        const text = payload && typeof payload.contents === "string" ? payload.contents : "";
        if (!text) throw new Error("empty");
        return text;
      },
      async () => {
        const res = await fetchWithTimeout(`https://api.codetabs.com/v1/proxy?quest=${encodeURIComponent(url)}`, {}, relayTimeout);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const text = await res.text();
        if (!text) throw new Error("empty");
        return text;
      },
    ];

    try {
      const text = await Promise.any(relayAttempts.map((fn) => fn()));
      return { ok: true, status: 200, text, latencyMs: Math.round(performance.now() - started), mode: "relay" };
    } catch {
      return { ok: false, status: 0, text: "", latencyMs: Math.round(performance.now() - started), mode: "none" };
    }
  }

  async function fetchMicrolinkFallback(targetUrl) {
    const started = performance.now();
    try {
      const res = await fetchWithTimeout(
        `https://api.microlink.io/?url=${encodeURIComponent(targetUrl)}`,
        { mode: "cors" },
        7500
      );
      if (!res.ok) return null;
      const payload = await res.json();
      if (!payload || payload.status !== "success" || !payload.data) return null;
      const d = payload.data;
      const title = d.title || "";
      const desc = d.description || "";
      const canonical = d.url || targetUrl;
      const ogImg = (d.image && d.image.url) || (d.logo && d.logo.url) || "";
      const html = [
        "<!doctype html><html><head>",
        title ? `<title>${esc(title)}</title>` : "",
        desc ? `<meta name="description" content="${esc(desc)}" />` : "",
        canonical ? `<link rel="canonical" href="${esc(canonical)}" />` : "",
        title || ogImg ? `<meta property="og:title" content="${esc(title)}" />` : "",
        ogImg ? `<meta property="og:image" content="${esc(ogImg)}" />` : "",
        ogImg ? `<meta name="twitter:card" content="summary_large_image" />` : "",
        "</head><body>",
        title ? `<h1>${esc(title)}</h1>` : "",
        desc ? `<p>${esc(desc)}</p>` : "",
        "</body></html>",
      ].join("");
      return {
        html,
        latencyMs: Math.round(performance.now() - started),
      };
    } catch {
      return null;
    }
  }

  function parseAllowedAiBots(robotsTxt) {
    if (!robotsTxt) return [];
    const allowed = new Set();
    const groups = String(robotsTxt).split(/\r?\n\s*\r?\n/);
    for (const block of groups) {
      const lines = block
        .split(/\r?\n/)
        .map((l) => l.replace(/#.*$/, "").trim())
        .filter(Boolean);
      const agents = [];
      let hasAllowRoot = false;
      let hasDisallowRoot = false;
      for (const line of lines) {
        const ua = line.match(/^user-agent:\s*(.+)$/i);
        if (ua) {
          agents.push(ua[1].trim().toLowerCase());
          continue;
        }
        if (/^allow:\s*\/\s*$/i.test(line)) hasAllowRoot = true;
        if (/^disallow:\s*\/\s*$/i.test(line)) hasDisallowRoot = true;
      }
      if (hasAllowRoot && !hasDisallowRoot) {
        for (const bot of AI_BOTS) {
          if (agents.includes(bot.toLowerCase())) allowed.add(bot);
        }
      }
    }
    return AI_BOTS.filter((b) => allowed.has(b));
  }

  function buildGeoPackFromSignals(name, siteUrl, desc, routes) {
    const base = String(siteUrl || "https://example.com").replace(/\/+$/, "");
    const routeLines = (routes && routes.length ? routes : ["/"]).slice(0, 12).map((r) => `- [${r === "/" ? "Home" : r}](${base}${r})`).join("\n");
    return {
      "llms.txt": `# ${name}\n> ${desc}\n\n## Core Pages\n${routeLines}\n- [Sitemap](${base}/sitemap.xml)\n- [Extended Context](${base}/llms-full.txt)\n`,
      "robots.txt": `User-agent: *\nAllow: /\n\nUser-agent: OAI-SearchBot\nAllow: /\n\nUser-agent: GPTBot\nAllow: /\n\nUser-agent: ClaudeBot\nAllow: /\n\nUser-agent: PerplexityBot\nAllow: /\n\nUser-agent: Google-Extended\nAllow: /\n\nSitemap: ${base}/sitemap.xml\n`,
      "SEO_SCHEMA.jsonld": JSON.stringify(
        {
          "@context": "https://schema.org",
          "@graph": [
            { "@type": "Organization", "@id": `${base}/#org`, name, url: `${base}/` },
            { "@type": "WebSite", "@id": `${base}/#website`, name, url: `${base}/`, description: desc, publisher: { "@id": `${base}/#org` } },
          ],
        },
        null,
        2
      ),
      "HEAD_TAGS.html": [
        `<title>${name} | ${desc.slice(0, 56)}</title>`,
        `<meta name="description" content="${desc.slice(0, 155)}" />`,
        `<link rel="canonical" href="${base}/" />`,
        `<meta property="og:type" content="website" />`,
        `<meta property="og:title" content="${name}" />`,
        `<meta property="og:description" content="${desc.slice(0, 155)}" />`,
        `<meta property="og:url" content="${base}/" />`,
        `<meta property="og:image" content="${base}/og-image.png" />`,
        `<meta name="twitter:card" content="summary_large_image" />`,
      ].join("\n"),
    };
  }

  function setPipelineState(stepName, state) {
    const pipe = document.getElementById("live-scan-pipeline");
    if (!pipe) return;
    pipe.hidden = false;
    const el = pipe.querySelector(`[data-step="${stepName}"]`);
    if (!el) return;
    el.classList.remove("active", "done");
    if (state) el.classList.add(state);
  }

  function resetPipeline() {
    const pipe = document.getElementById("live-scan-pipeline");
    if (!pipe) return;
    pipe.querySelectorAll(".ls-step").forEach((el) => el.classList.remove("active", "done"));
  }

  function scoreHtmlContent(htmlText, targetUrl, extra = {}) {
    const parsed = new URL(targetUrl);
    const subpathBase = parsed.pathname.endsWith("/")
      ? `${parsed.origin}${parsed.pathname.replace(/\/+$/, "")}`
      : parsed.origin;
    const robotsTxt = extra.robotsTxt || "";
    const llmsTxt = extra.llmsTxt || "";
    const llmsFullTxt = extra.llmsFullTxt || "";
    const sitemapXml = extra.sitemapXml || "";

    const doc = new DOMParser().parseFromString(htmlText, "text/html");
    const title = (doc.querySelector("title")?.textContent || "").trim();
    const metaDesc = (doc.querySelector('meta[name="description"]')?.getAttribute("content") || "").trim();
    const canonical = (doc.querySelector('link[rel="canonical"]')?.getAttribute("href") || "").trim();
    const hasManifest = Boolean(doc.querySelector('link[rel="manifest"]'));
    const hasH1 = Boolean(doc.querySelector("h1"));
    const imgs = Array.from(doc.querySelectorAll("img"));
    const missingAlt = imgs.filter((img) => !(img.getAttribute("alt") || "").trim()).length;

    const hasOg = Boolean(doc.querySelector('meta[property="og:title"], meta[property="og:image"]'));
    const hasTw = Boolean(doc.querySelector('meta[name="twitter:card"], meta[name="twitter:title"]'));

    const schemaTypes = [];
    doc.querySelectorAll('script[type="application/ld+json"]').forEach((node) => {
      const raw = node.textContent || "";
      for (const m of raw.matchAll(/"@type"\s*:\s*"([A-Za-z0-9_]+)"/g)) {
        if (!schemaTypes.includes(m[1])) schemaTypes.push(m[1]);
      }
    });

    const clone = doc.body ? doc.body.cloneNode(true) : null;
    if (clone) {
      clone.querySelectorAll("script, style, noscript, svg").forEach((n) => n.remove());
    }
    const visibleText = ((clone ? clone.textContent : "") || "").replace(/\s+/g, " ").trim();
    const fullSignalsText = `${title} ${metaDesc} ${visibleText}`;
    const lowerVisible = fullSignalsText.toLowerCase();

    const slopFound = SLOP_WORDS.filter((w) => new RegExp(`\\b${w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`, "i").test(lowerVisible));
    const hasCta = CTA_RE.test(fullSignalsText);
    const proofCount = (fullSignalsText.match(PROOF_RE) || []).length;
    const citabilityCount =
      (visibleText.match(/(?:\b\d+(?:\.\d+)?%|\b\d+x\b|\b\d+\s*(?:ms|seconds|minutes|rules|checks|files)\b)/gi) || []).length +
      (schemaTypes.includes("FAQPage") ? 2 : 0) +
      (llmsTxt ? 1 : 0);
    const hasAnalytics = ANALYTICS_RE.test(htmlText);

    const allowedBots = parseAllowedAiBots(robotsTxt);
    const hasAiCrawlerRules = allowedBots.length > 0;

    const routes = ["/"];
    doc.querySelectorAll("a[href]").forEach((a) => {
      const href = a.getAttribute("href") || "";
      if (href.startsWith("/") && !href.startsWith("//") && href.length < 64 && !routes.includes(href)) {
        routes.push(href);
      }
    });

    const triggered = [];
    if (!title || title.length < 8) triggered.push("MKT001");
    if (!metaDesc || metaDesc.length < 50 || metaDesc.length > 165) triggered.push("MKT002");
    if (!canonical) triggered.push("MKT003");
    if (!sitemapXml) triggered.push("MKT004");
    if (!hasH1 || missingAlt > 0) triggered.push("MKT005");
    if (!llmsTxt) triggered.push("MKT006");
    if (!llmsFullTxt) triggered.push("MKT007");
    if (!robotsTxt || !hasAiCrawlerRules) triggered.push("MKT008");
    if (citabilityCount < 2) triggered.push("MKT009");
    if (schemaTypes.length === 0) triggered.push("MKT010");
    if (!hasManifest) triggered.push("MKT011");
    if (!hasOg) triggered.push("MKT012");
    if (!hasTw) triggered.push("MKT013");
    if (!hasCta) triggered.push("MKT014");
    if (slopFound.length > 0) triggered.push("MKT015");
    if (proofCount < 2) triggered.push("MKT016");
    if (!(llmsTxt && llmsFullTxt && routes.length >= 2)) triggered.push("MKT017");
    if (!hasAnalytics) triggered.push("MKT018");

    const pillarScores = { ...PILLARS_MAX };
    const findings = [];
    for (const [id, pillar, sev, pts, label, fix] of RULES) {
      if (triggered.includes(id)) {
        pillarScores[pillar] = Math.max(0, pillarScores[pillar] - pts);
        findings.push({
          rule_id: id,
          pillar,
          severity: sev,
          points_lost: pts,
          title: id === "MKT015" && slopFound.length ? `${label} (${slopFound.join(", ")})` : label,
          remediation: fix,
        });
      }
    }
    findings.sort((a, b) => b.points_lost - a.points_lost);

    const score = Math.max(0, Math.min(100, Object.values(pillarScores).reduce((acc, v) => acc + v, 0)));
    const pillars = Object.entries(PILLARS_MAX).map(([name, max_score]) => ({
      name,
      score: pillarScores[name],
      max_score,
      pct: Math.round((100 * pillarScores[name]) / max_score),
    }));

    const brandName = (title.split(/[|—·-]/)[0] || parsed.hostname).trim();
    const descFallback = metaDesc || visibleText.slice(0, 155) || `${brandName} official website.`;

    return {
      source: extra.source || "browser-live-scan",
      target: targetUrl,
      score,
      grade: gradeFor(score),
      profile: {
        name: brandName,
        site_url: subpathBase,
        title_text: title || brandName,
        meta_desc_text: metaDesc,
        description: descFallback,
        framework: extra.framework || "Live Website",
        avg_latency_ms: extra.latencyMs || 0,
        routes,
        schema_types_found: schemaTypes,
      },
      ai_bot_xray: {
        allowed_bots: allowedBots,
        has_llms_txt: Boolean(llmsTxt),
        has_llms_full_txt: Boolean(llmsFullTxt),
        has_robots_txt: Boolean(robotsTxt),
        ssr_excerpt: visibleText.slice(0, 620),
        schema_types: schemaTypes,
      },
      pillars,
      findings,
      geo_pack: buildGeoPackFromSignals(brandName, subpathBase, descFallback, routes),
    };
  }

  async function scanInBrowser(targetUrl) {
    const parsed = new URL(targetUrl);
    const subpathBase = parsed.pathname.endsWith("/")
      ? `${parsed.origin}${parsed.pathname.replace(/\/+$/, "")}`
      : parsed.origin;

    setPipelineState("html", "active");
    const htmlRes = await fetchTextBrowser(targetUrl);
    let htmlText = htmlRes.ok ? htmlRes.text : "";
    let latencyMs = htmlRes.latencyMs;
    let scanSource = htmlRes.mode === "direct" ? "browser-direct" : "browser-live-scan";
    let usedMetadataFallback = false;

    if (!htmlText) {
      const ml = await fetchMicrolinkFallback(targetUrl);
      if (ml && ml.html) {
        htmlText = ml.html;
        latencyMs = ml.latencyMs;
        scanSource = "microlink-metadata";
        usedMetadataFallback = true;
      } else {
        throw new Error(
          "Could not fetch this site from the browser due to strict CORS rules. Click Paste HTML above or Deep Crawl on GitHub Actions for a full scan."
        );
      }
    }
    setPipelineState("html", "done");

    setPipelineState("geo", "active");
    const probePaths = (file) =>
      subpathBase !== parsed.origin ? [`${subpathBase}/${file}`, `${parsed.origin}/${file}`] : [`${parsed.origin}/${file}`];

    async function probeFirst(file) {
      for (const candidate of probePaths(file)) {
        const res = await fetchTextBrowser(candidate, {
          skipRelays: usedMetadataFallback || htmlRes.mode === "direct",
          directTimeoutMs: 4500,
          relayTimeoutMs: 4500,
        });
        if (res.ok && res.text && !/<!doctype html|<html/i.test(res.text.slice(0, 220))) {
          return res.text;
        }
      }
      return "";
    }

    const [robotsTxt, llmsTxt, llmsFullTxt, sitemapXml] = await Promise.all([
      probeFirst("robots.txt"),
      probeFirst("llms.txt"),
      probeFirst("llms-full.txt"),
      probeFirst("sitemap.xml"),
    ]);
    setPipelineState("geo", "done");

    setPipelineState("schema", "active");
    setPipelineState("schema", "done");
    setPipelineState("score", "active");
    const result = scoreHtmlContent(htmlText, targetUrl, {
      robotsTxt,
      llmsTxt,
      llmsFullTxt,
      sitemapXml,
      latencyMs,
      source: scanSource,
    });
    setPipelineState("score", "done");
    return result;
  }

  function buildDemoAuditData() {
    const sampleUrl = "https://pulseforge.dev";
    const desc = "Real-time AI API observability and latency tracing for production LLM teams.";
    const findings = [
      { rule_id: "MKT010", pillar: "Structured Data", severity: "high", points_lost: 11, title: "Missing Schema.org JSON-LD (application/ld+json)", remediation: "Embed Organization, WebSite, SoftwareApplication, and FAQPage JSON-LD." },
      { rule_id: "MKT012", pillar: "Social & Viral Graph", severity: "high", points_lost: 10, title: "Missing OpenGraph metadata (og:title, og:description, og:image)", remediation: "Add og:title, og:description, and a 1200x630 og:image card." },
      { rule_id: "MKT017", pillar: "Launch & Growth", severity: "medium", points_lost: 10, title: "Missing structured launch and programmatic SEO footprint", remediation: "Deploy llms.txt + llms-full.txt across multi-page canonical routes." },
      { rule_id: "MKT006", pillar: "GEO & AI Search", severity: "high", points_lost: 8, title: "Missing /llms.txt AI search index", remediation: "Publish /llms.txt so ChatGPT Search, Perplexity, and Claude cite canonical pages." },
      { rule_id: "MKT002", pillar: "Technical SEO", severity: "high", points_lost: 6, title: "Missing or weak meta description (50-165 chars)", remediation: "Write a 110-155 character meta description stating a concrete outcome." },
      { rule_id: "MKT008", pillar: "GEO & AI Search", severity: "medium", points_lost: 5, title: "Missing robots.txt or explicit AI bot allow directives", remediation: "Allow OAI-SearchBot, GPTBot, ClaudeBot, and PerplexityBot in /robots.txt." },
      { rule_id: "MKT013", pillar: "Social & Viral Graph", severity: "medium", points_lost: 5, title: "Missing X / Twitter summary card metadata", remediation: "Add twitter:card=summary_large_image with title and image." },
      { rule_id: "MKT018", pillar: "Launch & Growth", severity: "low", points_lost: 5, title: "No analytics or conversion attribution hook detected", remediation: "Add Plausible, PostHog, Umami, or gtag." },
      { rule_id: "MKT015", pillar: "CRO & Copy Clarity", severity: "medium", points_lost: 4, title: "AI-slop buzzwords detected (seamlessly, unleash)", remediation: "Replace vague buzzwords with concrete speed, latency, or ROI numbers." },
    ];
    const pillars = [
      { name: "Technical SEO", score: 14, max_score: 20, pct: 70 },
      { name: "GEO & AI Search", score: 7, max_score: 20, pct: 35 },
      { name: "Structured Data", score: 4, max_score: 15, pct: 27 },
      { name: "Social & Viral Graph", score: 0, max_score: 15, pct: 0 },
      { name: "CRO & Copy Clarity", score: 11, max_score: 15, pct: 73 },
      { name: "Launch & Growth", score: 0, max_score: 15, pct: 0 },
    ];
    return {
      source: "interactive-demo",
      target: sampleUrl,
      score: 36,
      grade: "F",
      profile: {
        name: "PulseForge (Interactive Demo)",
        site_url: sampleUrl,
        title_text: "PulseForge | AI API Observability",
        meta_desc_text: "",
        description: desc,
        framework: "Next.js App Router",
        avg_latency_ms: 142,
        routes: ["/", "/docs", "/pricing", "/changelog"],
        schema_types_found: [],
      },
      ai_bot_xray: {
        allowed_bots: [],
        has_llms_txt: false,
        has_llms_full_txt: false,
        has_robots_txt: false,
        ssr_excerpt: "PulseForge seamlessly helps teams unleash next-gen AI API observability across models.",
        schema_types: [],
      },
      pillars,
      findings,
      geo_pack: buildGeoPackFromSignals("PulseForge", sampleUrl, desc, ["/", "/docs", "/pricing", "/changelog"]),
    };
  }

  function buildRadarSvg(pillars) {
    const cx = 120;
    const cy = 104;
    const maxR = 68;
    const n = pillars.length || 6;
    const labels = ["SEO", "GEO / AI", "Schema", "Social", "CRO", "Launch"];
    const rings = [0.33, 0.66, 1].map((f) => {
      const pts = Array.from({ length: n }, (_, i) => {
        const a = (2 * Math.PI * i) / n - Math.PI / 2;
        return `${(cx + maxR * f * Math.cos(a)).toFixed(1)},${(cy + maxR * f * Math.sin(a)).toFixed(1)}`;
      }).join(" ");
      return `<polygon points="${pts}" fill="none" stroke="var(--rule)" stroke-width="1"/>`;
    }).join("");

    const axes = pillars.map((_, i) => {
      const a = (2 * Math.PI * i) / n - Math.PI / 2;
      return `<line x1="${cx}" y1="${cy}" x2="${(cx + maxR * Math.cos(a)).toFixed(1)}" y2="${(cy + maxR * Math.sin(a)).toFixed(1)}" stroke="var(--rule)" stroke-width="1"/>`;
    }).join("");

    const dataPts = [];
    const dots = [];
    const texts = [];
    pillars.forEach((p, i) => {
      const a = (2 * Math.PI * i) / n - Math.PI / 2;
      const ratio = Math.max(0.08, Math.min(1, (p.pct || 0) / 100));
      const x = cx + maxR * ratio * Math.cos(a);
      const y = cy + maxR * ratio * Math.sin(a);
      dataPts.push(`${x.toFixed(1)},${y.toFixed(1)}`);
      dots.push(`<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="3.2" fill="var(--accent-rail)"/>`);
      const lx = cx + (maxR + 18) * Math.cos(a);
      const ly = cy + (maxR + 14) * Math.sin(a);
      const anchor = Math.cos(a) > 0.25 ? "start" : Math.cos(a) < -0.25 ? "end" : "middle";
      texts.push(`<text x="${lx.toFixed(1)}" y="${ly.toFixed(1)}" text-anchor="${anchor}" dominant-baseline="middle" fill="var(--text-55)" font-size="10.5" font-weight="600">${labels[i] || p.name}</text>`);
    });

    return `<svg viewBox="0 0 240 208" width="230" height="198" role="img" aria-label="Six pillar radar">${rings}${axes}<polygon points="${dataPts.join(" ")}" fill="var(--accent-light)" stroke="var(--accent-rail)" stroke-width="2"/>${dots.join("")}${texts.join("")}</svg>`;
  }

  function renderResults(container, data) {
    const score = Number(data.score || 0);
    const grade = data.grade || gradeFor(score);
    const circ = 289.03;
    const offset = (circ * (1 - score / 100)).toFixed(2);
    const tone = score >= 80 ? "var(--accent-rail)" : score >= 55 ? "var(--warn-ink)" : "var(--bad-ink)";
    const prof = data.profile || {};
    const xray = data.ai_bot_xray || {};
    const findings = data.findings || [];
    const pillars = data.pillars || [];
    const geoPack = data.geo_pack || {};
    const packKeys = Object.keys(geoPack).filter((k) => ["llms.txt", "robots.txt", "SEO_SCHEMA.jsonld", "HEAD_TAGS.html", "sitemap.xml"].includes(k));
    const firstKey = packKeys[0] || "llms.txt";

    const sourceBadge =
      data.source === "interactive-demo"
        ? "Interactive Sample (Check fixes below)"
        : data.source === "pasted-html"
        ? "Instant HTML Audit (Zero Network)"
        : data.source === "microlink-metadata"
        ? "Live Metadata Scan (Strict CORS)"
        : data.source === "browser-direct"
        ? "Live Direct Scan"
        : data.source === "browser-live-scan"
        ? "Live Browser Scan"
        : "Live Local Python API";

    const pillarHtml = pillars
      .map(
        (p) => `
      <div class="ls-pillar">
        <div class="ls-pillar-head">
          <span>${esc(p.name)}</span>
          <span class="mono-num">${p.score}/${p.max_score}</span>
        </div>
        <div class="ls-track"><div class="ls-fill" style="width:${Math.max(4, p.pct)}%"></div></div>
      </div>`
      )
      .join("");

    const findingsHtml = findings.length
      ? findings
          .map(
            (f) => `
        <label class="ls-finding" data-pts="${f.points_lost}">
          <input type="checkbox" class="ls-sim-cb" data-pts="${f.points_lost}" />
          <div class="ls-finding-body">
            <div class="ls-finding-top">
              <span class="ls-sev ls-sev-${esc(f.severity)}">${esc(f.severity)}</span>
              <span class="mono-num">${esc(f.rule_id)}</span>
              <span class="ls-pts mono-num">+${f.points_lost} pts</span>
            </div>
            <strong>${esc(f.title)}</strong>
            <p>${esc(f.remediation)}</p>
          </div>
        </label>`
          )
          .join("")
      : `<div class="ls-pass">All 18 SEO, GEO, Schema, Social, CRO, and Launch checks passed cleanly.</div>`;

    const allowedSet = new Set(xray.allowed_bots || []);
    const botsHtml = AI_BOTS.map((bot) => {
      const ok = allowedSet.has(bot);
      return `<span class="ls-bot-pill ${ok ? "allowed" : "missing"}">${esc(bot)}: ${ok ? "Allowed" : "Missing"}</span>`;
    }).join("");

    const schemaHtml = (xray.schema_types || prof.schema_types_found || []).length
      ? (xray.schema_types || prof.schema_types_found).map((t) => `<span class="ls-schema-pill">${esc(t)}</span>`).join("")
      : `<span class="muted-sm">No JSON-LD @type entities detected in SSR HTML.</span>`;

    const fileButtons = packKeys
      .map(
        (key, idx) =>
          `<button type="button" class="chip-btn${idx === 0 ? " active" : ""}" data-ls-file="${esc(key)}">${esc(key)}</button>`
      )
      .join("");

    container.innerHTML = `
      <div class="ls-result-shell">
        <div class="ls-overview-grid">
          <div class="ls-score-block">
            <div class="ls-gauge-box">
              <svg viewBox="0 0 108 108" width="108" height="108" role="img" aria-label="Score ${score} out of 100">
                <circle cx="54" cy="54" r="46" fill="none" stroke="var(--rule)" stroke-width="9" />
                <circle id="ls-gauge-arc" cx="54" cy="54" r="46" fill="none" stroke="${tone}" stroke-width="9"
                  stroke-linecap="round" stroke-dasharray="${circ}" stroke-dashoffset="${offset}" transform="rotate(-90 54 54)" />
              </svg>
              <div class="ls-gauge-val">
                <strong id="ls-score-num" class="mono-num">${score}</strong>
                <span id="ls-score-grade">Grade ${esc(grade)}</span>
              </div>
            </div>
            <div class="ls-meta">
              <div class="ls-source-row">
                <span class="tag-soft">${esc(sourceBadge)}</span>
                <span class="mono-num muted-sm">${prof.avg_latency_ms || 0} ms</span>
              </div>
              <h3>${esc(prof.name || data.target)}</h3>
              <p class="ls-desc">${esc((prof.description || "").slice(0, 150))}</p>
              <div class="ls-actions-inline">
                <a class="action-mini" href="${esc(ghDeepAuditUrl(data.target))}" target="_blank" rel="noopener noreferrer">Run Full Python Crawl on GitHub Actions</a>
              </div>
            </div>
          </div>

          <div class="ls-radar-block">
            ${buildRadarSvg(pillars)}
          </div>

          <div class="ls-pillars-block">
            <div class="ls-card-head">
              <strong>6-Pillar Breakdown</strong>
              <span class="mono-num muted-sm">${findings.length} open</span>
            </div>
            ${pillarHtml}
          </div>
        </div>

        <div class="ls-tabs" role="tablist">
          <button type="button" class="ls-tab active" role="tab" aria-selected="true" data-ls-tab="fixes">Fix Simulator (${findings.length})</button>
          <button type="button" class="ls-tab" role="tab" aria-selected="false" data-ls-tab="xray">AI Bot X-Ray &amp; SERP</button>
          <button type="button" class="ls-tab" role="tab" aria-selected="false" data-ls-tab="pack">Generated Deploy Pack</button>
        </div>

        <div class="ls-pane active" data-ls-pane="fixes">
          ${findings.length ? `<div class="ls-sim-bar">
            <span>Check off fixes below to simulate your score jump before editing code:</span>
            <div class="ls-sim-actions">
              <button type="button" class="action-mini" id="ls-sim-all">Select All</button>
              <strong id="ls-sim-readout" class="mono-num">Projected: ${score}/100 (Grade ${esc(grade)})</strong>
            </div>
          </div>` : ""}
          <div class="ls-findings-list">${findingsHtml}</div>
        </div>

        <div class="ls-pane" data-ls-pane="xray">
          <div class="ls-xray-grid">
            <div class="ls-xray-section">
              <h4>Google Search Preview</h4>
              <div class="ls-serp-url">${esc(String(prof.site_url || data.target).replace(/^https?:\/\//, ""))}</div>
              <div class="ls-serp-title">${esc(prof.title_text || prof.name || data.target)}</div>
              <p class="ls-serp-desc">${esc((prof.meta_desc_text || prof.description || "").slice(0, 160))}</p>
              <h4 style="margin-top:1rem;">Detected Schema.org Entities</h4>
              <div class="ls-bot-row">${schemaHtml}</div>
            </div>
            <div class="ls-xray-section">
              <h4>AI Crawler Access (/robots.txt)</h4>
              <div class="ls-bot-row">${botsHtml}</div>
              <h4 style="margin-top:1rem;">SSR Text Seen Without JavaScript</h4>
              <div class="ls-ssr-excerpt">${esc(xray.ssr_excerpt || prof.description || "No text excerpt captured.")}</div>
            </div>
          </div>
        </div>

        <div class="ls-pane" data-ls-pane="pack">
          <div class="code-toolbar">
            <div class="ls-bot-row">${fileButtons}</div>
            <div class="gen-actions">
              <button type="button" class="action-mini" id="ls-copy-file">Copy File</button>
              <button type="button" class="action-mini" id="ls-dl-file">Download</button>
            </div>
          </div>
          <pre class="code-block" id="ls-pack-code">${esc(geoPack[firstKey] || "")}</pre>
        </div>
      </div>
    `;

    // Tabs
    container.querySelectorAll("[data-ls-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = btn.getAttribute("data-ls-tab");
        container.querySelectorAll("[data-ls-tab]").forEach((b) => {
          const active = b === btn;
          b.classList.toggle("active", active);
          b.setAttribute("aria-selected", String(active));
        });
        container.querySelectorAll("[data-ls-pane]").forEach((p) => {
          p.classList.toggle("active", p.getAttribute("data-ls-pane") === target);
        });
      });
    });

    // What-If Simulator
    const updateSim = () => {
      let bonus = 0;
      container.querySelectorAll(".ls-sim-cb").forEach((cb) => {
        const row = cb.closest(".ls-finding");
        if (cb.checked) {
          bonus += Number(cb.getAttribute("data-pts") || 0);
          if (row) row.classList.add("simulated");
        } else if (row) {
          row.classList.remove("simulated");
        }
      });
      const proj = Math.min(100, score + bonus);
      const projGrade = gradeFor(proj);
      const readout = container.querySelector("#ls-sim-readout");
      if (readout) readout.textContent = `Projected: ${proj}/100 (Grade ${projGrade})`;
      const arc = container.querySelector("#ls-gauge-arc");
      if (arc) {
        arc.style.strokeDashoffset = (circ * (1 - proj / 100)).toFixed(2);
        arc.style.stroke = proj >= 80 ? "var(--accent-rail)" : proj >= 55 ? "var(--warn-ink)" : "var(--bad-ink)";
      }
      const numEl = container.querySelector("#ls-score-num");
      const gradeEl = container.querySelector("#ls-score-grade");
      if (numEl) numEl.textContent = String(proj);
      if (gradeEl) gradeEl.textContent = `Grade ${projGrade}`;
    };

    container.querySelectorAll(".ls-sim-cb").forEach((cb) => cb.addEventListener("change", updateSim));
    const simAllBtn = container.querySelector("#ls-sim-all");
    if (simAllBtn) {
      simAllBtn.addEventListener("click", () => {
        const cbs = Array.from(container.querySelectorAll(".ls-sim-cb"));
        const allChecked = cbs.every((c) => c.checked);
        cbs.forEach((c) => {
          c.checked = !allChecked;
        });
        simAllBtn.textContent = allChecked ? "Select All" : "Reset";
        updateSim();
      });
    }

    // Deploy pack viewer
    let activeFile = firstKey;
    const codeEl = container.querySelector("#ls-pack-code");
    container.querySelectorAll("[data-ls-file]").forEach((btn) => {
      btn.addEventListener("click", () => {
        activeFile = btn.getAttribute("data-ls-file") || firstKey;
        container.querySelectorAll("[data-ls-file]").forEach((b) => b.classList.toggle("active", b === btn));
        if (codeEl) codeEl.textContent = geoPack[activeFile] || "";
      });
    });

    const copyBtn = container.querySelector("#ls-copy-file");
    if (copyBtn) copyBtn.addEventListener("click", () => copyText(geoPack[activeFile] || "", `Copied ${activeFile}`));
    const dlBtn = container.querySelector("#ls-dl-file");
    if (dlBtn) dlBtn.addEventListener("click", () => downloadFile(activeFile, geoPack[activeFile] || ""));
  }

  function initWorkbenchModes() {
    const modeBtns = document.querySelectorAll("[data-wb-mode]");
    const panels = document.querySelectorAll("[data-wb-panel]");
    modeBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = btn.getAttribute("data-wb-mode");
        modeBtns.forEach((b) => {
          const on = b === btn;
          b.classList.toggle("active", on);
          b.setAttribute("aria-selected", String(on));
        });
        panels.forEach((p) => {
          const on = p.getAttribute("data-wb-panel") === target;
          p.classList.toggle("active", on);
          p.hidden = !on;
        });
      });
    });
  }

  function initCopyGrader() {
    const input = document.getElementById("hp-copy-input");
    const overallEl = document.getElementById("hp-copy-overall");
    const verdictEl = document.getElementById("hp-copy-verdict");
    const metersEl = document.getElementById("hp-copy-meters");
    const pillsEl = document.getElementById("hp-slop-pills");
    const rewriteEl = document.getElementById("hp-copy-rewrite-text");
    const copyBtn = document.getElementById("hp-copy-rewrite-btn");
    if (!input || !overallEl || !metersEl) return;

    const presets = {
      slop: "Our revolutionary next-gen platform seamlessly empowers teams to unleash world-class synergy across their workflow.",
      sharp: "Cut CI build times by 68% with zero config. Trusted by 1,200 engineering teams under MIT License. Start free in 30 seconds.",
      saas: "Automate customer onboarding in 2 minutes instead of 3 days. SOC2 verified with 99.95% uptime. Book a demo today.",
    };
    if (!input.value.trim()) {
      input.value = presets.slop;
    }

    const evaluate = () => {
      const text = input.value.trim();
      const words = text ? text.split(/\s+/).filter(Boolean) : [];
      const sentences = text.split(/[.!?]+/).filter((s) => s.trim());
      const avgWords = words.length / Math.max(1, sentences.length);
      const lower = text.toLowerCase();
      const foundSlop = SLOP_WORDS.filter((w) => new RegExp(`\\b${w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`, "i").test(lower));
      const hasCta = CTA_RE.test(text);
      const proofs = (text.match(PROOF_RE) || []).length;
      const hasNum = /\b\d+/.test(text);

      const clarity = Math.max(15, Math.min(100, 88 - (avgWords > 24 ? 18 : 0) - (words.length < 6 ? 25 : 0) - Math.min(36, foundSlop.length * 12)));
      const cta = hasCta ? 95 : 30;
      const proof = Math.min(100, 35 + proofs * 22 + (hasNum ? 15 : 0));
      const antiSlop = Math.max(0, 100 - foundSlop.length * 22);
      const overall = Math.round(clarity * 0.3 + cta * 0.25 + proof * 0.25 + antiSlop * 0.2);

      overallEl.textContent = String(overall);
      overallEl.style.color = overall >= 80 ? "var(--accent-rail)" : overall >= 55 ? "var(--warn-ink)" : "var(--bad-ink)";
      verdictEl.textContent =
        overall >= 82
          ? "Sharp, specific, conversion-ready copy"
          : foundSlop.length
          ? `Found ${foundSlop.length} AI-slop buzzword${foundSlop.length > 1 ? "s" : ""}`
          : !hasCta
          ? "Add a direct action CTA and concrete numbers"
          : "Add concrete proof metrics to boost trust";

      const metrics = [
        ["Clarity", clarity],
        ["CTA Strength", cta],
        ["Proof Density", proof],
        ["Anti-Slop", antiSlop],
      ];
      metersEl.innerHTML = metrics
        .map(
          ([lbl, val]) => `
        <div class="ls-pillar">
          <div class="ls-pillar-head"><span>${lbl}</span><span class="mono-num">${val}/100</span></div>
          <div class="ls-track"><div class="ls-fill" style="width:${Math.max(4, val)}%"></div></div>
        </div>`
        )
        .join("");

      pillsEl.innerHTML = foundSlop.length
        ? `<span class="muted-sm">Flagged buzzwords:</span> ` + foundSlop.map((w) => `<span class="slop-hit">${esc(w)}</span>`).join("")
        : `<span class="slop-clean">Zero AI-slop buzzwords detected.</span>`;

      const cleaned = foundSlop.reduce(
        (acc, w) => acc.replace(new RegExp(`\\b${w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`, "gi"), ""),
        text
      ).replace(/\s{2,}/g, " ").replace(/\s+([.,!?])/g, "$1").trim();
      const baseSentence = cleaned.length >= 16 ? cleaned.replace(/[.!?]+$/, "") : "Replace manual setup with 1 deterministic workflow";
      const proofSuffix = hasNum ? "" : " in under 60 seconds with 0 extra config";
      const ctaSuffix = hasCta ? "." : ". Start free today.";
      rewriteEl.textContent = `${baseSentence}${proofSuffix}${ctaSuffix}`;
    };

    input.addEventListener("input", evaluate);
    document.querySelectorAll("[data-copy-preset]").forEach((btn) => {
      btn.addEventListener("click", () => {
        input.value = presets[btn.getAttribute("data-copy-preset")] || presets.sharp;
        evaluate();
      });
    });
    if (copyBtn) copyBtn.addEventListener("click", () => copyText(rewriteEl.textContent || "", "Copied rewrite"));
    evaluate();
  }

  function initAssetBuilder() {
    const nameEl = document.getElementById("hp-gen-name");
    const urlEl = document.getElementById("hp-gen-url");
    const descEl = document.getElementById("hp-gen-desc");
    const previewEl = document.getElementById("hp-gen-preview");
    const copyBtn = document.getElementById("hp-gen-copy");
    const dlBtn = document.getElementById("hp-gen-dl");
    if (!nameEl || !urlEl || !descEl || !previewEl) return;

    let activeFile = "llms.txt";
    let currentPack = {};

    const rebuild = () => {
      currentPack = buildGeoPackFromSignals(
        nameEl.value.trim() || "Your Product",
        urlEl.value.trim() || "https://example.com",
        descEl.value.trim() || "Fast, reliable software built for modern teams.",
        ["/", "/docs", "/pricing"]
      );
      previewEl.textContent = currentPack[activeFile] || "";
    };

    [nameEl, urlEl, descEl].forEach((el) => el.addEventListener("input", rebuild));
    document.querySelectorAll("[data-hp-genfile]").forEach((btn) => {
      btn.addEventListener("click", () => {
        activeFile = btn.getAttribute("data-hp-genfile") || "llms.txt";
        document.querySelectorAll("[data-hp-genfile]").forEach((b) => b.classList.toggle("active", b === btn));
        previewEl.textContent = currentPack[activeFile] || "";
      });
    });
    if (copyBtn) copyBtn.addEventListener("click", () => copyText(currentPack[activeFile] || "", `Copied ${activeFile}`));
    if (dlBtn) dlBtn.addEventListener("click", () => downloadFile(activeFile, currentPack[activeFile] || ""));
    rebuild();
  }

  function initInstallStrip() {
    const cmdEl = document.getElementById("install-cmd-text");
    const copyBtn = document.getElementById("install-cmd-copy");
    if (!cmdEl) return;

    document.querySelectorAll("[data-inst]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.getAttribute("data-inst");
        document.querySelectorAll("[data-inst]").forEach((b) => {
          const on = b === btn;
          b.classList.toggle("active", on);
          b.setAttribute("aria-selected", String(on));
        });
        cmdEl.textContent = INSTALL_CMDS[key] || INSTALL_CMDS.cli;
      });
    });
    if (copyBtn) copyBtn.addEventListener("click", () => copyText(cmdEl.textContent || "", "Command copied"));
  }

  function initRubricExplorer() {
    const filters = document.getElementById("hp-rubric-filters");
    const list = document.getElementById("hp-rubric-list");
    if (!filters || !list) return;

    const renderList = (pillar) => {
      const items = pillar === "all" ? RULES : RULES.filter((r) => r[1] === pillar);
      list.innerHTML = items
        .map(
          ([id, pil, sev, pts, title, fix]) => `
        <div class="rubric-row">
          <div class="rubric-row-meta">
            <span class="mono-num rubric-id">${id}</span>
            <span class="ls-sev ls-sev-${sev}">${sev}</span>
            <span class="mono-num rubric-pts">${pts} pts</span>
          </div>
          <div class="rubric-row-main">
            <strong>${esc(title)}</strong>
            <span class="muted-sm">${esc(fix)}</span>
          </div>
        </div>`
        )
        .join("");
    };

    filters.querySelectorAll("[data-rpillar]").forEach((btn) => {
      btn.addEventListener("click", () => {
        filters.querySelectorAll("[data-rpillar]").forEach((b) => b.classList.toggle("active", b === btn));
        renderList(btn.getAttribute("data-rpillar") || "all");
      });
    });
    renderList("all");
  }

  function initScanner() {
    const form = document.getElementById("live-scan-form");
    const input = document.getElementById("live-scan-url");
    const submitBtn = document.getElementById("live-scan-btn");
    const statusEl = document.getElementById("live-scan-status");
    const resultEl = document.getElementById("live-scan-result");
    const ghLink = document.getElementById("gh-deep-audit-link");
    const demoBtn = document.getElementById("load-interactive-demo");
    const pasteToggle = document.getElementById("toggle-paste-html");
    const pasteBox = document.getElementById("paste-html-box");
    const pasteInput = document.getElementById("paste-html-input");
    const pasteRunBtn = document.getElementById("paste-html-run");
    const pasteSampleBtn = document.getElementById("paste-html-sample");
    if (!form || !input || !submitBtn || !statusEl || !resultEl) return;

    const updateGhLink = () => {
      if (!ghLink) return;
      const val = input.value.trim();
      ghLink.href = ghDeepAuditUrl(val && /^https?:\/\//i.test(val) ? val : val ? `https://${val}` : "");
    };
    input.addEventListener("input", updateGhLink);

    if (pasteToggle && pasteBox) {
      pasteToggle.addEventListener("click", () => {
        const nextOpen = pasteBox.hidden;
        pasteBox.hidden = !nextOpen;
        pasteToggle.classList.toggle("active", nextOpen);
        pasteToggle.setAttribute("aria-expanded", String(nextOpen));
        if (nextOpen && pasteInput) pasteInput.focus();
      });
    }

    if (pasteSampleBtn && pasteInput) {
      pasteSampleBtn.addEventListener("click", () => {
        pasteInput.value = `<!doctype html>
<html lang="en">
  <head>
    <title>Acme Cloud | Deploy Postgres in 3 Seconds</title>
    <meta name="description" content="Deploy managed Postgres databases in 3 seconds with automatic backups and zero cold starts." />
    <link rel="canonical" href="https://acme.dev/" />
    <meta property="og:title" content="Acme Cloud" />
    <meta name="twitter:card" content="summary_large_image" />
  </head>
  <body>
    <h1>Deploy Postgres in 3 seconds.</h1>
    <p>Trusted by 1,400 teams with 99.99% uptime. Start free in 30 seconds.</p>
  </body>
</html>`;
        pasteInput.focus();
      });
    }

    if (pasteRunBtn && pasteInput) {
      pasteRunBtn.addEventListener("click", () => {
        const rawHtml = pasteInput.value.trim();
        if (!rawHtml) {
          statusEl.hidden = false;
          statusEl.className = "ls-status is-error";
          statusEl.textContent = "Paste HTML markup first, or click Load Sample HTML.";
          return;
        }
        statusEl.hidden = true;
        const pipe = document.getElementById("live-scan-pipeline");
        if (pipe) pipe.hidden = true;
        let urlForScore = "https://pasted-page.example/";
        try {
          if (input.value.trim()) urlForScore = normalizeTargetUrl(input.value.trim());
        } catch {
          // keep fallback URL
        }
        const data = scoreHtmlContent(rawHtml, urlForScore, {
          source: "pasted-html",
          framework: "Pasted HTML",
          latencyMs: 1,
        });
        renderResults(resultEl, data);
      });
    }

    async function executeScan(rawUrl) {
      let target;
      try {
        target = normalizeTargetUrl(rawUrl);
      } catch (err) {
        statusEl.hidden = false;
        statusEl.className = "ls-status is-error";
        statusEl.textContent = err.message;
        return;
      }

      input.value = target;
      updateGhLink();
      submitBtn.disabled = true;
      submitBtn.textContent = "Scanning...";
      statusEl.hidden = true;
      resetPipeline();
      resultEl.innerHTML = "";

      try {
        let data = await tryLocalServeApi(target);
        if (!data) {
          data = await scanInBrowser(target);
        } else {
          ["html", "geo", "schema", "score"].forEach((s) => setPipelineState(s, "done"));
        }
        renderResults(resultEl, data);
      } catch (err) {
        statusEl.hidden = false;
        statusEl.className = "ls-status is-error";
        statusEl.textContent = err.message || "Scan failed for this URL.";
      } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = "Scan URL Free";
      }
    }

    form.addEventListener("submit", (e) => {
      e.preventDefault();
      executeScan(input.value);
    });

    document.querySelectorAll("[data-scan-sample]").forEach((chip) => {
      chip.addEventListener("click", () => {
        executeScan(chip.getAttribute("data-scan-sample") || "");
      });
    });

    if (demoBtn) {
      demoBtn.addEventListener("click", () => {
        statusEl.hidden = true;
        const pipe = document.getElementById("live-scan-pipeline");
        if (pipe) pipe.hidden = true;
        input.value = "https://pulseforge.dev";
        updateGhLink();
        renderResults(resultEl, buildDemoAuditData());
      });
    }

    // Load interactive sample immediately so the homepage feels alive on first paint
    renderResults(resultEl, buildDemoAuditData());
  }

  document.addEventListener("DOMContentLoaded", () => {
    initWorkbenchModes();
    initScanner();
    initCopyGrader();
    initAssetBuilder();
    initInstallStrip();
    initRubricExplorer();
  });
})();
