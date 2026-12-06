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

## Website AI opponent profiles

The selector exposes two per-game inputs so the website/backend can load the
player's selected opponent settings without relying on a global tracker setting:

```python
move, info, meta = choose_stockfish_move(
    board,
    multipv_infos,
    bot_color=board.turn,
    bot_difficulty=user_selected_difficulty,
    bot_personality=user_selected_personality,
)
```

Supported difficulty levels are `beginner`, `casual`, `intermediate`,
`advanced`, `expert`, and `master` (aliases such as `easy`, `normal`,
and `hard` are normalized). Difficulty adjusts the safe evaluation-loss
window, candidate rank ceiling, and selection temperature. It does not permit
illegal moves, bypass forced tactics, or disable the existing winning-position
guard.

Supported personalities are `balanced`, `aggressive`, `positional`,
`defensive`, and `tactical`. Personality contributes only a bounded
tie-break weight: checks/captures for attacking styles, central development
and castling for positional style, and fewer immediate checking replies for
defensive style. Stockfish evaluation, legality, tactical priorities, and
existing safety checks remain authoritative.

The backend should store difficulty/personality per user or per game and pass
them explicitly to `choose_stockfish_move`; do not use a single global profile
when users can select different opponents. Show that the opponent is an AI
opponent in the product UI.

## Persistence
Rolling CPL, result labels, rating bands and local game keys are saved in
chesskida_adaptive_profile.json. The file is in .gitignore.

## Safety
The existing blocked_platforms.txt entries and public-competitive-host autoplay
guard remain unchanged. Use only offline or explicitly authorized private
training environments.
