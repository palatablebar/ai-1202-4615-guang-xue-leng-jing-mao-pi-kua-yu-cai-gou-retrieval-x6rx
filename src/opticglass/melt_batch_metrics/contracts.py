from dataclasses import dataclass, field
from typing import Any, Dict, Tuple


@dataclass(frozen=True)
class OpticBlankTelemetryPoint:
    blank_id: str
    opt_obs_val: float
    opt_obs_unit: str
    opt_schema_ver: str
    opt_sampled_at: str
    opt_arrived_at: str
    opt_exp_arm: str = ""
    opt_arm_impr: int = 0
    opt_arm_fail: int = 0

    def serialize_opt_point(self) -> Dict[str, Any]:
        return {
            "blank_id": self.blank_id,
            "raw_value": self.opt_obs_val,
            "unit": self.opt_obs_unit,
            "schema_ver": self.opt_schema_ver,
            "sampled_at": self.opt_sampled_at,
            "ingested_at": self.opt_arrived_at,
            "arm": self.opt_exp_arm,
            "exposures": self.opt_arm_impr,
            "failures": self.opt_arm_fail,
        }


@dataclass(frozen=True)
class OpticBlankResolvedSignal:
    blank_id: str
    opt_canon_val: float
    opt_obs_unit: str
    opt_zscore: float
    opt_src_kind: str
    opt_schema_ver: str
    opt_fb_reason: str = ""
    opt_decay: float = 1.0
    # 折射率公差证据链：依据类型（telemetry_live/catalog_fallback）、读数采样与到达时点、原始值与单位
    opt_tol_basis: str = ""
    opt_sampled_at: str = ""
    opt_arrived_at: str = ""
    opt_raw_val: float = 0.0
    opt_raw_unit: str = ""
    opt_catalog_tol: float = 0.0
    # 存在已采样但晚于查询时刻才到达（或未来才采样）的退火读数：证据尚不可用，待复测确认
    opt_pending_reading: bool = False
    opt_pending_sampled_at: str = ""
    opt_pending_arrived_at: str = ""

    def serialize_opt_signal(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "blank_id": self.blank_id,
            "canonical_value": round(self.opt_canon_val, 6),
            "unit": self.opt_obs_unit,
            "z_score": round(self.opt_zscore, 6),
            "source_kind": self.opt_src_kind,
            "schema_ver": self.opt_schema_ver,
            "fallback_reason": self.opt_fb_reason,
            "decay_factor": round(self.opt_decay, 6),
            "tolerance_evidence": {
                "basis": self.opt_tol_basis,
                "value_ppm": round(self.opt_canon_val, 6),
                "catalog_nominal_ppm": round(self.opt_catalog_tol, 6),
                "sampled_at": self.opt_sampled_at,
                "arrived_at": self.opt_arrived_at,
                "raw_value": round(self.opt_raw_val, 6) if self.opt_src_kind == "telemetry_live" else None,
                "raw_unit": self.opt_raw_unit if self.opt_src_kind == "telemetry_live" else None,
            },
            "pending_recheck": self.opt_pending_reading,
        }
        if self.opt_pending_reading:
            out["pending_reading"] = {
                "sampled_at": self.opt_pending_sampled_at,
                "arrived_at": self.opt_pending_arrived_at,
                "note": "OPT_ANNEAL_READING_PENDING",
            }
        return out


@dataclass(frozen=True)
class OpticBlankGuardrailSummary:
    opt_ctrl_n: int = 0
    opt_trt_n: int = 0
    opt_trt_fail: int = 0
    opt_chi2: float = 0.0
    opt_fail_rate: float = 0.0
    opt_breached: bool = False
    opt_breach_msg: str = ""

    def serialize_opt_guardrail(self) -> Dict[str, Any]:
        return {
            "control_exposures": self.opt_ctrl_n,
            "treatment_exposures": self.opt_trt_n,
            "treatment_failures": self.opt_trt_fail,
            "srm_chi2": round(self.opt_chi2, 6),
            "failure_rate": round(self.opt_fail_rate, 6),
            "breached": self.opt_breached,
            "breach_reason": self.opt_breach_msg,
        }


@dataclass(frozen=True)
class OpticBlankSignalBundle:
    opt_tel_gen: int
    opt_active_schema: str
    opt_signals: Dict[str, OpticBlankResolvedSignal] = field(default_factory=dict)
    opt_guardrail: OpticBlankGuardrailSummary = field(default_factory=OpticBlankGuardrailSummary)
    # 禁运/停权批的读数不进入在售候选标准化统计，记录被隔离的料号以便审计
    opt_quarantined_ids: Tuple[str, ...] = field(default_factory=tuple)

    def serialize_opt_bundle(self) -> Dict[str, Any]:
        return {
            "telemetry_generation": self.opt_tel_gen,
            "active_schema": self.opt_active_schema,
            "signals": {k: v.serialize_opt_signal() for k, v in sorted(self.opt_signals.items())},
            "guardrail": self.opt_guardrail.serialize_opt_guardrail(),
            "quarantined_blank_ids": list(self.opt_quarantined_ids),
            "pending_recheck_blank_ids": [
                k for k, v in sorted(self.opt_signals.items()) if v.opt_pending_reading
            ],
        }
