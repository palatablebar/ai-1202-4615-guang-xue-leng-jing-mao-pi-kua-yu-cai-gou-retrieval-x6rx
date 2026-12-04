import json
import sqlite3
from typing import Any, Dict, Optional, Sequence

from opticglass.glass_catalog.contracts import OpticBlankCatalogItem
from opticglass.crosslang_recall.contracts import OpticBlankRecallResult
from opticglass.melt_batch_metrics.contracts import OpticBlankSignalBundle
from opticglass.prism_ranker.contracts import OpticBlankRankingPlan
from opticglass.prism_ranker.optical_rank import opt_select_entries
from opticglass.prism_ranker.tolerance_gate import opt_parse_tolerance_limit


class OpticBlankRankerService:
    def __init__(self, opt_conn: Optional[sqlite3.Connection] = None) -> None:
        self._opt_conn = opt_conn

    def is_opt_breaker_tripped(self) -> bool:
        if self._opt_conn is None:
            return False
        opt_row = self._opt_conn.execute(
            "SELECT opt_state_json FROM opt_runtime_state WHERE opt_state_key = ?",
            ("opt_experiment_breaker",),
        ).fetchone()
        return bool(json.loads(opt_row[0]).get("tripped", False)) if opt_row else False

    def trip_opt_breaker(self, opt_rsn: str, opt_at: str) -> Dict[str, Any]:
        if self._opt_conn is None:
            return {"tripped": True, "reason": opt_rsn}
        opt_doc = json.dumps({"tripped": True, "reason": opt_rsn}, ensure_ascii=False)
        with self._opt_conn:
            self._opt_conn.execute(
                "INSERT INTO opt_runtime_state (opt_state_key, opt_state_json, opt_updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(opt_state_key) DO UPDATE SET opt_state_json=excluded.opt_state_json, opt_updated_at=excluded.opt_updated_at",
                ("opt_experiment_breaker", opt_doc, opt_at),
            )
            self._opt_conn.execute(
                "UPDATE opt_edition_ledger SET opt_generation = opt_generation + 1, opt_updated_at = ? WHERE opt_domain_slot = ?",
                (opt_at, "restriction"),
            )
        return {"tripped": True, "reason": opt_rsn}

    def reset_opt_breaker(self, opt_at: str) -> Dict[str, Any]:
        if self._opt_conn is None:
            return {"tripped": False}
        opt_doc = json.dumps({"tripped": False, "reason": ""}, ensure_ascii=False)
        with self._opt_conn:
            self._opt_conn.execute(
                "INSERT INTO opt_runtime_state (opt_state_key, opt_state_json, opt_updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(opt_state_key) DO UPDATE SET opt_state_json=excluded.opt_state_json, opt_updated_at=excluded.opt_updated_at",
                ("opt_experiment_breaker", opt_doc, opt_at),
            )
        return {"tripped": False}

    def rank_opt_candidates(
        self,
        opt_rec: OpticBlankRecallResult,
        glass_blanks: Sequence[OpticBlankCatalogItem],
        opt_bundle: OpticBlankSignalBundle,
        opt_limit: int = 5,
        opt_subj: str = "",
        opt_layer: str = "",
        opt_at: str = "2026-12-02T10:00:00Z",
        opt_tol_limit: Optional[float] = None,
        opt_tol_unit: str = "ppm",
        opt_query_text: str = "",
    ) -> OpticBlankRankingPlan:
        if not opt_rec.opt_hits:
            opt_ref = "OPT_REFUSED_NO_AUTHORIZED_EVIDENCE" if "lexicon" == "dialog_rag" else ""
            return OpticBlankRankingPlan(opt_outcome_code=opt_rec.opt_status, opt_entries=(), opt_answer=opt_ref)
        opt_limit_ppm = opt_parse_tolerance_limit(opt_tol_limit, opt_tol_unit, opt_query_text)
        opt_imap = {it.blank_id: it for it in glass_blanks}
        opt_ents, opt_rejected = opt_select_entries(
            opt_rec.opt_hits,
            opt_imap,
            opt_bundle.opt_signals,
            opt_limit=opt_limit,
            opt_tol_limit_ppm=opt_limit_ppm,
        )
        opt_pending_ids = tuple(
            sorted(
                {
                    bid
                    for bid, sig in opt_bundle.opt_signals.items()
                    if sig.opt_pending_reading and bid in {h.blank_id for h in opt_rec.opt_hits}
                }
            )
        )
        opt_status = opt_rec.opt_status
        if opt_rejected and opt_status == "OPT_OK":
            opt_status = "OPT_OK_WITH_TOLERANCE_REJECTIONS"
        return OpticBlankRankingPlan(
            opt_outcome_code=opt_status,
            opt_entries=tuple(opt_ents),
            opt_tol_limit_ppm=opt_limit_ppm,
            opt_tol_limit_unit="ppm",
            opt_tol_rejected=tuple(opt_rejected),
            opt_pending_recheck_ids=opt_pending_ids,
        )
