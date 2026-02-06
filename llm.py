import os
import json
from typing import Dict, Any


def has_key(env_name: str) -> bool:
    v = os.getenv(env_name)
    return bool(v and v.strip())


# -----------------------------
# Provider-specific calls
# -----------------------------
def run_claude(url: str) -> Dict[str, Any]:
    """
    Claude 실제 호출 (키가 있을 때만)
    - 초안 데모용: 응답은 JSON으로 오도록 요청
    - 실패할 수 있으니 raw를 항상 함께 저장
    """
    from anthropic import Anthropic

    client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    prompt = f"""
You are a security triage assistant.
Given ONE endpoint URL, estimate how suspicious it is for common web vulnerabilities.

Return JSON ONLY with keys:
- score (0~1 number)
- hypothesis (short string)
- notes (short string)

URL: {url}
"""

    msg = client.messages.create(
        model=os.getenv("CLAUDE_MODEL", "claude-3-5-sonnet-latest"),
        max_tokens=220,
        temperature=0.2,
        messages=[{"role": "user", "content": prompt}],
    )

    text = msg.content[0].text.strip()

    try:
        parsed = json.loads(text)
        return {"provider": "claude", "ok": True, "parsed": parsed, "raw": text}
    except Exception:
        return {"provider": "claude", "ok": True, "parsed": None, "raw": text}


def run_openai_stub(url: str) -> Dict[str, Any]:
    """
    구조만 잡아두는 stub (유료/키 문제로 실제 호출은 아직 안 함)
    """
    return {
        "provider": "openai",
        "ok": False,
        "stub": True,
        "reason": "not implemented in draft (no key/budget)",
    }


def run_gemini_stub(url: str) -> Dict[str, Any]:
    """
    구조만 잡아두는 stub
    """
    return {
        "provider": "gemini",
        "ok": False,
        "stub": True,
        "reason": "not implemented in draft (no key/budget)",
    }


# -----------------------------
# Router
# -----------------------------
def enrich_candidate(model: str, url: str) -> Dict[str, Any]:
    """
    model: "claude" | "openai" | "gemini"
    - 지호님 피드백 반영: 모델별로 각각 분리 호출 가능하도록 구조화
    """
    model = (model or "").lower().strip()

    if model == "claude":
        if not has_key("ANTHROPIC_API_KEY"):
            return {
                "provider": "claude",
                "ok": False,
                "reason": "ANTHROPIC_API_KEY not set",
            }
        return run_claude(url)

    if model == "openai":
        return run_openai_stub(url)

    if model == "gemini":
        return run_gemini_stub(url)

    return {"ok": False, "reason": f"unknown model: {model}"}
