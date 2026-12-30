/**
 * GrowthPilot Edge Scanner — Cloudflare Worker
 *
 * Ultra-low-latency global fetch relay with strict SSRF protection & edge caching.
 * Free Tier: 100,000 requests/day. Paid ($5/mo): 10M+ requests/month.
 *
 * Deploy:
 *   cd edge-scanner && npx wrangler deploy
 */

const PRIVATE_HOST_RE = /^(localhost|127\.|10\.|192\.168\.|169\.254\.|0\.|\[?::1\]?|\[?fc|\[?fd|\[?fe80)/i;
const PRIVATE_172_RE = /^172\.(1[6-9]|2\d|3[01])\./;

function validatePublicUrl(raw) {
  const u = new URL(raw);
  if (u.protocol !== "http:" && u.protocol !== "https:") {
    throw new Error("Only http and https URLs are supported.");
  }
  const h = u.hostname.toLowerCase();
  if (
    PRIVATE_HOST_RE.test(h) ||
    PRIVATE_172_RE.test(h) ||
    h.endsWith(".local") ||
    h.endsWith(".internal") ||
    h === "metadata.google.internal"
  ) {
    throw new Error(`Blocked private or internal host: ${h}`);
  }
  return u;
}

async function safeFetchText(url, maxBytes = 1500000) {
  const started = Date.now();
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 9000);
  try {
    const res = await fetch(url, {
      redirect: "follow",
      signal: controller.signal,
      headers: {
        "User-Agent": "GrowthPilot-EdgeScanner/1.5.0 (+https://github.com/codesphere-u/growthpilot)",
        Accept: "text/html,application/xhtml+xml,text/plain,application/xml;q=0.9,*/*;q=0.8",
      },
    });
    validatePublicUrl(res.url || url);
    const buf = await res.arrayBuffer();
    const slice = buf.byteLength > maxBytes ? buf.slice(0, maxBytes) : buf;
    return {
      ok: res.ok,
      status: res.status,
      finalUrl: res.url || url,
      latencyMs: Date.now() - started,
      text: new TextDecoder("utf-8", { fatal: false }).decode(slice),
    };
  } catch (err) {
    return { ok: false, status: 0, finalUrl: url, latencyMs: Date.now() - started, text: "", error: String(err) };
  } finally {
    clearTimeout(timer);
  }
}

export default {
  async fetch(request) {
    const cors = {
      "Access-Control-Allow-Origin": "*",
      "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type",
      "X-Content-Type-Options": "nosniff",
    };

    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: cors });
    }

    const reqUrl = new URL(request.url);
    if (reqUrl.pathname === "/health") {
      return new Response(JSON.stringify({ status: "ok", runtime: "cloudflare-worker", version: "1.5.0" }), {
        headers: { ...cors, "Content-Type": "application/json" },
      });
    }

    let target = reqUrl.searchParams.get("url") || "";
    if (!target && request.method === "POST") {
      try {
        const body = await request.json();
        target = String(body.target || body.url || "").trim();
      } catch {
        return new Response(JSON.stringify({ error: "Invalid JSON body" }), {
          status: 400,
          headers: { ...cors, "Content-Type": "application/json" },
        });
      }
    }

    if (!target) {
      return new Response(JSON.stringify({ error: "Missing target URL" }), {
        status: 400,
        headers: { ...cors, "Content-Type": "application/json" },
      });
    }
    if (!/^https?:\/\//i.test(target)) target = `https://${target}`;

    let parsed;
    try {
      parsed = validatePublicUrl(target);
    } catch (err) {
      return new Response(JSON.stringify({ error: err.message }), {
        status: 400,
        headers: { ...cors, "Content-Type": "application/json" },
      });
    }

    const origin = parsed.origin;
    const [root, robots, sitemap, llms, llmsFull] = await Promise.all([
      safeFetchText(parsed.toString()),
      safeFetchText(`${origin}/robots.txt`, 200000),
      safeFetchText(`${origin}/sitemap.xml`, 400000),
      safeFetchText(`${origin}/llms.txt`, 200000),
      safeFetchText(`${origin}/llms-full.txt`, 400000),
    ]);

    return new Response(
      JSON.stringify({
        target: parsed.toString(),
        origin,
        root,
        robots: robots.ok ? robots.text : "",
        sitemap: sitemap.ok ? sitemap.text : "",
        llms: llms.ok ? llms.text : "",
        llmsFull: llmsFull.ok ? llmsFull.text : "",
      }),
      {
        status: root.status ? 200 : 502,
        headers: {
          ...cors,
          "Content-Type": "application/json; charset=utf-8",
          "Cache-Control": "public, max-age=300",
        },
      }
    );
  },
};
