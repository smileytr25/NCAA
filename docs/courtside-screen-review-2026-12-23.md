# Courtside screen review

Reviewed Dec 23, 2026 around 7:40-7:44 PM local (Dec 24 UTC), with 2026-27 and Dec 23 selected, in a roughly 870 x 560 desktop window. These are UI observations, not diagnoses; source timing and data scope should be checked before treating discrepancies as defects.

## High-priority findings

### Advanced analytics fails for multiple teams
Repro: Teams > Arizona > Advanced analytics. The page shows only "The string did not match the expected pattern." Repeated after scores refresh; Alabama > Advanced analytics produced the same error. Investigate the failing request, URL construction or validation. Show what failed and offer a retry instead of an error-only page.

### Games list and detail disagree during refresh
Repro: Games > Dec 23 > Rows > NJIT-Wagner. The list showed a live 57-62 game in the second half with 7:46 left; opening it showed Final, 69-71, End of Game. The list still showed the live state after the header's update completed and said "Next in 0:57". Cards also showed 100% win probability beside those in-progress scores; this may have been the final probability paired with stale status. On re-entry around 7:42 PM the list eventually updated to finals, so this was transient, not a demonstrated permanent stall. Reconcile list/detail snapshots and status/probability timing; show the last successful data timestamp and stale or failed refresh state rather than implying freshness from a countdown alone.

### Arizona record differs across direct navigation
At the same global Dec 23 date, Conferences > Big 12 showed Arizona 11-2; clicking Arizona opened a team overview showing 10-2 and 12 games. NET rankings and the Analytics booklet also showed 11-2, while the overview showed 10-2. Verify source and cutoff differences, reconcile if unintended, and expose source/as-of information for the team record so a user can understand any legitimate lag.

### Film room search eligibility is unclear
March Lab > Trapezoid > search Arizona > Study games eventually said "0 games found across the season" and "No available games match this search at the selected date", although Arizona-Auburn was in Saved games and the team card reported 12 stored box-score games. Saved/watched exclusions may explain the result; investigate scope/index and explicitly describe eligibility and date cutoff. The two messages should not imply different scopes without explanation. Searching Marquette took about 7.5 seconds and returned "1 games found": fix singular grammar.

## Freshness, loading and feedback

- Analytics booklet said reports update every 30 minutes while the API runs, but showed "last checked 12/23/2026, 1:28:10 PM" at about 7:42 PM local. The timestamp had no timezone. Show timezone and updater health, and distinguish a stopped or stale updater from ordinary cadence.
- Rankings > T-Rank showed an explicit Dec 12 update date while the selected date was Dec 23. Consider a visible stale-data indicator in addition to the as-of date. Define BARTHAG and WAB near the columns.
- Games Dec 22 and March Lab initially showed skeletons for at least five seconds with little or no progress context; March Lab loaded on revisit. Season Timeline also loaded on revisit after about two seconds. These are not confirmed hangs. Give long loads a page title/progress message and bounded timeout, error and retry; render independent content progressively where possible. Film room search also stayed on "Searching this season..." for several seconds.
- Matchup Lab calculation returns its result below the fold. Consider scrolling/focusing the result or announcing completion. Changing venue correctly cleared the old result before recalculation.
- Watchlists briefly showed "Selected list · 0 saved games" while the selected list counter was 1 during loading. Use a neutral loading state rather than a false zero.

## Navigation and affordances

- Team cards have a small unlabeled "+" that adds a team to Compare. Add a descriptive accessible label and tooltip. Compare then opens Matchup Lab.
- Fixed Players and Games breadcrumbs on detail pages lose the prior Leaders filter or team/scroll context. Add contextual back navigation while retaining links to the directories.
- Scouting recruit rows and Model evaluation recent forecast rows highlight on hover, but clicking Caleb Holt or NJIT-Wagner respectively did nothing in this test. Link to the relevant detail if intended, or remove click-like hover styling.
- In Watchlists, an empty "Review test" list was created successfully, but no rename/delete control was found in the visible UI, on hover or right-click. Add discoverable list management or explain where it lives. The test list is still empty and remains in the app. Adding and removing an Idaho-Arizona State game worked via the watchlist trash icon; clicking an already-added list in the bookmark popover did not remove it. Consider a clear remove or toggle action there.
- Season Timeline search for Arizona includes Arizona State and Northern Arizona. An exact team selector or autocomplete would disambiguate. Global search already presents distinct results.

## Clarity and accessibility

- Secondary labels, metadata, report text and some link targets were very small and low contrast at the tested window size across Home, Players, Scouting and Analytics booklet. Test scaling, contrast, keyboard focus and target size. Mock-draft NBA assignments are tiny logos; include team names and accessible labels, with trade context if relevant.
- Season Forecast > Title market WEEK values such as -0.3 and +0.6 have no visible unit or explicit series. State whether these are percentage-point changes, what they measure and what a dash means.
- Scouting team-class POINTS and CONF. lack an obvious methodology or definition. Explain them. Conference standings with tied conference records would benefit from ordering/tiebreak information.
- Model evaluation's 86.1% upset accuracy headline can obscure 16.7% recall. Precision and recall are explained below; consider showing them alongside the headline. Season Timeline showed 2,394 recorded finals through Dec 23 while Model evaluation showed 2,727 finals through Dec 23. Check scope/timing and label exclusions or sources to make the counts reconcilable.
- Arizona's recent-results chart switches Points/Allowed and links correctly to the selected game, but has no visible y-axis values. Add a scale or equivalent accessible value labels. Trapezoid boundary text for a team beyond the upper tempo corner (Illinois, 75.8 vs 70) appears extrapolated; label that clearly.

