import os
import sqlite3
from contextlib import contextmanager
from dotenv import load_dotenv

load_dotenv()


class BaseDB:
    """공통 SQLite DB 커넥션 및 트랜잭션 헬퍼 기반 클래스"""

    def __init__(self, db_path: str | None = None):
        self.db_path = db_path or os.getenv("DB_PATH", "hairmate.db")

    def get_connection(self) -> sqlite3.Connection:
        """SQLite DB 커넥션 객체를 반환하며 외래키 제약조건을 활성화합니다."""
        conn = sqlite3.connect(self.db_path)
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    @contextmanager
    def transaction(self):
        """트랜잭션 자동 커밋/롤백 및 커넥션 정리를 지원하는 컨텍스트 매니저"""
        conn = self.get_connection()
        try:
            conn.execute("BEGIN TRANSACTION;")
            yield conn, conn.cursor()
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()