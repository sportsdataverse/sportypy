"""Tests for the flag football field classes."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pytest
from matplotlib.colors import to_rgba

import sportypy._feature_classes.flag_football as features
import sportypy.surfaces as surfaces
from sportypy.surfaces.flag_football import (
    FlagFootballField,
    IFAFFlagField,
    NFHSAFlagField,
    NFLFlagField,
)


def of_type(field, feature_class):
    """The field's features of one class."""
    return [f for f in field._features if type(f) is feature_class]


def anchors(field, feature_class):
    """The distinct anchors of one class of feature, and how many there are."""
    found = of_type(field, feature_class)
    distinct = {(round(f.x_anchor, 6), round(f.y_anchor, 6)) for f in found}
    return distinct, len(found)


def test_classes_are_exported_from_surfaces():
    assert surfaces.FlagFootballField is FlagFootballField
    assert surfaces.NFLFlagField is NFLFlagField


def test_base_class_without_a_league_draws_nothing():
    field = FlagFootballField()
    assert field.field_params == {}
    ax = field.draw()
    # the invisible data constraint, and the outlined (but empty) apron, field
    # and end zone on each side
    assert len(ax.patches) == 7
    plt.close("all")


@pytest.mark.parametrize(
    "feature_class",
    [features.YardLine, features.YardTick, features.NoRunZoneDash, features.TryMark],
)
def test_midfield_markings_are_drawn_once(feature_class):
    for make in (NFLFlagField, IFAFFlagField):
        distinct, total = anchors(make(), feature_class)
        assert len(distinct) == total


def test_try_mark_at_midfield_is_drawn_once():
    field = NFLFlagField(field_updates = {"try_mark_distances": [25.0, 30.0]})
    assert anchors(field, features.TryMark) == ({(0.0, 0.0)}, 1)


@pytest.mark.parametrize("units", ["m", "ft", "in"])
def test_marks_are_counted_in_yards_in_any_units(units):
    in_yards, converted = IFAFFlagField(), IFAFFlagField(units = units)
    for feature_class in (features.YardTick, features.NoRunZoneDash):
        assert len(of_type(converted, feature_class)) == len(of_type(in_yards, feature_class))
    assert [n.marking for n in of_type(converted, features.YardNumber)] == [
        n.marking for n in of_type(in_yards, features.YardNumber)
    ]


def test_custom_field_without_units_marks_one_unit_as_one_yard():
    field = FlagFootballField(
        field_updates = {
            "field_length": 8.0, "field_width": 4.0, "yard_tick_length": 0.5,
        }
    )
    # four ticks each side of midfield, along both sidelines and the axis
    distinct, total = anchors(field, features.YardTick)
    assert total == 21
    assert len(distinct) == total


def test_custom_field_without_units_cannot_be_converted():
    with pytest.raises(ValueError, match = "field_units"):
        FlagFootballField(
            field_updates = {"field_units": "", "field_length": 8.0}, units = "m"
        )


def test_zero_thickness_markings_are_not_drawn():
    plain = len(NFHSAFlagField().draw().patches)
    plt.close("all")
    without = NFHSAFlagField(field_updates = {"line_thickness": 0.0})
    # two goal lines and three yard lines (20 yd and 40 yd, the latter midfield)
    assert plain - len(without.draw().patches) == 5
    plt.close("all")


def test_zero_in_a_yard_number_has_a_hole():
    """Rendered pixels: the middle of a "0" is left unfilled, its side is not."""
    zero = features.YardNumber(
        marking = "0", number_width = 2.0, number_height = 1.0,
        facecolor = "#ff0000", edgecolor = "none",
    )
    fig, ax = plt.subplots(figsize = (2.0, 2.0), dpi = 100)
    ax.set(xlim = (-0.6, 0.6), ylim = (-0.6, 0.6), aspect = "equal")
    ax.axis("off")
    zero.draw(ax)
    fig.canvas.draw()
    image = np.asarray(fig.canvas.buffer_rgba())

    def color_at(x, y):
        column, row = ax.transData.transform((x, y))
        return tuple(image[image.shape[0] - int(row), int(column), :3])

    assert color_at(0.0, 0.0) == (255, 255, 255)
    assert color_at(0.28, 0.0) == (255, 0, 0)
    plt.close("all")


