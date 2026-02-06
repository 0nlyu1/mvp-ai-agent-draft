import re
import hashlib
from urllib.parse import urljoin, urlparse
import requests
from bs4 import BeautifulSoup

def stable_id(prefix: str, s: str) -> str:
    h = hashlib.sha1(s.encode("utf-8")).hexdigest()[:12]
    return f"{prefix}_{h}"

def is_same_origin(base: str, url: str) -> bool:
    b = urlparse(base)
    u = urlparse(url)
    return (b.scheme, b.netloc) == (u.scheme, u.netloc)

def normalize_url(url: str) -> str:
    # fragment 제거
    p = urlparse(url)
    return p._replace(fragment="").geturl()

def fetch_page(session: requests.Session, url: str, timeout: int = 8):
    r = session.get(url, timeout=timeout, allow_redirects=True)
    ct = r.headers.get("Content-Type", "")
    return r.status_code, ct, r.text

def extract_links(base_url: str, html: str):
    soup = BeautifulSoup(html, "html.parser")
    links = set()
    for a in soup.find_all("a", href=True):
        href = a.get("href")
        if not href:
            continue
        abs_url = normalize_url(urljoin(base_url, href))
        links.add(abs_url)
    return list(links)

def crawl(base_url: str, budget: int = 10):
    """
    매우 단순: base_url에서 시작해 same-origin 링크를 breadth-first로 budget만큼 GET.
    """
    session = requests.Session()
    session.headers.update({"User-Agent": "mvp-agent/0.1 (educational)"})

    seen = set()
    queue = [(base_url, None)]  # (url, discovered_from)
    results = []  # list of dict: url, status_code, content_type, discovered_from

    used = 0
    while queue and used < budget:
        url, src = queue.pop(0)
        url = normalize_url(url)
        if url in seen:
            continue
        if not is_same_origin(base_url, url):
            continue
        seen.add(url)

        try:
            status, ct, body = fetch_page(session, url)
        except Exception as e:
            results.append({
                "url": url,
                "status_code": None,
                "content_type": None,
                "discovered_from": src,
                "error": str(e),
                "body": ""
            })
            used += 1
            continue

        results.append({
            "url": url,
            "status_code": status,
            "content_type": ct,
            "discovered_from": src,
            "error": None,
            "body": body if ("text/html" in (ct or "")) else ""
        })
        used += 1

        if body and "text/html" in (ct or ""):
            for link in extract_links(url, body):
                if link not in seen and is_same_origin(base_url, link):
                    queue.append((link, url))

    return results, used
