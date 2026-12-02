"""Extension of the ``BaseSurfacePlot`` class to create a flag football field.

Ported from sportyR's ``R/geom-flag-football.R`` (dimensions from sportyR's
``surface-dimensions.json``): the features, their anchors, reflections,
colors and drawing order are sportyR's. Seven leagues ship: NFL FLAG, IFAF
5 on 5 and 7 on 7, and the four NFHS field diagrams.

Flag football is separate from tackle football because its no-run zones,
midfield line to gain and (for IFAF) international markings are unlike those of
a tackle football field.
"""

import math

import matplotlib.pyplot as plt
from matplotlib.transforms import Affine2D

import sportypy._feature_classes.flag_football as flag_features
from sportypy._base_classes._base_surface_plot import BaseSurfacePlot
from sportypy._base_functions._plot_helpers import explicit_limits

# sportyR's flag_football_features_set_colors(); sportyR leaves the background
# blank, which is transparent here
DEFAULT_COLORS = {
    "plot_background": "#ffffff00",
    "field_apron": "#196f0c",
    "field": "#196f0c",
    "endzone": "#196f0c",
    "end_line": "#ffffff",
    "sideline": "#ffffff",
    "goal_line": "#ffffff",
    "yard_line": "#ffffff",
    "yard_tick": "#ffffff",
    "yard_number": "#ffffff",
    "no_run_zone_line": "#ffffff",
    "try_mark": "#ffffff",
}

# display_range aliases, as sportyR's geom_flag_football()
OFFENSE_RANGES = ("offense", "offence", "offensive_half_field")
DEFENSE_RANGES = ("defense", "defence", "defensive_half_field")
IN_BOUNDS_RANGES = ("in_bounds_only", "in bounds only")

# Drawing layers, which leave room for plotted data: heatmaps and hexbins (11)
# go over the turf and under the markings, and scatter points (21) go over both.
# Features in one layer are drawn in the order they are added
AREA_ZORDER = 5
MARKING_ZORDER = 16

# The slack allowed when comparing lengths, so that converting units does not
# drop a mark that falls exactly on a boundary
TOLERANCE = 1e-9


