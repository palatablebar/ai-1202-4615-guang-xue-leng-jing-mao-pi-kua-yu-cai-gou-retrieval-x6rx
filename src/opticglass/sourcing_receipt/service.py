import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, Optional

from opticglass.multilingual_terms.contracts import OpticBlankParsedQuery
from opticglass.export_spec_gate.contracts import OpticBlankVisibilitySnapshot
from opticglass.prism_ranker.contracts import OpticBlankRankingPlan
from opticglass.sourcing_receipt.contracts import OpticBlankEditionVector, OpticBlankReceiptCheck, SourcingSlip
from opticglass.sourcing_receipt.rfq_audit import (
    opt_atomic_write_json,
    opt_build_receipt_id,
    opt_compare_editions,
    opt_compute_edition_digest,
)


class OpticBlankStaleReceiptError(RuntimeError):
    def __init__(self, opt_chk: OpticBlankReceiptCheck) -> None:
        super().__init__(opt_chk.opt_block_reason)
        self.opt_check = opt_chk


class OpticBlankAuditService:
    def __init__(self, opt_conn: sqlite3.Connection) -> None:
        self._opt_conn = opt_conn

    def read_opt_editions(self) -> OpticBlankEditionVector:
        opt_rows = self._opt_conn.execute("SELECT opt_domain_slot, opt_generation FROM opt_edition_ledger").fetchall()
        opt_vals = {str(sl): int(gn) for sl, gn in opt_rows}
        return OpticBlankEditionVector(
            opt_lex_g=opt_vals.get("lexicon", 1),
            opt_cat_g=opt_vals.get("catalog", 1),
            opt_res_g=opt_vals.get("restriction", 1),
            opt_tel_g=opt_vals.get("telemetry", 1),
        )

    def issue_opt_receipt(
        self,
        opt_parsed: OpticBlankParsedQuery,
        opt_vis: OpticBlankVisibilitySnapshot,
        opt_plan: OpticBlankRankingPlan,
        opt_cat_gen: int,
        opt_tel_gen: int,
        opt_at: str,
        opt_export: Optional[Path] = None,
    ) -> SourcingSlip:
        opt_editions = OpticBlankEditionVector(
            opt_lex_g=opt_parsed.opt_lex_gen,
            opt_cat_g=opt_cat_gen,
            opt_res_g=opt_vis.opt_rest_gen,
            opt_tel_g=opt_tel_gen,
        )
        opt_iids = tuple(e.blank_id for e in opt_plan.opt_entries)
        opt_dig = opt_compute_edition_digest(opt_editions, opt_iids, opt_plan.opt_outcome_code)
        opt_rid = opt_build_receipt_id(opt_at, opt_parsed.blank_query, opt_dig)
        with self._opt_conn:
            self._opt_conn.execute(
                "INSERT OR REPLACE INTO opt_issued_receipts "
                "(opt_receipt_id, opt_issued_at, opt_query_text, opt_outcome_code, opt_editions_json, opt_edition_digest, opt_result_ids_json, opt_feedback_cnt) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, COALESCE((SELECT opt_feedback_cnt FROM opt_issued_receipts WHERE opt_receipt_id = ?), 0))",
                (
                    opt_rid,
                    opt_at,
                    opt_parsed.blank_query,
                    opt_plan.opt_outcome_code,
                    json.dumps(opt_editions.serialize_opt_editions(), sort_keys=True),
                    opt_dig,
                    json.dumps(list(opt_iids), ensure_ascii=False),
                    opt_rid,
                ),
            )
        opt_slip = SourcingSlip(
            opt_receipt_id=opt_rid,
            opt_issued_at=opt_at,
            opt_query_text=opt_parsed.blank_query,
            opt_outcome_code=opt_plan.opt_outcome_code,
            opt_editions=opt_editions,
            opt_edition_digest=opt_dig,
            opt_item_ids=opt_iids,
            opt_feedback_cnt=0,
        )
        if opt_export is not None:
            opt_atomic_write_json(opt_export, opt_slip.serialize_opt_receipt())
        return opt_slip

    def load_opt_receipt(self, opt_receipt_id: str) -> Optional[SourcingSlip]:
        opt_row = self._opt_conn.execute(
            "SELECT opt_receipt_id, opt_issued_at, opt_query_text, opt_outcome_code, opt_editions_json, opt_edition_digest, opt_result_ids_json, opt_feedback_cnt "
            "FROM opt_issued_receipts WHERE opt_receipt_id = ?",
            (opt_receipt_id,),
        ).fetchone()
        if opt_row is None:
            return None
        opt_ed = json.loads(opt_row[4])
        return SourcingSlip(
            opt_receipt_id=opt_row[0],
            opt_issued_at=opt_row[1],
            opt_query_text=opt_row[2],
            opt_outcome_code=opt_row[3],
            opt_editions=OpticBlankEditionVector(
                opt_lex_g=int(opt_ed["lexicon"]),
                opt_cat_g=int(opt_ed["catalog"]),
                opt_res_g=int(opt_ed["restriction"]),
                opt_tel_g=int(opt_ed["telemetry"]),
            ),
            opt_edition_digest=opt_row[5],
            opt_item_ids=tuple(json.loads(opt_row[6])),
            opt_feedback_cnt=int(opt_row[7]),
        )

    def verify_opt_receipt(self, opt_receipt_id: str) -> OpticBlankReceiptCheck:
        opt_slip = self.load_opt_receipt(opt_receipt_id)
        if opt_slip is None:
            return OpticBlankReceiptCheck(opt_receipt_id=opt_receipt_id, opt_valid=False, opt_block_reason="OPT_RECEIPT_NOT_FOUND")
        opt_live = self.read_opt_editions()
        return opt_compare_editions(opt_receipt_id, opt_slip.opt_editions, opt_live)

    def submit_opt_feedback(self, opt_receipt_id: str, opt_note: str, opt_at: str) -> Dict[str, Any]:
        opt_chk = self.verify_opt_receipt(opt_receipt_id)
        if not opt_chk.opt_valid:
            raise OpticBlankStaleReceiptError(opt_chk)
        with self._opt_conn:
            self._opt_conn.execute(
                "UPDATE opt_issued_receipts SET opt_feedback_cnt = opt_feedback_cnt + 1 WHERE opt_receipt_id = ?",
                (opt_receipt_id,),
            )
            self._opt_conn.execute(
                "INSERT INTO opt_runtime_state (opt_state_key, opt_state_json, opt_updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(opt_state_key) DO UPDATE SET opt_state_json=excluded.opt_state_json, opt_updated_at=excluded.opt_updated_at",
                (f"opt_fb:{opt_receipt_id}", json.dumps({"note": opt_note, "at": opt_at}, ensure_ascii=False), opt_at),
            )
        opt_upd = self.load_opt_receipt(opt_receipt_id)
        return {
            "receipt_id": opt_receipt_id,
            "accepted": True,
            "feedback_count": opt_upd.opt_feedback_cnt if opt_upd else 1,
            "live_editions": opt_chk.opt_live_ed,
        }
