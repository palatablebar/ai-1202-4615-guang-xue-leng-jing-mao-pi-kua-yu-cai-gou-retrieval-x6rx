from dataclasses import dataclass, field
from typing import Any, Dict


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

    def serialize_opt_signal(self) -> Dict[str, Any]:
        return {
            "blank_id": self.blank_id,
            "canonical_value": round(self.opt_canon_val, 6),
            "unit": self.opt_obs_unit,
            "z_score": round(self.opt_zscore, 6),
            "source_kind": self.opt_src_kind,
            "schema_ver": self.opt_schema_ver,
            "fallback_reason": self.opt_fb_reason,
            "decay_factor": round(self.opt_decay, 6),
        }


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

    def serialize_opt_bundle(self) -> Dict[str, Any]:
        return {
            "telemetry_generation": self.opt_tel_gen,
            "active_schema": self.opt_active_schema,
            "signals": {k: v.serialize_opt_signal() for k, v in sorted(self.opt_signals.items())},
            "guardrail": self.opt_guardrail.serialize_opt_guardrail(),
        }
