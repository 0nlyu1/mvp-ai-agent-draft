import argparse
import uuid
import json

import db
from crawler import crawl, stable_id
from rules import build_candidates
from reporter import render_report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True, help="Target base URL (authorized only)")
    ap.add_argument("--db", default="db.sqlite", help="SQLite path")
    ap.add_argument("--budget", type=int, default=10, help="HTTP request budget (default=10)")
    ap.add_argument("--out", default="report.md", help="Report markdown output")

    # ✅ 모델별로 따로 호출 가능하게 (지호님 피드백 반영)
    ap.add_argument("--llm", choices=["none", "claude", "openai", "gemini"], default="none", help="LLM mode")
    args = ap.parse_args()

    run_id = f"run_{uuid.uuid4().hex[:10]}"

    conn = db.connect(args.db)
    db.init_db(conn)
    db.insert_run(conn, run_id, args.url, args.budget)

    try:
        # 1) crawl
        pages, used = crawl(args.url, budget=args.budget)
        db.update_run_used(conn, run_id, used)

        # 2) request_catalog 저장 (GET만)
        for p in pages:
            req_id = stable_id("req", f"{run_id}:{p['url']}")
            db.upsert_request(
                conn=conn,
                req_id=req_id,
                run_id=run_id,
                url=p["url"],
                method="GET",
                status_code=p.get("status_code"),
                content_type=p.get("content_type"),
                discovered_from=p.get("discovered_from"),
            )

        # 3) candidates 생성 (rule-based)
        req_rows = db.fetch_requests(conn, run_id)
        candidates = build_candidates(run_id, req_rows)

        # 4) (옵션) LLM 보강: rule_hits_json에 {"rule_hits":[...], "llm":{...}} 형태로 합쳐 저장
        if args.llm != "none":
            from llm import enrich_candidate

            req_map = {r[0]: r[1] for r in req_rows}  # req_id -> url

            for c in candidates:
                url = req_map.get(c["req_id"])
                if not url:
                    continue

                llm_result = enrich_candidate(args.llm, url)

                # 기존 rule_hits_json(배열) + llm 결과를 object로 합쳐 저장
                try:
                    rule_hits = json.loads(c["rule_hits_json"])
                except Exception:
                    rule_hits = []

                merged = {"rule_hits": rule_hits, "llm": llm_result}
                c["rule_hits_json"] = json.dumps(merged, ensure_ascii=False)

        # 5) candidates 저장
        for c in candidates:
            db.insert_candidate(
                conn,
                c["cand_id"],
                run_id,
                c["req_id"],
                c["title"],
                c["rule_hits_json"],
                c["score"],
            )

        # 6) finish
        db.finish_run(conn, run_id, "finished", None)

    except Exception as e:
        db.finish_run(conn, run_id, "failed", str(e))

    # 7) report
    summary = db.fetch_summary(conn, run_id)
    req_rows = db.fetch_requests(conn, run_id)
    cand_rows = db.fetch_candidates(conn, run_id)

    report = render_report(summary, req_rows, cand_rows)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(report)

    print(f"[OK] run_id={run_id}")
    print(f"[OK] db={args.db}")
    print(f"[OK] report={args.out}")


if __name__ == "__main__":
    main()
