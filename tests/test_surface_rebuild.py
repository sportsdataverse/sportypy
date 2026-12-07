"""What ``update_*`` and ``reset_*`` must not lose or damage.

- features passed as ``**added_features`` survive every rebuild, and stay in
  place when an update changes the surface's units.
- a rebuild that raises leaves the surface as it was.
- dictionaries and lists passed in by the caller are not changed.
"""

import copy

import numpy as np
import pytest

from sportypy._base_classes._base_feature import BaseFeature
from sportypy._base_classes._base_surface import BaseSurface
from sportypy.surfaces.basketball import NBACourt
from sportypy.surfaces.lacrosse import NLLField
from tests.test_surface_state import CASES, CONV, IDS

OPERATIONS = ["update_colors", "update_params", "reset_colors", "reset_params"]


class Box(BaseFeature):
    """A square, standing in for a user's own feature."""

    def __init__(self, side=1.0, feature_units="ft", **kwargs):
        """Keep the square's side length."""
        self.side = side
        super().__init__(**kwargs)

    def _get_centered_feature(self):
        """Return the square's outline, centered on ``(0, 0)``."""
        return self.create_square(self.side)


def box_description():
    """Describe two squares, mirrored over the ``y`` axis."""
    return {
        "class": Box,
        "side": 2.0,
        "x_anchor": [3.0],
        "y_anchor": 1.0,
        "reflect_x": True,
        "reflect_y": False,
        "facecolor": "#ff00ff",
    }


def box_outlines(surface):
    """Return the coordinates of every added square on the surface."""
    return np.array([
        feature._translate_feature()[["x", "y"]].to_numpy(dtype=float)
        for feature in surface._features
        if isinstance(feature, Box)
    ])


def rebuild(surface, prefix, operation, updates=None):
    """Run one of the ``update_*`` or ``reset_*`` methods on ``surface``."""
    if operation == "update_colors":
        surface.update_colors({})
    elif operation == "update_params":
        getattr(surface, f"update_{prefix}_params")(updates or {})
    elif operation == "reset_colors":
        surface.reset_colors()
    else:
        getattr(surface, f"reset_{prefix}_params")()


@pytest.mark.parametrize("cls, kwargs, prefix", CASES, ids=IDS)
@pytest.mark.parametrize("operation", OPERATIONS)
def test_added_features_survive_rebuilds(cls, kwargs, prefix, operation):
    surface = cls(**kwargs, box=box_description())
    count, outlines = len(surface._features), box_outlines(surface)
    for _ in range(2):
        rebuild(surface, prefix, operation)
        assert len(surface._features) == count
        assert np.allclose(box_outlines(surface), outlines)


@pytest.mark.parametrize("cls, kwargs, prefix", CASES, ids=IDS)
@pytest.mark.parametrize("start", ["default", "in"])
def test_added_features_stay_in_place_when_units_change(cls, kwargs, prefix, start):
    surface = cls(**kwargs, units=start, box=box_description())
    outlines = box_outlines(surface)
    first = surface.surface_units()

    for units in ("cm", "m"):
        factor = CONV[units] / CONV[first]
        rebuild(surface, prefix, "update_params", {f"{prefix}_units": units})
        assert np.allclose(box_outlines(surface), outlines * factor)
        # Later rebuilds, which keep the new units, must not scale twice
        for operation in OPERATIONS:
            rebuild(surface, prefix, operation)
            assert np.allclose(box_outlines(surface), outlines * factor)

    rebuild(surface, prefix, "update_params", {f"{prefix}_units": first})
    assert np.allclose(box_outlines(surface), outlines)


@pytest.mark.parametrize("cls, kwargs, prefix", CASES, ids=IDS)
def test_feature_description_is_not_changed(cls, kwargs, prefix):
    description = box_description()
    first = cls(**kwargs, box=description)
    assert description == box_description()
    second = cls(**kwargs, box=description)
    assert len(first._features) == len(second._features)


def test_changing_a_description_later_does_not_change_a_rebuild():
    description = box_description()
    court = NBACourt(box=description)
    outlines = box_outlines(court)
    description["side"] = 50.0
    court.update_colors({})
    assert np.allclose(box_outlines(court), outlines)


def test_changing_a_nested_description_value_later_does_not_change_a_rebuild():
    description = box_description()
    court = NBACourt(box=description)
    outlines = box_outlines(court)
    description["x_anchor"][0] = 40.0
    court.update_colors({})
    assert np.allclose(box_outlines(court), outlines)


def assert_unchanged(surface, state, values):
    """Check that ``surface`` still holds the very same, unaltered state."""
    assert surface.__dict__.keys() == state.keys()
    for name, value in state.items():
        assert surface.__dict__[name] is value, name
    for name, value in values.items():
        assert surface.__dict__[name] == value, name


def snapshot(surface, prefix):
    """Record a surface's attributes and copies of the mutable ones."""
    names = (f"{prefix}_params", "feature_colors", "_features")
    state = dict(surface.__dict__)
    values = {name: copy.copy(state[name]) for name in names}
    for name in names[:2]:
        values[name] = copy.deepcopy(state[name])
    return state, values


@pytest.mark.parametrize("cls, kwargs, prefix", CASES, ids=IDS)
@pytest.mark.parametrize("operation", OPERATIONS)
def test_failed_rebuild_leaves_surface_unchanged(
    cls, kwargs, prefix, operation, monkeypatch
):
    surface = cls(**kwargs, rotation=90.0, box=box_description())
    state, values = snapshot(surface, prefix)
    initialize = BaseSurface._initialize_feature
    calls = []

    def fail_part_way(self, params):
        """Initialize a few features, then raise."""
        calls.append(params)
        if len(calls) > 3:
            raise RuntimeError("part way")
        initialize(self, params)

    monkeypatch.setattr(BaseSurface, "_initialize_feature", fail_part_way)
    with pytest.raises(RuntimeError, match="part way"):
        rebuild(surface, prefix, operation)
    assert_unchanged(surface, state, values)


@pytest.mark.parametrize(
    "cls, prefix", [(NLLField, "field"), (NBACourt, "court")], ids=["nll", "nba"]
)
def test_bad_dimension_leaves_surface_unchanged(cls, prefix):
    surface = cls()
    state, values = snapshot(surface, prefix)
    with pytest.raises(TypeError):
        rebuild(surface, prefix, "update_params", {f"{prefix}_width": "wide"})
    assert_unchanged(surface, state, values)


def test_basketball_does_not_change_the_callers_color_lists():
    colors = {
        "two_point_range": ["#111111"] * 4,
        "three_point_line": ["#222222"] * 4,
        "painted_area": ["#333333"],
        "lane_boundary": ["#444444"],
    }
    kept = copy.deepcopy(colors)
    NBACourt(color_updates=colors)
    assert colors == kept
