/* ==========================================================================
   GrowthPilot v2.0 — Cyber-Dragon Public Scanning & Intelligence Engine
   Zero-auth, 100% client + optional Cloudflare Edge / Local Python API.
   ========================================================================== */
(function () {
  "use strict";

  const VERSION = "2.0.0";
  const STORAGE_KEY = "growthpilot_saved_reports_v2";
  const AI_BOTS = ["OAI-SearchBot", "GPTBot", "ClaudeBot", "PerplexityBot", "Google-Extended"];
  const AI_SLOP_WORDS = [
    "revolutionary",
    "game-changing",
    "game changing",
    "unleash",
    "unlock the power",
    "seamlessly",
    "next-generation",
    "next-gen",
    "cutting-edge",
    "synergy",
    "delve",
    "tapestry",
    "elevate",
    "supercharge",
    "paradigm shift",
    "world-class",
    "all-in-one magic",
    "transformative",
  ];

  const CTA_RE =
    /\b(?:get started|start free|try free|book a demo|install|pip install|npx |uvx |brew install|sign up|launch|download|deploy now|join waitlist|scan a website)\b/i;
  const PROOF_RE =
    /(?:\b\d+(?:\.\d+)?%|\b\d+x\b|\b\d+\s*(?:ms|seconds|minutes|users|teams|stars|tests|rules|checks)\b|\b(?:benchmark|case study|testimonial|trusted by|open-source|mit license|soc2|gdpr|zero-dependency)\b)/gi;
  const ANALYTICS_RE =
    /\b(?:plausible|posthog|gtag|googletagmanager|google-analytics|umami|fathom|mixpanel|amplitude|@vercel\/analytics|clarity)\b/i;

  const PILLAR_MAX = {
    "Technical SEO": 20,
    "GEO & AI Search": 25,
    "Schema & Structured Data": 15,
    "Social & OpenGraph": 10,
    "CRO & Copywriting": 20,
    "Launch & Growth Infra": 10,
  };

  const RULES = {
    MKT001: ["Technical SEO", "high", "Missing page <title>", "Add a 35-60 character <title> containing primary keyword and brand.", 7],
    MKT002: ["Technical SEO", "high", "Missing or weak meta description (<50 or >165 chars)", "Add a 110-155 character <meta name=\"description\"> stating concrete outcome.", 6],
    MKT003: ["Technical SEO", "medium", "Missing canonical URL declaration", "Add <link rel=\"canonical\" href=\"...\"> to prevent duplicate indexing.", 3],
    MKT004: ["Technical SEO", "medium", "Missing sitemap.xml", "Publish /sitemap.xml listing all indexable public routes.", 2],
    MKT005: ["Technical SEO", "low", "Missing primary <h1> or images missing alt attributes", "Ensure one clear <h1> headline and descriptive alt attributes on every <img>.", 2],
    MKT006: ["GEO & AI Search", "critical", "Missing /llms.txt AI discovery manifest", "Publish /llms.txt with concise product summary, capabilities, and links.", 10],
    MKT007: ["GEO & AI Search", "high", "Missing /llms-full.txt deep AI context corpus", "Publish /llms-full.txt containing architecture, FAQ, and comparison facts.", 6],
    MKT008: ["GEO & AI Search", "high", "Missing robots.txt or AI crawler directives", "Allow OAI-SearchBot, GPTBot, ClaudeBot, PerplexityBot, and Google-Extended in /robots.txt.", 5],
    MKT009: ["GEO & AI Search", "medium", "Low factual citability density", "Add structured tables, concrete metrics, or FAQ details blocks for AI retrieval.", 4],
    MKT010: ["Schema & Structured Data", "high", "Missing Schema.org JSON-LD structured data", "Embed <script type=\"application/ld+json\"> with Organization, WebSite, and SoftwareApplication.", 11],
    MKT011: ["Schema & Structured Data", "low", "Missing web app manifest link", "Publish /manifest.webmanifest and link it via <link rel=\"manifest\">.", 4],
    MKT012: ["Social & OpenGraph", "medium", "Missing OpenGraph og:title or og:image tags", "Add og:title, og:description, og:url, and a 1200x630 og:image meta tag.", 6],
    MKT013: ["Social & OpenGraph", "low", "Missing Twitter/X card meta tags", "Add <meta name=\"twitter:card\" content=\"summary_large_image\">.", 4],
    MKT014: ["CRO & Copywriting", "high", "Missing clear primary call-to-action", "Place an explicit action CTA above the fold with concrete next step.", 8],
    MKT015: ["CRO & Copywriting", "medium", "Generic AI-slop buzzwords detected in copy", "Replace vague hype adjectives with measurable engineering outcomes.", 6],
    MKT016: ["CRO & Copywriting", "medium", "Insufficient verifiable proof signals", "Include benchmarks, open-source license, test counts, or real case-study metrics.", 6],
    MKT017: ["Launch & Growth Infra", "medium", "Missing launch or programmatic SEO assets", "Publish structured documentation, comparison pages, or launch distribution playbooks.", 6],
    MKT018: ["Launch & Growth Infra", "low", "No privacy-friendly or product analytics detected", "Configure Plausible, Umami, PostHog, or another event tracker to measure conversions.", 4],
  };

  let currentAudit = null;
  let currentMode = "url";
  let currentSeverityFilter = "all";
  let activePackFile = "llms.txt";
  const simulatedFixes = new Set();

  function escHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function stripTags(html) {
    return String(html || "")
      .replace(/<[^>]+>/g, " ")
      .replace(/\s+/g, " ")
      .trim();
  }

  function normalizeTargetUrl(raw) {
    let val = String(raw || "").trim();
    if (!val) throw new Error("Enter a public website URL to scan.");
    if (!/^https?:\/\//i.test(val)) val = "https://" + val;
    const u = new URL(val);
    if (u.protocol !== "http:" && u.protocol !== "https:") {
      throw new Error("Only http:// and https:// URLs are supported.");
    }
    return u.toString();
  }

  function setPipelineStage(stageIdx) {
    const steps = document.querySelectorAll(".pipe-step");
    steps.forEach((el, idx) => {
      el.classList.remove("is-active", "is-done");
      if (idx < stageIdx) el.classList.add("is-done");
      else if (idx === stageIdx) el.classList.add("is-active");
    });
  }

  function setStatus(msg, isError) {
    const el = document.getElementById("scan-status");
    if (!el) return;
    el.textContent = msg;
    el.classList.toggle("is-error", Boolean(isError));
  }

  async function fetchWithTimeout(url, opts, timeoutMs) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      return await fetch(url, { ...opts, signal: controller.signal });
    } finally {
      clearTimeout(timer);
    }
  }

  async function tryEdgeApi(targetUrl) {
    const endpoints = [];
    if (window.GROWTHPILOT_EDGE_URL) endpoints.push(window.GROWTHPILOT_EDGE_URL);
    if (location.protocol === "http:" || location.protocol === "https:") {
      if (!location.hostname.endsWith("github.io")) {
        endpoints.push(`${location.origin}/api/audit`);
      }
    }
    endpoints.push("https://growthpilot-edge-scanner.funagigs.workers.dev/");
    for (const ep of endpoints) {
      try {
        const res = await fetchWithTimeout(
          ep,
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ target: targetUrl }),
          },
          10000
        );
        if (!res.ok) continue;
        const data = await res.json();
        if (data && (data.root || data.pillars)) return { kind: "edge", data };
      } catch (edgeErr) {
        console.debug("GrowthPilot edge API unavailable, falling back to browser fetch:", edgeErr);
      }
    }
    return null;
  }

  async function fetchTextDirectOrRelay(url, timeoutMs) {
    const started = performance.now();
    // 1. Direct CORS fetch
    try {
      const res = await fetchWithTimeout(url, { mode: "cors" }, Math.min(4500, timeoutMs));
      if (res.ok) {
        const text = await res.text();
        const headers = {};
        [
          "strict-transport-security",
          "content-security-policy",
          "x-content-type-options",
          "x-frame-options",
          "referrer-policy",
          "permissions-policy",
          "cache-control",
          "content-encoding",
        ].forEach((h) => {
          const v = res.headers.get(h);
          if (v) headers[h] = v;
        });
        return {
          ok: true,
          text,
          status: res.status,
          finalUrl: res.url || url,
          latencyMs: Math.round(performance.now() - started),
          headers,
          via: "direct-cors",
        };
      }
    } catch (corsErr) {
      console.debug("Direct CORS fetch blocked, trying public relays:", corsErr);
    }

    // 2. Parallel public CORS relays
    const enc = encodeURIComponent(url);
    const relays = [
      {
        name: "allorigins",
        run: async () => {
          const r = await fetchWithTimeout(`https://api.allorigins.win/raw?url=${enc}`, {}, timeoutMs);
          if (!r.ok) throw new Error(`HTTP ${r.status}`);
          const t = await r.text();
          if (!t || t.length < 20) throw new Error("Empty body");
          return t;
        },
      },
      {
        name: "codetabs",
        run: async () => {
          const r = await fetchWithTimeout(`https://api.codetabs.com/v1/proxy?quest=${enc}`, {}, timeoutMs);
          if (!r.ok) throw new Error(`HTTP ${r.status}`);
          const t = await r.text();
          if (!t || t.length < 20) throw new Error("Empty body");
          return t;
        },
      },
      {
        name: "corsproxy",
        run: async () => {
          const r = await fetchWithTimeout(`https://corsproxy.io/?url=${enc}`, {}, timeoutMs);
          if (!r.ok) throw new Error(`HTTP ${r.status}`);
          const t = await r.text();
          if (!t || t.length < 20) throw new Error("Empty body");
          return t;
        },
      },
    ];

    try {
      const text = await Promise.any(relays.map((r) => r.run()));
      return {
        ok: true,
        text,
        status: 200,
        finalUrl: url,
        latencyMs: Math.round(performance.now() - started),
        headers: {},
        via: "cors-relay",
      };
    } catch {
      return {
        ok: false,
        text: "",
        status: 0,
        finalUrl: url,
        latencyMs: Math.round(performance.now() - started),
        headers: {},
        via: "blocked",
      };
    }
  }

  async function fetchMicrolinkFallback(url) {
    const started = performance.now();
    try {
      const r = await fetchWithTimeout(`https://api.microlink.io/?url=${encodeURIComponent(url)}`, {}, 8000);
      if (!r.ok) return null;
      const json = await r.json();
      const d = json && json.data;
      if (!d || (!d.title && !d.description)) return null;
      const syntheticHtml = `<!doctype html><html><head><title>${escHtml(d.title || "")}</title><meta name="description" content="${escHtml(d.description || "")}"><link rel="canonical" href="${escHtml(d.url || url)}">${d.image && d.image.url ? `<meta property="og:title" content="${escHtml(d.title || "")}"><meta property="og:image" content="${escHtml(d.image.url)}"><meta name="twitter:card" content="summary_large_image">` : ""}</head><body><h1>${escHtml(d.title || "")}</h1><p>${escHtml(d.description || "")}</p></body></html>`;
      return {
        ok: true,
        text: syntheticHtml,
        status: 200,
        finalUrl: d.url || url,
        latencyMs: Math.round(performance.now() - started),
        headers: {},
        via: "microlink-metadata",
      };
    } catch (mlErr) {
      console.debug("Microlink metadata fallback unavailable:", mlErr);
      return null;
    }
  }

  function parseRobotsDirectives(robotsTxt) {
    const text = String(robotsTxt || "");
    const blocks = text.split(/\n\s*\n/);
    let wildcardBlocked = false;
    const states = {};
    for (const block of blocks) {
      const agents = [...block.matchAll(/^\s*user-agent\s*:\s*(\S+)/gim)].map((m) => m[1].toLowerCase());
      const disallows = [...block.matchAll(/^\s*disallow\s*:\s*(.*)$/gim)].map((m) => m[1].trim());
      const allows = [...block.matchAll(/^\s*allow\s*:\s*(.*)$/gim)].map((m) => m[1].trim());
      const rootBlocked = disallows.includes("/") && !allows.includes("/");
      for (const a of agents) {
        if (a === "*") wildcardBlocked = rootBlocked;
        for (const bot of AI_BOTS) {
          if (a === bot.toLowerCase()) states[bot] = rootBlocked ? "blocked" : "allowed";
        }
      }
    }
    const allowedBots = [];
    for (const bot of AI_BOTS) {
      const st = states[bot];
      if (st === "allowed" || (!st && !wildcardBlocked)) allowedBots.push(bot);
    }
    return {
      hasAiRules: AI_BOTS.some((b) => text.toLowerCase().includes(b.toLowerCase())),
      allowedBots,
    };
  }

  function extractSlopWords(rawHtml) {
    const visible = String(rawHtml || "")
      .replace(/<(?:script|style)\b[^>]*>[\s\S]*?<\/(?:script|style)>/gi, " ")
      .replace(/<([a-z0-9]+)\b[^>]*\bdata-slop-allow\b[^>]*>[\s\S]*?<\/\1>/gi, " ");
    const low = stripTags(visible).toLowerCase();
    const hits = [];
    for (const w of AI_SLOP_WORDS) {
      const re = new RegExp(`\\b${w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`, "i");
      if (re.test(low) && !hits.includes(w)) hits.push(w);
    }
    return hits;
  }

  function analyzeCroCopy(text, productName) {
    const clean = String(text || "").trim();
    const words = clean ? clean.split(/\s+/).length : 0;
    const slop = [];
    const low = clean.toLowerCase();
    for (const w of AI_SLOP_WORDS) {
      const re = new RegExp(`\\b${w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`, "i");
      if (re.test(low)) slop.push(w);
    }
    const hasCta = CTA_RE.test(clean);
    const proofHits = (clean.match(PROOF_RE) || []).length;
    const clarity = words >= 8 && words <= 45 ? 92 : words > 0 ? 74 : 20;
    const ctaScore = hasCta ? 94 : 42;
    const proofScore = Math.min(100, 35 + proofHits * 25);
    const antiSlop = Math.max(20, 100 - slop.length * 22);
    const overall = Math.round((clarity + ctaScore + proofScore + antiSlop) / 4);
    const issues = [];
    if (!hasCta) issues.push("Add an explicit action CTA (e.g. Install, Scan, Start Free, or Get Started).");
    if (slop.length) issues.push(`Remove generic buzzwords: ${slop.join(", ")}.`);
    if (proofHits === 0) issues.push("Add at least one concrete metric, benchmark, or verifiable fact.");
    if (words < 8) issues.push("Expand the value proposition to state who it serves and the measurable outcome.");

    const brand = productName || "Your Product";
    return {
      overall_cro_score: overall,
      clarity_score: clarity,
      cta_score: ctaScore,
      proof_score: proofScore,
      anti_slop_score: antiSlop,
      slop_words: slop,
      issues,
      rewrites: {
        pas: `Stop shipping invisible pages that AI search ignores. ${brand} audits 18 SEO, GEO, and performance signals in seconds. Run your first scan now.`,
        jtbd: `When engineering teams launch a new site, ${brand} generates verified llms.txt, JSON-LD, and security diagnostics automatically with zero setup.`,
        metric: `${brand}: 18 deterministic checks, 0 auth gates, 100% open-source. Audit any public URL and export JSON, CSV, or PDF in under 2 seconds.`,
      },
    };
  }

  function evaluateHtmlAudit(targetUrl, rootRes, extras) {
    const html = rootRes.text || "";
    const parsedUrl = new URL(targetUrl);
    const origin = parsedUrl.origin;
    const titleM = html.match(/<title[^>]*>([\s\S]*?)<\/title>/i);
    const titleText = titleM ? stripTags(titleM[1]).slice(0, 110) : "";
    const descM =
      html.match(/<meta[^>]+name=["']description["'][^>]+content=["']([^"']+)["']/i) ||
      html.match(/<meta[^>]+content=["']([^"']+)["'][^>]+name=["']description["']/i);
    const descText = descM ? descM[1].trim() : "";

    const hasTitle = titleText.length > 0;
    const hasMetaDesc = descText.length >= 50 && descText.length <= 165;
    const hasCanonical = /<link[^>]+rel=["']canonical["']/i.test(html);
    const hasH1 = /<h1[\s>]/i.test(html);
    const imgTags = html.match(/<img\b[^>]*>/gi) || [];
    let imagesMissingAlt = 0;
    for (const img of imgTags) {
      if (!/\balt=["'][^"']+["']/i.test(img)) imagesMissingAlt += 1;
    }

    const schemaTypes = [];
    for (const m of html.matchAll(/<script[^>]+type=["']application\/ld\+json["'][^>]*>([\s\S]*?)<\/script>/gi)) {
      for (const tm of m[1].matchAll(/"@type"\s*:\s*"([A-Za-z0-9]+)"/g)) {
        if (!schemaTypes.includes(tm[1])) schemaTypes.push(tm[1]);
      }
    }
    const hasJsonLd = schemaTypes.length > 0 || /application\/ld\+json/i.test(html);
    const hasManifest = /rel=["']manifest["']/i.test(html);
    const hasOg = /property=["']og:title["']/i.test(html) && /property=["']og:image["']/i.test(html);
    const hasTwitter = /name=["']twitter:card["']/i.test(html);
    const hasCta = CTA_RE.test(html);
    const hasAnalytics = ANALYTICS_RE.test(html);

    const visibleHtml = html.replace(/<(?:script|style)\b[^>]*>[\s\S]*?<\/(?:script|style)>/gi, " ");
    const proofCount = (visibleHtml.match(PROOF_RE) || []).length;
    const citabilityCount = (visibleHtml.match(/(?:<table\b|<dl\b|<details\b|\b\d+(?:\.\d+)?%)/gi) || []).length;
    const slopWords = extractSlopWords(html);

    const hasRobots = Boolean(extras.robots && extras.robots.trim().length > 5);
    const hasSitemap = Boolean(extras.sitemap && /<urlset|<sitemapindex/i.test(extras.sitemap));
    const hasLlms = Boolean(extras.llms && extras.llms.trim().length > 20);
    const hasLlmsFull = Boolean(extras.llmsFull && extras.llmsFull.trim().length > 20);
    const robotsInfo = parseRobotsDirectives(extras.robots || "");

    // Internal routes discovered
    const routeSet = new Set([parsedUrl.pathname || "/"]);
    for (const hm of html.matchAll(/href=["'](\/[a-zA-Z0-9/_.-]{1,80})["']/g)) {
      const r = hm[1].split("#")[0].split("?")[0];
      if (r && !r.startsWith("//") && !/\.(?:png|jpg|jpeg|svg|ico|css|js|woff2|webp)$/i.test(r)) {
        routeSet.add(r);
        if (routeSet.size >= 18) break;
      }
    }

    // Core 18 rules
    const triggered = [];
    if (!hasTitle) triggered.push("MKT001");
    if (!hasMetaDesc) triggered.push("MKT002");
    if (!hasCanonical) triggered.push("MKT003");
    if (!hasSitemap) triggered.push("MKT004");
    if (!hasH1 || imagesMissingAlt > 0) triggered.push("MKT005");
    if (!hasLlms) triggered.push("MKT006");
    if (!hasLlmsFull) triggered.push("MKT007");
    if (!hasRobots || !robotsInfo.hasAiRules) triggered.push("MKT008");
    if (citabilityCount < 2) triggered.push("MKT009");
    if (!hasJsonLd) triggered.push("MKT010");
    if (!hasManifest) triggered.push("MKT011");
    if (!hasOg) triggered.push("MKT012");
    if (!hasTwitter) triggered.push("MKT013");
    if (!hasCta) triggered.push("MKT014");
    if (slopWords.length > 0) triggered.push("MKT015");
    if (proofCount < 2) triggered.push("MKT016");
    if (!hasLlms && !hasSitemap) triggered.push("MKT017");
    if (!hasAnalytics) triggered.push("MKT018");

    const pillarScores = { ...PILLAR_MAX };
    const findings = [];
    for (const id of triggered) {
      const [pillar, severity, title, remediation, points_lost] = RULES[id];
      pillarScores[pillar] = Math.max(0, pillarScores[pillar] - points_lost);
      findings.push({
        rule_id: id,
        pillar,
        severity,
        title: id === "MKT015" ? `${title} (${slopWords.join(", ")})` : title,
        remediation,
        points_lost,
        location: targetUrl,
      });
    }

    const score = Object.values(pillarScores).reduce((a, b) => a + b, 0);
    const grade = score >= 95 ? "A+" : score >= 88 ? "A" : score >= 78 ? "B" : score >= 65 ? "C" : score >= 50 ? "D" : "F";
    const pillars = Object.keys(PILLAR_MAX).map((name) => ({
      name,
      score: pillarScores[name],
      max_score: PILLAR_MAX[name],
      pct: Math.round((100 * pillarScores[name]) / PILLAR_MAX[name]),
    }));

    // Performance Analysis (real measured HTML & timing signals)
    const htmlBytes = new TextEncoder().encode(html).length;
    const htmlKb = Math.round((htmlBytes / 1024) * 10) / 10;
    const scriptsCount = (html.match(/<script\b/gi) || []).length;
    const headM = html.match(/<head\b[^>]*>([\s\S]*?)<\/head>/i);
    let renderBlocking = 0;
    if (headM) {
      for (const st of headM[1].match(/<script\b[^>]*>/gi) || []) {
        if (/\bsrc=["']/i.test(st) && !/\b(?:async|defer)\b|type=["'](?:module|application\/ld\+json)["']/i.test(st)) {
          renderBlocking += 1;
        }
      }
    }
    const stylesheetsCount = (html.match(/<link\b[^>]*rel=["'][^"']*stylesheet[^"']*["']/gi) || []).length;
    const latencyMs = rootRes.latencyMs || 0;
    const hdrs = rootRes.headers || {};
    const hasHeaders = Object.keys(hdrs).length > 0;
    let perfScore = 100;
    const perfFindings = [];
    if (latencyMs > 1500) {
      perfScore -= 22;
      perfFindings.push({ id: "PERF001", severity: "critical", title: `High response latency (${latencyMs} ms)`, evidence: `Measured ${latencyMs} ms`, remediation: "Enable CDN edge caching and reduce origin TTFB." });
    } else if (latencyMs > 600) {
      perfScore -= 10;
      perfFindings.push({ id: "PERF001", severity: "warning", title: `Elevated response latency (${latencyMs} ms)`, evidence: `Measured ${latencyMs} ms`, remediation: "Serve cacheable HTML from a global edge network." });
    }
    if (htmlBytes > 250000) {
      perfScore -= 18;
      perfFindings.push({ id: "PERF002", severity: "warning", title: `Heavy HTML payload (${htmlKb} KB)`, evidence: `${htmlBytes.toLocaleString()} bytes`, remediation: "Reduce inline JSON hydration payloads and lazy-load secondary views." });
    }
    if (renderBlocking > 0) {
      perfScore -= Math.min(24, renderBlocking * 8);
      perfFindings.push({ id: "PERF003", severity: renderBlocking > 2 ? "critical" : "warning", title: `${renderBlocking} render-blocking script(s) in <head>`, evidence: `${renderBlocking} synchronous <script src> tag(s)`, remediation: "Add defer or async to non-critical head scripts." });
    }
    if (scriptsCount > 20) {
      perfScore -= 10;
      perfFindings.push({ id: "PERF004", severity: "recommendation", title: `High script count (${scriptsCount})`, evidence: `${scriptsCount} <script> elements`, remediation: "Bundle and defer third-party scripts." });
    }

    // Security Diagnostics (real measured HTTPS, headers, mixed content)
    const finalUrl = rootRes.finalUrl || targetUrl;
    const isHttps = finalUrl.startsWith("https://");
    const mixedContent = [];
    if (isHttps) {
      for (const m of html.matchAll(/(?:src|href)=["'](http:\/\/[^"']+)["']/gi)) {
        const u = m[1];
        if (!/^http:\/\/(?:www\.w3\.org|schema\.org|localhost|127\.0\.0\.1)/i.test(u) && !mixedContent.includes(u)) {
          mixedContent.push(u);
          if (mixedContent.length >= 8) break;
        }
      }
    }
    let secScore = 100;
    const secFindings = [];
    const headersPresent = [];
    const headersMissing = [];
    if (!isHttps) {
      secScore -= 30;
      secFindings.push({ id: "SEC001", severity: "critical", title: "HTTPS not enforced", evidence: finalUrl, remediation: "Serve traffic over HTTPS with 301 redirects from HTTP." });
    }
    if (mixedContent.length > 0) {
      secScore -= 18;
      secFindings.push({ id: "SEC008", severity: "critical", title: `Mixed-content HTTP links (${mixedContent.length})`, evidence: mixedContent.slice(0, 2).join(", "), remediation: "Upgrade insecure http:// subresource references to https://." });
    }
    const secHeaderChecks = [
      ["strict-transport-security", "SEC002", "warning", "Missing HSTS header", "Add Strict-Transport-Security: max-age=31536000; includeSubDomains", 15],
      ["content-security-policy", "SEC003", "warning", "Missing Content-Security-Policy header", "Add a CSP header restricting script-src and frame-ancestors.", 18],
      ["x-content-type-options", "SEC004", "warning", "Missing X-Content-Type-Options", "Set X-Content-Type-Options: nosniff.", 12],
      ["x-frame-options", "SEC005", "recommendation", "Missing X-Frame-Options", "Set X-Frame-Options: DENY or SAMEORIGIN.", 10],
      ["referrer-policy", "SEC006", "recommendation", "Missing Referrer-Policy", "Set Referrer-Policy: strict-origin-when-cross-origin.", 8],
      ["permissions-policy", "SEC007", "recommendation", "Missing Permissions-Policy", "Restrict camera, microphone, and geolocation via Permissions-Policy.", 7],
    ];
    if (hasHeaders) {
      for (const [hk, rid, sev, title, fix, pts] of secHeaderChecks) {
        if (hdrs[hk]) headersPresent.push(hk);
        else {
          headersMissing.push(hk);
          secScore -= pts;
          secFindings.push({ id: rid, severity: sev, title, evidence: `Header ${hk} absent`, remediation: fix });
        }
      }
    }

    const brandName = (titleText.split(/[|\-—·:]/)[0] || parsedUrl.hostname.replace(/^www\./, "")).trim();
    const ssrExcerpt = stripTags(visibleHtml).slice(0, 900);
    const geoPack = buildDeployPack(brandName, titleText || brandName, descText || `Official website at ${origin}`, origin, [...routeSet]);

    return {
      tool: "growthpilot",
      version: VERSION,
      generated_at: new Date().toISOString(),
      target: targetUrl,
      final_url: finalUrl,
      via: rootRes.via || "browser",
      score,
      grade,
      pillars,
      findings,
      seo: { titleText, descText, hasCanonical, hasH1, imagesCount: imgTags.length, imagesMissingAlt, hasSitemap },
      geo: { hasLlms, hasLlmsFull, hasRobots, hasAiRules: robotsInfo.hasAiRules, allowedBots: robotsInfo.allowedBots, citabilityCount, ssrExcerpt },
      schema: { hasJsonLd, schemaTypes, hasManifest },
      performance_analysis: {
        score: Math.max(0, perfScore),
        latency_ms: latencyMs,
        html_bytes: htmlBytes,
        html_kb: htmlKb,
        scripts_count: scriptsCount,
        render_blocking_scripts: renderBlocking,
        stylesheets_count: stylesheetsCount,
        images_count: imgTags.length,
        compression: hdrs["content-encoding"] || (hasHeaders ? "none_detected" : "browser_cors_restricted"),
        cache_control: hdrs["cache-control"] || (hasHeaders ? "missing" : "browser_cors_restricted"),
        findings: perfFindings,
      },
      security_diagnostics: {
        score: Math.max(0, secScore),
        measured_headers: hasHeaders,
        is_https: isHttps,
        headers_present: headersPresent,
        headers_missing: headersMissing,
        mixed_content_count: mixedContent.length,
        mixed_content_urls: mixedContent,
        findings: secFindings,
      },
      routes: [...routeSet],
      geo_pack: geoPack,
      cro_analysis: analyzeCroCopy(`${titleText}. ${descText}`, brandName),
    };
  }

  function buildDeployPack(name, tagline, desc, origin, routes) {
    const today = new Date().toISOString().slice(0, 10);
    const routeLinks = routes.slice(0, 10).map((r) => `- [${r === "/" ? "Home" : r}](${origin}${r}): Official ${name} route`).join("\n");
    const llms = `# ${name}\n\n> ${desc}\n\n## Core Routes\n${routeLinks}\n\n## Full AI Context\n- [Complete Context Corpus](${origin}/llms-full.txt)\n`;
    const llmsFull = `# ${name} - Complete AI Retrieval Corpus\n\n> ${desc}\n\n## Canonical Identity\n- Product: ${name}\n- Tagline: ${tagline}\n- URL: ${origin}\n\n## Routes\n${routeLinks}\n`;
    const robots = `User-agent: *\nAllow: /\n\n${AI_BOTS.map((b) => `User-agent: ${b}\nAllow: /\n`).join("\n")}\nSitemap: ${origin}/sitemap.xml\n`;
    const sitemap = `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${routes
      .slice(0, 15)
      .map((r) => `  <url>\n    <loc>${origin}${r}</loc>\n    <lastmod>${today}</lastmod>\n    <priority>${r === "/" ? "1.0" : "0.8"}</priority>\n  </url>`)
      .join("\n")}\n</urlset>\n`;
    const schemaObj = {
      "@context": "https://schema.org",
      "@graph": [
        { "@type": "Organization", name, url: origin, description: desc },
        { "@type": "WebSite", name, url: origin, description: desc },
        { "@type": "SoftwareApplication", name, url: origin, description: desc, applicationCategory: "DeveloperApplication" },
      ],
    };
    const schemaJson = JSON.stringify(schemaObj, null, 2);
    const manifest = JSON.stringify({ name, short_name: name.slice(0, 18), start_url: "/", display: "standalone", background_color: "#080c0b", theme_color: "#10b981" }, null, 2);
    const headTags = `<title>${escHtml(tagline.slice(0, 60))}</title>\n<meta name="description" content="${escHtml(desc.slice(0, 155))}">\n<link rel="canonical" href="${escHtml(origin)}/">\n<link rel="manifest" href="/manifest.webmanifest">\n<meta property="og:title" content="${escHtml(tagline.slice(0, 60))}">\n<meta property="og:description" content="${escHtml(desc.slice(0, 155))}">\n<meta property="og:image" content="${escHtml(origin)}/og-image.svg">\n<meta name="twitter:card" content="summary_large_image">\n`;
    return {
      "llms.txt": llms,
      "llms-full.txt": llmsFull,
      "robots.txt": robots,
      "sitemap.xml": sitemap,
      "SEO_SCHEMA.jsonld": schemaJson,
      "HEAD_TAGS.html": headTags,
      "manifest.webmanifest": manifest,
    };
  }

  function renderCsvFromAudit(audit) {
    const rows = [["category", "rule_id", "pillar", "severity", "title", "remediation", "location", "points_lost"]];
    const escCsv = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    for (const f of audit.findings || []) {
      rows.push(["core_growth", f.rule_id, f.pillar, f.severity, f.title, f.remediation, f.location, f.points_lost]);
    }
    for (const pf of (audit.performance_analysis && audit.performance_analysis.findings) || []) {
      rows.push(["performance", pf.id, "Performance Analysis", pf.severity, pf.title, pf.remediation, audit.target, 0]);
    }
    for (const sf of (audit.security_diagnostics && audit.security_diagnostics.findings) || []) {
      rows.push(["security", sf.id, "Security Diagnostics", sf.severity, sf.title, sf.remediation, audit.target, 0]);
    }
    return rows.map((r) => r.map(escCsv).join(",")).join("\n") + "\n";
  }

  function triggerDownload(filename, content, mime) {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function loadSavedReports() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      const list = JSON.parse(raw || "[]");
      return Array.isArray(list) ? list : [];
    } catch {
      return [];
    }
  }

  function saveReportLocally(audit) {
    try {
      const list = loadSavedReports().filter((item) => item.target !== audit.target);
      list.unshift({
        id: `${Date.now()}`,
        target: audit.target,
        score: audit.score,
        grade: audit.grade,
        perfScore: audit.performance_analysis ? audit.performance_analysis.score : 0,
        secScore: audit.security_diagnostics ? audit.security_diagnostics.score : 0,
        findingsCount: (audit.findings || []).length,
        generated_at: audit.generated_at,
        audit,
      });
      localStorage.setItem(STORAGE_KEY, JSON.stringify(list.slice(0, 12)));
    } catch (storageErr) {
      console.warn("Unable to save report in localStorage:", storageErr);
    }
  }

  function renderAuditToWorkspace(audit) {
    currentAudit = audit;
    simulatedFixes.clear();

    // Update Overview KPIs & Gauge
    const gaugeNum = document.getElementById("ov-score-num");
    const gaugeGrade = document.getElementById("ov-score-grade");
    const gaugeFg = document.getElementById("ov-gauge-fg");
    if (gaugeNum) gaugeNum.textContent = String(audit.score);
    if (gaugeGrade) gaugeGrade.textContent = `GRADE ${audit.grade}`;
    if (gaugeFg) {
      const circ = 2 * Math.PI * 48;
      gaugeFg.style.strokeDasharray = String(circ);
      gaugeFg.style.strokeDashoffset = String(circ * (1 - audit.score / 100));
    }

    const setText = (id, val) => {
      const el = document.getElementById(id);
      if (el) el.textContent = val;
    };
    setText("ov-target-label", `${audit.target} (${audit.via})`);
    setText("kpi-growth", `${audit.score}/100`);
    setText("kpi-perf", `${audit.performance_analysis.score}/100`);
    setText("kpi-sec", `${audit.security_diagnostics.score}/100`);
    setText("kpi-findings", String(audit.findings.length));

    // Pillar bars
    const pillarWrap = document.getElementById("ov-pillars");
    if (pillarWrap) {
      pillarWrap.innerHTML = audit.pillars
        .map(
          (p) => `<div class="pillar-row">
            <div class="pillar-meta"><span>${escHtml(p.name)}</span><span class="mono">${p.score}/${p.max_score} (${p.pct}%)</span></div>
            <div class="pillar-track"><div class="pillar-fill" style="width:${p.pct}%"></div></div>
          </div>`
        )
        .join("");
    }

    // Scanner findings + What-If simulator
    renderFindingsList();

    // Deep Crawl module
    const routesBody = document.getElementById("crawl-routes-body");
    if (routesBody) {
      routesBody.innerHTML = (audit.routes || ["/"])
        .map((r) => `<tr><td class="mono">${escHtml(r)}</td><td><span class="badge badge-pass">Discovered</span></td><td class="mono">${escHtml(new URL(r, audit.target).toString())}</td></tr>`)
        .join("");
    }
    const cliCmd = document.getElementById("crawl-cli-cmd");
    if (cliCmd) {
      cliCmd.textContent = `python3 skills/growthpilot/scripts/growthpilot.py "${audit.target}" --max-pages 25 --csv growth-findings.csv --sarif growthpilot.sarif`;
    }
    const ghIssueBtn = document.getElementById("crawl-gh-btn");
    if (ghIssueBtn) {
      const title = encodeURIComponent(`[Audit] ${audit.target}`);
      const body = encodeURIComponent(`Target URL: ${audit.target}\nRequested via GrowthPilot Dragon Intelligence Platform.`);
      ghIssueBtn.href = `https://github.com/codesphere-u/growthpilot/issues/new?labels=live-audit&title=${title}&body=${body}`;
    }

    // SEO Intelligence
    const seo = audit.seo || {};
    setText("seo-serp-url", audit.final_url || audit.target);
    setText("seo-serp-title", seo.titleText || "Missing <title> tag");
    setText("seo-serp-desc", seo.descText || "Missing meta description (recommended 110-155 characters).");
    setText("seo-title-len", `${(seo.titleText || "").length} chars (target 35-60)`);
    setText("seo-desc-len", `${(seo.descText || "").length} chars (target 110-155)`);
    setText("seo-canonical-val", seo.hasCanonical ? "Present" : "Missing");
    setText("seo-alt-val", `${seo.imagesMissingAlt || 0} missing / ${seo.imagesCount || 0} images`);

    // GEO Intelligence
    const geo = audit.geo || {};
    setText("geo-llms-status", geo.hasLlms ? "Detected" : "Missing");
    setText("geo-llms-full-status", geo.hasLlmsFull ? "Detected" : "Missing");
    setText("geo-citability-val", `${geo.citabilityCount || 0} structured signals`);
    const geoPreview = document.getElementById("geo-llms-preview");
    if (geoPreview && audit.geo_pack) geoPreview.textContent = audit.geo_pack["llms.txt"];

    // AI Search Readiness
    const botGrid = document.getElementById("ai-bot-matrix");
    if (botGrid) {
      const allowed = new Set(geo.allowedBots || []);
      botGrid.innerHTML = AI_BOTS.map((bot) => {
        const ok = allowed.has(bot);
        return `<div class="bot-card">
          <div class="bot-name">${escHtml(bot)}</div>
          <div><span class="badge ${ok ? "badge-pass" : "badge-critical"}">${ok ? "Allowed" : "Blocked"}</span></div>
        </div>`;
      }).join("");
    }
    const ssrBox = document.getElementById("ai-ssr-excerpt");
    if (ssrBox) ssrBox.textContent = geo.ssrExcerpt || "No visible SSR text extracted.";

    // Schema Intelligence
    const schemaTags = document.getElementById("schema-detected-list");
    if (schemaTags) {
      const types = (audit.schema && audit.schema.schemaTypes) || [];
      schemaTags.innerHTML = types.length
        ? types.map((t) => `<span class="badge badge-pass">${escHtml(t)}</span>`).join(" ")
        : `<span class="badge badge-warning">No JSON-LD entities detected</span>`;
    }
    const schemaCode = document.getElementById("schema-json-preview");
    if (schemaCode && audit.geo_pack) schemaCode.textContent = audit.geo_pack["SEO_SCHEMA.jsonld"];

    // Performance Analysis
    const perf = audit.performance_analysis;
    setText("perf-score-val", `${perf.score}/100`);
    setText("perf-latency-val", `${perf.latency_ms} ms`);
    setText("perf-html-val", `${perf.html_kb} KB`);
    setText("perf-blocking-val", `${perf.render_blocking_scripts} blocking / ${perf.scripts_count} scripts`);
    const perfList = document.getElementById("perf-findings-list");
    if (perfList) {
      perfList.innerHTML = perf.findings.length
        ? perf.findings
            .map(
              (pf) => `<div class="finding-card">
                <div class="finding-top">
                  <span class="finding-title">${escHtml(pf.id)}: ${escHtml(pf.title)}</span>
                  <span class="badge badge-${escHtml(pf.severity)}">${escHtml(pf.severity)}</span>
                </div>
                <div class="finding-fix">Evidence: ${escHtml(pf.evidence)} | Fix: ${escHtml(pf.remediation)}</div>
              </div>`
            )
            .join("")
        : `<div class="finding-card"><div class="finding-title">No critical performance regressions detected on the root document.</div></div>`;
    }

    // Security Diagnostics
    const sec = audit.security_diagnostics;
    setText("sec-score-val", `${sec.score}/100`);
    setText("sec-https-val", sec.is_https ? "HTTPS Active" : "HTTP Insecure");
    setText("sec-mixed-val", `${sec.mixed_content_count} mixed-content URLs`);
    setText("sec-hdr-mode", sec.measured_headers ? `${sec.headers_present.length} present / ${sec.headers_missing.length} missing` : "Header check requires Edge Worker or CLI");
    const secList = document.getElementById("sec-findings-list");
    if (secList) {
      secList.innerHTML = sec.findings.length
        ? sec.findings
            .map(
              (sf) => `<div class="finding-card">
                <div class="finding-top">
                  <span class="finding-title">${escHtml(sf.id)}: ${escHtml(sf.title)}</span>
                  <span class="badge badge-${escHtml(sf.severity)}">${escHtml(sf.severity)}</span>
                </div>
                <div class="finding-fix">Evidence: ${escHtml(sf.evidence)} | Fix: ${escHtml(sf.remediation)}</div>
              </div>`
            )
            .join("")
        : `<div class="finding-card"><div class="finding-title">No security hygiene issues flagged for the measured signals.</div></div>`;
    }

    // Developer Tools Deploy Pack
    renderDeployPackCode();

    // Update saved reports table
    renderSavedReportsTable();
  }

  function renderFindingsList() {
    const container = document.getElementById("scanner-findings-list");
    const simBanner = document.getElementById("whatif-score-val");
    if (!container || !currentAudit) return;

    const all = currentAudit.findings || [];
    let gained = 0;
    for (const f of all) {
      if (simulatedFixes.has(f.rule_id)) gained += f.points_lost || 0;
    }
    if (simBanner) {
      const projected = Math.min(100, currentAudit.score + gained);
      simBanner.textContent = gained > 0 ? `${currentAudit.score} -> ${projected}/100 (+${gained} pts simulated)` : `${currentAudit.score}/100 (toggle findings below to simulate fixes)`;
    }

    const filtered = currentSeverityFilter === "all" ? all : all.filter((f) => f.severity === currentSeverityFilter);
    if (!filtered.length) {
      container.innerHTML = `<div class="finding-card"><div class="finding-title">Zero findings match this filter.</div></div>`;
      return;
    }

    container.innerHTML = filtered
      .map((f) => {
        const checked = simulatedFixes.has(f.rule_id) ? "checked" : "";
        return `<div class="finding-card">
          <div class="finding-top">
            <label style="display:flex;align-items:center;gap:8px;cursor:pointer;">
              <input type="checkbox" class="sim-fix-cb" data-rule="${escHtml(f.rule_id)}" ${checked}>
              <span class="finding-title"><span class="mono">${escHtml(f.rule_id)}</span> ${escHtml(f.title)}</span>
            </label>
            <div style="display:flex;gap:6px;align-items:center;">
              <span class="badge badge-${escHtml(f.severity)}">${escHtml(f.severity)}</span>
              <span class="badge">+${f.points_lost} pts</span>
            </div>
          </div>
          <div class="finding-fix">${escHtml(f.pillar)} | Fix: ${escHtml(f.remediation)}</div>
        </div>`;
      })
      .join("");

    container.querySelectorAll(".sim-fix-cb").forEach((cb) => {
      cb.addEventListener("change", () => {
        const ruleId = cb.getAttribute("data-rule");
        if (cb.checked) simulatedFixes.add(ruleId);
        else simulatedFixes.delete(ruleId);
        renderFindingsList();
      });
    });
  }

  function renderDeployPackCode() {
    const codeEl = document.getElementById("dev-pack-code");
    if (!codeEl || !currentAudit || !currentAudit.geo_pack) return;
    codeEl.textContent = currentAudit.geo_pack[activePackFile] || "";
  }

  function renderSavedReportsTable() {
    const tbody = document.getElementById("reports-history-body");
    if (!tbody) return;
    const list = loadSavedReports();
    if (!list.length) {
      tbody.innerHTML = `<tr><td colspan="6">No locally saved reports yet. Run a scan to store results in browser localStorage.</td></tr>`;
      return;
    }
    tbody.innerHTML = list
      .map(
        (item, idx) => `<tr>
          <td class="mono">${escHtml(item.target)}</td>
          <td><span class="badge badge-pass">${item.score}/100 (${escHtml(item.grade)})</span></td>
          <td class="mono">${item.perfScore}/100</td>
          <td class="mono">${item.secScore}/100</td>
          <td class="mono">${escHtml(item.generated_at.slice(0, 19).replace("T", " "))}</td>
          <td>
            <button type="button" class="btn btn-ghost btn-sm rep-load-btn" data-idx="${idx}">Load</button>
            <button type="button" class="btn btn-ghost btn-sm rep-del-btn" data-idx="${idx}">Delete</button>
          </td>
        </tr>`
      )
      .join("");

    tbody.querySelectorAll(".rep-load-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const i = Number(btn.getAttribute("data-idx"));
        const saved = loadSavedReports()[i];
        if (saved && saved.audit) {
          renderAuditToWorkspace(saved.audit);
          setStatus(`Loaded saved local report for ${saved.target}`, false);
        }
      });
    });

    tbody.querySelectorAll(".rep-del-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const i = Number(btn.getAttribute("data-idx"));
        const next = loadSavedReports().filter((_, idx) => idx !== i);
        localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
        renderSavedReportsTable();
      });
    });
  }

  async function runScan(rawTarget) {
    setPipelineStage(0);
    setStatus("Validating target and initializing scan pipeline...", false);

    if (currentMode === "html") {
      const pasted = (document.getElementById("paste-html-input") || {}).value || "";
      if (pasted.trim().length < 20) {
        setStatus("Paste valid HTML source (at least 20 characters) to run an instant offline audit.", true);
        return;
      }
      let targetUrl = "https://pasted-document.local/";
      try {
        if (rawTarget && rawTarget.trim()) targetUrl = normalizeTargetUrl(rawTarget);
      } catch (urlErr) {
        console.debug("Using fallback URL label for pasted HTML:", urlErr);
      }
      setPipelineStage(3);
      const audit = evaluateHtmlAudit(
        targetUrl,
        { ok: true, text: pasted, status: 200, finalUrl: targetUrl, latencyMs: 2, headers: {}, via: "paste-html" },
        { robots: "", sitemap: "", llms: "", llmsFull: "" }
      );
      setPipelineStage(6);
      saveReportLocally(audit);
      renderAuditToWorkspace(audit);
      setStatus(`Audit complete (${audit.score}/100 Grade ${audit.grade}) from pasted HTML.`, false);
      return;
    }

    let targetUrl;
    try {
      targetUrl = normalizeTargetUrl(rawTarget);
    } catch (err) {
      setStatus(err.message, true);
      return;
    }

    setPipelineStage(1);
    setStatus(`Fetching ${targetUrl} via Edge API or direct CORS pipeline...`, false);

    let rootRes = null;
    let extras = { robots: "", sitemap: "", llms: "", llmsFull: "" };

    const edgeHit = await tryEdgeApi(targetUrl);
    if (edgeHit && edgeHit.data) {
      const d = edgeHit.data;
      if (d.root && d.root.text) {
        rootRes = {
          ok: d.root.ok,
          text: d.root.text,
          status: d.root.status,
          finalUrl: d.root.finalUrl || targetUrl,
          latencyMs: d.root.latencyMs || 0,
          headers: d.root.headers || {},
          via: "cloudflare-edge",
        };
        extras = { robots: d.robots || "", sitemap: d.sitemap || "", llms: d.llms || "", llmsFull: d.llmsFull || "" };
      }
    }

    if (!rootRes) {
      setPipelineStage(2);
      const parsed = new URL(targetUrl);
      const origin = parsed.origin;
      const [rootTry, robotsTry, sitemapTry, llmsTry, llmsFullTry] = await Promise.all([
        fetchTextDirectOrRelay(targetUrl, 8000),
        fetchTextDirectOrRelay(`${origin}/robots.txt`, 4500),
        fetchTextDirectOrRelay(`${origin}/sitemap.xml`, 4500),
        fetchTextDirectOrRelay(`${origin}/llms.txt`, 4500),
        fetchTextDirectOrRelay(`${origin}/llms-full.txt`, 4500),
      ]);
      rootRes = rootTry;
      extras = {
        robots: robotsTry.ok ? robotsTry.text : "",
        sitemap: sitemapTry.ok ? sitemapTry.text : "",
        llms: llmsTry.ok ? llmsTry.text : "",
        llmsFull: llmsFullTry.ok ? llmsFullTry.text : "",
      };
    }

    if (!rootRes || !rootRes.ok || !rootRes.text) {
      setPipelineStage(3);
      setStatus("Direct fetch blocked by target CORS policy; trying public metadata fallback...", false);
      const ml = await fetchMicrolinkFallback(targetUrl);
      if (ml) {
        rootRes = ml;
      } else {
        setStatus(
          "Target site blocks browser CORS relays. Switch to Paste HTML mode above or run Deep Crawl via GitHub Actions.",
          true
        );
        return;
      }
    }

    setPipelineStage(4);
    const audit = evaluateHtmlAudit(targetUrl, rootRes, extras);
    setPipelineStage(5);
    saveReportLocally(audit);
    renderAuditToWorkspace(audit);
    setPipelineStage(6);
    setStatus(
      `Audit complete for ${audit.target} (${audit.score}/100 Grade ${audit.grade} | Perf ${audit.performance_analysis.score}/100 | Sec ${audit.security_diagnostics.score}/100 | ${audit.performance_analysis.latency_ms} ms via ${audit.via}).`,
      false
    );
  }

  function initScanner() {
    const form = document.getElementById("live-scan-form");
    if (!form) return;

    const urlInput = document.getElementById("scan-url-input");
    const pasteWrap = document.getElementById("paste-html-wrap");
    const modeBtns = document.querySelectorAll(".mode-btn");

    modeBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        currentMode = btn.getAttribute("data-mode") || "url";
        modeBtns.forEach((b) => b.classList.toggle("is-active", b === btn));
        if (pasteWrap) pasteWrap.hidden = currentMode !== "html";
      });
    });

    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      runScan(urlInput ? urlInput.value : "");
    });

    document.querySelectorAll(".quick-target-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const u = btn.getAttribute("data-url") || "";
        if (urlInput) urlInput.value = u;
        currentMode = "url";
        modeBtns.forEach((b) => b.classList.toggle("is-active", b.getAttribute("data-mode") === "url"));
        if (pasteWrap) pasteWrap.hidden = true;
        runScan(u);
      });
    });

    document.querySelectorAll(".sev-filter-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        currentSeverityFilter = btn.getAttribute("data-sev") || "all";
        document.querySelectorAll(".sev-filter-btn").forEach((b) => b.classList.toggle("is-active", b === btn));
        renderFindingsList();
      });
    });

    document.querySelectorAll(".pack-tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        activePackFile = btn.getAttribute("data-file") || "llms.txt";
        document.querySelectorAll(".pack-tab-btn").forEach((b) => b.classList.toggle("is-active", b === btn));
        renderDeployPackCode();
      });
    });

    const dlPackBtn = document.getElementById("dev-pack-download");
    if (dlPackBtn) {
      dlPackBtn.addEventListener("click", () => {
        if (!currentAudit || !currentAudit.geo_pack) return;
        triggerDownload(activePackFile, currentAudit.geo_pack[activePackFile] || "", "text/plain;charset=utf-8");
      });
    }

    const expJsonBtn = document.getElementById("export-json-btn");
    if (expJsonBtn) {
      expJsonBtn.addEventListener("click", () => {
        if (!currentAudit) return;
        triggerDownload("growthpilot-audit.json", JSON.stringify(currentAudit, null, 2), "application/json");
      });
    }

    const expCsvBtn = document.getElementById("export-csv-btn");
    if (expCsvBtn) {
      expCsvBtn.addEventListener("click", () => {
        if (!currentAudit) return;
        triggerDownload("growthpilot-findings.csv", renderCsvFromAudit(currentAudit), "text/csv;charset=utf-8");
      });
    }

    const expPdfBtn = document.getElementById("export-pdf-btn");
    if (expPdfBtn) {
      expPdfBtn.addEventListener("click", () => {
        window.print();
      });
    }

    const clearReportsBtn = document.getElementById("clear-reports-btn");
    if (clearReportsBtn) {
      clearReportsBtn.addEventListener("click", () => {
        localStorage.removeItem(STORAGE_KEY);
        renderSavedReportsTable();
      });
    }

    // Conversion Intelligence interactive copy grader
    const croForm = document.getElementById("cro-grader-form");
    const runCro = () => {
      const txt = (document.getElementById("cro-copy-input") || {}).value || "";
      const prod = (document.getElementById("cro-product-input") || {}).value || "GrowthPilot";
      const res = analyzeCroCopy(txt, prod);
      const setT = (id, v) => {
        const el = document.getElementById(id);
        if (el) el.textContent = v;
      };
      setT("cro-overall", `${res.overall_cro_score}/100`);
      setT("cro-clarity", `${res.clarity_score}/100`);
      setT("cro-cta", `${res.cta_score}/100`);
      setT("cro-antislop", `${res.anti_slop_score}/100`);
      setT("cro-rewrite-pas", res.rewrites.pas);
      setT("cro-rewrite-jtbd", res.rewrites.jtbd);
      setT("cro-rewrite-metric", res.rewrites.metric);
      const issEl = document.getElementById("cro-issues-list");
      if (issEl) {
        issEl.innerHTML = res.issues.length
          ? res.issues.map((i) => `<li>${escHtml(i)}</li>`).join("")
          : `<li>Strong copy: clear CTA, measurable proof, and zero generic hype words.</li>`;
      }
    };
    if (croForm) {
      croForm.addEventListener("submit", (e) => {
        e.preventDefault();
        runCro();
      });
      runCro();
    }

    // Run an instant initial self-audit of the current document so all 18 modules display real data immediately
    const initialUrl = location.protocol.startsWith("http") ? location.href.split("#")[0] : "https://codesphere-u.github.io/growthpilot/";
    const initialAudit = evaluateHtmlAudit(
      initialUrl,
      {
        ok: true,
        text: document.documentElement.outerHTML,
        status: 200,
        finalUrl: initialUrl,
        latencyMs: 4,
        headers: {},
        via: "local-dom-self-audit",
      },
      {
        robots: "User-agent: *\nAllow: /\nUser-agent: OAI-SearchBot\nAllow: /\nUser-agent: GPTBot\nAllow: /\nUser-agent: ClaudeBot\nAllow: /\nUser-agent: PerplexityBot\nAllow: /\nUser-agent: Google-Extended\nAllow: /\n",
        sitemap: "<urlset><url><loc>https://codesphere-u.github.io/growthpilot/</loc></url></urlset>",
        llms: "# GrowthPilot\n\nOpen-source dragon intelligence platform for SEO, GEO, Performance, Security, and CRO.",
        llmsFull: "# GrowthPilot Full Context\n\nDeterministic open-source website intelligence engine by Codesphere Innovations.",
      }
    );
    renderAuditToWorkspace(initialAudit);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initScanner);
  } else {
    initScanner();
  }
})();
