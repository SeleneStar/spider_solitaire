import json

import pytest

from spider_core import GameStorage, SpiderGame


def test_manual_and_auto_slots_round_trip(tmp_path):
    storage = GameStorage(tmp_path)
    game = SpiderGame(2, seed=42)
    game.deal()
    storage.save_manual(game, 321)
    storage.save_auto(game, 654)
    manual, manual_elapsed = storage.load_manual()
    auto, auto_elapsed = storage.load_auto()
    assert manual.to_dict() == game.to_dict()
    assert auto.to_dict() == game.to_dict()
    assert (manual_elapsed, auto_elapsed) == (321, 654)
    assert json.loads(storage.manual_path.read_text(encoding="utf-8"))["version"] == 1


def test_missing_manual_save_raises_file_not_found(tmp_path):
    storage = GameStorage(tmp_path)
    with pytest.raises(FileNotFoundError):
        storage.load_manual()


def test_bad_json_raises_value_error(tmp_path):
    storage = GameStorage(tmp_path)
    storage.directory.mkdir(parents=True, exist_ok=True)
    storage.manual_path.write_text("{broken", encoding="utf-8")
    with pytest.raises(ValueError):
        storage.load_manual()
