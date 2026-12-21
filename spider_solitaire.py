# -*- coding: utf-8 -*-
"""蜘蛛纸牌（Spider Solitaire）——纯 Python + Tkinter 桌面游戏。

运行：
    python spider_solitaire.py

无需安装第三方依赖。支持 1 / 2 / 4 花色、拖拽或两次点击移动、
撤销、提示、统计、自动收牌和胜利判定。
"""

from __future__ import annotations

import copy
import json
import math
import os
from pathlib import Path
import queue
import random
import threading
import time
import tkinter as tk
from dataclasses import dataclass
from typing import Optional

from spider_solver import (
    SpiderSolver,
    describe_action,
    rank_recommendations,
)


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
    """无界面蜘蛛纸牌规则引擎，方便独立测试和撤销。"""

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
        """转换成可写入 JSON 的完整局面，包含撤销历史。"""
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
        """从存档恢复，并在覆盖当前对象前完成全部校验。"""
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
            # 兼容旧存档：旧版未记录每组花色，用单花色黑桃作为中性占位。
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
            snap_stock = cls._cards_from_data(item.get("stock"), f"history[{index}].stock")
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
        """移除所有完整的 K-A 同花顺，并返回本次移除组数。"""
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
        """返回一个经过简单启发式排序的合法操作。"""
        candidates: list[tuple[int, dict]] = []
        for from_col, column in enumerate(self.columns):
            for start_index in range(len(column)):
                if not self.movable_tail(from_col, start_index):
                    continue
                for to_col, destination in enumerate(self.columns):
                    if not self.can_move(from_col, start_index, to_col):
                        continue
                    priority = 60 if destination and destination[-1].suit == column[start_index].suit else 0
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
                        "type": "move", "from": from_col,
                        "start": start_index, "to": to_col,
                    }))
        if candidates:
            candidates.sort(key=lambda item: item[0], reverse=True)
            return candidates[0][1]
        if self.can_deal():
            return {"type": "deal"}
        return None