class FlagFootballField(BaseSurfacePlot):
    """A flag football field, as sportyR's ``geom_flag_football()``.

    ``league_code`` is one of ``"nfl_flag"``, ``"ifaf"``, ``"ifaf7"``,
    ``"nfhs_a"``, ``"nfhs_b"``, ``"nfhs_c"`` or ``"nfhs_d"``
    (case-insensitive). ``field_updates`` takes the keys of sportyR's
    ``flag_football`` dimensions (see ``cani_change_dimensions()``), the colors
    are listed by ``cani_color_features()``, and ``draw()`` accepts a
    ``display_range`` of ``"full"``, ``"in_bounds_only"``, ``"offense"`` or
    ``"defense"`` (and sportyR's other spellings of these).

    The origin is the center of midfield, with ``+x`` towards the right-hand
    end zone. The yard numbers of the IFAF fields are drawn as shapes, so they
    stay to scale at any figure size.
    """

    def __init__(
        self,
        league_code = "",
        field_updates = None,
        color_updates = None,
        rotation = 0.0,
        x_trans = 0.0,
        y_trans = 0.0,
        units = "default",
        **added_features,
    ):
        self._load_preset_dimensions(sport = "flag_football")
        self._load_unit_conversions()
        self.league_code = league_code.lower()
        self.field_params = {
            **self.league_dimensions.get(self.league_code, {}),
            **(field_updates or {}),
        }
        if units.lower() != "default":
            self.field_params = self.convert_field_params(units.lower())

        self.rotation_amt = rotation
        self._rotation = Affine2D().rotate_deg(rotation)
        self.x_trans, self.y_trans = x_trans, y_trans
        self._features = []
        self._feature_xlim = None
        self._feature_ylim = None

        # The colors the user chose, kept for the update and reset methods
        self._color_updates = dict(color_updates or {})
        self.feature_colors = {**DEFAULT_COLORS, **self._color_updates}

        # The field's in-bounds area constrains plotted data (it is not drawn)
        self._initialize_feature({
            "class": flag_features.FieldConstraint,
            "field_length": self.param("field_length"),
            "field_width": self.param("field_width"),
            "endzone_length": self.param("endzone_length"),
            "feature_units": self.param("field_units", "yd"),
            "visible": False,
        })
        self._surface_constraint = self._features.pop(-1)

        # sportyR's drawing order
        self.add_areas()
        self.add_boundaries()
        self.add_yard_lines()
        self.add_yard_ticks()
        self.add_yard_numbers()
        self.add_no_run_zone_lines()
        self.add_try_marks()

        for added_feature in added_features.values():
            # a copy, since initializing a feature consumes its dictionary
            self._initialize_feature(dict(added_feature))

    def param(self, key, default = 0.0):
        """Get a field parameter, or ``default`` if the field has none."""
        return self.field_params.get(key, default)

    def convert_field_params(self, units):
        """Convert the field's parameters to ``units``.

        Parameters
        ----------
        units : str
            The units to convert to

        Returns
        -------
        params : dict
            The converted parameters
        """
        start = self.field_params.get("field_units", "yd")
        if not start:
            raise ValueError(
                "A custom field needs field_units in field_updates before it "
                "can be drawn in other units"
            )

        converted = {}
        for key, value in self.field_params.items():
            if isinstance(value, (list, tuple)):
                converted[key] = [
                    self._convert_units(item, start, units) for item in value
                ]
            else:
                converted[key] = self._convert_units(value, start, units)
        converted["field_units"] = units
        return converted

    def yards_per_unit(self):
        """Get the number of yards in one of the field's units.

        Custom fields without units have no yards to convert from, and mark one
        unit as one yard
        """
        units = self.param("field_units", "")
        if not units:
            return 1.0
        return self._convert_units(1.0, units, "yd")

    def distances_on_field(self, key):
        """Get a list of distances from the goal line, up to midfield.

        A distance past midfield is the reflection of one on the other half
        """
        half_length = self.param("field_length") / 2.0
        return [
            distance for distance in self.param(key, [])
            if distance <= half_length + TOLERANCE
        ]

    @staticmethod
    def off_midfield(x):
        """Check whether a mark at ``x`` has a separate reflection.

        A mark centered on midfield is its own reflection, so it is only drawn
        once (twice would deepen a translucent color)
        """
        return abs(x) > TOLERANCE

    def add_marking(self, feature_class, color_key, x = 0.0, y = 0.0,
                    reflect_x = True, reflect_y = False, outline = False,
                    **dims):
        """Add one feature to the field, as sportyR's ``add_flag_feature()``.

        Features are drawn on the ``+x`` half and reflected to the other half.

        Parameters
        ----------
        feature_class : type
            The feature to draw

        color_key : str
            The feature's key in ``feature_colors``

        x : float
            The ``x`` anchor of the feature

        y : float
            The ``y`` anchor of the feature

        reflect_x : bool
            Whether to repeat the feature on the other half of the field

        reflect_y : bool
            Whether to repeat the feature on the other side of the field

        outline : bool
            Whether to outline the feature in its own color. Areas are, so that
            no seams show between them. Markings are not, so that a line is
            exactly as thick as the rule book gives it

        **dims
            The feature's dimensions
        """
        color = self.feature_colors[color_key]
        self._initialize_feature({
            "class": feature_class,
            "x_anchor": x,
            "y_anchor": y,
            "reflect_x": reflect_x,
            "reflect_y": reflect_y,
            "is_constrained": False,
            "feature_units": self.param("field_units", "yd"),
            "facecolor": color,
            "edgecolor": color if outline else "none",
            "zorder": AREA_ZORDER if outline else MARKING_ZORDER,
            **dims,
        })

    def add_areas(self):
        """Add the apron, the field and the end zones."""
        field = {
            "field_length": self.param("field_length"),
            "field_width": self.param("field_width"),
        }
        self.add_marking(
            flag_features.FieldApron,
            "field_apron",
            outline = True,
            endzone_length = self.param("endzone_length"),
            boundary_thickness = self.param("boundary_line_thickness"),
            extra_apron_padding = self.param("extra_apron_padding"),
            **field,
        )
        self.add_marking(
            flag_features.HalfField, "field", outline = True, **field
        )
        self.add_marking(
            flag_features.Endzone,
            "endzone",
            x = self.param("field_length") / 2.0,
            outline = True,
            endzone_length = self.param("endzone_length"),
            field_width = self.param("field_width"),
        )

    def add_boundaries(self):
        """Add the sidelines, end lines and goal lines."""
        half_length = self.param("field_length") / 2.0
        boundary = self.param("boundary_line_thickness")
        self.add_marking(
            flag_features.Sideline,
            "sideline",
            y = self.param("field_width") / 2.0,
            reflect_y = True,
            field_length = self.param("field_length"),
            endzone_length = self.param("endzone_length"),
            feature_thickness = boundary,
        )
        self.add_marking(
            flag_features.EndLine,
            "end_line",
            x = half_length + self.param("endzone_length"),
            field_width = self.param("field_width"),
            boundary_thickness = boundary,
            feature_thickness = boundary,
        )
        self.add_marking(
            flag_features.GoalLine,
            "goal_line",
            x = half_length,
            field_width = self.param("field_width"),
            feature_thickness = self.param("line_thickness"),
        )

    def add_yard_lines(self):
        """Add the lines across the field, including the midfield line."""
        half_length = self.param("field_length") / 2.0
        for distance in self.distances_on_field("yard_line_distances"):
            self.add_marking(
                flag_features.YardLine,
                "yard_line",
                x = half_length - distance,
                reflect_x = self.off_midfield(half_length - distance),
                line_width = (
                    self.param("field_width") -
                    (2.0 * self.param("yard_line_to_sideline"))
                ),
                feature_thickness = self.param("line_thickness"),
            )

    def add_yard_ticks(self):
        """Add a tick at every yard along each sideline and the center axis.

        Only fields with a tick length (the IFAF ones) have them
        """
        tick_length = self.param("yard_tick_length")
        if tick_length <= 0:
            return

        half_length = self.param("field_length") / 2.0
        near_sideline = (
            (self.param("field_width") / 2.0) -
            self.param("yard_line_to_sideline") -
            tick_length
        )
        yards_per_unit = self.yards_per_unit()
        n_yards = math.floor(half_length * yards_per_unit + TOLERANCE)
        for yard in range(1, n_yards + 1):
            x = half_length - (yard / yards_per_unit)
            for y, reflect_y in ((near_sideline, True), (-tick_length / 2.0, False)):
                self.add_marking(
                    flag_features.YardTick,
                    "yard_tick",
                    x = x,
                    reflect_x = self.off_midfield(x),
                    y = y,
                    reflect_y = reflect_y,
                    tick_length = tick_length,
                    feature_thickness = self.param("line_thickness"),
                )

    def add_yard_numbers(self):
        """Add the yard numbers near each sideline.

        The numbers by the ``+y`` sideline are upside down, as they are on the
        field. A number at midfield is drawn once by each sideline, where
        sportyR draws it twice in the same place
        """
        half_length = self.param("field_length") / 2.0
        height = self.param("number_height")
        y_center = (
            (self.param("field_width") / 2.0) -
            self.param("number_to_sideline") -
            (height / 2.0)
        )
        yards_per_unit = self.yards_per_unit()
        for distance in self.distances_on_field("number_distances"):
            x = half_length - distance
            x_sides = (-1.0, 1.0) if self.off_midfield(x) else (1.0,)
            for x_side in x_sides:
                for y_side in (-1.0, 1.0):
                    self.add_marking(
                        flag_features.YardNumber,
                        "yard_number",
                        x = x_side * x,
                        y = y_side * y_center,
                        reflect_x = False,
                        marking = str(round(distance * yards_per_unit)),
                        number_width = self.param("number_width"),
                        number_height = height,
                        upside_down = y_side > 0,
                    )

    def add_no_run_zone_lines(self):
        """Add the dashed lines that mark the no-run zones.

        The dashes are centered on ``y = 0``, and only those that fit inside
        the field are drawn
        """
        dash_length = self.param("no_run_dash_length")
        pitch = dash_length + self.param("no_run_dash_breaks")
        if pitch <= 0:
            return

        # The farthest a dash's center can be from the middle of the field
        reach = (self.param("field_width") - dash_length) / 2.0
        centers = [
            i * pitch for i in range(math.floor(reach / pitch + TOLERANCE) + 1)
        ]
        half_length = self.param("field_length") / 2.0
        for distance in self.distances_on_field("no_run_zone_distances"):
            for center in centers:
                self.add_marking(
                    flag_features.NoRunZoneDash,
                    "no_run_zone_line",
                    x = half_length - distance,
                    reflect_x = self.off_midfield(half_length - distance),
                    y = center,
                    reflect_y = center > TOLERANCE,
                    line_width = dash_length,
                    feature_thickness = self.param("line_thickness"),
                )

    def add_try_marks(self):
        """Add the marks from which conversion attempts are run."""
        half_length = self.param("field_length") / 2.0
        for distance in self.distances_on_field("try_mark_distances"):
            self.add_marking(
                flag_features.TryMark,
                "try_mark",
                x = half_length - distance,
                reflect_x = self.off_midfield(half_length - distance),
                line_width = self.param("try_mark_width"),
                feature_thickness = self.param("line_thickness"),
            )

    def draw(self, ax = None, display_range = "full", xlim = None,
             ylim = None, rotation = None):
        """Draw the field.

        Parameters
        ----------
        ax : matplotlib.Axes
            An Axes object onto which the plot can be drawn. If ``None`` is
            supplied, a new figure and Axes will be created

        display_range : str
            ``"full"`` (the default), ``"in_bounds_only"``, ``"offense"`` or
            ``"defense"``; see the class documentation

        xlim : float or tuple or None
            The ``x`` limits to display (overrides ``display_range``)

        ylim : float or tuple or None
            The ``y`` limits to display (overrides ``display_range``)

        rotation : float or None
            Degrees to rotate the field through (counterclockwise)

        Returns
        -------
        ax : matplotlib.Axes
            An Axes object with the field drawn on it
        """
        if rotation is not None:
            self._rotation = Affine2D().rotate_deg(rotation)

        if ax is None:
            fig, ax = plt.subplots()
            fig.patch.set_facecolor(self.feature_colors["plot_background"])

        ax.set_aspect("equal")
        ax.grid(visible = False, which = "both")
        ax.axis("off")

        transform = self._get_transform(ax)
        constraint = self._add_surface_constraint(ax, transform)
        for feature in self._features:
            drawn_feature = feature.draw(ax, transform)
            # the field's own markings are not constrained, but added features
            # are unless they say otherwise
            if feature.is_constrained:
                drawn_feature.set_clip_path(constraint)

        return self.set_plot_display_range(
            ax, display_range, xlim, ylim, for_plot = False, for_display = True
        )

    def cani_plot_leagues(self, league_code = None):
        """Print whether a league ships with sportypy, or every league that does.

        Parameters
        ----------
        league_code : str or None
            The league to ask about. If ``None``, every league is listed

        Returns
        -------
        Nothing, but a message is printed
        """
        leagues = sorted(self.league_dimensions)
        if league_code is None:
            print("The following flag football leagues are available with "
                  "sportypy:\n")
            for league in leagues:
                print(f"- {league.upper()}")
        elif league_code.lower() in leagues:
            print(f"{league_code.upper()} comes with sportypy and is ready to "
                  "use!")
        else:
            print(f"{league_code.upper()} does not come with sportypy, but may "
                  "be parameterized. Use the cani_change_dimensions() to check "
                  "what parameters are needed.")

    def cani_color_features(self):
        """Print the features that can be colored, with their current colors."""
        print("The following features can be colored via the color_updates "
              "parameter, with the current value in parenthesis:\n")
        for key, value in self.feature_colors.items():
            print(f"- {key} ({value})")
        print("\nThese colors may be updated with the update_colors() method")

    def cani_change_dimensions(self):
        """Print the field's parameters, with their current values."""
        print("The following features can be reparameterized via the "
              "field_updates parameter, with the current value in "
              "parenthesis:\n")
        for key, value in self.field_params.items():
            print(f"- {key} ({value})")
        print("\nThese parameters may be updated with the "
              "update_field_params() method")

    def update_colors(self, color_updates = None, *args, **kwargs):
        """Re-draw the field's features with ``color_updates`` applied."""
        self._reinit(
            field_updates = self.field_params,
            color_updates = {**self._color_updates, **(color_updates or {})},
        )

    def update_field_params(self, field_param_updates = None, *args, **kwargs):
        """Re-draw the field with ``field_param_updates`` applied."""
        field_param_updates, units = self._split_units_update(
            field_param_updates
        )
        self._reinit(
            field_updates = {**self.field_params, **field_param_updates},
            color_updates = self._color_updates,
            **units,
        )

    def reset_colors(self):
        """Go back to the default colors (sportyR's)."""
        self._reinit(field_updates = self.field_params, color_updates = {})

    def reset_field_params(self):
        """Go back to the league's dimensions (in the field's current units)."""
        self._reinit(
            field_updates = self.league_dimensions.get(self.league_code, {}),
            color_updates = self._color_updates,
        )

    def _get_plot_range_limits(self, display_range = "full", xlim = None,
                               ylim = None, for_plot = False,
                               for_display = True):
        """Get the ``x`` and ``y`` limits, as ``geom_flag_football()``.

        ``"full"`` (and any unknown range) is the field with its end zones,
        boundary lines and apron; ``"in_bounds_only"`` leaves out the apron;
        the half fields run from midfield to the same extent as ``"full"``.
        With ``for_plot`` (limits for plotted data) only the area inside the
        boundary lines is used. An explicit ``xlim``/``ylim`` replaces the
        range (less the translation).
        """
        key = str(display_range or "full").lower()
        half_length = (
            (self.param("field_length") / 2.0) + self.param("endzone_length")
        )
        half_width = self.param("field_width") / 2.0
        if for_display and not for_plot:
            padding = self.param("boundary_line_thickness")
            if key not in IN_BOUNDS_RANGES:
                padding += self.param("extra_apron_padding")
            half_length += padding
            half_width += padding

        if key in OFFENSE_RANGES:
            full_x = (0.0, half_length)
        elif key in DEFENSE_RANGES:
            full_x = (-half_length, 0.0)
        else:
            full_x = (-half_length, half_length)

        x = explicit_limits(xlim, self.x_trans, full_x)
        y = explicit_limits(ylim, self.y_trans, (-half_width, half_width))
        return (min(x), max(x)), (min(y), max(y))


