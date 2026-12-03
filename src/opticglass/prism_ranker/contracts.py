from dataclasses import dataclass, field
from typing import Any, Dict, Tuple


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
        }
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

    def serialize_opt_plan(self) -> Dict[str, Any]:
        return {
            "outcome_code": self.opt_outcome_code,
            "blank_offers": [e.serialize_opt_entry() for e in self.opt_entries],
            "quota_allocation": dict(self.opt_quotas),
            "experiment_arm": self.opt_exp_arm,
            "breaker_tripped": self.opt_tripped,
            "breaker_reason": self.opt_trip_msg,
            "grounded_answer": self.opt_answer,
        }
