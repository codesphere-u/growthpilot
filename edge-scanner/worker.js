/**
 * GrowthPilot Dragon Intelligence Edge Scanner — Cloudflare Worker
 *
 * Open-source, public-access, zero-auth edge telemetry worker with:
 * - Sliding-window per-IP rate limiting (25 req/min per isolate)
 * - Strict SSRF protection + manual redirect-hop re-validation (max 5 hops)
 * - Private IPv4/IPv6, CGNAT, loopback, and cloud metadata endpoint blocking
 * - Text-only Content-Type validation (cannot be abused as a binary open proxy)
 * - Real HTTP security & performance header extraction
 *
 * Deploy free (100,000 req/day on Cloudflare Workers Free):
 *   cd edge-scanner && npx wrangler deploy
 */

const VERSION = "2.0.0";
const MAX_URL_LEN = 2048;
const MAX_BODY_BYTES = 4096;
const MAX_REDIRECTS = 5;
const RATE_LIMIT_WINDOW_MS = 60_000;
const RATE_LIMIT_MAX = 25;

const PRIVATE_HOST_RE =
  /^(localhost|127\.|10\.|192\.168\.|169\.254\.|0\.|\[?::1\]?|\[?::ffff:127\.|\[?::ffff:10\.|\[?::ffff:192\.168\.|\[?::ffff:169\.254\.|\[?fc|\[?fd|\[?fe80)/i;
const PRIVATE_172_RE = /^172\.(1[6-9]|2\d|3[01])\./;
const CGNAT_100_RE = /^100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\./;
const BLOCKED_HOSTS = new Set([
  "localhost",
  "metadata.google.internal",
  "metadata.goog",
  "instance-data",
  "169.254.169.254",
  "fd00:ec2::254",
]);

const TRACKED_HEADERS = [
  "strict-transport-security",
  "content-security-policy",
  "x-content-type-options",
  "x-frame-options",
  "referrer-policy",
  "permissions-policy",
  "cache-control",
  "content-encoding",
  "server",
  "access-control-allow-origin",
];

const TEXT_MIME_RE = /^(text\/|application\/(?:xhtml\+xml|xml|json|ld\+json|rss\+xml|atom\+xml))/i;

const rateBuckets = new Map();

function checkRateLimit(ip) {
  const now = Date.now();
  const key = ip || "anonymous";
  const prev = (rateBuckets.get(key) || []).filter((ts) => now - ts < RATE_LIMIT_WINDOW_MS);
  if (prev.length >= RATE_LIMIT_MAX) {
    rateBuckets.set(key, prev);
    return { allowed: false, remaining: 0 };
  }
  prev.push(now);
  rateBuckets.set(key, prev);
  if (rateBuckets.size > 2000) {
    for (const [k, list] of rateBuckets.entries()) {
      if (!list.length || now - list[list.length - 1] >= RATE_LIMIT_WINDOW_MS) {
        rateBuckets.delete(k);
      }
    }
  }
  return { allowed: true, remaining: Math.max(0, RATE_LIMIT_MAX - prev.length) };
}

export function validatePublicUrl(raw) {
  if (typeof raw !== "string" || !raw.trim() || raw.length > MAX_URL_LEN) {
    throw new Error("Invalid or oversized URL (max 2048 characters).");
  }
  const u = new URL(raw.trim());
  if (u.protocol !== "http:" && u.protocol !== "https:") {
    throw new Error("Only http and https URLs are supported.");
  }
  if (u.username || u.password) {
    throw new Error("URLs containing embedded credentials are not allowed.");
  }
  const h = u.hostname.toLowerCase().replace(/\.$/, "");
  if (
    !h ||
    BLOCKED_HOSTS.has(h) ||
    PRIVATE_HOST_RE.test(h) ||
    PRIVATE_172_RE.test(h) ||
    CGNAT_100_RE.test(h) ||
    h.endsWith(".local") ||
    h.endsWith(".internal") ||
    h.endsWith(".localhost") ||
    /^\d+$/.test(h)
  ) {
    throw new Error(`Blocked private, loopback, or metadata host: ${h}`);
  }
  return u;
}

function extractHeaders(headers) {
  const out = {};
  for (const name of TRACKED_HEADERS) {
    const val = headers.get(name);
    if (val) out[name] = val.slice(0, 300);
  }
  return out;
}

export async function safeFetchText(initialUrl, maxBytes = 1_500_000) {
  const started = Date.now();
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 9000);
  let currentUrl = initialUrl;

  try {
    for (let hop = 0; hop <= MAX_REDIRECTS; hop += 1) {
      validatePublicUrl(currentUrl);
      const res = await fetch(currentUrl, {
        redirect: "manual",
        signal: controller.signal,
        headers: {
          "User-Agent": `GrowthPilot-EdgeScanner/${VERSION} (+https://github.com/codesphere-u/growthpilot)`,
          Accept: "text/html,application/xhtml+xml,text/plain,application/xml;q=0.9,*/*;q=0.5",
        },
      });

      if (res.status >= 300 && res.status < 400) {
        const loc = res.headers.get("location");
        if (!loc) {
          return {
            ok: false,
            status: res.status,
            finalUrl: currentUrl,
            latencyMs: Date.now() - started,
            headers: extractHeaders(res.headers),
            text: "",
            error: "Redirect response missing Location header.",
          };
        }
        currentUrl = new URL(loc, currentUrl).toString();
        continue;
      }

      const contentType = (res.headers.get("content-type") || "").split(";")[0].trim();
      if (contentType && !TEXT_MIME_RE.test(contentType)) {
        return {
          ok: false,
          status: res.status,
          finalUrl: currentUrl,
          latencyMs: Date.now() - started,
          headers: extractHeaders(res.headers),
          text: "",
          error: `Unsupported non-text content-type: ${contentType}`,
        };
      }

      const buf = await res.arrayBuffer();
      const slice = buf.byteLength > maxBytes ? buf.slice(0, maxBytes) : buf;
      return {
        ok: res.ok,
        status: res.status,
        finalUrl: currentUrl,
        latencyMs: Date.now() - started,
        bytes: buf.byteLength,
        headers: extractHeaders(res.headers),
        text: new TextDecoder("utf-8", { fatal: false }).decode(slice),
      };
    }

    return {
      ok: false,
      status: 0,
      finalUrl: currentUrl,
      latencyMs: Date.now() - started,
      headers: {},
      text: "",
      error: `Exceeded maximum redirect hops (${MAX_REDIRECTS}).`,
    };
  } catch (err) {
    return {
      ok: false,
      status: 0,
      finalUrl: currentUrl,
      latencyMs: Date.now() - started,
      headers: {},
      text: "",
      error: err instanceof Error ? err.message : String(err),
    };
  } finally {
    clearTimeout(timer);
  }
}

export async function handleAuditRequest(request) {
  const cors = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
  };

  if (request.method === "OPTIONS") {
    return new Response(null, { status: 204, headers: cors });
  }

  const reqUrl = new URL(request.url);
  if (reqUrl.pathname === "/health" || reqUrl.pathname === "/api/health") {
    return new Response(
      JSON.stringify({
        status: "ok",
        tool: "growthpilot",
        runtime: "cloudflare-edge",
        version: VERSION,
        auth_required: false,
      }),
      { headers: { ...cors, "Content-Type": "application/json; charset=utf-8" } }
    );
  }

  const clientIp = request.headers.get("CF-Connecting-IP") || request.headers.get("X-Forwarded-For") || "anonymous";
  const rl = checkRateLimit(clientIp);
  if (!rl.allowed) {
    return new Response(
      JSON.stringify({ error: `Rate limit exceeded (max ${RATE_LIMIT_MAX} requests/minute per IP).` }),
      {
        status: 429,
        headers: {
          ...cors,
          "Content-Type": "application/json; charset=utf-8",
          "Retry-After": "60",
          "X-RateLimit-Remaining": "0",
        },
      }
    );
  }

  let target = reqUrl.searchParams.get("url") || "";
  if (!target && request.method === "POST") {
    const contentLen = Number(request.headers.get("content-length") || "0");
    if (contentLen > MAX_BODY_BYTES) {
      return new Response(JSON.stringify({ error: "Request body exceeds 4 KB limit." }), {
        status: 413,
        headers: { ...cors, "Content-Type": "application/json; charset=utf-8" },
      });
    }
    try {
      const rawText = await request.text();
      if (rawText.length > MAX_BODY_BYTES) {
        return new Response(JSON.stringify({ error: "Request body exceeds 4 KB limit." }), {
          status: 413,
          headers: { ...cors, "Content-Type": "application/json; charset=utf-8" },
        });
      }
      const body = JSON.parse(rawText || "{}");
      target = String(body.target || body.url || "").trim();
    } catch {
      return new Response(JSON.stringify({ error: "Invalid JSON body." }), {
        status: 400,
        headers: { ...cors, "Content-Type": "application/json; charset=utf-8" },
      });
    }
  }

  if (!target) {
    return new Response(JSON.stringify({ error: "Missing target URL." }), {
      status: 400,
      headers: { ...cors, "Content-Type": "application/json; charset=utf-8" },
    });
  }
  if (!/^https?:\/\//i.test(target)) target = `https://${target}`;

  let parsed;
  try {
    parsed = validatePublicUrl(target);
  } catch (err) {
    return new Response(JSON.stringify({ error: err instanceof Error ? err.message : String(err) }), {
      status: 400,
      headers: { ...cors, "Content-Type": "application/json; charset=utf-8" },
    });
  }

  const origin = parsed.origin;
  const [root, robots, sitemap, llms, llmsFull] = await Promise.all([
    safeFetchText(parsed.toString(), 1_500_000),
    safeFetchText(`${origin}/robots.txt`, 200_000),
    safeFetchText(`${origin}/sitemap.xml`, 400_000),
    safeFetchText(`${origin}/llms.txt`, 200_000),
    safeFetchText(`${origin}/llms-full.txt`, 400_000),
  ]);

  return new Response(
    JSON.stringify({
      tool: "growthpilot",
      version: VERSION,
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
        "X-RateLimit-Remaining": String(rl.remaining),
      },
    }
  );
}

export default {
  async fetch(request) {
    return handleAuditRequest(request);
  },
};
