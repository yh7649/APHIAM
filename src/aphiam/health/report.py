"""Tables and figures from the health step, for the primary CRF.

- ``tables/avoided_deaths_region.csv`` and ``tables/exposure_region.csv``: the whole region,
  every scenario and year.
- ``figures/avoided_deaths.png``: avoided deaths against the reference, with the CRF's range.
- ``figures/exposure.png``: population-weighted PM2.5 from the region's emissions.
- ``figures/avoided_deaths_map_<scenario>_<year>.png``: avoided deaths per 100,000 people by
  admin unit in the last year.
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from aphiam.health.baseline import HealthBaseline  # noqa: E402


def write_report(health_dir: Path, baseline: HealthBaseline, figures: Path, tables: Path) -> Path:
    manifest = json.loads((health_dir / "manifest.json").read_text(encoding="utf-8"))
    crf_id, reference = manifest["primary_crf_id"], manifest["reference_scenario"]
    avoided = pd.read_csv(health_dir / "avoided_deaths.csv")
    avoided = avoided.loc[avoided["crf_id"].eq(crf_id)]
    exposure = pd.read_csv(health_dir / "exposure.csv")
    figures.mkdir(parents=True, exist_ok=True)
    tables.mkdir(parents=True, exist_ok=True)
    note = "" if manifest["inmap_converged"] else " (InMAP not converged: diagnostic only)"

    region = avoided.loc[avoided["level"].eq("region")].sort_values(["scenario", "year"])
    region.to_csv(tables / "avoided_deaths_region.csv", index=False)
    region_exposure = exposure.loc[exposure["level"].eq("region")].sort_values(
        ["scenario", "year"]
    )
    region_exposure.to_csv(tables / "exposure_region.csv", index=False)

    fig, ax = plt.subplots(figsize=(7, 4))
    for scenario, rows in region.groupby("scenario"):
        ax.plot(rows["year"], rows["avoided_deaths"], marker="o", label=scenario)
        ax.fill_between(
            rows["year"], rows["avoided_deaths_ci_low"], rows["avoided_deaths_ci_high"], alpha=0.2
        )
    ax.axhline(0, color="gray", linewidth=0.8)
    ax.set(xlabel="Year", ylabel=f"Avoided deaths vs {reference}", title=f"{crf_id}{note}")
    ax.legend()
    fig.tight_layout()
    fig.savefig(figures / "avoided_deaths.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 4))
    for scenario, rows in region_exposure.groupby("scenario"):
        ax.plot(rows["year"], rows["TotalPM25"], marker="o", label=scenario)
    ax.set(
        xlabel="Year",
        ylabel="Population-weighted PM2.5 (µg/m³)",
        title=f"PM2.5 from the region's emissions{note}",
    )
    ax.legend()
    fig.tight_layout()
    fig.savefig(figures / "exposure.png", dpi=150)
    plt.close(fig)

    level = baseline.admin_level
    last = int(avoided["year"].max())
    units = avoided.loc[avoided["level"].eq(level) & avoided["year"].eq(last)]
    people = exposure.loc[exposure["level"].eq(level) & exposure["year"].eq(last)]
    for scenario, rows in units.groupby("scenario"):
        rows = rows.merge(
            people.loc[people["scenario"].eq(scenario), ["area_id", "population"]], on="area_id"
        )
        rows["per_100k"] = rows["avoided_deaths"] / rows["population"] * 100_000
        shapes = baseline.units.merge(rows, left_on="admin_id", right_on="area_id")
        fig, ax = plt.subplots(figsize=(6, 7))
        shapes.plot(column="per_100k", cmap="viridis", legend=True, ax=ax, linewidth=0.1)
        ax.set_axis_off()
        ax.set_title(
            "Avoided deaths per 100,000 population (all ages, crude)\n"
            f"{scenario} vs {reference}, {last}{note}",
            fontsize=10,
        )
        fig.tight_layout()
        fig.savefig(figures / f"avoided_deaths_map_{scenario}_{last}.png", dpi=150)
        plt.close(fig)
    return figures / "avoided_deaths.png"
