"""Lightweight online pairwise preference model for safe chess move diversity.

Stockfish remains authoritative for legality, tactics and evaluation. This model only
re-ranks a bounded set of engine-approved candidates. It learns small preference
weights from the played move's post-move centipawn-loss feedback; it is not a
generative model and does not invent moves.
"""
from __future__ import annotations

import json
import math
import os
import threading
from pathlib import Path


_DEFAULT_WEIGHTS = {
    # Engine quality and tactical priorities are fixed, never weakened by training.
    "engine_loss_pawns": -2.00,
    "capture": 0.07,
    "check": 0.10,
    "promotion": 0.30,
    # Small learnable style preferences.
    "rank_two_three": 0.72,
    "rank_four_five": 0.48,
    "rank_six_ten": 0.30,
    "rank_eleven_fifteen": 0.12,
    "rank_recent_reuse": -0.34,
    "rank_one_streak": -0.85,
    "same_piece_repeat": -0.30,
    "same_move_repeat": -0.90,
    "minor_development": 0.15,
    "castling": 0.18,
    "center_move": 0.06,
}

_TRAINABLE = (
    "rank_two_three",
    "rank_four_five",
    "rank_six_ten",
    "rank_eleven_fifteen",
    "rank_recent_reuse",
    "same_piece_repeat",
    "same_move_repeat",
    "minor_development",
    "castling",
    "center_move",
)

_LIMITS = {
    "rank_two_three": (0.0, 1.15),
    "rank_four_five": (-0.05, 0.85),
    "rank_six_ten": (-0.10, 0.65),
    "rank_eleven_fifteen": (-0.15, 0.45),
    "rank_recent_reuse": (-1.20, -0.05),
    "same_piece_repeat": (-1.20, -0.05),
    "same_move_repeat": (-1.50, -0.20),
    "minor_development": (0.0, 0.40),
    "castling": (0.0, 0.45),
    "center_move": (-0.05, 0.30),
}


class OnlinePreferenceModel:
    """Small persistent pairwise ranker trained from observed move quality."""

    VERSION = 3

    def __init__(self, path: str | os.PathLike | None = None):
        configured = os.environ.get("CHESSKIDA_PREFERENCE_MODEL_PATH")
        self.path = Path(path or configured or (Path.cwd() / "chesskida_preference_model.json"))
        self.weights = dict(_DEFAULT_WEIGHTS)
        self.samples = 0
        self._lock = threading.RLock()
        self._load()

    @staticmethod
    def _sigmoid(value: float) -> float:
        value = max(-30.0, min(30.0, float(value)))
        return 1.0 / (1.0 + math.exp(-value))

    def _load(self) -> None:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            version = int(payload.get("version", 0))
            if version not in (1, 2, self.VERSION):
                return
            incoming = payload.get("weights", {})
            if isinstance(incoming, dict):
                for key, default in _DEFAULT_WEIGHTS.items():
                    value = float(incoming.get(key, default))
                    if math.isfinite(value):
                        self.weights[key] = value
            self.samples = max(0, int(payload.get("samples", 0)))
            if version < self.VERSION:
                # Preserve accumulated sample counts while adding a broader
                # top-15 rank prior to older local models.
                self.weights["engine_loss_pawns"] = _DEFAULT_WEIGHTS["engine_loss_pawns"]
                self.weights["rank_two_three"] = max(
                    0.72, self.weights["rank_two_three"]
                )
                self.weights["rank_four_five"] = max(
                    0.48, self.weights["rank_four_five"]
                )
                self.weights["rank_six_ten"] = max(
                    _DEFAULT_WEIGHTS["rank_six_ten"],
                    self.weights["rank_six_ten"],
                )
                self.weights["rank_eleven_fifteen"] = max(
                    _DEFAULT_WEIGHTS["rank_eleven_fifteen"],
                    self.weights["rank_eleven_fifteen"],
                )
                self.weights["rank_one_streak"] = min(
                    -0.85, self.weights["rank_one_streak"]
                )
        except (OSError, ValueError, TypeError, AttributeError, json.JSONDecodeError):
            return

    def score(self, features: dict[str, float]) -> float:
        """Return a comparable utility score; caller applies bounded softmax."""
        with self._lock:
            total = 0.0
            for key, weight in self.weights.items():
                try:
                    value = max(-2.0, min(2.0, float(features.get(key, 0.0))))
                except (TypeError, ValueError):
                    value = 0.0
                total += weight * value
            return max(-20.0, min(20.0, total))

    def observe(
        self,
        chosen_features: dict[str, float] | None,
        best_features: dict[str, float] | None,
        centipawn_loss: float | None,
    ) -> dict[str, int | str]:
        """Online pairwise update using post-move CPL as a soft preference label."""
        if not isinstance(chosen_features, dict) or not isinstance(best_features, dict):
            return self.status()
        try:
            loss = max(0.0, min(400.0, float(centipawn_loss)))
        except (TypeError, ValueError):
            return self.status()
        if not math.isfinite(loss):
            return self.status()

        diff = {}
        for key in _TRAINABLE:
            try:
                value = float(chosen_features.get(key, 0.0)) - float(best_features.get(key, 0.0))
            except (TypeError, ValueError):
                value = 0.0
            diff[key] = max(-2.0, min(2.0, value))
        if not any(abs(value) > 1e-9 for value in diff.values()):
            return self.status()

        # Strongly reward choices within 25cp of the shallow best line; penalize
        # choices at/above 100cp loss. Intermediate outcomes have soft labels.
        target = max(0.0, min(1.0, 1.0 - max(0.0, loss - 25.0) / 75.0))
        confidence = min(1.0, abs(target - 0.5) * 2.0)
        with self._lock:
            margin = sum(self.weights[key] * diff[key] for key in _TRAINABLE)
            probability = self._sigmoid(margin / 0.80)
            learning_rate = 0.035 / math.sqrt(1.0 + self.samples / 40.0)
            for key in _TRAINABLE:
                updated = self.weights[key] + (
                    learning_rate * confidence * (target - probability) * diff[key]
                )
                low, high = _LIMITS[key]
                self.weights[key] = max(low, min(high, updated))
            self.samples += 1
            # Persist each completed feedback sample so a short session still learns.
            self._save_locked()
            return self._status_locked()

    def _save_locked(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "version": self.VERSION,
                "samples": self.samples,
                "weights": self.weights,
            }
            temp_path = self.path.with_suffix(self.path.suffix + ".tmp")
            temp_path.write_text(
                json.dumps(payload, sort_keys=True, indent=2),
                encoding="utf-8",
            )
            temp_path.replace(self.path)
        except OSError:
            # Learning remains available in memory if the runtime is read-only.
            return

    def save(self) -> None:
        with self._lock:
            self._save_locked()

    def _status_locked(self) -> dict[str, int | str]:
        return {"version": self.VERSION, "samples": self.samples, "state": "online-pairwise"}

    def status(self) -> dict[str, int | str]:
        with self._lock:
            return self._status_locked()
