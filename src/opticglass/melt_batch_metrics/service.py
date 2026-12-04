import sqlite3
from typing import Any, Dict, List, Optional, Sequence

from opticglass.glass_catalog.contracts import OpticBlankCatalogItem
from opticglass.melt_batch_metrics.contracts import OpticBlankSignalBundle, OpticBlankTelemetryPoint
from opticglass.melt_batch_metrics.anneal_feed import (
    opt_compute_srm_guardrail,
    opt_convert_to_canonical_unit,
    opt_resolve_point_in_time_signals,
)


class OpticBlankTelemetryService:
    def __init__(self, opt_conn: sqlite3.Connection) -> None:
        self._opt_conn = opt_conn

    def current_opt_tel_gen(self) -> int:
        opt_row = self._opt_conn.execute(
            "SELECT opt_generation FROM opt_edition_ledger WHERE opt_domain_slot = ?",
            ("telemetry",),
        ).fetchone()
        return int(opt_row[0]) if opt_row else 1

    def active_opt_schema(self) -> str:
        opt_row = self._opt_conn.execute(
            "SELECT opt_state_json FROM opt_runtime_state WHERE opt_state_key = ?",
            ("opt_telemetry_schema",),
        ).fetchone()
        return str(opt_row[0]) if opt_row else "v2"

    def list_opt_points(self) -> List[OpticBlankTelemetryPoint]:
        opt_rows = self._opt_conn.execute(
            "SELECT blank_id, opt_obs_val, opt_obs_unit, opt_schema_ver, opt_sampled_at, opt_arrived_at, opt_exp_arm, opt_arm_impr, opt_arm_fail "
            "FROM opt_telemetry_feed ORDER BY opt_sampled_at ASC, opt_arrived_at ASC"
        ).fetchall()
        return [
            OpticBlankTelemetryPoint(
                blank_id=r[0],
                opt_obs_val=float(r[1]),
                opt_obs_unit=r[2],
                opt_schema_ver=r[3],
                opt_sampled_at=r[4],
                opt_arrived_at=r[5],
                opt_exp_arm=r[6],
                opt_arm_impr=int(r[7]),
                opt_arm_fail=int(r[8]),
            )
            for r in opt_rows
        ]

    def ingest_opt_point(self, opt_payload: Dict[str, Any], opt_at: str) -> Dict[str, Any]:
        opt_tid = str(opt_payload.get("blank_id", opt_payload.get("item_id", ""))).strip()
        opt_u = str(opt_payload.get("unit", "ppm")).strip()
        opt_sv = str(opt_payload.get("schema_ver", "v2")).strip()
        opt_sa = str(opt_payload.get("sampled_at", opt_at)).strip()
        opt_ia = str(opt_payload.get("ingested_at", opt_at)).strip()
        opt_rv = float(opt_payload.get("value", opt_payload.get("raw_value", 0.0)))
        opt_cv, opt_cu = opt_convert_to_canonical_unit(opt_rv, opt_u)
        opt_arm = str(opt_payload.get("arm", "")).strip()
        opt_exp = int(opt_payload.get("exposures", 0))
        opt_fl = int(opt_payload.get("failures", 0))
        if not opt_tid:
            raise ValueError("OPT_MISSING_TELEMETRY_ID")
        with self._opt_conn:
            self._opt_conn.execute(
                "INSERT INTO opt_telemetry_feed "
                "(blank_id, opt_obs_val, opt_obs_unit, opt_schema_ver, opt_sampled_at, opt_arrived_at, opt_exp_arm, opt_arm_impr, opt_arm_fail) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (opt_tid, opt_rv, opt_u, opt_sv, opt_sa, opt_ia, opt_arm, opt_exp, opt_fl),
            )
            self._opt_conn.execute(
                "INSERT INTO opt_runtime_state (opt_state_key, opt_state_json, opt_updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(opt_state_key) DO UPDATE SET opt_state_json=excluded.opt_state_json, opt_updated_at=excluded.opt_updated_at",
                ("opt_telemetry_schema", opt_sv, opt_at),
            )
            self._opt_conn.execute(
                "UPDATE opt_edition_ledger SET opt_generation = opt_generation + 1, opt_updated_at = ? WHERE opt_domain_slot = ?",
                (opt_at, "telemetry"),
            )
        return {
            "blank_id": opt_tid,
            "canonical_value": opt_cv,
            "canonical_unit": opt_cu,
            "schema_ver": opt_sv,
            "telemetry_generation": self.current_opt_tel_gen(),
        }

    def resolve_opt_bundle(
        self,
        glass_blanks: Sequence[OpticBlankCatalogItem],
        opt_at: str,
        opt_visible_ids: Optional[Sequence[str]] = None,
    ) -> OpticBlankSignalBundle:
        opt_readings = self.list_opt_points()
        opt_res, opt_quarantined = opt_resolve_point_in_time_signals(
            glass_blanks,
            opt_readings,
            opt_at,
            opt_visible_ids=opt_visible_ids,
        )
        opt_grd = opt_compute_srm_guardrail(opt_readings, opt_at)
        return OpticBlankSignalBundle(
            opt_tel_gen=self.current_opt_tel_gen(),
            opt_active_schema=self.active_opt_schema(),
            opt_signals=opt_res,
            opt_guardrail=opt_grd,
            opt_quarantined_ids=opt_quarantined,
        )
