#!/usr/bin/env python3
"""Mirror tutav.org.tr static site with all pages and assets."""

import os
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

BASE_URL = "https://tutav.org.tr/"
OUTPUT_DIR = Path(__file__).parent
USER_AGENT = "Mozilla/5.0 (compatible; tutav-mirror/1.0)"

HTML_LINK_RE = re.compile(
    r'(?:href|src|data-src|data-bg|poster)\s*=\s*["\']([^"\']+)["\']',
    re.IGNORECASE,
)
CSS_URL_RE = re.compile(r'url\(\s*["\']?([^"\')\s]+)["\']?\s*\)', re.IGNORECASE)
SKIP_SCHEMES = ("mailto:", "tel:", "javascript:", "data:", "#")


def normalize_url(url: str, current_page: str) -> str | None:
    url = url.strip()
    if not url or url.startswith(SKIP_SCHEMES):
        return None
    if url.startswith("//"):
        url = "https:" + url
    if url.startswith("http://") or url.startswith("https://"):
        parsed = urllib.parse.urlparse(url)
        if parsed.netloc not in ("tutav.org.tr", "www.tutav.org.tr"):
            return None
        path = parsed.path or "/"
        if parsed.query:
            path += "?" + parsed.query
        return path.lstrip("/")
    return urllib.parse.urljoin(current_page, url).lstrip("/")


def encode_url_path(url_path: str) -> str:
    """Percent-encode non-ASCII path segments for HTTP requests."""
    parts = url_path.split("/")
    return "/".join(urllib.parse.quote(part, safe="") for part in parts)


def fetch(url_path: str) -> bytes | None:
    encoded_path = encode_url_path(url_path)
    full_url = urllib.parse.urljoin(BASE_URL, encoded_path)
    req = urllib.request.Request(full_url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.read()
    except Exception as exc:
        print(f"  FAIL {full_url}: {exc}", file=sys.stderr)
        return None


def save_file(rel_path: str, data: bytes) -> Path:
    dest = OUTPUT_DIR / rel_path
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return dest


def extract_links(content: str, page_path: str) -> set[str]:
    links: set[str] = set()
    for match in HTML_LINK_RE.finditer(content):
        normalized = normalize_url(match.group(1), page_path)
        if normalized:
            links.add(normalized.split("#")[0])
    return links


def extract_css_urls(content: str, css_path: str) -> set[str]:
    links: set[str] = set()
    for match in CSS_URL_RE.finditer(content):
        normalized = normalize_url(match.group(1), css_path)
        if normalized:
            links.add(normalized.split("#")[0])
    return links


def is_html(path: str) -> bool:
    lower = path.lower()
    return lower.endswith(".html") or lower.endswith("/") or "." not in Path(path).name


def is_css(path: str) -> bool:
    return path.lower().endswith(".css")


def main() -> None:
    queue: list[str] = ["index.html"]
    seen: set[str] = set()
    downloaded = 0
    failed = 0

    while queue:
        path = queue.pop(0)
        if path in seen:
            continue
        seen.add(path)

        print(f"Downloading: {path}")
        dest = OUTPUT_DIR / path
        if dest.exists() and dest.stat().st_size > 0:
            print(f"  skip (exists)")
            data = dest.read_bytes()
        else:
            data = fetch(path)
            if data is None:
                failed += 1
                continue
            save_file(path, data)
            downloaded += 1

        try:
            text = data.decode("utf-8", errors="replace")
        except Exception:
            continue

        if is_html(path):
            for link in extract_links(text, path):
                if link not in seen:
                    queue.append(link)
        elif is_css(path):
            for link in extract_css_urls(text, path):
                if link not in seen:
                    queue.append(link)

        time.sleep(0.05)

    print(f"\nDone: {downloaded} files downloaded, {failed} failed, {len(seen)} total URLs")


if __name__ == "__main__":
    main()
