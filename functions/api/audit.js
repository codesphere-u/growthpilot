/**
 * Cloudflare Pages Function — POST/GET /api/audit
 * Reuses the hardened SSRF-safe, rate-limited edge scanner logic for zero-cost Cloudflare Pages deployments.
 */
import { handleAuditRequest } from "../../edge-scanner/worker.js";

export async function onRequest(context) {
  return handleAuditRequest(context.request);
}
