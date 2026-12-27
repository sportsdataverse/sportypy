"""Extensions of the ``BaseFeature`` class specific to flag football fields.

Ported from sportyR's ``R/features-flag-football.R``: each class draws the
shape of the sportyR function of the same name (``flag_football_<name>``). The
yard numbers, which sportyR draws as text fitted to a box, are drawn here as
polygons of the digits' outlines fitted to the same box.
"""

from functools import lru_cache

import numpy as np
import pandas as pd
from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextPath

from sportypy._base_classes._base_feature import BaseFeature

# The font of the yard numbers. DejaVu Sans ships with matplotlib, so the
# numbers are drawn the same on every machine
NUMBER_FONT = "DejaVu Sans"

# The size at which the digits are traced before they are scaled to their box.
# matplotlib flattens a glyph's curves to within a fixed distance, so a large
# size gives smooth outlines
TRACE_SIZE = 1000.0


class BaseFlagFootballFeature(BaseFeature):
    """An extension of the ``BaseFeature`` class for flag football features.

    The following attributes are specific to flag football features only. For
    more information on inherited attributes, please see the ``BaseFeature``
    class definition. The default values are provided to ensure that the
    feature can at least be created.

    Attributes
    ----------
    field_length : float
        The length of the field between the goal lines. The default is ``0.0``

    field_width : float
        The width of the field. The default is ``0.0``

    endzone_length : float
        The length of each end zone. The default is ``0.0``

    boundary_thickness : float
        The thickness of the end lines and sidelines. The default is ``0.0``

    feature_thickness : float
        The thickness of the line being drawn. The default is ``0.0``

    feature_units : str
        The units with which the feature is drawn. The default is ``"yd"``
    """

    def __init__(
        self,
        field_length=0.0,
        field_width=0.0,
        endzone_length=0.0,
        boundary_thickness=0.0,
        feature_thickness=0.0,
        feature_units="yd",
        *args,
        **kwargs,
    ):
        self.field_length = field_length
        self.field_width = field_width
        self.endzone_length = endzone_length
        self.boundary_thickness = boundary_thickness
        self.feature_thickness = feature_thickness
        self.feature_units = feature_units
        super().__init__(*args, **kwargs)


class FieldConstraint(BaseFlagFootballFeature):
    """The in-bounds area of the field, from end line to end line.

    This constrains plotted data to the field. It is not drawn
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # The attributes that BaseSurfacePlot reads from a surface's
        # constraint. The field's corners are square
        self.length = self.field_length + (2.0 * self.endzone_length)
        self.width = self.field_width
        self.feature_radius = 0.0

    def _get_centered_feature(self):
        """Generate the points of the field's in-bounds area."""
        return self.create_rectangle(
            x_min=-self.length / 2.0,
            x_max=self.length / 2.0,
            y_min=-self.width / 2.0,
            y_max=self.width / 2.0,
        )


class FieldApron(BaseFlagFootballFeature):
    """The half of the apron around the field on one side of midfield.

    Attributes
    ----------
    extra_apron_padding : float
        The distance the apron extends beyond the outside of the end lines and
        sidelines. The default is ``0.0``
    """

    def __init__(self, extra_apron_padding=0.0, *args, **kwargs):
        self.extra_apron_padding = extra_apron_padding
        super().__init__(*args, **kwargs)

    def _get_centered_feature(self):
        """Generate the points of the half of the apron."""
        padding = self.boundary_thickness + self.extra_apron_padding
        half_width = (self.field_width / 2.0) + padding
        return self.create_rectangle(
            x_min=0.0,
            x_max=(self.field_length / 2.0) + self.endzone_length + padding,
            y_min=-half_width,
            y_max=half_width,
        )


class HalfField(BaseFlagFootballFeature):
    """The half of the field between midfield and a goal line."""

    def _get_centered_feature(self):
        """Generate the points of the half of the field."""
        return self.create_rectangle(
            x_min=0.0,
            x_max=self.field_length / 2.0,
            y_min=-self.field_width / 2.0,
            y_max=self.field_width / 2.0,
        )


class Endzone(BaseFlagFootballFeature):
    """An end zone, with its inner edge (the goal line's) at the origin."""

    def _get_centered_feature(self):
        """Generate the points of the end zone."""
        return self.create_rectangle(
            x_min=0.0,
            x_max=self.endzone_length,
            y_min=-self.field_width / 2.0,
            y_max=self.field_width / 2.0,
        )


class EndLine(BaseFlagFootballFeature):
    """The back boundary of an end zone, with its inner edge at the origin.

    It extends across the ends of the sidelines, which fills in the corners
    """

    def _get_centered_feature(self):
        """Generate the points of the end line."""
        half_width = (self.field_width / 2.0) + self.boundary_thickness
        return self.create_rectangle(
            x_min=0.0,
            x_max=self.feature_thickness,
            y_min=-half_width,
            y_max=half_width,
        )


