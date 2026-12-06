# Human-style adaptive strength controller

This branch adds an experimental private-training strength profile. It does not
reproduce Hikaru Nakamura's exact decisions or timing and is not an anti-detection
feature.

## Metrics
- Move-quality indicator: 100 - 0.25 * average CPL, clamped to 0–100. This is a
  project-specific indicator, not Chess.com/Lichess or another platform score.
- Match score: (wins + 0.5 * draws) / games from the bot's perspective, over the
  most recent 20 results in an opponent rating band.
- Rating bands are 200 points wide. Missing ratings are stored as unrated.

The 70–93 interval is a rolling objective, not a per-game guarantee. The bot must
not sacrifice a forced mate, tactical defence, a free major piece, or legality
merely to force a target score.

## Feedback
After five analysed non-book moves, accuracy above 93 widens safe candidate
selection; below 70 narrows it; inside the interval preserves the current spread.
After five results in the opponent band, match score above 65% widens safe
variation modestly; below 45% narrows it; otherwise match strength stays stable.
The combined variation scale is clamped to 0.65–1.35. It does not prescribe wins,
losses, or blunders.

## Selection safeguards
- The engine selector applies the two-consecutive-rank-one guard to its final
  safe candidate pool. Forced mate, safe capture and promotion branches keep
  priority over rank diversity.
- Opening-book weight rank is separate from Stockfish MultiPV rank. After two
  consecutive top-book choices, another legal book move is used when available;
  a one-entry book is never blocked.
- Engine and opening-book rank histories reset at a detected new game.
- The rank-one streak is shared across engine and book choices, but source
  rank histories remain separate.

## Results and ratings
Visible result labels are normalized to PGN scores. Checkmate, stalemate and
other board-verifiable terminal results are derived from the authoritative FEN
when the page does not expose a result label. Premove analysis failures now
report the exception class rather than only a generic failure token. Clock
polling remains fast; console clock messages are throttled to whole-second
changes. For a fixed private training opponent, set `opponent_rating=1800` (replace with that opponent's rating) in
`tracker_settings.txt`; otherwise the opponent remains `unrated`.

## Single balanced website AI opponent

There are no beginner/expert levels or selectable personalities. Every user gets
one balanced opponent. The backend passes actual per-move opponent quality to
the selector so it can respond to the opponent's current standard during the
game rather than relying on a preset rating.

The opponent model uses a weighted rolling window of up to 12 comparable
engine-evaluated opponent moves. It waits for five usable samples before
changing its candidate window:
- Below 65/100: broader safe candidate window.
- 65–78: moderately broad window.
- 78–88: balanced window.
- 88–95: tighter window.
- 95 and above: tightest window.

The bot's own post-move centipawn loss (CPL) is also monitored across all
opponents. The project quality indicator is
`100 - 0.25 * average_CPL`, clamped to 0–100. A 90 indicator corresponds to
about 40 average CPL in this project-specific measure. After five samples,
quality below 88 narrows selection toward the best safe continuations; quality
above 92 permits only a modest widening among safe alternatives. Between 88
and 92, the bot keeps the balanced default distribution. Match win/loss rate
is recorded for reporting but does not change this 90-quality controller.

This is **not an official Chess.com/Lichess accuracy calculation** and 90 is
a rolling target, not a guarantee for every game. Forced mate, tactical
defence, legal moves and material safety always take priority. The UI should
identify the opponent as an AI opponent.

## Persistence
Rolling CPL, result labels, rating bands and local game keys are saved in
chesskida_adaptive_profile.json. The file is in .gitignore.

## Safety
The existing blocked_platforms.txt entries and public-competitive-host autoplay
guard remain unchanged. Use only offline or explicitly authorized private
training environments.
