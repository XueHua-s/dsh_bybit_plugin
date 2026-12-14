"""Fingerprint behavior-bearing workspace sources and the actual native runtime."""

import hashlib
import platform
import sys
from importlib.metadata import PackageNotFoundError, version
from importlib.resources import files
from importlib.resources.abc import Traversable
from pathlib import Path

# These engine boundaries implement the study's parsing, qualification, signal
# routing, state classification, sizing/cost assumptions and evidence arithmetic.
# Execution and strategy packages are recursive so future submodules are sealed too.
_ENGINE_SOURCES = (
    "__init__.py",
    "bybit_operator_frame.py",
    "research_cli.py",
    "research_files.py",
    "research_parquet.py",
    "research_venue_archive.py",
    "research_selector_cli.py",
    "research_selector_dependencies.py",
    "research_selector_spec.py",
    "research_selector_study.py",
    "research_selector_metrics.py",
    "research_economics.py",
    "research_evaluation.py",
    "research_dca.py",
    "research_history.py",
    "research_history_capture.py",
    "research_metrics.py",
    "research_trade_performance.py",
    "strategy_selector.py",
    "strategy_regime.py",
    "strategy_registry.py",
)
_RUNTIME_PACKAGES = (
    "nautilus_trader",
    "pydantic",
    "pydantic_core",
    "annotated_types",
    "typing_extensions",
    "typing_inspection",
    "numpy",
    "pandas",
    "pyarrow",
    "msgspec",
    "fsspec",
    "pytz",
    "tzdata",
    "uvloop",
    "click",
    "portion",
    "tqdm",
    "python_dateutil",
    "six",
    "sortedcontainers",
)


def _file_digest(path: Traversable | Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def _package_sources(root: Traversable, prefix: str) -> dict[str, str]:
    result = {}
    for entry in sorted(root.iterdir(), key=lambda item: item.name):
        name = prefix + "/" + entry.name
        if entry.is_dir() and entry.name != "__pycache__":
            result.update(_package_sources(entry, name))
        elif entry.is_file() and entry.name.endswith(".py"):
            result["source:" + name] = _file_digest(entry)
    return result


def behavior_dependencies() -> dict[str, str]:
    """Return a reviewable manifest, not a package version standing in for local code."""
    result = {"source:quant_engine/" + name: _file_digest(Path(__file__).with_name(name)) for name in _ENGINE_SOURCES}
    for package in ("quant_strategies", "quant_execution"):
        result.update(_package_sources(files(package), package))
    for package in _RUNTIME_PACKAGES:
        try:
            result["runtime:" + package] = version(package)
        except PackageNotFoundError:
            result["runtime:" + package] = "not_installed_on_this_platform"
    result.update(
        {
            "runtime:python": sys.version,
            "runtime:implementation": sys.implementation.name,
            "runtime:platform": platform.platform(),
            "runtime:machine": platform.machine(),
        }
    )
    return result
