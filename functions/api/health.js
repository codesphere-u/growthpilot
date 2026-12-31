/**
 * Cloudflare Pages Function — GET /api/health
 */
export async function onRequestGet() {
  return new Response(
    JSON.stringify({
      status: "ok",
      tool: "growthpilot",
      runtime: "cloudflare-pages-function",
      version: "2.0.0",
      auth_required: false,
    }),
    {
      headers: {
        "Content-Type": "application/json; charset=utf-8",
        "Access-Control-Allow-Origin": "*",
        "X-Content-Type-Options": "nosniff",
      },
    }
  );
}
