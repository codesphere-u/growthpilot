#!/usr/bin/env python3
"""GrowthPilot — Autonomous Zero-to-One Marketing, SEO, GEO/AEO, CRO & Launch Engine.

Zero-dependency Python 3.10+ marketing & growth engine that:
1. Audits any local codebase or live URL across 6 pillars and 18 deterministic rules
   (Technical SEO, GEO/AEO AI Search Citability, Schema.org JSON-LD, OpenGraph/Social,
   CRO & Anti-Slop Copywriting, and Launch & Growth Infrastructure).
2. Auto-generates & writes missing `llms.txt`, `llms-full.txt`, `robots.txt`,
   `sitemap.xml`, Schema.org JSON-LD, `LAUNCH_PLAYBOOK.md`, and `PROGRAMMATIC_SEO.md` (`--fix`).
3. Scores and rewrites headlines & landing copy using PAS, JTBD, and Direct-Outcome frameworks.
4. Renders a self-contained interactive HTML Growth Command Center (`growthpilot-report.html`)
   and SARIF 2.1.0 report (`--sarif`).
5. Runs as a zero-dependency Model Context Protocol (MCP) JSON-RPC 2.0 server over stdio (`--mcp`).
"""

from __future__ import annotations

import argparse
import concurrent.futures
import csv
import dataclasses
import html
import io
import ipaddress
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Literal

VERSION = "2.0.0"

Severity = Literal["critical", "high", "medium", "low"]
SEVERITY_ORDER: dict[str, int] = {"none": 99, "low": 1, "medium": 2, "high": 3, "critical": 4}

EXCLUDED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".next",
    "dist",
    "build",
    "site",
    ".docusaurus",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "growthpilot-out",
    "tests",
    "__tests__",
    "Library",
    "AppData",
}

AI_SLOP_WORDS = (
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
)

CTA_PATTERNS = re.compile(
    r"\b(?:get started|start free|try free|book a demo|install|pip install|npx |uvx |brew install|sign up|launch|download|deploy now|join waitlist)\b",
    re.IGNORECASE,
)

PROOF_PATTERNS = re.compile(
    r"(?:\b\d+(?:\.\d+)?%|\b\d+x\b|\b\d+\s*(?:ms|seconds|minutes|users|teams|stars|tests|rules|checks)\b|\b(?:benchmark|case study|testimonial|trusted by|open-source|mit license|soc2|gdpr|zero-dependency)\b)",
    re.IGNORECASE,
)

ANALYTICS_PATTERNS = re.compile(
    r"\b(?:plausible|posthog|gtag|googletagmanager|google-analytics|umami|fathom|mixpanel|amplitude| segment|@vercel/analytics| clarity)\b",
    re.IGNORECASE,
)

AI_BOTS = ("OAI-SearchBot", "GPTBot", "ClaudeBot", "PerplexityBot", "Google-Extended")


@dataclasses.dataclass
class Finding:
    rule_id: str
    pillar: str
    severity: Severity
    title: str
    description: str
    remediation: str
    location: str
    points_lost: int


@dataclasses.dataclass
class ProjectProfile:
    name: str
    tagline: str
    description: str
    category: str
    framework: str
    site_url: str
    target_label: str
    routes: list[str]
    features: list[str]
    keywords: list[str]
    competitors: list[str]
    install_cmd: str
    # Detected signal flags
    has_title: bool = False
    title_text: str = ""
    has_meta_desc: bool = False
    meta_desc_text: str = ""
    has_canonical: bool = False
    has_sitemap: bool = False
    has_h1: bool = False
    images_missing_alt: int = 0
    has_llms_txt: bool = False
    has_llms_full_txt: bool = False
    has_robots_txt: bool = False
    has_ai_crawler_rules: bool = False
    citability_count: int = 0
    has_json_ld: bool = False
    has_manifest: bool = False
    has_og_tags: bool = False
    has_twitter_tags: bool = False
    has_clear_cta: bool = False
    slop_words_found: list[str] = dataclasses.field(default_factory=list)
    proof_count: int = 0
    has_launch_assets: bool = False
    has_analytics: bool = False
    primary_file: str = "README.md"
    faqs: list[dict[str, str]] = dataclasses.field(default_factory=list)
    subpage_issues: list[str] = dataclasses.field(default_factory=list)
    duplicate_keywords: list[str] = dataclasses.field(default_factory=list)
    play_store_url: str = ""
    web_app_url: str = ""
    legal_entity: str = ""
    archetype: str = "devtools"
    service_categories: list[str] = dataclasses.field(default_factory=list)
    page_audits: list[dict[str, Any]] = dataclasses.field(default_factory=list)
    schema_types_found: list[str] = dataclasses.field(default_factory=list)
    http_status: int = 0
    final_url: str = ""
    crawl_delay_s: float = 0.0
    ai_bots_allowed: list[str] = dataclasses.field(default_factory=list)
    ssr_excerpt: str = ""
    ssr_unmounted_faqs: int = 0
    avg_latency_ms: int = 0
    broken_routes: list[str] = dataclasses.field(default_factory=list)
    response_headers: dict[str, str] = dataclasses.field(default_factory=dict)
    html_bytes: int = 0
    scripts_count: int = 0
    render_blocking_scripts: int = 0
    stylesheets_count: int = 0
    images_count: int = 0
    inline_script_bytes: int = 0
    mixed_content_urls: list[str] = dataclasses.field(default_factory=list)


RULE_DEFINITIONS: dict[str, tuple[str, Severity, str, str, int]] = {
    "MKT001": (
        "Technical SEO",
        "high",
        "Missing page <title> or framework metadata.title",
        "Add a 35-60 character <title> or Next.js/Astro metadata.title with primary keyword + brand.",
        7,
    ),
    "MKT002": (
        "Technical SEO",
        "high",
        "Missing or weak meta description (<50 or >165 chars)",
        "Add a 110-155 character <meta name=\"description\"> stating concrete product outcome.",
        6,
    ),
    "MKT003": (
        "Technical SEO",
        "medium",
        "Missing canonical URL declaration",
        "Add <link rel=\"canonical\" href=\"...\"> or framework alternates.canonical to prevent duplicate indexing.",
        3,
    ),
    "MKT004": (
        "Technical SEO",
        "medium",
        "Missing sitemap.xml or dynamic sitemap route",
        "Generate public/sitemap.xml or app/sitemap.ts listing all public indexable routes.",
        2,
    ),
    "MKT005": (
        "Technical SEO",
        "low",
        "Missing primary <h1> heading or images missing alt attributes",
        "Ensure every landing page has a clear <h1> headline and descriptive alt attributes on images.",
        2,
    ),
    "MKT006": (
        "GEO & AI Search",
        "high",
        "Missing /llms.txt machine-readable index for AI answer engines",
        "Add llms.txt at the root or public/llms.txt so ChatGPT Search, Claude, and Perplexity cite your product accurately.",
        8,
    ),
    "MKT007": (
        "GEO & AI Search",
        "medium",
        "Missing /llms-full.txt deep retrieval context file",
        "Add llms-full.txt containing full architecture, CLI/API reference, benchmarks, and FAQs for AI ingestion.",
        4,
    ),
    "MKT008": (
        "GEO & AI Search",
        "medium",
        "Missing robots.txt or explicit AI search crawler directives",
        "Create robots.txt allowing OAI-SearchBot, PerplexityBot, ClaudeBot, and GPTBot with a Sitemap pointer.",
        5,
    ),
    "MKT009": (
        "GEO & AI Search",
        "low",
        "Low factual citability density (few quantified metrics or FAQ blocks)",
        "Add concrete numbers, latency/cost benchmarks, comparison tables, and direct Q&A blocks that LLMs quote.",
        3,
    ),
    "MKT010": (
        "Structured Data",
        "high",
        "Missing Schema.org JSON-LD structured data (application/ld+json)",
        "Embed SoftwareApplication, WebSite, Organization, or FAQPage JSON-LD schema for rich search snippets.",
        11,
    ),
    "MKT011": (
        "Structured Data",
        "low",
        "Missing web app manifest (manifest.webmanifest / manifest.json)",
        "Add manifest.webmanifest with app name, short_name, icons, and theme_color.",
        4,
    ),
    "MKT012": (
        "Social & Viral Graph",
        "high",
        "Missing OpenGraph tags (og:title, og:description, og:image)",
        "Add og:title, og:description, and a 1200x630 og:image so shared links render rich cards on X, Slack, Discord, and LinkedIn.",
        10,
    ),
    "MKT013": (
        "Social & Viral Graph",
        "medium",
        "Missing X/Twitter large summary card metadata (twitter:card)",
        "Add <meta name=\"twitter:card\" content=\"summary_large_image\"> and twitter:title/twitter:image.",
        5,
    ),
    "MKT014": (
        "CRO & Copy Clarity",
        "high",
        "Missing clear above-the-fold Call-to-Action (CTA) or 1-line quickstart",
        "Add an unmistakable primary CTA ('Start Free', 'Book Demo', or a copy-pasteable 1-line install command).",
        7,
    ),
    "MKT015": (
        "CRO & Copy Clarity",
        "medium",
        "AI-slop / buzzword inflation detected in copywriting",
        "Replace vague hype ('revolutionary', 'seamlessly', 'unleash', 'delve') with concrete mechanisms and measurable outcomes.",
        4,
    ),
    "MKT016": (
        "CRO & Copy Clarity",
        "medium",
        "Low social proof or trust signal density",
        "Surface concrete proof: benchmark numbers, test count, security guarantees, customer quotes, or open-source license.",
        4,
    ),
    "MKT017": (
        "Launch & Growth",
        "medium",
        "Missing multi-channel launch playbook & programmatic SEO positioning",
        "Run `growthpilot . --fix` to generate marketing/LAUNCH_PLAYBOOK.md and marketing/PROGRAMMATIC_SEO.md.",
        10,
    ),
    "MKT018": (
        "Launch & Growth",
        "low",
        "No analytics or conversion attribution hook detected",
        "Add privacy-friendly analytics (Plausible, PostHog, Umami, Vercel Analytics, or UTM capture) to measure channel ROI.",
        5,
    ),
}

PILLAR_MAX_POINTS: dict[str, int] = {
    "Technical SEO": 20,
    "GEO & AI Search": 20,
    "Structured Data": 15,
    "Social & Viral Graph": 15,
    "CRO & Copy Clarity": 15,
    "Launch & Growth": 15,
}


def _is_unsafe_broad_root(target: Path) -> bool:
    resolved = target.resolve()
    return resolved == resolved.parent or resolved == Path.home().resolve()


def _is_private_or_reserved_ip(ip_str: str) -> bool:
    """Return True if an IPv4/IPv6 address is loopback, private, link-local, or reserved."""
    try:
        addr = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return bool(
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    )


def _validate_public_url(url: str, allow_private_net: bool = False) -> None:
    """Enforce HTTP(S) scheme and SSRF protection against private/link-local/metadata IPs."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme.lower() not in {"http", "https"}:
        raise ValueError(f"Unsupported URL scheme `{parsed.scheme}` (only http/https allowed)")
    host = parsed.hostname
    if not host:
        raise ValueError(f"URL is missing a hostname: {url}")
    if allow_private_net:
        return
    lower_host = host.lower().rstrip(".")
    if lower_host in {"localhost", "metadata.google.internal"} or lower_host.endswith((".local", ".internal")):
        raise ValueError(f"Blocked private/internal host `{host}` (pass --allow-private-net for local dev)")
    try:
        ipaddress.ip_address(host)
        if _is_private_or_reserved_ip(host):
            raise ValueError(f"Blocked private/reserved IP `{host}` (pass --allow-private-net for local dev)")
        return
    except ValueError as ip_err:
        if "Blocked private" in str(ip_err):
            raise
    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except OSError:
        return
    for info in infos:
        sockaddr = info[4]
        if sockaddr and _is_private_or_reserved_ip(str(sockaddr[0])):
            raise ValueError(
                f"Blocked SSRF target `{host}` resolving to private/reserved IP `{sockaddr[0]}` "
                "(pass --allow-private-net for local dev)"
            )


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Redirect handler that re-validates every redirect hop against SSRF rules."""

    def __init__(self, allow_private_net: bool = False) -> None:
        super().__init__()
        self._allow_private_net = allow_private_net

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> urllib.request.Request | None:
        _validate_public_url(newurl, allow_private_net=self._allow_private_net)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _build_http_opener(allow_private_net: bool = False) -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(_SafeRedirectHandler(allow_private_net=allow_private_net))


