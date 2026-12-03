"""光学棱镜毛坯跨语采购检索后端服务包。"""

from opticglass.db_store import OpticMeltLedger, resolve_opt_db_path
from opticglass.pipeline import BlankSourcePipeline
from opticglass.seed_loader import load_opt_baseline_seed, load_opt_dirty_bundle

PACKAGE_NAME = "opticglass"
SERVICE_TITLE = "光学棱镜毛坯跨语采购检索"
DEFAULT_PORT = 18254
DEFAULT_ENDPOINT = "/api/v1/blanks"
METRIC_FIELD = "refractive_tol"
METRIC_UNIT = "ppm"
ALT_METRIC_UNIT = "ppb"
ZONE_FIELD = "glass_series"
ARCHETYPE_MODE = "lexicon"
RESULT_COLLECTION_KEY = "blank_offers"


def describe_opt_package() -> dict[str, object]:
    """返回服务包元信息，便于自检与路由清单核对。"""
    return {
        "package": PACKAGE_NAME,
        "title": SERVICE_TITLE,
        "port": DEFAULT_PORT,
        "endpoint": DEFAULT_ENDPOINT,
        "metric": METRIC_FIELD,
        "unit": METRIC_UNIT,
        "zone_field": ZONE_FIELD,
        "mode": ARCHETYPE_MODE,
    }


__all__ = [
    "ARCHETYPE_MODE",
    "DEFAULT_ENDPOINT",
    "DEFAULT_PORT",
    "METRIC_FIELD",
    "METRIC_UNIT",
    "PACKAGE_NAME",
    "RESULT_COLLECTION_KEY",
    "SERVICE_TITLE",
    "ZONE_FIELD",
    "OpticMeltLedger",
    "BlankSourcePipeline",
    "describe_opt_package",
    "load_opt_baseline_seed",
    "load_opt_dirty_bundle",
    "resolve_opt_db_path",
]
