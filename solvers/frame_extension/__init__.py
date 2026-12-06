"""Deterministic solver: frame-extension-method (PLE).

Reads ONLY the raw task corpus (programme/model/catalogue/rules/site CSVs
under the seed folder) and builds the six-file method package. No grader
truth/model data is read here; truth.json is used only by the test suite as
a calibration check of independently computed values.
"""
from .solve import build_package, solve_seed

__all__ = ["build_package", "solve_seed"]