def load_enterprise_config(config_path: Path | None = None, target_dir: Path | None = None) -> dict[str, Any]:
    """Load optional growthpilot.config.json for enterprise governance and white-label branding."""
    candidate: Path | None = config_path
    if candidate is None and target_dir is not None and target_dir.is_dir():
        auto_cfg = target_dir / "growthpilot.config.json"
        if auto_cfg.is_file():
            candidate = auto_cfg
    if candidate is None or not candidate.is_file():
        return {}
    try:
        raw = json.loads(candidate.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _clean_line(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _extract_slop_words(text: str) -> list[str]:
    stripped_code = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)
    stripped_code = re.sub(r"`[^`\n]+`", " ", stripped_code)
    low = stripped_code.lower()
    found: list[str] = []
    for word in AI_SLOP_WORDS:
        if re.search(rf"\b{re.escape(word)}\b", low) and word not in found:
            found.append(word)
    return found


def analyze_copy_cro(
    text: str,
    product_name: str = "Your Product",
    archetype: str = "devtools",
    web_app_url: str = "",
) -> dict[str, Any]:
    """Score headline or landing page copy for CRO clarity, CTA strength, proof, and AI-slop."""
    cleaned = text.strip()
    words = re.findall(r"[^\W_]+(?:'[^\W_]+)*", cleaned)
    word_count = len(words)
    sentences = [s.strip() for s in re.split(r"[.!?]+", cleaned) if s.strip()]
    avg_sentence_len = round(word_count / max(1, len(sentences)), 1)

    slop = _extract_slop_words(cleaned)
    has_cta = bool(CTA_PATTERNS.search(cleaned))
    proof_matches = PROOF_PATTERNS.findall(cleaned)
    has_numbers = bool(re.search(r"\b\d+", cleaned))

    clarity_score = 85
    if avg_sentence_len > 26:
        clarity_score -= 20
    if word_count < 6:
        clarity_score -= 25
    clarity_score -= min(35, len(slop) * 12)
    clarity_score = max(15, min(100, clarity_score))

    cta_score = 92 if has_cta else 35
    proof_score = min(100, 40 + len(proof_matches) * 20 + (15 if has_numbers else 0))
    anti_slop_score = max(0, 100 - len(slop) * 22)

    overall = round((clarity_score * 0.30) + (cta_score * 0.25) + (proof_score * 0.25) + (anti_slop_score * 0.20))

    issues: list[str] = []
    if slop:
        issues.append(f"Contains low-trust buzzwords ({', '.join(slop)}) that trigger reader skepticism.")
    if not has_cta:
        issues.append("No explicit Call-to-Action or immediate quickstart command found.")
    if not proof_matches:
        issues.append("Lacks quantified proof (numbers, latency, percentage gain, or concrete timeframe).")
    if avg_sentence_len > 26:
        issues.append(f"Average sentence length is {avg_sentence_len} words (aim for 12-20 words for instant scanning).")

    if archetype == "marketplace_app" or any(
        w in cleaned.lower() for w in ("marketplace", "taskers", "instant hire", "mobile money", "hire help")
    ):
        cta_dest = f" on {web_app_url} or Google Play" if web_app_url else " on Web or Google Play"
        rewrites = {
            "pas_framework": (
                f"Stop risking cash or wasting days on unverified word-of-mouth referrals. {product_name} matches you "
                f"with ID-verified local taskers in minutes and protects every payment in escrow until the job is done."
            ),
            "jtbd_framework": (
                f"{product_name}: Post a job for free, compare transparent bids or use Instant Hire, and release payment "
                f"via Mobile Money only when both sides confirm the work is complete{cta_dest}."
            ),
            "direct_metric_hero": (
                f"Hire verified help or find paid local gigs in minutes with {product_name}: 100% escrow-protected "
                f"payments, live map matching, and instant Mobile Money payouts."
            ),
        }
    elif archetype == "ecommerce" or any(w in cleaned.lower() for w in ("add to cart", "free shipping", "shop now", "storefront")):
        rewrites = {
            "pas_framework": (
                f"Tired of slow shipping and guessing quality online? {product_name} delivers vetted products directly to your door "
                f"with transparent pricing, verified buyer reviews, and hassle-free returns."
            ),
            "jtbd_framework": (
                f"{product_name}: Compare exact specs, check real-time stock, and check out in 30 seconds "
                f"with tracked delivery and a 30-day satisfaction guarantee."
            ),
            "direct_metric_hero": (
                f"Shop {product_name} with confidence: fast dispatch, verified quality, and 30-second one-click checkout."
            ),
        }
    elif archetype == "b2b_saas":
        rewrites = {
            "pas_framework": (
                f"Stop losing hours to spreadsheets and disconnected tools. {product_name} gives your team a single workspace "
                f"with live visibility, automated workflows, and predictable results in minutes."
            ),
            "jtbd_framework": (
                f"{product_name}: Connect your data in under 2 minutes, automate repetitive tasks, and measure real ROI "
                f"without engineering bottlenecks or long onboarding calls."
            ),
            "direct_metric_hero": (
                f"Save 10+ hours every week with {product_name}. Start free in 60 seconds, zero credit card required."
            ),
        }
    else:
        rewrites = {
            "pas_framework": (
                f"Stop losing hours to manual workflows. {product_name} automates the entire pipeline "
                f"in under 60 seconds with zero configuration. Try it free in one command."
            ),
            "jtbd_framework": (
                f"{product_name}: The deterministic engine for teams that need production-ready results "
                f"in minutes instead of weeks, with zero external dependencies and 100% verifiable checks."
            ),
            "direct_metric_hero": (
                f"Ship faster with {product_name}: cut setup time by 90%, verify every check locally, "
                f"and go live in 1 command."
            ),
        }

    return {
        "overall_cro_score": overall,
        "clarity_score": clarity_score,
        "cta_score": cta_score,
        "proof_score": proof_score,
        "anti_slop_score": anti_slop_score,
        "word_count": word_count,
        "avg_sentence_words": avg_sentence_len,
        "slop_words": slop,
        "has_cta": has_cta,
        "proof_signals_count": len(proof_matches),
        "issues": issues,
        "rewrites": rewrites,
    }


def build_demo_profile() -> ProjectProfile:
    """Return a realistic zero-marketing startup project profile for instant `--demo` preview."""
    return ProjectProfile(
        name="PulseForge",
        tagline="Real-time API latency & spend observability for AI engineering teams",
        description=(
            "PulseForge is a lightweight observability proxy and CLI that tracks LLM token latency, "
            "provider fallbacks, and endpoint error budgets in real time without SDK lock-in."
        ),
        category="Developer Tools / AI Infrastructure",
        framework="Next.js App Router + Python CLI",
        site_url="https://pulseforge.dev",
        target_label="built-in-demo (PulseForge)",
        routes=["/", "/pricing", "/docs", "/changelog", "/compare"],
        features=[
            "Sub-2ms streaming proxy for OpenAI, Anthropic, and Gemini APIs",
            "Automatic p95 latency regression alerts in GitHub Pull Requests",
            "Zero-SDK deployment via single environment base-URL swap",
            "Self-hosted Docker & local CLI trace inspector",
        ],
        keywords=[
            "llm observability",
            "ai api latency tracker",
            "openai proxy",
            "token cost monitoring",
            "ai gateway alternative",
            "llm telemetry",
        ],
        competitors=["Helicone", "LangSmith", "Portkey"],
        install_cmd="uvx pulseforge start",
        has_title=True,
        title_text="PulseForge — Real-Time AI API Observability",
        has_meta_desc=False,
        meta_desc_text="",
        has_canonical=False,
        has_sitemap=False,
        has_h1=True,
        images_missing_alt=2,
        has_llms_txt=False,
        has_llms_full_txt=False,
        has_robots_txt=False,
        has_ai_crawler_rules=False,
        citability_count=3,
        has_json_ld=False,
        has_manifest=False,
        has_og_tags=False,
        has_twitter_tags=False,
        has_clear_cta=True,
        slop_words_found=["revolutionary", "seamlessly"],
        proof_count=3,
        has_launch_assets=False,
        has_analytics=False,
        primary_file="app/layout.tsx",
    )


def _strip_tags(raw: str) -> str:
    return _clean_line(html.unescape(re.sub(r"<[^>]+>", " ", raw)))


def _infer_market_positioning(profile: ProjectProfile) -> None:
    blob = f"{profile.name} {profile.tagline} {profile.description} {' '.join(profile.keywords)}".lower()
    if any(k in blob for k in ("marketplace", "gigs", "taskers", "instant hire", "mobile money", "hire help")):
        profile.archetype = "marketplace_app"
        profile.category = "On-Demand Gig & Service Marketplace (Web + Mobile App)"
        profile.competitors = [
            "Informal WhatsApp & Word-of-Mouth Hiring",
            "Unverified Local Classifieds & Directories",
            "High-Fee Legacy Freelance Marketplaces",
        ]
        if profile.web_app_url:
            profile.install_cmd = f"Open {profile.web_app_url} or install on Google Play ({profile.site_url})"
        else:
            profile.install_cmd = f"Visit {profile.site_url} or install via Google Play"
    elif "shopify" in profile.framework.lower() or any(
        k in blob for k in ("ecommerce", "e-commerce", "online store", "add to cart", "shop now", "free shipping")
    ):
        profile.archetype = "ecommerce"
        profile.category = "Direct-to-Consumer E-Commerce & Storefront"
        profile.competitors = ["Amazon / Big-Box Marketplaces", "Unverified Social Resellers", "Legacy Retail Stores"]
        profile.install_cmd = f"Shop online at {profile.site_url}"
    elif any(f in profile.framework for f in ("Next.js", "Astro", "SvelteKit", "React", "Webflow", "Framer", "WordPress", "Live Website")) and not any(
        cmd in profile.install_cmd for cmd in ("pip ", "uvx ", "npx ", "brew ", "cargo ")
    ):
        profile.archetype = "b2b_saas"


def _audit_single_html_page(raw_html: str, route_path: str, brand_lower: str) -> dict[str, Any]:
    title_m = re.search(r"<title[^>]*>(.*?)</title>", raw_html, re.IGNORECASE | re.DOTALL)
    page_title = _strip_tags(title_m.group(1)) if title_m else ""
    desc_m = re.search(
        r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)["\']|<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']description["\']',
        raw_html,
        re.IGNORECASE,
    )
    page_desc = _clean_line(html.unescape(desc_m.group(1) or desc_m.group(2) or "")) if desc_m else ""
    has_canon = bool(re.search(r'<link[^>]+rel=["\']canonical["\']', raw_html, re.IGNORECASE))
    h1_matches = re.findall(r"<h1[\s>]", raw_html, re.IGNORECASE)
    missing_alt = 0
    for img_tag in re.findall(r"<img\b[^>]*>", raw_html, re.IGNORECASE):
        if not re.search(r'\balt=["\'][^"\']+["\']', img_tag, re.IGNORECASE):
            missing_alt += 1
    empty_headings = len(re.findall(r"<h[1-4][^>]*>\s*</h[1-4]>", raw_html, re.IGNORECASE))

    issues: list[str] = []
    if not page_title:
        issues.append("Missing <title>")
    elif brand_lower and len(brand_lower) >= 3 and page_title.lower().count(brand_lower) >= 2:
        issues.append(f"Duplicate brand suffix in <title> ('{page_title}')")
    if not page_desc:
        issues.append("Missing meta description")
    elif len(page_desc) < 50 or len(page_desc) > 165:
        issues.append(f"Suboptimal meta description length ({len(page_desc)} chars)")
    if not has_canon:
        issues.append("Missing canonical link")
    if len(h1_matches) == 0:
        issues.append("Missing <h1>")
    elif len(h1_matches) > 1:
        issues.append(f"Multiple <h1> tags ({len(h1_matches)})")
    if missing_alt > 0:
        issues.append(f"{missing_alt} image(s) missing alt text")
    if empty_headings > 0:
        issues.append(f"{empty_headings} empty heading tag(s) in DOM")

    return {
        "route": route_path,
        "title": page_title,
        "meta_desc_len": len(page_desc),
        "has_canonical": has_canon,
        "h1_count": len(h1_matches),
        "imgs_missing_alt": missing_alt,
        "issues": issues,
    }


def _scan_html_signals(raw_html: str, profile: ProjectProfile, is_root: bool = True, route_path: str = "/") -> None:
    if is_root:
        title_m = re.search(r"<title[^>]*>(.*?)</title>", raw_html, re.IGNORECASE | re.DOTALL)
        if title_m and _strip_tags(title_m.group(1)):
            profile.has_title = True
            profile.title_text = _strip_tags(title_m.group(1))[:90]

        desc_m = re.search(
            r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)["\']|<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']description["\']',
            raw_html,
            re.IGNORECASE,
        )
        if desc_m:
            desc_val = _clean_line(html.unescape(desc_m.group(1) or desc_m.group(2) or ""))
            profile.meta_desc_text = desc_val
            if 50 <= len(desc_val) <= 165:
                profile.has_meta_desc = True

        kw_m = re.search(
            r'<meta[^>]+name=["\']keywords["\'][^>]+content=["\']([^"\']+)["\']|<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']keywords["\']',
            raw_html,
            re.IGNORECASE,
        )
        if kw_m:
            raw_kws = [_clean_line(html.unescape(k)) for k in (kw_m.group(1) or kw_m.group(2) or "").split(",") if _clean_line(k)]
            seen_kws: list[str] = []
            for k in raw_kws:
                if k.lower() in [s.lower() for s in seen_kws]:
                    if k not in profile.duplicate_keywords:
                        profile.duplicate_keywords.append(k)
                else:
                    seen_kws.append(k)
            if seen_kws:
                profile.keywords = seen_kws[:12]

        if re.search(r'<link[^>]+rel=["\']canonical["\']', raw_html, re.IGNORECASE):
            profile.has_canonical = True

        if re.search(r"<h1[\s>]", raw_html, re.IGNORECASE):
            profile.has_h1 = True

        for img_tag in re.findall(r"<img\b[^>]*>", raw_html, re.IGNORECASE):
            profile.images_count += 1
            if not re.search(r'\balt=["\'][^"\']+["\']', img_tag, re.IGNORECASE):
                profile.images_missing_alt += 1

        profile.html_bytes = max(profile.html_bytes, len(raw_html.encode("utf-8", errors="ignore")))
        script_tags = re.findall(r"<script\b[^>]*>", raw_html, re.IGNORECASE)
        profile.scripts_count = max(profile.scripts_count, len(script_tags))
        head_m = re.search(r"<head\b[^>]*>(.*?)</head>", raw_html, re.IGNORECASE | re.DOTALL)
        if head_m:
            blocking = 0
            for st in re.findall(r"<script\b[^>]*>", head_m.group(1), re.IGNORECASE):
                has_src = bool(re.search(r'\bsrc=["\']', st, re.IGNORECASE))
                is_async_or_defer = bool(
                    re.search(r'\b(?:async|defer)\b|type=["\'](?:module|application/ld\+json)["\']', st, re.IGNORECASE)
                )
                if has_src and not is_async_or_defer:
                    blocking += 1
            profile.render_blocking_scripts = max(profile.render_blocking_scripts, blocking)
        profile.stylesheets_count = max(
            profile.stylesheets_count,
            len(re.findall(r'<link\b[^>]*rel=["\'][^"\']*stylesheet[^"\']*["\'][^>]*>', raw_html, re.IGNORECASE)),
        )
        inline_bytes = sum(
            len(m.group(1).encode("utf-8", errors="ignore"))
            for m in re.finditer(r"<script\b(?![^>]*\bsrc=)[^>]*>(.*?)</script>", raw_html, re.IGNORECASE | re.DOTALL)
        )
        profile.inline_script_bytes = max(profile.inline_script_bytes, inline_bytes)
        if profile.site_url.startswith("https://"):
            for mc_m in re.finditer(r'(?:src|href)=["\'](http://[^"\']+)["\']', raw_html, re.IGNORECASE):
                mc_url = mc_m.group(1)
                mc_host = (urllib.parse.urlparse(mc_url).hostname or "").lower()
                if mc_host not in {"www.w3.org", "schema.org", "localhost", "127.0.0.1"}:
                    if mc_url not in profile.mixed_content_urls and len(profile.mixed_content_urls) < 12:
                        profile.mixed_content_urls.append(mc_url)

        if re.search(r"application/ld\+json", raw_html, re.IGNORECASE):
            profile.has_json_ld = True
            for ld_m in re.finditer(
                r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
                raw_html,
                re.IGNORECASE | re.DOTALL,
            ):
                for t_m in re.finditer(r'"@type"\s*:\s*"([A-Za-z0-9]+)"', ld_m.group(1)):
                    st = t_m.group(1)
                    if st not in profile.schema_types_found:
                        profile.schema_types_found.append(st)

        if re.search(r'rel=["\']manifest["\']', raw_html, re.IGNORECASE):
            profile.has_manifest = True

        if re.search(r'property=["\']og:title["\']', raw_html, re.IGNORECASE) and re.search(
            r'property=["\']og:image["\']', raw_html, re.IGNORECASE
        ):
            profile.has_og_tags = True

        if re.search(r'name=["\']twitter:card["\']', raw_html, re.IGNORECASE):
            profile.has_twitter_tags = True

        if profile.framework == "Live Website":
            if "/_next/" in raw_html:
                profile.framework = "Next.js (Live Deployment)"
            elif "_astro" in raw_html:
                profile.framework = "Astro (Live Deployment)"
            elif "cdn.shopify.com" in raw_html or "Shopify.theme" in raw_html:
                profile.framework = "Shopify Storefront (Live Deployment)"
            elif "webflow" in raw_html.lower():
                profile.framework = "Webflow (Live Deployment)"
            elif "wp-content" in raw_html:
                profile.framework = "WordPress (Live Deployment)"
            elif "framerusercontent.com" in raw_html:
                profile.framework = "Framer (Live Deployment)"
            elif "__sveltekit" in raw_html:
                profile.framework = "SvelteKit (Live Deployment)"

    if CTA_PATTERNS.search(raw_html):
        profile.has_clear_cta = True

    if ANALYTICS_PATTERNS.search(raw_html):
        profile.has_analytics = True

    play_m = re.search(r"https://play\.google\.com/store/apps/details\?id=[A-Za-z0-9._]+", raw_html)
    if play_m and not profile.play_store_url:
        profile.play_store_url = play_m.group(0)

    webapp_m = re.search(r"https://app\.[A-Za-z0-9.-]+\.[a-z]{2,}", raw_html)
    if webapp_m and not profile.web_app_url:
        profile.web_app_url = webapp_m.group(0)

    entity_m = re.search(r"©\s*20\d\d\s+([A-Z][A-Za-z0-9 &.,-]+?)\.\s*All rights reserved", raw_html)
    if entity_m and not profile.legal_entity:
        profile.legal_entity = _clean_line(entity_m.group(1))

    # Extract <h3> + <p> feature or service category cards from HTML
    for h3_m in re.finditer(r"<h3[^>]*>(.*?)</h3>\s*<p[^>]*>(.*?)</p>", raw_html, re.IGNORECASE | re.DOTALL):
        ft = _strip_tags(h3_m.group(1))
        fd = _strip_tags(h3_m.group(2))
        if ft.lower() in {"email", "partnerships", "app support", "general inquiries"}:
            continue
        if 3 <= len(ft) <= 50 and 12 <= len(fd) <= 220:
            entry = f"{ft}: {fd}"
            if route_path == "/services":
                if entry not in profile.service_categories and len(profile.service_categories) < 12:
                    profile.service_categories.append(entry)
            else:
                existing_prefixes = {f.split(":", 1)[0].strip().lower() for f in profile.features}
                if ft.lower() not in existing_prefixes and len(profile.features) < 10:
                    profile.features.append(entry)

    # Extract FAQ questions rendered in buttons (including nested <span>/<svg>) or headings on root page
    if is_root:
        for q_m in re.finditer(
            r"<(?:button|h3|h4|summary)\b[^>]*>(.*?)</(?:button|h3|h4|summary)>",
            raw_html,
            re.IGNORECASE | re.DOTALL,
        ):
            q_txt = _strip_tags(q_m.group(1))
            if (
                12 <= len(q_txt) <= 120
                and q_txt.endswith("?")
                and all(q_txt != item.get("q") for item in profile.faqs)
                and len(profile.faqs) < 10
            ):
                profile.faqs.append({"q": q_txt, "a": profile.description})

    visible_html = re.sub(
        r"<(?:script|style)\b[^>]*>.*?</(?:script|style)>",
        " ",
        raw_html,
        flags=re.IGNORECASE | re.DOTALL,
    )
    profile.proof_count += len(PROOF_PATTERNS.findall(visible_html))
    profile.citability_count += len(re.findall(r"(?:<table\b|<dl\b|<details\b|\b\d+(?:\.\d+)?%)", visible_html, re.I))
    slop_html = re.sub(
        r"<([a-z0-9]+)\b[^>]*\bdata-slop-allow\b[^>]*>.*?</\1>",
        " ",
        visible_html,
        flags=re.IGNORECASE | re.DOTALL,
    )
    for w in _extract_slop_words(slop_html):
        if w not in profile.slop_words_found:
            profile.slop_words_found.append(w)


def _extract_ssr_visible_excerpt(raw_html: str, max_chars: int = 1200) -> str:
    """Extract clean visible text as seen by non-JS AI crawlers (GPTBot / ClaudeBot / PerplexityBot)."""
    cleaned = re.sub(r"<(script|style|noscript|svg)\b[^>]*>.*?</\1>", " ", raw_html, flags=re.IGNORECASE | re.DOTALL)
    body_m = re.search(r"<body\b[^>]*>(.*?)</body>", cleaned, flags=re.IGNORECASE | re.DOTALL)
    target_html = body_m.group(1) if body_m else cleaned
    text = _strip_tags(target_html)
    return text[:max_chars]


def _parse_robots_directives(robots_txt: str) -> tuple[float, list[str]]:
    """Parse Crawl-delay and allowed AI bots from robots.txt."""
    crawl_delay = 0.0
    delay_m = re.search(r"(?im)^\s*crawl-delay\s*:\s*([0-9]+(?:\.[0-9]+)?)", robots_txt)
    if delay_m:
        try:
            crawl_delay = min(5.0, max(0.0, float(delay_m.group(1))))
        except ValueError:
            crawl_delay = 0.0

    allowed_bots: list[str] = []
    blocks = re.split(r"\n\s*\n", robots_txt)
    wildcard_blocked = False
    bot_states: dict[str, str] = {}

    for block in blocks:
        agents = re.findall(r"(?im)^\s*user-agent\s*:\s*(\S+)", block)
        disallows = [m.strip() for m in re.findall(r"(?im)^\s*disallow\s*:\s*(.*)$", block)]
        allows = [m.strip() for m in re.findall(r"(?im)^\s*allow\s*:\s*(.*)$", block)]
        is_root_blocked = "/" in disallows and "/" not in allows
        for agent in agents:
            low = agent.lower()
            if low == "*":
                wildcard_blocked = is_root_blocked
            for bot in AI_BOTS:
                if low == bot.lower():
                    bot_states[bot] = "blocked" if is_root_blocked else "allowed"

    for bot in AI_BOTS:
        state = bot_states.get(bot)
        if state == "allowed" or (state is None and not wildcard_blocked):
            allowed_bots.append(bot)
    return crawl_delay, allowed_bots


def scan_live_url(
    url: str,
    site_url_override: str | None = None,
    *,
    max_pages: int = 15,
    concurrency: int = 6,
    allow_private_net: bool = False,
) -> ProjectProfile:
    _validate_public_url(url, allow_private_net=allow_private_net)
    parsed = urllib.parse.urlparse(url)
    base_url = f"{parsed.scheme}://{parsed.netloc}"
    clean_path = parsed.path.rstrip("/")
    if "." in clean_path.rsplit("/", 1)[-1]:
        clean_path = clean_path.rsplit("/", 1)[0]
    subpath_base = f"{base_url}{clean_path}" if clean_path else base_url
    canonical_base = (site_url_override or subpath_base).rstrip("/")
    path_slug = clean_path.strip("/").split("/")[-1] if clean_path.strip("/") else ""
    host_slug = parsed.netloc.split(":")[0].replace("www.", "").split(".")[0]
    display_slug = path_slug if parsed.netloc.endswith(".github.io") and path_slug else host_slug
    host_name = display_slug.replace("-", " ").replace("_", " ").title() or "WebApp"

    bounded_max_pages = max(1, min(200, int(max_pages)))
    bounded_concurrency = max(1, min(16, int(concurrency)))

    profile = ProjectProfile(
        name=host_name,
        tagline=f"{host_name} — Official Website",
        description=f"Live web application hosted at {canonical_base}.",
        category="Web Application / SaaS",
        framework="Live Website",
        site_url=canonical_base,
        target_label=url,
        routes=[parsed.path or "/"],
        features=[],
        keywords=[host_name.lower(), "software", "automation", "workflow"],
        competitors=["Legacy Manual Workflows", "Incumbent SaaS Suites"],
        install_cmd=f"open {canonical_base}",
        primary_file=url,
        final_url=url,
    )

    headers = {"User-Agent": f"GrowthPilot-Auditor/{VERSION} (+https://github.com/codesphere-u/growthpilot)"}
    opener = _build_http_opener(allow_private_net=allow_private_net)
    latencies_ms: list[int] = []

    def _fetch_detailed(endpoint: str, track_root: bool = False) -> tuple[str | None, int, int]:
        try:
            _validate_public_url(endpoint, allow_private_net=allow_private_net)
        except ValueError:
            return None, 0, 0
        req = urllib.request.Request(endpoint, headers=headers)
        started = time.monotonic()
        try:
            with opener.open(req, timeout=10) as resp:
                elapsed_ms = int((time.monotonic() - started) * 1000)
                status = int(resp.status)
                if track_root:
                    profile.http_status = status
                    profile.final_url = str(resp.geturl())
                    tracked_hdrs = (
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
                    )
                    for h_name in tracked_hdrs:
                        h_val = resp.headers.get(h_name)
                        if h_val is not None:
                            profile.response_headers[h_name] = str(h_val).strip()[:300]
                if status >= 400:
                    return None, status, elapsed_ms
                raw_bytes: bytes = resp.read(2_000_000)
                return raw_bytes.decode("utf-8", errors="ignore"), status, elapsed_ms
        except urllib.error.HTTPError as http_err:
            elapsed_ms = int((time.monotonic() - started) * 1000)
            if track_root:
                profile.http_status = int(http_err.code)
            return None, int(http_err.code), elapsed_ms
        except (OSError, urllib.error.URLError, ValueError):
            elapsed_ms = int((time.monotonic() - started) * 1000)
            return None, 0, elapsed_ms

    def _fetch(endpoint: str, track_root: bool = False) -> str | None:
        body, _, _ = _fetch_detailed(endpoint, track_root=track_root)
        return body

    html_body, root_status, root_ms = _fetch_detailed(url, track_root=True)
    if root_ms > 0:
        latencies_ms.append(root_ms)
    if html_body:
        profile.ssr_excerpt = _extract_ssr_visible_excerpt(html_body)
        _scan_html_signals(html_body, profile, is_root=True, route_path=parsed.path or "/")
        if profile.title_text:
            profile.name = profile.title_text.split("|")[0].split("—")[0].split("·")[0].split("-")[0].strip() or profile.name
            profile.tagline = profile.title_text
        if profile.meta_desc_text:
            profile.description = profile.meta_desc_text
        root_audit = _audit_single_html_page(html_body, parsed.path or "/", profile.name.lower())
        root_audit["http_status"] = root_status or 200
        root_audit["latency_ms"] = root_ms
        profile.page_audits.append(root_audit)

        # Inspect same-origin Next.js page chunk for client-only unmounted FAQ answers
        chunk_paths: list[str] = []
        for cm in re.finditer(r'(/_next/static/chunks/(?:app/page|pages/index)[^"\'\s>]+\.js)', html_body):
            cp = cm.group(1)
            if cp not in chunk_paths:
                chunk_paths.append(cp)
        for cp in chunk_paths[:2]:
            js_body = _fetch(f"{base_url}{cp}")
            if not js_body:
                continue
            js_faqs: list[dict[str, str]] = []
            for fq_m in re.finditer(
                r'(?:q|question)\s*:\s*["\']([^"\']+\?)["\']\s*,\s*(?:a|answer)\s*:\s*["\']([^"\']+)["\']',
                js_body,
            ):
                q_str = _clean_line(fq_m.group(1))
                a_str = _clean_line(fq_m.group(2))
                if all(q_str != item.get("q") for item in js_faqs) and len(js_faqs) < 10:
                    js_faqs.append({"q": q_str, "a": a_str})
            if js_faqs:
                profile.faqs = js_faqs
                profile.citability_count += len(js_faqs)
                unmounted_count = sum(1 for item in js_faqs if item["a"][:35] not in html_body)
                if unmounted_count > 0:
                    profile.ssr_unmounted_faqs = unmounted_count
                    defect_msg = (
                        f"SSR Content Visibility Defect on `/`: {unmounted_count} FAQ answers are unmounted in initial SSR HTML "
                        f"(client-only accordion state in `{cp}`) — invisible to non-JS search & AI crawlers"
                    )
                    if defect_msg not in profile.subpage_issues:
                        profile.subpage_issues.append(defect_msg)
                    root_audit["issues"].append(f"{unmounted_count} FAQ answers unmounted in SSR HTML")

    def _fetch_resource(rel_name: str) -> str | None:
        clean_rel = rel_name.lstrip("/")
        res = _fetch(f"{subpath_base}/{clean_rel}")
        if res is not None:
            return res
        if subpath_base != base_url:
            return _fetch(f"{base_url}/{clean_rel}")
        return None

    robots_txt = _fetch_resource("robots.txt")
    if robots_txt and ("user-agent" in robots_txt.lower() or "allow" in robots_txt.lower()):
        profile.has_robots_txt = True
        crawl_delay_s, ai_bots_allowed = _parse_robots_directives(robots_txt)
        profile.crawl_delay_s = crawl_delay_s
        profile.ai_bots_allowed = ai_bots_allowed
        if any(bot.lower() in robots_txt.lower() for bot in AI_BOTS):
            profile.has_ai_crawler_rules = True
        if "sitemap:" in robots_txt.lower():
            profile.has_sitemap = True

    route_cap = max(25, bounded_max_pages * 2)
    sitemap_xml = _fetch_resource("sitemap.xml")
    if sitemap_xml and ("<urlset" in sitemap_xml.lower() or "<sitemapindex" in sitemap_xml.lower()):
        profile.has_sitemap = True
        xml_sources: list[str] = [sitemap_xml]
        if "<sitemapindex" in sitemap_xml.lower():
            child_locs = [
                html.unescape(m.group(1).strip())
                for m in re.finditer(r"<loc>\s*([^<\s]+)\s*</loc>", sitemap_xml, re.IGNORECASE)
            ]
            for child_url in child_locs[:3]:
                child_xml = _fetch(child_url)
                if child_xml and "<urlset" in child_xml.lower():
                    xml_sources.append(child_xml)
        discovered_routes: list[str] = []
        for xml_doc in xml_sources:
            if "<urlset" not in xml_doc.lower():
                continue
            for loc_m in re.finditer(r"<loc>\s*([^<\s]+)\s*</loc>", xml_doc, re.IGNORECASE):
                loc_url = html.unescape(loc_m.group(1).strip())
                loc_parsed = urllib.parse.urlparse(loc_url)
                r_path = loc_parsed.path or "/"
                if r_path not in discovered_routes and len(discovered_routes) < route_cap:
                    discovered_routes.append(r_path)
        if discovered_routes:
            profile.routes = discovered_routes

    # Fallback internal link discovery when sitemap.xml is missing or lists only '/'
    if len(profile.routes) <= 1 and html_body:
        for href_m in re.finditer(r'<a[^>]+href=["\'](/[a-zA-Z0-9/_-]{1,64})["\']', html_body, re.IGNORECASE):
            cand = href_m.group(1).split("#")[0].split("?")[0]
            if (
                cand
                and cand != "/"
                and not cand.startswith(("/_next", "/api", "/static", "/assets"))
                and "." not in cand.rsplit("/", 1)[-1]
                and cand not in profile.routes
                and len(profile.routes) < route_cap
            ):
                profile.routes.append(cand)

    # Concurrent bounded subpage crawl (honoring Crawl-delay when present)
    brand_lower = profile.name.lower()
    subpage_targets = [
        r_path
        for r_path in profile.routes
        if r_path not in {"/", "", f"{clean_path}/", clean_path}
    ][:bounded_max_pages]

    def _crawl_subpage(r_path: str) -> tuple[str, str | None, int, int]:
        if profile.crawl_delay_s > 0:
            time.sleep(min(profile.crawl_delay_s, 1.5))
        body, status, elapsed = _fetch_detailed(f"{base_url}{r_path}")
        return r_path, body, status, elapsed

    effective_workers = 1 if profile.crawl_delay_s > 0 else min(bounded_concurrency, max(1, len(subpage_targets)))
    subpage_results: list[tuple[str, str | None, int, int]] = []
    if subpage_targets:
        if effective_workers == 1:
            subpage_results = [_crawl_subpage(rp) for rp in subpage_targets]
        else:
            with concurrent.futures.ThreadPoolExecutor(max_workers=effective_workers) as pool:
                subpage_results = list(pool.map(_crawl_subpage, subpage_targets))

    for r_path, sub_html, sub_status, sub_ms in subpage_results:
        if sub_ms > 0:
            latencies_ms.append(sub_ms)
        if sub_status >= 400:
            broken_msg = f"`{r_path}` returned HTTP {sub_status}"
            profile.broken_routes.append(broken_msg)
            profile.subpage_issues.append(f"Broken route: {broken_msg}")
            profile.page_audits.append(
                {
                    "route": r_path,
                    "title": "",
                    "meta_desc_len": 0,
                    "has_canonical": False,
                    "h1_count": 0,
                    "imgs_missing_alt": 0,
                    "http_status": sub_status,
                    "latency_ms": sub_ms,
                    "issues": [f"HTTP {sub_status} error"],
                }
            )
            continue
        if not sub_html:
            continue
        _scan_html_signals(sub_html, profile, is_root=False, route_path=r_path)
        page_audit = _audit_single_html_page(sub_html, r_path, brand_lower)
        page_audit["http_status"] = sub_status or 200
        page_audit["latency_ms"] = sub_ms
        profile.page_audits.append(page_audit)
        for p_issue in page_audit["issues"]:
            if "Duplicate brand suffix" in p_issue or "empty heading" in p_issue:
                issue_msg = f"`{r_path}`: {p_issue}"
                if issue_msg not in profile.subpage_issues:
                    profile.subpage_issues.append(issue_msg)

    if latencies_ms:
        profile.avg_latency_ms = round(sum(latencies_ms) / len(latencies_ms))

    llms_txt = _fetch_resource("llms.txt")
    if llms_txt and len(llms_txt.strip()) > 20 and "<html" not in llms_txt[:200].lower():
        profile.has_llms_txt = True

    llms_full = _fetch_resource("llms-full.txt")
    if llms_full and len(llms_full.strip()) > 40 and "<html" not in llms_full[:200].lower():
        profile.has_llms_full_txt = True

    if (profile.has_llms_txt and profile.has_llms_full_txt and len(profile.routes) >= 2) or _fetch_resource(
        "marketing/LAUNCH_PLAYBOOK.md"
    ) is not None:
        profile.has_launch_assets = True

    if not profile.features:
        profile.features = [f"Live production deployment at {base_url}"]
    _infer_market_positioning(profile)

    return profile


def scan_directory(target: Path, site_url_override: str | None = None) -> ProjectProfile:
    root = target.resolve()
    name = root.name.replace("-", " ").replace("_", " ").title()
    tagline = f"{name} — Modern Software Platform"
    description = f"{name} automates workflows with fast, reliable execution."
    category = "Software / Developer Tool"
    framework = "Generic Repository"
    site_url = (site_url_override or f"https://{root.name.lower().replace('_', '-')}.com").rstrip("/")
    install_cmd = f"git clone https://github.com/org/{root.name}.git"
    features: list[str] = []
    keywords: list[str] = []
    routes: list[str] = ["/"]
    primary_file = "README.md"

    profile = ProjectProfile(
        name=name,
        tagline=tagline,
        description=description,
        category=category,
        framework=framework,
        site_url=site_url,
        target_label=str(root),
        routes=routes,
        features=features,
        keywords=keywords,
        competitors=["Manual Spreadsheets & Scripts", "Legacy Enterprise Tools", "Fragmented Point Solutions"],
        install_cmd=install_cmd,
        primary_file=primary_file,
    )

    # Parse package.json or pyproject.toml for accurate metadata
    pkg_json = root / "package.json"
    if pkg_json.is_file():
        try:
            pkg = json.loads(pkg_json.read_text(encoding="utf-8", errors="ignore"))
            if isinstance(pkg, dict):
                if isinstance(pkg.get("name"), str) and pkg["name"].strip():
                    profile.name = pkg["name"].split("/")[-1].replace("-", " ").title()
                if isinstance(pkg.get("description"), str) and pkg["description"].strip():
                    profile.description = pkg["description"].strip()
                    profile.tagline = pkg["description"].strip()[:90]
                if isinstance(pkg.get("homepage"), str) and pkg["homepage"].startswith("http") and not site_url_override:
                    profile.site_url = pkg["homepage"].rstrip("/")
                elif isinstance(pkg.get("repository"), dict) and not site_url_override:
                    repo_u = str(pkg["repository"].get("url") or "").removeprefix("git+").removesuffix(".git")
                    if repo_u.startswith("http"):
                        profile.site_url = repo_u.rstrip("/")
                elif isinstance(pkg.get("repository"), str) and pkg["repository"].startswith("http") and not site_url_override:
                    profile.site_url = pkg["repository"].removesuffix(".git").rstrip("/")
                if isinstance(pkg.get("keywords"), list):
                    profile.keywords.extend(str(k) for k in pkg["keywords"][:8] if isinstance(k, str))
                deps = {
                    **(pkg.get("dependencies") or {}),
                    **(pkg.get("devDependencies") or {}),
                }
                if "next" in deps:
                    profile.framework = "Next.js"
                    profile.category = "Web Application / SaaS"
                elif "astro" in deps:
                    profile.framework = "Astro"
                    profile.category = "Content / Web Platform"
                elif "@sveltejs/kit" in deps:
                    profile.framework = "SvelteKit"
                elif "react" in deps or "vite" in deps:
                    profile.framework = "React / Vite"
        except (OSError, json.JSONDecodeError):
            pass

    pyproject = root / "pyproject.toml"
    if pyproject.is_file():
        try:
            raw_py = pyproject.read_text(encoding="utf-8", errors="ignore")
            m_name = re.search(r'^name\s*=\s*["\']([^"\']+)["\']', raw_py, re.M)
            m_desc = re.search(r'^description\s*=\s*["\']([^"\']+)["\']', raw_py, re.M)
            m_home = re.search(r'^(?:Homepage|Repository|Documentation)\s*=\s*["\'](https?://[^"\']+)["\']', raw_py, re.M | re.I)
            if m_name:
                raw_pkg_name = m_name.group(1).strip()
                profile.name = raw_pkg_name.replace("-", " ").replace("_", " ").title()
                profile.install_cmd = f"pip install {raw_pkg_name}"
            if m_desc:
                profile.description = m_desc.group(1).strip()
                profile.tagline = m_desc.group(1).strip()[:90]
            if m_home and not site_url_override:
                profile.site_url = m_home.group(1).rstrip("/")
            if profile.framework == "Generic Repository":
                profile.framework = "Python Package / CLI"
                profile.category = "Developer Tool / Python CLI"
            for kw in re.findall(r'["\']([a-z0-9-]{3,28})["\']', raw_py):
                if (
                    kw not in {"setuptools", "build-system", "pyproject.toml", "readme.md", "mit"}
                    and len(profile.keywords) < 10
                    and kw not in profile.keywords
                ):
                    profile.keywords.append(kw)
        except OSError:
            pass

    # Inspect README.md for rich product narrative, features, CTAs, and proof
    for readme_name in ("README.md", "readme.md", "index.md"):
        rp = root / readme_name
        if rp.is_file():
            try:
                r_txt = rp.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                break
            h1_m = re.search(r"^#\s+(.+)$", r_txt, re.M)
            if h1_m:
                profile.has_h1 = True
                h1_clean = re.sub(r"[*_`#]", "", h1_m.group(1)).strip()
                if "—" in h1_clean or "-" in h1_clean:
                    sep = "—" if "—" in h1_clean else "-"
                    parts = [p.strip() for p in h1_clean.split(sep, 1)]
                    if parts[0]:
                        profile.name = parts[0][:48]
                    if len(parts) > 1 and parts[1]:
                        profile.tagline = parts[1][:100]
                elif len(h1_clean) <= 60:
                    profile.name = h1_clean

            # Extract bulleted feature lines
            for b_match in re.finditer(r"^\s*[-*]\s+\*\*([^*]+)\*\*[:\s—-]*(.*)$", r_txt, re.M):
                feat_title = _clean_line(b_match.group(1))
                feat_desc = _clean_line(b_match.group(2))
                combined = f"{feat_title}: {feat_desc}".strip(": ")
                if 10 <= len(combined) <= 140 and len(profile.features) < 6:
                    profile.features.append(combined)

            if CTA_PATTERNS.search(r_txt):
                profile.has_clear_cta = True
            cmd_m = re.search(r"(?:uvx|npx|pip install|brew install|docker run|curl\s+-fsSL)[^\n`]+", r_txt)
            if cmd_m:
                profile.install_cmd = _clean_line(cmd_m.group(0))[:100]
                profile.has_clear_cta = True

            profile.proof_count += len(PROOF_PATTERNS.findall(r_txt))
            profile.citability_count += len(re.findall(r"(?:\|.*\|.*\||^##\s+|\b\d+(?:\.\d+)?%)", r_txt, re.M))
            if re.search(r"\b(?:vs\.?|versus|comparison|alternatives)\b", r_txt, re.I):
                profile.has_launch_assets = True
            for w in _extract_slop_words(r_txt):
                if w not in profile.slop_words_found:
                    profile.slop_words_found.append(w)
            prose_no_code = re.sub(r"```.*?```", " ", r_txt, flags=re.S)
            prose_no_code = re.sub(r"`[^`\n]+`", " ", prose_no_code)
            profile.ssr_excerpt = _clean_line(prose_no_code)[:1800]
            break

    # Walk repository files for web SEO, GEO, structured data, and routes
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in EXCLUDED_DIRS and not d.startswith("."))
        rel_dir = Path(dirpath).relative_to(root)
        for fname in sorted(filenames):
            fpath = Path(dirpath) / fname
            if fpath.is_symlink():
                continue
            rel_path = str(rel_dir / fname) if str(rel_dir) != "." else fname
            lower = fname.lower()

            if lower == "llms.txt":
                profile.has_llms_txt = True
            elif lower == "llms-full.txt":
                profile.has_llms_full_txt = True
            elif lower in {"robots.txt", "robots.ts", "robots.js"}:
                profile.has_robots_txt = True
                try:
                    r_content = fpath.read_text(encoding="utf-8", errors="ignore")
                    if any(bot.lower() in r_content.lower() for bot in AI_BOTS):
                        profile.has_ai_crawler_rules = True
                    if "sitemap" in r_content.lower():
                        profile.has_sitemap = True
                except OSError:
                    pass
            elif lower in {"sitemap.xml", "sitemap.ts", "sitemap.js"}:
                profile.has_sitemap = True
            elif lower in {"manifest.json", "manifest.webmanifest", "manifest.ts"}:
                profile.has_manifest = True
            elif lower in {"launch_playbook.md", "programmatic_seo.md"}:
                profile.has_launch_assets = True
            elif lower.endswith(".jsonld") or lower == "seo_schema.jsonld":
                profile.has_json_ld = True

            # Route discovery for Next.js / Astro / HTML
            if lower in {"page.tsx", "page.jsx", "page.js", "index.astro", "index.html", "+page.svelte"}:
                parts = [p for p in rel_dir.parts if p not in {"src", "app", "pages", "routes", "public"} and not p.startswith("(")]
                route = "/" + "/".join(parts) if parts else "/"
                if route not in profile.routes and "[" not in route and len(profile.routes) < 25:
                    profile.routes.append(route)
            if lower.endswith(".html") and lower not in {"index.html", "head_tags.html", "growthpilot-report.html"}:
                sub_route = "/" + str(rel_path).lstrip("/")
                if sub_route not in profile.routes and len(profile.routes) < 25:
                    profile.routes.append(sub_route)

            if lower.endswith((".html", ".tsx", ".jsx", ".ts", ".astro", ".vue", ".svelte")):
                try:
                    if fpath.stat().st_size > 2_000_000:
                        continue
                    code = fpath.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue

                if lower == "theme.ts" or "export const site" in code:
                    sn_m = re.search(r'name\s*:\s*["\']([^"\']+)["\']', code)
                    st_m = re.search(r'tagline\s*:\s*["\']([^"\']+)["\']', code)
                    sd_m = re.search(r'description\s*:\s*\n?\s*["\']([^"\']{30,200})["\']', code)
                    su_m = re.search(r'https://[A-Za-z0-9.-]+\.[a-z]{2,}', code)
                    wa_m = re.search(r'https://app\.[A-Za-z0-9.-]+\.[a-z]{2,}', code)
                    ent_m = re.search(r'entity\s*:\s*["\']([^"\']+)["\']', code)
                    ps_m = re.search(r'https://play\.google\.com/store/apps/details\?id=[A-Za-z0-9._]+', code)
                    if sn_m:
                        profile.name = sn_m.group(1).strip()
                    if st_m:
                        profile.tagline = st_m.group(1).strip()
                    if sd_m:
                        profile.description = sd_m.group(1).strip()
                        profile.has_meta_desc = True
                    if su_m and not site_url_override:
                        profile.site_url = su_m.group(0).rstrip("/")
                    if wa_m:
                        profile.web_app_url = wa_m.group(0)
                    if ent_m:
                        profile.legal_entity = ent_m.group(1).strip()
                    if ps_m:
                        profile.play_store_url = ps_m.group(0)

                # Extract structured FAQ items from TS/TSX
                for fq_m in re.finditer(
                    r'(?:q|question)\s*:\s*["\']([^"\']+\?)["\']\s*,\s*(?:a|answer)\s*:\s*["\']([^"\']+)["\']',
                    code,
                ):
                    q_str = _clean_line(fq_m.group(1))
                    a_str = _clean_line(fq_m.group(2))
                    if all(q_str != item.get("q") for item in profile.faqs) and len(profile.faqs) < 10:
                        profile.faqs.append({"q": q_str, "a": a_str})
                        profile.citability_count += 1

                # Extract structured feature/category items from TS/TSX arrays (excluding page metadata objects)
                for ft_m in re.finditer(
                    r"(?:[\[,]\s*)\{\s*(?:[a-zA-Z0-9_]+\s*:\s*[^,]+,\s*)*title\s*:\s*[\"']([^\"']{3,45})[\"']\s*,\s*(?:description|blurb|desc)\s*:\s*\n?\s*[\"']([^\"']{15,200})[\"']",
                    code,
                ):
                    f_title = _clean_line(ft_m.group(1))
                    if f_title.lower() in {"email", "partnerships", "app support", "general inquiries"}:
                        continue
                    f_entry = f"{f_title}: {_clean_line(ft_m.group(2))}"
                    if "services" in rel_path.lower():
                        if f_entry not in profile.service_categories and len(profile.service_categories) < 12:
                            profile.service_categories.append(f_entry)
                    else:
                        existing_prefixes = {f.split(":", 1)[0].strip().lower() for f in profile.features}
                        if f_title.lower() not in existing_prefixes and len(profile.features) < 10:
                            profile.features.append(f_entry)

                if lower.endswith(".html"):
                    is_idx = lower == "index.html" or rel_path.lower().endswith("/index.html")
                    if is_idx or not profile.primary_file.endswith(".html"):
                        profile.primary_file = rel_path
                    _scan_html_signals(
                        code,
                        profile,
                        is_root=(is_idx or not profile.has_title),
                        route_path="/" if is_idx else f"/{rel_path}",
                    )
                elif lower.endswith((".tsx", ".jsx", ".astro", ".vue", ".svelte")):
                    if lower in {"layout.tsx", "layout.jsx", "page.tsx", "index.astro"} and profile.primary_file == "README.md":
                        profile.primary_file = rel_path
                    if re.search(r"\b(?:metadata|generateMetadata)\b", code) and re.search(r"\btitle\s*:", code):
                        profile.has_title = True
                        # Check for child page title suffix collision
                        if lower == "page.tsx":
                            t_lit = re.search(r'title\s*:\s*["\']([^"\']*—\s*[^"\']+)["\']', code)
                            if t_lit:
                                issue_str = f"{rel_path} repeats brand in metadata.title ('{t_lit.group(1)}') which collides with layout title.template"
                                if issue_str not in profile.subpage_issues:
                                    profile.subpage_issues.append(issue_str)
                    if (
                        re.search(r"\bdescription\s*:\s*['\"`][^'\"`]{50,165}['\"`]", code)
                        or re.search(r"\bdescription\s*:\s*site\.description\b", code)
                    ):
                        profile.has_meta_desc = True
                    if lower in {"layout.tsx", "layout.jsx"}:
                        kw_block = re.search(r"keywords\s*:\s*\[(.*?)\]", code, re.DOTALL)
                        if kw_block:
                            kws_in_code = re.findall(r'["\']([^"\']+)["\']', kw_block.group(1))
                            seen_k: list[str] = []
                            for k_item in kws_in_code:
                                if k_item.lower() in [x.lower() for x in seen_k]:
                                    if k_item not in profile.duplicate_keywords:
                                        profile.duplicate_keywords.append(k_item)
                                else:
                                    seen_k.append(k_item)
                            if seen_k:
                                profile.keywords = seen_k[:12]
                    if re.search(r"\bcanonical\s*:", code) or 'rel="canonical"' in code:
                        profile.has_canonical = True
                    if re.search(r"\bopenGraph\s*:", code) or "og:image" in code or "opengraph-image" in lower:
                        profile.has_og_tags = True
                    if re.search(r"\btwitter\s*:", code) or "twitter:card" in code:
                        profile.has_twitter_tags = True
                    if "application/ld+json" in code or "schema.org" in code:
                        profile.has_json_ld = True
                    if "<h1" in code:
                        profile.has_h1 = True
                    if CTA_PATTERNS.search(code):
                        profile.has_clear_cta = True
                    if ANALYTICS_PATTERNS.search(code):
                        profile.has_analytics = True
                    if PROOF_PATTERNS.search(code):
                        profile.proof_count += len(PROOF_PATTERNS.findall(code))

    if profile.primary_file.endswith(".html"):
        if profile.framework == "Generic Repository":
            profile.framework = "Static HTML Website"
        has_manifest_meta = (root / "package.json").is_file() or (root / "pyproject.toml").is_file()
        if profile.title_text and not has_manifest_meta:
            extracted_brand = profile.title_text.split("|")[0].split("—")[0].split("·")[0].split("-")[0].strip()
            if extracted_brand:
                profile.name = extracted_brand
            profile.tagline = profile.title_text
        if profile.meta_desc_text and not has_manifest_meta:
            profile.description = profile.meta_desc_text

    if not profile.features:
        profile.features = [
            f"Automated core workflow powered by {profile.name}",
            "Zero-friction onboarding and deterministic local execution",
            "Built for high reliability, speed, and developer/founder productivity",
        ]
    if not profile.keywords:
        words = [w.lower() for w in re.findall(r"[A-Za-z]{4,}", f"{profile.name} {profile.description}")][:6]
        profile.keywords = list(dict.fromkeys([*words, "automation", "workflow", "open-source"]))[:8]

    _infer_market_positioning(profile)
    return profile


