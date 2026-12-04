"""光学棱镜毛坯跨语采购检索主业务编排管道：串联 7 个独立子包并维护四维版本同步。"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from opticglass.db_store import OpticMeltLedger
from opticglass.multilingual_terms.service import OpticBlankLexiconService
from opticglass.glass_catalog.service import OpticBlankCatalogConflictError, OpticBlankCatalogService
from opticglass.export_spec_gate.service import OpticBlankRestrictionService
from opticglass.crosslang_recall.service import OpticBlankRecallService
from opticglass.melt_batch_metrics.service import OpticBlankTelemetryService
from opticglass.prism_ranker.service import OpticBlankRankerService
from opticglass.sourcing_receipt.service import OpticBlankAuditService, OpticBlankStaleReceiptError


class BlankSourcePipeline:
    """负责光学棱镜毛坯跨语采购检索的在线检索、暂存发布、回滚、禁售更新与回执核验。"""

    def __init__(self, store: OpticMeltLedger) -> None:
        self.opt_store = store
        self.opt_lock = threading.RLock()
        conn = store.connection
        self.opt_lexicon = OpticBlankLexiconService(conn)
        self.opt_catalog = OpticBlankCatalogService(conn)
        self.opt_restriction = OpticBlankRestrictionService(conn)
        self.opt_recall = OpticBlankRecallService()
        self.opt_telemetry = OpticBlankTelemetryService(conn)
        self.opt_ranker = OpticBlankRankerService(conn)
        self.opt_audit = OpticBlankAuditService(conn)

    def read_opt_status(self) -> Dict[str, Any]:
        """汇总数据库模式、表记录数、四维世代与熔断状态。"""
        with self.opt_lock:
            editions = self.opt_audit.read_opt_editions()
            return {
                "service": "opticglass",
                "title": "光学棱镜毛坯跨语采购检索",
                "mode": "lexicon",
                "db_path": str(self.opt_store.opt_db_path),
                "journal_mode": self.opt_store.read_opt_journal_mode(),
                "editions": editions.serialize_opt_editions(),
                "active_schema": self.opt_telemetry.active_opt_schema(),
                "breaker_tripped": self.opt_ranker.is_opt_breaker_tripped(),
                "counts": self.opt_store.fetch_opt_counts(),
            }

    def execute_opt_query(
        self,
        query_text: str,
        at: str = "2026-12-02T10:00:00Z",
        zone: str = "",
        limit: int = 5,
        user_id: Optional[str] = None,
        subject_id: str = "",
        layer: str = "",
        history: Optional[Sequence[str]] = None,
        export_receipt_path: Optional[Path] = None,
        tol_limit: Optional[float] = None,
        tol_unit: str = "ppm",
    ) -> Dict[str, Any]:
        """执行从词典解析、禁售过滤、双路召回、双时点遥测到重排与回执签发的完整链路。"""
        with self.opt_lock:
            parsed = self.opt_lexicon.parse_opt_request(
                query_text,
                at,
                history,
            )
            items = self.opt_catalog.list_opt_items()
            cat_gen = self.opt_catalog.current_opt_cat_gen()
            visibility = self.opt_restriction.evaluate_opt_items(
                items,
                at,
                user_id,
            )
            recall_res = self.opt_recall.retrieve_opt_candidates(
                parsed,
                items,
                visibility,
                zone,
            )
            # 遥测解析仅接收当前可见料号：禁运批读数被隔离，不参与标准化与排位
            bundle = self.opt_telemetry.resolve_opt_bundle(
                items,
                at,
                opt_visible_ids=visibility.opt_visible_ids,
            )
            plan = self.opt_ranker.rank_opt_candidates(
                recall_res,
                items,
                bundle,
                limit,
                subject_id,
                layer,
                at,
                opt_tol_limit=tol_limit,
                opt_tol_unit=tol_unit,
                opt_query_text=query_text,
            )
            slip = self.opt_audit.issue_opt_receipt(
                parsed,
                visibility,
                plan,
                cat_gen,
                bundle.opt_tel_gen,
                at,
                export_receipt_path,
            )
            plan_data = plan.serialize_opt_plan()
            return {
                "service": "opticglass",
                "evaluated_at": at,
                "outcome_code": plan_data["outcome_code"],
                "blank_offers": plan_data["blank_offers"],
                "quota_allocation": plan_data["quota_allocation"],
                "experiment_arm": plan_data["experiment_arm"],
                "breaker_tripped": plan_data["breaker_tripped"],
                "breaker_reason": plan_data["breaker_reason"],
                "grounded_answer": plan_data["grounded_answer"],
                "inquiry_tolerance_limit": plan_data["inquiry_tolerance_limit"],
                "tolerance_rejected": plan_data["tolerance_rejected"],
                "pending_recheck_blank_ids": plan_data["pending_recheck_blank_ids"],
                "query_analysis": parsed.serialize_opt_query(),
                "visibility": visibility.serialize_opt_visibility(),
                "recall": recall_res.serialize_opt_recall(),
                "telemetry": bundle.serialize_opt_bundle(),
                "receipt": slip.serialize_opt_receipt(),
            }

    def upsert_opt_lexicon_rule(self, payload: Dict[str, Any], at: str) -> Dict[str, Any]:
        with self.opt_lock:
            return self.opt_lexicon.upsert_opt_rule(payload, at)

    def list_opt_lexicon_rules(self) -> List[Dict[str, Any]]:
        with self.opt_lock:
            return [r.serialize_opt_rule() for r in self.opt_lexicon.list_opt_rules()]

    def stage_opt_catalog_batch(
        self,
        batch_id: str,
        rows: Sequence[Dict[str, Any]],
        at: str,
    ) -> Dict[str, Any]:
        with self.opt_lock:
            summary = self.opt_catalog.stage_opt_batch(batch_id, rows, at)
            return summary.serialize_opt_stage()

    def publish_opt_catalog_batch(
        self,
        batch_id: str,
        expected_generation: int,
        at: str,
    ) -> Dict[str, Any]:
        with self.opt_lock:
            edition = self.opt_catalog.publish_opt_batch(batch_id, expected_generation, at)
            return edition.serialize_opt_edition()

    def restore_opt_catalog_generation(
        self,
        target_generation: int,
        expected_generation: int,
        at: str,
    ) -> Dict[str, Any]:
        with self.opt_lock:
            edition = self.opt_catalog.restore_opt_generation(target_generation, expected_generation, at)
            return edition.serialize_opt_edition()

    def list_opt_catalog_items(self) -> List[Dict[str, Any]]:
        with self.opt_lock:
            return [it.serialize_opt_item() for it in self.opt_catalog.list_opt_items()]

    def set_opt_restriction(self, payload: Dict[str, Any], at: str) -> Dict[str, Any]:
        with self.opt_lock:
            return self.opt_restriction.set_opt_restriction(payload, at)

    def upsert_opt_grant(self, payload: Dict[str, Any], at: str) -> Dict[str, Any]:
        with self.opt_lock:
            return self.opt_restriction.upsert_opt_grant(payload, at)

    def ingest_opt_telemetry(self, payload: Dict[str, Any], at: str) -> Dict[str, Any]:
        with self.opt_lock:
            return self.opt_telemetry.ingest_opt_point(payload, at)

    def trip_opt_breaker(self, reason: str, at: str) -> Dict[str, Any]:
        with self.opt_lock:
            return self.opt_ranker.trip_opt_breaker(reason, at)

    def reset_opt_breaker(self, at: str) -> Dict[str, Any]:
        with self.opt_lock:
            return self.opt_ranker.reset_opt_breaker(at)

    def verify_opt_receipt(self, receipt_id: str) -> Dict[str, Any]:
        with self.opt_lock:
            chk = self.opt_audit.verify_opt_receipt(receipt_id)
            return chk.serialize_opt_check()

    def submit_opt_feedback(self, receipt_id: str, note: str, at: str) -> Dict[str, Any]:
        with self.opt_lock:
            return self.opt_audit.submit_opt_feedback(receipt_id, note, at)


OpticBlankPipelineConflictError = OpticBlankCatalogConflictError
OpticBlankPipelineStaleReceiptError = OpticBlankStaleReceiptError
