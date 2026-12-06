"""Adaptive, measurable human-style strength controls for private chess training."""
from __future__ import annotations
import json
import math
import threading
from collections import deque
from pathlib import Path

ACCURACY_TARGET = 90.0
ACCURACY_FLOOR = 88.0
ACCURACY_CEILING = 92.0
MOVE_WINDOW = 40
RESULT_WINDOW = 20
MIN_MOVE_SAMPLES = 5
MIN_RESULT_SAMPLES = 5
MAX_RATING_BANDS = 21  # 0–4000 rating range in 200-point buckets


def internal_accuracy_from_cpl(average_cpl):
    """Project-only CPL indicator, not an official chess-platform accuracy score."""
    if average_cpl is None:
        return None
    try:
        value = float(average_cpl)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value):
        return None
    return max(0.0, min(100.0, 100.0 - 0.25 * max(0.0, value)))


def _rating_band(value):
    if isinstance(value, bool):
        return "unrated"
    try:
        rating = int(float(value))
    except (TypeError, ValueError, OverflowError):
        return "unrated"
    if not 0 <= rating <= 4000:
        return "unrated"
    low = (rating // 200) * 200
    return f"{low}-{low + 199}"


def _side(value):
    token = str(value or "").strip().lower()
    if token in {"white", "w", "light"}:
        return "white"
    if token in {"black", "b", "dark"}:
        return "black"
    return None


def _outcome(result, bot_color):
    bot_side = _side(bot_color)
    if bot_side is None or result is None:
        return None
    token = str(result).strip().lower().replace("½", "1/2")
    if token in {"1-0", "1:0", "white_win", "white wins", "white won"}:
        return "win" if bot_side == "white" else "loss"
    if token in {"0-1", "0:1", "black_win", "black wins", "black won"}:
        return "win" if bot_side == "black" else "loss"
    if token in {"1/2-1/2", "1/2:1/2", "draw"}:
        return "draw"
    if token in {"win", "won"}:
        return "win"
    if token in {"loss", "lost"}:
        return "loss"
    return None


class AdaptiveHumanStyleController:
    """Adjust safe candidate diversity from rolling move quality and match score."""

    VERSION = 1

    def __init__(self, state_path=None, move_window=MOVE_WINDOW, result_window=RESULT_WINDOW):
        self.state_path = (
            Path(state_path) if state_path is not None
            else Path(__file__).resolve().with_name("chesskida_adaptive_profile.json")
        )
        self.move_window = max(5, int(move_window))
        self.result_window = max(5, int(result_window))
        self._lock = threading.RLock()
        self._moves = deque(maxlen=self.move_window * MAX_RATING_BANDS)
        self._results = deque(maxlen=self.result_window * MAX_RATING_BANDS)
        self._seen_game_keys = set()
        self._load()

    def _load(self):
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or data.get("version") != self.VERSION:
                return
            for row in data.get("moves", [])[-self.move_window * MAX_RATING_BANDS:]:
                if isinstance(row, dict):
                    try:
                        cpl = float(row.get("cpl"))
                        if math.isfinite(cpl) and cpl >= 0:
                            self._moves.append({
                                "cpl": min(400.0, cpl),
                                "rating_band": str(row.get("rating_band") or "unrated"),
                            })
                    except (TypeError, ValueError):
                        pass
            for row in data.get("results", [])[-self.result_window * MAX_RATING_BANDS:]:
                if isinstance(row, dict) and row.get("outcome") in {"win", "draw", "loss"} and row.get("game_key"):
                    item = {
                        "game_key": str(row["game_key"]),
                        "outcome": row["outcome"],
                        "rating_band": str(row.get("rating_band") or "unrated"),
                    }
                    self._results.append(item)
                    self._seen_game_keys.add(item["game_key"])
        except (OSError, ValueError, TypeError):
            return

    def _save(self):
        temp = self.state_path.with_name(self.state_path.name + ".tmp")
        try:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            temp.write_text(json.dumps({
                "version": self.VERSION,
                "moves": list(self._moves),
                "results": list(self._results),
            }, separators=(",", ":")), encoding="utf-8")
            temp.replace(self.state_path)
        except OSError:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass

    def record_move(self, centipawn_loss, opponent_rating=None):
        """Record a successfully played, post-analysed non-book move."""
        try:
            cpl = float(centipawn_loss)
        except (TypeError, ValueError, OverflowError):
            return self.profile()
        if not math.isfinite(cpl) or cpl < 0:
            return self.profile()
        with self._lock:
            self._moves.append({
                "cpl": min(400.0, cpl),
                "rating_band": _rating_band(opponent_rating),
            })
            self._save()
            # One balanced AI target is learned across the full opponent pool.
            return self.profile()

    def record_game_result(self, result, bot_color, game_key, opponent_rating=None):
        """Record a confirmed game result once; unknown result strings are ignored."""
        outcome = _outcome(result, bot_color)
        key = str(game_key or "").strip()
        if outcome is None or not key:
            return None
        with self._lock:
            if key in self._seen_game_keys:
                return self.profile()
            self._results.append({
                "game_key": key,
                "outcome": outcome,
                "rating_band": _rating_band(opponent_rating),
            })
            self._seen_game_keys.add(key)
            self._seen_game_keys.intersection_update(
                {row["game_key"] for row in self._results}
            )
            self._save()
            return self.profile()

    def profile(self, opponent_rating=None):
        """Return rolling bot performance; no rating means one pool across all opponents."""
        band = _rating_band(opponent_rating) if opponent_rating is not None else None
        with self._lock:
            move_rows = (
                [row for row in self._moves if row["rating_band"] == band]
                if band is not None else list(self._moves)
            )
            moves = move_rows[-self.move_window:]
            cpls = [float(row["cpl"]) for row in moves]
            avg_cpl = sum(cpls) / len(cpls) if cpls else None
            accuracy = internal_accuracy_from_cpl(avg_cpl)

            result_rows = (
                [row for row in self._results if row["rating_band"] == band]
                if band is not None else list(self._results)
            )
            results = result_rows[-self.result_window:]
            count = len(results)
            wins = sum(row["outcome"] == "win" for row in results)
            draws = sum(row["outcome"] == "draw" for row in results)
            losses = sum(row["outcome"] == "loss" for row in results)
            score = (wins + 0.5 * draws) / count if count else None

            scale = 1.0
            states = []
            if len(cpls) >= MIN_MOVE_SAMPLES and accuracy is not None:
                if accuracy < ACCURACY_FLOOR:
                    # Below target: tighten toward the best safe continuations.
                    scale *= 0.82
                    states.append("bot-quality-below-90-target")
                elif accuracy > ACCURACY_CEILING:
                    # Above target: allow a little more variety within safe lines.
                    scale *= 1.08
                    states.append("bot-quality-above-90-target")
                else:
                    states.append("bot-quality-on-target")
            if count >= MIN_RESULT_SAMPLES and score is not None:
                if score > 0.65:
                    states.append("bot-winning-more-often")
                elif score < 0.45:
                    states.append("bot-losing-more-often")
                else:
                    states.append("match-score-balanced")
            scale = max(0.65, min(1.20, scale))
            return {
                "rating_band": band if band is not None else "all-opponents",
                "accuracy": round(accuracy, 2) if accuracy is not None else None,
                "average_cpl": round(avg_cpl, 2) if avg_cpl is not None else None,
                "move_samples": len(cpls),
                "match_score": round(score, 3) if score is not None else None,
                "match_samples": count,
                "wins": wins,
                "draws": draws,
                "losses": losses,
                "variation_scale": round(scale, 3),
                "state": "+".join(states) if states else "warmup",
                "accuracy_target": ACCURACY_TARGET,
                "accuracy_band": [ACCURACY_FLOOR, ACCURACY_CEILING],
            }
