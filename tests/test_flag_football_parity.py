"""Flag football fields against sportyR's own ``geom_flag_football()``.

tests/data/sportyr_flag_football_fixture.json holds, for each league, every
layer sportyR draws (see tests/data/README_flag_football_fixture.md). Polygons
are paired by coordinates (1e-9) as in test_football_parity.py. sportyR draws
the yard numbers as text fitted to a box, while sportypy draws them as shapes,
so each number is checked against sportyR's box, label and angle instead.
"""

import json
from pathlib import Path

import numpy as np
import pytest
from matplotlib.colors import to_rgba
from tests.test_football_parity import TOL, _matches, _split

import sportypy.surfaces.flag_football as flag
from sportypy._feature_classes.flag_football import YardNumber

FIX = json.loads(
    (Path(__file__).parent / "data/sportyr_flag_football_fixture.json").read_text()
)
FIELDS = {
    "nfl_flag": flag.NFLFlagField,
    "ifaf": flag.IFAFFlagField,
    "ifaf7": flag.IFAF7FlagField,
    "nfhs_a": flag.NFHSAFlagField,
    "nfhs_b": flag.NFHSBFlagField,
    "nfhs_c": flag.NFHSCFlagField,
    "nfhs_d": flag.NFHSDFlagField,
}
UNIT_CASES = {
    "ifaf_m_shifted": lambda: flag.IFAFFlagField(units = "m", x_trans = 3.0, y_trans = -2.0),
    "nfl_flag_ft": lambda: flag.NFLFlagField(units = "ft"),
}
# Every (reference, field) pair: each league, and the unit cases
CASES = {
    **{league: (FIX["leagues"][league], make) for league, make in FIELDS.items()},
    **{case: (FIX["unit_cases"][case], make) for case, make in UNIT_CASES.items()},
}


def polygons_of(field):
    """sportypy's visible features and their points, moved by the translation."""
    features = [f for f in field._features if f.visible]
    points = []
    for feature in features:
        df = feature._translate_feature()
        points.append((
            df["x"].to_numpy(float) + field.x_trans,
            df["y"].to_numpy(float) + field.y_trans,
        ))
    return features, points


def test_every_league_has_a_fixture():
    assert set(FIELDS) == set(FIX["leagues"])


@pytest.mark.parametrize("league", list(FIELDS))
def test_params_match_sportyr(league):
    # the fixture's JSON writes a list of one distance as that distance alone
    reference = {
        key: [value] if key.endswith("_distances") and not isinstance(value, list)
        else value
        for key, value in FIX["leagues"][league]["params"].items()
    }
    assert FIELDS[league]().field_params == reference


@pytest.mark.parametrize("case", list(CASES))
def test_every_polygon_matches_sportyr(case):
    reference, make = CASES[case]
    features, points = polygons_of(make())
    polygons, _ = _split(reference["layers"])
    used = set()
    for k, layer in enumerate(polygons):
        hit = next(
            (
                j for j in range(len(features))
                if j not in used and _matches(points[j], layer)
            ),
            None,
        )
        assert hit is not None, f"{case}: sportyR polygon {k} has no match"
        used.add(hit)
        fill = features[hit].plot_kwargs["facecolor"]
        assert to_rgba(fill) == to_rgba(layer["fill"]), (case, k)
    extra = [
        type(features[j]).__name__
        for j in range(len(features))
        if j not in used
        and not isinstance(features[j], YardNumber)
        and features[j]._shows()
    ]
    assert extra == [], f"{case}: drawn by sportypy only: {extra}"


@pytest.mark.parametrize("case", list(CASES))
def test_yard_numbers_fit_sportyr_boxes(case):
    """Each number is centered in sportyR's box and fills it one way or both."""
    reference, make = CASES[case]
    features, points = polygons_of(make())
    texts = [layer for layer in reference["layers"] if layer["geom"] != "GeomPolygon"]
    numbers = [
        (feature, xy) for feature, xy in zip(features, points)
        if isinstance(feature, YardNumber)
    ]
    assert len(numbers) == len(texts)
    for text, (feature, (x, y)) in zip(texts, numbers):
        box = text["box"]
        width = box["x_max"] - box["x_min"]
        height = box["y_max"] - box["y_min"]
        assert feature.marking == text["label"]
        assert feature.upside_down == (text["angle"] == 180)
        assert (x.min() + x.max()) / 2 == pytest.approx((box["x_min"] + box["x_max"]) / 2, abs = TOL)
        assert (y.min() + y.max()) / 2 == pytest.approx((box["y_min"] + box["y_max"]) / 2, abs = TOL)
        fill = max(np.ptp(x) / width, np.ptp(y) / height)
        assert fill == pytest.approx(1.0, abs = TOL)


@pytest.mark.parametrize("league", list(FIELDS))
def test_display_limits_match_sportyr(league):
    field = FIELDS[league]()
    for name, reference in FIX["leagues"][league]["range_limits"].items():
        xlim, ylim = field._get_plot_range_limits(name)
        assert np.allclose(xlim, reference["x"], rtol = 0, atol = TOL), name
        assert np.allclose(ylim, reference["y"], rtol = 0, atol = TOL), name


@pytest.mark.parametrize("case", list(UNIT_CASES))
def test_unit_case_limits_match_sportyr(case):
    reference = FIX["unit_cases"][case]["limits"]
    field = UNIT_CASES[case]()
    xlim, ylim = field._get_plot_range_limits("full")
    assert np.allclose(np.add(xlim, field.x_trans), reference["x"], atol = TOL)
    assert np.allclose(np.add(ylim, field.y_trans), reference["y"], atol = TOL)