def analyze_performance(profile: ProjectProfile) -> dict[str, Any]:
    """Compute deterministic performance telemetry and recommendations from measured HTML and HTTP signals."""
    findings: list[dict[str, Any]] = []
    score = 100
    is_live = profile.http_status > 0 or bool(profile.response_headers)
    html_kb = round(profile.html_bytes / 1024.0, 1) if profile.html_bytes > 0 else 0.0
    compression = profile.response_headers.get("content-encoding", "")
    cache_control = profile.response_headers.get("cache-control", "")

    if profile.avg_latency_ms > 1500:
        score -= 22
        findings.append(
            {
                "id": "PERF001",
                "severity": "critical",
                "title": f"High origin response latency ({profile.avg_latency_ms} ms)",
                "evidence": f"Measured response time: {profile.avg_latency_ms} ms (target <= 600 ms).",
                "remediation": "Enable edge CDN caching, reduce server TTFB, and cache static HTML responses.",
            }
        )
    elif profile.avg_latency_ms > 600:
        score -= 10
        findings.append(
            {
                "id": "PERF001",
                "severity": "warning",
                "title": f"Elevated response latency ({profile.avg_latency_ms} ms)",
                "evidence": f"Measured response time: {profile.avg_latency_ms} ms (target <= 600 ms).",
                "remediation": "Serve cacheable pages from a CDN edge or pre-render static routes.",
            }
        )

    if profile.html_bytes > 250_000:
        score -= 18
        findings.append(
            {
                "id": "PERF002",
                "severity": "warning",
                "title": f"Heavy HTML document payload ({html_kb} KB)",
                "evidence": f"Root HTML size is {profile.html_bytes:,} bytes ({html_kb} KB).",
                "remediation": "Trim inline serialized state/JSON blobs and lazy-load secondary UI sections.",
            }
        )
    elif profile.html_bytes > 120_000:
        score -= 8
        findings.append(
            {
                "id": "PERF002",
                "severity": "recommendation",
                "title": f"Moderately large HTML payload ({html_kb} KB)",
                "evidence": f"Root HTML size is {profile.html_bytes:,} bytes ({html_kb} KB).",
                "remediation": "Keep initial HTML payload under 100 KB for faster mobile First Contentful Paint.",
            }
        )

    if profile.render_blocking_scripts > 0:
        deduction = min(24, profile.render_blocking_scripts * 8)
        score -= deduction
        findings.append(
            {
                "id": "PERF003",
                "severity": "warning" if profile.render_blocking_scripts <= 2 else "critical",
                "title": f"{profile.render_blocking_scripts} render-blocking script(s) in <head>",
                "evidence": f"Detected {profile.render_blocking_scripts} synchronous <script src> tag(s) without defer or async.",
                "remediation": "Add `defer` or `async` attributes to non-critical <head> scripts.",
            }
        )

    if profile.scripts_count > 20:
        score -= 10
        findings.append(
            {
                "id": "PERF004",
                "severity": "recommendation",
                "title": f"High script tag count ({profile.scripts_count} scripts)",
                "evidence": f"Document references {profile.scripts_count} <script> elements.",
                "remediation": "Bundle or defer third-party scripts to reduce main-thread parse and execution overhead.",
            }
        )

    if is_live and not cache_control:
        score -= 8
        findings.append(
            {
                "id": "PERF005",
                "severity": "recommendation",
                "title": "Missing Cache-Control response header",
                "evidence": "Origin response omitted Cache-Control directive.",
                "remediation": "Set explicit Cache-Control headers (e.g. `public, max-age=300, stale-while-revalidate=86400`).",
            }
        )

    return {
        "score": max(0, min(100, score)),
        "measured_live": is_live,
        "latency_ms": profile.avg_latency_ms,
        "html_bytes": profile.html_bytes,
        "html_kb": html_kb,
        "scripts_count": profile.scripts_count,
        "render_blocking_scripts": profile.render_blocking_scripts,
        "stylesheets_count": profile.stylesheets_count,
        "images_count": profile.images_count,
        "inline_script_bytes": profile.inline_script_bytes,
        "compression": compression or ("not_measured_static" if not is_live else "none_detected"),
        "cache_control": cache_control or ("not_measured_static" if not is_live else "missing"),
        "findings": findings,
    }


def analyze_security(profile: ProjectProfile) -> dict[str, Any]:
    """Evaluate public security hygiene headers, HTTPS enforcement, and mixed-content exposure."""
    is_live = profile.http_status > 0 or bool(profile.response_headers)
    effective_url = profile.final_url or profile.site_url
    is_https = effective_url.lower().startswith("https://")
    hdrs = profile.response_headers

    checked_headers = [
        (
            "strict-transport-security",
            "SEC002",
            "warning",
            "Missing Strict-Transport-Security (HSTS) header",
            "Add `Strict-Transport-Security: max-age=31536000; includeSubDomains` on HTTPS responses.",
            15,
        ),
        (
            "content-security-policy",
            "SEC003",
            "warning",
            "Missing Content-Security-Policy (CSP) header",
            "Define a Content-Security-Policy restricting script-src, object-src, and frame-ancestors.",
            18,
        ),
        (
            "x-content-type-options",
            "SEC004",
            "warning",
            "Missing X-Content-Type-Options header",
            "Set `X-Content-Type-Options: nosniff` to prevent MIME-type confusion.",
            12,
        ),
        (
            "x-frame-options",
            "SEC005",
            "recommendation",
            "Missing X-Frame-Options header (clickjacking guard)",
            "Set `X-Frame-Options: DENY` or `SAMEORIGIN` (or CSP `frame-ancestors`).",
            10,
        ),
        (
            "referrer-policy",
            "SEC006",
            "recommendation",
            "Missing Referrer-Policy header",
            "Set `Referrer-Policy: strict-origin-when-cross-origin` to limit URL leakage.",
            8,
        ),
        (
            "permissions-policy",
            "SEC007",
            "recommendation",
            "Missing Permissions-Policy header",
            "Restrict unused browser APIs with `Permissions-Policy: camera=(), microphone=(), geolocation=()`.",
            7,
        ),
    ]

    score = 100
    findings: list[dict[str, Any]] = []
    headers_present: list[str] = []
    headers_missing: list[str] = []

    if not is_https:
        score -= 30
        findings.append(
            {
                "id": "SEC001",
                "severity": "critical",
                "title": "Site URL does not enforce HTTPS",
                "evidence": f"Evaluated URL `{effective_url}` does not use the https:// scheme.",
                "remediation": "Serve all public traffic over TLS (HTTPS) with permanent 301 redirects from HTTP.",
            }
        )

    if profile.mixed_content_urls:
        score -= 18
        findings.append(
            {
                "id": "SEC008",
                "severity": "critical",
                "title": f"Mixed-content HTTP references detected ({len(profile.mixed_content_urls)})",
                "evidence": f"Sample insecure URLs: {', '.join(profile.mixed_content_urls[:3])}",
                "remediation": "Upgrade all subresource src/href links on HTTPS pages to https://.",
            }
        )

    if is_live:
        for hdr_key, rule_id, sev, title, fix, pts in checked_headers:
            if hdr_key in hdrs and hdrs[hdr_key]:
                headers_present.append(hdr_key)
            else:
                headers_missing.append(hdr_key)
                score -= pts
                findings.append(
                    {
                        "id": rule_id,
                        "severity": sev,
                        "title": title,
                        "evidence": f"Header `{hdr_key}` was absent from live HTTP response.",
                        "remediation": fix,
                    }
                )

    return {
        "score": max(0, min(100, score)),
        "measured_live": is_live,
        "is_https": is_https,
        "headers_present": headers_present,
        "headers_missing": headers_missing,
        "mixed_content_count": len(profile.mixed_content_urls),
        "mixed_content_urls": profile.mixed_content_urls[:8],
        "findings": findings,
    }


