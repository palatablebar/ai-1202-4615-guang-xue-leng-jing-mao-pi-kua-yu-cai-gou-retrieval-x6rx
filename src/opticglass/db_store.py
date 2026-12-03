"""光学棱镜毛坯跨语采购检索 SQLite WAL 持久化存储层。"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Dict, Optional, Tuple

DEFAULT_OPT_DB_REL = Path("data/opticglass_ledger.sqlite3")
OPT_EDITION_SLOTS: Tuple[str, ...] = ("lexicon", "catalog", "restriction", "telemetry")


def resolve_opt_db_path(explicit_path: Optional[str] = None) -> Path:
    """按参数与环境变量 OPTICGLASS_DB_PATH 解析 SQLite 数据库文件路径。"""
    raw_path = explicit_path or os.environ.get("OPTICGLASS_DB_PATH", "").strip()
    if raw_path:
        return Path(raw_path).expanduser()
    return DEFAULT_OPT_DB_REL


def _build_opt_schema_statements() -> Tuple[str, ...]:
    """构造光学棱镜毛坯跨语采购检索所需的 9 张业务与版本台账表 DDL。"""
    return (
        """
        CREATE TABLE IF NOT EXISTS opt_edition_ledger (
            opt_domain_slot TEXT PRIMARY KEY,
            opt_generation INTEGER NOT NULL,
            opt_updated_at TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS opt_lexicon_rules (
            opt_rule_id TEXT PRIMARY KEY,
            opt_alias_src TEXT NOT NULL,
            opt_canon_dst TEXT NOT NULL,
            opt_rule_prio INTEGER NOT NULL,
            opt_equiv_grp TEXT NOT NULL,
            opt_eff_start TEXT NOT NULL,
            opt_eff_end TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS opt_active_blanks (
            blank_id TEXT PRIMARY KEY,
            blank_title TEXT NOT NULL,
            glass_series TEXT NOT NULL,
            blank_code TEXT NOT NULL,
            blank_tags_json TEXT NOT NULL,
            refractive_tol REAL NOT NULL,
            opt_base_score REAL NOT NULL,
            blank_exp_pos INTEGER NOT NULL,
            blank_is_new INTEGER NOT NULL,
            opt_win_start TEXT NOT NULL,
            opt_win_end TEXT NOT NULL,
            blank_meta_json TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS opt_staged_blanks (
            opt_batch_id TEXT NOT NULL,
            blank_id TEXT NOT NULL,
            opt_snapshot_json TEXT NOT NULL,
            opt_updated_at TEXT NOT NULL,
            PRIMARY KEY (opt_batch_id, blank_id)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS opt_catalog_snapshots (
            opt_generation INTEGER PRIMARY KEY,
            opt_source_action TEXT NOT NULL,
            opt_updated_at TEXT NOT NULL,
            opt_snapshot_json TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS opt_restriction_rules (
            blank_id TEXT NOT NULL,
            opt_block_reason TEXT NOT NULL,
            opt_win_start TEXT NOT NULL,
            opt_win_end TEXT NOT NULL,
            opt_is_blocked INTEGER NOT NULL,
            PRIMARY KEY (blank_id, opt_win_start)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS opt_telemetry_feed (
            blank_id TEXT NOT NULL,
            opt_obs_val REAL NOT NULL,
            opt_obs_unit TEXT NOT NULL,
            opt_schema_ver TEXT NOT NULL,
            opt_sampled_at TEXT NOT NULL,
            opt_arrived_at TEXT NOT NULL,
            opt_exp_arm TEXT NOT NULL,
            opt_arm_impr INTEGER NOT NULL,
            opt_arm_fail INTEGER NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS opt_issued_receipts (
            opt_receipt_id TEXT PRIMARY KEY,
            opt_issued_at TEXT NOT NULL,
            opt_query_text TEXT NOT NULL,
            opt_outcome_code TEXT NOT NULL,
            opt_editions_json TEXT NOT NULL,
            opt_edition_digest TEXT NOT NULL,
            opt_result_ids_json TEXT NOT NULL,
            opt_feedback_cnt INTEGER NOT NULL DEFAULT 0
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS opt_runtime_state (
            opt_state_key TEXT PRIMARY KEY,
            opt_state_json TEXT NOT NULL,
            opt_updated_at TEXT NOT NULL
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_opt_tel_item ON opt_telemetry_feed (blank_id, opt_sampled_at)",
        "CREATE INDEX IF NOT EXISTS idx_opt_rest_item ON opt_restriction_rules (blank_id, opt_is_blocked)",
    )


class OpticMeltLedger:
    """管理光学棱镜毛坯跨语采购检索的 SQLite WAL 连接、表结构初始化与状态统计。"""

    def __init__(self, db_path: Path) -> None:
        self.opt_db_path = Path(db_path)
        self.opt_db_path.parent.mkdir(parents=True, exist_ok=True)
        self._opt_conn: sqlite3.Connection = sqlite3.connect(
            str(self.opt_db_path),
            check_same_thread=False,
            timeout=15.0,
        )
        self._opt_conn.execute("PRAGMA journal_mode=WAL")
        self._opt_conn.execute("PRAGMA synchronous=NORMAL")
        self._opt_conn.execute("PRAGMA foreign_keys=ON")
        self._opt_conn.execute("PRAGMA busy_timeout=5000")
        self.initialize_opt_schema()

    @property
    def connection(self) -> sqlite3.Connection:
        return self._opt_conn

    def initialize_opt_schema(self, init_at: str = "2026-12-01T00:00:00Z") -> None:
        with self._opt_conn:
            for ddl_sql in _build_opt_schema_statements():
                self._opt_conn.execute(ddl_sql)
            for slot_name in OPT_EDITION_SLOTS:
                self._opt_conn.execute(
                    "INSERT OR IGNORE INTO opt_edition_ledger (opt_domain_slot, opt_generation, opt_updated_at) VALUES (?, ?, ?)",
                    (slot_name, 1, init_at),
                )

    def fetch_opt_counts(self) -> Dict[str, int]:
        """返回关键表当前记录数，用于健康检查与运维巡检。"""
        table_map = {
            "lexicon_rules": "opt_lexicon_rules",
            "blanks": "opt_active_blanks",
            "staged_rows": "opt_staged_blanks",
            "snapshots": "opt_catalog_snapshots",
            "restrictions": "opt_restriction_rules",
            "telemetry_points": "opt_telemetry_feed",
            "receipts": "opt_issued_receipts",
        }
        counts: Dict[str, int] = {}
        for label, tbl_name in table_map.items():
            row = self._opt_conn.execute(f"SELECT COUNT(1) FROM {tbl_name}").fetchone()
            counts[label] = int(row[0]) if row else 0
        return counts

    def read_opt_journal_mode(self) -> str:
        row = self._opt_conn.execute("PRAGMA journal_mode").fetchone()
        return str(row[0]).lower() if row else "unknown"

    def close(self) -> None:
        if self._opt_conn is not None:
            self._opt_conn.close()