class Sideline(BaseFlagFootballFeature):
    """Half of a sideline, from midfield to an end line."""

    def _get_centered_feature(self):
        """Generate the points of the half of the sideline."""
        return self.create_rectangle(
            x_min=0.0,
            x_max=(self.field_length / 2.0) + self.endzone_length,
            y_min=0.0,
            y_max=self.feature_thickness,
        )


class GoalLine(BaseFlagFootballFeature):
    """A goal line, which lies in the end zone.

    Its edge nearest midfield is at the origin
    """

    def _get_centered_feature(self):
        """Generate the points of the goal line."""
        return self.create_rectangle(
            x_min=0.0,
            x_max=self.feature_thickness,
            y_min=-self.field_width / 2.0,
            y_max=self.field_width / 2.0,
        )


class CenteredLine(BaseFlagFootballFeature):
    """A short or long line across the field, centered on the origin.

    ``line_width`` is its extent in ``y``, ``feature_thickness`` its extent in
    ``x``

    Attributes
    ----------
    line_width : float
        The extent of the line in the ``y`` direction. The default is ``0.0``
    """

    def __init__(self, line_width=0.0, *args, **kwargs):
        self.line_width = line_width
        super().__init__(*args, **kwargs)

    def _get_centered_feature(self):
        """Generate the points of the line."""
        return self.create_rectangle(
            x_min=-self.feature_thickness / 2.0,
            x_max=self.feature_thickness / 2.0,
            y_min=-self.line_width / 2.0,
            y_max=self.line_width / 2.0,
        )


class YardLine(CenteredLine):
    """A line across the field: the midfield line, or a yard line."""


class NoRunZoneDash(CenteredLine):
    """One dash of a dashed no-run zone line."""


class TryMark(CenteredLine):
    """The short line from which a conversion attempt is run."""


class YardTick(BaseFlagFootballFeature):
    """A short mark at a single yard, extending in ``+y`` from the origin.

    Attributes
    ----------
    tick_length : float
        The extent of the tick in the ``y`` direction. The default is ``0.0``
    """

    def __init__(self, tick_length=0.0, *args, **kwargs):
        self.tick_length = tick_length
        super().__init__(*args, **kwargs)

    def _get_centered_feature(self):
        """Generate the points of the tick."""
        return self.create_rectangle(
            x_min=-self.feature_thickness / 2.0,
            x_max=self.feature_thickness / 2.0,
            y_min=0.0,
            y_max=self.tick_length,
        )


# bounded, since a field's markings come from caller-supplied distances
@lru_cache(maxsize=128)
def trace_text(text: str) -> tuple:
    """Trace the outlines of a string, centered on the origin.

    Parameters
    ----------
    text : str
        The string to trace

    Returns
    -------
    rings : tuple of numpy.ndarray
        One ``(n, 2)`` array of points for each closed outline of the glyphs

    size : numpy.ndarray
        The width and height of the traced string
    """
    path = TextPath(
        (0.0, 0.0),
        text,
        size=TRACE_SIZE,
        prop=FontProperties(family=NUMBER_FONT),
    )
    rings = path.to_polygons(closed_only=True)
    points = np.concatenate(rings)
    low, high = points.min(axis=0), points.max(axis=0)
    center = (low + high) / 2.0
    return tuple(ring - center for ring in rings), high - low


class YardNumber(BaseFlagFootballFeature):
    """A yard number, scaled to fit inside a box centered on the origin.

    The digits keep their proportions and fill the box in whichever direction
    is the tighter fit, as sportyR's fitted text does

    Attributes
    ----------
    marking : str
        The number to draw. The default is ``""``

    number_width : float
        The width of the box. The default is ``0.0``

    number_height : float
        The height of the box. The default is ``0.0``

    upside_down : bool
        Whether the number is turned through 180 degrees, as the numbers by the
        far sideline are. The default is ``False``
    """

    # A digit's inner outline winds opposite to its outer one, which is what
    # leaves the hole in a "0" unfilled
    orient_rings = False

    def __init__(
        self,
        marking="",
        number_width=0.0,
        number_height=0.0,
        upside_down=False,
        *args,
        **kwargs,
    ):
        self.marking = marking
        self.number_width = number_width
        self.number_height = number_height
        self.upside_down = upside_down
        super().__init__(*args, **kwargs)

    def _get_centered_feature(self):
        """Generate the points of the digits' outlines, one group per ring."""
        if not self.marking.strip():
            return self.create_rectangle()

        rings, size = trace_text(self.marking)
        scale = min(self.number_width / size[0], self.number_height / size[1])
        if self.upside_down:
            scale = -scale

        points = np.concatenate(rings) * scale
        return pd.DataFrame(
            {
                "x": points[:, 0],
                "y": points[:, 1],
                "group": np.repeat(
                    np.arange(len(rings)), [len(r) for r in rings]
                ),
            }
        )
