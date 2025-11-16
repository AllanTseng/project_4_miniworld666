import os
import time
import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv
from typing import Any, Iterable, Optional

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

# 連線參數：設定較短的 timeout，避免網路不通時頁面「卡住很久」
CONNECT_KW = {"connect_timeout": 2}


def get_conn():
#    if DATABASE_URL:
#        return psycopg.connect(DATABASE_URL, row_factory=dict_row, **CONNECT_KW)
    params = {
        'host': os.getenv('PGHOST'),
        'port': os.getenv('PGPORT'),
        'user': os.getenv('PGUSER'),
        'password': os.getenv('PGPASSWORD'),
        'dbname': os.getenv('PGDATABASE'),
    }
    return psycopg.connect(**params, row_factory=dict_row, **CONNECT_KW)


def query_all(sql: str, params: tuple = ()):  # 讀多筆
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall()


def query_one(sql: str, params: tuple = ()):  # 讀一筆
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchone()


def execute(sql: str, params: tuple = (), returning: bool = False):  # 寫入/更新/刪除
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            if returning:
                return cur.fetchone()
            conn.commit()
            return None

# 健康檢查：資料庫是否可連
def db_ping() -> bool:
    try:
        row = query_one("SELECT 1 AS ok")
        return bool(row and row.get('ok') == 1)
    except Exception:
        return False