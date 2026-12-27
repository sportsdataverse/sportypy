# Regenerates tests/data/sportyr_flag_football_fixture.json from a local sportyR checkout.
# Usage: Rscript tools/flag_football_fixture.R PATH/TO/sportyR OUT.json
#    or: SPORTYR_PATH=PATH/TO/sportyR Rscript tools/flag_football_fixture.R OUT.json
# The checkout is loaded with pkgload::load_all() (never installed); its
# commit is recorded in the JSON's provenance.
#
# For every league, geom_flag_football() is built and each ggplot layer is
# summarised in drawing order: geom; point count, coordinate moments over every
# point, every 25th point (plus the last), fill and outline colour; and, for the
# yard numbers' text layers, the box, label and angle.
args <- commandArgs(trailingOnly = TRUE)
sportyr <- if (length(args) >= 2) args[1] else Sys.getenv("SPORTYR_PATH")
out_path <- args[length(args)]
stopifnot(nzchar(sportyr), dir.exists(sportyr))
suppressMessages(pkgload::load_all(sportyr, quiet = TRUE))
leagues <- c("nfl_flag", "ifaf", "ifaf7", "nfhs_a", "nfhs_b", "nfhs_c", "nfhs_d")
ranges <- c(
  "full", "in_bounds_only", "in bounds only", "offense", "offence",
  "offensive_half_field", "defense", "defence", "defensive_half_field"
)
summarise_layer <- function(layer) {
  geom <- class(layer$geom)[1]
  if (geom != "GeomPolygon") {
    return(list(
      geom = geom,
      box = as.list(layer$data[c("x_min", "x_max", "y_min", "y_max")]),
      label = layer$data$marking,
      angle = layer$aes_params$angle,
      colour = layer$aes_params$colour
    ))
  }
  x <- layer$data$x
  y <- layer$data$y
  n <- length(x)
  idx <- if (n > 0) unique(c(seq(1, n, by = 25), n)) else integer(0)
  list(
    geom = geom,
    n = n,
    moments = c(sum(x), sum(y), sum(x * x), sum(y * y), sum(x * y)),
    idx = idx - 1,
    x = x[idx],
    y = y[idx],
    fill = layer$aes_params$fill,
    colour = layer$aes_params$colour
  )
}
limits_of <- function(p) {
  list(x = p$coordinates$limits$x, y = p$coordinates$limits$y)
}
out <- list(
  provenance = list(
    sportyR_path = "<sportyR checkout>",  # the commit identifies it; a local path would leak
    sportyR_commit = system(paste("git -C", shQuote(sportyr), "rev-parse HEAD"), intern = TRUE),
    command = "Rscript tools/flag_football_fixture.R <sportyR checkout> tests/data/sportyr_flag_football_fixture.json",
    r_version = R.version.string
  ),
  leagues = lapply(stats::setNames(leagues, leagues), function(lg) {
    p <- geom_flag_football(lg)
    list(
      params = surface_dimensions[["flag_football"]][[lg]],
      layers = unname(lapply(p$layers, summarise_layer)),
      range_limits = lapply(stats::setNames(ranges, ranges), function(r) {
        limits_of(geom_flag_football(lg, display_range = r))
      })
    )
  })
)
# Unit and translation cases: the surface drawn in other units and / or
# shifted, as geom_flag_football() draws it
unit_cases <- list(
  ifaf_m_shifted = list(league = "ifaf", field_units = "m", x_trans = 3, y_trans = -2),
  nfl_flag_ft = list(league = "nfl_flag", field_units = "ft")
)
out$unit_cases <- lapply(unit_cases, function(args) {
  p <- do.call(geom_flag_football, args)
  list(
    args = args,
    layers = unname(lapply(p$layers, summarise_layer)),
    limits = limits_of(p)
  )
})
writeLines(jsonlite::toJSON(out, auto_unbox = TRUE, digits = NA, pretty = FALSE, na = "null"), out_path)
