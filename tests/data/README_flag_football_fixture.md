# sportyr_flag_football_fixture.json

What sportyR's own `geom_flag_football()` draws for `nfl_flag`, `ifaf`, `ifaf7`
and `nfhs_a` to `nfhs_d`. For each league: the league's parameters, every ggplot
layer in drawing order (geom; point count; sums of x, y, x², y², xy over every
point; every 25th point plus the last; fill and outline colour; for the yard
numbers' text layers, the box, label and angle), and the plot's x/y limits for
every `display_range`.

- sportyR checkout: `<sportyR checkout>`, commit
  cab4988164f54708fb05bcb3b9f41f0edda50f40, the head of sportsdataverse/sportyR#101;
  its `R/` and `data-raw/` are identical to the squash merge on `main`, 029913308b09
  (see `provenance` in the JSON)
- Captured 2026-12-02 (Rscript 4.5.1); loaded with `pkgload::load_all()`, not installed
- Regenerate: `Rscript tools/flag_football_fixture.R <path to sportyR> tests/data/sportyr_flag_football_fixture.json`
  (or set `SPORTYR_PATH` and pass only the output path)
- tests/test_flag_football_parity.py pairs every sportyR polygon with one
  sportypy feature point for point (1e-9), checks its fill and the display
  limits, and checks each yard number against sportyR's text box.
- `unit_cases`: the same summaries for the field drawn in other units and / or
  shifted, compared in the same test.
