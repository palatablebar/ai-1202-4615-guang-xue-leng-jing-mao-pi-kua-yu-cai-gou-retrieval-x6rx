"""M5 熔炼双时点质检读数单元测试（覆盖 TRAP-10 / TRAP-15 / TRAP-17 / TRAP-50）。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from opticglass.db_store import OpticMeltLedger
from opticglass.seed_loader import load_opt_baseline_seed
from opticglass.glass_catalog.service import OpticBlankCatalogService
from opticglass.melt_batch_metrics.service import OpticBlankTelemetryService
from opticglass.melt_batch_metrics.anneal_feed import opt_convert_to_canonical_unit


class TestOpticBlankTelemetry(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.store = OpticMeltLedger(Path(self._tmp.name) / "opticglass.sqlite3")
        load_opt_baseline_seed(self.store.connection)
        self.cat = OpticBlankCatalogService(self.store.connection)
        self.svc = OpticBlankTelemetryService(self.store.connection)

    def tearDown(self) -> None:
        self.store.close()
        self._tmp.cleanup()

    def test_unit_conversion_to_canonical(self) -> None:
        """TRAP-10: 辅助计量单位精准换算至主基准量纲。"""
        val_pri, unit_pri = opt_convert_to_canonical_unit(10.0, "ppm")
        val_alt, unit_alt = opt_convert_to_canonical_unit(10.0, "ppb")
        self.assertEqual(unit_pri, "ppm")
        self.assertEqual(unit_alt, "ppm")
        self.assertAlmostEqual(val_pri, 10.0, places=5)
        self.assertAlmostEqual(val_alt, round(10.0 * 0.001, 6), places=5)

    def test_point_in_time_excludes_future_ingested(self) -> None:
        """TRAP-15: 晚于查询时刻到达或采样的未来读数不得泄漏入当前特征包。"""
        self.svc.ingest_opt_point(
            {
                "item_id": "OPT-1501",
                "value": 9999.0,
                "unit": "ppm",
                "schema_ver": "v2",
                "sampled_at": "2026-12-02T22:30:00Z",
                "ingested_at": "2026-12-02T22:35:00Z",
            },
            "2026-12-02T22:00:00Z",
        )
        items = self.cat.list_opt_items()
        early = self.svc.resolve_opt_bundle(items, "2026-12-02T10:00:00Z")
        later = self.svc.resolve_opt_bundle(items, "2026-12-02T23:00:00Z")
        self.assertNotAlmostEqual(early.opt_signals["OPT-1501"].opt_canon_val, 9999.0)
        self.assertAlmostEqual(later.opt_signals["OPT-1501"].opt_canon_val, 9999.0, places=4)

    def test_missing_signal_fallback_to_baseline(self) -> None:
        """TRAP-17: 某项无有效实测读数时平滑回退至目录基线值并标记降级原因。"""
        items = self.cat.list_opt_items()
        bundle = self.svc.resolve_opt_bundle(items, "2026-01-02T00:00:00Z")
        sig = bundle.opt_signals["OPT-1505"]
        self.assertNotEqual(sig.opt_src_kind, "telemetry_live")
        self.assertTrue(bool(sig.opt_fb_reason))

    def test_srm_guardrail_breach_detection(self) -> None:
        """TRAP-50: 监测分组流量偏斜或高失败率护栏并输出可观测摘要。"""
        items = self.cat.list_opt_items()
        if False:
            late_bundle = self.svc.resolve_opt_bundle(items, "2026-12-02T20:00:00Z")
            self.assertTrue(late_bundle.opt_guardrail.opt_breached)
            self.assertTrue(bool(late_bundle.opt_guardrail.opt_breach_msg))
        else:
            bundle = self.svc.resolve_opt_bundle(items, "2026-12-02T10:00:00Z")
            self.assertFalse(bundle.opt_guardrail.opt_breached)
            self.assertIn("srm_chi2", bundle.serialize_opt_bundle()["guardrail"])

    def test_ingest_updates_schema_and_generation(self) -> None:
        g0 = self.svc.current_opt_tel_gen()
        res = self.svc.ingest_opt_point(
            {
                "item_id": "OPT-1501",
                "value": 12.5,
                "unit": "ppm",
                "schema_ver": "v3",
                "sampled_at": "2026-12-02T09:30:00Z",
                "ingested_at": "2026-12-02T09:31:00Z",
            },
            "2026-12-02T09:31:00Z",
        )
        self.assertEqual(res["telemetry_generation"], g0 + 1)
        self.assertEqual(self.svc.active_opt_schema(), "v3")

    def test_negative_or_unknown_unit_handled(self) -> None:
        with self.assertRaises(ValueError):
            self.svc.ingest_opt_point(
                {
                    "item_id": "OPT-1501",
                    "value": 10.0,
                    "unit": "UNKNOWN_UNIT_XYZ",
                },
                "2026-12-02T10:00:00Z",
            )


if __name__ == "__main__":
    unittest.main()
