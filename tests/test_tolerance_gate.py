"""采购清单折射率公差门限与证据链测试。

覆盖本轮采购清单增强：
- TRAP-60 每个料号带可审计的折射率公差依据（目录标称/近期实测 + 双时点）
- TRAP-61 晚于查询时刻的退火读数标记待复测，不伪装成已确认证据
- TRAP-62 同等匹配下近期实测公差更小的候选排前
- TRAP-63 实测超询盘公差上限的批次硬性剔除，不列为达标
- TRAP-64 禁运批极端读数被隔离，不改变在售候选排位与分数
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from opticglass.db_store import OpticMeltLedger
from opticglass.seed_loader import load_opt_baseline_seed
from opticglass.glass_catalog.service import OpticBlankCatalogService
from opticglass.export_spec_gate.service import OpticBlankRestrictionService
from opticglass.multilingual_terms.service import OpticBlankLexiconService
from opticglass.crosslang_recall.service import OpticBlankRecallService
from opticglass.melt_batch_metrics.service import OpticBlankTelemetryService
from opticglass.melt_batch_metrics.anneal_feed import opt_resolve_point_in_time_signals
from opticglass.prism_ranker.service import OpticBlankRankerService
from opticglass.prism_ranker.tolerance_gate import opt_parse_tolerance_limit

AT = "2026-12-02T10:00:00Z"


class _Base(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.store = OpticMeltLedger(Path(self._tmp.name) / "opt.sqlite3")
        load_opt_baseline_seed(self.store.connection)
        self.lex = OpticBlankLexiconService(self.store.connection)
        self.cat = OpticBlankCatalogService(self.store.connection)
        self.rest = OpticBlankRestrictionService(self.store.connection)
        self.recall = OpticBlankRecallService()
        self.tel = OpticBlankTelemetryService(self.store.connection)
        self.ranker = OpticBlankRankerService(self.store.connection)

    def tearDown(self) -> None:
        self.store.close()
        self._tmp.cleanup()

    def _plan(self, at: str = AT, zone: str = "冕牌系", tol_limit=None, tol_unit="ppm",
              query: str = "N-BK7 棱镜 无铅"):
        items = self.cat.list_opt_items()
        parsed = self.lex.parse_opt_request(query, at)
        vis = self.rest.evaluate_opt_items(items, at, None)
        rec = self.recall.retrieve_opt_candidates(parsed, items, vis, zone)
        bundle = self.tel.resolve_opt_bundle(items, at, opt_visible_ids=vis.opt_visible_ids)
        plan = self.ranker.rank_opt_candidates(
            rec, items, bundle, 10, "subj", "layer", at,
            opt_tol_limit=tol_limit, opt_tol_unit=tol_unit, opt_query_text=query,
        )
        return plan, bundle, vis


class TestToleranceEvidence(_Base):
    def test_each_offer_carries_auditable_basis(self) -> None:
        """TRAP-60: 清单每个料号都带公差依据，实测项含读数时点与原始单位。"""
        plan, _, _ = self._plan()
        self.assertGreaterEqual(len(plan.opt_entries), 1)
        for entry in plan.opt_entries:
            self.assertIsNotNone(entry.opt_tol_basis)
            basis = entry.opt_tol_basis
            self.assertIn(basis.opt_basis, ("telemetry_live", "catalog_fallback"))
            self.assertGreater(basis.opt_used_ppm, 0.0)
            self.assertGreater(basis.opt_catalog_nominal_ppm, 0.0)
            if basis.opt_basis == "telemetry_live":
                self.assertTrue(basis.opt_sampled_at and basis.opt_arrived_at)
                self.assertIsNotNone(basis.opt_raw_value)
                self.assertIn(basis.opt_raw_unit, ("ppm", "ppb"))
            else:
                self.assertIsNone(basis.opt_raw_value)
        serialized = plan.serialize_opt_plan()["blank_offers"]
        self.assertTrue(all("tolerance_basis" in e) for e in serialized)

    def test_ppb_reading_converted_in_basis(self) -> None:
        """TRAP-60: 3900ppb 的实测在依据中换算为 3.9ppm，原始读数保留。"""
        plan, _, _ = self._plan()
        e1502 = next(e for e in plan.opt_entries if e.blank_id == "OPT-1502")
        self.assertAlmostEqual(e1502.opt_tol_basis.opt_used_ppm, 3.9, places=5)
        self.assertAlmostEqual(e1502.opt_tol_basis.opt_raw_value, 3900.0, places=4)
        self.assertEqual(e1502.opt_tol_basis.opt_raw_unit, "ppb")


class TestLateAnnealReading(_Base):
    def test_late_arriving_reading_marks_pending_not_confirmed(self) -> None:
        """TRAP-61: 查询时刻未到达的退火读数不得成为已确认证据，只标待复测。"""
        self.tel.ingest_opt_point(
            {"item_id": "OPT-1501", "value": 3.0, "unit": "ppm", "schema_ver": "v2",
             "sampled_at": "2026-12-02T09:00:00Z", "ingested_at": "2026-12-02T12:00:00Z"},
            AT,
        )
        plan, bundle, _ = self._plan()
        sig1501 = bundle.opt_signals["OPT-1501"]
        # 查询时刻仍以 10:00 前已确认的 3.2ppm 为准，晚到的 3.0 不泄漏
        self.assertAlmostEqual(sig1501.opt_canon_val, 3.2, places=5)
        self.assertTrue(sig1501.opt_pending_reading)
        self.assertIn("OPT-1501", bundle.serialize_opt_bundle()["pending_recheck_blank_ids"])
        e1501 = next(e for e in plan.opt_entries if e.blank_id == "OPT-1501")
        self.assertTrue(e1501.opt_pending_recheck)
        self.assertEqual(e1501.opt_fb_reason, "")  # 已有实测证据，非降级回退

    def test_pending_clears_after_reading_arrives(self) -> None:
        """TRAP-61: 复测时刻读数到达后，待复测消除并以最新实测为准。"""
        self.tel.ingest_opt_point(
            {"item_id": "OPT-1502", "value": 3.1, "unit": "ppm", "schema_ver": "v2",
             "sampled_at": "2026-12-02T09:30:00Z", "ingested_at": "2026-12-02T11:00:00Z"},
            AT,
        )
        plan_before, _, _ = self._plan()
        plan_after, _, _ = self._plan(at="2026-12-02T11:30:00Z")
        eb = next(e for e in plan_before.opt_entries if e.blank_id == "OPT-1502")
        ea = next(e for e in plan_after.opt_entries if e.blank_id == "OPT-1502")
        self.assertTrue(eb.opt_pending_recheck)
        self.assertAlmostEqual(eb.opt_tol_basis.opt_used_ppm, 3.9, places=5)
        self.assertFalse(ea.opt_pending_recheck)
        self.assertAlmostEqual(ea.opt_tol_basis.opt_used_ppm, 3.1, places=5)

    def test_future_sampled_reading_also_pending(self) -> None:
        """TRAP-61: 未来才采样的读数同样不可见，保持目录/当前实测并标待复测。"""
        items = self.cat.list_opt_items()
        self.tel.ingest_opt_point(
            {"item_id": "OPT-1503", "value": 1.8, "unit": "ppm", "schema_ver": "v2",
             "sampled_at": "2026-12-03T08:00:00Z", "ingested_at": "2026-12-03T08:05:00Z"},
            AT,
        )
        bundle = self.tel.resolve_opt_bundle(items, AT, opt_visible_ids=[i.blank_id for i in items])
        sig = bundle.opt_signals["OPT-1503"]
        self.assertTrue(sig.opt_pending_reading)
        self.assertEqual(sig.opt_src_kind, "catalog_fallback")  # 无已确认实测，回退目录标称


class TestToleranceRanking(_Base):
    def test_smaller_measured_tolerance_ranks_ahead_on_tie(self) -> None:
        """TRAP-62: 召回同分时，近期实测公差更小的候选排在前面。"""
        self.cat.stage_opt_batch(
            "b-tie",
            [{
                "item_id": "OPT-1507",
                "title": "H-K9L 硼硅冕牌光学玻璃 同款棱镜毛坯 C级",
                "zone": "冕牌系", "code": "HK9L-PRISM-C",
                "tags": ["H-K9L", "硼硅冕牌光学玻璃", "棱镜", "无铅"],
                "base_metric": 4.2, "base_score": 0.89, "exposure_pos": 2, "is_new": True,
                "window_start": "2026-01-01T00:00:00Z", "window_end": "2027-06-01T00:00:00Z",
            }],
            AT,
        )
        self.cat.publish_opt_batch("b-tie", 1, AT)
        self.tel.ingest_opt_point(
            {"item_id": "OPT-1507", "value": 3.4, "unit": "ppm", "schema_ver": "v2",
             "sampled_at": "2026-12-01T07:30:00Z", "ingested_at": "2026-12-01T07:35:00Z"},
            AT,
        )
        plan, _, _ = self._plan(query="H-K9L 棱镜 无铅")
        ids = [e.blank_id for e in plan.opt_entries]
        self.assertIn("OPT-1507", ids)
        self.assertIn("OPT-1502", ids)
        # 1507 实测 3.4 < 1502 实测 3.9，且均为实测确认，1507 必须排前
        self.assertLess(ids.index("OPT-1507"), ids.index("OPT-1502"))


class TestToleranceHardGate(_Base):
    def test_measured_over_limit_is_rejected_not_listed(self) -> None:
        """TRAP-63: 实测超询盘上限的批次进入剔除清单，不出现在达标 offer 中。"""
        plan, _, _ = self._plan(tol_limit=3.5)
        offer_ids = {e.blank_id for e in plan.opt_entries}
        self.assertNotIn("OPT-1502", offer_ids)  # 实测 3.9 > 3.5
        rejected = {r.blank_id: r for r in plan.opt_tol_rejected}
        self.assertIn("OPT-1502", rejected)
        self.assertAlmostEqual(rejected["OPT-1502"].opt_measured_ppm, 3.9, places=5)
        self.assertAlmostEqual(rejected["OPT-1502"].opt_limit_ppm, 3.5, places=5)
        self.assertEqual(rejected["OPT-1502"].opt_reason, "OPT_TOLERANCE_LIMIT_EXCEEDED")
        # OPT-1501 实测 3.2 仍在清单内
        self.assertIn("OPT-1501", offer_ids)

    def test_ppb_limit_converted_before_gate(self) -> None:
        """TRAP-63: 以上限 3500ppb（=3.5ppm）门限时换算正确。"""
        plan, _, _ = self._plan(tol_limit=3500.0, tol_unit="ppb")
        self.assertAlmostEqual(plan.opt_tol_limit_ppm, 3.5, places=5)
        self.assertNotIn("OPT-1502", {e.blank_id for e in plan.opt_entries})

    def test_limit_parsed_from_query_text(self) -> None:
        """TRAP-63: 询盘文本中的“公差<=4ppm”被解析为门限。"""
        self.assertAlmostEqual(opt_parse_tolerance_limit(None, "ppm", "N-BK7 公差<=4ppm 棱镜"), 4.0, places=5)
        self.assertAlmostEqual(opt_parse_tolerance_limit(None, "ppm", "公差 5000 ppb 以内"), 5.0, places=5)
        self.assertIsNone(opt_parse_tolerance_limit(None, "ppm", "N-BK7 棱镜 无铅"))
        with self.assertRaises(ValueError):
            opt_parse_tolerance_limit(-1.0, "ppm", "")

    def test_pending_catalog_offer_not_hard_rejected(self) -> None:
        """TRAP-61+63: 仅目录标称/在途未确认的候选不因不可见读数被硬剔除，避免急单阻塞。"""
        self.tel.ingest_opt_point(
            {"item_id": "OPT-1503", "value": 9.0, "unit": "ppm", "schema_ver": "v2",
             "sampled_at": "2026-12-02T11:00:00Z", "ingested_at": "2026-12-02T11:30:00Z"},
            AT,
        )
        # OPT-1503 查询时刻仍是目录回退（2.1），门限 3.0 下应保留但标待复测
        items = self.cat.list_opt_items()
        parsed = self.lex.parse_opt_request("JGS1 棱镜", AT)
        vis = self.rest.evaluate_opt_items(items, AT, None)
        rec = self.recall.retrieve_opt_candidates(parsed, items, vis, "石英系")
        bundle = self.tel.resolve_opt_bundle(items, AT, opt_visible_ids=vis.opt_visible_ids)
        plan = self.ranker.rank_opt_candidates(rec, items, bundle, 10, "", "", AT, opt_tol_limit=3.0)
        ids = {e.blank_id for e in plan.opt_entries}
        self.assertIn("OPT-1503", ids)
        self.assertEqual(plan.opt_tol_rejected, ())
        entry = next(e for e in plan.opt_entries if e.blank_id == "OPT-1503")
        self.assertTrue(entry.opt_pending_recheck)


class TestEmbargoQuarantine(_Base):
    def test_blocked_batch_readings_quarantined(self) -> None:
        """TRAP-64: 禁运批 OPT-1504 的读数被隔离，不产生在售信号也不进标准化。"""
        self.tel.ingest_opt_point(
            {"item_id": "OPT-1504", "value": 99999.0, "unit": "ppm", "schema_ver": "v2",
             "sampled_at": "2026-12-01T08:00:00Z", "ingested_at": "2026-12-01T08:10:00Z"},
            AT,
        )
        plan, bundle, vis = self._plan()
        self.assertNotIn("OPT-1504", bundle.opt_signals)
        self.assertIn("OPT-1504", bundle.opt_quarantined_ids)
        self.assertNotIn("OPT-1504", {e.blank_id for e in plan.opt_entries})

    def test_extreme_blocked_reading_does_not_move_scores(self) -> None:
        """TRAP-64: 注入禁运批极端读数前后，在售候选分数与排序完全不变。"""
        plan_before, _, _ = self._plan()
        before = {e.blank_id: e.opt_score for e in plan_before.opt_entries}
        z_before = {
            bid: round(sig.opt_zscore, 9)
            for bid, sig in self.tel.resolve_opt_bundle(
                self.cat.list_opt_items(), AT,
                opt_visible_ids=self.rest.evaluate_opt_items(self.cat.list_opt_items(), AT).opt_visible_ids,
            ).opt_signals.items()
        }
        self.tel.ingest_opt_point(
            {"item_id": "OPT-1504", "value": 99999.0, "unit": "ppm", "schema_ver": "v2",
             "sampled_at": "2026-12-01T08:00:00Z", "ingested_at": "2026-12-01T08:10:00Z"},
            AT,
        )
        plan_after, bundle_after, _ = self._plan()
        after = {e.blank_id: e.opt_score for e in plan_after.opt_entries}
        z_after = {bid: round(sig.opt_zscore, 9) for bid, sig in bundle_after.opt_signals.items()}
        self.assertEqual(before, after)
        self.assertEqual(z_before, z_after)

    def test_resolve_without_visible_set_keeps_legacy_behavior(self) -> None:
        """向后兼容：不传可见集合时，仍对全部目录料号解析（旧调用方不破裂）。"""
        items = self.cat.list_opt_items()
        readings = self.tel.list_opt_points()
        sigs, quarantined = opt_resolve_point_in_time_signals(items, readings, AT)
        self.assertIn("OPT-1504", sigs)
        self.assertEqual(quarantined, ())


if __name__ == "__main__":
    unittest.main()
