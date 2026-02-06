import sqlite3
from dataclasses import dataclass
from datetime import datetime
from typing import Optional, Dict, Any, List

def now_iso() -> str:
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"

def connect(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn

def init_db(conn: sqlite3.Connection) -> None:
    # 최소 subset: run / requests / candidates / findings(옵션) / evidence(옵션)
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS scan_runs (
        run_id TEXT PRIMARY KEY,
        target_url TEXT NOT NULL,
        status TEXT NOT NULL,
        created_at TEXT NOT NULL,
        finished_at TEXT,
        request_budget_total INTEGER NOT NULL,
        request_budget_used INTEGER NOT NULL,
        error_log TEXT
    );

    CREATE TABLE IF NOT EXISTS request_catalog (
        req_id TEXT PRIMARY KEY,
        run_id TEXT NOT NULL,
        url TEXT NOT NULL,
        method TEXT NOT NULL,
        status_code INTEGER,
        content_type TEXT,
        discovered_from TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY(run_id) REFERENCES scan_runs(run_id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS candidates (
        cand_id TEXT PRIMARY KEY,
        run_id TEXT NOT NULL,
        req_id TEXT NOT NULL,
        title TEXT NOT NULL,
        rule_hits TEXT NOT NULL,        -- JSON string
        score REAL NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY(run_id) REFERENCES scan_runs(run_id) ON DELETE CASCADE,
        FOREIGN KEY(req_id) REFERENCES request_catalog(req_id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS findings (
        finding_id TEXT PRIMARY KEY,
        run_id TEXT NOT NULL,
        cand_id TEXT NOT NULL,
        severity TEXT NOT NULL,         -- info/low/medium/high/critical
        confidence REAL NOT NULL,       -- 0~1
        summary TEXT NOT NULL,
        reproduction_steps TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY(run_id) REFERENCES scan_runs(run_id) ON DELETE CASCADE,
        FOREIGN KEY(cand_id) REFERENCES candidates(cand_id) ON DELETE CASCADE
    );
    """)
    conn.commit()

def insert_run(conn, run_id: str, target_url: str, budget_total: int) -> None:
    conn.execute(
        "INSERT INTO scan_runs(run_id,target_url,status,created_at,request_budget_total,request_budget_used) VALUES (?,?,?,?,?,?)",
        (run_id, target_url, "running", now_iso(), budget_total, 0),
    )
    conn.commit()

def update_run_used(conn, run_id: str, used: int) -> None:
    conn.execute(
        "UPDATE scan_runs SET request_budget_used=? WHERE run_id=?",
        (used, run_id),
    )
    conn.commit()

def finish_run(conn, run_id: str, status: str, error_log: str | None = None) -> None:
    conn.execute(
        "UPDATE scan_runs SET status=?, finished_at=?, error_log=? WHERE run_id=?",
        (status, now_iso(), error_log, run_id),
    )
    conn.commit()

def upsert_request(conn, req_id: str, run_id: str, url: str, method: str,
                   status_code: int | None, content_type: str | None, discovered_from: str | None) -> None:
    conn.execute(
        """
        INSERT OR REPLACE INTO request_catalog
        (req_id, run_id, url, method, status_code, content_type, discovered_from, created_at)
        VALUES (?,?,?,?,?,?,?,?)
        """,
        (req_id, run_id, url, method, status_code, content_type, discovered_from, now_iso()),
    )
    conn.commit()

def insert_candidate(conn, cand_id: str, run_id: str, req_id: str, title: str, rule_hits_json: str, score: float) -> None:
    conn.execute(
        "INSERT INTO candidates(cand_id,run_id,req_id,title,rule_hits,score,created_at) VALUES (?,?,?,?,?,?,?)",
        (cand_id, run_id, req_id, title, rule_hits_json, score, now_iso()),
    )
    conn.commit()

def insert_finding(conn, finding_id: str, run_id: str, cand_id: str, severity: str, confidence: float,
                   summary: str, reproduction_steps: str | None) -> None:
    conn.execute(
        "INSERT INTO findings(finding_id,run_id,cand_id,severity,confidence,summary,reproduction_steps,created_at) VALUES (?,?,?,?,?,?,?,?)",
        (finding_id, run_id, cand_id, severity, confidence, summary, reproduction_steps, now_iso()),
    )
    conn.commit()

def fetch_summary(conn, run_id: str) -> dict:
    run = conn.execute("SELECT run_id,target_url,status,created_at,finished_at,request_budget_total,request_budget_used,error_log FROM scan_runs WHERE run_id=?",
                       (run_id,)).fetchone()
    req_count = conn.execute("SELECT COUNT(*) FROM request_catalog WHERE run_id=?", (run_id,)).fetchone()[0]
    cand_count = conn.execute("SELECT COUNT(*) FROM candidates WHERE run_id=?", (run_id,)).fetchone()[0]
    finding_count = conn.execute("SELECT COUNT(*) FROM findings WHERE run_id=?", (run_id,)).fetchone()[0]
    return {
        "run": run,
        "req_count": req_count,
        "cand_count": cand_count,
        "finding_count": finding_count,
    }

def fetch_requests(conn, run_id: str) -> List[tuple]:
    return conn.execute(
        "SELECT req_id,url,method,status_code,content_type,discovered_from FROM request_catalog WHERE run_id=? ORDER BY url",
        (run_id,)
    ).fetchall()

def fetch_candidates(conn, run_id: str) -> List[tuple]:
    return conn.execute(
        "SELECT cand_id,req_id,title,rule_hits,score FROM candidates WHERE run_id=? ORDER BY score DESC",
        (run_id,)
    ).fetchall()
