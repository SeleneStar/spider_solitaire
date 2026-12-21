# -*- coding: utf-8 -*-
"""蜘蛛纸牌的启发式推荐与自动求解。

求解器使用不可变局面和束搜索（beam search）。它不会修改界面中的游戏；
找到的步骤以普通字典列表返回，由界面逐步执行，因此搜索可以放在后台线程。

蜘蛛纸牌在最坏情况下搜索空间很大，所以自动求解设有时间、节点和深度上限。
达到上限时会诚实返回 timeout，而不会把一条未完成的路线当作答案。
"""

from __future__ import annotations

from dataclasses import dataclass
import heapq
import threading
import time
from typing import Callable, Optional


FACE_UP = 64
Action = tuple[int, int, int, int] | tuple[int]
State = tuple[tuple[tuple[int, ...], ...], tuple[int, ...], int]


@dataclass(frozen=True)
class SolveResult:
    status: str
    actions: tuple[dict, ...]
    nodes: int
    elapsed: float
    message: str

    @property
    def solved(self) -> bool:
        return self.status == "solved"


def _rank(code: int) -> int:
    return ((code & 63) // 4) + 1


def _suit(code: int) -> int:
    return (code & 63) % 4


def _face_up(code: int) -> bool:
    return bool(code & FACE_UP)


def _encode_card(card) -> int:
    code = (card.rank - 1) * 4 + card.suit
    return code | FACE_UP if card.face_up else code


def _action_to_dict(action: Action) -> dict:
    if action[0] == 0:
        return {
            "type": "move",
            "from": action[1],
            "start": action[2],
            "to": action[3],
        }
    return {"type": "deal"}


def encode_game(game) -> State:
    columns = tuple(
        tuple(_encode_card(card) for card in column)
        for column in game.columns
    )
    stock = tuple(_encode_card(card) for card in game.stock)
    return columns, stock, game.completed


def _collect_completions(columns: list[list[int]], completed: int) -> int:
    """原地收走完整 K-A，并返回新的完成组数。"""
    while True:
        found = False
        for column in columns:
            if len(column) < 13:
                continue
            tail = column[-13:]
            if not all(_face_up(code) for code in tail):
                continue
            if len({_suit(code) for code in tail}) != 1:
                continue
            if [_rank(code) for code in tail] != list(range(13, 0, -1)):
                continue
            del column[-13:]
            if column and not _face_up(column[-1]):
                column[-1] |= FACE_UP
            completed += 1
            found = True
            break
        if not found:
            return completed


def legal_moves(state: State, *, include_relocations: bool = False) -> list[Action]:
    """生成所有合法动作，先返回移动，最后返回发牌。"""
    columns, stock, _completed = state
    actions: list[Action] = []
    for from_col, column in enumerate(columns):
        if not column or not _face_up(column[-1]):
            continue
        starts: list[int] = []
        index = len(column) - 1
        starts.append(index)
        while index > 0:
            left, right = column[index - 1], column[index]
            if (
                _face_up(left)
                and _suit(left) == _suit(right)
                and _rank(left) == _rank(right) + 1
            ):
                index -= 1
                starts.append(index)
            else:
                break
        for start in starts:
            moving_rank = _rank(column[start])
            for to_col, destination in enumerate(columns):
                if to_col == from_col:
                    continue
                if destination:
                    top = destination[-1]
                    if _face_up(top) and _rank(top) == moving_rank + 1:
                        actions.append((0, from_col, start, to_col))
                elif start > 0 or include_relocations:
                    actions.append((0, from_col, start, to_col))
    if stock and len(stock) >= 10 and all(columns):
        actions.append((1,))
    return actions


def apply_action(state: State, action: Action) -> State:
    columns_tuple, stock, completed = state
    columns = [list(column) for column in columns_tuple]
    if action[0] == 0:
        _kind, from_col, start, to_col = action
        moving = columns[from_col][start:]
        del columns[from_col][start:]
        columns[to_col].extend(moving)
        source = columns[from_col]
        if source and not _face_up(source[-1]):
            source[-1] |= FACE_UP
        completed = _collect_completions(columns, completed)
    else:
        remaining = list(stock)
        for column in columns:
            card = remaining.pop()
            column.append(card | FACE_UP)
        stock = tuple(remaining)
        completed = _collect_completions(columns, completed)
    return tuple(tuple(column) for column in columns), stock, completed


def describe_action(action: dict) -> str:
    if action.get("type") == "deal":
        return "发一轮牌"
    return f"第 {action['from'] + 1} 列 → 第 {action['to'] + 1} 列"


def heuristic_score(state: State) -> int:
    """评价局面；分数越高表示越接近同花色成组与通关。"""
    columns, stock, completed = state
    if completed >= 8:
        return 10_000_000

    score = completed * 100_000
    hidden = 0
    face_up = 0
    same_suit_links = 0
    rank_links = 0
    run_bonus = 0
    empty_columns = 0

    for column in columns:
        if not column:
            empty_columns += 1
            continue
        run_length = 1
        for index, code in enumerate(column):
            if _face_up(code):
                face_up += 1
            else:
                hidden += 1
            if index == 0:
                continue
            left, right = column[index - 1], code
            if not (_face_up(left) and _face_up(right)):
                run_length = 1
                continue
            if _rank(left) == _rank(right) + 1:
                rank_links += 1
                if _suit(left) == _suit(right):
                    same_suit_links += 1
                    run_length += 1
                    run_bonus += run_length * run_length
                else:
                    run_length = 1
            else:
                run_length = 1

    # 不直接奖励“消耗牌堆”：过早把五轮牌全部发完，往往会把好牌埋死。
    # 发下一轮会新增十张明牌，天然获得 40 分；真正翻暗牌的一步会获得更高分。
    score += face_up * 4 - hidden * 16
    score += same_suit_links * 34 + rank_links * 3 + run_bonus * 2
    # 发牌要求十列都非空；牌堆未空时，空列过多反而是需要优先修补的弱点。
    score += empty_columns * (-55 if stock else 90)
    score += min(len(stock), 50)
    return score


class SpiderSolver:
    """对 SpiderGame 的当前局面进行后台可取消的自动求解。"""

    def __init__(
        self,
        game,
        *,
        time_limit: float = 12.0,
        max_nodes: int = 650_000,
        max_depth: int = 520,
        beam_width: int = 110,
    ) -> None:
        self.initial_state = encode_game(game)
        self.time_limit = max(0.2, float(time_limit))
        self.max_nodes = max(100, int(max_nodes))
        self.max_depth = max(10, int(max_depth))
        self.beam_width = max(8, int(beam_width))

    def solve(
        self,
        cancel_event: Optional[threading.Event] = None,
        progress: Optional[Callable[[int, int, int], None]] = None,
    ) -> SolveResult:
        started = time.monotonic()
        initial = self.initial_state
        if initial[2] >= 8:
            return SolveResult("solved", (), 0, 0.0, "这局已经通关")

        # 每项为 (启发分数, 局面, 从开局到这里的动作)。
        frontier: list[tuple[int, State, tuple[Action, ...]]] = [
            (heuristic_score(initial), initial, ())
        ]
        seen: set[State] = {initial}
        nodes = 0
        last_progress_nodes = 0

        for depth in range(1, self.max_depth + 1):
            generated: dict[State, tuple[int, tuple[Action, ...]]] = {}
            for _score, state, path in frontier:
                actions = legal_moves(state)
                # 先尝试能立刻收走一组或发牌的动作，尽早找到胜利节点。
                for action in actions:
                    nodes += 1
                    if nodes % 96 == 0:
                        if cancel_event is not None and cancel_event.is_set():
                            return SolveResult(
                                "cancelled", (), nodes,
                                time.monotonic() - started, "已停止自动求解",
                            )
                        if time.monotonic() - started >= self.time_limit:
                            return SolveResult(
                                "timeout", (), nodes,
                                time.monotonic() - started,
                                "未能在限定时间内找到完整解法",
                            )
                        if nodes >= self.max_nodes:
                            return SolveResult(
                                "timeout", (), nodes,
                                time.monotonic() - started,
                                "搜索规模达到上限，未能找到完整解法",
                            )
                        if (
                            progress is not None
                            and nodes - last_progress_nodes >= 4096
                        ):
                            progress(depth, nodes, self.max_nodes)
                            last_progress_nodes = nodes
                    child = apply_action(state, action)
                    new_path = path + (action,)
                    if child[2] >= 8:
                        actions_out = tuple(_action_to_dict(a) for a in new_path)
                        return SolveResult(
                            "solved", actions_out, nodes,
                            time.monotonic() - started,
                            f"找到 {len(new_path)} 步通关路线",
                        )
                    if child in seen:
                        continue
                    score = heuristic_score(child)
                    old = generated.get(child)
                    if old is None or (score, -len(new_path)) > (old[0], -len(old[1])):
                        generated[child] = (score, new_path)

            if not generated:
                return SolveResult(
                    "exhausted", (), nodes, time.monotonic() - started,
                    "搜索完了所有可达局面，但当前牌局未能通关",
                )
            selected = heapq.nlargest(
                self.beam_width, generated.items(),
                key=lambda item: (item[1][0], -len(item[1][1])),
            )
            frontier = [
                (candidate[0], child, candidate[1])
                for child, candidate in selected
            ]
            seen.update(child for _score, child, _path in frontier)

        return SolveResult(
            "timeout", (), nodes, time.monotonic() - started,
            "搜索深度达到上限，未能找到完整解法",
        )


def rank_recommendations(game, limit: int = 6) -> list[dict]:
    """给界面提供一个带解释的最佳单步建议。"""
    state = encode_game(game)
    if state[2] >= 8:
        return []
    recommendations: list[dict] = []
    before = heuristic_score(state)
    for action in legal_moves(state, include_relocations=True):
        child = apply_action(state, action)
        after = heuristic_score(child)
        action_dict = _action_to_dict(action)
        gain = after - before
        if action_dict["type"] == "move":
            from_col, start, to_col = (
                action_dict["from"], action_dict["start"], action_dict["to"]
            )
            source = game.columns[from_col]
            moving = source[start]
            destination = game.columns[to_col]
            if child[2] > state[2]:
                reason = "可以直接收走一组 K 到 A，优先完成"
                gain += 500_000
            elif not destination:
                reason = "腾出空列，为后续调牌留出空间"
            elif moving.suit == destination[-1].suit:
                reason = "接成同花色连续牌组，以后可以整体移动"
                gain += 90
            elif start > 0 and not source[start - 1].face_up:
                reason = "移开这组牌可以翻开一张暗牌"
                gain += 65
            else:
                reason = "按点数衔接，并为后续翻开暗牌或收牌做准备"
            action_dict["reason"] = reason
        else:
            action_dict["reason"] = "目前没有更好的移动，发一轮牌可以打开新局面"
            gain -= 12
        action_dict["gain"] = gain
        recommendations.append(action_dict)
    recommendations.sort(key=lambda item: item["gain"], reverse=True)
    return recommendations[:max(1, int(limit))]