@pytest.mark.parametrize("marking", ["", "  "])
def test_blank_yard_number_has_no_area(marking):
    assert not features.YardNumber(marking = marking)._shows()


def test_midfield_yard_number_is_drawn_once_by_each_sideline():
    field = IFAFFlagField(field_updates = {"number_distances": [25.0]})
    found = of_type(field, features.YardNumber)
    assert sorted((n.x_anchor, n.y_anchor) for n in found) == [
        (0.0, -9.0), (0.0, 9.0),
    ]


def test_tuple_distances_are_converted():
    field = IFAFFlagField(
        field_updates = {"number_distances": (10.0, 20.0)}, units = "ft"
    )
    assert field.field_params["number_distances"] == pytest.approx([30.0, 60.0])


def spot(**extra):
    """The description of an added feature, far outside the field."""
    return {
        "class": features.TryMark, "x_anchor": 100.0, "line_width": 1.0,
        "feature_thickness": 0.1, **extra,
    }


@pytest.mark.parametrize("is_constrained", [True, False])
def test_only_constrained_added_features_are_clipped(is_constrained):
    field = NFLFlagField(spot = spot(is_constrained = is_constrained))
    ax = field.draw()
    assert (ax.patches[-1].get_clip_path() is not None) == is_constrained
    # the field's own markings are never clipped
    assert ax.patches[-2].get_clip_path() is None
    plt.close("all")


def test_added_feature_description_can_be_reused():
    description = spot()
    for _ in range(2):
        field = NFLFlagField(spot = description)
        assert of_type(field, features.TryMark)[-1].x_anchor == 100.0
    assert description == spot()


def test_plotted_points_sit_above_the_markings():
    field = IFAFFlagField()
    points = field.scatter([0.0], [0.0])
    top_feature = max(f.plot_kwargs.get("zorder", 0) for f in field._features)
    assert points.get_zorder() > top_feature
    plt.close("all")


def test_heatmap_sits_between_the_turf_and_the_markings():
    field = IFAFFlagField()
    heatmap = field.heatmap([1.0, 2.0], [1.0, 2.0])
    turf = of_type(field, features.HalfField)[0].plot_kwargs["zorder"]
    line = of_type(field, features.GoalLine)[0].plot_kwargs["zorder"]
    assert turf < heatmap.get_zorder() < line
    plt.close("all")


@pytest.mark.parametrize(
    "xlim, expected", [((-10.0, 10.0), (-13.0, 7.0)), (5.0, (2.0, 40.111_1))]
)
def test_explicit_limits_allow_for_translation(xlim, expected):
    found, _ = NFLFlagField(x_trans = 3.0)._get_plot_range_limits(xlim = xlim)
    assert np.allclose(found, expected)


def test_draw_rotation_overrides_the_field_rotation():
    field = NFLFlagField(rotation = 90.0)
    ax = field.draw(rotation = 0.0)
    assert np.ptp(ax.get_xlim()) > np.ptp(ax.get_ylim())
    plt.close("all")


def test_update_and_reset_colors():
    field = NFLFlagField()
    field.update_colors({"field": "#000000"})
    half = of_type(field, features.HalfField)[0]
    assert to_rgba(half.plot_kwargs["facecolor"]) == to_rgba("#000000")
    field.reset_colors()
    assert field.feature_colors["field"] == "#196f0c"


def test_update_and_reset_field_params():
    field = NFLFlagField(units = "ft")
    field.update_field_params({"field_width": 60.0})
    assert field.field_params["field_width"] == 60.0
    field.reset_field_params()
    assert field.field_params["field_width"] == pytest.approx(90.0)


def test_added_features_are_drawn():
    field = NFLFlagField(
        spot = {
            "class": features.TryMark, "x_anchor": 1.0, "line_width": 1.0,
            "feature_thickness": 0.1,
        }
    )
    assert of_type(field, features.TryMark)[-1].x_anchor == 1.0


def test_cani_methods(capsys):
    field = NFLFlagField()
    field.cani_plot_leagues()
    field.cani_plot_leagues("IFAF")
    field.cani_plot_leagues("xfl")
    field.cani_color_features()
    field.cani_change_dimensions()
    printed = capsys.readouterr().out
    for expected in (
        "- NFHS_D", "IFAF comes with sportypy", "XFL does not come",
        "- try_mark (#ffffff)", "- field_width (30.0)",
    ):
        assert expected in printed