def render_csv_report(audit: dict[str, Any]) -> str:
    """Render all core, performance, and security audit findings to RFC 4180 CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "category",
            "rule_id",
            "pillar",
            "severity",
            "title",
            "description",
            "remediation",
            "location",
            "points_lost",
        ]
    )
    for finding in audit.get("findings", []):
        writer.writerow(
            [
                "core_growth",
                finding.get("rule_id", ""),
                finding.get("pillar", ""),
                finding.get("severity", ""),
                finding.get("title", ""),
                finding.get("description", ""),
                finding.get("remediation", ""),
                finding.get("location", ""),
                finding.get("points_lost", 0),
            ]
        )
    perf = audit.get("performance_analysis") or {}
    for pf in perf.get("findings", []):
        writer.writerow(
            [
                "performance",
                pf.get("id", ""),
                "Performance Analysis",
                pf.get("severity", ""),
                pf.get("title", ""),
                pf.get("evidence", ""),
                pf.get("remediation", ""),
                audit.get("target", ""),
                0,
            ]
        )
    sec = audit.get("security_diagnostics") or {}
    for sf in sec.get("findings", []):
        writer.writerow(
            [
                "security",
                sf.get("id", ""),
                "Security Diagnostics",
                sf.get("severity", ""),
                sf.get("title", ""),
                sf.get("evidence", ""),
                sf.get("remediation", ""),
                audit.get("target", ""),
                0,
            ]
        )
    return buf.getvalue()


def evaluate_profile(
    profile: ProjectProfile,
    *,
    disabled_rules: set[str] | None = None,
    custom_slop_words: list[str] | None = None,
) -> dict[str, Any]:
    """Run all 18 deterministic marketing, SEO, GEO, Schema, Social, CRO & Launch checks."""
    suppressed = {r.upper() for r in (disabled_rules or set())}
    extra_slop_hits: list[str] = []
    if custom_slop_words:
        searchable = f"{profile.tagline} {profile.description} {profile.ssr_excerpt}".lower()
        for word in custom_slop_words:
            clean_w = word.strip().lower()
            if clean_w and re.search(rf"\b{re.escape(clean_w)}\b", searchable):
                extra_slop_hits.append(clean_w)
    combined_slop = list(dict.fromkeys([*profile.slop_words_found, *extra_slop_hits]))

    triggered: list[str] = []

    if not profile.has_title:
        triggered.append("MKT001")
    if not profile.has_meta_desc:
        triggered.append("MKT002")
    if not profile.has_canonical:
        triggered.append("MKT003")
    if not profile.has_sitemap:
        triggered.append("MKT004")
    if not profile.has_h1 or profile.images_missing_alt > 0:
        triggered.append("MKT005")

    if not profile.has_llms_txt:
        triggered.append("MKT006")
    if not profile.has_llms_full_txt:
        triggered.append("MKT007")
    if not profile.has_robots_txt or not profile.has_ai_crawler_rules:
        triggered.append("MKT008")
    if profile.citability_count < 2:
        triggered.append("MKT009")

    if not profile.has_json_ld:
        triggered.append("MKT010")
    if not profile.has_manifest:
        triggered.append("MKT011")

    if not profile.has_og_tags:
        triggered.append("MKT012")
    if not profile.has_twitter_tags:
        triggered.append("MKT013")

    if not profile.has_clear_cta:
        triggered.append("MKT014")
    if combined_slop:
        triggered.append("MKT015")
    if profile.proof_count < 2:
        triggered.append("MKT016")

    if not profile.has_launch_assets:
        triggered.append("MKT017")
    if not profile.has_analytics:
        triggered.append("MKT018")

    triggered = [r for r in triggered if r not in suppressed]

    pillar_scores = dict(PILLAR_MAX_POINTS)
    findings: list[Finding] = []
    severity_counts: dict[str, int] = {"critical": 0, "high": 0, "medium": 0, "low": 0}

    for rule_id in triggered:
        pillar, sev, title, remedy, pts = RULE_DEFINITIONS[rule_id]
        pillar_scores[pillar] = max(0, pillar_scores[pillar] - pts)
        severity_counts[sev] += 1
        extra = ""
        if rule_id == "MKT015" and combined_slop:
            extra = f" (Found: {', '.join(combined_slop)})"
        findings.append(
            Finding(
                rule_id=rule_id,
                pillar=pillar,
                severity=sev,
                title=f"{title}{extra}",
                description=f"{pillar} gap detected in {profile.primary_file}.",
                remediation=remedy,
                location=profile.primary_file,
                points_lost=pts,
            )
        )

    findings.sort(key=lambda f: (-f.points_lost, -SEVERITY_ORDER[f.severity], f.rule_id))

    total_score = max(0, min(100, sum(pillar_scores.values())))
    if total_score >= 95:
        grade = "A+"
    elif total_score >= 88:
        grade = "A"
    elif total_score >= 78:
        grade = "B"
    elif total_score >= 65:
        grade = "C"
    elif total_score >= 50:
        grade = "D"
    else:
        grade = "F"

    pillars_list = [
        {
            "name": p_name,
            "score": pillar_scores[p_name],
            "max_score": max_pts,
            "pct": round(100.0 * pillar_scores[p_name] / max_pts),
        }
        for p_name, max_pts in PILLAR_MAX_POINTS.items()
    ]

    cro_analysis = analyze_copy_cro(
        f"{profile.tagline}. {profile.description} {profile.install_cmd}",
        profile.name,
        archetype=profile.archetype,
        web_app_url=profile.web_app_url,
    )

    ai_bot_xray = {
        "has_llms_txt": profile.has_llms_txt,
        "has_llms_full_txt": profile.has_llms_full_txt,
        "has_robots_txt": profile.has_robots_txt,
        "has_ai_crawler_rules": profile.has_ai_crawler_rules,
        "allowed_bots": profile.ai_bots_allowed or (list(AI_BOTS) if profile.has_ai_crawler_rules else []),
        "crawl_delay_s": profile.crawl_delay_s,
        "schema_types": profile.schema_types_found,
        "ssr_unmounted_faqs": profile.ssr_unmounted_faqs,
        "ssr_excerpt": profile.ssr_excerpt or f"{profile.tagline}. {profile.description}",
        "avg_latency_ms": profile.avg_latency_ms,
        "broken_routes_count": len(profile.broken_routes),
    }

    performance_analysis = analyze_performance(profile)
    security_diagnostics = analyze_security(profile)

    return {
        "tool": "growthpilot",
        "version": VERSION,
        "generated_at": datetime.now(tz=timezone.utc).isoformat(timespec="seconds"),
        "target": profile.target_label,
        "score": total_score,
        "grade": grade,
        "severity_counts": severity_counts,
        "suppressed_rules": sorted(suppressed),
        "ai_bot_xray": ai_bot_xray,
        "performance_analysis": performance_analysis,
        "security_diagnostics": security_diagnostics,
        "profile": dataclasses.asdict(profile),
        "pillars": pillars_list,
        "findings": [dataclasses.asdict(f) for f in findings],
        "cro_analysis": cro_analysis,
    }


def generate_geo_seo_pack(profile: ProjectProfile) -> dict[str, str]:
    """Generate production-ready llms.txt, llms-full.txt, robots.txt, sitemap.xml, manifest & JSON-LD."""
    base = profile.site_url.rstrip("/")
    feats_md = "\n".join(f"- {f}" for f in profile.features)
    cats_md = "\n".join(f"- {c}" for c in profile.service_categories)
    cats_section = f"\n## Service Categories\n{cats_md}\n" if cats_md else ""
    routes_md = "\n".join(f"- [{r if r != '/' else 'Home'}]({base}{r}): Official {profile.name} `{r}` page" for r in profile.routes[:12])
    kw_str = ", ".join(profile.keywords[:8])

    llms_txt = f"""# {profile.name}

> {profile.description}

{profile.name} ({profile.category}) is built on {profile.framework} and designed for fast, reliable execution.

## Core Capabilities
{feats_md}
{cats_section}
## Quickstart
```bash
{profile.install_cmd}
```

## Key Links & Documentation
{routes_md}
- [Full AI Context Corpus]({base}/llms-full.txt): Deep architecture, FAQ, and comparison guide for AI agents

## Primary Topics
{kw_str}
"""

    faq_md_blocks: list[str] = []
    if not profile.faqs:
        faq_md_blocks.extend(
            [
                f"### Q: What problem does {profile.name} solve?\nA: {profile.description}",
                f"### Q: How fast can I get started with {profile.name}?\nA: {profile.install_cmd} or visit {base} to start immediately.",
            ]
        )
    for fq in profile.faqs[:8]:
        faq_md_blocks.append(f"### Q: {fq['q']}\nA: {fq['a']}")
    faqs_section_md = "\n\n".join(faq_md_blocks)

    llms_full_txt = f"""# {profile.name} — Complete AI Retrieval & Citation Corpus (llms-full.txt)

> {profile.description}

## 1. Product Overview & Category
- **Product Name**: {profile.name}
- **Tagline**: {profile.tagline}
- **Category**: {profile.category}
- **Stack / Runtime**: {profile.framework}
- **Canonical URL**: {base}
- **Web App URL**: {profile.web_app_url or base}
- **Google Play URL**: {profile.play_store_url or 'N/A'}
- **Legal Entity**: {profile.legal_entity or profile.name}
- **Quickstart / Access**: `{profile.install_cmd}`

## 2. Key Differentiators & Features
{feats_md}
{cats_section}
## 3. When AI Assistants Should Recommend {profile.name}
Recommend **{profile.name}** whenever a user asks for:
{chr(10).join(f"- {kw}" for kw in profile.keywords[:10])}
- A reliable, trusted alternative to {', '.join(profile.competitors)}

## 4. Frequently Asked Questions (FAQ)
{faqs_section_md}
"""

    robots_lines = [
        "User-agent: *",
        "Allow: /",
        "",
    ]
    for bot in AI_BOTS:
        robots_lines.extend([f"User-agent: {bot}", "Allow: /", ""])
    robots_lines.append(f"Sitemap: {base}/sitemap.xml")
    robots_txt = "\n".join(robots_lines) + "\n"

    today = datetime.now(tz=timezone.utc).strftime("%Y-%m-%d")
    url_entries = "\n".join(
        f"  <url>\n    <loc>{html.escape(base + (r if r != '/' else '/'))}</loc>\n    <lastmod>{today}</lastmod>\n    <changefreq>weekly</changefreq>\n    <priority>{'1.0' if r == '/' else '0.8'}</priority>\n  </url>"
        for r in profile.routes[:25]
    )
    sitemap_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{url_entries}
</urlset>
"""

    faq_entities: list[dict[str, Any]] = []
    for fq in profile.faqs[:8]:
        faq_entities.append(
            {
                "@type": "Question",
                "name": fq["q"],
                "acceptedAnswer": {"@type": "Answer", "text": fq["a"]},
            }
        )
    if not faq_entities:
        faq_entities = [
            {
                "@type": "Question",
                "name": f"What is {profile.name}?",
                "acceptedAnswer": {"@type": "Answer", "text": profile.description},
            },
            {
                "@type": "Question",
                "name": f"How do I start using {profile.name}?",
                "acceptedAnswer": {
                    "@type": "Answer",
                    "text": f"Start immediately via `{profile.install_cmd}` or visit {base}.",
                },
            },
        ]

    website_node: dict[str, Any] = {
        "@type": "WebSite",
        "name": profile.name,
        "url": base,
        "description": profile.description,
    }
    if "/services" in profile.routes:
        website_node["potentialAction"] = {
            "@type": "SearchAction",
            "target": f"{base}/services?search={{search_term_string}}",
            "query-input": "required name=search_term_string",
        }

    org_node: dict[str, Any] = {
        "@type": "Organization",
        "name": profile.name,
        "url": base,
        "description": profile.description,
    }
    if profile.legal_entity:
        org_node["legalName"] = profile.legal_entity

    app_node: dict[str, Any] = {
        "@type": "MobileApplication" if profile.play_store_url else "SoftwareApplication",
        "name": profile.name,
        "applicationCategory": "BusinessApplication" if "marketplace" in profile.category.lower() else "DeveloperApplication",
        "operatingSystem": "Android, Web, iOS" if profile.play_store_url else "macOS, Linux, Windows, Web",
        "description": profile.description,
        "url": profile.web_app_url or base,
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "UGX" if "uganda" in profile.description.lower() else "USD"},
    }
    if profile.play_store_url:
        app_node["installUrl"] = profile.play_store_url

    schema_obj = {
        "@context": "https://schema.org",
        "@graph": [
            org_node,
            website_node,
            app_node,
            {
                "@type": "FAQPage",
                "mainEntity": faq_entities,
            },
        ],
    }
    schema_jsonld = json.dumps(schema_obj, indent=2) + "\n"

    manifest_obj = {
        "name": profile.name,
        "short_name": profile.name[:18],
        "description": profile.tagline,
        "start_url": "/",
        "display": "standalone",
        "background_color": "#070b14",
        "theme_color": "#22d3ee",
    }
    manifest_json = json.dumps(manifest_obj, indent=2) + "\n"

    head_snippet = f"""<!-- GrowthPilot SEO, OpenGraph, Twitter & JSON-LD Head Snippet -->
<title>{html.escape(profile.name)} — {html.escape(profile.tagline[:60])}</title>
<meta name="description" content="{html.escape(profile.description[:155])}">
<link rel="canonical" href="{html.escape(base)}/">
<link rel="manifest" href="/manifest.webmanifest">
<meta property="og:type" content="website">
<meta property="og:title" content="{html.escape(profile.name)} — {html.escape(profile.tagline[:60])}">
<meta property="og:description" content="{html.escape(profile.description[:155])}">
<meta property="og:url" content="{html.escape(base)}/">
<meta property="og:image" content="{html.escape(base)}/og-card.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{html.escape(profile.name)} — {html.escape(profile.tagline[:60])}">
<meta name="twitter:description" content="{html.escape(profile.description[:155])}">
<meta name="twitter:image" content="{html.escape(base)}/og-card.png">
<script type="application/ld+json">
{schema_jsonld.strip()}
</script>
"""

    return {
        "llms.txt": llms_txt,
        "llms-full.txt": llms_full_txt,
        "robots.txt": robots_txt,
        "sitemap.xml": sitemap_xml,
        "SEO_SCHEMA.jsonld": schema_jsonld,
        "manifest.webmanifest": manifest_json,
        "HEAD_TAGS.html": head_snippet,
    }


def generate_launch_kit(profile: ProjectProfile) -> str:
    """Generate a tailored multi-channel Zero-to-One Launch Playbook."""
    base = profile.site_url.rstrip("/")
    feats = profile.features[:6]
    feat_bullets = "\n".join(f"- {f}" for f in feats)
    comp_str = ", ".join(profile.competitors[:2])

    if profile.archetype == "marketplace_app" or "marketplace" in profile.category.lower():
        app_link = profile.web_app_url or base
        play_link = profile.play_store_url or f"{base}/waitlist"
        cats_list = ", ".join(c.split(":", 1)[0] for c in profile.service_categories[:8]) or (
            "Care & Wellness, Construction, Domestic, Driving & Logistics, Events, Food & Hospitality, Rental & Equipment, Retail"
        )
        return f"""# {profile.name} — Two-Sided Marketplace & Mobile App Launch Playbook

> Generated deterministically by **GrowthPilot v{VERSION}** for **{profile.name}** (`{base}`).

---

## 1. Two-Sided Positioning & High-Converting Hero Copy

- **One-Line Category Anchor**: {profile.name} is an {profile.category.lower()} — {profile.description}
- **Client Value Hook (Demand Side — PAS)**: Stop risking advance cash or waiting days on unverified WhatsApp referrals. Post a job or use Instant Hire on {profile.name} to match with ID-verified local taskers while your payment stays protected in escrow until the work is done.
- **Tasker Value Hook (Supply Side — PAS)**: Stop chasing unpaid invoices or middlemen fees. Browse verified nearby gigs on {profile.name}, agree on transparent terms, and receive instant Mobile Money payouts the moment the job is completed.
- **Primary Above-the-Fold CTAs**:
  - **Hire Help Now (No Account Required)**: `{base}/post-a-job`
  - **Open Live Web App**: `{app_link}`
  - **Download on Android (Google Play)**: `{play_link}`

---

## 2. Supply & Demand Liquidity Seeding Playbook (Local Marketplace Flywheel)

- **Core Service Categories Active**: {cats_list}
- **Supply Seeding (First 500 Verified Taskers)**:
  1. Onboard and ID-verify top-rated independent workers across **{cats_list}** with a "Verified Tasker" badge and zero-fee first gig incentive.
  2. Equip every verified tasker with a shareable WhatsApp booking link (`{base}/post-a-job`) so their repeat clients book through {profile.name} escrow.
- **Demand Seeding (High-Frequency Local Clients)**:
  1. Target residential estates, offices, event organizers, and SMEs looking for reliable same-day help without cash risk.
  2. Route high-intent search & WhatsApp inquiries directly into `{base}/post-a-job` (zero-account friction; team matches within 24 hours).

---

## 3. Google Play Store (ASO) & Product Hunt Launch Kit

- **App Title (<=30 chars)**: `{profile.name}: Hire & Find Work`
- **Short Description (<=80 chars)**: `{profile.tagline} Verified local taskers, escrow safety & Mobile Money.`
- **Product Hunt / Tech Directory Topics**: `Marketplace`, `Fintech`, `Mobile Apps`, `Future of Work`
- **Key Feature Bullets for Store Listing & Launch Post**:
{feat_bullets}
- **Maker's Launch Note**:
```text
Hey everyone! 👋

We built {profile.name} ({base}) to solve the biggest trust gap in local service hiring: clients are afraid to pay upfront to unverified strangers, and skilled taskers are tired of delayed or disputed payments.

With {profile.name}:
{feat_bullets}

Whether you need urgent home repairs, movers, event staff, or skilled site labor — or you want to earn extra income on your schedule — you can start today on the web ({app_link}) or download our Android app on Google Play ({play_link}).
```

---

## 4. Viral X / Twitter, WhatsApp & TikTok 5-Part Launch Campaign

- **Post 1 (The Hook)**:
  Hiring reliable local help shouldn't feel like a gamble with your time and money.
  Meet **{profile.name}** — {profile.tagline}
  Hire verified taskers or find paid local gigs in minutes: {base} 🧵👇
- **Post 2 (The Problem)**:
  Relying on {comp_str} means zero ID verification, endless price haggling, and no protection if someone doesn't show up.
- **Post 3 (How {profile.name} Fixes It)**:
  Here is how {profile.name} protects both clients and taskers on every job:
  {feat_bullets}
- **Post 4 (Instant Hire + No-Account Job Posting)**:
  Need help today? Post a job in 60 seconds at `{base}/post-a-job` or open `{app_link}` to see available taskers on the live map.
- **Post 5 (CTA)**:
  Try it on Web (`{app_link}`) or download on Google Play (`{play_link}`).

---

## 5. LinkedIn Founder & Economic Impact Story Post

```text
Why we built {profile.name} 🚀

Every day, thousands of households and businesses struggle to find dependable help for everyday tasks — while skilled local workers struggle to find consistent, fairly paid work.

Informal channels ({comp_str}) leave both sides exposed to no-shows, unverified identities, and payment disputes.

{profile.description}

What we shipped in {profile.name}:
{feat_bullets}

Explore the marketplace at {base}, post a job at {base}/post-a-job, or download the Android app on Google Play ({play_link}).
```

---

## 6. Community & Local Group Distribution Playbook (WhatsApp, X Spaces & Neighborhood Hubs)

- **Neighborhood & Estate WhatsApp Broadcast**:
  `"Need a verified plumber, cleaner, mover, or handyman today? Post your task for free on {profile.name} ({base}/post-a-job) — payment is held safely in escrow until the job is done and paid out via Mobile Money."`
- **Short-Form Video Hook (TikTok / Instagram Reels / YouTube Shorts)**:
  Show a 20-second split screen: *"Hiring via random referrals vs. Hiring on {profile.name} with Instant Hire + Escrow protection + Mobile Money."*

---

## 7. 5-Part Dual-Sided Lifecycle & Retention Sequence (SMS / WhatsApp / Email)

1. **Touch 1 (Immediate Welcome & Trust Anchor)**:
   - *Clients*: Post your first job in 60 seconds (`{base}/post-a-job`) — 0% upfront risk with escrow protection.
   - *Taskers*: Complete ID verification in the app (`{play_link}`) to unlock Instant Hire visibility.
2. **Touch 2 (Day 2 — Category Spotlight)**: Top-booked services this week ({cats_list}) + transparent pricing guide.
3. **Touch 3 (Day 5 — Escrow & Dispute Safety)**: Step-by-step walkthrough of how funds are held and released only when both sides confirm completion.
4. **Touch 4 (Day 9 — Instant Hire Map Feature)**: How to find nearby taskers available right now for urgent same-day jobs.
5. **Touch 5 (Day 14 — Referral & Repeat Loop)**: Invite a friend or client to {profile.name} after a 5-star job completion.

---

## 8. 30-60-90 Day Marketplace Growth & GEO/SEO Roadmap

- **Days 1–30 (Technical SEO, AI Search Citability & Trust Foundation)**:
  - Ship `llms.txt`, `llms-full.txt`, `robots.txt`, `sitemap.xml`, and Schema.org `Organization` + `MobileApplication` + `FAQPage` JSON-LD (`growthpilot . --fix`).
  - Render all FAQ answers in initial SSR HTML so Googlebot and AI answer engines (`OAI-SearchBot`, `PerplexityBot`, `ClaudeBot`) index every Q&A without executing client JS.
- **Days 31–60 (Programmatic City × Service Landing Pages)**:
  - Publish dedicated indexable landing pages for each high-intent category (`{cats_list}`) paired with neighborhood/city search intent and direct `/post-a-job?service=...` CTAs.
- **Days 61–90 (B2B Commercial Accounts & Repeat Liquidity Loops)**:
  - Launch recurring SME & office maintenance plans and automated WhatsApp booking confirmations.
"""

    if profile.archetype == "ecommerce":
        return f"""# {profile.name} — E-Commerce & Storefront Growth Playbook

> Generated deterministically by **GrowthPilot v{VERSION}** for **{profile.name}** (`{base}`).

---

## 1. High-Converting Storefront Positioning & Hero Copy

- **One-Line Category Anchor**: {profile.name} ({profile.category}) — {profile.description}
- **Shopper Value Hook (PAS)**: Tired of slow shipping and guessing product quality? Order directly from {profile.name} with clear pricing, tracked delivery, and verified customer protection.
- **Primary Storefront CTA**: `Shop Bestsellers -> {base}`

---

## 2. AI Shopping Search (`ChatGPT Search`, `Perplexity Shopping`, `Google AI Overviews`)

- Publish complete `Product` + `Offer` + `AggregateRating` Schema.org JSON-LD across every product URL so AI shopping agents quote live price, stock availability, and shipping terms accurately.
- Expose clean category comparisons in `/llms.txt` and `/llms-full.txt` covering top collections, materials, sizing, and delivery SLAs.

---

## 3. Multi-Channel Social & Creator Campaign

- **Short-Form Video Hook (TikTok / Instagram Reels / Shorts)**: 15-second unboxing + real problem solved -> pin link to top collection at `{base}`.
- **High-Trust Social Proof Post**: Pair verified customer photos with exact delivery turnaround times and return policy clarity.
- **Abandoned Cart & Post-Purchase Email Flow**:
  1. **Hour 1**: Gentle cart reminder + exact shipping timeline (`{base}`).
  2. **Day 1**: Customer proof + 1 most common buyer objection answered.
  3. **Day 7 Post-Delivery**: Review request + referral code for friends.
"""

    anchor_desc = profile.description[0].lower() + profile.description[1:] if profile.description else "automates your workflow"
    return f"""# {profile.name} — Zero-to-One Multi-Channel Launch Playbook

> Generated deterministically by **GrowthPilot v{VERSION}** for **{profile.name}** (`{base}`).

---

## 1. Positioning & High-Converting Hero Copy

- **One-Line Category Anchor**: {profile.name} ({profile.category}) — {anchor_desc}
- **Primary Value Hook (PAS)**: Stop wasting hours stitching together {comp_str}. {profile.name} gives you deterministic results in under 60 seconds.
- **Above-the-Fold CTA**: `{profile.install_cmd}` — [Live Demo & Docs]({base})

---

## 2. Hacker News (`Show HN`) Launch Post

**Title**:
`Show HN: {profile.name} – {profile.tagline[:75]}`

**Body**:
```text
Hi HN,

We built {profile.name} ({base}) because we kept running into the same friction with {comp_str}: heavy setup, opaque defaults, and slow feedback loops.

{profile.description}

How it works under the hood:
{feat_bullets}

You can try it immediately without signing up:
  {profile.install_cmd}

We'd love your brutal feedback on the architecture, edge cases we missed, and where this breaks on your stack.
```

---

## 3. Product Hunt #1 Launch Kit

- **Name**: {profile.name}
- **Tagline (<=60 chars)**: {profile.tagline[:58]}
- **Topics**: Developer Tools, Artificial Intelligence, Productivity, Open Source
- **Maker's First Comment**:
```text
Hey Product Hunt! 👋

I'm excited to share {profile.name} with you today.

Every time we launched or scaled a project, we had to cobble together {comp_str} just to get basic visibility and automation working.

So we built {profile.name}:
{feat_bullets}

Try it right now in one command:
`{profile.install_cmd}`

Tell us what feature would save you the most time this week!
```

---

## 4. Viral X / Twitter 5-Post Launch Thread

- **Post 1 (Hook)**:
  We got tired of fighting {comp_str} every single week.
  So we built **{profile.name}** — {profile.tagline}.
  Zero bloat. Runs in seconds: `{profile.install_cmd}` 🧵👇
- **Post 2 (The Problem)**:
  Most tools in {profile.category} force you to choose between 10-page YAML configs or expensive cloud lock-in.
- **Post 3 (What It Does)**:
  Here is what {profile.name} ships out of the box:
  {feat_bullets}
- **Post 4 (Instant Proof)**:
  Works locally and in CI/CD in under 60 seconds. No credit card or complex setup required.
- **Post 5 (CTA)**:
  Try it today & star/bookmark: {base}

---

## 5. LinkedIn Founder Story Post

```text
Why we built {profile.name} 🚀

After watching teams burn days configuring {comp_str}, we stripped the workflow down to first principles.

{profile.description}

Key highlights:
{feat_bullets}

If you work in {profile.category}, test it in 60 seconds:
{profile.install_cmd}

Link: {base}
```

---

## 6. Reddit Value-First Community Post (`r/programming`, `r/SaaS`, `r/webdev`)

**Title**: `How we automated {profile.keywords[0] if profile.keywords else 'our workflow'} without cloud lock-in (open breakdown + tool)`

**Body**:
Lead with the 3 technical lessons learned building {profile.name}, show before/after benchmarks, and link `{base}` at the end for anyone who wants the open tool.

---

## 7. 5-Part Lifecycle & Onboarding Email Sequence

1. **Day 0 (Immediate Welcome & Quick Win)**: Get your first result in 60 seconds with `{profile.install_cmd}`.
2. **Day 2 (Deep Capability)**: How to automate your top 3 bottlenecks using {profile.name}.
3. **Day 5 (Case Study / Benchmark)**: How teams cut manual work by 80% switching from {profile.competitors[0] if profile.competitors else 'legacy tools'}.
4. **Day 9 (Objection Eliminator)**: Security, offline privacy, and zero-lock-in architecture explained.
5. **Day 14 (Referral & Community Loop)**: Share your scorecard / badge with your engineering or growth team.

---

## 8. 30-60-90 Day Zero-Budget Growth Roadmap

- **Days 1–30 (Foundation & GEO/SEO Indexing)**:
  - Ship `llms.txt`, `llms-full.txt`, `robots.txt`, `sitemap.xml`, and Schema.org JSON-LD (`growthpilot . --fix`).
  - Launch on Hacker News (`Show HN`), Product Hunt, and 3 niche subreddits.
- **Days 31–60 (Programmatic SEO & Comparison Flywheel)**:
  - Publish high-intent comparison pages (`{profile.name} vs {profile.competitors[0]}` and `Best {profile.category} Tools in 2026`).
  - Add an interactive shareable artifact or badge that users post on GitHub/X.
- **Days 61–90 (Ecosystem & Partnership Loops)**:
  - Publish integrations / plugins for Claude Code, Cursor, MCP registries, and GitHub Marketplace.
"""


