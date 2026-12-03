"""M3 环保与出口禁运核验单元测试（覆盖 TRAP-19 / TRAP-43）。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from opticglass.db_store import OpticMeltLedger
from opticglass.seed_loader import load_opt_baseline_seed
from opticglass.glass_catalog.service import OpticBlankCatalogService
from opticglass.export_spec_gate.service import OpticBlankRestrictionService


class TestOpticBlankRestriction(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.store = OpticMeltLedger(Path(self._tmp.name) / "opticglass.sqlite3")
        load_opt_baseline_seed(self.store.connection)
        self.cat = OpticBlankCatalogService(self.store.connection)
        self.svc = OpticBlankRestrictionService(self.store.connection)

    def tearDown(self) -> None:
        self.store.close()
        self._tmp.cleanup()

    def test_half_open_window_boundary(self) -> None:
        """TRAP-19: 左闭右开有效窗 [start, end) 在起点生效、终点精确释放。"""
        self.svc.set_opt_restriction(
            {
                "item_id": "OPT-1501",
                "reason": "OPT_WINDOW_TEST",
                "win_start": "2026-12-02T11:00:00Z",
                "win_end": "2026-12-02T12:00:00Z",
                "suspended": True,
            },
            "2026-12-02T11:50:00Z",
        )
        items = self.cat.list_opt_items()
        vis_start = self.svc.evaluate_opt_items(items, "2026-12-02T11:00:00Z", None)
        vis_end = self.svc.evaluate_opt_items(items, "2026-12-02T12:00:00Z", None)
        self.assertNotIn("OPT-1501", vis_start.opt_visible_ids)
        self.assertIn("OPT-1501", vis_end.opt_visible_ids)

    def test_restriction_survives_catalog_restore(self) -> None:
        """TRAP-43: 独立禁售约束不随目录回滚至旧世代而复活已禁售项。"""
        valid_rows = [{'item_id': 'OPT-1506', 'title': 'H-K9L 硼硅冕牌光学玻璃 道威棱镜低应力坯', 'zone': '冕牌系', 'code': 'HK9L-DOVE-A', 'tags': ['H-K9L', '硼硅冕牌光学玻璃', '棱镜', '无铅'], 'base_metric': 3.0, 'base_score': 0.91, 'exposure_pos': 2, 'is_new': True, 'window_start': '2026-01-01T00:00:00Z', 'window_end': '2027-06-01T00:00:00Z'}]
        self.cat.stage_opt_batch("b-r1", valid_rows, "2026-12-02T11:00:00Z")
        self.cat.publish_opt_batch("b-r1", 1, "2026-12-02T11:05:00Z")
        self.svc.set_opt_restriction(
            {
                "item_id": "OPT-1501",
                "reason": "OPT_PERSISTENT_HOLD",
                "win_start": "2026-01-01T00:00:00Z",
                "win_end": "2027-01-01T00:00:00Z",
                "suspended": True,
            },
            "2026-12-02T11:06:00Z",
        )
        self.cat.restore_opt_generation(1, 2, "2026-12-02T11:07:00Z")
        vis = self.svc.evaluate_opt_items(self.cat.list_opt_items(), "2026-12-02T11:08:00Z", None)
        self.assertNotIn("OPT-1501", vis.opt_visible_ids)
        self.assertNotIn("OPT-1504", vis.opt_visible_ids)

    def test_set_restriction_increments_generation(self) -> None:
        g0 = self.svc.current_opt_rest_gen()
        res = self.svc.set_opt_restriction(
            {
                "item_id": "OPT-1501",
                "reason": "OPT_TEMP_BLOCK",
                "win_start": "2026-02-01T00:00:00Z",
                "win_end": "2026-12-31T00:00:00Z",
                "suspended": True,
            },
            "2026-12-02T10:00:00Z",
        )
        self.assertEqual(res["restriction_generation"], g0 + 1)

    def test_release_restriction_restores_visibility(self) -> None:
        self.svc.set_opt_restriction(
            {
                "item_id": "OPT-1504",
                "reason": "OPT_RELEASED",
                "win_start": "2026-01-01T00:00:00Z",
                "win_end": "2027-01-01T00:00:00Z",
                "suspended": False,
            },
            "2026-12-02T10:00:00Z",
        )
        vis = self.svc.evaluate_opt_items(self.cat.list_opt_items(), "2026-12-02T10:10:00Z", None)
        self.assertIn("OPT-1504", vis.opt_visible_ids)

    def test_grant_expiry_and_revocation(self) -> None:
        self.svc.upsert_opt_grant(
            {
                "user_id": "auditor-temp",
                "tenant": "default",
                "role": "reviewer",
                "win_start": "2026-01-01T00:00:00Z",
                "win_end": "2026-12-31T00:00:00Z",
                "revoked": True,
            },
            "2026-12-02T10:00:00Z",
        )
        grant = self.svc.get_opt_grant("auditor-temp")
        self.assertIsNotNone(grant)
        vis = self.svc.evaluate_opt_items(self.cat.list_opt_items(), "2026-12-02T10:05:00Z", "auditor-temp")
        self.assertTrue(vis.opt_all_masked)
        self.assertEqual(len(vis.opt_visible_ids), 0)

    def test_invalid_restriction_window_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.svc.set_opt_restriction(
                {
                    "item_id": "OPT-1501",
                    "win_start": "2026-12-10T00:00:00Z",
                    "win_end": "2026-12-01T00:00:00Z",
                },
                "2026-12-02T10:00:00Z",
            )


if __name__ == "__main__":
    unittest.main()