## Coverage and limits

Reviewed Home, Games, Teams, Players, Season Timeline, Leaders, Rankings, Conferences, Season Forecast, March Lab, Matchup Lab, Scouting, Watchlists, Analytics booklet, Model evaluation, global search, Settings and Ask Pivot. Checked representative filters, navigation, chart toggles and loading states, not every team/date combination. Matchup swap reversed sides and venue consistently; Leaders Big 12 rebounds and player detail agreed; global search keyboard navigation worked. Settings were read-only. Ask Pivot was opened but no question or paid report was generated, so answer quality and generation states were not tested.

## Path toward a 10/10

This is a design roadmap, not a claim that a particular change guarantees a score. Preserve the distinctive basketball identity, orange accents and depth of the data. The largest opportunity is to make that depth easier to read, trust and navigate.

### 1. Make the first glance understandable
- Establish a shared type scale: a clear page title, one explanatory sentence, readable primary numbers, and secondary metadata that remains legible at the tested desktop window size. Limit all-caps and widely spaced micro-labels to short headings; use normal-case text for explanations. Increase contrast of secondary text rather than relying on dim gray.
- Give every page one obvious primary task and a short answer to "What am I looking at?" For example, explain the difference among Rankings, Season Forecast and Model evaluation in one sentence at the top, then move detailed methodology behind an accessible "How is this calculated?" control.
- Use whitespace and hierarchy before adding more decoration. Reserve orange for active states, emphasis and key actions; avoid making every statistic equally prominent. Keep card density compact where it helps comparison, but offer a comfortable reading layout for narrative reports.

### 2. Make the data trustworthy
- Treat source, selected date, last successful update and scope as part of the data, not footnotes. Place them close to scores, records, rankings and forecasts. Distinguish live, final, historical and projected values visually and in text; never use color alone.
- When feeds disagree or a refresh fails, show the last good timestamp and a plain-language stale state. Do not display a fresh countdown beside older snapshots without qualification. Label box-score samples separately from standings records. Explain differing cutoffs, exclusions and sources instead of letting similar totals appear contradictory.
- Predictions should be visibly separate from observed results. Define units, probability meaning, sample sizes and the meaning of unavailable values or dashes near the relevant chart or table. Offer the more detailed methodology without forcing it into every row.

### 3. Make actions and navigation predictable
- Replace ambiguous icon-only affordances with labels or accessible names and tooltips, especially Compare, bookmark and list management. Use hover, focus and pointer treatments only for elements that actually act. Include a visible keyboard focus state and ensure each action is reachable without a mouse.
- Preserve the originating filter, scroll position and selected entity on return from a detail page. Pair consistent directory breadcrumbs with a contextual Back action. Keep the selected global date visible when navigating so users know whether they are looking at the present or a historical snapshot.
- Standardize search behavior: offer distinct team choices for similar names, show the active filters as removable chips, and explain precisely which games are eligible before reporting zero results. Make clearing filters and recovering from an empty result easy.

### 4. Make waiting and errors feel intentional
- Replace unbounded blank skeletons with a titled loading state and meaningful progress where possible. Render independent content progressively. If a request fails or times out, retain useful prior content, name the affected data and give a clear retry; do not expose only a raw browser or parser error.
- Announce completed calculations and move attention to results that appear below the fold without unexpectedly stealing focus. Use neutral placeholders while loading rather than temporary zeros. Test slow, offline and partial-data states as carefully as the happy path.

### 5. Polish the data-rich surfaces
- Give charts readable axes or directly accessible values, clear legends and units, and text alternatives. Make hover details available by keyboard and touch. Label extrapolation and uncertainty; avoid presenting precision the data does not support.
- Use names alongside logos for teams and NBA assignments, and keep table headers, row targets and filters consistent across screens. For long reports, use a readable measure, stronger paragraph spacing and headings that make scanning easy.
- Consider a brief first-run orientation with a few example journeys: follow a team, inspect a game, compare two teams and explore a forecast. Keep it dismissible; experienced users should still get directly to the data.

### 6. Define done, then validate
- Check text contrast, focus indicators, keyboard order, labels and target sizes against WCAG guidance. Test at the current small desktop window, a wider window and increased text scaling; avoid clipping or requiring tiny targets. Check reduced-motion behavior for animated charts and loading indicators.
- Run usability sessions with both a new fan and a data-heavy user. Ask them to find a final score, explain its freshness, compare teams, return to a filtered list and interpret a forecast without assistance. Track where they hesitate, misread a label or lose context; iterate on those points rather than adding visual polish alone.
- Add regression coverage for freshness, loading, error and empty states as well as direct interactions. Revisit the rating only after the fixes are built and real users can exercise the flows; visual refinement and reliability should advance together.