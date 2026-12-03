"""Tests for where plotted data sits among a surface's features.

``BaseSurfacePlot`` draws heatmaps, hexbins and contours at one zorder and
scatter points and arrows at a higher one, so every surface must draw its areas
(turf, ice, wood) below the first and its markings between the two.
"""

import inspect

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pytest
from matplotlib.colors import ListedColormap, to_rgba

import sportypy.surfaces as surfaces
from sportypy._base_classes._base_surface import BaseSurface
from sportypy._base_classes._base_surface_plot import BaseSurfacePlot


def plot_zorder(method):
    """The default zorder of a ``BaseSurfacePlot`` plotting method."""
    return inspect.signature(getattr(BaseSurfacePlot, method)).parameters["zorder"].default


# The most a colour channel (0 to 255) may differ where two abutting polygons
# are anti-aliased in the other order; one covering another differs far more
SEAM_TOLERANCE = 64

HEATMAP_ZORDER = plot_zorder("heatmap")
SCATTER_ZORDER = plot_zorder("scatter")

SURFACES = sorted(
    name
    for name, cls in vars(surfaces).items()
    if inspect.isclass(cls)
    and issubclass(cls, BaseSurface)
    and not inspect.isabstract(cls)
)
LACROSSE = [
    name
    for name in SURFACES
    if issubclass(getattr(surfaces, name), surfaces.LacrosseField)
    and name != "LacrosseField"
]
LACROSSE_AREAS = {
    "FieldApron",
    "DefensiveZone",
    "NeutralZone",
    "OffensiveZone",
    "RefereeCreaseFill",
    "ChangeAreaFill",
    "PlayerBenchAreaFill",
    "PenaltyBoxFill",
    "OffFieldOfficialsBox",
    "GoalCircleFill",
}


def drawing_order(surface):
    """The surface's feature class names, bottom to top.

    matplotlib draws by zorder and keeps the order of addition among equals,
    which ``sorted`` does too.
    """
    features = sorted(surface._features, key=lambda f: f.plot_kwargs.get("zorder", 1))
    return [type(f).__name__ for f in features]


def zorders(surface, name):
    """The zorders of every feature of class ``name`` on ``surface``."""
    return [f.plot_kwargs["zorder"] for f in surface._features if type(f).__name__ == name]


def pixel(ax, point):
    """The rendered RGBA colour, from 0 to 1, at ``point`` in data coordinates."""
    ax.figure.canvas.draw()
    image = np.asarray(ax.figure.canvas.buffer_rgba())
    col, row = ax.transData.transform(point)
    # The image's first row is the top; display coordinates start at the bottom
    return image[image.shape[0] - int(row) - 1, int(col)] / 255.0


def zoom(ax, point, half_width=1.0):
    """Show only a small window around ``point``, so thin lines cover pixels."""
    ax.set_xlim(point[0] - half_width, point[0] + half_width)
    ax.set_ylim(point[1] - half_width, point[1] + half_width)


def goal_circle_points(field):
    """A point on the goal circle's line and one on the turf inside it."""
    p = field.field_params
    goal_x = p["field_length"] / 2.0 - p["goal_line_center_to_end_line"]
    radius = p["goal_circle_radius"]
    on_line = (goal_x - radius + p["goal_circle_thickness"] / 2.0, 0.0)
    on_turf = (goal_x - radius / 2.0, radius / 4.0)
    return on_line, on_turf


def red_heatmap(field, ax):
    """Cover the whole field in a solid red heatmap."""
    p = field.field_params
    x, y = np.meshgrid(
        np.linspace(-p["field_length"] / 2.0, p["field_length"] / 2.0, 400),
        np.linspace(-p["field_width"] / 2.0, p["field_width"] / 2.0, 200),
    )
    field.heatmap(x.ravel(), y.ravel(), ax=ax, cmap=ListedColormap(["#ff0000"]))


@pytest.fixture(autouse=True)
def close_figures():
    """Close every figure a test opened."""
    yield
    plt.close("all")