class NFLFlagField(FlagFootballField):
    """A subclass of ``FlagFootballField`` specific to NFL FLAG 5 on 5."""

    def __init__(self, field_updates = None, *args, **kwargs):
        super().__init__("nfl_flag", field_updates, *args, **kwargs)


class IFAFFlagField(FlagFootballField):
    """A subclass of ``FlagFootballField`` specific to IFAF 5 on 5."""

    def __init__(self, field_updates = None, *args, **kwargs):
        super().__init__("ifaf", field_updates, *args, **kwargs)


class IFAF7FlagField(FlagFootballField):
    """A subclass of ``FlagFootballField`` specific to IFAF 7 on 7."""

    def __init__(self, field_updates = None, *args, **kwargs):
        super().__init__("ifaf7", field_updates, *args, **kwargs)


class NFHSAFlagField(FlagFootballField):
    """A subclass of ``FlagFootballField`` for NFHS field diagram #1."""

    def __init__(self, field_updates = None, *args, **kwargs):
        super().__init__("nfhs_a", field_updates, *args, **kwargs)


class NFHSBFlagField(FlagFootballField):
    """A subclass of ``FlagFootballField`` for NFHS field diagram #2."""

    def __init__(self, field_updates = None, *args, **kwargs):
        super().__init__("nfhs_b", field_updates, *args, **kwargs)


class NFHSCFlagField(FlagFootballField):
    """A subclass of ``FlagFootballField`` for NFHS field diagram #3."""

    def __init__(self, field_updates = None, *args, **kwargs):
        super().__init__("nfhs_c", field_updates, *args, **kwargs)


class NFHSDFlagField(FlagFootballField):
    """A subclass of ``FlagFootballField`` for NFHS field diagram #4."""

    def __init__(self, field_updates = None, *args, **kwargs):
        super().__init__("nfhs_d", field_updates, *args, **kwargs)
