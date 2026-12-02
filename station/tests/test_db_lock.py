"""开机时复核台与定时导出同时打开一个刚建好的数据库：切换 WAL 模式要独占，
另一方正占着时必须等待，而不是抛 database is locked 崩溃（树莓派实机上撞到过）。"""
import sqlite3
import threading
import time

from reviewdesk import db


def test_connect_waits_for_lock(tmp_path):
    path = tmp_path / "r.db"
    holder = sqlite3.connect(str(path), check_same_thread=False)  # 另一个进程刚建库、还没切 WAL
    holder.execute("CREATE TABLE t (x)")
    holder.execute("BEGIN EXCLUSIVE")
    threading.Timer(1.0, holder.rollback).start()  # 1 秒后放开
    t0 = time.time()
    con = db.connect(path)  # 旧代码这里立刻抛 sqlite3.OperationalError: database is locked
    assert time.time() - t0 >= 0.8
    con.close()
