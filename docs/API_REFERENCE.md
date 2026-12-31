# GrowthPilot Public API Reference

All GrowthPilot API endpoints are open-access with zero authentication and zero mandatory API keys.

## Endpoints

| Endpoint | Method | Runtime | Description |
| :--- | :---: | :--- | :--- |
| `/api/health` | `GET` | Python `--serve`, Cloudflare Pages/Worker | Health probe and version metadata |
| `/api/audit` | `POST` | Python `--serve`, Cloudflare Pages/Worker | Run deterministic website audit |
| `/api/analyze-copy` | `POST` | Python `--serve` | Score and rewrite landing page copy |
| `/mcp` | `POST` | Python `--serve` | Streamable HTTP MCP JSON-RPC 2.0 endpoint |

## Example: Run Full Audit with CSV Export

```bash
curl -X POST http://127.0.0.1:8787/api/audit \
  -H "Content-Type: application/json" \
  -d '{"target":"https://codesphere-u.github.io/growthpilot/","max_pages":10,"include_csv":true}'
```

## Example: Analyze Copy for CRO & Anti-Slop

```bash
curl -X POST http://127.0.0.1:8787/api/analyze-copy \
  -H "Content-Type: application/json" \
  -d '{"product_name":"GrowthPilot","text":"Audit any website across 18 deterministic SEO, GEO, and security checks. Get Started now."}'
```

## CLI Export Flags

```bash
python3 skills/growthpilot/scripts/growthpilot.py https://example.com \
  --max-pages 20 \
  --output-dir ./growthpilot-out \
  --csv ./growthpilot-out/growth-findings.csv \
  --sarif ./growthpilot-out/growthpilot.sarif
```
