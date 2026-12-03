from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
import math
from typing import Dict, List, Sequence, Tuple

from opticglass.glass_catalog.contracts import OpticBlankCatalogItem
from opticglass.melt_batch_metrics.contracts import (
    OpticBlankGuardrailSummary,
    OpticBlankResolvedSignal,
    OpticBlankTelemetryPoint,
)

_OPT_PRI_UNIT = "ppm"
_OPT_ALT_UNIT = "ppb"
_OPT_ALT_SCALE = Decimal("0.0010000000")


def opt_convert_to_canonical_unit(opt_val: float, opt_unit: str) -> Tuple[float, str]:
    opt_cu = opt_unit.strip()
    opt_dv = Decimal(str(opt_val))
    if opt_cu == _OPT_PRI_UNIT:
        opt_q = opt_dv.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
        return float(opt_q), _OPT_PRI_UNIT
    if opt_cu == _OPT_ALT_UNIT:
        opt_c = (opt_dv * _OPT_ALT_SCALE).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
        return float(opt_c), _OPT_PRI_UNIT
    raise ValueError(f"OPT_UNSUPPORTED_UNIT: {opt_cu}")


def opt_welford_standardize(opt_vals: Dict[str, float], opt_eps: float = 1e-9) -> Dict[str, float]:
    if not opt_vals:
        return {}
    opt_keys = sorted(opt_vals)
    opt_n = 0
    opt_mu = 0.0
    opt_m2 = 0.0
    for opt_k in opt_keys:
        opt_x = float(opt_vals[opt_k])
        opt_n += 1
        opt_d1 = opt_x - opt_mu
        opt_mu += opt_d1 / opt_n
        opt_d2 = opt_x - opt_mu
        opt_m2 += opt_d1 * opt_d2
    opt_var = max(0.0, opt_m2 / opt_n)
    opt_den = math.sqrt(opt_var + opt_eps)
    return {opt_k: (float(opt_vals[opt_k]) - opt_mu) / opt_den for opt_k in opt_keys}


def opt_time_decay(opt_samp_iso: str, opt_at: str, opt_hl_h: float = 24.0) -> float:
    opt_t0 = datetime.fromisoformat(opt_samp_iso.replace("Z", "+00:00"))
    opt_t1 = datetime.fromisoformat(opt_at.replace("Z", "+00:00"))
    opt_age = max(0.0, (opt_t1 - opt_t0).total_seconds() / 3600.0)
    return math.exp(-math.log(2.0) * opt_age / max(1.0, opt_hl_h))


def opt_compute_srm_guardrail(
    opt_readings: Sequence[OpticBlankTelemetryPoint],
    opt_at: str,
) -> OpticBlankGuardrailSummary:
    _ = (opt_readings, opt_at)
    return OpticBlankGuardrailSummary()


def opt_resolve_point_in_time_signals(
    glass_blanks: Sequence[OpticBlankCatalogItem],
    opt_readings: Sequence[OpticBlankTelemetryPoint],
    opt_at: str,
) -> Dict[str, OpticBlankResolvedSignal]:
    opt_latest: Dict[str, OpticBlankTelemetryPoint] = {}
    opt_late = set()
    for opt_obs in opt_readings:
        if opt_obs.opt_sampled_at <= opt_at and opt_obs.opt_arrived_at <= opt_at:
            opt_prev = opt_latest.get(opt_obs.blank_id)
            if opt_prev is None or (opt_obs.opt_sampled_at, opt_obs.opt_arrived_at) >= (opt_prev.opt_sampled_at, opt_prev.opt_arrived_at):
                opt_latest[opt_obs.blank_id] = opt_obs
        else:
            opt_late.add(opt_obs.blank_id)

    opt_nums: Dict[str, float] = {}
    opt_st: Dict[str, Tuple[str, str, str, float]] = {}
    for glass_blank in sorted(glass_blanks, key=lambda x: x.blank_id):
        opt_obs = opt_latest.get(glass_blank.blank_id)
        if opt_obs is not None:
            try:
                opt_cv, _ = opt_convert_to_canonical_unit(opt_obs.opt_obs_val, opt_obs.opt_obs_unit)
                opt_dc = opt_time_decay(opt_obs.opt_sampled_at, opt_at)
                opt_nums[glass_blank.blank_id] = opt_cv
                opt_st[glass_blank.blank_id] = ("telemetry_live", opt_obs.opt_schema_ver, "", opt_dc)
                continue
            except ValueError:
                pass
        opt_fbr = "OPT_TELEMETRY_LATE_FALLBACK" if glass_blank.blank_id in opt_late else "OPT_CATALOG_NOMINAL_FALLBACK"
        opt_nums[glass_blank.blank_id] = float(glass_blank.refractive_tol)
        opt_st[glass_blank.blank_id] = ("catalog_fallback", "nominal", opt_fbr, 1.0)

    opt_zmap = opt_welford_standardize(opt_nums)
    opt_res: Dict[str, OpticBlankResolvedSignal] = {}
    for opt_iid in sorted(opt_nums):
        opt_sk, opt_sv, opt_fb, opt_dc = opt_st[opt_iid]
        opt_res[opt_iid] = OpticBlankResolvedSignal(
            blank_id=opt_iid,
            opt_canon_val=opt_nums[opt_iid],
            opt_obs_unit=_OPT_PRI_UNIT,
            opt_zscore=opt_zmap.get(opt_iid, 0.0),
            opt_src_kind=opt_sk,
            opt_schema_ver=opt_sv,
            opt_fb_reason=opt_fb,
            opt_decay=opt_dc,
        )
    return opt_res