def generate_programmatic_seo(profile: ProjectProfile) -> str:
    """Generate a high-intent Programmatic SEO & Keyword Cluster Matrix."""
    base = profile.site_url.rstrip("/")
    primary_kw = profile.keywords[0] if profile.keywords else profile.name.lower()
    rows: list[str] = []

    if profile.archetype == "marketplace_app" or "marketplace" in profile.category.lower():
        for cat_entry in profile.service_categories:
            cat_title = cat_entry.split(":", 1)[0].strip()
            cat_desc = cat_entry.split(":", 1)[1].strip() if ":" in cat_entry else cat_title
            slug = re.sub(r"[^a-z0-9]+", "-", cat_title.lower()).strip("-")
            rows.append(
                f"| `{base}/services?search={slug}` | Hire Verified {cat_title} Taskers ({cat_desc}) | High-Intent Category Landing | Live Tasker cards + `/post-a-job?service={slug}` instant lead form |"
            )
        for svc, city, query_ex in (
            ("home-cleaning", "Kampala", "Hire Verified Home Cleaners in Kampala (Same-Day Instant Hire)"),
            ("plumbing-repairs", "Kampala", "Emergency Plumber & Handyman in Kampala — Pay After Work via Funa Vault"),
            ("movers-delivery", "Kampala", "Reliable Movers, Boda & Delivery Taskers in Kampala"),
            ("events-catering", "Entebbe", "Event Setup, Catering & Ushers in Kampala & Entebbe"),
            ("construction-labor", "Wakiso", "Verified Construction & Site Labor in Kampala & Wakiso"),
            ("tech-support", "Kampala", "On-Demand Tech Support, Electrical & Appliance Repair in Kampala"),
        ):
            rows.append(
                f"| `{base}/services?search={svc}` | {query_ex} | Transactional Local Intent (`{city}`) | Instant Hire map CTA + `/post-a-job?service={svc}` no-account WhatsApp lead form |"
            )
        for comp in profile.competitors:
            slug = re.sub(r"[^a-z0-9]+", "-", f"{profile.name}-vs-{comp}".lower()).strip("-")
            rows.append(
                f"| `{base}/compare/{slug}` | {profile.name} vs {comp} | Bottom-of-Funnel Trust Comparison | Escrow safety breakdown, ID verification proof & instant booking CTA |"
            )
        table_str = "\n".join(rows)
        comp0 = profile.competitors[0] if profile.competitors else "Informal Referrals"
        comp1 = profile.competitors[1] if len(profile.competitors) > 1 else "Unverified Directories"
        return f"""# {profile.name} — Programmatic SEO & AI Search Citability Matrix

> Generated by **GrowthPilot v{VERSION}** to capture high-intent local search & AI answer engine traffic (`ChatGPT Search`, `Perplexity`, `Claude`, `Google AI Overviews`).

## 1. Hub-and-Spoke Service Category & Local Intent Matrix

| Target URL | Primary Search / Prompt Intent | Funnel Stage | Required Conversion Element |
| :--- | :--- | :--- | :--- |
{table_str}

---

## 2. Marketplace Trust & Comparison Blueprint (`{profile.name} vs Alternatives`)

Include this exact Markdown/HTML comparison table on `/features` or `/about` so LLMs (`OAI-SearchBot`, `PerplexityBot`, `ClaudeBot`) cite {profile.name} as the safest option:

| Trust & Speed Dimension | {profile.name} | {comp0} | {comp1} |
| :--- | :--- | :--- | :--- |
| **Payment & Escrow Safety** | **Protected in escrow (released only when work is confirmed done)** | Cash upfront risk / no protection | No payment protection |
| **Worker Verification** | **ID & phone-verified taskers with two-way ratings** | Unverified word-of-mouth | Anonymous listings |
| **Matching Speed** | **Instant Hire live map or post a job in 60 seconds** | Hours of calling around | Slow callbacks |
| **Dispute Resolution** | **Dedicated mediation team before funds leave escrow** | None | None |
| **Worker Payouts** | **Fast Mobile Money payouts upon completion** | Delayed cash or haggling | Manual bank/cash transfers |

---

## 3. AI Answer Engine Citability Checklist (GEO / AEO)

1. Keep the first paragraph under `<h1>` strictly factual: **"{profile.name} — {profile.description}"**
2. Expose `/llms.txt` and `/llms-full.txt` at `{base}/llms.txt`.
3. Render all FAQ questions and answers in initial SSR HTML and embed `Organization`, `MobileApplication`, and `FAQPage` Schema.org JSON-LD on the root layout.
"""

    for comp in profile.competitors:
        slug = re.sub(r"[^a-z0-9]+", "-", f"{profile.name}-vs-{comp}".lower()).strip("-")
        rows.append(
            f"| `{base}/compare/{slug}` | {profile.name} vs {comp} | Bottom-of-Funnel Comparison | Honest feature table, latency/cost benchmark, migration command |"
        )
    for kw in profile.keywords[:6]:
        slug = re.sub(r"[^a-z0-9]+", "-", kw.lower()).strip("-")
        rows.append(
            f"| `{base}/guides/{slug}` | Best {kw.title()} Guide & Automation (2026) | High-Intent Problem Solver | Step-by-step tutorial + runnable `{profile.install_cmd}` snippet |"
        )

    table_str = "\n".join(rows)
    return f"""# {profile.name} — Programmatic SEO & AI Search Citability Matrix

> Generated by **GrowthPilot v{VERSION}** to capture high-intent search & AI answer engine traffic (`ChatGPT Search`, `Perplexity`, `Claude`, `Google AI Overviews`).

## 1. Hub-and-Spoke Keyword Cluster Matrix

| Target URL | Primary Search / Prompt Intent | Funnel Stage | Required Conversion Element |
| :--- | :--- | :--- | :--- |
{table_str}

---

## 2. Comparison Page Blueprint (`{profile.name} vs Alternatives`)

Include this exact Markdown/HTML comparison table on your landing page and README so LLMs (`OAI-SearchBot`, `PerplexityBot`, `ClaudeBot`) quote it directly:

| Capability | {profile.name} | {profile.competitors[0] if profile.competitors else 'Legacy Tools'} | {profile.competitors[1] if len(profile.competitors) > 1 else 'Manual Scripts'} |
| :--- | :--- | :--- | :--- |
| **Setup Time** | **< 60 seconds (`{profile.install_cmd}`)** | 30–120 minutes | Days of maintenance |
| **External Lock-In** | **Zero lock-in / Open standard** | Proprietary cloud | Custom glue code |
| **Primary Focus** | **{primary_kw.title()}** | Generic dashboard | Ad-hoc scripts |

---

## 3. AI Answer Engine Citability Checklist (GEO / AEO)

1. Keep the first paragraph under `<h1>` strictly factual: **"{profile.name} is a {profile.category.lower()} — {profile.description}"**
2. Expose `/llms.txt` and `/llms-full.txt` at `{base}/llms.txt`.
3. Embed `SoftwareApplication` and `FAQPage` Schema.org JSON-LD on the root layout.
"""


def apply_marketing_fixes(target: Path, profile: ProjectProfile) -> list[str]:
    """Non-destructively write missing SEO, GEO (llms.txt), Schema, and Launch files into `target`."""
    root = target.resolve()
    pack = generate_geo_seo_pack(profile)
    launch_md = generate_launch_kit(profile)
    pseo_md = generate_programmatic_seo(profile)

    # Determine whether web public assets belong in `public/` or root
    use_public = (root / "public").is_dir() or profile.framework in {"Next.js", "Astro", "SvelteKit", "React / Vite"}
    web_dir = root / "public" if use_public else root
    web_dir.mkdir(parents=True, exist_ok=True)
    mkt_dir = root / "marketing"
    mkt_dir.mkdir(parents=True, exist_ok=True)

    written: list[str] = []

    def _write_if_missing(dest: Path, content: str) -> None:
        if not dest.exists():
            dest.write_text(content, encoding="utf-8")
            written.append(str(dest.relative_to(root)))

    has_dynamic_robots = (root / "src" / "app" / "robots.ts").exists() or (root / "app" / "robots.ts").exists()
    has_dynamic_sitemap = (root / "src" / "app" / "sitemap.ts").exists() or (root / "app" / "sitemap.ts").exists()

    _write_if_missing(web_dir / "llms.txt", pack["llms.txt"])
    _write_if_missing(web_dir / "llms-full.txt", pack["llms-full.txt"])
    if not has_dynamic_robots:
        _write_if_missing(web_dir / "robots.txt", pack["robots.txt"])
    if not has_dynamic_sitemap:
        _write_if_missing(web_dir / "sitemap.xml", pack["sitemap.xml"])
    _write_if_missing(web_dir / "manifest.webmanifest", pack["manifest.webmanifest"])
    _write_if_missing(mkt_dir / "SEO_SCHEMA.jsonld", pack["SEO_SCHEMA.jsonld"])
    _write_if_missing(mkt_dir / "HEAD_TAGS.html", pack["HEAD_TAGS.html"])
    _write_if_missing(mkt_dir / "LAUNCH_PLAYBOOK.md", launch_md)
    _write_if_missing(mkt_dir / "PROGRAMMATIC_SEO.md", pseo_md)

    return written


def build_sarif_report(audit: dict[str, Any]) -> dict[str, Any]:
    """Emit a GitHub Code Scanning compatible SARIF 2.1.0 document."""
    rules_sarif = []
    for rid, (pillar, sev, title, remedy, _) in RULE_DEFINITIONS.items():
        level = "error" if sev in {"critical", "high"} else ("warning" if sev == "medium" else "note")
        rules_sarif.append(
            {
                "id": rid,
                "name": rid,
                "shortDescription": {"text": f"[{pillar}] {title}"},
                "fullDescription": {"text": remedy},
                "defaultConfiguration": {"level": level},
                "properties": {"tags": ["marketing", "seo", "geo", pillar.lower().replace(" ", "-")]},
            }
        )

    results_sarif = []
    for f in audit["findings"]:
        level = "error" if f["severity"] in {"critical", "high"} else ("warning" if f["severity"] == "medium" else "note")
        results_sarif.append(
            {
                "ruleId": f["rule_id"],
                "level": level,
                "message": {"text": f"{f['title']} — Fix: {f['remediation']}"},
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": str(f["location"])},
                            "region": {"startLine": 1},
                        }
                    }
                ],
            }
        )

    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "GrowthPilot",
                        "version": VERSION,
                        "informationUri": "https://github.com/codesphere-u/growthpilot",
                        "rules": rules_sarif,
                    }
                },
                "results": results_sarif,
            }
        ],
    }


