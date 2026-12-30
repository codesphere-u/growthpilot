(() => {
  "use strict";

  const AI_BOTS = ["OAI-SearchBot", "GPTBot", "ClaudeBot", "PerplexityBot", "Google-Extended"];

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
    ["MKT018", "Launch & Growth", "low", 5, "No analytics or conversion attribution hook detected", "Add Plausible, PostHog, Umami, Vercel Analytics, or gtag."],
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
    "delve", "tapestry", "elevate", "supercharge", "paradigm shift", "world-class", "transformative",
  ];

  const CTA_RE = /\b(?:get started|start free|try free|book a demo|install|pip install|npx |uvx |brew install|sign up|launch|download|deploy now|join waitlist|run audit|scan now)\b/i;
  const PROOF_RE = /(?:\b\d+(?:\.\d+)?%|\b\d+x\b|\b\d+\s*(?:ms|seconds|minutes|users|teams|stars|tests|rules|checks)\b|\b(?:benchmark|case study|testimonial|trusted by|open-source|mit license|soc2|gdpr|zero-dependency)\b)/gi;
  const ANALYTICS_RE = /\b(?:plausible|posthog|gtag|googletagmanager|google-analytics|umami|fathom|mixpanel|amplitude|segment|vercel\/analytics|clarity)\b/i;
  const PRIVATE_HOST_RE = /^(localhost|127\.|10\.|192\.168\.|169\.254\.|0\.|\[?::1\]?|172\.(1[6-9]|2\d|3[01])\.)/i;

  function gradeFor(score) {
    if (score >= 95) return "A+";
    if (score >= 88) return "A";
    if (score >= 78) return "B";
    if (score >= 65) return "C";
    if (score >= 50) return "D";
    return "F";
  }

  function normalizeTargetUrl(raw) {
    let val = String(raw || "").trim();
    if (!val) throw new Error("Enter a public website URL such as https://example.com.");
    if (val === "--demo") return "--demo";
    if (!/^https?:\/\//i.test(val)) val = `https://${val}`;
    let parsed;
    try {
      parsed = new URL(val);
    } catch {
      throw new Error("That does not look like a valid http(s) URL.");
    }
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
      throw new Error("Only http:// and https:// URLs can be scanned.");
    }
    if (PRIVATE_HOST_RE.test(parsed.hostname) || parsed.hostname.endsWith(".local")) {
      throw new Error("Private or localhost URLs are blocked in public scan mode. Use the CLI with --allow-private-net for local dev.");
    }
    return parsed.toString();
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

  async function tryNativeApi(target) {
    const apiBase = (window.GROWTHPILOT_API_URL || "").replace(/\/+$/, "");
    const endpoint = apiBase ? `${apiBase}/api/audit` : "/api/audit";
    try {
      const res = await fetchWithTimeout(
        endpoint,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ target, max_pages: 8, include_html: true }),
        },
        22000
      );
      if (res.status === 404 || res.status === 405) return null;
      const contentType = res.headers.get("content-type") || "";
      if (!contentType.includes("application/json")) return null;
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error || `API returned HTTP ${res.status}`);
      }
      return data;
    } catch (err) {
      if (err && err.name === "TypeError") return null;
      if (err && err.message && !err.message.includes("Failed to fetch")) {
        throw err;
      }
      return null;
    }
  }

  async function fetchTextBrowser(url, isSameOrigin) {
    const started = performance.now();
    if (isSameOrigin) {
      try {
        const res = await fetchWithTimeout(url, {}, 7000);
        if (res.ok) {
          return { ok: true, status: res.status, text: await res.text(), latencyMs: Math.round(performance.now() - started) };
        }
        return { ok: false, status: res.status, text: "", latencyMs: Math.round(performance.now() - started) };
      } catch {
        // Fall through to relay
      }
    }

    const relays = [
      `https://api.allorigins.win/raw?url=${encodeURIComponent(url)}`,
      `https://api.codetabs.com/v1/proxy?quest=${encodeURIComponent(url)}`,
    ];

    for (const relay of relays) {
      try {
        const res = await fetchWithTimeout(relay, {}, 9000);
        if (res.ok) {
          const text = await res.text();
          return { ok: true, status: 200, text, latencyMs: Math.round(performance.now() - started) };
        }
      } catch {
        // Try next relay
      }
    }
    return { ok: false, status: 0, text: "", latencyMs: Math.round(performance.now() - started) };
  }

  function buildGeoPackFromSignals(name, siteUrl, desc, routes) {
    const base = siteUrl.replace(/\/+$/, "");
    const routeLines = (routes.length ? routes : ["/"]).slice(0, 12).map((r) => `- [${r === "/" ? "Home" : r}](${base}${r})`).join("\n");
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
      "HEAD_TAGS.html": `<title>${name} — ${desc.slice(0, 48)}</title>\n<meta name="description" content="${desc.slice(0, 155)}" />\n<link rel="canonical" href="${base}/" />\n<meta property="og:type" content="website" />\n<meta property="og:title" content="${name}" />\n<meta property="og:description" content="${desc.slice(0, 155)}" />\n<meta property="og:image" content="${base}/og-image.png" />\n<meta name="twitter:card" content="summary_large_image" />`,
    };
  }

  function evaluateBrowserHtml(targetUrl, htmlText, robotsText, sitemapText, llmsText, llmsFullText, latencyMs) {
    const parsed = new URL(targetUrl);
    const cleanPath = parsed.pathname.replace(/\/+$/, "");
    const subpathBase = cleanPath && !cleanPath.includes(".") ? `${parsed.origin}${cleanPath}` : parsed.origin;

    const parser = new DOMParser();
    const doc = parser.parseFromString(htmlText, "text/html");

    const titleText = (doc.querySelector("title")?.textContent || "").replace(/\s+/g, " ").trim();
    const metaDescEl = doc.querySelector('meta[name="description" i]');
    const metaDesc = (metaDescEl?.getAttribute("content") || "").replace(/\s+/g, " ").trim();
    const hasCanonical = Boolean(doc.querySelector('link[rel="canonical" i]'));
    const hasManifest = Boolean(doc.querySelector('link[rel="manifest" i]'));
    const h1Count = doc.querySelectorAll("h1").length;
    const imgs = Array.from(doc.querySelectorAll("img"));
    const imgsMissingAlt = imgs.filter((img) => !(img.getAttribute("alt") || "").trim()).length;

    const ogTitle = doc.querySelector('meta[property="og:title" i]')?.getAttribute("content") || "";
    const ogDesc = doc.querySelector('meta[property="og:description" i]')?.getAttribute("content") || "";
    const ogImage = doc.querySelector('meta[property="og:image" i]')?.getAttribute("content") || "";
    const hasOg = Boolean(ogTitle && (ogDesc || ogImage));
    const hasTwitter = Boolean(doc.querySelector('meta[name="twitter:card" i]'));

    const schemaTypes = [];
    doc.querySelectorAll('script[type="application/ld+json" i]').forEach((sc) => {
      try {
        const parsedLd = JSON.parse(sc.textContent || "");
        const nodes = Array.isArray(parsedLd["@graph"]) ? parsedLd["@graph"] : [parsedLd];
        nodes.forEach((n) => {
          if (n && n["@type"]) {
            const types = Array.isArray(n["@type"]) ? n["@type"] : [n["@type"]];
            types.forEach((t) => {
              if (typeof t === "string" && !schemaTypes.includes(t)) schemaTypes.push(t);
            });
          }
        });
      } catch {
        // Ignore malformed JSON-LD blocks
      }
    });

    const cloneBody = doc.body ? doc.body.cloneNode(true) : null;
    if (cloneBody) {
      cloneBody.querySelectorAll("script, style, noscript, svg, code, pre").forEach((el) => el.remove());
    }
    const visibleText = (cloneBody?.textContent || "").replace(/\s+/g, " ").trim();
    const ssrExcerpt = visibleText.slice(0, 900);

    const slopFound = SLOP_WORDS.filter((w) => new RegExp(`\\b${w.replace(/[-/\\^$*+?.()|[\]{}]/g, "\\$&")}\\b`, "i").test(visibleText));
    const hasCta = CTA_RE.test(visibleText) || Boolean(doc.querySelector("a.cta, button, [role='button']"));
    const proofMatches = visibleText.match(PROOF_RE) || [];
    const faqCount = doc.querySelectorAll("details, [itemtype*='FAQPage']").length + (schemaTypes.includes("FAQPage") ? 2 : 0);
    const citabilityCount = proofMatches.length + faqCount + doc.querySelectorAll("table").length;
    const hasAnalytics = ANALYTICS_RE.test(htmlText);

    const hasRobots = Boolean(robotsText && /user-agent|allow/i.test(robotsText));
    const hasAiCrawlerRules = hasRobots && AI_BOTS.some((b) => robotsText.toLowerCase().includes(b.toLowerCase()));
    const allowedBots = hasRobots
      ? AI_BOTS.filter((b) => !new RegExp(`user-agent:\\s*${b}[\\s\\S]*?disallow:\\s*/\\s*$`, "im").test(robotsText))
      : [];
    const hasSitemap = Boolean((sitemapText && /<urlset|<sitemapindex/i.test(sitemapText)) || (hasRobots && /sitemap:/i.test(robotsText)));
    const hasLlms = Boolean(llmsText && llmsText.trim().length > 20 && !llmsText.slice(0, 200).toLowerCase().includes("<html"));
    const hasLlmsFull = Boolean(llmsFullText && llmsFullText.trim().length > 40 && !llmsFullText.slice(0, 200).toLowerCase().includes("<html"));

    const routes = [parsed.pathname || "/"];
    if (sitemapText) {
      const locs = sitemapText.match(/<loc>\s*([^<\s]+)\s*<\/loc>/gi) || [];
      locs.slice(0, 20).forEach((tag) => {
        const inner = tag.replace(/<\/?loc>/gi, "").trim();
        try {
          const p = new URL(inner).pathname || "/";
          if (!routes.includes(p)) routes.push(p);
        } catch {
          // ignore
        }
      });
    }
    const hasLaunch = hasLlms && hasLlmsFull && routes.length >= 2;

    const checks = {
      MKT001: Boolean(titleText),
      MKT002: metaDesc.length >= 50 && metaDesc.length <= 165,
      MKT003: hasCanonical,
      MKT004: hasSitemap,
      MKT005: h1Count >= 1 && imgsMissingAlt === 0,
      MKT006: hasLlms,
      MKT007: hasLlmsFull,
      MKT008: hasRobots && hasAiCrawlerRules,
      MKT009: citabilityCount >= 2,
      MKT010: schemaTypes.length > 0,
      MKT011: hasManifest,
      MKT012: hasOg,
      MKT013: hasTwitter,
      MKT014: hasCta,
      MKT015: slopFound.length === 0,
      MKT016: proofMatches.length >= 2,
      MKT017: hasLaunch,
      MKT018: hasAnalytics,
    };

    const pillarScores = { ...PILLARS_MAX };
    const findings = [];
    const severityCounts = { critical: 0, high: 0, medium: 0, low: 0 };

    for (const [id, pillar, sev, pts, title, remediation] of RULES) {
      if (!checks[id]) {
        pillarScores[pillar] = Math.max(0, pillarScores[pillar] - pts);
        severityCounts[sev] += 1;
        findings.push({
          rule_id: id,
          pillar,
          severity: sev,
          title: id === "MKT015" && slopFound.length ? `${title} (${slopFound.join(", ")})` : title,
          remediation,
          points_lost: pts,
        });
      }
    }
    findings.sort((a, b) => b.points_lost - a.points_lost);

    const score = Math.max(0, Math.min(100, Object.values(pillarScores).reduce((a, b) => a + b, 0)));
    const grade = gradeFor(score);
    const brandName = (titleText.split(/[|—·-]/)[0] || parsed.hostname.replace(/^www\./, "")).trim();
    const cleanDesc = metaDesc || `Live web application audited at ${subpathBase}.`;

    return {
      tool: "growthpilot",
      version: "1.5.0",
      source: "live-browser-scan",
      target: targetUrl,
      score,
      grade,
      severity_counts: severityCounts,
      pillars: Object.entries(PILLARS_MAX).map(([name, max_score]) => ({
        name,
        score: pillarScores[name],
        max_score,
        pct: Math.round((100 * pillarScores[name]) / max_score),
      })),
      findings,
      profile: {
        name: brandName,
        tagline: titleText || brandName,
        description: cleanDesc,
        site_url: subpathBase,
        framework: /_next\/static/i.test(htmlText) ? "Next.js" : /astro/i.test(htmlText) ? "Astro" : "Live Website",
        routes,
        schema_types_found: schemaTypes,
        images_missing_alt: imgsMissingAlt,
        avg_latency_ms: latencyMs,
      },
      ai_bot_xray: {
        has_llms_txt: hasLlms,
        has_llms_full_txt: hasLlmsFull,
        has_robots_txt: hasRobots,
        has_ai_crawler_rules: hasAiCrawlerRules,
        allowed_bots: allowedBots,
        schema_types: schemaTypes,
        ssr_excerpt: ssrExcerpt || cleanDesc,
        avg_latency_ms: latencyMs,
      },
      geo_pack: buildGeoPackFromSignals(brandName, subpathBase, cleanDesc, routes),
    };
  }

  async function scanInBrowser(targetUrl) {
    const parsed = new URL(targetUrl);
    const isSameOrigin = window.location.origin === parsed.origin;
    const cleanPath = parsed.pathname.replace(/\/+$/, "");
    const subpathBase = cleanPath && !cleanPath.includes(".") ? `${parsed.origin}${cleanPath}` : parsed.origin;

    const rootRes = await fetchTextBrowser(targetUrl, isSameOrigin);
    if (!rootRes.ok || !rootRes.text || rootRes.text.length < 40) {
      throw new Error(
        `Could not fetch ${parsed.hostname} from the browser (target blocks cross-origin proxies). ` +
        `Run locally with zero restrictions: uvx --from git+https://github.com/codesphere-u/growthpilot@v1 growthpilot ${targetUrl} --open`
      );
    }

    const fetchRel = async (name) => {
      const r1 = await fetchTextBrowser(`${subpathBase}/${name}`, isSameOrigin);
      if (r1.ok && r1.text) return r1.text;
      if (subpathBase !== parsed.origin) {
        const r2 = await fetchTextBrowser(`${parsed.origin}/${name}`, isSameOrigin);
        if (r2.ok && r2.text) return r2.text;
      }
      return "";
    };

    const [robotsText, sitemapText, llmsText, llmsFullText] = await Promise.all([
      fetchRel("robots.txt"),
      fetchRel("sitemap.xml"),
      fetchRel("llms.txt"),
      fetchRel("llms-full.txt"),
    ]);

    return evaluateBrowserHtml(targetUrl, rootRes.text, robotsText, sitemapText, llmsText, llmsFullText, rootRes.latencyMs);
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function renderScanResult(container, data) {
    const prof = data.profile || {};
    const xray = data.ai_bot_xray || {};
    const geoPack = data.geo_pack || buildGeoPackFromSignals(prof.name || "Site", prof.site_url || data.target, prof.description || "", prof.routes || ["/"]);
    const baseScore = Number(data.score || 0);
    const circ = 289.03;
    const offset = (circ * (1 - baseScore / 100)).toFixed(2);
    const sourceBadge =
      data.source === "vercel-edge-api"
        ? "Live Vercel Edge API"
        : data.source === "local-python-engine"
          ? "Local Python Engine"
          : "Live Browser Scan";

    const pillarsHtml = (data.pillars || [])
      .map(
        (p) => `
      <div class="ls-pillar">
        <div class="ls-pillar-head">
          <span>${escapeHtml(p.name)}</span>
          <span class="mono tabular">${p.score}/${p.max_score} (${p.pct}%)</span>
        </div>
        <div class="ls-track"><div class="ls-fill" style="width:${Math.max(4, p.pct)}%"></div></div>
      </div>`
      )
      .join("");

    const findingsHtml = (data.findings || []).length
      ? data.findings
          .map(
            (f) => `
        <label class="ls-finding">
          <input type="checkbox" class="ls-sim-cb" data-pts="${Number(f.points_lost || 0)}" />
          <div class="ls-finding-body">
            <div class="ls-finding-top">
              <span class="ls-sev ls-sev-${escapeHtml(f.severity)}">${escapeHtml(f.severity)}</span>
              <span class="mono">${escapeHtml(f.rule_id)}</span>
              <span class="ls-pts mono tabular">+${Number(f.points_lost || 0)} pts</span>
            </div>
            <strong>${escapeHtml(f.title)}</strong>
            <p>${escapeHtml(f.remediation)}</p>
          </div>
        </label>`
          )
          .join("")
      : `<div class="ls-pass">All 18 SEO, GEO (llms.txt), Schema, Social, CRO, and Launch rules passed with zero findings.</div>`;

    const allowedBots = new Set(xray.allowed_bots || []);
    const botChipsHtml = AI_BOTS.map(
      (bot) =>
        `<span class="ls-bot-pill ${allowedBots.has(bot) ? "allowed" : "missing"}">${escapeHtml(bot)}: ${allowedBots.has(bot) ? "Allowed" : "Missing"}</span>`
    ).join("");

    const schemaHtml = (prof.schema_types_found || xray.schema_types || []).length
      ? (prof.schema_types_found || xray.schema_types).map((t) => `<span class="ls-schema-pill mono">${escapeHtml(t)}</span>`).join("")
      : `<span class="muted">No JSON-LD @type entities found in SSR HTML.</span>`;

    const packKeys = Object.keys(geoPack).filter((k) => ["llms.txt", "robots.txt", "SEO_SCHEMA.jsonld", "HEAD_TAGS.html"].includes(k));
    const activePackKey = packKeys[0] || "llms.txt";

    container.innerHTML = `
      <div class="ls-result-shell">
        <div class="ls-result-top">
          <div class="ls-gauge-card">
            <div class="ls-gauge-box">
              <svg viewBox="0 0 110 110" width="108" height="108" role="img" aria-label="Audit score ${baseScore} out of 100">
                <circle cx="55" cy="55" r="46" fill="none" stroke="var(--rule)" stroke-width="9" />
                <circle id="ls-gauge-arc" cx="55" cy="55" r="46" fill="none" stroke="var(--accent-rail)" stroke-width="9" stroke-linecap="round" stroke-dasharray="${circ}" stroke-dashoffset="${offset}" transform="rotate(-90 55 55)" />
              </svg>
              <div class="ls-gauge-val">
                <strong id="ls-score-num" class="tabular">${baseScore}</strong>
                <span id="ls-score-grade">Grade ${escapeHtml(data.grade)}</span>
              </div>
            </div>
            <div class="ls-meta">
              <div class="ls-source-row">
                <span class="pill pill-mint">${escapeHtml(sourceBadge)}</span>
                <span class="mono">${escapeHtml(prof.framework || "Live Site")}</span>
                ${prof.avg_latency_ms ? `<span class="mono tabular">${prof.avg_latency_ms} ms</span>` : ""}
              </div>
              <h3>${escapeHtml(prof.name || data.target)}</h3>
              <p class="ls-desc">${escapeHtml(prof.description || "")}</p>
              <div class="ls-actions-inline">
                ${data.html_report ? `<button type="button" class="action-mini" id="ls-open-full-btn">Open Full Command Center</button>` : ""}
                <button type="button" class="action-mini" id="ls-copy-cli-btn">Copy CLI --fix Command</button>
              </div>
            </div>
          </div>

          <div class="ls-pillars-card">
            <div class="ls-card-head">
              <strong>6-Pillar Breakdown</strong>
              <span class="mono tabular">${(prof.routes || []).length} routes</span>
            </div>
            ${pillarsHtml}
          </div>
        </div>

        <div class="ls-tabs" role="tablist" aria-label="Live scan views">
          <button type="button" class="ls-tab active" data-lstab="fixes">Fix Simulator (${(data.findings || []).length})</button>
          <button type="button" class="ls-tab" data-lstab="xray">AI Bot X-Ray &amp; SERP</button>
          <button type="button" class="ls-tab" data-lstab="pack">Deploy Pack (${packKeys.length} files)</button>
        </div>

        <div class="ls-pane active" data-lspane="fixes">
          <div class="ls-sim-bar">
            <span>Check off fixes to simulate your score gain before changing code:</span>
            <strong class="mono tabular" id="ls-sim-readout">Projected: ${baseScore}/100 (Grade ${escapeHtml(data.grade)})</strong>
          </div>
          <div class="ls-findings-list">${findingsHtml}</div>
        </div>

        <div class="ls-pane" data-lspane="xray">
          <div class="ls-xray-grid">
            <div class="ls-xray-card">
              <h4>Google Search Preview</h4>
              <div class="ls-serp-url">${escapeHtml((prof.site_url || data.target || "").replace(/^https?:\/\//, ""))}</div>
              <div class="ls-serp-title">${escapeHtml(prof.tagline || prof.name || "")}</div>
              <p class="ls-serp-desc">${escapeHtml((prof.description || "").slice(0, 160))}</p>
              <h4 style="margin-top:1rem;">AI Bot Permissions (robots.txt)</h4>
              <div class="ls-bot-row">${botChipsHtml}</div>
            </div>
            <div class="ls-xray-card">
              <h4>SSR Text Seen by GPTBot &amp; ClaudeBot</h4>
              <div class="ls-ssr-excerpt">${escapeHtml(xray.ssr_excerpt || prof.description || "")}</div>
              <h4 style="margin-top:1rem;">Detected Schema.org Entities</h4>
              <div class="ls-bot-row">${schemaHtml}</div>
            </div>
          </div>
        </div>

        <div class="ls-pane" data-lspane="pack">
          <div class="toolbar-between" style="margin-bottom:0.65rem;">
            <div class="preset-pills" id="ls-pack-tabs">
              ${packKeys.map((k, idx) => `<button type="button" class="chip-btn${idx === 0 ? " active" : ""}" data-packkey="${escapeHtml(k)}">${escapeHtml(k)}</button>`).join("")}
            </div>
            <div style="display:flex;gap:6px;">
              <button type="button" class="action-mini" id="ls-pack-copy">Copy</button>
              <button type="button" class="action-mini" id="ls-pack-dl">Download</button>
            </div>
          </div>
          <pre class="code-block" id="ls-pack-code">${escapeHtml(geoPack[activePackKey] || "")}</pre>
        </div>
      </div>
    `;

    // Wire sub-tabs
    container.querySelectorAll("[data-lstab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.dataset.lstab;
        container.querySelectorAll("[data-lstab]").forEach((b) => b.classList.toggle("active", b === btn));
        container.querySelectorAll("[data-lspane]").forEach((p) => p.classList.toggle("active", p.dataset.lspane === key));
      });
    });

    // Wire What-If Simulator checkboxes
    container.querySelectorAll(".ls-sim-cb").forEach((cb) => {
      cb.addEventListener("change", () => {
        let gained = 0;
        container.querySelectorAll(".ls-sim-cb").forEach((box) => {
          const parent = box.closest(".ls-finding");
          if (box.checked) {
            gained += Number(box.dataset.pts || 0);
            if (parent) parent.classList.add("simulated");
          } else if (parent) {
            parent.classList.remove("simulated");
          }
        });
        const proj = Math.min(100, baseScore + gained);
        const g = gradeFor(proj);
        const numEl = container.querySelector("#ls-score-num");
        const gradeEl = container.querySelector("#ls-score-grade");
        const arcEl = container.querySelector("#ls-gauge-arc");
        const readEl = container.querySelector("#ls-sim-readout");
        if (numEl) numEl.textContent = String(proj);
        if (gradeEl) gradeEl.textContent = `Grade ${g}`;
        if (arcEl) arcEl.setAttribute("stroke-dashoffset", (circ * (1 - proj / 100)).toFixed(2));
        if (readEl) readEl.textContent = gained > 0 ? `Projected: ${proj}/100 (Grade ${g}, +${gained} pts)` : `Projected: ${proj}/100 (Grade ${g})`;
      });
    });

    // Wire Pack explorer
    let selectedPack = activePackKey;
    container.querySelectorAll("[data-packkey]").forEach((btn) => {
      btn.addEventListener("click", () => {
        selectedPack = btn.dataset.packkey;
        container.querySelectorAll("[data-packkey]").forEach((b) => b.classList.toggle("active", b === btn));
        const codeEl = container.querySelector("#ls-pack-code");
        if (codeEl) codeEl.textContent = geoPack[selectedPack] || "";
      });
    });

    const copyBtn = container.querySelector("#ls-pack-copy");
    if (copyBtn) {
      copyBtn.addEventListener("click", () => {
        const text = geoPack[selectedPack] || "";
        navigator.clipboard?.writeText(text).catch(() => {});
        const orig = copyBtn.textContent;
        copyBtn.textContent = "Copied";
        setTimeout(() => { copyBtn.textContent = orig; }, 1400);
      });
    }

    const dlBtn = container.querySelector("#ls-pack-dl");
    if (dlBtn) {
      dlBtn.addEventListener("click", () => {
        const blob = new Blob([geoPack[selectedPack] || ""], { type: "text/plain;charset=utf-8" });
        const link = document.createElement("a");
        link.href = URL.createObjectURL(blob);
        link.download = selectedPack;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        setTimeout(() => URL.revokeObjectURL(link.href), 1000);
      });
    }

    const cliBtn = container.querySelector("#ls-copy-cli-btn");
    if (cliBtn) {
      cliBtn.addEventListener("click", () => {
        const cmd = `uvx --from git+https://github.com/codesphere-u/growthpilot@v1 growthpilot ${data.target} --fix --open`;
        navigator.clipboard?.writeText(cmd).catch(() => {});
        const orig = cliBtn.textContent;
        cliBtn.textContent = "Copied CLI";
        setTimeout(() => { cliBtn.textContent = orig; }, 1500);
      });
    }

    const fullBtn = container.querySelector("#ls-open-full-btn");
    if (fullBtn && data.html_report) {
      fullBtn.addEventListener("click", () => {
        const win = window.open("", "_blank");
        if (win) {
          win.document.open();
          win.document.write(data.html_report);
          win.document.close();
        }
      });
    }
  }

  function initLiveScanner() {
    const form = document.querySelector("#live-scan-form");
    if (!form) return;

    const input = document.querySelector("#live-scan-url");
    const submitBtn = document.querySelector("#live-scan-btn");
    const statusEl = document.querySelector("#live-scan-status");
    const resultEl = document.querySelector("#live-scan-result");

    async function executeScan(rawUrl) {
      if (!input || !submitBtn || !statusEl || !resultEl) return;
      input.value = rawUrl;
      let target;
      try {
        target = normalizeTargetUrl(rawUrl);
      } catch (err) {
        statusEl.className = "ls-status error";
        statusEl.textContent = err.message;
        statusEl.hidden = false;
        return;
      }

      submitBtn.disabled = true;
      submitBtn.textContent = "Scanning...";
      statusEl.className = "ls-status";
      statusEl.textContent = `Auditing ${target} across 18 SEO, GEO (llms.txt), Schema & CRO rules...`;
      statusEl.hidden = false;

      try {
        let result = await tryNativeApi(target);
        if (!result) {
          if (target === "--demo") {
            throw new Error("Offline --demo profile requires the local server (`growthpilot --serve`) or a live URL.");
          }
          result = await scanInBrowser(target);
        }
        statusEl.className = "ls-status ok";
        statusEl.textContent = `Scan complete for ${result.target} — ${result.score}/100 (Grade ${result.grade})`;
        resultEl.hidden = false;
        renderScanResult(resultEl, result);
      } catch (err) {
        statusEl.className = "ls-status error";
        statusEl.textContent = err && err.message ? err.message : "Live scan could not reach this URL.";
        resultEl.hidden = true;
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
        executeScan(chip.dataset.scanSample);
      });
    });
  }

  document.addEventListener("DOMContentLoaded", initLiveScanner);
})();
