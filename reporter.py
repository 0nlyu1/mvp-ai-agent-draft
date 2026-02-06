import json
from typing import Any, Dict, List, Tuple, Union


def _safe_json_loads(s: Any):
    if s is None:
        return None
    if isinstance(s, (dict, list)):
        return s
    if not isinstance(s, str):
        return None
    try:
        return json.loads(s)
    except Exception:
        return None


def _get_summary_field(summary: Union[Dict[str, Any], Tuple], key: str, default=None):
    if isinstance(summary, dict):
        return summary.get(key, default)
    return default


def _format_llm_block(llm_obj: Dict[str, Any]) -> str:
    """
    llm_obj 예:
    {"provider":"claude","ok":True,"parsed":{"score":0.7,"hypothesis":"...","notes":"..."},"raw":"..."}
    또는 stub
    """
    if not isinstance(llm_obj, dict):
        return ""

    provider = llm_obj.get("provider", "llm")
    ok = llm_obj.get("ok", False)

    if not ok:
        reason = llm_obj.get("reason") or llm_obj.get("stub") and "stub" or "failed"
        return f"- LLM: `{provider}` (not active: {reason})"

    parsed = llm_obj.get("parsed")
    if isinstance(parsed, dict):
        score = parsed.get("score")
        hypo = parsed.get("hypothesis")
        notes = parsed.get("notes")

        lines = [f"- LLM: `{provider}` (ok)"]
        if score is not None:
            lines.append(f"  - llm_score: **{score}**")
        if hypo:
            lines.append(f"  - hypothesis: {hypo}")
        if notes:
            lines.append(f"  - notes: {notes}")
        return "\n".join(lines)

    # parsed가 없으면 raw만
    raw = llm_obj.get("raw")
    if raw:
        # 너무 길면 잘라서 표시
        raw_short = raw if len(raw) <= 240 else raw[:240] + "..."
        return f"- LLM: `{provider}` (ok) | raw={raw_short}"
    return f"- LLM: `{provider}` (ok)"


def _unpack_request_row(r: Any):
    """
    db.fetch_requests의 튜플 구조를 완전히 확정할 수 없어서,
    기존 report.md 형식(메서드/URL/status/from) 기준으로 최대한 안전하게 꺼냄.
    예상(지금 구현상) r[0]=req_id, r[1]=url, r[2]=method, r[3]=status_code, r[4]=content_type, r[5]=discovered_from
    """
    if isinstance(r, dict):
        return (
            r.get("req_id"),
            r.get("url"),
            r.get("method", "GET"),
            r.get("status_code"),
            r.get("discovered_from"),
        )

    if isinstance(r, (list, tuple)):
        req_id = r[0] if len(r) > 0 else None
        url = r[1] if len(r) > 1 else None
        method = r[2] if len(r) > 2 and r[2] else "GET"
        status_code = r[3] if len(r) > 3 else None
        discovered_from = r[5] if len(r) > 5 else None
        return (req_id, url, method, status_code, discovered_from)

    return (None, None, "GET", None, None)


def _unpack_candidate_row(c: Any):
    """
    예상(지금 구현상 insert_candidate):
      (cand_id, run_id, req_id, title, rule_hits_json, score, created_at...) 같은 형태일 수 있음
    report에 필요한 건: score, title, req_id, hits_json
    """
    if isinstance(c, dict):
        return (
            c.get("cand_id"),
            c.get("req_id"),
            c.get("title"),
            c.get("rule_hits_json"),
            c.get("score", 0.0),
        )

    if isinstance(c, (list, tuple)):
        # 가능한 경우의 수를 최대한 흡수
        cand_id = c[0] if len(c) > 0 else None

        # run_id가 껴있을 수도 있어서 req_id 위치 유연하게
        # (cand_id, run_id, req_id, title, hits, score) 형태 우선
        if len(c) >= 6:
            req_id = c[2]
            title = c[3]
            hits = c[4]
            score = c[5]
            return (cand_id, req_id, title, hits, score)

        # (cand_id, req_id, title, hits, score)
        if len(c) == 5:
            return (cand_id, c[1], c[2], c[3], c[4])

        # 최소 fallback
        req_id = c[1] if len(c) > 1 else None
        title = c[2] if len(c) > 2 else "Candidate"
        hits = c[3] if len(c) > 3 else "[]"
        score = c[4] if len(c) > 4 else 0.0
        return (cand_id, req_id, title, hits, score)

    return (None, None, "Candidate", "[]", 0.0)


def render_report(summary: Dict[str, Any], req_rows: List[Any], cand_rows: List[Any]) -> str:
    run_id = _get_summary_field(summary, "run_id", "")
    target_url = _get_summary_field(summary, "target_url", "")
    status = _get_summary_field(summary, "status", "")
    created_at = _get_summary_field(summary, "created_at", "")
    finished_at = _get_summary_field(summary, "finished_at", "")
    used = _get_summary_field(summary, "request_budget_used", None)
    total = _get_summary_field(summary, "request_budget_total", None)

    budget_str = f"{used}/{total}" if used is not None and total is not None else "N/A"

    lines = []
    lines.append("# MVP Scan Report\n")
    lines.append(f"- Run ID: `{run_id}`")
    lines.append(f"- Target: `{target_url}`")
    lines.append(f"- Status: **{status}**")
    lines.append(f"- Created: `{created_at}`")
    lines.append(f"- Finished: `{finished_at}`")
    lines.append(f"- Request budget: `{budget_str}`\n")

    # Requests
    lines.append(f"## Collected Endpoints ({len(req_rows)})")
    for r in req_rows:
        req_id, url, method, status_code, discovered_from = _unpack_request_row(r)
        lines.append(f"- `{method}` {url}  (status={status_code}, from={discovered_from})")
    lines.append("")

    # Candidates
    lines.append(f"## Candidates (rule-based) ({len(cand_rows)})")
    for i, c in enumerate(cand_rows, start=1):
        cand_id, req_id, title, hits_json, score = _unpack_candidate_row(c)

        features = _safe_json_loads(hits_json)

        # 예전 형식: hits=["param:id"]
        # 새 형식: {"rule_hits":[...], "llm":{...}}
        rule_hits = None
        llm_block = ""

        if isinstance(features, list):
            rule_hits = features
        elif isinstance(features, dict):
            rule_hits = features.get("rule_hits")
            llm_obj = features.get("llm")
            if llm_obj:
                llm_block = _format_llm_block(llm_obj)

        # rule_hits 문자열 표시
        if rule_hits is None:
            hits_str = str(hits_json)
        else:
            hits_str = json.dumps(rule_hits, ensure_ascii=False)

        lines.append(f"- **{score}** {title} | req=`{req_id}` | hits={hits_str}")
        if llm_block:
            lines.append(f"  {llm_block.replace(chr(10), chr(10)+'  ')}")  # 들여쓰기

    lines.append("\n## Notes")
    lines.append("- This MVP does **not** exploit anything. It only catalogs endpoints and flags suspicious ones with simple rules.")
    lines.append("- Later, an LLM (Claude/OpenAI/Gemini) can enrich candidates with better hypotheses and verification hints.\n")

    return "\n".join(lines)