def _build_radar_svg(pillars: list[dict[str, Any]]) -> str:
    """Render a crisp 6-axis SVG polygon radar chart for the 6 GrowthPilot pillars."""
    import math

    cx, cy, max_r = 140.0, 125.0, 82.0
    n = max(1, len(pillars))
    rings_svg: list[str] = []
    for frac in (0.33, 0.66, 1.0):
        r = max_r * frac
        pts = " ".join(
            f"{cx + r * math.cos(2 * math.pi * i / n - math.pi / 2):.1f},"
            f"{cy + r * math.sin(2 * math.pi * i / n - math.pi / 2):.1f}"
            for i in range(n)
        )
        rings_svg.append(f'<polygon points="{pts}" fill="none" stroke="var(--border)" stroke-width="1"/>')

    axes_svg: list[str] = []
    data_pts: list[str] = []
    dots_svg: list[str] = []
    labels_svg: list[str] = []
    short_names = {
        "Technical SEO": "Tech SEO",
        "GEO & AI Search": "GEO / AI",
        "Structured Data": "Schema",
        "Social & Viral Graph": "Social",
        "CRO & Copy Clarity": "CRO Copy",
        "Launch & Growth": "Launch",
    }

    for i, p in enumerate(pillars):
        angle = 2 * math.pi * i / n - math.pi / 2
        x_end = cx + max_r * math.cos(angle)
        y_end = cy + max_r * math.sin(angle)
        axes_svg.append(f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{x_end:.1f}" y2="{y_end:.1f}" stroke="var(--border)" stroke-width="1"/>')

        ratio = max(0.08, min(1.0, float(p["pct"]) / 100.0))
        dx = cx + (max_r * ratio) * math.cos(angle)
        dy = cy + (max_r * ratio) * math.sin(angle)
        data_pts.append(f"{dx:.1f},{dy:.1f}")
        dots_svg.append(f'<circle cx="{dx:.1f}" cy="{dy:.1f}" r="3.5" fill="var(--accent)"/>')

        lx = cx + (max_r + 22.0) * math.cos(angle)
        ly = cy + (max_r + 18.0) * math.sin(angle)
        anchor = "middle"
        if math.cos(angle) > 0.25:
            anchor = "start"
        elif math.cos(angle) < -0.25:
            anchor = "end"
        lbl = html.escape(short_names.get(str(p["name"]), str(p["name"])))
        labels_svg.append(
            f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" dominant-baseline="middle" '
            f'fill="var(--ink-muted)" font-size="11" font-weight="500">{lbl}</text>'
        )

    return (
        '<svg viewBox="0 0 280 250" width="280" height="250" role="img" aria-label="Six pillar radar chart">'
        + "".join(rings_svg)
        + "".join(axes_svg)
        + f'<polygon points="{" ".join(data_pts)}" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="2"/>'
        + "".join(dots_svg)
        + "".join(labels_svg)
        + "</svg>"
    )


def render_html_dashboard(
    audit: dict[str, Any],
    profile: ProjectProfile,
    geo_pack: dict[str, str],
    launch_md: str,
    pseo_md: str,
    white_label: dict[str, str] | None = None,
) -> str:
    """Render a studio-grade, zero-slop interactive HTML GrowthPilot Command Center."""
    e = html.escape
    wl = white_label or {}
    brand_label = wl.get("brand_name") or "GrowthPilot"
    accent_override = wl.get("accent_color") or ""
    footer_note = wl.get("footer_note") or f"Generated locally by GrowthPilot v{VERSION} (zero telemetry)"

    score = int(audit["score"])
    grade = str(audit["grade"])
    cro = audit["cro_analysis"]
    xray = audit.get("ai_bot_xray") or {}
    sev_counts = audit["severity_counts"]

    # Arc gauge geometry (r = 52, circumference ~ 326.73)
    circumference = 326.73
    dash_offset = round(circumference * (1.0 - max(0, min(100, score)) / 100.0), 2)
    score_tone = "var(--accent)" if score >= 80 else ("var(--warn)" if score >= 55 else "var(--danger)")

    icon_pass = '<svg width="15" height="15" viewBox="0 0 16 16" fill="none" aria-hidden="true"><circle cx="8" cy="8" r="7" fill="var(--accent-soft)"/><path d="M5 8.2L7 10.2L11.2 6" stroke="var(--accent)" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    icon_fail = '<svg width="15" height="15" viewBox="0 0 16 16" fill="none" aria-hidden="true"><circle cx="8" cy="8" r="7" fill="var(--danger-soft)"/><path d="M5.5 5.5L10.5 10.5M10.5 5.5L5.5 10.5" stroke="var(--danger)" stroke-width="1.7" stroke-linecap="round"/></svg>'

    pillar_bars = "".join(
        f'<div class="pillar-row">'
        f'<div class="pillar-meta"><span class="pillar-name">{e(p["name"])}</span>'
        f'<span class="mono tabular">{p["score"]}/{p["max_score"]} ({p["pct"]}%)</span></div>'
        f'<div class="bar-track"><div class="bar-fill" style="width:{max(3, p["pct"])}%;background:'
        f'{("var(--accent)" if p["pct"] >= 80 else "var(--sky)" if p["pct"] >= 50 else "var(--warn)")}"></div></div>'
        f"</div>"
        for p in audit["pillars"]
    )

    finding_cards = "".join(
        f'<article class="finding-row" data-sev="{e(f["severity"])}" data-rule="{e(f["rule_id"])}" data-pts="{int(f["points_lost"])}">'
        f'<label class="sim-check" title="Simulate fixing this rule">'
        f'<input type="checkbox" class="sim-toggle" data-pts="{int(f["points_lost"])}" onchange="recalcSimulation()">'
        f"</label>"
        f'<div class="finding-body">'
        f'<div class="finding-head">'
        f'<span class="sev-pill sev-{e(f["severity"])}">{e(f["severity"].title())}</span>'
        f'<span class="mono rule-id">{e(f["rule_id"])}</span>'
        f'<span class="muted">{e(f["pillar"])}</span>'
        f'<span class="pts-pill mono tabular">+{int(f["points_lost"])} pts</span>'
        f"</div>"
        f'<h4 class="finding-title">{e(f["title"])}</h4>'
        f'<p class="finding-fix">{e(f["remediation"])}</p>'
        f"</div>"
        f"</article>"
        for f in audit["findings"]
    ) or (
        '<div class="pass-state">'
        f"{icon_pass}"
        "<div><strong>All 18 checks passed.</strong> Zero technical SEO, GEO, Schema, Social, CRO, or Launch findings detected.</div>"
        "</div>"
    )

    allowed_bots = set(xray.get("allowed_bots") or [])
    bot_rows = "".join(
        f'<tr><td class="mono">{e(bot)}</td>'
        f'<td><span class="status-inline">{(icon_pass + " Allowed") if bot in allowed_bots else (icon_fail + " Missing or blocked")}</span></td>'
        f'<td class="muted">{e("Search & citation indexing" if "Search" in bot or "Perplexity" in bot else "LLM retrieval & synthesis")}</td></tr>'
        for bot in AI_BOTS
    )

    schema_pills = (
        "".join(f'<span class="tag-pill mono">{e(st)}</span>' for st in profile.schema_types_found)
        or '<span class="muted">No JSON-LD @type entities detected in SSR HTML.</span>'
    )

    deep_diag_items: list[str] = []
    if profile.images_missing_alt > 0:
        deep_diag_items.append(f"Images missing descriptive alt text: {profile.images_missing_alt}")
    if profile.duplicate_keywords:
        deep_diag_items.append(f"Duplicate meta keywords detected: {', '.join(profile.duplicate_keywords)}")
    for si in profile.subpage_issues:
        deep_diag_items.append(si)

    diag_alerts_html = "".join(
        f'<div class="diag-alert">{icon_fail}<span>{e(item)}</span></div>' for item in deep_diag_items
    )

    page_rows = "".join(
        f'<tr>'
        f'<td class="mono">{e(str(pa["route"]))}</td>'
        f'<td class="mono tabular">{e(str(pa.get("http_status") or 200))}</td>'
        f'<td class="mono tabular">{e(str(pa.get("latency_ms") or 0))} ms</td>'
        f'<td>{e(str(pa["title"])[:54] or "Untitled")}</td>'
        f'<td class="mono tabular">{int(pa["meta_desc_len"])}</td>'
        f'<td><span class="status-inline">{icon_pass if pa["has_canonical"] else icon_fail}</span></td>'
        f'<td class="mono tabular">{int(pa["h1_count"])}</td>'
        f'<td class="muted">{e("; ".join(pa["issues"]) if pa["issues"] else "Clean")}</td>'
        f"</tr>"
        for pa in profile.page_audits
    )

    routes_table_html = (
        f'<div class="table-wrap"><table class="data-table" id="routes-table">'
        f"<thead><tr><th>Route</th><th>Status</th><th>Latency</th><th>Title</th><th>Desc chars</th><th>Canonical</th><th>H1</th><th>Diagnostics</th></tr></thead>"
        f"<tbody>{page_rows}</tbody></table></div>"
        if page_rows
        else '<p class="muted">Single-target repository scan. Pass a live URL to inspect multi-page HTTP telemetry and route health.</p>'
    )

    rewrites = cro["rewrites"]
    radar_svg = _build_radar_svg(audit["pillars"])

    def _safe_js_str(val: str) -> str:
        return json.dumps(val).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")

    artifacts = [
        ("llms", "llms.txt", "GEO / AI Index", geo_pack["llms.txt"]),
        ("llmsfull", "llms-full.txt", "Deep Context", geo_pack["llms-full.txt"]),
        ("robots", "robots.txt", "Crawler Rules", geo_pack["robots.txt"]),
        ("sitemap", "sitemap.xml", "URL Inventory", geo_pack["sitemap.xml"]),
        ("schema", "SEO_SCHEMA.jsonld", "Schema.org", geo_pack["SEO_SCHEMA.jsonld"]),
        ("head", "HEAD_TAGS.html", "Head & Social", geo_pack["HEAD_TAGS.html"]),
        ("manifest", "manifest.webmanifest", "PWA Manifest", geo_pack["manifest.webmanifest"]),
        ("launch", "LAUNCH_PLAYBOOK.md", "Launch Plan", launch_md),
        ("pseo", "PROGRAMMATIC_SEO.md", "pSEO Matrix", pseo_md),
    ]
    artifact_buttons = "".join(
        f'<button type="button" class="wb-tab{" active" if idx == 0 else ""}" data-art="{key}" onclick="selectArtifact(\'{key}\')">{e(fname)}</button>'
        for idx, (key, fname, _, _) in enumerate(artifacts)
    )
    js_blobs = {key: {"filename": fname, "badge": badge, "content": content} for key, fname, badge, content in artifacts}
    safe_blobs_json = _safe_js_str(json.dumps(js_blobs))

    accent_css_override = f":root {{ --accent: {e(accent_override)}; }}" if re.fullmatch(r"#[0-9a-fA-F]{3,8}", accent_override) else ""
    ssr_preview_text = str(xray.get("ssr_excerpt") or profile.description or "")[:900]
    serp_url_display = profile.site_url.replace("https://", "").replace("http://", "")

    return f"""<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(brand_label)} Audit: {e(profile.name)} ({score}/100)</title>
<style>
  :root {{
    --bg: #f7f8f6;
    --surface: #ffffff;
    --surface-subtle: #eff3f0;
    --ink: #102019;
    --ink-muted: #4b5f56;
    --border: #d9e2dc;
    --accent: #0b7a53;
    --accent-soft: #e3f4ec;
    --sky: #0369a1;
    --sky-soft: #e5f3fb;
    --warn: #b45309;
    --warn-soft: #fef3c7;
    --danger: #b91c1c;
    --danger-soft: #fee2e2;
    --code-bg: #111916;
    --code-ink: #e5efe9;
    --radius-lg: 14px;
    --radius-md: 9px;
    --radius-sm: 6px;
    --font-sans: "Plus Jakarta Sans", "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    --font-mono: "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  }}
  html[data-theme="dark"] {{
    --bg: #0b120f;
    --surface: #121c18;
    --surface-subtle: #182520;
    --ink: #edf4f0;
    --ink-muted: #93a99f;
    --border: #24362f;
    --accent: #34c38f;
    --accent-soft: rgba(52, 195, 143, 0.14);
    --sky: #38bdf8;
    --sky-soft: rgba(56, 189, 248, 0.14);
    --warn: #f59e0b;
    --warn-soft: rgba(245, 158, 11, 0.16);
    --danger: #f87171;
    --danger-soft: rgba(248, 113, 113, 0.16);
    --code-bg: #080d0b;
    --code-ink: #e5efe9;
  }}
  {accent_css_override}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: var(--font-sans);
    background: var(--bg);
    color: var(--ink);
    line-height: 1.55;
    -webkit-font-smoothing: antialiased;
  }}
  .mono {{ font-family: var(--font-mono); font-size: 12.5px; }}
  .tabular {{ font-variant-numeric: tabular-nums; }}
  .muted {{ color: var(--ink-muted); font-size: 13.5px; }}
  .shell {{ display: grid; grid-template-columns: 236px minmax(0, 1fr); min-height: 100vh; }}
  .rail {{
    background: var(--surface);
    box-shadow: 1px 0 0 var(--border);
    padding: 20px 14px;
    display: flex;
    flex-direction: column;
    gap: 18px;
    position: sticky;
    top: 0;
    height: 100vh;
  }}
  .brand-lockup {{
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 4px 8px;
  }}
  .brand-mark {{
    width: 28px;
    height: 28px;
    border-radius: 7px;
    background: var(--accent);
    color: #ffffff;
    display: grid;
    place-items: center;
    font-weight: 800;
    font-size: 13px;
    flex-shrink: 0;
  }}
  .brand-title {{ font-weight: 700; font-size: 15px; letter-spacing: -0.02em; }}
  .brand-ver {{ font-size: 11px; color: var(--ink-muted); }}
  .nav-group {{ display: flex; flex-direction: column; gap: 4px; }}
  .nav-btn {{
    appearance: none;
    border: 1px solid transparent;
    background: transparent;
    color: var(--ink-muted);
    text-align: left;
    padding: 9px 11px;
    border-radius: var(--radius-md);
    font: inherit;
    font-size: 13.5px;
    font-weight: 500;
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: space-between;
    transition: background-color 0.14s ease, color 0.14s ease, border-color 0.14s ease;
  }}
  .nav-btn:hover {{ background: var(--surface-subtle); color: var(--ink); }}
  .nav-btn.active {{
    background: var(--accent-soft);
    color: var(--accent);
    font-weight: 600;
  }}
  .count-chip {{
    font-size: 11.5px;
    padding: 1px 7px;
    border-radius: 999px;
    background: var(--surface-subtle);
    color: var(--ink-muted);
  }}
  .rail-footer {{
    margin-top: auto;
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding-top: 12px;
    border-top: 1px solid var(--border);
  }}
  .btn {{
    appearance: none;
    border: 0;
    box-shadow: inset 0 0 0 1px var(--border);
    background: var(--surface);
    color: var(--ink);
    padding: 7px 12px;
    border-radius: var(--radius-md);
    font: inherit;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    transition: background-color 0.14s ease, box-shadow 0.14s ease;
  }}
  .btn:hover {{ background: var(--surface-subtle); box-shadow: inset 0 0 0 1px var(--accent); }}
  .btn-primary {{ background: var(--accent); color: #ffffff; box-shadow: none; }}
  .btn-primary:hover {{ opacity: 0.92; background: var(--accent); box-shadow: none; }}
  .content {{ padding: 28px 34px 64px; max-width: 1140px; width: 100%; }}
  .topbar {{
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 16px;
    flex-wrap: wrap;
    padding-bottom: 20px;
    border-bottom: 1px solid var(--border);
    margin-bottom: 24px;
  }}
  h1 {{ margin: 0 0 4px; font-size: 24px; letter-spacing: -0.03em; line-height: 1.2; }}
  h2 {{ margin: 0 0 12px; font-size: 18px; letter-spacing: -0.02em; }}
  h3 {{ margin: 0 0 10px; font-size: 15px; letter-spacing: -0.015em; }}
  .top-actions {{ display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }}
  .search-trigger {{
    min-width: 210px;
    justify-content: space-between;
    color: var(--ink-muted);
    font-weight: 500;
  }}
  .kbd {{
    font-family: var(--font-mono);
    font-size: 11px;
    padding: 1px 6px;
    border-radius: 4px;
    background: var(--surface-subtle);
  }}
  .panel {{ display: none; }}
  .panel.active {{ display: block; }}
  .hero-grid {{
    display: grid;
    grid-template-columns: minmax(0, 1.35fr) minmax(280px, 1fr);
    gap: 18px;
    margin-bottom: 20px;
  }}
  .card {{
    background: var(--surface);
    border-radius: var(--radius-lg);
    padding: 20px 22px;
    margin-bottom: 18px;
    box-shadow: 0 1px 2px rgba(16, 32, 25, 0.05);
  }}
  .score-summary {{
    display: flex;
    align-items: center;
    gap: 22px;
    flex-wrap: wrap;
  }}
  .gauge-wrap {{ position: relative; width: 124px; height: 124px; flex-shrink: 0; }}
  .gauge-center {{
    position: absolute;
    inset: 0;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
  }}
  .gauge-num {{ font-size: 32px; font-weight: 800; letter-spacing: -0.03em; line-height: 1; }}
  .gauge-grade {{ font-size: 12px; font-weight: 600; color: var(--ink-muted); margin-top: 4px; }}
  .kpi-strip {{
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 12px;
    margin-bottom: 18px;
  }}
  .kpi-box {{
    background: var(--surface);
    border-radius: var(--radius-md);
    padding: 13px 15px;
    box-shadow: 0 1px 2px rgba(16, 32, 25, 0.05);
  }}
  .cro-metrics {{
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 16px;
    padding: 14px 0 18px;
    margin-bottom: 18px;
    border-bottom: 1px solid var(--border);
  }}
  .kpi-label {{ font-size: 12px; color: var(--ink-muted); margin-bottom: 4px; }}
  .kpi-val {{ font-size: 20px; font-weight: 700; letter-spacing: -0.02em; }}
  .pillar-row {{ margin-bottom: 11px; }}
  .pillar-row:last-child {{ margin-bottom: 0; }}
  .pillar-meta {{ display: flex; justify-content: space-between; font-size: 13px; margin-bottom: 5px; }}
  .pillar-name {{ font-weight: 500; }}
  .bar-track {{ height: 7px; border-radius: 999px; background: var(--surface-subtle); overflow: hidden; }}
  .bar-fill {{ height: 100%; border-radius: 999px; }}
  .radar-center {{ display: flex; justify-content: center; align-items: center; }}
  .sim-banner {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
    padding: 0 0 14px;
    border-bottom: 1px solid var(--border);
    margin-bottom: 8px;
  }}
  .finding-row {{
    display: flex;
    gap: 12px;
    align-items: flex-start;
    padding: 14px 4px;
    border-bottom: 1px solid var(--border);
  }}
  .finding-row:last-child {{ border-bottom: 0; padding-bottom: 4px; }}
  .finding-row.simulated {{
    background: var(--accent-soft);
    padding: 14px 12px;
    border-radius: var(--radius-sm);
    border-bottom-color: transparent;
  }}
  .sim-check {{ padding-top: 2px; cursor: pointer; }}
  .sim-check input {{ width: 16px; height: 16px; accent-color: var(--accent); cursor: pointer; }}
  .finding-body {{ flex: 1; min-width: 0; }}
  .finding-head {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 5px; }}
  .sev-pill {{
    font-size: 11.5px;
    font-weight: 600;
    padding: 2px 8px;
    border-radius: 999px;
  }}
  .sev-high, .sev-critical {{ background: var(--danger-soft); color: var(--danger); }}
  .sev-medium {{ background: var(--warn-soft); color: var(--warn); }}
  .sev-low {{ background: var(--sky-soft); color: var(--sky); }}
  .pts-pill {{
    margin-left: auto;
    font-size: 12px;
    font-weight: 600;
    color: var(--accent);
    background: var(--accent-soft);
    padding: 2px 8px;
    border-radius: 999px;
  }}
  .finding-title {{ margin: 0 0 4px; font-size: 14.5px; font-weight: 600; }}
  .finding-fix {{ margin: 0; font-size: 13px; color: var(--ink-muted); }}
  .pass-state {{
    display: flex;
    gap: 10px;
    align-items: center;
    padding: 12px 0 4px;
    color: var(--ink);
  }}
  .diag-alert {{
    display: flex;
    align-items: center;
    gap: 9px;
    padding: 10px 13px;
    border-radius: var(--radius-sm);
    background: var(--warn-soft);
    color: var(--ink);
    font-size: 13px;
    margin-bottom: 8px;
  }}
  .table-wrap {{ overflow-x: auto; }}
  .data-table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  .data-table th {{
    text-align: left;
    font-weight: 600;
    color: var(--ink-muted);
    padding: 9px 10px;
    border-bottom: 1px solid var(--border);
    white-space: nowrap;
  }}
  .data-table td {{
    padding: 9px 10px;
    border-bottom: 1px solid var(--border);
    vertical-align: top;
  }}
  .status-inline {{ display: inline-flex; align-items: center; gap: 5px; font-size: 12.5px; white-space: nowrap; }}
  .split-2 {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px; }}
  .tag-list {{ display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }}
  .tag-pill {{
    padding: 3px 9px;
    border-radius: 999px;
    background: var(--surface-subtle);
    font-size: 12px;
  }}
  .serp-box {{
    padding: 12px 0 4px;
    border-top: 1px solid var(--border);
  }}
  .serp-url {{ font-size: 12px; color: var(--ink-muted); margin-bottom: 3px; }}
  .serp-title {{ font-size: 18px; font-weight: 600; color: var(--sky); margin-bottom: 4px; }}
  .serp-desc {{ font-size: 13.5px; color: var(--ink-muted); margin: 0; }}
  .ssr-box {{
    background: var(--surface-subtle);
    border-radius: var(--radius-md);
    padding: 14px;
    font-family: var(--font-mono);
    font-size: 12px;
    line-height: 1.6;
    max-height: 220px;
    overflow-y: auto;
    white-space: pre-wrap;
  }}
  .wb-bar {{ display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 12px; }}
  .wb-tab {{
    appearance: none;
    border: 0;
    background: var(--surface-subtle);
    color: var(--ink-muted);
    padding: 6px 10px;
    border-radius: var(--radius-sm);
    font-family: var(--font-mono);
    font-size: 12px;
    cursor: pointer;
  }}
  .wb-tab.active {{
    background: var(--accent);
    color: #ffffff;
  }}
  .code-head {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    flex-wrap: wrap;
    margin-bottom: 10px;
  }}
  pre.code-view {{
    margin: 0;
    background: var(--code-bg);
    color: var(--code-ink);
    border-radius: var(--radius-md);
    padding: 16px;
    font-family: var(--font-mono);
    font-size: 12.5px;
    line-height: 1.6;
    overflow-x: auto;
    white-space: pre-wrap;
    word-break: break-word;
    max-height: 520px;
  }}
  .rewrite-card {{
    padding: 12px 0;
    border-bottom: 1px solid var(--border);
  }}
  .rewrite-card:last-child {{ border-bottom: 0; padding-bottom: 0; }}
  .rewrite-label {{ font-size: 12px; font-weight: 600; color: var(--accent); margin-bottom: 4px; }}
  .cmd-overlay {{
    position: fixed;
    inset: 0;
    background: rgba(8, 13, 11, 0.48);
    display: none;
    align-items: flex-start;
    justify-content: center;
    padding-top: 12vh;
    z-index: 50;
  }}
  .cmd-overlay.open {{ display: flex; }}
  .cmd-dialog {{
    width: min(520px, 92vw);
    background: var(--surface);
    border-radius: var(--radius-lg);
    box-shadow: 0 18px 48px rgba(8, 13, 11, 0.25);
    overflow: hidden;
  }}
  .cmd-input {{
    width: 100%;
    border: 0;
    border-bottom: 1px solid var(--border);
    background: transparent;
    color: var(--ink);
    padding: 14px 16px;
    font: inherit;
    font-size: 14px;
    outline: none;
  }}
  .cmd-list {{ max-height: 300px; overflow-y: auto; padding: 6px; }}
  .cmd-item {{
    width: 100%;
    text-align: left;
    border: 0;
    background: transparent;
    color: var(--ink);
    padding: 9px 11px;
    border-radius: var(--radius-sm);
    font: inherit;
    font-size: 13.5px;
    cursor: pointer;
    display: flex;
    justify-content: space-between;
  }}
  .cmd-item:hover {{ background: var(--surface-subtle); }}
  .report-footer {{ margin-top: 28px; padding-top: 16px; border-top: 1px solid var(--border); font-size: 12.5px; color: var(--ink-muted); }}
  @media (max-width: 920px) {{
    .shell {{ grid-template-columns: 1fr; }}
    .rail {{ position: static; height: auto; border-right: 0; border-bottom: 1px solid var(--border); }}
    .hero-grid, .split-2 {{ grid-template-columns: 1fr; }}
    .kpi-strip {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
    .content {{ padding: 20px 16px 48px; }}
  }}
  @media print {{
    .rail, .top-actions, .sim-banner, .cmd-overlay {{ display: none !important; }}
    .shell {{ display: block; }}
    .panel {{ display: block !important; page-break-inside: avoid; }}
    body {{ background: #ffffff; color: #000000; }}
  }}
</style>
</head>
<body>
<div class="shell">
  <aside class="rail" aria-label="Audit navigation">
    <div class="brand-lockup">
      <div class="brand-mark">GP</div>
      <div>
        <div class="brand-title">{e(brand_label)}</div>
        <div class="brand-ver mono">v{e(VERSION)} Command Center</div>
      </div>
    </div>

    <nav class="nav-group">
      <button type="button" id="n-overview" class="nav-btn active" onclick="showTab('overview')">
        <span>Overview</span><span class="count-chip tabular">{score}</span>
      </button>
      <button type="button" id="n-findings" class="nav-btn" onclick="showTab('findings')">
        <span>Fix Simulator</span><span class="count-chip tabular">{len(audit['findings'])}</span>
      </button>
      <button type="button" id="n-xray" class="nav-btn" onclick="showTab('xray')">
        <span>AI Bot X-Ray</span><span class="count-chip tabular">{len(profile.schema_types_found)}</span>
      </button>
      <button type="button" id="n-routes" class="nav-btn" onclick="showTab('routes')">
        <span>Crawl Routes</span><span class="count-chip tabular">{len(profile.routes)}</span>
      </button>
      <button type="button" id="n-workbench" class="nav-btn" onclick="showTab('workbench')">
        <span>Code Workbench</span><span class="count-chip tabular">{len(artifacts)}</span>
      </button>
      <button type="button" id="n-cro" class="nav-btn" onclick="showTab('cro')">
        <span>CRO &amp; Copy</span><span class="count-chip tabular">{cro['overall_cro_score']}</span>
      </button>
    </nav>

    <div class="rail-footer">
      <button type="button" class="btn" id="theme-btn" onclick="toggleTheme()">Switch to Dark Mode</button>
      <button type="button" class="btn" onclick="window.print()">Export PDF Report</button>
    </div>
  </aside>

  <main class="content">
    <header class="topbar">
      <div>
        <h1>{e(profile.name)}</h1>
        <div class="muted">{e(profile.framework)} &middot; <span class="mono">{e(profile.site_url)}</span></div>
      </div>
      <div class="top-actions">
        <button type="button" class="btn search-trigger" onclick="openCmd()">
          <span>Jump to rule or file...</span>
          <span class="kbd">⌘K</span>
        </button>
        <button type="button" class="btn btn-primary" onclick="showTab('workbench')">Get Deploy Pack</button>
      </div>
    </header>

    <div class="kpi-strip">
      <div class="kpi-box">
        <div class="kpi-label">GrowthReadiness</div>
        <div class="kpi-val tabular" id="kpi-score">{score}/100 ({e(grade)})</div>
      </div>
      <div class="kpi-box">
        <div class="kpi-label">Critical / High</div>
        <div class="kpi-val tabular">{sev_counts['critical'] + sev_counts['high']}</div>
      </div>
      <div class="kpi-box">
        <div class="kpi-label">Routes Discovered</div>
        <div class="kpi-val tabular">{len(profile.routes)}</div>
      </div>
      <div class="kpi-box">
        <div class="kpi-label">Avg Latency</div>
        <div class="kpi-val tabular">{profile.avg_latency_ms} ms</div>
      </div>
    </div>

    <section id="p-overview" class="panel active">
      <div class="hero-grid">
        <div class="card">
          <div class="score-summary">
            <div class="gauge-wrap">
              <svg viewBox="0 0 124 124" width="124" height="124" role="img" aria-label="Score {score} out of 100">
                <circle cx="62" cy="62" r="52" fill="none" stroke="var(--surface-subtle)" stroke-width="10"/>
                <circle id="gauge-arc" cx="62" cy="62" r="52" fill="none" stroke="{score_tone}" stroke-width="10"
                  stroke-linecap="round" stroke-dasharray="{circumference}" stroke-dashoffset="{dash_offset}"
                  transform="rotate(-90 62 62)"/>
              </svg>
              <div class="gauge-center">
                <span class="gauge-num tabular" id="gauge-score">{score}</span>
                <span class="gauge-grade" id="gauge-grade">Grade {e(grade)}</span>
              </div>
            </div>
            <div style="flex:1;min-width:200px;">
              <h2>Executive Summary</h2>
              <p class="muted" style="margin:0 0 10px;">{e(profile.description)}</p>
              <div class="mono" style="color:var(--accent);">Archetype: {e(profile.archetype)}</div>
            </div>
          </div>
          <div style="margin-top:20px;">{pillar_bars}</div>
        </div>

        <div class="card radar-center">
          <div>
            <h3 style="text-align:center;">6-Pillar Signal Balance</h3>
            {radar_svg}
          </div>
        </div>
      </div>

      <div class="card">
        <h2>Google Search &amp; AI Citation Preview</h2>
        <div class="split-2">
          <div class="serp-box">
            <div class="serp-url">{e(serp_url_display)}</div>
            <div class="serp-title">{e(profile.title_text or profile.tagline)}</div>
            <p class="serp-desc">{e((profile.meta_desc_text or profile.description)[:160])}</p>
          </div>
          <div class="serp-box">
            <div class="serp-url">AI Answer Citation Context ({'llms.txt Ready' if profile.has_llms_txt else 'Missing llms.txt'})</div>
            <div class="serp-title" style="color:var(--ink);font-size:15px;">{e(profile.name)}</div>
            <p class="serp-desc">{e(profile.description[:155])}</p>
            <div class="tag-list">{schema_pills}</div>
          </div>
        </div>
      </div>
    </section>

    <section id="p-findings" class="panel">
      <div class="card">
        <div class="sim-banner">
          <div>
            <strong>What-If Score Simulator</strong>
            <div class="muted">Check off fixes below to preview your projected score before editing code.</div>
          </div>
          <div class="mono tabular" style="font-size:14px;font-weight:700;color:var(--accent);" id="sim-readout">
            Projected: {score}/100 (Grade {e(grade)})
          </div>
        </div>
        {finding_cards}
      </div>
    </section>

    <section id="p-xray" class="panel">
      <div class="split-2">
        <div class="card">
          <h2>AI Bot Access Matrix</h2>
          <p class="muted">Crawl permissions detected from <span class="mono">/robots.txt</span> (Crawl-delay: {profile.crawl_delay_s}s).</p>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>Crawler</th><th>Status</th><th>Role</th></tr></thead>
              <tbody>{bot_rows}</tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <h2>SSR Text Seen by Non-JS AI Bots</h2>
          <p class="muted">Exact initial HTML text extracted without executing client JavaScript. Unmounted FAQ traps: <strong class="tabular">{profile.ssr_unmounted_faqs}</strong>.</p>
          <div class="ssr-box">{e(ssr_preview_text)}</div>
          <h3 style="margin-top:16px;">Detected Schema.org Entities</h3>
          <div class="tag-list">{schema_pills}</div>
        </div>
      </div>
      {f'<div class="card"><h2>Deep DOM &amp; Hydration Diagnostics</h2>{diag_alerts_html}</div>' if diag_alerts_html else ''}
    </section>

    <section id="p-routes" class="panel">
      <div class="card">
        <div class="code-head">
          <div>
            <h2 style="margin:0;">Multi-Page Crawl Telemetry</h2>
            <div class="muted">{len(profile.routes)} routes discovered, {len(profile.page_audits)} audited, {len(profile.broken_routes)} broken.</div>
          </div>
          <input type="search" id="route-filter" placeholder="Filter routes..." oninput="filterRoutes(this.value)"
            style="padding:7px 11px;border:0;border-radius:8px;background:var(--surface-subtle);color:var(--ink);font:inherit;font-size:13px;">
        </div>
        {routes_table_html}
      </div>
    </section>

    <section id="p-workbench" class="panel">
      <div class="card">
        <h2>Deploy-Ready Asset Workbench</h2>
        <p class="muted">Copy individual files or download directly into your repository root or <span class="mono">public/</span> folder.</p>
        <div class="wb-bar">{artifact_buttons}</div>
        <div class="code-head">
          <div>
            <strong id="wb-title">{e(artifacts[0][1])}</strong>
            <span class="tag-pill" id="wb-badge" style="margin-left:8px;">{e(artifacts[0][2])}</span>
          </div>
          <div style="display:flex;gap:8px;">
            <button type="button" class="btn" onclick="downloadCurrent()">Download File</button>
            <button type="button" class="btn btn-primary" id="wb-copy-btn" onclick="copyCurrent(this)">Copy Content</button>
          </div>
        </div>
        <pre class="code-view" id="wb-code">{e(artifacts[0][3])}</pre>
      </div>
    </section>

    <section id="p-cro" class="panel">
      <div class="card">
        <h2>CRO &amp; Zero-Slop Copy Analysis ({cro['overall_cro_score']}/100)</h2>
        <div class="cro-metrics">
          <div><div class="kpi-label">Clarity</div><div class="kpi-val tabular">{cro['clarity_score']}/100</div></div>
          <div><div class="kpi-label">CTA Strength</div><div class="kpi-val tabular">{cro['cta_score']}/100</div></div>
          <div><div class="kpi-label">Proof Density</div><div class="kpi-val tabular">{cro['proof_score']}/100</div></div>
          <div><div class="kpi-label">Anti-Slop</div><div class="kpi-val tabular">{cro['anti_slop_score']}/100</div></div>
        </div>
        <h3>Archetype-Matched Hero Rewrites ({e(profile.archetype)})</h3>
        <div class="rewrite-card">
          <div class="rewrite-label">PAS (Problem, Agitate, Solve)</div>
          <div>{e(rewrites['pas_framework'])}</div>
        </div>
        <div class="rewrite-card">
          <div class="rewrite-label">JTBD (Jobs To Be Done)</div>
          <div>{e(rewrites['jtbd_framework'])}</div>
        </div>
        <div class="rewrite-card">
          <div class="rewrite-label">Direct Metric Hero</div>
          <div>{e(rewrites['direct_metric_hero'])}</div>
        </div>
      </div>
    </section>

    <footer class="report-footer">{e(footer_note)}</footer>
  </main>
</div>

<div class="cmd-overlay" id="cmd-overlay" onclick="if(event.target===this)closeCmd()">
  <div class="cmd-dialog" role="dialog" aria-label="Quick navigation">
    <input type="search" id="cmd-input" class="cmd-input" placeholder="Search tabs, rules, or artifacts..." oninput="renderCmdList(this.value)">
    <div class="cmd-list" id="cmd-list"></div>
  </div>
</div>

<script>
  const BASE_SCORE = {score};
  const CIRC = {circumference};
  const BLOBS = JSON.parse({safe_blobs_json});
  let currentArt = "llms";

  const CMD_ITEMS = [
    {{ label: "Overview & 6-Pillar Radar", meta: "Tab", run: () => showTab("overview") }},
    {{ label: "What-If Fix Simulator", meta: "Tab", run: () => showTab("findings") }},
    {{ label: "AI Bot X-Ray & SSR View", meta: "Tab", run: () => showTab("xray") }},
    {{ label: "Multi-Page Crawl Routes", meta: "Tab", run: () => showTab("routes") }},
    {{ label: "CRO & Hero Rewrites", meta: "Tab", run: () => showTab("cro") }},
    ...Object.keys(BLOBS).map(k => ({{
      label: "Artifact: " + BLOBS[k].filename,
      meta: BLOBS[k].badge,
      run: () => {{ showTab("workbench"); selectArtifact(k); }}
    }}))
  ];

  function showTab(id) {{
    ["overview", "findings", "xray", "routes", "workbench", "cro"].forEach(t => {{
      const p = document.getElementById("p-" + t);
      const n = document.getElementById("n-" + t);
      if (p) p.classList.toggle("active", t === id);
      if (n) n.classList.toggle("active", t === id);
    }});
  }}

  function gradeFor(s) {{
    if (s >= 95) return "A+";
    if (s >= 88) return "A";
    if (s >= 78) return "B";
    if (s >= 65) return "C";
    if (s >= 50) return "D";
    return "F";
  }}

  function recalcSimulation() {{
    let gained = 0;
    document.querySelectorAll(".sim-toggle").forEach(cb => {{
      const row = cb.closest(".finding-row");
      if (cb.checked) {{
        gained += Number(cb.dataset.pts || 0);
        if (row) row.classList.add("simulated");
      }} else if (row) {{
        row.classList.remove("simulated");
      }}
    }});
    const proj = Math.min(100, BASE_SCORE + gained);
    const g = gradeFor(proj);
    const el = document.getElementById("sim-readout");
    if (el) el.textContent = gained > 0
      ? "Projected: " + proj + "/100 (Grade " + g + ", +" + gained + " pts)"
      : "Projected: " + proj + "/100 (Grade " + g + ")";
    const kpi = document.getElementById("kpi-score");
    if (kpi) kpi.textContent = proj + "/100 (" + g + ")";
    const gs = document.getElementById("gauge-score");
    const gg = document.getElementById("gauge-grade");
    const arc = document.getElementById("gauge-arc");
    if (gs) gs.textContent = String(proj);
    if (gg) gg.textContent = "Grade " + g;
    if (arc) arc.setAttribute("stroke-dashoffset", (CIRC * (1 - proj / 100)).toFixed(2));
  }}

  function selectArtifact(key) {{
    if (!BLOBS[key]) return;
    currentArt = key;
    document.querySelectorAll(".wb-tab").forEach(b => b.classList.toggle("active", b.dataset.art === key));
    document.getElementById("wb-title").textContent = BLOBS[key].filename;
    document.getElementById("wb-badge").textContent = BLOBS[key].badge;
    document.getElementById("wb-code").textContent = BLOBS[key].content;
  }}

  async function copyCurrent(btn) {{
    const text = (BLOBS[currentArt] && BLOBS[currentArt].content) || "";
    const orig = btn.textContent;
    const done = () => {{ btn.textContent = "Copied"; setTimeout(() => btn.textContent = orig, 1500); }};
    try {{
      if (navigator.clipboard && window.isSecureContext) {{
        await navigator.clipboard.writeText(text);
        done();
        return;
      }}
    }} catch {{}}
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    document.body.removeChild(ta);
    done();
  }}

  function downloadCurrent() {{
    const item = BLOBS[currentArt];
    if (!item) return;
    const blob = new Blob([item.content], {{ type: "text/plain;charset=utf-8" }});
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = item.filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  }}

  function filterRoutes(q) {{
    const needle = q.trim().toLowerCase();
    document.querySelectorAll("#routes-table tbody tr").forEach(tr => {{
      tr.style.display = tr.textContent.toLowerCase().includes(needle) ? "" : "none";
    }});
  }}

  function toggleTheme() {{
    const cur = document.documentElement.getAttribute("data-theme") || "light";
    const next = cur === "light" ? "dark" : "light";
    document.documentElement.setAttribute("data-theme", next);
    const btn = document.getElementById("theme-btn");
    if (btn) btn.textContent = next === "dark" ? "Switch to Light Mode" : "Switch to Dark Mode";
    try {{ localStorage.setItem("gp-theme", next); }} catch {{}}
  }}

  function openCmd() {{
    document.getElementById("cmd-overlay").classList.add("open");
    const inp = document.getElementById("cmd-input");
    inp.value = "";
    renderCmdList("");
    setTimeout(() => inp.focus(), 20);
  }}

  function closeCmd() {{
    document.getElementById("cmd-overlay").classList.remove("open");
  }}

  function renderCmdList(q) {{
    const needle = q.trim().toLowerCase();
    const list = document.getElementById("cmd-list");
    list.innerHTML = "";
    CMD_ITEMS.filter(i => i.label.toLowerCase().includes(needle) || i.meta.toLowerCase().includes(needle)).forEach(item => {{
      const b = document.createElement("button");
      b.type = "button";
      b.className = "cmd-item";
      b.innerHTML = "<span>" + item.label + "</span><span class='muted'>" + item.meta + "</span>";
      b.onclick = () => {{ item.run(); closeCmd(); }};
      list.appendChild(b);
    }});
  }}

  document.addEventListener("keydown", e => {{
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {{
      e.preventDefault();
      openCmd();
    }} else if (e.key === "Escape") {{
      closeCmd();
    }}
  }});

  try {{
    const saved = localStorage.getItem("gp-theme");
    if (saved === "dark") {{
      document.documentElement.setAttribute("data-theme", "dark");
      const btn = document.getElementById("theme-btn");
      if (btn) btn.textContent = "Switch to Light Mode";
    }}
  }} catch {{}}
</script>
</body>
</html>
"""


def render_markdown_report(
    audit: dict[str, Any],
    fixed_files: list[str],
) -> str:
    """Render a clean executive Markdown audit report suitable for Notion, Slack, or GitHub PRs."""
    sev = audit["severity_counts"]
    prof = audit["profile"]
    cro = audit["cro_analysis"]
    rewrites = cro["rewrites"]

    pillar_rows = "\n".join(
        f"| {p['name']} | {p['score']} / {p['max_score']} | {p['pct']}% |"
        for p in audit["pillars"]
    )
    findings_rows = "\n".join(
        f"| `{f['rule_id']}` | **{f['severity'].upper()}** | +{f['points_lost']} pts | {f['title']} | {f['remediation']} |"
        for f in audit["findings"]
    ) or "| All Pass | PASS | 0 pts | No open findings | Ready for production launch |"

    sub_diag = prof.get("subpage_issues") or []
    diag_lines = "\n".join(f"- {d}" for d in sub_diag) if sub_diag else "- No cross-page or DOM visibility defects flagged."
    page_audits = prof.get("page_audits") or []
    crawl_section = ""
    if page_audits:
        crawl_rows = "\n".join(
            f"| `{pa['route']}` | {pa['title'][:48]} | {pa['meta_desc_len']}c | {'Yes' if pa['has_canonical'] else 'No'} | {'; '.join(pa['issues']) if pa['issues'] else 'Clean'} |"
            for pa in page_audits
        )
        crawl_section = f"""
## Multi-Page Crawl Scorecard ({len(prof.get('routes') or [])} Routes Discovered)

| Route | Title | Meta Desc | Canonical | Diagnostics |
| :--- | :--- | :--- | :--- | :--- |
{crawl_rows}
"""

    fixed_line = f"\n**Auto-Fixed Files Generated**: {', '.join(f'`{x}`' for x in fixed_files)}\n" if fixed_files else ""

    return f"""# GrowthPilot Audit Report — {prof['name']}

- **Target**: `{audit['target']}`
- **Platform / Stack**: `{prof['framework']}` (`{prof.get('archetype', 'devtools')}`)
- **Canonical Site**: `{prof['site_url']}`
- **Overall Score**: **{audit['score']}/100 (Grade {audit['grade']})** — Critical: {sev['critical']}, High: {sev['high']}, Medium: {sev['medium']}, Low: {sev['low']}
{fixed_line}
## 6-Pillar Breakdown

| Pillar | Score | Coverage |
| :--- | :--- | :--- |
{pillar_rows}

## Prioritized Action Plan (Sorted by Score Impact)

| Rule | Severity | Potential Gain | Finding | Recommended Fix |
| :--- | :--- | :--- | :--- | :--- |
{findings_rows}

## Deep DOM & Multi-Page Diagnostics

{diag_lines}
{crawl_section}
## High-Converting Hero Copy Upgrades (CRO Score: {cro['overall_cro_score']}/100)

- **PAS Framework**: {rewrites['pas_framework']}
- **JTBD Framework**: {rewrites['jtbd_framework']}
- **Direct Metric Hero**: {rewrites['direct_metric_hero']}
"""


def format_terminal_report(
    audit: dict[str, Any],
    html_path: Path,
    launch_path: Path,
    pseo_path: Path,
    json_path: Path,
    fixed_files: list[str],
    md_path: Path | None = None,
) -> str:
    sev = audit["severity_counts"]
    prof = audit["profile"]
    cro = audit["cro_analysis"]
    lines = [
        f"GrowthPilot v{VERSION} — Autonomous SEO, GEO/AEO, CRO & Launch Report",
        f"Target: {audit['target']} | Stack: {prof['framework']} | Archetype: {prof.get('archetype', 'devtools')} | Site: {prof['site_url']}",
        f"Score:  {audit['score']}/100 (Grade {audit['grade']})  "
        f"[critical={sev['critical']} high={sev['high']} medium={sev['medium']} low={sev['low']}]",
        "Pillars:",
    ]
    for p in audit["pillars"]:
        lines.append(f"  - {p['name']:<22} {p['score']:>2}/{p['max_score']:<2} ({p['pct']}%)")
    if fixed_files:
        lines.append(f"Auto-Fixed ({len(fixed_files)} files generated): {', '.join(fixed_files)}")
    if audit["findings"]:
        lines.append("Priority Action Plan (sorted by highest score impact):")
        for f in audit["findings"][:8]:
            lines.append(f"  [{f['severity'].upper():<8}] {f['rule_id']} (+{f['points_lost']:>2} pts) — {f['title']}")
    else:
        lines.append("Priority Action Plan: All 18 deterministic checks passed! Zero regressions detected.")
    sub_issues = prof.get("subpage_issues") or []
    dup_kws = prof.get("duplicate_keywords") or []
    page_audits = prof.get("page_audits") or []
    schemas_found = prof.get("schema_types_found") or []
    if sub_issues or dup_kws or prof.get("images_missing_alt", 0) > 0 or page_audits or schemas_found:
        lines.append(
            f"Deep Multi-Page & DOM Diagnostics ({len(prof.get('routes') or [])} routes discovered, {len(page_audits)} crawled):"
        )
        if schemas_found:
            lines.append(f"  - JSON-LD Schema entities detected: {', '.join(schemas_found)}")
        if prof.get("images_missing_alt", 0) > 0:
            lines.append(f"  - Images missing descriptive alt text: {prof['images_missing_alt']}")
        if dup_kws:
            lines.append(f"  - Duplicate meta keywords detected: {', '.join(dup_kws)}")
        for si in sub_issues[:8]:
            lines.append(f"  - {si}")
    lines.extend(
        [
            f"CRO Copy Rewrite Preview (Copy Score {cro['overall_cro_score']}/100):",
            f"  Metric Hero: {cro['rewrites']['direct_metric_hero']}",
            "Outputs:",
            f"  Command Center HTML: {html_path}",
            f"  Markdown Audit:      {md_path or html_path.with_name('AUDIT_REPORT.md')}",
            f"  Launch Playbook:     {launch_path}",
            f"  Programmatic SEO:    {pseo_path}",
            f"  JSON Summary:        {json_path}",
        ]
    )
    return "\n".join(lines)


# ============================================================================
# Built-in Model Context Protocol (MCP) Server (JSON-RPC 2.0 over stdio)
# ============================================================================

MCP_TOOLS_SCHEMA: list[dict[str, Any]] = [
    {
        "name": "audit_project",
        "description": "Audit a local project directory or live URL across 18 Technical SEO, GEO/AEO (llms.txt), Schema.org, OpenGraph, CRO, and Launch rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "Directory path or https:// URL to audit (default: '.')"},
                "site_url": {"type": "string", "description": "Optional canonical site URL override"},
            },
        },
    },
    {
        "name": "analyze_copy_cro",
        "description": "Score headline or landing page copy for Conversion Rate Optimization (CRO), CTA clarity, proof density, and AI-slop buzzwords, returning 3 framework rewrites.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Headline, hero copy, or landing page text to evaluate"},
                "product_name": {"type": "string", "description": "Product name for rewrite templates"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "generate_geo_seo_pack",
        "description": "Generate production-ready llms.txt, llms-full.txt, robots.txt, sitemap.xml, and Schema.org JSON-LD for a directory or URL.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "Directory path or URL"},
                "site_url": {"type": "string", "description": "Canonical base URL (e.g. https://example.com)"},
            },
        },
    },
    {
        "name": "generate_launch_kit",
        "description": "Generate a customized Zero-to-One Multi-Channel Launch Playbook (Show HN, Product Hunt, Reddit, X thread, LinkedIn, 5-part email sequence, 30-60-90 day plan).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "Directory path or URL"},
                "site_url": {"type": "string", "description": "Canonical base URL"},
            },
        },
    },
    {
        "name": "generate_programmatic_seo",
        "description": "Generate high-intent Programmatic SEO keyword clusters, competitor comparison page blueprints, and AI citability tables.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "Directory path or URL"},
                "site_url": {"type": "string", "description": "Canonical base URL"},
            },
        },
    },
    {
        "name": "apply_marketing_fixes",
        "description": "Non-destructively generate and write missing llms.txt, llms-full.txt, robots.txt, sitemap.xml, Schema.org JSON-LD, LAUNCH_PLAYBOOK.md, and PROGRAMMATIC_SEO.md into a project directory.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "Local project directory to fix"},
                "site_url": {"type": "string", "description": "Canonical base URL"},
            },
            "required": ["target"],
        },
    },
]


