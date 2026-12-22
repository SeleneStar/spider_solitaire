"""Shared rules and persistence for every Spider Solitaire frontend."""

from .game import Card, SpiderGame
from .storage import GameStorage

__all__ = ["Card", "SpiderGame", "GameStorage"]
