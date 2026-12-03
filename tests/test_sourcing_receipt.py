"""M7 询盘回执与词表锁版单元测试（覆盖 TRAP-26 / TRAP-35 / TRAP-53）。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from opticglass.db_store import OpticMeltLedger
from opticglass.seed_loader import load_opt_baseline_seed
from opticglass.multilingual_terms.service import OpticBlankLexiconService
from opticglass.glass_catalog.service import OpticBlankCatalogService
from opticglass.export_spec_gate.service import OpticBlankRestrictionService
from opticglass.crosslang_recall.service import OpticBlankRecallService
from opticglass.melt_batch_metrics.service import OpticBlankTelemetryService
from opticglass.prism_ranker.service import OpticBlankRankerService
from opticglass.sourcing_receipt.service import OpticBlankAuditService, OpticBlankStaleReceiptError


class TestOpticBlankAudit(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "opticglass.sqlite3"
        self.store = OpticMeltLedger(self.db_path)
        load_opt_baseline_seed(self.store.connection)
        self.lex = OpticBlankLexiconService(self.store.connection)
        self.cat = OpticBlankCatalogService(self.store.connection)
        self.rest = OpticBlankRestrictionService(self.store.connection)
        self.recall = OpticBlankRecallService()
        self.tel = OpticBlankTelemetryService(self.store.connection)
        self.ranker = OpticBlankRankerService(self.store.connection)
        self.svc = OpticBlankAuditService(self.store.connection)

    def tearDown(self) -> None:
        self.store.close()
        self._tmp.cleanup()

    def _issue_sample(self, export_path: Path | None = None):
        items = self.cat.list_opt_items()
        parsed = self.lex.parse_opt_request("N-BK7 棱镜 无铅", "2026-12-02T10:00:00Z")
        vis = self.rest.evaluate_opt_items(items, "2026-12-02T10:00:00Z", None)
        rec = self.recall.retrieve_opt_candidates(parsed, items, vis, "冕牌系")
        bundle = self.tel.resolve_opt_bundle(items, "2026-12-02T10:00:00Z")
        plan = self.ranker.rank_opt_candidates(rec, items, bundle, 5, "subj-audit", "layer_a", "2026-12-02T10:00:00Z")
        return self.svc.issue_opt_receipt(
            parsed, vis, plan, self.cat.current_opt_cat_gen(), bundle.opt_tel_gen, "2026-12-02T10:00:00Z", export_path
        )

    def test_atomic_receipt_export_and_reload(self) -> None:
        """TRAP-26: 原子 JSON 导出回执且重建数据库连接后可完整回读。"""
        out_file = Path(self._tmp.name) / "receipt_export.json"
        slip = self._issue_sample(export_path=out_file)
        self.assertTrue(out_file.is_file())
        exported = json.loads(out_file.read_text(encoding="utf-8"))
        self.assertEqual(exported["receipt_id"], slip.opt_receipt_id)
        reopened = OpticMeltLedger(self.db_path)
        try:
            reloaded = OpticBlankAuditService(reopened.connection).load_opt_receipt(slip.opt_receipt_id)
            self.assertIsNotNone(reloaded)
            self.assertEqual(reloaded.opt_edition_digest, slip.opt_edition_digest)
        finally:
            reopened.close()

    def test_stale_receipt_rejected_after_mutation(self) -> None:
        """TRAP-35: 上游词典变更推进世代后，沿用旧回执提交反馈立即触发陈旧异常。"""
        slip = self._issue_sample()
        self.lex.upsert_opt_rule(
            {
                "rule_id": "L-MUT-01",
                "source": "变更验证词",
                "canonical": "新版标准词",
                "priority": 12,
                "equiv_group": "grp-mut",
                "eff_start": "2026-01-01T00:00:00Z",
                "eff_end": "2027-01-01T00:00:00Z",
            },
            "2026-12-02T10:30:00Z",
        )
        chk = self.svc.verify_opt_receipt(slip.opt_receipt_id)
        self.assertFalse(chk.opt_valid)
        self.assertIn("lexicon", chk.opt_mismatched)
        with self.assertRaises(OpticBlankStaleReceiptError):
            self.svc.submit_opt_feedback(slip.opt_receipt_id, "stale-note", "2026-12-02T10:35:00Z")

    def test_edition_vector_propagation(self) -> None:
        """TRAP-53: 限制项更新推进 restriction 世代并反映在四维版本向量中。"""
        ed0 = self.svc.read_opt_editions()
        self.rest.set_opt_restriction(
            {
                "item_id": "OPT-1501",
                "reason": "OPT_PROP_TEST",
                "win_start": "2026-05-01T00:00:00Z",
                "win_end": "2026-12-31T00:00:00Z",
                "suspended": True,
            },
            "2026-12-02T10:20:00Z",
        )
        ed1 = self.svc.read_opt_editions()
        self.assertEqual(ed1.opt_res_g, ed0.opt_res_g + 1)

    def test_feedback_accepted_on_live_receipt(self) -> None:
        slip = self._issue_sample()
        res = self.svc.submit_opt_feedback(slip.opt_receipt_id, "confirm_ok", "2026-12-02T10:05:00Z")
        self.assertTrue(res["accepted"])
        self.assertEqual(res["feedback_count"], 1)

    def test_missing_receipt_returns_not_found(self) -> None:
        chk = self.svc.verify_opt_receipt("SRC-MISSING-000")
        self.assertFalse(chk.opt_valid)
        self.assertEqual(chk.opt_block_reason, "OPT_RECEIPT_NOT_FOUND")

    def test_receipt_digest_deterministic(self) -> None:
        s1 = self._issue_sample()
        s2 = self._issue_sample()
        self.assertEqual(s1.opt_edition_digest, s2.opt_edition_digest)
        self.assertEqual(s1.opt_receipt_id, s2.opt_receipt_id)


if __name__ == "__main__":
    unittest.main()
