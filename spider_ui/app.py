"""Cross-platform Kivy application for Spider Solitaire."""

from __future__ import annotations

import copy
from pathlib import Path
import queue
import threading
import time

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Keyboard, Window
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp, sp
from kivy.properties import ListProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.relativelayout import RelativeLayout
from kivy.utils import platform

from spider_core import GameStorage, SpiderGame
from spider_core.game import RANK_TEXT, SUITS
from spider_solver import SpiderSolver, describe_action, rank_recommendations

from . import theme
from .board import TableBoard
from .widgets import RoundedButton, StyledSpinner


DIFFICULTY_BY_LABEL = {
    "难度：单花色": 1,
    "难度：双花色": 2,
    "难度：四花色": 4,
}
LABEL_BY_DIFFICULTY = {value: key for key, value in DIFFICULTY_BY_LABEL.items()}
NAME_BY_DIFFICULTY = {1: "单花色", 2: "双花色", 4: "四花色"}


class BarLabel(Label):
    background_color = ListProperty(list(theme.rgba("#12382d")))

    def __init__(self, *, background_color=None, **kwargs):
        theme.register_fonts()
        if background_color is not None:
            self.background_color = list(background_color)
        kwargs.setdefault("font_name", theme.FONT_NAME)
        kwargs.setdefault("color", theme.MUTED)
        kwargs.setdefault("halign", "left")
        kwargs.setdefault("valign", "middle")
        kwargs.setdefault("padding", (dp(18), 0, dp(18), 0))
        kwargs.setdefault("font_size", sp(13))
        super().__init__(**kwargs)
        with self.canvas.before:
            self._background = Color(*self.background_color)
            self._rectangle = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._place_background, size=self._place_background)
        self.bind(size=lambda *_: setattr(
            self, "text_size", (max(1, self.width - dp(36)), self.height)
        ))
        self._place_background()

    def _place_background(self, *_args) -> None:
        self._rectangle.pos = self.pos
        self._rectangle.size = self.size
        self.text_size = (max(1, self.width - dp(36)), self.height)

    def set_background(self, color) -> None:
        self._background.rgba = color


