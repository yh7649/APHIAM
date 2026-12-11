"""Analyses run on a finished run folder: sensitivity, uncertainty, comparison, decomposition,
and the two outputs for GCAM modelers (the non-CO2 comparison and the factor inventory).

Every analysis has a module with one entry point, ``run(run_dir, settings) -> Path``, that
reads the health step's tables (``health/``) and writes its own folder under the run. All of
them are in development. The method for each is still being decided, so ``run`` stops with
:class:`aphiam.run.development.InDevelopment`. The commands and app buttons already exist.
"""

from __future__ import annotations

ANALYSES = (
    "sensitivity",
    "uncertainty",
    "comparison",
    "decomposition",
    "non_co2_comparison",
    "factor_inventory",
)