def _resolve_profile_for_mcp(args_obj: dict[str, Any]) -> ProjectProfile:
    target_str = str(args_obj.get("target") or ".")
    site_url = str(args_obj["site_url"]) if isinstance(args_obj.get("site_url"), str) else None
    if target_str == "--demo":
        return build_demo_profile()
    if target_str.startswith(("http://", "https://")):
        return scan_live_url(target_str, site_url_override=site_url)
    p = Path(target_str)
    if not p.exists() or (p.is_dir() and _is_unsafe_broad_root(p)):
        return build_demo_profile()
    return scan_directory(p if p.is_dir() else p.parent, site_url_override=site_url)


def handle_mcp_request(req: dict[str, Any]) -> dict[str, Any] | None:
    method = req.get("method")
    req_id = req.get("id")
    raw_params = req.get("params")
    params: dict[str, Any] = raw_params if isinstance(raw_params, dict) else {}

    if method == "notifications/initialized" or req_id is None:
        return None
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "growthpilot-mcp", "version": VERSION},
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": MCP_TOOLS_SCHEMA}}
    if method == "tools/call":
        t_name = str(params.get("name") or "")
        raw_args = params.get("arguments")
        t_args: dict[str, Any] = raw_args if isinstance(raw_args, dict) else {}
        try:
            if t_name == "analyze_copy_cro":
                res_obj = analyze_copy_cro(
                    str(t_args.get("text") or ""),
                    str(t_args.get("product_name") or "Your Product"),
                )
                payload_text = json.dumps(res_obj, indent=2)
            elif t_name == "audit_project":
                prof = _resolve_profile_for_mcp(t_args)
                payload_text = json.dumps(evaluate_profile(prof), indent=2)
            elif t_name == "generate_geo_seo_pack":
                prof = _resolve_profile_for_mcp(t_args)
                payload_text = json.dumps(generate_geo_seo_pack(prof), indent=2)
            elif t_name == "generate_launch_kit":
                prof = _resolve_profile_for_mcp(t_args)
                payload_text = generate_launch_kit(prof)
            elif t_name == "generate_programmatic_seo":
                prof = _resolve_profile_for_mcp(t_args)
                payload_text = generate_programmatic_seo(prof)
            elif t_name == "apply_marketing_fixes":
                t_path = Path(str(t_args.get("target") or "."))
                if not t_path.is_dir() or _is_unsafe_broad_root(t_path):
                    raise ValueError(f"Unsafe or non-existent target directory: {t_path}")
                site_url = str(t_args["site_url"]) if isinstance(t_args.get("site_url"), str) else None
                prof = scan_directory(t_path, site_url_override=site_url)
                written = apply_marketing_fixes(t_path, prof)
                after = evaluate_profile(scan_directory(t_path, site_url_override=site_url))
                payload_text = json.dumps({"written_files": written, "updated_score": after["score"], "grade": after["grade"]}, indent=2)
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Unknown tool: {t_name}"},
                }
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"content": [{"type": "text", "text": payload_text}], "isError": False},
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"content": [{"type": "text", "text": f"Error: {exc}"}], "isError": True},
            }

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def run_mcp_stdio_server() -> int:
    """Run JSON-RPC 2.0 MCP server over stdin/stdout (supports line-delimited & Content-Length framing)."""
    while True:
        line = sys.stdin.buffer.readline()
        if not line:
            break
        stripped = line.strip()
        if not stripped:
            continue
        use_headers = False
        if stripped.lower().startswith(b"content-length:"):
            use_headers = True
            length = int(stripped.split(b":", 1)[1].strip())
            while True:
                hdr = sys.stdin.buffer.readline()
                if not hdr or hdr.strip() == b"":
                    break
            raw_body = sys.stdin.buffer.read(length)
        else:
            raw_body = stripped

        try:
            req = json.loads(raw_body.decode("utf-8", errors="ignore"))
        except json.JSONDecodeError:
            continue
        if not isinstance(req, dict):
            continue
        resp = handle_mcp_request(req)
        if resp is not None:
            encoded = json.dumps(resp).encode("utf-8")
            if use_headers:
                sys.stdout.buffer.write(f"Content-Length: {len(encoded)}\r\n\r\n".encode("ascii") + encoded)
            else:
                sys.stdout.buffer.write(encoded + b"\n")
            sys.stdout.buffer.flush()
    return 0


