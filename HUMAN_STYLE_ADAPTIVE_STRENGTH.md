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

The 88–92 interval is the current rolling internal quality band, not a per-game
guarantee. The bot must not sacrifice a forced mate, tactical defence, a free
major piece, or legality merely to force a target score.

## Feedback
After five analysed post-move samples, quality below 88 narrows selection toward
the best safe continuations; quality above 92 permits a modest widening among
safe alternatives; 88–92 preserves the balanced default. Opponent move quality
uses a weighted rolling window and tightens the evaluation window as the
opponent's recent play becomes more precise. The controller does not prescribe
wins, losses, or blunders.

## Selection safeguards
- The engine selector applies the one-consecutive-rank-one guard to its final
  safe candidate pool. Forced mate, safe capture and promotion branches keep
  priority over rank diversity.
- Opening-book weight rank is separate from Stockfish MultiPV rank. After two
  consecutive top-book choices, another legal book move is used when available;
  a one-entry book is never blocked.
- Engine and opening-book rank histories reset at a detected new game.
- The rank-one streak is shared across engine and book choices, but source
  rank histories remain separate.

## Online ML preference ranking

Ordinary engine candidates are re-ranked by a small local online pairwise model.
This is intentionally not a generative-LLM move generator: Stockfish supplies
legal candidates and remains authoritative for engine evaluation, tactics,
forced mate, capture safety and promotion. The ML layer cannot create a move or
override those tactical branches.

All 15 Stockfish MultiPV candidates can enter the preference pool. The normal
positive-position alternative window is at most 95cp; clearly winning positions
remain tighter at 45cp, while near-equal/losing positions can consider up to
105cp of engine loss. Candidates must still pass legality, evaluation and
material-safety checks; positive positions cannot select a candidate evaluated
at or below zero. Deeper ranks receive lower long-run usage targets and stronger
engine-loss penalties, but are no longer excluded by a hard #5 ceiling.

The model uses engine loss, rank #2/#3 preference, recently reused ranks,
same-piece repeats, repeated moves, minor-piece development, castling,
centralization and tactical move flags. After one consecutive ordinary #1
choice, #1 is removed from the pool when a safe alternative remains. Forced
mate, forced defence, safe captures, promotions and low-clock emergency moves
remain exempt.

A rolling 20-selection rank-balance prior spans #1 through #15. Usage targets
are normalized over the ranks actually available in the current safe pool, so
the selector does not penalize a position for ranks that are not eligible.
Ranks #6–#10 and #11–#15 have separate learnable features. These targets are
soft distribution preferences, not quotas.

After a completed move, its post-move CPL is compared with the best engine line.
A bounded online pairwise update adjusts only the style-preference weights;
engine-loss and tactical-priority weights are fixed. Learned weights and sample
count persist in `chesskida_preference_model.json`, which is ignored by Git.
Initial weights are conservative defaults, not a pretrained chess dataset:
the model improves from the private training games that actually produce
comparable post-move analysis. This is a preference learner, not proof of human
play or a guarantee of a particular accuracy percentage.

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


## Rank-balance revision

The current selection layer keeps Stockfish legality, tactical priorities, and
bounded centipawn-loss filters authoritative. Within the remaining safe
candidate pool, it applies a rolling 20-selection usage balance across all 15 MultiPV ranks.
Targets taper from 7–8% for the stronger early ranks to 3% for rank #15, and
are normalized over only the currently safe ranks. These are soft targets, not
guarantees:
the selector will not choose a rank that fails the engine-quality or material
safety gates. Rank #1 is limited to one consecutive ordinary/book selection
when a safe alternative exists. Opening-book weights are compressed with a
0.70 power so the highest-weight record does not dominate as strongly. Existing
version-1 local learner state is migrated while preserving its feedback sample
count.
