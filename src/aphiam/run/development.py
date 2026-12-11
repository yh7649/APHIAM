"""Features APHIAM shows but cannot run yet.

Each has its command, option and place in the run already, so the app can list it and the
CLI can accept it. Running it stops with :class:`InDevelopment` and says what is missing.
When one is built, its entry leaves :data:`FEATURES`. ``screen`` says where the app shows
the feature, so each screen reads its own grayed-out entries from here rather than from a
list of its own.
"""

from __future__ import annotations

from typing import NoReturn

FEATURES = {
    "macro": (
        "MACRO for the power sector: replacing GCAM's power-sector activity with a MACRO "
        "run before the emissions step"
    ),
    "inmap_fork": (
        "Building InMAP from a fork's source (a `build_from` link in configs/inmap/); "
        "a fork that publishes release binaries can be pinned like Global InMAP"
    ),
    "inmap_data": "Choosing other InMAP model data files than the pinned release's",
    "cluster_submit": (
        "Cluster mode 1: APHIAM installed on the cluster submits one job per scenario-year"
    ),
    "cluster_folder": (
        "Cluster mode 2: APHIAM writes a ready-to-submit folder (inputs and job script) "
        "and imports the results"
    ),
    "sensitivity": "Sensitivity analysis across emissions, exposure and health assumptions",
    "uncertainty": (
        "Monte Carlo uncertainty intervals that also propagate concentration, population and "
        "baseline-rate uncertainty"
    ),
    "comparison": "Scenario comparison beyond each scenario against the reference",
    "decomposition": (
        "Decomposing changes in deaths into population growth, aging, baseline mortality "
        "and exposure"
    ),
    "non_co2_comparison": (
        "GCAM's own non-CO2 emissions compared with the regional ones, by sector, pollutant "
        "and year; needs the factor table planned for the emissions schema"
    ),
    "factor_inventory": (
        "The emission factor table GCAM developers can feed back; needs the "
        "factor table planned for the emissions schema"
    ),
}

# Where the app shows each feature, grayed out, and the command that will run it.
PLACES = {
    "macro": ("run", "aphiam run activity --power-sector macro"),
    "inmap_fork": ("setup", "configs/inmap/<fork>.yaml with build_from:"),
    "inmap_data": ("setup", "configs/inmap/<name>.yaml with other model_data_* keys"),
    "cluster_submit": ("run", "aphiam run inmap --cluster submit"),
    "cluster_folder": ("run", "aphiam run inmap --cluster folder"),
    "sensitivity": ("analysis", "aphiam analysis sensitivity"),
    "uncertainty": ("analysis", "aphiam analysis uncertainty"),
    "comparison": ("analysis", "aphiam analysis comparison"),
    "decomposition": ("analysis", "aphiam analysis decomposition"),
    "non_co2_comparison": ("results", "aphiam analysis non_co2_comparison"),
    "factor_inventory": ("results", "aphiam analysis factor_inventory"),
}


class InDevelopment(RuntimeError):
    """A feature that is listed but not available yet."""


def not_available(feature: str) -> NoReturn:
    raise InDevelopment(f"{FEATURES[feature]} is in development and not available yet.")


def listed(screen: str | None = None) -> list[dict[str, str]]:
    """The in-development features, for the app: name, description, screen and command."""
    out = []
    for name, description in FEATURES.items():
        place, command = PLACES.get(name, ("", ""))
        if screen is None or place == screen:
            out.append(
                {"name": name, "description": description, "screen": place, "command": command}
            )
    return out
