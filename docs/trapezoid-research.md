# Trapezoid of Excellence research

Research checked November 7, 2026.

Ryan Hammer's concept compares adjusted tempo (possessions per 40 minutes) with
opponent-adjusted efficiency margin (points scored minus allowed per 100
possessions). The wide upper edge admits more extreme tempos at higher margins.
It is a descriptive scouting framework; a position on a chart does not establish
championship odds, pace versatility, tournament eligibility, or a winning pick.

Sources reviewed:

- [Ryan Hammer's interview, The Swish Podcast, April 26, 2026](https://podscan.fm/podcasts/the-swish-podcast/episodes/episode-168-ryan-hammer-interview),
  especially 03:35–05:43: creator discusses the metrics, origin, and communication purpose.
  [Original episode](https://shows.acast.com/the-swish-podcast-1/episodes/69ee4f3466c3374f7e983557).
- [Published 2025 Ryan Hammer chart](https://lacrosseculturedaily.com/wp-content/uploads/2025/04/Hammers-Trapezoid-.jpeg),
  reproduced with credit in [Lacrosse Culture Daily, April 28, 2025](https://lacrosseculturedaily.com/2025/04/28/the-trapezoid-of-excellence-predicting-the-next-college-lacrosse-champion/).
  The image itself was inspected, including both axis scales.
- [Macfax's own methodology](https://macfax.org/methodology/trapezoid-of-excellence)
  describes a separate distribution-based implementation with internal thresholds.
  Its methodology and older visualization page disagree about whether filters
  recalculate boundaries. Courtside does not reuse either behavior or imply access
  to its unpublished thresholds.

## Courtside's explicit reconstruction

No single verified numeric rule covering every Hammer update was found. March Lab
therefore labels this a **Courtside reconstruction**, not Hammer's official live
chart or an independently validated prediction model. The default is an approximate
reading of the cited 2025 image: bottom margin +25, bottom tempo band 62–70;
near +41 the sides widen to approximately 59.5–72.5. These are deliberately rounded
reference coordinates, not asserted exact creator parameters.

Required margin at pace `t` is:

`25 + 6.4 * max(0, 62 - t, t - 70)`

The 6.4 slope comes from a 16-point rise over 2.5 possessions of side expansion.
The sides extend upward, avoiding an artificial maximum-efficiency cutoff. “Near”
means outside by at most 2 points per 100 possessions at the same tempo; this
near band is a Courtside study aid, not part of a verified Hammer formula.
The interface permits changing the floor and bottom tempo band, clearly marks
custom settings, and provides reset. Search, conference, and team filters never
recalibrate the rule. No historical championship-coverage percentage is claimed.

Data comes only from the selected season's KenPom snapshot on/before the site
cutoff. Adjusted margin is AdjO minus AdjD; NCAA NET ordinal rank and raw point
margin are not substituted. Nonfinite or missing metrics are omitted. Early
placements can reflect preseason information and sparse box-score coverage.
Trapezoid inclusion never changes radar eligibility or the site's forecast odds.
