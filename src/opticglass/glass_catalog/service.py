import json
import sqlite3
from typing import Any, Dict, List, Sequence

from opticglass.glass_catalog.contracts import OpticBlankCatalogItem, OpticBlankEditionRecord, OpticBlankStageSummary
from opticglass.glass_catalog.melt_editions import (
    opt_deserialize_catalog,
    opt_serialize_catalog,
    opt_validate_stage_rows,
)


class OpticBlankCatalogConflictError(RuntimeError):
    pass


class OpticBlankCatalogService:
    def __init__(self, opt_conn: sqlite3.Connection) -> None:
        self._opt_conn = opt_conn

    def current_opt_cat_gen(self) -> int:
        opt_row = self._opt_conn.execute(
            "SELECT opt_generation FROM opt_edition_ledger WHERE opt_domain_slot = ?",
            ("catalog",),
        ).fetchone()
        return int(opt_row[0]) if opt_row else 1

    def list_opt_items(self) -> List[OpticBlankCatalogItem]:
        opt_rows = self._opt_conn.execute(
            "SELECT blank_id, blank_title, glass_series, blank_code, blank_tags_json, refractive_tol, "
            "opt_base_score, blank_exp_pos, blank_is_new, opt_win_start, opt_win_end, blank_meta_json "
            "FROM opt_active_blanks ORDER BY blank_id ASC"
        ).fetchall()
        return [
            OpticBlankCatalogItem(
                blank_id=r[0],
                blank_title=r[1],
                glass_series=r[2],
                blank_code=r[3],
                opt_tags=tuple(json.loads(r[4])),
                refractive_tol=float(r[5]),
                opt_base_score=float(r[6]),
                blank_exp_pos=int(r[7]),
                blank_is_new=bool(r[8]),
                opt_win_start=r[9],
                opt_win_end=r[10],
                opt_meta=json.loads(r[11]),
            )
            for r in opt_rows
        ]

    def stage_opt_batch(self, opt_batch_id: str, opt_rows: Sequence[Dict[str, Any]], opt_at: str) -> OpticBlankStageSummary:
        opt_bid = opt_batch_id.strip()
        if not opt_bid:
            raise ValueError("OPT_EMPTY_BATCH_ID")
        opt_ok, opt_bad = opt_validate_stage_rows(opt_rows)
        with self._opt_conn:
            self._opt_conn.execute("DELETE FROM opt_staged_blanks WHERE opt_batch_id = ?", (opt_bid,))
            for glass_blank in opt_ok:
                self._opt_conn.execute(
                    "INSERT INTO opt_staged_blanks (opt_batch_id, blank_id, opt_snapshot_json, opt_updated_at) "
                    "VALUES (?, ?, ?, ?)",
                    (opt_bid, glass_blank.blank_id, json.dumps(glass_blank.serialize_opt_item(), ensure_ascii=False), opt_at),
                )
        return OpticBlankStageSummary(opt_batch_id=opt_bid, opt_accepted_n=len(opt_ok), opt_rejected_rows=tuple(opt_bad))

    def _save_opt_snapshot(self, opt_gen: int, opt_act: str, opt_at: str) -> OpticBlankEditionRecord:
        opt_cur = self.list_opt_items()
        opt_blob = opt_serialize_catalog(opt_cur)
        self._opt_conn.execute(
            "INSERT OR REPLACE INTO opt_catalog_snapshots (opt_generation, opt_source_action, opt_updated_at, opt_snapshot_json) "
            "VALUES (?, ?, ?, ?)",
            (opt_gen, opt_act, opt_at, opt_blob),
        )
        return OpticBlankEditionRecord(opt_generation=opt_gen, opt_item_n=len(opt_cur), opt_source_action=opt_act, opt_pub_at=opt_at)

    def _upsert_opt_row(self, glass_blank: OpticBlankCatalogItem) -> None:
        self._opt_conn.execute(
            "INSERT INTO opt_active_blanks "
            "(blank_id, blank_title, glass_series, blank_code, blank_tags_json, refractive_tol, "
            "opt_base_score, blank_exp_pos, blank_is_new, opt_win_start, opt_win_end, blank_meta_json) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(blank_id) DO UPDATE SET "
            "blank_title=excluded.blank_title, glass_series=excluded.glass_series, blank_code=excluded.blank_code, "
            "blank_tags_json=excluded.blank_tags_json, refractive_tol=excluded.refractive_tol, "
            "opt_base_score=excluded.opt_base_score, blank_exp_pos=excluded.blank_exp_pos, "
            "blank_is_new=excluded.blank_is_new, opt_win_start=excluded.opt_win_start, "
            "opt_win_end=excluded.opt_win_end, blank_meta_json=excluded.blank_meta_json",
            (
                glass_blank.blank_id,
                glass_blank.blank_title,
                glass_blank.glass_series,
                glass_blank.blank_code,
                json.dumps(list(glass_blank.opt_tags), ensure_ascii=False),
                glass_blank.refractive_tol,
                glass_blank.opt_base_score,
                glass_blank.blank_exp_pos,
                1 if glass_blank.blank_is_new else 0,
                glass_blank.opt_win_start,
                glass_blank.opt_win_end,
                json.dumps(glass_blank.opt_meta, ensure_ascii=False),
            ),
        )

    def publish_opt_batch(self, opt_batch_id: str, opt_exp_gen: int, opt_at: str) -> OpticBlankEditionRecord:
        opt_live = self.current_opt_cat_gen()
        if int(opt_exp_gen) != opt_live:
            raise OpticBlankCatalogConflictError(f"OPT_STALE_GENERATION: expected={opt_exp_gen} live={opt_live}")
        opt_staged = self._opt_conn.execute(
            "SELECT opt_snapshot_json FROM opt_staged_blanks WHERE opt_batch_id = ? ORDER BY blank_id ASC",
            (opt_batch_id,),
        ).fetchall()
        if not opt_staged:
            raise ValueError(f"OPT_EMPTY_STAGE_BATCH: {opt_batch_id}")
        with self._opt_conn:
            opt_has = self._opt_conn.execute("SELECT 1 FROM opt_catalog_snapshots WHERE opt_generation = ?", (opt_live,)).fetchone()
            if opt_has is None:
                self._save_opt_snapshot(opt_live, "baseline", opt_at)
            for (opt_pstr,) in opt_staged:
                glass_blank = opt_deserialize_catalog("[" + opt_pstr + "]")[0]
                self._upsert_opt_row(glass_blank)
            self._opt_conn.execute("DELETE FROM opt_staged_blanks WHERE opt_batch_id = ?", (opt_batch_id,))
            opt_next = opt_live + 1
            self._opt_conn.execute(
                "UPDATE opt_edition_ledger SET opt_generation = ?, opt_updated_at = ? WHERE opt_domain_slot = ?",
                (opt_next, opt_at, "catalog"),
            )
            return self._save_opt_snapshot(opt_next, f"publish:{opt_batch_id}", opt_at)

    def restore_opt_generation(self, opt_target_gen: int, opt_exp_gen: int, opt_at: str) -> OpticBlankEditionRecord:
        opt_live = self.current_opt_cat_gen()
        if int(opt_exp_gen) != opt_live:
            raise OpticBlankCatalogConflictError(f"OPT_STALE_GENERATION: expected={opt_exp_gen} live={opt_live}")
        opt_snap = self._opt_conn.execute(
            "SELECT opt_snapshot_json FROM opt_catalog_snapshots WHERE opt_generation = ?",
            (int(opt_target_gen),),
        ).fetchone()
        if opt_snap is None:
            raise ValueError(f"OPT_UNKNOWN_SNAPSHOT: {opt_target_gen}")
        glass_blanks = opt_deserialize_catalog(opt_snap[0])
        with self._opt_conn:
            self._opt_conn.execute("DELETE FROM opt_active_blanks")
            for glass_blank in glass_blanks:
                self._upsert_opt_row(glass_blank)
            opt_next = opt_live + 1
            self._opt_conn.execute(
                "UPDATE opt_edition_ledger SET opt_generation = ?, opt_updated_at = ? WHERE opt_domain_slot = ?",
                (opt_next, opt_at, "catalog"),
            )
            return self._save_opt_snapshot(opt_next, f"restore:{opt_target_gen}", opt_at)
