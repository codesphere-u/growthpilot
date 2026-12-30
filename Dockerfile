FROM python:3.12-slim

LABEL org.opencontainers.image.source="https://github.com/codesphere-u/growthpilot"
LABEL org.opencontainers.image.description="Autonomous Zero-to-One Marketing, SEO, GEO/AEO, CRO & Launch Engine with Live Studio & MCP Server"
LABEL org.opencontainers.image.licenses="MIT"

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY skills ./skills
COPY website ./website

RUN pip install --no-cache-dir . && useradd -m -u 10001 runner
USER runner
WORKDIR /data

EXPOSE 8787
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
  CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8787/api/health', timeout=3)" || exit 1

ENTRYPOINT ["growthpilot"]
CMD ["--help"]
