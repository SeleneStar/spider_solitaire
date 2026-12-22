from spider_core import SpiderGame
from spider_solver import SpiderSolver, rank_recommendations


def test_heuristic_recommendation_has_an_explanation():
    game = SpiderGame(1, seed=20261120)
    recommendations = rank_recommendations(game)
    assert recommendations
    assert recommendations[0]["type"] in {"move", "deal"}
    assert recommendations[0]["reason"]


def test_timeout_never_modifies_live_game():
    game = SpiderGame(1, seed=2)
    before = game.to_dict()
    result = SpiderSolver(
        game, time_limit=0.15, max_nodes=8_000, beam_width=24, max_depth=100
    ).solve()
    assert result.status in {"timeout", "exhausted"}
    assert result.actions == ()
    assert "不代表" in result.message and "无解" in result.message
    assert game.to_dict() == before


def test_finds_and_replays_a_complete_single_suit_solution():
    game = SpiderGame(1, seed=20261120)
    result = SpiderSolver(
        game,
        time_limit=9.0,
        max_nodes=700_000,
        max_depth=450,
        beam_width=90,
    ).solve()
    assert result.solved, result.message
    for action in result.actions:
        if action["type"] == "deal":
            assert game.deal()
        else:
            assert game.move(action["from"], action["start"], action["to"])
    assert game.won
    assert game.completed == 8


def test_patient_strategy_rescues_a_deal_where_the_fast_beam_fails():
    game = SpiderGame(1, seed=6)
    result = SpiderSolver(
        game,
        time_limit=24.0,
        max_nodes=1_200_000,
        max_depth=500,
        beam_width=90,
    ).solve()
    assert result.solved, result.message
    assert "保守预留" in result.message
    for action in result.actions:
        if action["type"] == "deal":
            assert game.deal()
        else:
            assert game.move(action["from"], action["start"], action["to"])
    assert game.won