class Toolbar(RelativeLayout):
    WIDE_BREAKPOINT = dp(720)

    def __init__(self, callbacks: dict, on_difficulty, *, touch_mode: bool = False, **kwargs):
        theme.register_fonts()
        kwargs.setdefault("size_hint", (None, None))
        super().__init__(**kwargs)
        self.touch_mode = bool(touch_mode)
        with self.canvas.before:
            Color(*theme.BG)
            self._background = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._update_background, size=self._update_background)

        self.stats_box = RelativeLayout(size_hint=(None, None))
        self.add_widget(self.stats_box)
        self.stat_values: dict[str, Label] = {}
        specs = (
            ("moves", "步数"),
            ("score", "得分"),
            ("sets", "完成"),
            ("time", "时间"),
        )
        for index, (key, caption) in enumerate(specs):
            x = index * dp(54)
            caption_label = Label(
                text=caption, font_name=theme.FONT_NAME, font_size=sp(8.5),
                color=theme.MUTED, halign="left", valign="middle",
                text_size=(dp(52), dp(18)), pos=(x, dp(25)),
                size=(dp(52), dp(18)), size_hint=(None, None),
            )
            value_label = Label(
                text="0", font_name=theme.FONT_NAME, font_size=sp(14.5),
                color=theme.TEXT, halign="left", valign="middle",
                text_size=(dp(52), dp(25)), pos=(x, dp(1)),
                size=(dp(52), dp(25)), size_hint=(None, None),
            )
            self.stats_box.add_widget(caption_label)
            self.stats_box.add_widget(value_label)
            self.stat_values[key] = value_label

        self.difficulty = StyledSpinner(
            text="难度：单花色",
            values=tuple(DIFFICULTY_BY_LABEL),
            size_hint=(None, None),
            font_size=sp(11),
        )
        self.difficulty.bind(text=lambda _spinner, value: on_difficulty(value))
        self.add_widget(self.difficulty)

        labels = (
            ("new", "新游戏", dp(50)),
            ("undo", "撤销", dp(43)),
            ("help", "求助", dp(43)),
            ("solve", "自动求解", dp(66)),
            ("save", "保存", dp(43)),
            ("load", "读取", dp(43)),
        )
        self.buttons: dict[str, RoundedButton] = {}
        for key, text, width in labels:
            button = RoundedButton(
                text=text,
                size_hint=(None, None),
                width=width,
                font_size=sp(11),
            )
            button.bind(on_release=lambda _button, callback=callbacks[key]: callback())
            self.buttons[key] = button
            self.add_widget(button)
        self._widths = {key: width for key, _text, width in labels}
        self._layout_controls()

    def _update_background(self, *_args) -> None:
        self._background.pos = self.pos
        self._background.size = self.size

    def _layout_controls(self) -> None:
        if self.width <= 1:
            return
        compact = self.width < self.WIDE_BREAKPOINT
        button_h = dp(44 if self.touch_mode else 34)
        button_y = dp(10 if self.touch_mode else 11)
        if compact:
            self.stats_box.pos = (dp(10), dp(61))
            self.stats_box.size = (dp(216), dp(44))
            spinner_w = dp(142)
            self.difficulty.pos = (self.width - spinner_w - dp(12), dp(63))
            self.difficulty.size = (spinner_w, dp(39))
        else:
            self.stats_box.pos = (dp(14), dp(6))
            self.stats_box.size = (dp(190), dp(44))
            spinner_w = dp(106)
            # Controls are right aligned; the stats remain on the left.
            gaps = dp(5) * (len(self.buttons) + 1)
            buttons_w = sum(self._widths.values())
            total = spinner_w + buttons_w + gaps
            start = self.width - total - dp(10)
            self.difficulty.pos = (start, button_y)
            self.difficulty.size = (spinner_w, button_h)
            cursor = start + spinner_w + dp(5)
            for key, _text, _width in (
                ("new", "", 0), ("undo", "", 0), ("help", "", 0),
                ("solve", "", 0), ("save", "", 0), ("load", "", 0),
            ):
                button = self.buttons[key]
                button.pos = (cursor, button_y)
                button.size = (self._widths[key], button_h)
                cursor += self._widths[key] + dp(5)
            return

        total = sum(self._widths.values()) + dp(5) * (len(self._widths) - 1)
        cursor = (self.width - total) / 2
        for key in ("new", "undo", "help", "solve", "save", "load"):
            button = self.buttons[key]
            button.pos = (cursor, button_y)
            button.size = (self._widths[key], button_h)
            cursor += self._widths[key] + dp(5)

    def on_size(self, *_args) -> None:
        self._layout_controls()

    def set_stats(self, *, moves: int, score: int, completed: int,
                  total: int, elapsed: int) -> None:
        minutes, seconds = divmod(max(0, int(elapsed)), 60)
        self.stat_values["moves"].text = str(moves)
        self.stat_values["score"].text = str(score)
        self.stat_values["sets"].text = f"{completed} / {total}"
        self.stat_values["time"].text = f"{minutes:02d}:{seconds:02d}"

    def set_difficulty(self, suits: int) -> None:
        self.difficulty.text = LABEL_BY_DIFFICULTY[suits]


class SpiderRoot(FloatLayout):
    def __init__(self, game: SpiderGame, toolbar: Toolbar, *, touch_mode: bool = False, **kwargs):
        super().__init__(**kwargs)
        self.touch_mode = bool(touch_mode)
        self.toolbar = toolbar
        self.add_widget(toolbar)
        self.hint_bar = BarLabel(
            text="",
            background_color=theme.rgba("#12382d"),
            color=theme.rgba("#d8e9df"),
            size_hint=(None, None),
        )
        self.add_widget(self.hint_bar)
        self.board = TableBoard(game, touch_mode=self.touch_mode, size_hint=(None, None))
        self.add_widget(self.board)
        self.status_bar = BarLabel(
            text="", background_color=theme.BG_DARK, color=theme.MUTED,
            font_size=sp(12), size_hint=(None, None),
        )
        self.add_widget(self.status_bar)
        # Keep the interactive toolbar above sibling canvases after manual layout.
        self.remove_widget(self.toolbar)
        self.add_widget(self.toolbar)
        self.bind(pos=self._layout, size=self._layout)
        self._layout()

    def _layout(self, *_args) -> None:
        width, height = max(1, self.width), max(1, self.height)
        compact = width < Toolbar.WIDE_BREAKPOINT
        if self.touch_mode:
            toolbar_h = dp(116 if compact else 68)
        else:
            toolbar_h = dp(108 if compact else 56)
        has_hint = bool(self.hint_bar.text.strip())
        hint_h = dp(42 if compact else 38) if has_hint else 0
        status_h = dp(30)
        self.toolbar.pos = (0, height - toolbar_h)
        self.toolbar.size = (width, toolbar_h)
        self.hint_bar.pos = (0, height - toolbar_h - hint_h)
        self.hint_bar.size = (width, hint_h)
        self.board.pos = (0, status_h)
        self.board.size = (width, height - toolbar_h - hint_h - status_h)
        self.status_bar.pos = (0, 0)
        self.status_bar.size = (width, status_h)

    def set_hint(self, text: str, *, highlighted: bool = False) -> None:
        self.hint_bar.text = text
        self.hint_bar.set_background(theme.HINT_BG if highlighted else theme.rgba("#12382d"))
        self.hint_bar.color = theme.rgba("#ffe4a0") if highlighted else theme.rgba("#d8e9df")
        self._layout()

    def set_status(self, text: str) -> None:
        self.status_bar.text = text