@pytest.mark.parametrize("name", SURFACES)
def test_scatter_is_above_every_feature(name):
    """No feature may cover scatter points or arrows."""
    surface = getattr(surfaces, name)()
    covering = {
        type(f).__name__
        for f in surface._features
        if f.plot_kwargs.get("zorder", 1) >= SCATTER_ZORDER
    }
    assert not covering


@pytest.mark.parametrize("name", LACROSSE)
def test_lacrosse_areas_and_markings_surround_heatmaps(name):
    """Lacrosse areas sit below heatmaps and every marking above them."""
    field = getattr(surfaces, name)()
    for feature in field._features:
        kind = type(feature).__name__
        zorder = feature.plot_kwargs["zorder"]
        assert (zorder < HEATMAP_ZORDER) == (kind in LACROSSE_AREAS), (kind, zorder)


@pytest.mark.parametrize("name", LACROSSE)
def test_lacrosse_scatter_covers_a_marking(name):
    """A scatter point on the goal circle's line is visible."""
    field = getattr(surfaces, name)()
    on_line, _ = goal_circle_points(field)
    ax = field.draw()
    field.scatter([on_line[0]], [on_line[1]], ax=ax, color="#ff0000", s=2000)
    zoom(ax, on_line)
    assert pixel(ax, on_line) == pytest.approx(to_rgba("#ff0000"), abs=0.01)


@pytest.mark.parametrize("name", LACROSSE)
def test_lacrosse_heatmap_is_between_turf_and_markings(name):
    """A heatmap covers the turf inside the goal circle but not its line."""
    field = getattr(surfaces, name)()
    on_line, on_turf = goal_circle_points(field)
    ax = field.draw()
    red_heatmap(field, ax)
    zoom(ax, on_turf)
    assert pixel(ax, on_turf) == pytest.approx(to_rgba("#ff0000"), abs=0.01)
    zoom(ax, on_line, half_width=0.25)
    line = to_rgba(field.feature_colors["goal_circle"])
    assert pixel(ax, on_line) == pytest.approx(line, abs=0.01)


@pytest.mark.parametrize("name", LACROSSE)
def test_lacrosse_looks_as_in_sportyr(name):
    """The two layers render as sportyR's one-by-one drawing order.

    The one intended difference: the change area's fill is under its outline.
    """
    field = getattr(surfaces, name)()

    def render():
        """The field's pixels."""
        fig, ax = plt.subplots(figsize=(12, 8), dpi=150)
        field.draw(ax=ax)
        fig.canvas.draw()
        return np.asarray(fig.canvas.buffer_rgba()).astype(int)

    layered = render()
    # The features are held in sportyR's order: stack them one by one
    for zorder, feature in enumerate(field._features, start=1):
        # Move each change area fill below both copies of the outline
        below_outline = 2.5 if type(feature).__name__ == "ChangeAreaFill" else 0.0
        feature.plot_kwargs["zorder"] = zorder - below_outline
    assert np.abs(layered - render()).max() <= SEAM_TOLERANCE


def test_softball_pitchers_circle_is_above_heatmaps():
    """The pitcher's circle is a chalk line, not part of the dirt."""
    assert all(z > HEATMAP_ZORDER for z in zorders(surfaces.SoftballField(), "PitchersCircle"))


def test_tennis_apron_is_below_heatmaps_and_lines():
    """The apron is an area: heatmaps cover it, as sportyR draws it first."""
    court = surfaces.TennisCourt()
    assert all(z < HEATMAP_ZORDER for z in zorders(court, "CourtApron"))
    order = drawing_order(court)
    assert order.index("CourtApron") < order.index("Baseline")


def test_basketball_restricted_arc_keeps_sportyr_order():
    """sportyR draws the restricted arc, then the ring, net and backboard."""
    order = drawing_order(surfaces.NBACourt())
    arc = order.index("RestrictedArc")
    for above in ("BasketRing", "Net", "Backboard"):
        assert arc < order.index(above)
