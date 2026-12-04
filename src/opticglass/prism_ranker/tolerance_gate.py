"""询盘折射率公差上限解析与候选硬性门限判定。

询盘可能通过显式参数或自然语言（如 "公差≤4 ppm"、"5000ppb 以内"）给出公差上限。
统一换算到主基准量纲 ppm 后，用于：

- 实测确认值超出上限的批次硬性剔除，不得列为达标；
- 目录标称回退批次只按目录值做门限判断，并保留待复测标记。
"""

from __future__ import annotations

import re
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, Optional, Sequence

from opticglass.glass_catalog.contracts import OpticBlankCatalogItem
from opticglass.melt_batch_metrics.contracts import OpticBlankResolvedSignal
from opticglass.melt_batch_metrics.anneal_feed import opt_convert_to_canonical_unit
from opticglass.prism_ranker.contracts import (
    OpticBlankRejectedTolerance,
    OpticBlankToleranceBasis,
)

# 例如：公差<=4ppm / 公差 5000 ppb 以内 / tolerance ≤ 4.5 ppm
_OPT_TOL_PATTERN = re.compile(
    r"(?:公差|容差|tolerance|tol(?:erance)?)\D{0,8}?"
    r"(?P<num>\d+(?:\.\d+)?)\s*(?P<unit>ppm|ppb)",
    re.IGNORECASE,
)
# 例如：4ppm 以内 / 10 ppb 上限
_OPT_LIMIT_PATTERN = re.compile(
    r"(?P<num>\d+(?:\.\d+)?)\s*(?P<unit>ppm|ppb)\s*(?:以内|上限|之内|max(?:imum)?|limit)",
    re.IGNORECASE,
)


def opt_parse_tolerance_limit(
    opt_explicit: Optional[Any] = None,
    opt_unit: str = "ppm",
    opt_query_text: str = "",
) -> Optional[float]:
    """把询盘公差上限解析为 ppm 标量；无上限时返回 None。

    优先使用显式参数（数值 + 单位，支持 ppb 换算），其次从询盘文本提取。
    """
    if opt_explicit is not None and str(opt_explicit).strip() != "":
        try:
            raw = float(opt_explicit)
        except (TypeError, ValueError) as exc:
            raise ValueError("OPT_INVALID_TOLERANCE_LIMIT") from exc
        if raw < 0:
            raise ValueError("OPT_INVALID_TOLERANCE_LIMIT")
        ppm_val, _ = opt_convert_to_canonical_unit(raw, str(opt_unit).strip() or "ppm")
        return float(Decimal(str(ppm_val)).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP))

    text = str(opt_query_text or "")
    for pattern in (_OPT_TOL_PATTERN, _OPT_LIMIT_PATTERN):
        match = pattern.search(text)
        if match:
            raw = float(match.group("num"))
            ppm_val, _ = opt_convert_to_canonical_unit(raw, match.group("unit").lower())
            return float(Decimal(str(ppm_val)).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP))
    return None


def opt_build_tolerance_basis(
    glass_blank: OpticBlankCatalogItem,
    opt_sig: OpticBlankResolvedSignal,
    opt_limit_ppm: Optional[float],
) -> OpticBlankToleranceBasis:
    """为单个清单候选构造可审计的折射率公差依据。"""
    within = True if opt_limit_ppm is None else opt_sig.opt_canon_val <= opt_limit_ppm
    is_live = opt_sig.opt_src_kind == "telemetry_live"
    return OpticBlankToleranceBasis(
        opt_basis=opt_sig.opt_src_kind,
        opt_used_ppm=opt_sig.opt_canon_val,
        opt_catalog_nominal_ppm=float(glass_blank.refractive_tol),
        opt_limit_ppm=opt_limit_ppm,
        opt_within_limit=within,
        opt_sampled_at=opt_sig.opt_sampled_at if is_live else "",
        opt_arrived_at=opt_sig.opt_arrived_at if is_live else "",
        opt_raw_value=opt_sig.opt_raw_val if is_live else None,
        opt_raw_unit=opt_sig.opt_raw_unit if is_live else "",
        opt_pending_recheck=opt_sig.opt_pending_reading,
    )


def opt_apply_tolerance_gate(
    opt_hits: Sequence[str],
    opt_imap: Dict[str, OpticBlankCatalogItem],
    opt_smap: Dict[str, OpticBlankResolvedSignal],
    opt_limit_ppm: Optional[float],
) -> tuple[tuple[str, ...], tuple[OpticBlankRejectedTolerance, ...]]:
    """按询盘公差上限执行硬性门限。

    只有「查询时点已确认的实测读数」超限时才剔除并记录证据；
    目录回退（含在途未确认）候选不依据尚不可见的读数剔除，仅保留待复测标记，
    避免缺货急单被晚到的退火质检记录永久阻塞。
    """
    if opt_limit_ppm is None:
        return tuple(opt_hits), ()

    kept: list[str] = []
    rejected: list[OpticBlankRejectedTolerance] = []
    for blank_id in opt_hits:
        sig = opt_smap[blank_id]
        if sig.opt_src_kind == "telemetry_live" and sig.opt_canon_val > opt_limit_ppm:
            item = opt_imap[blank_id]
            rejected.append(
                OpticBlankRejectedTolerance(
                    blank_id=blank_id,
                    blank_title=item.blank_title,
                    opt_measured_ppm=sig.opt_canon_val,
                    opt_limit_ppm=opt_limit_ppm,
                    opt_sampled_at=sig.opt_sampled_at,
                    opt_arrived_at=sig.opt_arrived_at,
                )
            )
            continue
        kept.append(blank_id)
    return tuple(kept), tuple(rejected)
