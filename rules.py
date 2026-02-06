import json
import hashlib
from urllib.parse import urlparse, parse_qs

def stable_id(prefix: str, s: str) -> str:
    h = hashlib.sha1(s.encode("utf-8")).hexdigest()[:12]
    return f"{prefix}_{h}"

SUSPICIOUS_PARAMS = {"id", "idx", "no", "user", "userid", "uid", "redirect", "next", "url", "return", "q", "search"}
SUSPICIOUS_PATHS = ["/admin", "/login", "/api", "/debug", "/upload", "/download", "/redirect"]

def score_url(url: str):
    hits = []
    score = 0.0

    p = urlparse(url)
    path = p.path.lower()

    for sp in SUSPICIOUS_PATHS:
        if sp in path:
            hits.append(f"path_contains:{sp}")
            score += 1.5

    qs = parse_qs(p.query)
    for k in qs.keys():
        kl = k.lower()
        if kl in SUSPICIOUS_PARAMS:
            hits.append(f"param:{kl}")
            score += 1.0

    # 파라미터가 많으면(복잡도 증가) 약간 가산
    if len(qs) >= 3:
        hits.append("many_params")
        score += 0.5

    title = "Suspicious endpoint (rule-based)"
    return hits, score, title

def build_candidates(run_id: str, requests_rows: list[tuple]):
    """
    requests_rows: (req_id,url,method,status_code,content_type,discovered_from)
    """
    out = []
    for (req_id, url, method, *_rest) in requests_rows:
        if method != "GET":
            continue
        hits, score, title = score_url(url)
        if score <= 0:
            continue
        cand_id = stable_id("cand", f"{run_id}:{req_id}:{','.join(hits)}")
        out.append({
            "cand_id": cand_id,
            "req_id": req_id,
            "title": title,
            "rule_hits_json": json.dumps(hits, ensure_ascii=False),
            "score": float(score),
        })
    return out
