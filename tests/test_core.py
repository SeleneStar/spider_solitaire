from copy import deepcopy

import pytest

from spider_core import SpiderGame
from spider_core.game import Card


@pytest.mark.parametrize("suits", [1, 2, 4])
def test_new_game_has_complete_deck(suits):
    game = SpiderGame(suits=suits, seed=20261120)
    assert game.cards_left == 104
    assert sum(map(len, game.columns)) == 54
    assert len(game.stock) == 50
    assert game.deals_left == 5
    assert len(game.columns) == 10


def test_seed_is_reproducible():
    first = SpiderGame(1, seed=123)
    second = SpiderGame(1, seed=123)
    assert first.to_dict() == second.to_dict()


def test_deal_and_undo_are_reversible():
    game = SpiderGame(1, seed=7)
    before = game.to_dict()
    assert game.deal()
    assert game.moves == 1
    assert game.deals_left == 4
    assert game.undo()
    assert game.to_dict() == before


def test_multi_card_tail_moves_as_one_unit():
    game = SpiderGame(1, seed=1)
    game.columns = [[] for _ in range(10)]
    game.stock = []
    game.columns[0] = [
        Card(5, 0, True), Card(8, 0, True), Card(7, 0, True), Card(6, 0, True)
    ]
    game.columns[1] = [Card(9, 1, True)]
    assert game.can_move(0, 1, 1)
    assert not game.can_move(0, 2, 1)
    assert game.move(0, 1, 1)
    assert [(card.rank, card.suit) for card in game.columns[0]] == [(5, 0)]
    assert [(card.rank, card.suit) for card in game.columns[1]] == [
        (9, 1), (8, 0), (7, 0), (6, 0)
    ]


def test_completed_suits_are_tracked_and_restored_by_undo():
    game = SpiderGame(2, seed=1)
    game.columns = [[] for _ in range(10)]
    game.stock = []
    game.columns[0] = [Card(rank, 0, True) for rank in range(13, 0, -1)]
    game.columns[1] = [Card(rank, 1, True) for rank in range(13, 0, -1)]
    game.columns[2] = [Card(1, 0, False) for _ in range(78)]
    game._snapshot()
    assert game._collect_completions() == 2
    assert game.completed == 2
    assert game.foundations == [0, 1]
    assert game.undo()
    assert game.completed == 0
    assert game.foundations == []


def test_saved_game_round_trip():
    game = SpiderGame(4, seed=33)
    game.deal()
    game.undo()
    game.deal()
    data = game.to_dict()
    restored = SpiderGame.from_dict(deepcopy(data))
    assert restored.to_dict() == data
    assert restored.undo()


def test_legacy_save_without_foundations_still_loads():
    game = SpiderGame(2, seed=3)
    data = game.to_dict()
    data.pop("foundations")
    for item in data["history"]:
        item.pop("foundations", None)
    restored = SpiderGame.from_dict(data)
    assert restored.completed == 0
    assert restored.foundations == []


def test_corrupt_save_is_rejected():
    game = SpiderGame(1, seed=2)
    data = game.to_dict()
    data["stock"] = data["stock"][:-1]
    with pytest.raises(ValueError):
        SpiderGame.from_dict(data)
