# -*- coding: utf-8 -*-
"""Pure-Python Spider Solitaire rules.

This module has no GUI or platform dependency. It is shared by the legacy
Tkinter frontend, the Kivy frontend, tests and the solver.
"""

from __future__ import annotations

import copy
import random
from dataclasses import dataclass
from typing import Optional


SAVE_VERSION = 1
SUITS = ("♠", "♥", "♣", "♦")
RED_SUITS = {1, 3}
RANK_TEXT = {
    1: "A", 2: "2", 3: "3", 4: "4", 5: "5", 6: "6", 7: "7",
    8: "8", 9: "9", 10: "10", 11: "J", 12: "Q", 13: "K",
}


@dataclass
class Card:
    rank: int
    suit: int
    face_up: bool = False

    @property
    def color(self) -> str:
        return "red" if self.suit in RED_SUITS else "black"


class SpiderGame:
    """Serializable Spider Solitaire rules engine."""

    COLUMN_COUNT = 10
    COMPLETE_COUNT = 8

    def __init__(self, suits: int = 1, seed: Optional[int] = None) -> None:
        if suits not in (1, 2, 4):
            raise ValueError("suits 必须是 1、2 或 4")
        self.suits = suits
        self.seed = seed
        self.columns: list[list[Card]] = []
        self.stock: list[Card] = []
        self.completed = 0
        self.foundations: list[int] = []
        self.moves = 0
        self.score = 500
        self.won = False
        self.history: list[dict] = []
        self.new_game(seed=seed)

    def new_game(self, seed: Optional[int] = None) -> None:
        self.seed = random.randrange(1, 2**31) if seed is None else seed
        rng = random.Random(self.seed)
        suit_pool = list(range(self.suits)) * (8 // self.suits)
        deck = [
            Card(rank=rank, suit=suit)
            for suit in suit_pool
            for rank in range(1, 14)
        ]
        rng.shuffle(deck)

        self.columns = [[] for _ in range(self.COLUMN_COUNT)]
        for _ in range(5):
            for column in self.columns:
                column.append(deck.pop())
        for column in self.columns[:4]:
            column.append(deck.pop())
        for column in self.columns:
            column[-1].face_up = True

        self.stock = deck
        self.completed = 0
        self.foundations = []
        self.moves = 0
        self.score = 500
        self.won = False
        self.history = []

    @property
    def cards_left(self) -> int:
        return sum(len(column) for column in self.columns) + len(self.stock)

    @property
    def deals_left(self) -> int:
        return len(self.stock) // self.COLUMN_COUNT

    def can_deal(self) -> bool:
        return bool(self.stock) and all(self.columns)

    def movable_tail(self, column_index: int, start_index: int) -> bool:
        if not 0 <= column_index < len(self.columns):
            return False
        column = self.columns[column_index]
        if not 0 <= start_index < len(column):
            return False
        tail = column[start_index:]
        if not tail or any(not card.face_up for card in tail):
            return False
        return all(
            left.suit == right.suit and left.rank == right.rank + 1
            for left, right in zip(tail, tail[1:])
        )

    def can_move(self, from_col: int, start_index: int, to_col: int) -> bool:
        if from_col == to_col or not self.movable_tail(from_col, start_index):
            return False
        moving_card = self.columns[from_col][start_index]
        destination = self.columns[to_col]
        if not destination:
            return True
        top = destination[-1]
        return top.face_up and top.rank == moving_card.rank + 1

    def _snapshot(self) -> None:
        self.history.append({
            "columns": copy.deepcopy(self.columns),
            "stock": copy.deepcopy(self.stock),
            "completed": self.completed,
            "foundations": list(self.foundations),
            "moves": self.moves,
            "score": self.score,
            "won": self.won,
        })

    @staticmethod
    def _cards_from_data(cards: object, field: str) -> list[Card]:
        if not isinstance(cards, list):
            raise ValueError(f"存档字段 {field} 不是牌列表")
        result: list[Card] = []
        for item in cards:
            if (
                not isinstance(item, list)
                or len(item) != 3
                or not isinstance(item[0], int)
                or not isinstance(item[1], int)
                or not isinstance(item[2], bool)
                or not 1 <= item[0] <= 13
                or item[1] not in range(4)
            ):
                raise ValueError(f"存档字段 {field} 含有无效卡牌")
            result.append(Card(item[0], item[1], item[2]))
        return result

    @staticmethod
    def _cards_to_data(cards: list[Card]) -> list[list[int | bool]]:
        return [[card.rank, card.suit, card.face_up] for card in cards]

    def to_dict(self) -> dict:
        return {
            "version": SAVE_VERSION,
            "suits": self.suits,
            "seed": self.seed,
            "columns": [self._cards_to_data(column) for column in self.columns],
            "stock": self._cards_to_data(self.stock),
            "completed": self.completed,
            "foundations": list(self.foundations),
            "moves": self.moves,
            "score": self.score,
            "won": self.won,
            "history": [
                {
                    "columns": [
                        self._cards_to_data(column)
                        for column in snapshot["columns"]
                    ],
                    "stock": self._cards_to_data(snapshot["stock"]),
                    "completed": snapshot["completed"],
                    "foundations": list(snapshot.get(
                        "foundations", [0] * snapshot["completed"]
                    )),
                    "moves": snapshot["moves"],
                    "score": snapshot["score"],
                    "won": snapshot["won"],
                }
                for snapshot in self.history
            ],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "SpiderGame":
        if not isinstance(data, dict) or data.get("version") != SAVE_VERSION:
            raise ValueError("不支持的存档版本")
        suits = data.get("suits")
        completed = data.get("completed")
        moves = data.get("moves")
        score = data.get("score")
        seed = data.get("seed")
        won = data.get("won")
        if (
            suits not in (1, 2, 4)
            or not isinstance(completed, int)
            or not 0 <= completed <= 8
            or not isinstance(moves, int)
            or moves < 0
            or not isinstance(score, int)
            or not 0 <= score <= 10**9
            or not isinstance(seed, int)
            or not isinstance(won, bool)
            or not isinstance(data.get("columns"), list)
            or len(data["columns"]) != cls.COLUMN_COUNT
            or not isinstance(data.get("history"), list)
        ):
            raise ValueError("存档局面字段不完整或已损坏")

        columns = [
            cls._cards_from_data(column, f"columns[{index}]")
            for index, column in enumerate(data["columns"])
        ]
        stock = cls._cards_from_data(data.get("stock"), "stock")
        allowed_suits = set(range(suits))
        if any(card.suit not in allowed_suits for card in stock):
            raise ValueError("存档中包含当前难度没有的花色")
        if any(card.suit not in allowed_suits for column in columns for card in column):
            raise ValueError("存档中包含当前难度没有的花色")
        if any(card.face_up for card in stock):
            raise ValueError("牌堆中的牌不应为明牌")
        for column in columns:
            seen_face_up = False
            for card in column:
                if card.face_up:
                    seen_face_up = True
                elif seen_face_up:
                    raise ValueError("暗牌不能出现在明牌上方")

        remaining = sum(len(column) for column in columns) + len(stock)
        if remaining != 104 - completed * 13 or len(stock) % 10:
            raise ValueError("存档牌数不守恒")
        if won != (completed == cls.COMPLETE_COUNT):
            raise ValueError("存档胜负状态与完成组数不一致")

        raw_foundations = data.get("foundations")
        if raw_foundations is None:
            foundations = [0] * completed
        elif (
            isinstance(raw_foundations, list)
            and len(raw_foundations) == completed
            and all(
                isinstance(suit, int) and suit in allowed_suits
                for suit in raw_foundations
            )
        ):
            foundations = list(raw_foundations)
        else:
            raise ValueError("已完成牌组的花色记录无效")

        history: list[dict] = []
        for index, item in enumerate(data["history"]):
            if not isinstance(item, dict):
                raise ValueError("撤销历史已损坏")
            snap_columns = [
                cls._cards_from_data(column, f"history[{index}]")
                for column in item.get("columns", [])
            ]
            if len(snap_columns) != cls.COLUMN_COUNT:
                raise ValueError("撤销历史列数不正确")
            snap_stock = cls._cards_from_data(
                item.get("stock"), f"history[{index}].stock"
            )
            snap_completed = item.get("completed")
            if (
                not isinstance(snap_completed, int)
                or not 0 <= snap_completed <= cls.COMPLETE_COUNT
                or sum(len(column) for column in snap_columns) + len(snap_stock)
                != 104 - snap_completed * 13
            ):
                raise ValueError("撤销历史牌数不守恒")
            raw_snap_foundations = item.get("foundations")
            if raw_snap_foundations is None:
                snap_foundations = [0] * snap_completed
            elif (
                isinstance(raw_snap_foundations, list)
                and len(raw_snap_foundations) == snap_completed
                and all(
                    isinstance(suit, int) and suit in allowed_suits
                    for suit in raw_snap_foundations
                )
            ):
                snap_foundations = list(raw_snap_foundations)
            else:
                raise ValueError("撤销历史的完成牌组记录无效")
            history.append({
                "columns": snap_columns,
                "stock": snap_stock,
                "completed": snap_completed,
                "foundations": snap_foundations,
                "moves": int(item.get("moves", 0)),
                "score": int(item.get("score", 0)),
                "won": bool(item.get("won", False)),
            })

        game = cls(suits=suits, seed=seed)
        game.columns = columns
        game.stock = stock
        game.completed = completed
        game.foundations = foundations
        game.moves = moves
        game.score = score
        game.won = won
        game.history = history
        return game

    def undo(self) -> bool:
        if not self.history:
            return False
        state = self.history.pop()
        self.columns = state["columns"]
        self.stock = state["stock"]
        self.completed = state["completed"]
        self.foundations = list(state.get("foundations", [0] * self.completed))
        self.moves = state["moves"]
        self.score = state["score"]
        self.won = state["won"]
        return True

    def move(self, from_col: int, start_index: int, to_col: int) -> bool:
        if not self.can_move(from_col, start_index, to_col):
            return False
        self._snapshot()
        moving = self.columns[from_col][start_index:]
        del self.columns[from_col][start_index:]
        self.columns[to_col].extend(moving)
        source = self.columns[from_col]
        if source and not source[-1].face_up:
            source[-1].face_up = True
        self.moves += 1
        self.score = max(0, self.score - 1)
        self._collect_completions()
        return True

    def deal(self) -> bool:
        if not self.can_deal():
            return False
        self._snapshot()
        for column in self.columns:
            card = self.stock.pop()
            card.face_up = True
            column.append(card)
        self.moves += 1
        self.score = max(0, self.score - 1)
        self._collect_completions()
        return True

    def _collect_completions(self) -> int:
        removed_total = 0
        while True:
            found = False
            for column in self.columns:
                if len(column) < 13:
                    continue
                tail = column[-13:]
                if not all(card.face_up for card in tail):
                    continue
                same_suit = len({card.suit for card in tail}) == 1
                ranks_ok = [card.rank for card in tail] == list(range(13, 0, -1))
                if not (same_suit and ranks_ok):
                    continue
                del column[-13:]
                if column and not column[-1].face_up:
                    column[-1].face_up = True
                self.foundations.append(tail[0].suit)
                self.completed += 1
                self.score += 100
                removed_total += 1
                found = True
                if self.completed >= self.COMPLETE_COUNT:
                    self.won = True
                break
            if not found:
                break
        return removed_total

    def find_hint(self) -> Optional[dict]:
        candidates: list[tuple[int, dict]] = []
        for from_col, column in enumerate(self.columns):
            for start_index in range(len(column)):
                if not self.movable_tail(from_col, start_index):
                    continue
                for to_col, destination in enumerate(self.columns):
                    if not self.can_move(from_col, start_index, to_col):
                        continue
                    priority = (
                        60
                        if destination
                        and destination[-1].suit == column[start_index].suit
                        else 0
                    )
                    if destination:
                        priority += 15
                    else:
                        priority -= 20
                    if start_index > 0 and not column[start_index - 1].face_up:
                        priority += 45
                    if start_index == len(column) - 1:
                        priority += 5
                    trial = copy.deepcopy(self)
                    trial.history = []
                    trial.move(from_col, start_index, to_col)
                    if trial.completed > self.completed:
                        priority += 1000
                    if trial.won:
                        priority += 5000
                    if start_index == 0 and not destination:
                        priority -= 80
                    candidates.append((priority, {
                        "type": "move",
                        "from": from_col,
                        "start": start_index,
                        "to": to_col,
                    }))
        if candidates:
            candidates.sort(key=lambda item: item[0], reverse=True)
            return candidates[0][1]
        if self.can_deal():
            return {"type": "deal"}
        return None