class GameStorage:
    """管理一个手动存档位和一个自动存档位。"""

    def __init__(self, directory: Optional[Path] = None) -> None:
        if directory is None:
            base = os.environ.get("LOCALAPPDATA")
            directory = (
                Path(base) / "SpiderSolitaire"
                if base
                else Path.home() / ".spider_solitaire"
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

    def load_manual(self) -> tuple[SpiderGame, int]:
        return self._load(self.manual_path)

    def load_auto(self) -> tuple[SpiderGame, int]:
        return self._load(self.autosave_path)

    def _load(self, path: Path) -> tuple[SpiderGame, int]:
        payload = self._read(path)
        if payload.get("version") != SAVE_VERSION:
            raise ValueError("不支持的存档文件版本")
        elapsed = payload.get("elapsed_seconds", 0)
        if not isinstance(elapsed, int) or elapsed < 0:
            raise ValueError("存档时间无效")
        return SpiderGame.from_dict(payload.get("game")), elapsed


# ---------------------------------------------------------------------------
# Tkinter 界面
# ---------------------------------------------------------------------------


class SpiderApp:
    BG = "#08271f"
    BG_DARK = "#061d17"
    PANEL = "#0d3429"
    PANEL_ALT = "#123e31"
    TEXT = "#f5f1e7"
    MUTED = "#a9c0b4"
    GOLD = "#e9bd62"
    CARD = "#fffdf7"
    CARD_EDGE = "#dfd9ca"
    RED = "#bc2f3b"
    BLACK = "#20262b"
    CARD_BACK = "#173b72"
    CARD_BACK_EDGE = "#6e91c8"
    HINT = "#f2c85e"
    LEGAL = "#7fd6a4"
    HINT_DEFAULT = "求助：点击顶部“求助”显示推荐走法；F5 保存，F9 读取存档"

    def __init__(
        self,
        root: tk.Tk,
        storage: Optional[GameStorage] = None,
    ) -> None:
        self.root = root
        self.root.title("蜘蛛纸牌 · Spider Solitaire")
        screen_w = max(900, self.root.winfo_screenwidth())
        screen_h = max(680, self.root.winfo_screenheight())
        window_w = min(1360, max(900, screen_w - 40))
        window_h = min(860, max(680, screen_h - 70))
        self.root.geometry(f"{window_w}x{window_h}")
        self.root.minsize(min(1040, window_w), min(680, window_h))
        self.root.configure(bg=self.BG_DARK)

        self.difficulty = 1
        self.game = SpiderGame(suits=self.difficulty)
        self.selection: Optional[tuple[int, int]] = None
        self.hint: Optional[dict] = None
        self.press_info: Optional[dict] = None
        self.drag_dx = 0
        self.drag_dy = 0
        self.dragging = False
        self.hover_target: Optional[int] = None
        self.card_hits: list[tuple[int, int, float, float, float, float]] = []
        self.stock_hit: Optional[tuple[float, float, float, float]] = None
        self.layout: dict = {}
        self.start_time = time.monotonic()
        self.last_seconds = -1
        self.overlay: Optional[tk.Frame] = None
        self.storage = storage or GameStorage()
        self.solver_thread: Optional[threading.Thread] = None
        self.solver_cancel: Optional[threading.Event] = None
        self.solver_queue: queue.Queue = queue.Queue()
        self.solver_active_token: Optional[int] = None
        self.solver_token = 0
        self.solver_poll_after_id: Optional[str] = None
        self.auto_plan: list[dict] = []
        self.auto_total = 0
        self.auto_done = 0
        self.auto_play_after_id: Optional[str] = None
        self.tick_after_id: Optional[str] = None

        self._build_ui()
        self._restore_or_start()
        self.tick_after_id = self.root.after(250, self._tick)
        self.root.bind("<Control-z>", lambda _event: self.undo())
        self.root.bind("<Control-Z>", lambda _event: self.undo())
        self.root.bind("<Key-n>", lambda _event: self._start_new_game())
        self.root.bind("<Key-N>", lambda _event: self._start_new_game())
        self.root.bind("<Key-h>", lambda _event: self.show_hint())
        self.root.bind("<Key-H>", lambda _event: self.show_hint())
        self.root.bind("<Key-d>", lambda _event: self.deal())
        self.root.bind("<Key-D>", lambda _event: self.deal())
        self.root.bind("<F5>", lambda _event: self.save_game())
        self.root.bind("<F9>", lambda _event: self.load_game())
        self.root.bind("<Control-s>", lambda _event: self.save_game())
        self.root.bind("<Control-o>", lambda _event: self.load_game())
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _font(self, size: int, weight: str = "normal") -> tuple:
        return ("Microsoft YaHei UI", size, weight)

    def _build_ui(self) -> None:
        self.header = tk.Frame(self.root, bg=self.BG, height=72)
        self.header.pack(fill="x")
        self.header.pack_propagate(False)

        stats = tk.Frame(self.header, bg=self.BG)
        stats.pack(side="left", padx=(28, 16), pady=10)
        self.stat_vars = {
            "moves": tk.StringVar(value="0"),
            "score": tk.StringVar(value="500"),
            "sets": tk.StringVar(value="0 / 8"),
            "time": tk.StringVar(value="00:00"),
        }
        stat_specs = (("步数", "moves"), ("得分", "score"),
                      ("完成", "sets"), ("时间", "time"))
        for index, (caption, key) in enumerate(stat_specs):
            block = tk.Frame(stats, bg=self.BG)
            block.pack(side="left", padx=(0 if index == 0 else 22, 0))
            tk.Label(block, text=caption, bg=self.BG, fg=self.MUTED,
                     font=self._font(8)).pack(anchor="w")
            tk.Label(block, textvariable=self.stat_vars[key], bg=self.BG,
                     fg=self.TEXT, font=self._font(13, "bold")).pack(anchor="w")

        controls = tk.Frame(self.header, bg=self.BG)
        controls.pack(side="right", padx=(8, 22), pady=14)

        self.difficulty_var = tk.IntVar(value=self.difficulty)
        self.difficulty_menu_button = tk.Menubutton(
            controls,
            text="难度：单花色  ▾",
            bg=self.PANEL,
            fg=self.TEXT,
            activebackground=self.PANEL_ALT,
            activeforeground=self.TEXT,
            bd=0,
            relief="flat",
            highlightthickness=0,
            padx=13,
            pady=8,
            cursor="hand2",
            font=self._font(9, "bold"),
        )
        self.difficulty_menu = tk.Menu(
            self.difficulty_menu_button,
            tearoff=False,
            bg=self.PANEL,
            fg=self.TEXT,
            activebackground=self.GOLD,
            activeforeground="#241a06",
            bd=0,
            font=self._font(10),
        )
        for value, label in ((1, "单花色"), (2, "双花色"), (4, "四花色")):
            self.difficulty_menu.add_radiobutton(
                label=label,
                variable=self.difficulty_var,
                value=value,
                command=lambda v=value: self._change_difficulty(v),
            )
        self.difficulty_menu_button.configure(menu=self.difficulty_menu)
        self.difficulty_menu_button.pack(side="left", padx=(0, 12))

        self._make_button(controls, "新游戏", self._start_new_game, accent=True)
        self._make_button(controls, "撤销", self.undo)
        self._make_button(controls, "求助", self.show_hint)
        self.solve_button = self._make_button(
            controls, "自动求解", self.toggle_solver
        )
        self._make_button(controls, "保存", self.save_game)
        self._make_button(controls, "读取", self.load_game)

        body = tk.Frame(self.root, bg=self.BG_DARK)
        body.pack(fill="both", expand=True)
        hint_bar = tk.Frame(body, bg="#12382d", height=38)
        hint_bar.pack(fill="x")
        hint_bar.pack_propagate(False)
        self.hint_var = tk.StringVar(value=self.HINT_DEFAULT)
        self.hint_label = tk.Label(
            hint_bar, textvariable=self.hint_var, bg="#12382d", fg="#d8e9df",
            font=self._font(10), anchor="w", padx=24,
        )
        self.hint_label.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(body, bg=self.BG_DARK, highlightthickness=0,
                                bd=0, cursor="hand2")
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _event: self.render())
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_motion)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)

        status = tk.Frame(self.root, bg=self.BG_DARK, height=32)
        status.pack(fill="x", side="bottom")
        status.pack_propagate(False)
        self.status_var = tk.StringVar()
        tk.Label(status, textvariable=self.status_var, bg=self.BG_DARK,
                 fg=self.MUTED, font=self._font(9), anchor="w").pack(
                     side="left", padx=24)
        tk.Label(status, text="点击右下角牌背发牌 · Ctrl+Z 撤销 · H 求助 · F5 保存 · F9 读取",
                 bg=self.BG_DARK, fg="#6f8d80", font=self._font(8), anchor="e").pack(
                     side="right", padx=24)

    def _make_button(self, parent: tk.Widget, text: str, command,
                     accent: bool = False) -> tk.Button:
        bg = self.PANEL_ALT if accent else self.PANEL
        button = tk.Button(
            parent, text=text, command=command, bg=bg, fg=self.TEXT,
            activebackground="#174638" if accent else "#174638",
            activeforeground=self.TEXT, bd=0, relief="flat",
            highlightthickness=0, padx=13, pady=8, cursor="hand2",
            font=self._font(9, "bold"),
        )
        button.pack(side="left", padx=(0, 6))
        return button

    # ------------------------------ 绘制 ------------------------------

    def _rounded_rect(self, x1: float, y1: float, x2: float, y2: float,
                      radius: float, *, fill: str, outline: str = "",
                      width: int = 1) -> int:
        radius = max(1, min(radius, (x2 - x1) / 2, (y2 - y1) / 2))
        points = (
            x1 + radius, y1, x2 - radius, y1, x2, y1,
            x2, y1 + radius, x2, y2 - radius, x2, y2,
            x2 - radius, y2, x1 + radius, y2, x1, y2,
            x1, y2 - radius, x1, y1 + radius, x1, y1,
        )
        return self.canvas.create_polygon(
            points, smooth=True, splinesteps=16, fill=fill,
            outline=outline, width=width,
        )

    def _compute_layout(self) -> dict:
        width = max(1, self.canvas.winfo_width())
        height = max(1, self.canvas.winfo_height())
        margin_x = max(22, width * 0.022)
        gap = max(8, width * 0.0075)
        card_w = (width - 2 * margin_x - gap * 9) / 10
        card_w = min(card_w, 122)
        gap = (width - 2 * margin_x - card_w * 10) / 9
        card_h = card_w * 1.43
        footer_top = height - 108
        return {
            "width": width, "height": height, "margin_x": margin_x,
            "gap": gap, "card_w": card_w, "card_h": card_h,
            "top": 26, "bottom": footer_top - 8, "footer_top": footer_top,
            "x_positions": [margin_x + i * (card_w + gap) for i in range(10)],
        }

    def render(self) -> None:
        if not hasattr(self, "canvas"):
            return
        self.canvas.delete("all")
        self._draw_background()
        self.layout = self._compute_layout()
        self.card_hits = []
        self.stock_hit = None
        layout = self.layout
        x_positions = layout["x_positions"]
        card_w = layout["card_w"]
        card_h = layout["card_h"]
        top = layout["top"]

        for col_index, x in enumerate(x_positions):
            outline, fill, width = "#4d7564", "#0b3127", 1
            if self.hover_target == col_index:
                outline, fill, width = self.LEGAL, "#123d2e", 2
            if self.hint and self.hint.get("type") == "move" and self.hint.get("to") == col_index:
                outline, fill, width = self.HINT, "#3b3420", 3
            slot = self._rounded_rect(x, top, x + card_w, top + card_h, 10,
                                      fill=fill, outline=outline, width=width)
            if not self.game.columns[col_index]:
                self.canvas.itemconfigure(slot, dash=(3, 5))

        for col_index, column in enumerate(self.game.columns):
            self._draw_column(col_index, column, x_positions[col_index])

        self._draw_hint_marker()
        if self.selection:
            self._draw_selected_overlay()
        self._draw_foundation_area()
        self._draw_stock_area()

    def _draw_background(self) -> None:
        width = max(1, self.canvas.winfo_width())
        height = max(1, self.canvas.winfo_height())
        bands = 14
        start, end = (12, 55, 43), (5, 25, 20)
        for index in range(bands):
            ratio = index / (bands - 1)
            color = "#%02x%02x%02x" % tuple(
                round(start[channel] * (1 - ratio) + end[channel] * ratio)
                for channel in range(3)
            )
            y1 = height * index / bands
            y2 = height * (index + 1) / bands + 1
            self.canvas.create_rectangle(0, y1, width, y2, fill=color, outline="")
        self.canvas.create_line(0, 0, width, 0, fill="#1b4d3d")
        self.canvas.create_rectangle(0, 0, 18, height, fill="#061f19", outline="")
        self.canvas.create_rectangle(width - 18, 0, width, height, fill="#061f19", outline="")

    def _column_offsets(self, column: list[Card]) -> list[float]:
        card_h = self.layout["card_h"]
        available = max(card_h, self.layout["bottom"] - self.layout["top"])
        down_step = max(7.0, card_h * 0.065)
        up_step = max(17.0, card_h * 0.205)
        steps = [down_step if not card.face_up else up_step for card in column[:-1]]
        natural = sum(steps) + card_h
        if natural > available and steps:
            # 底部固定留给已完成牌组和发牌堆，长列必须压缩到该区域上方。
            scale = max(0.08, (available - card_h) / sum(steps))
            steps = [step * scale for step in steps]
        offsets = [0.0]
        for step in steps:
            offsets.append(offsets[-1] + step)
        return offsets

    def _draw_column(self, col_index: int, column: list[Card], x: float) -> None:
        layout = self.layout
        card_w, card_h = layout["card_w"], layout["card_h"]
        top = layout["top"]
        offsets = self._column_offsets(column)
        hint = self.hint if self.hint and self.hint.get("type") == "move" else None
        for card_index, card in enumerate(column):
            y = top + offsets[card_index]
            selected = bool(self.selection and self.selection[0] == col_index
                            and card_index >= self.selection[1])
            if selected and self.dragging:
                continue
            outline, outline_width = self.CARD_EDGE, 1
            if hint:
                is_hint_source = (
                    hint.get("from") == col_index
                    and card_index >= hint.get("start", 0)
                )
                is_hint_target = (
                    hint.get("to") == col_index
                    and card_index == len(column) - 1
                )
                if is_hint_source or is_hint_target:
                    outline, outline_width = self.HINT, 4
            if selected:
                outline, outline_width = self.GOLD, 3
            self._draw_card(x, y, card, outline=outline, outline_width=outline_width)
            self.card_hits.append((col_index, card_index, x, y, card_w, card_h))

    def _draw_card(self, x: float, y: float, card: Card, *,
                   outline: str = CARD_EDGE, outline_width: int = 1,
                   shadow: bool = True) -> None:
        card_w, card_h = self.layout["card_w"], self.layout["card_h"]
        radius = max(6, card_w * 0.085)
        if shadow:
            self._rounded_rect(x + 2.4, y + 3.2, x + card_w + 2.4,
                               y + card_h + 3.2, radius, fill="#031711")
        if not card.face_up:
            self._draw_card_back(x, y, radius)
            return

        self._rounded_rect(x, y, x + card_w, y + card_h, radius,
                           fill=self.CARD, outline=outline, width=outline_width)
        color = self.RED if card.color == "red" else self.BLACK
        rank, suit = RANK_TEXT[card.rank], SUITS[card.suit]
        pad = max(8, card_w * 0.085)
        rank_font = max(11, int(card_w * 0.155))
        suit_font = max(10, int(card_w * 0.135))
        center_font = max(25, int(card_w * 0.39))
        self.canvas.create_text(x + pad, y + pad, text=rank, anchor="nw",
                                fill=color, font=("Segoe UI", rank_font, "bold"))
        self.canvas.create_text(x + card_w - pad, y + pad - 1, text=suit,
                                anchor="ne", fill=color,
                                font=("Segoe UI Symbol", suit_font))
        self.canvas.create_text(x + card_w / 2, y + card_h * 0.58, text=suit,
                                fill=color, font=("Segoe UI Symbol", center_font))
        self.canvas.create_text(x + card_w - pad, y + card_h - pad, text=rank,
                                anchor="se", fill=color,
                                font=("Segoe UI", max(8, rank_font - 3), "bold"))

    def _draw_card_back(self, x: float, y: float, radius: float) -> None:
        card_w, card_h = self.layout["card_w"], self.layout["card_h"]
        self._rounded_rect(x, y, x + card_w, y + card_h, radius,
                           fill=self.CARD_BACK, outline=self.CARD_BACK_EDGE)
        inset = max(5, card_w * 0.08)
        self._rounded_rect(x + inset, y + inset, x + card_w - inset,
                           y + card_h - inset, max(3, radius * 0.65),
                           fill="#0f2e5c", outline="#87a6d4")
        left, right = x + inset + 4, x + card_w - inset - 4
        top, bottom = y + inset + 5, y + card_h - inset - 5
        color = "#2c548b"
        spacing = max(8, card_w * 0.14)
        for shift in range(-12, 13):
            x1, y1 = left + shift * spacing, top
            x2, y2 = x1 + (bottom - top), bottom
            if x1 < left:
                y1 += left - x1
                x1 = left
            if x2 > right:
                y2 -= x2 - right
                x2 = right
            if y1 < bottom and y2 > top:
                self.canvas.create_line(x1, y1, x2, y2, fill=color, width=1)
            x3, y3 = left + shift * spacing, bottom
            x4, y4 = x3 + (bottom - top), top
            if x3 < left:
                y3 -= left - x3
                x3 = left
            if x4 > right:
                y4 += x4 - right
                x4 = right
            if y3 > top and y4 < bottom:
                self.canvas.create_line(x3, y3, x4, y4, fill=color, width=1)
        cx, cy = x + card_w / 2, y + card_h / 2
        rhombus = max(7, card_w * 0.09)
        self.canvas.create_polygon(cx, cy - rhombus, cx + rhombus, cy,
                                   cx, cy + rhombus, cx - rhombus, cy,
                                   fill="#d5b35b", outline="#f1d28a")

    def _draw_selected_overlay(self) -> None:
        if not self.selection:
            return
        col_index, start = self.selection
        column = self.game.columns[col_index]
        layout = self.layout
        x = layout["x_positions"][col_index] + (self.drag_dx if self.dragging else 0)
        y_base = layout["top"] + (self.drag_dy if self.dragging else 0)
        offsets = self._column_offsets(column)
        for card_index in range(start, len(column)):
            y = y_base + offsets[card_index]
            self._draw_card(x, y, column[card_index], outline=self.GOLD,
                            outline_width=3, shadow=True)
            self.card_hits.append((col_index, card_index, x, y,
                                   layout["card_w"], layout["card_h"]))
        if self.dragging:
            self.canvas.create_text(
                x + layout["card_w"] / 2, y_base - 9, text="松开放置",
                fill=self.GOLD, font=self._font(8, "bold"),
            )

    def _draw_hint_marker(self) -> None:
        """给求助的目标列加“放这里”标记，与移动牌组的金色描边呼应。"""
        if not self.hint or self.hint.get("type") != "move":
            return
        target = self.hint.get("to")
        if target is None or not 0 <= target < len(self.game.columns):
            return
        layout = self.layout
        column = self.game.columns[target]
        center_x = layout["x_positions"][target] + layout["card_w"] / 2
        if column:
            offsets = self._column_offsets(column)
            marker_y = max(12, layout["top"] + offsets[-1] - 10)
        else:
            marker_y = layout["top"] + layout["card_h"] * 0.46
        self._rounded_rect(
            center_x - 28, marker_y - 11, center_x + 28, marker_y + 11, 10,
            fill=self.HINT, outline="#fff0bc", width=1,
        )
        self.canvas.create_text(
            center_x, marker_y, text="放这里", fill="#2b2108",
            font=self._font(8, "bold"),
        )

    def _draw_foundation_area(self) -> None:
        """左下角：每组 K-A 用一张 A 牌表示，组数就是 A 牌张数。"""
        layout = self.layout
        left = max(24, layout["margin_x"])
        y = layout["footer_top"] + 25
        card_w, card_h = 50, 68
        completed = min(self.game.completed, self.game.COMPLETE_COUNT)
        self.canvas.create_text(
            left, layout["footer_top"] + 8,
            text=f"已完成牌组  {completed} / {self.game.COMPLETE_COUNT}",
            anchor="w", fill="#8eaa9c", font=self._font(8, "bold"),
        )
        if completed == 0:
            self._rounded_rect(
                left, y, left + card_w, y + card_h, 7,
                fill="#0a2a22", outline="#315548", width=1,
            )
            self.canvas.create_text(
                left + card_w / 2, y + card_h / 2, text="A",
                fill="#41665a", font=("Segoe UI", 18, "bold"),
            )
            return

        for index in range(completed):
            suit = self.game.foundations[index] if index < len(self.game.foundations) else 0
            x = left + index * 43
            color = self.RED if suit in RED_SUITS else self.BLACK
            self._rounded_rect(
                x + 1.8, y + 2.4, x + card_w + 1.8, y + card_h + 2.4,
                7, fill="#031711",
            )
            self._rounded_rect(
                x, y, x + card_w, y + card_h, 7,
                fill=self.CARD, outline=self.GOLD, width=2,
            )
            self.canvas.create_text(
                x + 9, y + 8, text="A", anchor="nw",
                fill=color, font=("Segoe UI", 13, "bold"),
            )
            self.canvas.create_text(
                x + card_w / 2, y + card_h * 0.60, text=SUITS[suit],
                fill=color, font=("Segoe UI Symbol", 22),
            )

    def _draw_mini_card_back(self, x: float, y: float, width: float, height: float) -> None:
        self._rounded_rect(
            x + 1.5, y + 2.2, x + width + 1.5, y + height + 2.2,
            6, fill="#031711",
        )
        self._rounded_rect(
            x, y, x + width, y + height, 6,
            fill=self.CARD_BACK, outline=self.CARD_BACK_EDGE, width=1,
        )
        self._rounded_rect(
            x + 4, y + 4, x + width - 4, y + height - 4, 4,
            fill="#102f60", outline="#5c80b8", width=1,
        )
        cx, cy = x + width / 2, y + height / 2
        diamond = min(width, height) * 0.16
        self.canvas.create_polygon(
            cx, cy - diamond, cx + diamond, cy,
            cx, cy + diamond, cx - diamond, cy,
            fill="#d9b85e", outline="#f3d892",
        )

    def _draw_stock_area(self) -> None:
        """右下角发牌堆：一张牌背代表还能发一轮牌。"""
        layout = self.layout
        count = self.game.deals_left
        width, height = layout["width"], layout["height"]
        footer_top = layout["footer_top"]
        card_w, card_h, step = 48, 66, 31
        total = max(card_w, (max(count, 1) - 1) * step + card_w)
        start = width - max(24, layout["margin_x"]) - total
        y = footer_top + 27
        self.stock_hit = (
            start - 12, footer_top, total + 24, height - footer_top - 2
        )
        highlighted = bool(self.hint and self.hint.get("type") == "deal")
        if highlighted:
            self._rounded_rect(
                start - 8, y - 8, start + total + 8, y + card_h + 8, 11,
                fill="#3b3420", outline=self.HINT, width=3,
            )
        label = f"点击发牌 · 还剩 {count} 次" if count else "发牌已用完"
        self.canvas.create_text(
            width - max(24, layout["margin_x"]), footer_top + 9,
            text=label, anchor="e",
            fill=self.HINT if highlighted else "#9ab2a6",
            font=self._font(8, "bold"),
        )
        if count == 0:
            empty = self._rounded_rect(
                start, y, start + card_w, y + card_h, 6,
                fill="#0a2a22", outline="#315548", width=1,
            )
            self.canvas.itemconfigure(empty, dash=(3, 4))
            self.canvas.create_text(
                start + card_w / 2, y + card_h / 2, text="空",
                fill="#41665a", font=self._font(9, "bold"),
            )
            return
        for index in range(count):
            self._draw_mini_card_back(
                start + index * step, y, card_w, card_h
            )

    # ---------------------------- 交互逻辑 ----------------------------

    def _column_at(self, x: float) -> Optional[int]:
        if not self.layout:
            return None
        positions = self.layout["x_positions"]
        card_w = self.layout["card_w"]
        for index, left in enumerate(positions):
            if left <= x <= left + card_w:
                return index
        centers = [left + card_w / 2 for left in positions]
        nearest = min(range(len(centers)), key=lambda i: abs(centers[i] - x))
        return nearest if abs(centers[nearest] - x) <= card_w * 1.05 else None

    def _card_at(self, x: float, y: float) -> Optional[tuple[int, int]]:
        for col_index, card_index, left, top, width, height in reversed(self.card_hits):
            if left <= x <= left + width and top <= y <= top + height:
                return col_index, card_index
        return None

    def _clear_interaction(self) -> None:
        if hasattr(self, "canvas"):
            try:
                if self.canvas.grab_current() is self.canvas:
                    self.canvas.grab_release()
            except tk.TclError:
                pass
            self.canvas.configure(cursor="hand2")
        self.selection = None
        self.hint = None
        self.press_info = None
        self.dragging = False
        self.drag_dx = 0
        self.drag_dy = 0
        self.hover_target = None
        if hasattr(self, "hint_var"):
            self.hint_var.set(self.HINT_DEFAULT)

    def _on_press(self, event: tk.Event) -> None:
        if self.solver_active_token is not None or self.auto_plan:
            self.status_var.set("自动求解进行中，请先点击“停止”")
            return
        if self.game.won:
            return
        self.canvas.focus_set()
        if self.stock_hit:
            left, top, width, height = self.stock_hit
            if left <= event.x <= left + width and top <= event.y <= top + height:
                self.deal()
                return
        col_at = self._column_at(event.x)
        card_at = self._card_at(event.x, event.y)

        # 第一次点击选中牌组后，再点击另一列即尝试移动。
        if self.selection and col_at is not None and col_at != self.selection[0]:
            if self.game.move(self.selection[0], self.selection[1], col_at):
                self._clear_interaction()
                self._after_action("移动完成")
                return

        if card_at is None:
            if self.selection and col_at == self.selection[0]:
                self.selection = None
                self.status_var.set("已取消选择")
                self.render()
            return

        col_index, card_index = card_at
        if not self.game.movable_tail(col_index, card_index):
            self.selection = None
            self.hint = None
            self.status_var.set("只能移动同花色的连续降序牌组")
            self.render()
            return

        already_selected = self.selection == (col_index, card_index)
        if not already_selected:
            self.selection = (col_index, card_index)
        self.hint = None
        self.press_info = {
            "x": event.x,
            "y": event.y,
            "selection": self.selection,
            # 已选中的牌只有在“没有拖动”的松手时才取消选择。
            # 这样第一下单击选中后，第二下仍可按住同一张牌继续拖动。
            "toggle_on_release": already_selected,
        }
        self.dragging = False
        self.drag_dx = self.drag_dy = 0
        self.status_var.set(
            f"已选中第 {col_index + 1} 列牌组，继续按住可拖动，或点击目标列"
        )
        self.render()

    def _ghost_column(self) -> Optional[int]:
        if not self.layout or not self.selection or not self.press_info:
            return None
        # 落点以鼠标指针所在列为准。不能使用被拖牌组的中心，否则用户从牌的
        # 左右边缘抓牌时，牌组中心会与指针错开，导致目标列判断偏移。
        pointer_x = self.press_info["x"] + self.drag_dx
        return self._column_at(pointer_x)

    def _on_motion(self, event: tk.Event) -> None:
        if not self.press_info or not self.selection:
            return
        dx = event.x - self.press_info["x"]
        dy = event.y - self.press_info["y"]
        if not self.dragging and math.hypot(dx, dy) > 4:
            self.dragging = True
            try:
                self.canvas.grab_set()
                self.canvas.configure(cursor="fleur")
            except tk.TclError:
                pass
        if not self.dragging:
            return
        self.drag_dx, self.drag_dy = dx, dy
        ghost_col = self._ghost_column()
        if ghost_col == self.selection[0]:
            ghost_col = None
        self.hover_target = (
            ghost_col if ghost_col is not None and self.game.can_move(
                self.selection[0], self.selection[1], ghost_col
            ) else None
        )
        self.render()

    def _on_release(self, event: tk.Event) -> None:
        if not self.press_info:
            return
        press_info = self.press_info
        did_drag = self.dragging or math.hypot(
            event.x - press_info["x"], event.y - press_info["y"]
        ) > 4
        # 松手位置才是最终落点；即使快速甩动时最后一个 Motion 事件没落在
        # 目标列上，也能按 Release 坐标正确完成移动。
        target = self._column_at(event.x)
        self.press_info = None
        self.dragging = False
        self.drag_dx = self.drag_dy = 0
        self.hover_target = None
        try:
            if self.canvas.grab_current() is self.canvas:
                self.canvas.grab_release()
            self.canvas.configure(cursor="hand2")
        except tk.TclError:
            pass

        if not did_drag and press_info.get("toggle_on_release"):
            self._clear_interaction()
            self.status_var.set("已取消选择")
            self.render()
            return

        if (
            did_drag
            and self.selection
            and target is not None
            and target != self.selection[0]
        ):
            if self.game.move(self.selection[0], self.selection[1], target):
                self._clear_interaction()
                self._after_action("移动完成")
                return
        elif did_drag and self.selection:
            self.status_var.set("这里不能放置这组牌")
        self.render()

    def _after_action(self, message: str) -> None:
        self._update_stats()
        self.render()
        if self.game.won:
            self._show_win_overlay()
            self.status_var.set("恭喜通关！")
        else:
            self.status_var.set(message)
        self._auto_save()

    # ---------------------------- 菜单动作 ----------------------------

    def _change_difficulty(self, value: int) -> None:
        if self.difficulty != value:
            self._cancel_active_solver()
            self.difficulty = value
            self._start_new_game()

    def _start_new_game(self, show_message: bool = True) -> None:
        self._cancel_active_solver()
        if self.overlay:
            self.overlay.destroy()
            self.overlay = None
        self.game = SpiderGame(suits=self.difficulty)
        self._clear_interaction()
        self.start_time = time.monotonic()
        self.last_seconds = -1
        self._update_difficulty_buttons()
        self._update_stats()
        self.render()
        if show_message:
            names = {1: "单花色", 2: "双花色", 4: "四花色"}
            self.status_var.set(f"新游戏开始：{names[self.difficulty]}。祝你顺利！")
        self._auto_save()

    def _update_difficulty_buttons(self) -> None:
        names = {1: "单花色", 2: "双花色", 4: "四花色"}
        self.difficulty_var.set(self.difficulty)
        self.difficulty_menu_button.configure(
            text=f"难度：{names.get(self.difficulty, '单花色')}  ▾"
        )

    def undo(self) -> None:
        self._cancel_active_solver()
        if self.overlay:
            self.overlay.destroy()
            self.overlay = None
        if not self.game.undo():
            self.status_var.set("没有可以撤销的操作")
            return
        self._clear_interaction()
        self._update_stats()
        self.render()
        self.status_var.set("已撤销上一步")
        self._auto_save()

    def show_hint(self) -> None:
        self._cancel_active_solver()
        if self.game.won:
            return
        self._clear_interaction()
        recommendations = rank_recommendations(self.game)
        if not recommendations:
            self.status_var.set("暂时没有可用移动；请检查发牌或重新开始")
            self._set_hint_bar("求助：当前没有合法移动，也没有可发的牌。", highlighted=True)
            self.render()
            return

        hint = recommendations[0]
        self.hint = hint
        recommendation = self._recommendation_text(hint)
        self._set_hint_bar(recommendation, highlighted=True)
        self.status_var.set("已显示求助建议；按 H 也可以再次求助")
        self.render()

    def _recommendation_text(self, hint: dict) -> str:
        if hint["type"] == "deal":
            return f"求助建议：{hint['reason']}（发牌后还会加入十张明牌）。"
        from_col, start, to_col = hint["from"], hint["start"], hint["to"]
        source = self.game.columns[from_col]
        moving = source[start]
        card_name = f"{RANK_TEXT[moving.rank]}{SUITS[moving.suit]}"
        group = (
            card_name
            if start == len(source) - 1
            else f"从 {card_name} 开始的同花色牌组"
        )
        destination = self.game.columns[to_col]
        if destination:
            top = destination[-1]
            place = f"第 {to_col + 1} 列的 {RANK_TEXT[top.rank]}{SUITS[top.suit]} 上"
        else:
            place = f"第 {to_col + 1} 列的空位"
        return (
            f"求助建议：把第 {from_col + 1} 列的{group}移到{place}。"
            f"{hint['reason']}。"
        )

    def deal(self) -> None:
        self._cancel_active_solver()
        if self.game.won:
            return
        if not self.game.stock:
            self.status_var.set("牌堆已空，没有牌可以发了")
            return
        if any(not column for column in self.game.columns):
            self.status_var.set("有空列时不能发牌，请先把空列填上")
            return
        self.game.deal()
        self._clear_interaction()
        self._after_action("发牌完成")

    # ---------------------------- 自动求解 ----------------------------

    def _set_hint_bar(self, text: str, *, highlighted: bool = False) -> None:
        self.hint_var.set(text)
        self.hint_label.configure(
            bg="#4a3d1c" if highlighted else "#12382d",
            fg="#ffe4a0" if highlighted else "#d8e9df",
        )

    def _cancel_active_solver(self) -> None:
        if self.solver_cancel is not None:
            self.solver_cancel.set()
        if self.auto_play_after_id is not None:
            try:
                self.root.after_cancel(self.auto_play_after_id)
            except tk.TclError:
                pass
            self.auto_play_after_id = None
        if self.solver_poll_after_id is not None:
            try:
                self.root.after_cancel(self.solver_poll_after_id)
            except tk.TclError:
                pass
            self.solver_poll_after_id = None
        self.solver_token += 1
        self.solver_active_token = None
        self.solver_cancel = None
        self.solver_thread = None
        self.auto_plan.clear()
        self.auto_total = 0
        self.auto_done = 0
        self.solve_button.configure(text="自动求解")

    def toggle_solver(self) -> None:
        if self.solver_active_token is not None or self.auto_plan:
            self._cancel_active_solver()
            self.status_var.set("已停止自动求解")
            if not self.game.won:
                self._set_hint_bar("自动求解已停止，当前进度已经自动保存。")
            return
        if self.game.won:
            self.status_var.set("这局已经通关，可以点击“新游戏”再开一局")
            return
        self._start_solver()

    def _start_solver(self) -> None:
        self._clear_interaction()
        self.solver_token += 1
        token = self.solver_token
        cancel = threading.Event()
        self.solver_cancel = cancel
        self.solver_active_token = token
        solver = SpiderSolver(
            copy.deepcopy(self.game),
            time_limit=18.0,
            max_nodes=800_000,
            max_depth=450,
            beam_width=90,
        )

        def worker() -> None:
            def report(depth: int, nodes: int, limit: int) -> None:
                self.solver_queue.put(("progress", token, depth, nodes, limit))

            try:
                result = solver.solve(cancel, report)
            except Exception as error:  # 后台线程不能把异常直接抛给 Tk。
                self.solver_queue.put(("error", token, str(error)))
            else:
                self.solver_queue.put(("done", token, result))

        self.solver_thread = threading.Thread(target=worker, daemon=True)
        self.solver_thread.start()
        self.solve_button.configure(text="停止")
        self.status_var.set("正在后台自动求解，可以继续查看界面或随时停止…")
        self._set_hint_bar(
            "自动求解正在搜索：单花色成功率较高，双／四花色不保证找到完整解。",
            highlighted=True,
        )
        self.solver_poll_after_id = self.root.after(80, self._poll_solver)

    def _poll_solver(self) -> None:
        self.solver_poll_after_id = None
        try:
            while True:
                message = self.solver_queue.get_nowait()
                kind, token = message[0], message[1]
                if token != self.solver_active_token:
                    continue
                if kind == "progress":
                    _kind, _token, depth, nodes, limit = message
                    self.status_var.set(
                        f"自动求解中：搜索第 {depth} 步，已检查 {nodes:,} 个动作"
                    )
                    self._set_hint_bar(
                        f"自动求解中：深度 {depth} · 已检查 {nodes:,} / {limit:,} 个动作",
                        highlighted=True,
                    )
                    continue
                self.solver_thread = None
                self.solver_cancel = None
                if kind == "error":
                    self.solver_active_token = None
                    self.solve_button.configure(text="自动求解")
                    self.status_var.set(f"自动求解出错：{message[2]}")
                    self._set_hint_bar("自动求解出错，牌局没有被改动；可以继续手动游戏。")
                    return
                result = message[2]
                if result.solved and result.actions:
                    self.status_var.set(
                        f"已找到 {len(result.actions)} 步通关路线，正在自动执行…"
                    )
                    self._begin_auto_play(list(result.actions))
                    return
                if result.solved:
                    self.solver_active_token = None
                    self.solve_button.configure(text="自动求解")
                    self.status_var.set("这局已经通关")
                    return
                self.solver_active_token = None
                self.solve_button.configure(text="自动求解")
                elapsed = f"{result.elapsed:.1f} 秒"
                self.status_var.set(f"{result.message}（{elapsed}）；牌局没有被改动")
                self._set_hint_bar(
                    f"{result.message}。牌局保持原样，可继续手动游戏或再次尝试。",
                    highlighted=True,
                )
                return
        except queue.Empty:
            pass
        if self.solver_active_token is not None and self.root.winfo_exists():
            self.solver_poll_after_id = self.root.after(80, self._poll_solver)

    def _begin_auto_play(self, actions: list[dict]) -> None:
        self.auto_plan = actions
        self.auto_total = len(actions)
        self.auto_done = 0
        self.solver_active_token = None
        self.solve_button.configure(text="停止")
        self._set_hint_bar(
            f"已找到 {self.auto_total} 步通关路线，正在自动执行…",
            highlighted=True,
        )
        self.auto_play_after_id = self.root.after(160, self._play_next_action)

    def _play_next_action(self) -> None:
        self.auto_play_after_id = None
        if not self.auto_plan:
            return
        action = self.auto_plan.pop(0)
        if action["type"] == "deal":
            applied = self.game.deal()
        else:
            applied = self.game.move(
                action["from"], action["start"], action["to"]
            )
        if not applied:
            self.auto_plan.clear()
            self.solve_button.configure(text="自动求解")
            self.status_var.set("自动演示中止：计划步骤与当前牌局不一致")
            self._after_action("自动演示已中止")
            return

        self.auto_done += 1
        self._clear_interaction()
        self._set_hint_bar(
            f"自动求解：{describe_action(action)}　"
            f"进度 {self.auto_done} / {self.auto_total}",
            highlighted=True,
        )
        self._after_action(
            f"自动求解执行中：{self.auto_done} / {self.auto_total}"
        )
        if self.game.won:
            self.auto_plan.clear()
            self.solve_button.configure(text="自动求解")
            self.status_var.set(
                f"自动求解完成：共执行 {self.auto_done} 步，恭喜通关！"
            )
            self._set_hint_bar(
                f"自动求解完成：找到并执行了 {self.auto_done} 步通关路线。",
                highlighted=True,
            )
            return
        if self.auto_plan:
            self.auto_play_after_id = self.root.after(120, self._play_next_action)
        else:
            self.solve_button.configure(text="自动求解")
            self.status_var.set("自动演示结束，但游戏尚未通关")

    # ---------------------------- 存档 ----------------------------

    def _elapsed_seconds(self) -> int:
        return max(0, int(time.monotonic() - self.start_time))

    def _auto_save(self) -> None:
        try:
            self.storage.save_auto(self.game, self._elapsed_seconds())
        except (OSError, ValueError, TypeError) as error:
            self.status_var.set(f"自动保存失败：{error}")

    def _restore_or_start(self) -> None:
        try:
            game, elapsed = self.storage.load_auto()
        except FileNotFoundError:
            self._start_new_game(show_message=False)
            self.status_var.set("欢迎开始新游戏；进度会在每一步后自动保存")
            return
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as error:
            self._start_new_game(show_message=False)
            self.status_var.set(f"上次的自动存档无法读取，已开始新游戏：{error}")
            return
        self._adopt_game(game, elapsed)
        self.status_var.set("已自动恢复上次未完成的对局")
        self._set_hint_bar(
            "已恢复上次进度；可以继续游戏，也可以按“新游戏”重新开始。",
            highlighted=True,
        )

    def _adopt_game(self, game: SpiderGame, elapsed_seconds: int) -> None:
        if self.overlay:
            self.overlay.destroy()
            self.overlay = None
        self.game = game
        self.difficulty = game.suits
        self._clear_interaction()
        self.start_time = time.monotonic() - max(0, elapsed_seconds)
        self.last_seconds = -1
        self._update_difficulty_buttons()
        self._update_stats()
        self.render()
        if self.game.won:
            self._show_win_overlay()

    def save_game(self) -> None:
        self._cancel_active_solver()
        try:
            path = self.storage.save_manual(self.game, self._elapsed_seconds())
        except (OSError, ValueError, TypeError) as error:
            self.status_var.set(f"保存失败：{error}")
            self._set_hint_bar(f"保存失败：{error}", highlighted=True)
            return
        self.status_var.set(f"已保存到手动存档：{path}")
        self._set_hint_bar(
            "手动存档已保存（F5）。自动存档仍会在每一步后更新。",
            highlighted=True,
        )

    def load_game(self) -> None:
        self._cancel_active_solver()
        try:
            game, elapsed = self.storage.load_manual()
        except FileNotFoundError:
            self.status_var.set("还没有手动存档，请先按 F5 或点击“保存”")
            self._set_hint_bar(
                "还没有手动存档。点击“保存”后，这里就会保存一个可随时读取的存档位。",
                highlighted=True,
            )
            return
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as error:
            self.status_var.set(f"读取失败：{error}")
            self._set_hint_bar(f"手动存档无法读取：{error}", highlighted=True)
            return
        self._adopt_game(game, elapsed)
        self.status_var.set("已读取手动存档")
        self._set_hint_bar(
            "已恢复到上次手动保存的位置，计时也从保存时继续。",
            highlighted=True,
        )
        self._auto_save()

    def _on_close(self) -> None:
        self._cancel_active_solver()
        if self.tick_after_id is not None:
            try:
                self.root.after_cancel(self.tick_after_id)
            except tk.TclError:
                pass
            self.tick_after_id = None
        self._auto_save()
        self.root.destroy()

    def _update_stats(self) -> None:
        self.stat_vars["moves"].set(str(self.game.moves))
        self.stat_vars["score"].set(str(self.game.score))
        self.stat_vars["sets"].set(f"{self.game.completed} / {self.game.COMPLETE_COUNT}")

    def _tick(self) -> None:
        self.tick_after_id = None
        elapsed = max(0, int(time.monotonic() - self.start_time))
        if elapsed != self.last_seconds:
            minutes, seconds = divmod(elapsed, 60)
            self.stat_vars["time"].set(f"{minutes:02d}:{seconds:02d}")
            self.last_seconds = elapsed
        if self.root.winfo_exists():
            self.tick_after_id = self.root.after(250, self._tick)

    def _show_win_overlay(self) -> None:
        if self.overlay:
            return
        self.overlay = tk.Frame(
            self.canvas, bg="#f6f1e4", highlightbackground=self.GOLD,
            highlightthickness=4, padx=42, pady=30,
        )
        self.overlay.place(relx=0.5, rely=0.5, anchor="center")
        tk.Label(self.overlay, text="恭喜通关！", bg="#f6f1e4",
                 fg="#2a2419", font=self._font(25, "bold")).pack(pady=(2, 5))
        tk.Label(
            self.overlay,
            text=(f"步数 {self.game.moves}　得分 {self.game.score}"
                  f"　用时 {self.stat_vars['time'].get()}"),
            bg="#f6f1e4", fg="#6e6250", font=self._font(10),
        ).pack(pady=(0, 18))
        tk.Button(
            self.overlay, text="再来一局", command=self._start_new_game,
            bg=self.GOLD, fg="#261b07", activebackground="#f1ca7c",
            activeforeground="#261b07", bd=0, relief="flat",
            highlightthickness=0, padx=24, pady=9, cursor="hand2",
            font=self._font(10, "bold"),
        ).pack()


def main() -> None:
    root = tk.Tk()
    try:
        root.tk.call("tk", "scaling", 1.15)
    except tk.TclError:
        pass
    SpiderApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
