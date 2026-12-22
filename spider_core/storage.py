"""Atomic, cross-platform save files for Spider Solitaire."""

from __future__ import annotations

import json
import os
from pathlib import Path
import time
from typing import Optional

from platformdirs import user_data_dir

from .game import SAVE_VERSION, SpiderGame


class GameStorage:
    """One automatic slot and one manually saved slot."""

    def __init__(self, directory: Optional[Path | str] = None) -> None:
        if directory is None:
            override = os.environ.get("SPIDER_DATA_DIR")
            directory = Path(override) if override else Path(
                user_data_dir("SpiderSolitaire", appauthor=False, roaming=False)
            )
        self.directory = Path(directory)
        self.manual_path = self.directory / "savegame.json"
        self.autosave_path = self.directory / "autosave.json"

    @staticmethod
    def _write(path: Path, payload: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + ".tmp")
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)

    @staticmethod
    def _read(path: Path) -> dict:
        with path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
        if not isinstance(payload, dict):
            raise ValueError("存档文件不是有效对象")
        return payload

    @staticmethod
    def _payload(game: SpiderGame, elapsed_seconds: int) -> dict:
        return {
            "version": SAVE_VERSION,
            "saved_at": int(time.time()),
            "elapsed_seconds": max(0, int(elapsed_seconds)),
            "game": game.to_dict(),
        }

    def save_manual(self, game: SpiderGame, elapsed_seconds: int) -> Path:
        self._write(self.manual_path, self._payload(game, elapsed_seconds))
        return self.manual_path

    def save_auto(self, game: SpiderGame, elapsed_seconds: int) -> Path:
        self._write(self.autosave_path, self._payload(game, elapsed_seconds))
        return self.autosave_path

    def save_to(
        self,
        path: Path | str,
        game: SpiderGame,
        elapsed_seconds: int,
    ) -> Path:
        destination = Path(path)
        self._write(destination, self._payload(game, elapsed_seconds))
        return destination

    def load_manual(self) -> tuple[SpiderGame, int]:
        return self._load(self.manual_path)

    def load_auto(self) -> tuple[SpiderGame, int]:
        return self._load(self.autosave_path)

    def load_from(self, path: Path | str) -> tuple[SpiderGame, int]:
        return self._load(Path(path))

    def _load(self, path: Path) -> tuple[SpiderGame, int]:
        payload = self._read(path)
        if payload.get("version") != SAVE_VERSION:
            raise ValueError("不支持的存档文件版本")
        elapsed = payload.get("elapsed_seconds", 0)
        if not isinstance(elapsed, int) or elapsed < 0:
            raise ValueError("存档时间无效")
        return SpiderGame.from_dict(payload.get("game")), elapsed
