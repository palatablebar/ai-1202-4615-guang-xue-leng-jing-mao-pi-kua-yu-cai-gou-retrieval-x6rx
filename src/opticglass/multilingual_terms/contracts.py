from dataclasses import dataclass, field
from typing import Any, Dict, Tuple


@dataclass(frozen=True)
class OpticBlankTermRule:
    opt_rule_id: str
    opt_alias_src: str
    opt_canon_dst: str
    opt_rule_prio: int
    opt_equiv_grp: str
    opt_eff_start: str
    opt_eff_end: str

    def serialize_opt_rule(self) -> Dict[str, Any]:
        return {
            "rule_id": self.opt_rule_id,
            "source_phrase": self.opt_alias_src,
            "canonical_phrase": self.opt_canon_dst,
            "priority": self.opt_rule_prio,
            "equiv_group": self.opt_equiv_grp,
            "eff_start": self.opt_eff_start,
            "eff_end": self.opt_eff_end,
        }


@dataclass(frozen=True)
class OpticBlankTokenSpan:
    opt_surface: str
    opt_normalized: str
    opt_orig_start: int
    opt_orig_end: int
    opt_rewritten: str
    opt_rule_id: str = ""

    def serialize_opt_span(self) -> Dict[str, Any]:
        return {
            "surface": self.opt_surface,
            "normalized": self.opt_normalized,
            "orig_start": self.opt_orig_start,
            "orig_end": self.opt_orig_end,
            "rewritten": self.opt_rewritten,
            "rule_id": self.opt_rule_id,
        }


@dataclass(frozen=True)
class OpticBlankOverlapWarning:
    opt_alias_src: str
    opt_first_rule: str
    opt_second_rule: str
    opt_ov_start: str
    opt_ov_end: str

    def serialize_opt_overlap(self) -> Dict[str, Any]:
        return {
            "source_phrase": self.opt_alias_src,
            "first_rule_id": self.opt_first_rule,
            "second_rule_id": self.opt_second_rule,
            "overlap_start": self.opt_ov_start,
            "overlap_end": self.opt_ov_end,
        }


@dataclass(frozen=True)
class OpticBlankParsedQuery:
    blank_query: str
    opt_norm_query: str
    opt_rewritten_query: str
    opt_lex_gen: int
    opt_spans: Tuple[OpticBlankTokenSpan, ...] = field(default_factory=tuple)
    opt_terms: Tuple[str, ...] = field(default_factory=tuple)
    opt_equiv_map: Dict[str, Tuple[str, ...]] = field(default_factory=dict)
    opt_overlaps: Tuple[OpticBlankOverlapWarning, ...] = field(default_factory=tuple)
    opt_carryover: Tuple[str, ...] = field(default_factory=tuple)

    def serialize_opt_query(self) -> Dict[str, Any]:
        return {
            "raw_text": self.blank_query,
            "normalized_text": self.opt_norm_query,
            "rewritten_text": self.opt_rewritten_query,
            "lexicon_generation": self.opt_lex_gen,
            "spans": [sp.serialize_opt_span() for sp in self.opt_spans],
            "expanded_terms": list(self.opt_terms),
            "equivalence_classes": {k: list(v) for k, v in self.opt_equiv_map.items()},
            "overlaps": [ow.serialize_opt_overlap() for ow in self.opt_overlaps],
            "context_carryover": list(self.opt_carryover),
        }
