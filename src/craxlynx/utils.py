"""Utilidades internas: hashes, PRNG determinista y helpers de tiempo."""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timezone
from typing import Any, Iterable, Sequence, TypeVar

T = TypeVar("T")

_MASK = 0xFFFFFFFF


def sha256_hex(*parts: Any) -> str:
    """sha256 de las partes unidas con '|' (equivalente a sha256(...parts) del diseño original)."""
    return hashlib.sha256("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()


def random_seed(nbytes: int = 16) -> str:
    return secrets.token_hex(nbytes)


def random_id(prefix: str = "p", nbytes: int = 4) -> str:
    return f"{prefix}_{secrets.token_hex(nbytes)}"


def iso_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def imul(a: int, b: int) -> int:
    """Multiplicación entera de 32 bits con desbordamiento (equivalente a Math.imul)."""
    return ((a & _MASK) * (b & _MASK)) & _MASK


class Rng:
    """PRNG determinista mulberry32 (mismo algoritmo que la versión original)."""

    def __init__(self, seed_input: Any) -> None:
        if isinstance(seed_input, int):
            self._state = seed_input & _MASK
        else:
            self._state = int(sha256_hex(str(seed_input))[:8], 16) & _MASK

    def next(self) -> float:
        a = (self._state + 0x6D2B79F5) & _MASK
        self._state = a
        t = imul(a ^ (a >> 15), a | 1)
        t = ((t + imul(t ^ (t >> 7), t | 61)) & _MASK) ^ t
        return ((t ^ (t >> 14)) & _MASK) / 4294967296.0

    def int(self, min_value: int, max_value: int) -> int:
        return int(self.next() * (max_value - min_value + 1)) + min_value

    def pick(self, items: Sequence[T]) -> T:
        return items[int(self.next() * len(items))]

    def chance(self, probability: float) -> bool:
        return self.next() < probability

    def weighted(self, entries: Iterable[tuple[T, float]]) -> T:
        items = list(entries)
        total = sum(weight for _, weight in items)
        r = self.next() * total
        last = items[-1][0]
        for value, weight in items:
            r -= weight
            if r <= 0:
                return value
        return last


def sub_rng(seed: str, section: str) -> Rng:
    """Flujo PRNG independiente por sección: añadir una sección no altera las demás."""
    return Rng(f"{seed}:{section}")