class SpiderSolitaireApp(App):
    title = "蜘蛛纸牌"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.solver_thread: threading.Thread | None = None
        self.solver_cancel: threading.Event | None = None
        self.solver_queue: queue.Queue = queue.Queue()
        self.solver_token = 0
        self.solver_active_token: int | None = None
        self.auto_plan: list[dict] = []
        self.auto_total = 0
        self.auto_done = 0
        self.auto_event = None
        self.win_popup: Popup | None = None
        self.win_shown = False
        self.elapsed_seconds = 0
        self.start_time = time.monotonic()

    def build(self):
        theme.register_fonts()
        Window.clearcolor = theme.BG_DEEP
        Window.minimum_height = 540
        Window.minimum_width = 800
        if platform not in ("android", "ios"):
            usable_w, usable_h = Window.system_size
            Window.size = (
                max(900, min(dp(1360), usable_w - 24)),
                max(620, min(dp(860), usable_h - 70)),
            )
            icon_path = theme.asset_path("icon.png")
            if icon_path.exists():
                Window.set_icon(str(icon_path))
        Window.bind(on_key_down=self._on_key_down, on_resize=self._on_window_resize)
        if platform in ("android", "ios"):
            storage_dir = Path(self.user_data_dir)
        else:
            storage_dir = None
        self.storage = GameStorage(storage_dir)
        restored_message = ""
        try:
            self.game, restored_elapsed = self.storage.load_auto()
            self.elapsed_seconds = restored_elapsed
            restored_message = "已自动恢复上次进度"
        except FileNotFoundError:
            self.game = SpiderGame(suits=1)
            restored_elapsed = 0
            self.elapsed_seconds = 0
            restored_message = "新游戏已开始，进度会自动保存"
        except Exception as error:
            self.game = SpiderGame(suits=1)
            self.elapsed_seconds = 0
            restored_message = f"自动存档无法读取，已开始新游戏：{error}"
        self.start_time = time.monotonic() - self.elapsed_seconds
        callbacks = {
            "new": self.new_game,
            "undo": self.undo,
            "help": self.show_hint,
            "solve": self.toggle_solver,
            "save": self.save_game,
            "load": self.load_game,
        }
        touch_mode = platform in ("android", "ios")
        self.toolbar = Toolbar(
            callbacks, self._difficulty_changed, touch_mode=touch_mode
        )
        self.root_view = SpiderRoot(
            self.game, self.toolbar, touch_mode=touch_mode
        )
        self.board = self.root_view.board
        self.board.on_action = self._after_action
        self.board.on_deal = self.deal
        self.board.on_status = self.root_view.set_status
        self.toolbar.set_difficulty(self.game.suits)
        self._refresh_stats()
        self.board.render()
        self.root_view.set_status(
            f"{restored_message} · 点击右下角牌背发牌 · H 求助 · F5 保存 · F9 读取"
        )
        if self.game.won:
            self._show_win_popup()
        Clock.schedule_interval(self._tick, 0.25)
        Clock.schedule_interval(self._poll_solver, 0.06)
        self._auto_save(silent=True)
        return self.root_view

    def _elapsed(self) -> int:
        return max(0, int(time.monotonic() - self.start_time))

    def _refresh_stats(self) -> None:
        self.toolbar.set_stats(
            moves=self.game.moves,
            score=self.game.score,
            completed=self.game.completed,
            total=self.game.COMPLETE_COUNT,
            elapsed=self._elapsed(),
        )
        self.toolbar.set_difficulty(self.game.suits)

    def _tick(self, _dt: float) -> None:
        current = self._elapsed()
        if current != self.elapsed_seconds or self.game is not None:
            self.elapsed_seconds = current
            self._refresh_stats()

    def _on_window_resize(self, *_args) -> None:
        if hasattr(self, "root_view"):
            self.root_view._layout()
            self.board.render()

    def _on_key_down(self, _window, key, _scancode, codepoint, modifiers) -> bool:
        lowered = codepoint.lower() if codepoint else ""
        ctrl = "ctrl" in modifiers or "meta" in modifiers
        if ctrl and lowered == "z":
            self.undo()
            return True
        if ctrl and lowered == "s":
            self.save_game()
            return True
        if ctrl and lowered == "o":
            self.load_game()
            return True
        if lowered == "n":
            self.new_game()
            return True
        if lowered == "h":
            self.show_hint()
            return True
        if lowered == "d":
            self.deal()
            return True
        if key == Keyboard.keycodes.get("f5"):
            self.save_game()
            return True
        if key == Keyboard.keycodes.get("f9"):
            self.load_game()
            return True
        return False

    def _difficulty_changed(self, label: str) -> None:
        if not hasattr(self, "game") or label not in DIFFICULTY_BY_LABEL:
            return
        suits = DIFFICULTY_BY_LABEL[label]
        if suits != self.game.suits:
            self._start_new_game(suits)

    def new_game(self) -> None:
        self._start_new_game(self.game.suits)

    def _start_new_game(self, suits: int) -> None:
        self._cancel_solver()
        self._dismiss_win()
        self.game = SpiderGame(suits=suits)
        self.board.set_game(self.game)
        self.start_time = time.monotonic()
        self.elapsed_seconds = 0
        self.win_shown = False
        self._refresh_stats()
        self.board.render()
        self.root_view.set_status(
            f"新游戏开始：{NAME_BY_DIFFICULTY[suits]} · 进度会自动保存"
        )
        self.root_view.set_hint("")
        self._auto_save()

    def undo(self) -> None:
        self._cancel_solver()
        self._dismiss_win()
        if not self.game.undo():
            self.root_view.set_status("没有可以撤销的操作")
            return
        self.board.clear_interaction()
        self._after_action("已撤销上一步")

    def deal(self) -> None:
        if not self.game.stock:
            self.root_view.set_status("牌堆已空，没有牌可以发了")
            return
        if any(not column for column in self.game.columns):
            self.root_view.set_status("有空列时不能发牌，请先把空列填上")
            return
        if self.game.deal():
            self.board.clear_interaction()
            self._after_action("发牌完成")

    def _after_action(self, message: str, *, keep_hint: bool = False) -> None:
        self.board.render()
        self._refresh_stats()
        self._auto_save()
        if not keep_hint and self.solver_active_token is None and not self.auto_plan:
            self.root_view.set_hint("")
        self.root_view.set_status(message)
        if self.game.won:
            self.root_view.set_status("恭喜通关！")
            self._show_win_popup()

    def show_hint(self) -> None:
        if self.solver_active_token is not None or self.auto_plan:
            self.root_view.set_status("自动求解进行中，请先点击“停止”")
            return
        if self.game.won:
            return
        self.board.clear_interaction()
        recommendations = rank_recommendations(self.game)
        if not recommendations:
            self.board.set_hint(None)
            self.root_view.set_status("当前没有合法移动，也没有可以发的牌")
            self.root_view.set_hint("求助：当前没有可用走法。", highlighted=True)
            return
        hint = recommendations[0]
        self.board.set_hint(hint)
        text = self._recommendation_text(hint)
        self.root_view.set_hint(text, highlighted=True)
        self.root_view.set_status("已显示求助建议；移动牌和目标牌已同时高亮")

    def _recommendation_text(self, hint: dict) -> str:
        if hint["type"] == "deal":
            return f"求助建议：{hint['reason']}。点击右下角牌背发牌。"
        source = self.game.columns[hint["from"]]
        moving = source[hint["start"]]
        card_name = f"{RANK_TEXT[moving.rank]}{SUITS[moving.suit]}"
        group = (
            card_name if hint["start"] == len(source) - 1
            else f"从 {card_name} 开始的同花色牌组"
        )
        destination = self.game.columns[hint["to"]]
        if destination:
            top = destination[-1]
            place = f"第 {hint['to'] + 1} 列的 {RANK_TEXT[top.rank]}{SUITS[top.suit]} 上"
        else:
            place = f"第 {hint['to'] + 1} 列的空位"
        return (
            f"求助建议：把第 {hint['from'] + 1} 列的{group}移到{place}。"
            f"{hint['reason']}。"
        )

    # --------------------------------------------------------------- saving
    def _auto_save(self, *, silent: bool = False) -> None:
        try:
            self.storage.save_auto(self.game, self._elapsed())
        except Exception as error:
            if not silent:
                self.root_view.set_status(f"自动保存失败：{error}")

    def save_game(self) -> None:
        self._cancel_solver()
        try:
            path = self.storage.save_manual(self.game, self._elapsed())
        except Exception as error:
            self.root_view.set_status(f"保存失败：{error}")
            return
        self.root_view.set_hint(
            f"手动存档已保存：{path}", highlighted=True
        )
        self.root_view.set_status("手动存档已保存")

    def load_game(self) -> None:
        self._cancel_solver()
        self._dismiss_win()
        try:
            game, elapsed = self.storage.load_manual()
        except FileNotFoundError:
            self.root_view.set_status("还没有手动存档，请先点击“保存”")
            return
        except Exception as error:
            self.root_view.set_status(f"手动存档无法读取：{error}")
            return
        self.game = game
        self.board.set_game(game)
        self.start_time = time.monotonic() - elapsed
        self.elapsed_seconds = elapsed
        self.win_shown = False
        self._refresh_stats()
        self._auto_save(silent=True)
        self.root_view.set_status("已读取手动存档")
        self.root_view.set_hint("已恢复到上次手动保存的位置", highlighted=True)
        if self.game.won:
            self._show_win_popup()

    # -------------------------------------------------------------- solver
    def _cancel_solver(self) -> None:
        if self.solver_cancel is not None:
            self.solver_cancel.set()
        if self.auto_event is not None:
            Clock.unschedule(self.auto_event)
            self.auto_event = None
        self.solver_token += 1
        self.solver_active_token = None
        self.solver_cancel = None
        self.solver_thread = None
        self.auto_plan.clear()
        self.auto_total = self.auto_done = 0
        if hasattr(self, "board"):
            self.board.interaction_enabled = True
            self.board.clear_selection()
        if hasattr(self, "toolbar"):
            self.toolbar.buttons["solve"].text = "自动求解"

    def toggle_solver(self) -> None:
        if self.solver_active_token is not None or self.auto_plan:
            self._cancel_solver()
            self.root_view.set_status("已停止自动求解，当前进度已经保存")
            return
        if self.game.won:
            self.root_view.set_status("这局已经通关")
            return
        self._start_solver()

    def _start_solver(self) -> None:
        self.board.clear_interaction()
        self.solver_token += 1
        token = self.solver_token
        cancel = threading.Event()
        self.solver_cancel = cancel
        self.solver_active_token = token
        self.board.interaction_enabled = False
        solver = SpiderSolver(
            copy.deepcopy(self.game),
            time_limit=48.0,
            max_nodes=1_200_000,
            max_depth=500,
            beam_width=90,
        )

        def worker() -> None:
            def report(depth: int, nodes: int, limit: int) -> None:
                self.solver_queue.put(("progress", token, depth, nodes, limit))

            try:
                result = solver.solve(cancel, report)
            except Exception as error:
                self.solver_queue.put(("error", token, str(error)))
            else:
                self.solver_queue.put(("done", token, result))

        self.solver_thread = threading.Thread(target=worker, daemon=True)
        self.solver_thread.start()
        self.toolbar.buttons["solve"].text = "停止"
        self.root_view.set_status("正在后台自动求解，可以随时停止…")
        self.root_view.set_hint(
            "自动求解中：单花色成功率较高，双／四花色不保证找到完整解",
            highlighted=True,
        )

    def _poll_solver(self, _dt: float) -> None:
        if self.solver_active_token is None:
            return
        try:
            while True:
                message = self.solver_queue.get_nowait()
                kind, token = message[0], message[1]
                if token != self.solver_active_token:
                    continue
                if kind == "progress":
                    _, _, depth, nodes, limit = message
                    self.root_view.set_status(
                        f"自动求解中：深度 {depth} · 已检查 {nodes:,} / {limit:,} 个动作"
                    )
                    self.root_view.set_hint(
                        f"自动求解中：深度 {depth} · 已检查 {nodes:,} 个动作",
                        highlighted=True,
                    )
                    continue
                self.solver_thread = None
                self.solver_cancel = None
                if kind == "error":
                    self._cancel_solver()
                    self.root_view.set_status(f"自动求解出错：{message[2]}")
                    return
                result = message[2]
                if result.solved and result.actions:
                    self.auto_plan = list(result.actions)
                    self.auto_total = len(self.auto_plan)
                    self.auto_done = 0
                    self.solver_active_token = None
                    self.root_view.set_status(
                        f"{result.message}，共 {self.auto_total} 步，正在自动执行…"
                    )
                    self.root_view.set_hint(
                        f"已找到 {self.auto_total} 步通关路线", highlighted=True
                    )
                    self.auto_event = Clock.schedule_once(self._play_next_action, 0.16)
                    return
                self._cancel_solver()
                self.root_view.set_status(f"{result.message}；牌局保持原样")
                self.root_view.set_hint(
                    f"{result.message}。当前牌局没有被改动。",
                    highlighted=True,
                )
                return
        except queue.Empty:
            pass

    def _play_next_action(self, _dt: float) -> None:
        self.auto_event = None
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
            self._cancel_solver()
            self.root_view.set_status("自动演示已中止：牌局状态发生变化")
            return
        self.auto_done += 1
        self.board.clear_interaction()
        self.root_view.set_hint(
            f"自动求解：{describe_action(action)} · {self.auto_done} / {self.auto_total}",
            highlighted=True,
        )
        self._after_action(
            f"自动求解执行中：{self.auto_done} / {self.auto_total}",
            keep_hint=True,
        )
        if self.game.won:
            self.auto_plan.clear()
            self.board.interaction_enabled = True
            self.toolbar.buttons["solve"].text = "自动求解"
            self.root_view.set_status(
                f"自动求解完成：执行 {self.auto_done} 步并通关！"
            )
            self.root_view.set_hint(
                f"自动求解完成：{self.auto_done} 步通关。", highlighted=True
            )
            return
        if self.auto_plan:
            self.auto_event = Clock.schedule_once(self._play_next_action, 0.11)

    # ---------------------------------------------------------------- win UI
    def _show_win_popup(self) -> None:
        if self.win_shown or self.game is None or not self.game.won:
            return
        self.win_shown = True
        content = BoxLayout(
            orientation="vertical", padding=dp(22), spacing=dp(12),
            size_hint=(1, 1),
        )
        content.add_widget(Label(
            text="恭喜通关！", font_name=theme.FONT_NAME, font_size=sp(26),
            color=theme.WIN_TEXT, size_hint_y=0.46,
        ))
        detail = Label(
            text=(
                f"步数 {self.game.moves}　得分 {self.game.score}"
                f"　用时 {self.toolbar.stat_values['time'].text}"
            ),
            font_name=theme.FONT_NAME, font_size=sp(15),
            color=theme.WIN_MUTED, size_hint_y=0.24,
        )
        content.add_widget(detail)
        buttons = BoxLayout(
            orientation="horizontal", spacing=dp(10), size_hint_y=0.30
        )
        again = RoundedButton(
            text="再来一局", font_size=sp(15),
            background_color=theme.GOLD,
            down_color=theme.rgba("#f4cf81"),
            foreground_color=theme.rgba("#261b07"),
            color=theme.rgba("#261b07"),
        )
        close = RoundedButton(text="关闭", font_size=sp(15))
        again.bind(on_release=lambda *_: self._win_again())
        close.bind(on_release=lambda *_: self._dismiss_win())
        buttons.add_widget(again)
        buttons.add_widget(close)
        content.add_widget(buttons)
        self.win_popup = Popup(
            title="", content=content, size_hint=(None, None),
            size=(dp(340), dp(225)), auto_dismiss=True,
            background="", background_color=theme.WIN_BG,
            separator_height=0, border=(0, 0, 0, 0),
        )
        self.win_popup.bind(on_dismiss=lambda *_: setattr(self, "win_popup", None))
        self.win_popup.open()

    def _dismiss_win(self) -> None:
        if self.win_popup is not None:
            popup = self.win_popup
            self.win_popup = None
            popup.dismiss(animation=False)

    def _win_again(self) -> None:
        self._dismiss_win()
        self.new_game()

    # ---------------------------------------------------------- app lifecycle
    def on_pause(self) -> bool:
        self._cancel_solver()
        self._auto_save(silent=True)
        return True

    def on_resume(self) -> None:
        if hasattr(self, "board"):
            self.board.render()

    def on_stop(self) -> None:
        self._cancel_solver()
        if hasattr(self, "game"):
            self._auto_save(silent=True)


def run() -> None:
    SpiderSolitaireApp().run()
