from __future__ import annotations

import geopandas as gpd
import numpy as np
import pytest
from shapely.geometry import box

from aphiam.correction.fields import grid_fingerprint
from aphiam.correction.settings import CorrectionError, parse
from aphiam.correction.terms import (
    CorrectionTerms,
    apply_terms,
    compute_terms,
    counts,
    fill_nearest,
)

NAN = np.nan


def test_additive_terms_are_target_minus_base_and_floor_at_zero() -> None:
    term, status = compute_terms(
        np.array([5.0, 10.0, 2.0]), np.array([20.0, 4.0, NAN]), "additive"
    )
    assert term[:2] == pytest.approx([15.0, -6.0]) and np.isnan(term[2])
    assert status.tolist() == ["target", "target", "no_target"]
    corrected, clamped = apply_terms(np.array([1.0, 3.0, 7.0]), term, "additive")
    # 3 - 6 is below zero and is set to zero. The cell without a term keeps its raw value.
    assert corrected.tolist() == pytest.approx([16.0, 0.0, 7.0])
    assert clamped.tolist() == [False, True, False]


def test_ratio_terms_are_target_over_base_and_need_a_positive_base() -> None:
    term, status = compute_terms(np.array([5.0, 0.0, 2.0]), np.array([20.0, 4.0, 3.0]), "ratio")
    assert term[0] == pytest.approx(4.0) and np.isnan(term[1]) and term[2] == pytest.approx(1.5)
    assert status.tolist() == ["target", "base_not_positive", "target"]
    corrected, clamped = apply_terms(np.array([2.0, 9.0, -1.0]), term, "ratio")
    assert corrected.tolist() == pytest.approx([8.0, 9.0, 0.0])
    assert clamped.tolist() == [False, False, True]


def _cells(n: int) -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(geometry=[box(i, 0, i + 1, 1) for i in range(n)], crs="EPSG:4326")


def test_a_cell_without_a_target_stays_raw_or_takes_its_nearest_term() -> None:
    term, status = compute_terms(np.zeros(4), np.array([1.0, NAN, NAN, 4.0]), "additive")
    assert counts(status, 10) == {
        "target": 2,
        "nearest": 0,
        "no_base": 0,
        "no_target": 2,
        "base_not_positive": 0,
        "outside_domain": 6,
        "corrected": 2,
    }
    filled, filled_status = fill_nearest(term, status, _cells(4))
    assert filled.tolist() == pytest.approx([1.0, 1.0, 4.0, 4.0])
    assert filled_status.tolist() == ["target", "nearest", "nearest", "target"]
    assert counts(filled_status, 4)["corrected"] == 4


def test_a_cell_without_a_base_value_is_flagged_and_can_take_its_nearest_term() -> None:
    base = np.array([NAN, 5.0, 4.0])
    for form in ("additive", "ratio"):
        term, status = compute_terms(base, np.array([12.0, 10.0, NAN]), form)
        assert status.tolist() == ["no_base", "target", "no_target"]
        assert np.isnan(term[0]) and np.isnan(term[2])
        assert counts(status, 3)["corrected"] == 1 and counts(status, 3)["no_base"] == 1
    term, status = compute_terms(base, np.array([12.0, 10.0, NAN]), "additive")
    filled, filled_status = fill_nearest(term, status, _cells(3))
    assert filled.tolist() == pytest.approx([5.0, 5.0, 5.0])
    assert filled_status.tolist() == ["nearest", "target", "nearest"]


def test_terms_refuse_an_output_on_another_grid() -> None:
    grid = _cells(3).assign(TotalPM25=[1.0, 2.0, 3.0])
    terms = CorrectionTerms(
        form="additive",
        cells=np.array([0, 2]),
        term=np.array([10.0, -5.0]),
        grid=grid_fingerprint(grid),
        manifest={},
    )
    corrected, clamped = terms.apply(grid)
    assert corrected["TotalPM25"].tolist() == pytest.approx([11.0, 2.0, 0.0])
    assert corrected["TotalPM25_raw"].tolist() == pytest.approx([1.0, 2.0, 3.0])
    assert clamped == 1
    with pytest.raises(CorrectionError, match="grid of 3 cells"):
        terms.apply(_cells(4).assign(TotalPM25=0.0))


BLOCK = {
    "status": "provisional",
    "form": "additive",
    "base": {"kind": "run", "scenario": "ref", "year": 2021},
    "target": {
        "kind": "satellite",
        "files_setting": "APHIAM_SATELLITE_PM25_DIR",
        "file_pattern": "sat_{year}.nc",
        "variable": "PM25",
        "years": [2019, 2020],
        "min_valid_share": 0.0,
    },
    "evaluation": {"metrics": ["n", "rmse"], "held_out": "external_target"},
    "missing": "none",
    "domain_margin_degrees": 1.0,
}


def test_the_block_must_name_every_open_choice() -> None:
    settings = parse(BLOCK)
    # grid_mismatch only stops a run, so it is the one key with a default.
    assert settings.missing == "none" and settings.grid_mismatch == "refuse"
    assert settings.evaluation_run() == ("ref", 2021)
    keys = ("status", "form", "base", "target", "evaluation", "missing", "domain_margin_degrees")
    for key in keys:
        with pytest.raises(CorrectionError, match=key):
            parse({k: v for k, v in BLOCK.items() if k != key})
    no_share = BLOCK | {
        "target": {k: v for k, v in BLOCK["target"].items() if k != "min_valid_share"}
    }
    with pytest.raises(CorrectionError, match="min_valid_share"):
        parse(no_share)
    with pytest.raises(CorrectionError, match="form is one of"):
        parse(BLOCK | {"form": "multiplicative"})
    with pytest.raises(CorrectionError, match="leave_one_out"):
        parse(
            BLOCK
            | {
                "target": {"kind": "monitors", "years": [2021]},
                "evaluation": {"metrics": ["n"], "held_out": "external_target"},
            }
        )
    with pytest.raises(CorrectionError, match="metrics names"):
        parse(BLOCK | {"evaluation": {"metrics": ["R2"], "held_out": "external_target"}})
    assert parse(BLOCK).sha256 != parse(BLOCK | {"form": "ratio"}).sha256


def test_missing_satellite_files_stop_with_a_clear_message(tmp_path, monkeypatch) -> None:
    from aphiam.correction.settings import target_files

    target = parse(BLOCK).target
    monkeypatch.delenv("APHIAM_SATELLITE_PM25_DIR", raising=False)
    with pytest.raises(CorrectionError, match="APHIAM_SATELLITE_PM25_DIR"):
        target_files(target)
    monkeypatch.setenv("APHIAM_SATELLITE_PM25_DIR", str(tmp_path))
    (tmp_path / "sat_2019.nc").write_bytes(b"")
    with pytest.raises(CorrectionError, match="missing for 2020"):
        target_files(target)
    (tmp_path / "sat_2020.nc").write_bytes(b"")
    assert sorted(target_files(target)) == [2019, 2020]
