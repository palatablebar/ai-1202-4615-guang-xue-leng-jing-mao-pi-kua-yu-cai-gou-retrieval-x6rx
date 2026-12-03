from dataclasses import dataclass, field
from typing import Any, Dict, Tuple


@dataclass(frozen=True)
class OpticBlankEditionVector:
    opt_lex_g: int
    opt_cat_g: int
    opt_res_g: int
    opt_tel_g: int

    def serialize_opt_editions(self) -> Dict[str, int]:
        return {
            "lexicon": self.opt_lex_g,
            "catalog": self.opt_cat_g,
            "restriction": self.opt_res_g,
            "telemetry": self.opt_tel_g,
        }


@dataclass(frozen=True)
class SourcingSlip:
    opt_receipt_id: str
    opt_issued_at: str
    opt_query_text: str
    opt_outcome_code: str
    opt_editions: OpticBlankEditionVector
    opt_edition_digest: str
    opt_item_ids: Tuple[str, ...] = field(default_factory=tuple)
    opt_feedback_cnt: int = 0

    def serialize_opt_receipt(self) -> Dict[str, Any]:
        return {
            "receipt_id": self.opt_receipt_id,
            "issued_at": self.opt_issued_at,
            "query_text": self.opt_query_text,
            "outcome_code": self.opt_outcome_code,
            "editions": self.opt_editions.serialize_opt_editions(),
            "edition_digest": self.opt_edition_digest,
            "item_ids": list(self.opt_item_ids),
            "feedback_count": self.opt_feedback_cnt,
        }


@dataclass(frozen=True)
class OpticBlankReceiptCheck:
    opt_receipt_id: str
    opt_valid: bool
    opt_block_reason: str
    opt_mismatched: Tuple[str, ...] = field(default_factory=tuple)
    opt_bound_ed: Dict[str, int] = field(default_factory=dict)
    opt_live_ed: Dict[str, int] = field(default_factory=dict)

    def serialize_opt_check(self) -> Dict[str, Any]:
        return {
            "receipt_id": self.opt_receipt_id,
            "valid": self.opt_valid,
            "reason_code": self.opt_block_reason,
            "mismatched_slots": list(self.opt_mismatched),
            "bound_editions": dict(self.opt_bound_ed),
            "live_editions": dict(self.opt_live_ed),
        }
