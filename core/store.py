"""SQLite 存储与文件锁。

库只有一个文件，放在 .local/works.sqlite3，里面四张表：
- studio_runs     一次选段的结果（含全文转写与候选片段）
- studio_choices  每个候选的采纳范围与刀点
- mingle_favorites 用户收藏的片段（payload 全量冗余，原素材丢了卡片还在）
- mingle_exports  导出记录（只存元数据，文件本身不复制不移动）

收藏和导出记录放这里而不是前端 localStorage：服务端口被占时会退到随机
端口，origin 一变 localStorage 就整批丢失；sqlite 才是能攒多年的数据。
"""
from __future__ import annotations

import sqlite3
from contextlib import closing, contextmanager

from config import BASE_DIR

DATABASE = BASE_DIR / ".local" / "works.sqlite3"
LOCK_DIR = DATABASE.parent

PIPELINE_LOCK = str(LOCK_DIR / "pipeline.lock")
DOWNLOAD_LOCK = str(LOCK_DIR / "download.lock")


@contextmanager
def database():
    """打开数据库连接，退出时提交。表结构由这里统一负责。"""
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DATABASE, timeout=15)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("CREATE TABLE IF NOT EXISTS studio_runs (id TEXT PRIMARY KEY, result TEXT)")
        db.execute("""CREATE TABLE IF NOT EXISTS studio_choices (
            run TEXT, clip INTEGER, first INTEGER, last INTEGER, accepted INTEGER,
            start REAL, end REAL,
            PRIMARY KEY(run, clip))""")
        db.execute("""CREATE TABLE IF NOT EXISTS mingle_favorites (
            run TEXT, clip TEXT, payload TEXT, created_at REAL,
            PRIMARY KEY(run, clip))""")
        db.execute("""CREATE TABLE IF NOT EXISTS mingle_exports (
            id TEXT PRIMARY KEY, dir TEXT, filename TEXT, payload TEXT, created_at REAL)""")
        _ensure_choice_columns(db)
        yield db


def _ensure_choice_columns(db) -> None:
    """老库缺刀点列时补上。

    start/end 两列是后来加的，早先建的表没有；用 CREATE TABLE IF NOT EXISTS
    不会改已有表的结构，所以只能显式补列。
    """
    columns = {row[1] for row in db.execute("PRAGMA table_info(studio_choices)")}
    for name in ("start", "end"):
        if name not in columns:
            db.execute(f"ALTER TABLE studio_choices ADD COLUMN {name} REAL")
