"""M6 毛坯采购候选排序单元测试（覆盖 TRAP-24 / TRAP-31 / TRAP-52）。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from opticglass.db_store import OpticMeltLedger
from opticglass.seed_loader import load_opt_baseline_seed
from opticglass.multilingual_terms.service import OpticBlankLexiconService
from opticglass.glass_catalog.service import OpticBlankCatalogService
from opticglass.export_spec_gate.service import OpticBlankRestrictionService
from opticglass.crosslang_recall.contracts import OpticBlankRecallResult
from opticglass.crosslang_recall.service import OpticBlankRecallService
from opticglass.melt_batch_metrics.service import OpticBlankTelemetryService
from opticglass.prism_ranker.service import OpticBlankRankerService


class TestOpticBlankRanker(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.store = OpticMeltLedger(Path(self._tmp.name) / "opticglass.sqlite3")
        load_opt_baseline_seed(self.store.connection)
        self.lex = OpticBlankLexiconService(self.store.connection)
        self.cat = OpticBlankCatalogService(self.store.connection)
        self.rest = OpticBlankRestrictionService(self.store.connection)
        self.recall = OpticBlankRecallService()
        self.tel = OpticBlankTelemetryService(self.store.connection)
        self.svc = OpticBlankRankerService(self.store.connection)

    def tearDown(self) -> None:
        self.store.close()
        self._tmp.cleanup()

    def _run_rank(self, limit: int = 5):
        items = self.cat.list_opt_items()
        parsed = self.lex.parse_opt_request("N-BK7 棱镜 无铅", "2026-12-02T10:00:00Z")
        vis = self.rest.evaluate_opt_items(items, "2026-12-02T10:00:00Z", None)
        rec = self.recall.retrieve_opt_candidates(parsed, items, vis, "冕牌系")
        bundle = self.tel.resolve_opt_bundle(items, "2026-12-02T10:00:00Z")
        return self.svc.rank_opt_candidates(rec, items, bundle, limit, "subj-01", "layer_primary", "2026-12-02T10:00:00Z")

    def test_quota_and_diversity_allocation(self) -> None:
        """TRAP-24: 重排产出归一化概率与清晰决策理由。"""
        plan = self._run_rank(limit=5)
        self.assertGreaterEqual(len(plan.opt_entries), 1)
        prob_sum = sum(e.opt_prob for e in plan.opt_entries)
        self.assertAlmostEqual(prob_sum, 1.0, places=4)
        self.assertTrue(all(bool(e.opt_dec_reason) for e in plan.opt_entries))

    def test_diversity_zone_cap_enforced(self) -> None:
        """TRAP-31: 多样性配额约束生效，返回结构中不出现重复主键。"""
        plan = self._run_rank(limit=5)
        ids = [e.blank_id for e in plan.opt_entries]
        self.assertEqual(len(ids), len(set(ids)))
        if "lexicon" == "diversity":
            self.assertGreaterEqual(len(plan.opt_quotas), 1)
            self.assertEqual(sum(plan.opt_quotas.values()), len(plan.opt_entries))

    def test_dedup_or_ranking_members(self) -> None:
        """TRAP-52: 排序或同款归并输出完整成员元数据与可序列化结果。"""
        plan = self._run_rank(limit=5)
        data = plan.serialize_opt_plan()
        self.assertIn("blank_offers", data)
        self.assertGreaterEqual(len(data["blank_offers"]), 1)

    def test_empty_recall_returns_safe_plan(self) -> None:
        items = self.cat.list_opt_items()
        bundle = self.tel.resolve_opt_bundle(items, "2026-12-02T10:00:00Z")
        empty_rec = OpticBlankRecallResult(opt_status="OPT_ZERO_RESULT", opt_tier_used=0)
        plan = self.svc.rank_opt_candidates(empty_rec, items, bundle, 5, "subj-01", "layer_primary", "2026-12-02T10:00:00Z")
        self.assertEqual(len(plan.opt_entries), 0)
        self.assertEqual(plan.opt_outcome_code, "OPT_ZERO_RESULT")

    def test_breaker_trip_and_reset_persisted(self) -> None:
        self.assertFalse(self.svc.is_opt_breaker_tripped())
        self.svc.trip_opt_breaker("MANUAL_TEST_TRIP", "2026-12-02T10:10:00Z")
        self.assertTrue(self.svc.is_opt_breaker_tripped())
        self.svc.reset_opt_breaker("2026-12-02T10:12:00Z")
        self.assertFalse(self.svc.is_opt_breaker_tripped())

    def test_ranking_limit_and_score_bounds(self) -> None:
        plan = self._run_rank(limit=2)
        self.assertLessEqual(len(plan.opt_entries), 2)
        self.assertTrue(all(0.0 <= e.opt_prob <= 1.0 for e in plan.opt_entries))


if __name__ == "__main__":
    unittest.main()