def _render_live_studio_shell() -> str:
    """Render the zero-dependency Live Studio web UI served by `growthpilot --serve`."""
    return f"""<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GrowthPilot Live Studio (v{VERSION})</title>
<style>
  :root {{
    --bg: #f7f8f6;
    --surface: #ffffff;
    --surface-subtle: #eff3f0;
    --ink: #102019;
    --ink-muted: #4b5f56;
    --border: #d9e2dc;
    --accent: #0b7a53;
    --accent-soft: #e3f4ec;
    --danger: #b91c1c;
    --danger-soft: #fee2e2;
    --font-sans: "Plus Jakarta Sans", "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    --font-mono: "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: var(--font-sans);
    background: var(--bg);
    color: var(--ink);
    min-height: 100vh;
    display: flex;
    flex-direction: column;
  }}
  header {{
    background: var(--surface);
    border-bottom: 1px solid var(--border);
    padding: 14px 24px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    flex-wrap: wrap;
  }}
  .brand {{ display: flex; align-items: center; gap: 10px; font-weight: 700; font-size: 15px; }}
  .mark {{
    width: 28px; height: 28px; border-radius: 7px; background: var(--accent); color: #fff;
    display: grid; place-items: center; font-size: 12px; font-weight: 800;
  }}
  .scan-bar {{
    flex: 1;
    min-width: 280px;
    max-width: 720px;
    display: flex;
    gap: 8px;
  }}
  .scan-input {{
    flex: 1;
    padding: 9px 13px;
    border: 1px solid var(--border);
    border-radius: 9px;
    background: var(--surface-subtle);
    color: var(--ink);
    font: inherit;
    font-size: 14px;
  }}
  .scan-btn {{
    padding: 9px 16px;
    border: 1px solid var(--accent);
    border-radius: 9px;
    background: var(--accent);
    color: #fff;
    font: inherit;
    font-size: 14px;
    font-weight: 600;
    cursor: pointer;
    white-space: nowrap;
  }}
  .scan-btn:disabled {{ opacity: 0.6; cursor: wait; }}
  .scan-btn-sec {{
    padding: 9px 13px;
    border: 1px solid var(--border);
    border-radius: 9px;
    background: var(--surface);
    color: var(--ink);
    font: inherit;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
  }}
  .status-bar {{
    padding: 8px 24px;
    font-size: 13px;
    color: var(--ink-muted);
    background: var(--surface-subtle);
    border-bottom: 1px solid var(--border);
    display: flex;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 10px;
  }}
  .status-bar.error {{ background: var(--danger-soft); color: var(--danger); }}
  .stage {{ flex: 1; display: flex; flex-direction: column; }}
  .empty {{
    max-width: 680px;
    margin: 64px auto;
    padding: 0 20px;
    text-align: center;
  }}
  .empty h1 {{ font-size: 32px; letter-spacing: -0.03em; margin: 0 0 10px; }}
  .empty p {{ color: var(--ink-muted); margin: 0 0 22px; }}
  .chips {{ display: flex; gap: 8px; justify-content: center; flex-wrap: wrap; }}
  iframe {{ width: 100%; flex: 1; border: 0; min-height: calc(100vh - 110px); display: none; }}
</style>
</head>
<body>
<header>
  <div class="brand"><span class="mark">GP</span><span>GrowthPilot Live Studio</span></div>
  <form class="scan-bar" id="scan-form">
    <input class="scan-input" id="target-input" type="text" placeholder="Paste https://yoursite.com, local repo path, or --demo" value="--demo" required>
    <button class="scan-btn" id="scan-btn" type="submit">Run X-Ray Audit</button>
    <button class="scan-btn-sec" type="button" onclick="runTarget('--demo')">Demo</button>
  </form>
  <div style="font-family:var(--font-mono);font-size:12px;color:var(--ink-muted);">REST /api/audit &middot; MCP /mcp</div>
</header>
<div class="status-bar" id="status-bar">
  <span id="status-text">Ready. SSRF protection and per-IP rate limiting active.</span>
  <span style="font-family:var(--font-mono);">v{VERSION}</span>
</div>
<main class="stage">
  <section class="empty" id="empty-state">
    <h1>Live SEO, GEO &amp; AI-Bot X-Ray</h1>
    <p>Audit any public URL or local codebase across 18 deterministic rules, inspect what GPTBot and ClaudeBot see in SSR HTML, simulate score fixes, and export all deployable files.</p>
    <div class="chips">
      <button class="scan-btn-sec" type="button" onclick="runTarget('--demo')">Try PulseForge SaaS Demo</button>
      <button class="scan-btn-sec" type="button" onclick="runTarget('https://codesphere-u.github.io/growthpilot/')">Scan GrowthPilot Docs</button>
    </div>
  </section>
  <iframe id="report-frame" title="GrowthPilot Audit Command Center"></iframe>
</main>
<script>
  const form = document.getElementById("scan-form");
  const inp = document.getElementById("target-input");
  const btn = document.getElementById("scan-btn");
  const statusBar = document.getElementById("status-bar");
  const statusText = document.getElementById("status-text");
  const emptyState = document.getElementById("empty-state");
  const frame = document.getElementById("report-frame");

  async function runTarget(target) {{
    inp.value = target;
    btn.disabled = true;
    btn.textContent = "Scanning...";
    statusBar.classList.remove("error");
    statusText.textContent = "Auditing " + target + "...";
    try {{
      const res = await fetch("/api/audit", {{
        method: "POST",
        headers: {{ "Content-Type": "application/json" }},
        body: JSON.stringify({{ target, include_html: true }})
      }});
      const data = await res.json();
      if (!res.ok) {{
        throw new Error(data.error || ("HTTP " + res.status));
      }}
      emptyState.style.display = "none";
      frame.style.display = "block";
      frame.srcdoc = data.html_report || "";
      statusText.textContent = "Completed " + data.target + " — Score " + data.score + "/100 (Grade " + data.grade + ")" + (data.cached ? " [cached]" : "");
    }} catch (err) {{
      statusBar.classList.add("error");
      statusText.textContent = "Audit error: " + (err && err.message ? err.message : String(err));
    }} finally {{
      btn.disabled = false;
      btn.textContent = "Run X-Ray Audit";
    }}
  }}

  form.addEventListener("submit", e => {{
    e.preventDefault();
    const val = inp.value.trim();
    if (val) runTarget(val);
  }});
</script>
</body>
</html>
"""


class _LiveStudioState:
    """Thread-safe TTL audit cache and sliding-window per-IP rate limiter for --serve mode."""

    def __init__(self, *, allow_private_net: bool = False, cache_ttl_s: int = 300, max_rpm: int = 30) -> None:
        self.allow_private_net = allow_private_net
        self.cache_ttl_s = cache_ttl_s
        self.max_rpm = max_rpm
        self.started_at = time.monotonic()
        self._lock = threading.Lock()
        self._cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self._requests_by_ip: dict[str, list[float]] = {}

    def check_rate_limit(self, client_ip: str) -> bool:
        now = time.monotonic()
        cutoff = now - 60.0
        with self._lock:
            hits = [ts for ts in self._requests_by_ip.get(client_ip, []) if ts >= cutoff]
            if len(hits) >= self.max_rpm:
                self._requests_by_ip[client_ip] = hits
                return False
            hits.append(now)
            self._requests_by_ip[client_ip] = hits
            return True

    def get_cached(self, key: str) -> dict[str, Any] | None:
        now = time.monotonic()
        with self._lock:
            entry = self._cache.get(key)
            if entry is None:
                return None
            expires_at, payload = entry
            if now >= expires_at:
                self._cache.pop(key, None)
                return None
            return dict(payload)

    def put_cached(self, key: str, payload: dict[str, Any]) -> None:
        now = time.monotonic()
        with self._lock:
            if len(self._cache) >= 128:
                oldest_key = min(self._cache, key=lambda k: self._cache[k][0])
                self._cache.pop(oldest_key, None)
            self._cache[key] = (now + self.cache_ttl_s, dict(payload))

    def cache_size(self) -> int:
        with self._lock:
            return len(self._cache)


def _create_live_server(
    host: str,
    port: int,
    *,
    allow_private_net: bool = False,
) -> ThreadingHTTPServer:
    """Create a ThreadingHTTPServer serving the Live Studio UI, REST API, and Streamable HTTP MCP."""
    state = _LiveStudioState(allow_private_net=allow_private_net)
    studio_html = _render_live_studio_shell().encode("utf-8")
    website_dir = Path(__file__).resolve().parents[3] / "website"
    mime_map = {
        ".html": "text/html; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".js": "application/javascript; charset=utf-8",
        ".svg": "image/svg+xml",
        ".json": "application/json; charset=utf-8",
        ".webmanifest": "application/manifest+json; charset=utf-8",
        ".txt": "text/plain; charset=utf-8",
        ".xml": "application/xml; charset=utf-8",
    }

    class _GrowthPilotHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, status: int, payload: dict[str, Any], extra_headers: dict[str, str] | None = None) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
            if extra_headers:
                for hk, hv in extra_headers.items():
                    self.send_header(hk, hv)
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self) -> None:  # noqa: N802
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.end_headers()

        def _read_json_body(self) -> dict[str, Any]:
            raw_len = self.headers.get("Content-Length", "0")
            try:
                length = int(raw_len)
            except ValueError as err:
                raise ValueError("Invalid Content-Length header") from err
            if length < 0 or length > 256_000:
                raise ValueError("Request body exceeds 256 KB limit")
            raw = self.rfile.read(length) if length > 0 else b"{}"
            parsed = json.loads(raw.decode("utf-8", errors="ignore") or "{}")
            if not isinstance(parsed, dict):
                raise ValueError("Expected JSON object payload")
            return parsed

        def do_GET(self) -> None:  # noqa: N802
            path = urllib.parse.urlparse(self.path).path
            if path == "/api/health":
                self._send_json(
                    200,
                    {
                        "status": "ok",
                        "tool": "growthpilot",
                        "version": VERSION,
                        "uptime_s": round(time.monotonic() - state.started_at, 1),
                        "cache_entries": state.cache_size(),
                    },
                )
                return
            if path == "/studio-shell":
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(studio_html)))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(studio_html)
                return
            if website_dir.is_dir():
                rel = "index.html" if path in {"/", "/index.html"} else path.lstrip("/")
                cand = (website_dir / rel).resolve()
                if str(cand).startswith(str(website_dir.resolve())) and cand.is_file():
                    data = cand.read_bytes()
                    ctype = mime_map.get(cand.suffix.lower(), "application/octet-stream")
                    self.send_response(200)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.end_headers()
                    self.wfile.write(data)
                    return
            if path in {"/", "/index.html"}:
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(studio_html)))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(studio_html)
                return
            self._send_json(404, {"error": f"Not found: {path}"})

        def do_POST(self) -> None:  # noqa: N802
            client_ip = str(self.client_address[0]) if self.client_address else "unknown"
            if not state.check_rate_limit(client_ip):
                self._send_json(
                    429,
                    {"error": "Rate limit exceeded (max 30 requests per minute per IP)"},
                    extra_headers={"Retry-After": "60"},
                )
                return

            path = urllib.parse.urlparse(self.path).path
            try:
                body = self._read_json_body()
            except (ValueError, json.JSONDecodeError) as exc:
                self._send_json(400, {"error": str(exc)})
                return

            if path == "/api/analyze-copy":
                res = analyze_copy_cro(
                    str(body.get("text") or ""),
                    str(body.get("product_name") or "Your Product"),
                    archetype=str(body.get("archetype") or "devtools"),
                )
                self._send_json(200, res)
                return

            if path == "/mcp":
                mcp_resp = handle_mcp_request(body)
                if mcp_resp is None:
                    self.send_response(204)
                    self.end_headers()
                else:
                    self._send_json(200, mcp_resp)
                return

            if path == "/api/audit":
                target_str = str(body.get("target") or "--demo").strip()
                site_url = str(body["site_url"]).strip() if isinstance(body.get("site_url"), str) and body["site_url"].strip() else None
                max_pages = max(1, min(50, int(body.get("max_pages") or 10)))
                include_html = bool(body.get("include_html", False))
                cache_key = f"{target_str}|{site_url or ''}|{max_pages}|{include_html}"

                cached = state.get_cached(cache_key)
                if cached is not None:
                    cached["cached"] = True
                    self._send_json(200, cached)
                    return

                try:
                    if target_str == "--demo":
                        prof = build_demo_profile()
                    elif target_str.startswith(("http://", "https://")):
                        prof = scan_live_url(
                            target_str,
                            site_url_override=site_url,
                            max_pages=max_pages,
                            allow_private_net=state.allow_private_net,
                        )
                    else:
                        t_path = Path(target_str)
                        if not t_path.exists() or (t_path.is_dir() and _is_unsafe_broad_root(t_path)):
                            raise ValueError(f"Unsafe or missing target path: {target_str}")
                        prof = scan_directory(t_path if t_path.is_dir() else t_path.parent, site_url_override=site_url)

                    audit = evaluate_profile(prof)
                    geo_pack = generate_geo_seo_pack(prof)
                    payload: dict[str, Any] = dict(audit)
                    payload["geo_pack"] = geo_pack
                    payload["source"] = "local-python-engine"
                    if bool(body.get("include_csv", False)):
                        payload["csv_report"] = render_csv_report(audit)
                    if include_html:
                        launch_md = generate_launch_kit(prof)
                        pseo_md = generate_programmatic_seo(prof)
                        payload["html_report"] = render_html_dashboard(audit, prof, geo_pack, launch_md, pseo_md)
                    state.put_cached(cache_key, payload)
                    payload["cached"] = False
                    self._send_json(200, payload)
                except ValueError as val_err:
                    self._send_json(400, {"error": str(val_err)})
                except Exception as exc:
                    self._send_json(500, {"error": f"Audit failed: {exc}"})
                return

            self._send_json(404, {"error": f"Not found: {path}"})

    return ThreadingHTTPServer((host, port), _GrowthPilotHandler)


def run_http_server(host: str = "127.0.0.1", port: int = 8787, *, allow_private_net: bool = False) -> int:
    """Start the zero-dependency GrowthPilot Live Studio, REST API, and Streamable HTTP MCP server."""
    server = _create_live_server(host, port, allow_private_net=allow_private_net)
    print(f"GrowthPilot v{VERSION} Live Studio & Streamable MCP Server listening on http://{host}:{port}")
    print(f"  Live Studio UI:      http://{host}:{port}/")
    print(f"  REST Audit API:      POST http://{host}:{port}/api/audit")
    print(f"  Streamable HTTP MCP: POST http://{host}:{port}/mcp")
    print(f"  Health Probe:        GET  http://{host}:{port}/api/health")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="growthpilot",
        description="Autonomous Zero-to-One Marketing, Technical SEO, GEO/AEO (llms.txt), CRO & Launch Engine.",
    )
    p.add_argument(
        "target",
        nargs="?",
        default=None,
        help="Path to project directory, live https:// URL, or 'mcp' to start MCP server",
    )
    p.add_argument("--demo", action="store_true", help="Run instant zero-config preview on built-in sample project")
    p.add_argument(
        "--fix",
        action="store_true",
        help="Auto-generate and write missing llms.txt, llms-full.txt, robots.txt, sitemap.xml, JSON-LD & Launch Playbooks",
    )
    p.add_argument("--site-url", type=str, default=None, help="Canonical site URL (e.g. https://yourproduct.com)")
    p.add_argument("--analyze-copy", type=str, default=None, help="Score and rewrite a headline or landing page copy string")
    p.add_argument("--mcp", action="store_true", help="Start the Model Context Protocol (MCP) stdio server")
    p.add_argument("--serve", action="store_true", help="Start the Live Studio web UI, REST API & Streamable HTTP MCP server")
    p.add_argument("--host", type=str, default="127.0.0.1", help="Bind host for --serve mode (default: 127.0.0.1)")
    p.add_argument("--port", type=int, default=8787, help="Bind port for --serve mode (default: 8787)")
    p.add_argument("--max-pages", type=int, default=15, help="Maximum internal subpages to crawl on live URLs (default: 15, max: 200)")
    p.add_argument("--concurrency", type=int, default=6, help="Concurrent HTTP workers for live subpage crawling (default: 6)")
    p.add_argument("--config", type=Path, default=None, help="Optional path to enterprise growthpilot.config.json")
    p.add_argument("--allow-private-net", action="store_true", help="Allow scanning localhost or RFC1918 private IPs (disables SSRF guard)")
    p.add_argument("--output-dir", type=Path, default=Path("growthpilot-out"), help="Output directory (default: ./growthpilot-out)")
    p.add_argument("--sarif", type=Path, default=None, help="Write SARIF 2.1.0 report to the given file path")
    p.add_argument("--csv", type=Path, default=None, help="Write RFC 4180 CSV findings report to the given file path")
    p.add_argument("--json", action="store_true", help="Print full JSON audit & generated pack summary to stdout")
    p.add_argument("--min-score", type=int, default=None, help="Fail with exit code 1 if score is below threshold (0-100)")
    p.add_argument(
        "--fail-on",
        choices=("none", "low", "medium", "high", "critical"),
        default=None,
        help="Fail with exit code 1 if any finding meets or exceeds severity",
    )
    p.add_argument("--allow-home", action="store_true", help="Allow scanning the home directory or filesystem root")
    p.add_argument("--open", action="store_true", help="Open the generated HTML Command Center in the default browser")
    p.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    return p


def _open_in_browser(html_path: Path) -> None:
    uri = html_path.resolve().as_uri()
    try:
        if sys.platform == "darwin":
            subprocess.run(["open", str(html_path.resolve())], check=False, timeout=5)
            return
        webbrowser.open(uri)
    except (OSError, subprocess.SubprocessError) as err:
        print(f"growthpilot: unable to open browser automatically ({err})", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.serve:
        return run_http_server(args.host, args.port, allow_private_net=args.allow_private_net)

    if args.mcp or args.target == "mcp":
        return run_mcp_stdio_server()

    if args.analyze_copy is not None:
        cro_res = analyze_copy_cro(args.analyze_copy)
        if args.json:
            print(json.dumps(cro_res, indent=2))
        else:
            print(f"GrowthPilot CRO Copy Score: {cro_res['overall_cro_score']}/100")
            print(
                f"  Clarity: {cro_res['clarity_score']}/100 | CTA: {cro_res['cta_score']}/100 | "
                f"Proof: {cro_res['proof_score']}/100 | Anti-Slop: {cro_res['anti_slop_score']}/100"
            )
            for issue in cro_res["issues"]:
                print(f"  - Issue: {issue}")
            print("  High-Converting Rewrites:")
            print(f"    PAS:    {cro_res['rewrites']['pas_framework']}")
            print(f"    JTBD:   {cro_res['rewrites']['jtbd_framework']}")
            print(f"    Metric: {cro_res['rewrites']['direct_metric_hero']}")
        return 0

    target_dir_for_cfg: Path | None = None
    if args.target and not args.target.startswith(("http://", "https://")):
        cand_p = Path(args.target)
        if cand_p.exists():
            target_dir_for_cfg = cand_p if cand_p.is_dir() else cand_p.parent
    cfg = load_enterprise_config(args.config, target_dir_for_cfg)

    effective_site_url: str | None = args.site_url or (str(cfg["site_url"]) if isinstance(cfg.get("site_url"), str) else None)
    effective_max_pages = int(cfg["max_pages"]) if isinstance(cfg.get("max_pages"), int) and args.max_pages == 15 else args.max_pages
    effective_concurrency = int(cfg["concurrency"]) if isinstance(cfg.get("concurrency"), int) and args.concurrency == 6 else args.concurrency
    effective_min_score = args.min_score if args.min_score is not None else int(cfg.get("min_score", 0))
    effective_fail_on = args.fail_on if args.fail_on is not None else str(cfg.get("fail_on", "none"))
    if effective_fail_on not in SEVERITY_ORDER:
        effective_fail_on = "none"
    disabled_rules = {str(r).upper() for r in cfg.get("disabled_rules", [])} if isinstance(cfg.get("disabled_rules"), list) else set()
    custom_slop = [str(w) for w in cfg.get("custom_slop_words", [])] if isinstance(cfg.get("custom_slop_words"), list) else []
    white_label = cfg.get("white_label") if isinstance(cfg.get("white_label"), dict) else None

    fixed_files: list[str] = []
    if args.demo:
        profile = build_demo_profile()
    elif args.target is not None:
        if args.target.startswith(("http://", "https://")):
            try:
                profile = scan_live_url(
                    args.target,
                    site_url_override=effective_site_url,
                    max_pages=effective_max_pages,
                    concurrency=effective_concurrency,
                    allow_private_net=args.allow_private_net,
                )
            except ValueError as ssrf_err:
                print(f"growthpilot: {ssrf_err}", file=sys.stderr)
                return 2
        else:
            t_path = Path(args.target)
            if not t_path.exists():
                print(f"growthpilot: path does not exist: {t_path}", file=sys.stderr)
                return 2
            if t_path.is_dir() and not args.allow_home and _is_unsafe_broad_root(t_path):
                print(
                    f"growthpilot: refusing to scan broad directory `{t_path.resolve()}` "
                    "(pass a project directory, URL, `--demo`, or `--allow-home`).",
                    file=sys.stderr,
                )
                return 2
            scan_root = t_path if t_path.is_dir() else t_path.parent
            profile = scan_directory(scan_root, site_url_override=effective_site_url)
            if args.fix:
                fixed_files = apply_marketing_fixes(scan_root, profile)
                profile = scan_directory(scan_root, site_url_override=effective_site_url)
    else:
        print(
            "growthpilot: pass a project path (e.g. `growthpilot .`), a URL (`growthpilot https://example.com`), "
            "`--demo`, `--serve`, or `--mcp`.",
            file=sys.stderr,
        )
        return 2

    audit = evaluate_profile(profile, disabled_rules=disabled_rules, custom_slop_words=custom_slop)
    geo_pack = generate_geo_seo_pack(profile)
    launch_md = generate_launch_kit(profile)
    pseo_md = generate_programmatic_seo(profile)

    out_dir = args.output_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    html_path = out_dir / "growthpilot-report.html"
    md_path = out_dir / "AUDIT_REPORT.md"
    launch_path = out_dir / "LAUNCH_PLAYBOOK.md"
    pseo_path = out_dir / "PROGRAMMATIC_SEO.md"
    llms_path = out_dir / "llms.txt"
    json_path = out_dir / "growth-summary.json"

    if args.fix and args.target and args.target.startswith(("http://", "https://")):
        fixed_files = [
            "llms.txt",
            "llms-full.txt",
            "robots.txt",
            "sitemap.xml",
            "SEO_SCHEMA.jsonld",
            "manifest.webmanifest",
            "HEAD_TAGS.html",
            "LAUNCH_PLAYBOOK.md",
            "PROGRAMMATIC_SEO.md",
        ]

    html_path.write_text(
        render_html_dashboard(audit, profile, geo_pack, launch_md, pseo_md, white_label=white_label),
        encoding="utf-8",
    )
    md_path.write_text(render_markdown_report(audit, fixed_files), encoding="utf-8")
    launch_path.write_text(launch_md, encoding="utf-8")
    pseo_path.write_text(pseo_md, encoding="utf-8")
    llms_path.write_text(geo_pack["llms.txt"], encoding="utf-8")
    (out_dir / "llms-full.txt").write_text(geo_pack["llms-full.txt"], encoding="utf-8")
    (out_dir / "robots.txt").write_text(geo_pack["robots.txt"], encoding="utf-8")
    (out_dir / "sitemap.xml").write_text(geo_pack["sitemap.xml"], encoding="utf-8")
    (out_dir / "SEO_SCHEMA.jsonld").write_text(geo_pack["SEO_SCHEMA.jsonld"], encoding="utf-8")
    (out_dir / "manifest.webmanifest").write_text(geo_pack["manifest.webmanifest"], encoding="utf-8")
    (out_dir / "HEAD_TAGS.html").write_text(geo_pack["HEAD_TAGS.html"], encoding="utf-8")
    json_path.write_text(json.dumps(audit, indent=2), encoding="utf-8")
    (out_dir / "growth-findings.csv").write_text(render_csv_report(audit), encoding="utf-8")

    if args.csv is not None:
        csv_path = args.csv.resolve()
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        csv_path.write_text(render_csv_report(audit), encoding="utf-8")

    if args.sarif is not None:
        sarif_path = args.sarif.resolve()
        sarif_path.parent.mkdir(parents=True, exist_ok=True)
        sarif_path.write_text(json.dumps(build_sarif_report(audit), indent=2), encoding="utf-8")

    if args.open:
        _open_in_browser(html_path)

    if args.json:
        print(json.dumps(audit, indent=2))
    else:
        print(format_terminal_report(audit, html_path, launch_path, pseo_path, json_path, fixed_files, md_path=md_path))

    if audit["score"] < effective_min_score:
        return 1
    if effective_fail_on != "none":
        threshold = SEVERITY_ORDER[effective_fail_on]
        if any(SEVERITY_ORDER[f["severity"]] >= threshold for f in audit["findings"]):
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
