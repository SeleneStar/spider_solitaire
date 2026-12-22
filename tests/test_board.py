from kivy.uix.widget import Widget

from spider_core import SpiderGame
from spider_core.game import Card
from spider_ui.board import TableBoard


def controlled_multi_card_game():
    game = SpiderGame(1, seed=1)
    game.columns = [[] for _ in range(10)]
    game.stock = []
    game.columns[0] = [
        Card(5, 0, True), Card(8, 0, True), Card(7, 0, True), Card(6, 0, True)
    ]
    game.columns[1] = [Card(9, 1, True)]
    return game


def make_board(game):
    actions = []
    board = TableBoard(game, on_action=actions.append)
    board.pos = (0, 30)
    board.size = (1200, 760)
    board.render()
    return board, actions


def card_anchor(board, column, index):
    hit = next(
        item for item in board.card_hits
        if item[0] == column and item[1] == index
    )
    _column, _index, left, bottom, width, height = hit
    # Grab the exposed top strip of an overlapping starting card.
    return left + width * 0.5, bottom + height - 10


def test_direct_drag_moves_three_overlapping_cards_as_a_group():
    game = controlled_multi_card_game()
    board, actions = make_board(game)
    start_x, start_y = card_anchor(board, 0, 1)
    target_x = board.layout["x_positions"][1] + board.layout["card_w"] / 2
    target_y = start_y - 30
    assert board.pointer_down(start_x, start_y, 1)
    board.pointer_move((start_x + target_x) / 2, target_y, 1)
    board.pointer_move(target_x, target_y, 1)
    assert board.dragging and board.hover_target == 1
    board.pointer_up(target_x, target_y, 1)
    assert actions == ["移动完成"]
    assert [(card.rank, card.suit) for card in game.columns[1]][-3:] == [
        (8, 0), (7, 0), (6, 0)
    ]
    assert game.moves == 1


def test_click_then_drag_same_selected_group_works():
    game = controlled_multi_card_game()
    board, _actions = make_board(game)
    start_x, start_y = card_anchor(board, 0, 1)
    target_x = board.layout["x_positions"][1] + board.layout["card_w"] / 2
    board.pointer_down(start_x, start_y, 2)
    board.pointer_up(start_x, start_y, 2)
    assert board.selection == (0, 1)
    board.pointer_down(start_x, start_y, 3)
    assert board.press_info["toggle_on_release"]
    board.pointer_move(target_x, start_y - 20, 3)
    board.pointer_up(target_x, start_y - 20, 3)
    assert board.selection is None
    assert game.moves == 1
    assert len(game.columns[1]) == 4


def test_touch_coordinates_are_converted_from_window_to_board_local():
    board, _actions = make_board(controlled_multi_card_game())

    class FakeTouch:
        x = board.x + 123
        y = board.y + 456

    assert board._local(FakeTouch()) == (123, 456)


def test_stock_click_invokes_deal_callback_without_touching_cards():
    game = SpiderGame(1, seed=5)
    calls = []
    board = TableBoard(game, on_deal=lambda: calls.append("deal"))
    board.pos = (0, 30)
    board.size = (1200, 760)
    board.render()
    left, bottom, width, height = board.stock_hit
    assert board.pointer_down(left + width / 2, bottom + height / 2, 9)
    assert calls == ["deal"]


def test_touch_mode_grabs_full_run_even_when_finger_hits_lower_card():
    game = controlled_multi_card_game()
    actions = []
    board = TableBoard(game, on_action=actions.append, touch_mode=True)
    board.pos = (0, 30)
    board.size = (1200, 760)
    board.render()
    # Every card of the run is a valid touch target; grabbing the lower 6
    # upgrades to the complete 8-7-6 run rather than moving just the 6.
    start_x, start_y = card_anchor(board, 0, 3)
    assert board.pointer_down(start_x, start_y, 12)
    assert board.selection == (0, 1)
    target_x = board.layout["x_positions"][1] + board.layout["card_w"] / 2
    board.pointer_move(target_x, start_y - 10, 12)
    board.pointer_up(target_x, start_y - 10, 12)
    assert actions == ["移动完成"]
    assert [(card.rank, card.suit) for card in game.columns[1]][-3:] == [
        (8, 0), (7, 0), (6, 0)
    ]


def test_touch_mode_run_badges_render():
    game = controlled_multi_card_game()
    board = TableBoard(game, touch_mode=True)
    board.pos = (0, 30)
    board.size = (1200, 760)
    board.render()
    assert board._run_ranges(game.columns[0]) == [(1, 3)]
