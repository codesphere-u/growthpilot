# GrowthPilot Deployment Guide (Zero-Cost Public Infrastructure)

GrowthPilot v2.0 is designed to run on 100% free-tier infrastructure with zero databases and zero user-management overhead.

## 1. GitHub Pages (Static Public Frontend)

Push to `main` and `.github/workflows/pages.yml` automatically deploys `website/` to:
`https://codesphere-u.github.io/growthpilot/`

## 2. Cloudflare Pages Free (Frontend + Same-Origin Edge API)

The repository includes root `wrangler.toml` (`pages_build_output_dir = "website"`) plus Cloudflare Pages Functions in `functions/api/audit.js` and `functions/api/health.js`.

```bash
npx wrangler pages deploy website --project-name growthpilot-dragon-platform
```

Once deployed on Cloudflare Pages, the frontend automatically detects and uses the same-origin `/api/audit` endpoint for full HTML and HTTP security/performance header extraction.

## 3. Cloudflare Workers Free (Standalone Edge Scanner)

Deploy the standalone hardened edge worker (100,000 requests/day on the free tier):

```bash
cd edge-scanner && npx wrangler deploy
```

Security controls built into `edge-scanner/worker.js`:
- Per-IP sliding-window rate limiting (25 req/min)
- 4 KB request body cap and 1.5 MB upstream read cap
- Manual redirect-hop SSRF re-validation (max 5 hops)
- Private IPv4/IPv6, CGNAT, loopback, and cloud metadata blocking
- Text-only MIME-type validation

## 4. Local Self-Hosted Studio & REST API

```bash
python3 skills/growthpilot/scripts/growthpilot.py --serve --host 127.0.0.1 --port 8787
```

## 5. GitHub Actions Automation

- `.github/workflows/web-audit.yml`: On-demand deep crawl via `workflow_dispatch` or issues labeled `live-audit` (produces JSON, CSV, SARIF, HTML, and deploy pack artifacts).
- `.github/workflows/scheduled-audit.yml`: Weekly scheduled audit and SEO/GEO regression detector.
- `.github/workflows/dogfood-and-security.yml`: PR gate self-auditing `website/`, SSRF blocks, CSV export, and MCP protocol.
