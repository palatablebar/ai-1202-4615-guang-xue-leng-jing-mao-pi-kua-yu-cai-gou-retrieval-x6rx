import json
import sqlite3
from typing import Any, Dict, List, Optional, Sequence

from opticglass.glass_catalog.contracts import OpticBlankCatalogItem
from opticglass.export_spec_gate.contracts import (
    OpticBlankAccessGrant,
    OpticBlankRestrictionRule,
    OpticBlankVisibilitySnapshot,
)
from opticglass.export_spec_gate.rohs_guard import opt_evaluate_visibility


class OpticBlankRestrictionService:
    def __init__(self, opt_conn: sqlite3.Connection) -> None:
        self._opt_conn = opt_conn

    def current_opt_rest_gen(self) -> int:
        opt_row = self._opt_conn.execute(
            "SELECT opt_generation FROM opt_edition_ledger WHERE opt_domain_slot = ?",
            ("restriction",),
        ).fetchone()
        return int(opt_row[0]) if opt_row else 1

    def list_opt_restrictions(self) -> List[OpticBlankRestrictionRule]:
        opt_rows = self._opt_conn.execute(
            "SELECT blank_id, opt_block_reason, opt_win_start, opt_win_end, opt_is_blocked "
            "FROM opt_restriction_rules ORDER BY blank_id ASC, opt_win_start ASC"
        ).fetchall()
        return [
            OpticBlankRestrictionRule(
                blank_id=r[0],
                opt_block_reason=r[1],
                opt_win_start=r[2],
                opt_win_end=r[3],
                opt_is_blocked=bool(r[4]),
            )
            for r in opt_rows
        ]

    def set_opt_restriction(self, opt_payload: Dict[str, Any], opt_at: str) -> Dict[str, Any]:
        opt_tid = str(opt_payload.get("blank_id", opt_payload.get("item_id", ""))).strip()
        opt_rc = str(opt_payload.get("reason", opt_payload.get("reason_code", "OPT_MANUAL_HOLD"))).strip()
        opt_ws = str(opt_payload.get("win_start", "2026-01-01T00:00:00Z")).strip()
        opt_we = str(opt_payload.get("win_end", "2027-01-01T00:00:00Z")).strip()
        opt_sp = bool(opt_payload.get("suspended", True))
        if not opt_tid or opt_we <= opt_ws:
            raise ValueError("OPT_INVALID_RESTRICTION")
        with self._opt_conn:
            self._opt_conn.execute(
                "INSERT INTO opt_restriction_rules (blank_id, opt_block_reason, opt_win_start, opt_win_end, opt_is_blocked) "
                "VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(blank_id, opt_win_start) DO UPDATE SET "
                "opt_block_reason=excluded.opt_block_reason, opt_win_end=excluded.opt_win_end, opt_is_blocked=excluded.opt_is_blocked",
                (opt_tid, opt_rc, opt_ws, opt_we, 1 if opt_sp else 0),
            )
            self._opt_conn.execute(
                "UPDATE opt_edition_ledger SET opt_generation = opt_generation + 1, opt_updated_at = ? WHERE opt_domain_slot = ?",
                (opt_at, "restriction"),
            )
        return {"blank_id": opt_tid, "suspended": opt_sp, "restriction_generation": self.current_opt_rest_gen()}

    def upsert_opt_grant(self, opt_payload: Dict[str, Any], opt_at: str) -> Dict[str, Any]:
        opt_uid = str(opt_payload.get("user_id", "")).strip()
        opt_ten = str(opt_payload.get("tenant", "")).strip()
        opt_rol = str(opt_payload.get("role", "")).strip()
        opt_ws = str(opt_payload.get("win_start", "2026-01-01T00:00:00Z")).strip()
        opt_we = str(opt_payload.get("win_end", "2027-01-01T00:00:00Z")).strip()
        opt_rev = bool(opt_payload.get("revoked", False))
        if not opt_uid or opt_we <= opt_ws:
            raise ValueError("OPT_INVALID_GRANT")
        opt_k = f"opt_grant:{opt_uid}"
        opt_doc = json.dumps(
            {"user_id": opt_uid, "tenant": opt_ten, "role": opt_rol, "win_start": opt_ws, "win_end": opt_we, "revoked": opt_rev},
            ensure_ascii=False,
        )
        with self._opt_conn:
            self._opt_conn.execute(
                "INSERT INTO opt_runtime_state (opt_state_key, opt_state_json, opt_updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(opt_state_key) DO UPDATE SET opt_state_json=excluded.opt_state_json, opt_updated_at=excluded.opt_updated_at",
                (opt_k, opt_doc, opt_at),
            )
            self._opt_conn.execute(
                "UPDATE opt_edition_ledger SET opt_generation = opt_generation + 1, opt_updated_at = ? WHERE opt_domain_slot = ?",
                (opt_at, "restriction"),
            )
        return {"user_id": opt_uid, "revoked": opt_rev, "restriction_generation": self.current_opt_rest_gen()}

    def get_opt_grant(self, opt_uid: Optional[str]) -> Optional[OpticBlankAccessGrant]:
        if not opt_uid:
            return None
        opt_row = self._opt_conn.execute(
            "SELECT opt_state_json FROM opt_runtime_state WHERE opt_state_key = ?",
            (f"opt_grant:{opt_uid}",),
        ).fetchone()
        if opt_row is None:
            return None
        opt_d = json.loads(opt_row[0])
        return OpticBlankAccessGrant(
            opt_user_id=str(opt_d["user_id"]),
            opt_tenant=str(opt_d["tenant"]),
            opt_role=str(opt_d["role"]),
            opt_win_start=str(opt_d["win_start"]),
            opt_win_end=str(opt_d["win_end"]),
            opt_revoked=bool(opt_d["revoked"]),
        )

    def evaluate_opt_items(
        self,
        glass_blanks: Sequence[OpticBlankCatalogItem],
        opt_at: str,
        opt_uid: Optional[str] = None,
    ) -> OpticBlankVisibilitySnapshot:
        opt_gr = self.get_opt_grant(opt_uid)
        opt_vids, opt_blk, opt_am, opt_mr = opt_evaluate_visibility(
            glass_blanks, self.list_opt_restrictions(), opt_at, opt_grant=opt_gr
        )
        return OpticBlankVisibilitySnapshot(
            opt_rest_gen=self.current_opt_rest_gen(),
            opt_visible_ids=tuple(opt_vids),
            opt_blocked=tuple(opt_blk),
            opt_all_masked=opt_am,
            opt_mask_reason=opt_mr,
        )
