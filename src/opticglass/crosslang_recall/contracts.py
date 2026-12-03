from dataclasses import dataclass, field
from typing import Any, Dict, Tuple


@dataclass(frozen=True)
class OpticBlankRecallHit:
    blank_id: str
    opt_bm25: float
    opt_sec_raw: float
    opt_rrf: float
    opt_ips: float
    opt_matched: Tuple[str, ...]
    opt_ch_note: str
    opt_tier: int = 0

    def serialize_opt_hit(self) -> Dict[str, Any]:
        return {
            "blank_id": self.blank_id,
            "bm25_raw": round(self.opt_bm25, 6),
            "secondary_raw": round(self.opt_sec_raw, 6),
            "rrf_score": round(self.opt_rrf, 6),
            "ips_weight": round(self.opt_ips, 6),
            "matched_terms": list(self.opt_matched),
            "channel_note": self.opt_ch_note,
            "relaxation_tier": self.opt_tier,
        }


@dataclass(frozen=True)
class OpticBlankRecallResult:
    opt_status: str
    opt_tier_used: int
    opt_trace: Tuple[str, ...] = field(default_factory=tuple)
    opt_hits: Tuple[OpticBlankRecallHit, ...] = field(default_factory=tuple)

    def serialize_opt_recall(self) -> Dict[str, Any]:
        return {
            "status_code": self.opt_status,
            "relaxation_tier": self.opt_tier_used,
            "relaxation_trace": list(self.opt_trace),
            "hits": [h.serialize_opt_hit() for h in self.opt_hits],
        }
