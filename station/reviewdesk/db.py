"""SQLite 存储：BirdNET-Go 的识别记录副本 + 人工复核结果。"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DECISIONS = ("correct", "wrong", "unsure")   # 对 / 错 / 不确定

SCHEMA = """
CREATE TABLE IF NOT EXISTS detections (
  id            INTEGER PRIMARY KEY,     -- BirdNET-Go 的 detection id
  birdnet_sci   TEXT NOT NULL,           -- BirdNET 原始学名
  species_id    TEXT NOT NULL,           -- bird-world 物种 id
  sci           TEXT NOT NULL,           -- 名录学名
  zh            TEXT,                    -- 中文名（species.json 或 BirdNET-Go 的中文俗名）
  time          TEXT NOT NULL,           -- ISO 时间（BirdNET-Go timestamp）
  begin_time    TEXT,
  end_time      TEXT,
  confidence    REAL NOT NULL,
  clip_name     TEXT,
  model         TEXT,
  ingested_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS detections_time ON detections(time);
CREATE TABLE IF NOT EXISTS reviews (
  detection_id  INTEGER PRIMARY KEY REFERENCES detections(id),
  decision      TEXT NOT NULL CHECK (decision IN ('correct','wrong','unsure')),
  reviewer      TEXT NOT NULL DEFAULT '站长',
  simulated     INTEGER NOT NULL DEFAULT 0,  -- 1 = 演示用的模拟复核，不是真人听过
  sampled       INTEGER NOT NULL DEFAULT 0,  -- 1 = 来自「抽检」（系统随机抽的），只有这种复核用来校准自动放行门槛
  note          TEXT,
  decided_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS second_opinions (   -- 第二个模型（Perch）把同一段录音再听一遍的结论，见 second_opinion.py
  detection_id  INTEGER PRIMARY KEY REFERENCES detections(id),
  model         TEXT NOT NULL,
  status        TEXT NOT NULL,           -- ok / skipped（非鸟类）/ missing（录音已被清理）/ error
  support       INTEGER,                 -- 1 = 第二个模型也听出了这种鸟
  top1_agree    INTEGER,                 -- 1 = 第二个模型的第一答案就是这种鸟
  own_p         REAL,
  top1          TEXT,
  top1_p        REAL,
  checked_at    TEXT NOT NULL
);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path: Path | str) -> sqlite3.Connection:
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    # timeout：复核台与定时导出/推送会同时打开这个库（开机时尤其容易撞上），遇到占用先等最多 30 秒，不要直接崩溃
    con = sqlite3.connect(str(path), check_same_thread=False, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA busy_timeout=30000")
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    # 老库补列（CREATE TABLE IF NOT EXISTS 不会给已有的表加列）
    cols = {r[1] for r in con.execute("PRAGMA table_info(reviews)")}
    if "sampled" not in cols:
        con.execute("ALTER TABLE reviews ADD COLUMN sampled INTEGER NOT NULL DEFAULT 0")
        con.commit()
    return con


def upsert_detection(con: sqlite3.Connection, d: dict) -> bool:
    """插入一条识别；已存在就跳过。返回是否新插入。"""
    cur = con.execute(
        """INSERT OR IGNORE INTO detections
           (id, birdnet_sci, species_id, sci, zh, time, begin_time, end_time, confidence, clip_name, model, ingested_at)
           VALUES (:id, :birdnet_sci, :species_id, :sci, :zh, :time, :begin_time, :end_time, :confidence,
                   :clip_name, :model, :ingested_at)""",
        {**d, "ingested_at": now()})
    return cur.rowcount == 1


def set_review(con: sqlite3.Connection, detection_id: int, decision: str, reviewer: str = "站长",
               simulated: bool = False, note: str | None = None, sampled: bool = False) -> None:
    if decision not in DECISIONS:
        raise ValueError(f"decision 只能是 {DECISIONS}")
    if not con.execute("SELECT 1 FROM detections WHERE id=?", (detection_id,)).fetchone():
        raise KeyError(detection_id)
    con.execute(
        """INSERT INTO reviews (detection_id, decision, reviewer, simulated, note, decided_at, sampled)
           VALUES (?,?,?,?,?,?,?)
           ON CONFLICT(detection_id) DO UPDATE SET decision=excluded.decision, reviewer=excluded.reviewer,
             simulated=excluded.simulated, note=excluded.note, decided_at=excluded.decided_at,
             sampled=MAX(reviews.sampled, excluded.sampled)""",
        (detection_id, decision, reviewer, int(simulated), note, now(), int(sampled)))
    con.commit()


def set_second_opinion(con: sqlite3.Connection, detection_id: int, model: str, res: dict | None,
                       status: str = "ok") -> None:
    res = res or {}
    con.execute(
        """INSERT INTO second_opinions (detection_id, model, status, support, top1_agree, own_p, top1, top1_p, checked_at)
           VALUES (?,?,?,?,?,?,?,?,?)
           ON CONFLICT(detection_id) DO UPDATE SET model=excluded.model, status=excluded.status,
             support=excluded.support, top1_agree=excluded.top1_agree, own_p=excluded.own_p,
             top1=excluded.top1, top1_p=excluded.top1_p, checked_at=excluded.checked_at""",
        (detection_id, model, status,
         None if "support" not in res else int(res["support"]),
         None if "top1_agree" not in res else int(res["top1_agree"]),
         res.get("own_p"), res.get("top1"), res.get("top1_p"), now()))
    con.commit()


def get_meta(con: sqlite3.Connection, key: str) -> str | None:
    r = con.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return r[0] if r else None


def set_meta(con: sqlite3.Connection, key: str, value: str) -> None:
    con.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value))
    con.commit()


def all_rows(con: sqlite3.Connection) -> list[sqlite3.Row]:
    return con.execute(
        """SELECT d.*, r.decision, r.reviewer, r.simulated, r.decided_at, r.sampled,
                  s.support AS p2_support, s.top1_agree AS p2_top1
           FROM detections d LEFT JOIN reviews r ON r.detection_id = d.id
           LEFT JOIN second_opinions s ON s.detection_id = d.id
           ORDER BY d.time DESC, d.id DESC""").fetchall()
