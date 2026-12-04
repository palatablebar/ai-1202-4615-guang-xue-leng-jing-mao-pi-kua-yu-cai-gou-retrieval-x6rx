from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Tuple


@dataclass(frozen=True)
class OpticBlankToleranceBasis:
    """采购清单上每个料号的折射率公差判定依据（可审计）。"""

    opt_basis: str  # telemetry_live | catalog_fallback
    opt_used_ppm: float
    opt_catalog_nominal_ppm: float
    opt_limit_ppm: Optional[float]
    opt_within_limit: bool
    opt_sampled_at: str = ""
    opt_arrived_at: str = ""
    opt_raw_value: Optional[float] = None
    opt_raw_unit: str = ""
    opt_pending_recheck: bool = False

    def serialize_opt_basis(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "basis": self.opt_basis,
            "used_tolerance_ppm": round(self.opt_used_ppm, 6),
            "catalog_nominal_ppm": round(self.opt_catalog_nominal_ppm, 6),
            "inquiry_limit_ppm": round(self.opt_limit_ppm, 6) if self.opt_limit_ppm is not None else None,
            "within_inquiry_limit": self.opt_within_limit,
            "pending_recheck": self.opt_pending_recheck,
            "sampled_at": self.opt_sampled_at,
            "arrived_at": self.opt_arrived_at,
        }
        if self.opt_raw_value is not None:
            out["raw_reading"] = {"value": round(self.opt_raw_value, 6), "unit": self.opt_raw_unit}
        return out


@dataclass(frozen=True)
class OpticBlankRejectedTolerance:
    """因实测公差超出询盘上限被硬性剔除的候选。"""

    blank_id: str
    blank_title: str
    opt_measured_ppm: float
    opt_limit_ppm: float
    opt_sampled_at: str
    opt_arrived_at: str
    opt_reason: str = "OPT_TOLERANCE_LIMIT_EXCEEDED"

    def serialize_opt_rejected(self) -> Dict[str, Any]:
        return {
            "blank_id": self.blank_id,
            "title": self.blank_title,
            "reason_code": self.opt_reason,
            "measured_tolerance_ppm": round(self.opt_measured_ppm, 6),
            "inquiry_limit_ppm": round(self.opt_limit_ppm, 6),
            "sampled_at": self.opt_sampled_at,
            "arrived_at": self.opt_arrived_at,
        }


@dataclass(frozen=True)
class OpticBlankRankedEntry:
    blank_id: str
    blank_title: str
    glass_series: str
    opt_score: float
    opt_prob: float
    opt_sig_val: float
    opt_sig_src: str
    opt_fb_reason: str
    opt_dec_reason: str
    opt_ood: bool = False
    opt_exp_arm: str = ""
    opt_quote: str = ""
    opt_qstart: int = -1
    opt_qend: int = -1
    opt_members: Tuple[str, ...] = field(default_factory=tuple)
    opt_tol_basis: Optional[OpticBlankToleranceBasis] = None
    opt_pending_recheck: bool = False

    def serialize_opt_entry(self) -> Dict[str, Any]:
        opt_out: Dict[str, Any] = {
            "blank_id": self.blank_id,
            "title": self.blank_title,
            "glass_series": self.glass_series,
            "final_score": round(self.opt_score, 6),
            "calibrated_prob": round(self.opt_prob, 6),
            "signal": {
                "value": round(self.opt_sig_val, 6),
                "unit": "ppm",
                "source": self.opt_sig_src,
                "fallback_reason": self.opt_fb_reason,
            },
            "decision_reason": self.opt_dec_reason,
            "ood_rejected": self.opt_ood,
            "pending_recheck": self.opt_pending_recheck,
        }
        if self.opt_tol_basis is not None:
            opt_out["tolerance_basis"] = self.opt_tol_basis.serialize_opt_basis()
        if self.opt_exp_arm:
            opt_out["assigned_arm"] = self.opt_exp_arm
        if self.opt_quote:
            opt_out["citation"] = {
                "quote": self.opt_quote,
                "start": self.opt_qstart,
                "end": self.opt_qend,
            }
        if self.opt_members:
            opt_out["cluster_members"] = list(self.opt_members)
        return opt_out


@dataclass(frozen=True)
class OpticBlankRankingPlan:
    opt_outcome_code: str
    opt_entries: Tuple[OpticBlankRankedEntry, ...] = field(default_factory=tuple)
    opt_quotas: Dict[str, int] = field(default_factory=dict)
    opt_exp_arm: str = ""
    opt_tripped: bool = False
    opt_trip_msg: str = ""
    opt_answer: str = ""
    opt_tol_limit_ppm: Optional[float] = None
    opt_tol_limit_unit: str = "ppm"
    opt_tol_rejected: Tuple[OpticBlankRejectedTolerance, ...] = field(default_factory=tuple)
    opt_pending_recheck_ids: Tuple[str, ...] = field(default_factory=tuple)

    def serialize_opt_plan(self) -> Dict[str, Any]:
        return {
            "outcome_code": self.opt_outcome_code,
            "blank_offers": [e.serialize_opt_entry() for e in self.opt_entries],
            "quota_allocation": dict(self.opt_quotas),
            "experiment_arm": self.opt_exp_arm,
            "breaker_tripped": self.opt_tripped,
            "breaker_reason": self.opt_trip_msg,
            "grounded_answer": self.opt_answer,
            "inquiry_tolerance_limit": {
                "value": round(self.opt_tol_limit_ppm, 6) if self.opt_tol_limit_ppm is not None else None,
                "unit": self.opt_tol_limit_unit,
            },
            "tolerance_rejected": [r.serialize_opt_rejected() for r in self.opt_tol_rejected],
            "pending_recheck_blank_ids": list(self.opt_pending_recheck_ids),
        }
