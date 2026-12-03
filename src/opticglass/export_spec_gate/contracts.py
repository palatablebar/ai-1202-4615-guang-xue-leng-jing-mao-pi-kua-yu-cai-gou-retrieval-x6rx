from dataclasses import dataclass, field
from typing import Any, Dict, Tuple


@dataclass(frozen=True)
class OpticBlankRestrictionRule:
    blank_id: str
    opt_block_reason: str
    opt_win_start: str
    opt_win_end: str
    opt_is_blocked: bool

    def serialize_opt_restriction(self) -> Dict[str, Any]:
        return {
            "blank_id": self.blank_id,
            "reason_code": self.opt_block_reason,
            "win_start": self.opt_win_start,
            "win_end": self.opt_win_end,
            "suspended": self.opt_is_blocked,
        }


@dataclass(frozen=True)
class OpticBlankAccessGrant:
    opt_user_id: str
    opt_tenant: str
    opt_role: str
    opt_win_start: str
    opt_win_end: str
    opt_revoked: bool

    def serialize_opt_grant(self) -> Dict[str, Any]:
        return {
            "user_id": self.opt_user_id,
            "tenant": self.opt_tenant,
            "role": self.opt_role,
            "win_start": self.opt_win_start,
            "win_end": self.opt_win_end,
            "revoked": self.opt_revoked,
        }


@dataclass(frozen=True)
class OpticBlankGateDecision:
    blank_id: str
    opt_allowed: bool
    opt_block_reason: str

    def serialize_opt_decision(self) -> Dict[str, Any]:
        return {
            "blank_id": self.blank_id,
            "allowed": self.opt_allowed,
            "reason_code": self.opt_block_reason,
        }


@dataclass(frozen=True)
class OpticBlankVisibilitySnapshot:
    opt_rest_gen: int
    opt_visible_ids: Tuple[str, ...] = field(default_factory=tuple)
    opt_blocked: Tuple[OpticBlankGateDecision, ...] = field(default_factory=tuple)
    opt_all_masked: bool = False
    opt_mask_reason: str = ""

    def serialize_opt_visibility(self) -> Dict[str, Any]:
        return {
            "restriction_generation": self.opt_rest_gen,
            "visible_ids": list(self.opt_visible_ids),
            "blocked": [b.serialize_opt_decision() for b in self.opt_blocked],
            "all_masked": self.opt_all_masked,
            "mask_reason": self.opt_mask_reason,
        }
