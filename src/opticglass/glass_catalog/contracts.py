from dataclasses import dataclass, field
from typing import Any, Dict, Tuple


@dataclass(frozen=True)
class OpticBlankCatalogItem:
    blank_id: str
    blank_title: str
    glass_series: str
    blank_code: str
    opt_tags: Tuple[str, ...]
    refractive_tol: float
    opt_base_score: float
    blank_exp_pos: int
    blank_is_new: bool
    opt_win_start: str
    opt_win_end: str
    opt_meta: Dict[str, Any] = field(default_factory=dict)

    def serialize_opt_item(self) -> Dict[str, Any]:
        return {
            "blank_id": self.blank_id,
            "title": self.blank_title,
            "glass_series": self.glass_series,
            "spec_code": self.blank_code,
            "tags": list(self.opt_tags),
            "refractive_tol": self.refractive_tol,
            "opt_base_score": self.opt_base_score,
            "exposure_pos": self.blank_exp_pos,
            "is_new": self.blank_is_new,
            "window_start": self.opt_win_start,
            "window_end": self.opt_win_end,
            "extra_meta": dict(self.opt_meta),
        }


@dataclass(frozen=True)
class OpticBlankRejectedRow:
    opt_row_idx: int
    opt_cand_id: str
    opt_block_reason: str
    opt_detail: str

    def serialize_opt_rejected(self) -> Dict[str, Any]:
        return {
            "row_index": self.opt_row_idx,
            "candidate_id": self.opt_cand_id,
            "reason_code": self.opt_block_reason,
            "detail": self.opt_detail,
        }


@dataclass(frozen=True)
class OpticBlankStageSummary:
    opt_batch_id: str
    opt_accepted_n: int
    opt_rejected_rows: Tuple[OpticBlankRejectedRow, ...]

    def serialize_opt_stage(self) -> Dict[str, Any]:
        return {
            "batch_id": self.opt_batch_id,
            "accepted_count": self.opt_accepted_n,
            "rejected": [r.serialize_opt_rejected() for r in self.opt_rejected_rows],
        }


@dataclass(frozen=True)
class OpticBlankEditionRecord:
    opt_generation: int
    opt_item_n: int
    opt_source_action: str
    opt_pub_at: str

    def serialize_opt_edition(self) -> Dict[str, Any]:
        return {
            "generation": self.opt_generation,
            "item_count": self.opt_item_n,
            "source_action": self.opt_source_action,
            "published_at": self.opt_pub_at,
        }
