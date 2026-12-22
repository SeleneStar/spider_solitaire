"""Touch and mouse driven card table rendered with Kivy canvas instructions."""

from __future__ import annotations

import math
from typing import Callable, Optional

from kivy.core.text import Label as CoreLabel
from kivy.graphics import (
    Color,
    Line,
    PopMatrix,
    PushMatrix,
    Quad,
    Rectangle,
    RoundedRectangle,
    Translate,
)
from kivy.metrics import dp, sp
from kivy.uix.widget import Widget

from spider_core.game import Card, RANK_TEXT, RED_SUITS, SUITS

from . import theme


class TableBoard(Widget):
    """Responsive tableau, inventory piles and unified pointer interaction."""

    FOOTER_HEIGHT = dp(106)

    def __init__(
        self,
        game,
        *,
        on_action: Optional[Callable[[str], None]] = None,
        on_deal: Optional[Callable[[], None]] = None,
        on_status: Optional[Callable[[str], None]] = None,
        touch_mode: bool = False,
        **kwargs,
    ):
        theme.register_fonts()
        super().__init__(**kwargs)
        self.game = game
        self.on_action = on_action or (lambda _message: None)
        self.on_deal = on_deal or (lambda: None)
        self.on_status = on_status or (lambda _message: None)
        self.touch_mode = bool(touch_mode)
        self.interaction_enabled = True
        self.selection: Optional[tuple[int, int]] = None
        self.hint: Optional[dict] = None
        self.hover_target: Optional[int] = None
        self.press_info: Optional[dict] = None
        self.active_touch_id = None
        self.dragging = False
        self.drag_dx = 0.0
        self.drag_dy = 0.0
        self.card_hits: list[tuple[int, int, float, float, float, float]] = []
        self.stock_hit: Optional[tuple[float, float, float, float]] = None
        self.layout: dict = {}
        self._text_cache: dict[tuple, CoreLabel] = {}
        self.bind(pos=lambda *_: self.render(), size=lambda *_: self.render())

    def set_game(self, game) -> None:
        self.game = game
        self.clear_interaction()
        self.render()

    def set_hint(self, hint: Optional[dict]) -> None:
        self.clear_selection()
        self.hint = hint
        self.render()

    def clear_selection(self) -> None:
        self.selection = None
        self.press_info = None
        self.dragging = False
        self.drag_dx = self.drag_dy = 0.0
        self.hover_target = None

    def clear_interaction(self) -> None:
        self.clear_selection()
        self.hint = None

    # ------------------------------------------------------------------ input
    def _local(self, touch) -> tuple[float, float]:
        # TableBoard draws in local coordinates while the board itself is
        # offset above the status bar, so convert parent/window coordinates.
        return self.to_local(touch.x, touch.y, relative=True)

    def on_touch_down(self, touch):
        if getattr(touch, "button", "left") not in ("left", None):
            return False
        x, y = self._local(touch)
        if not self.collide_point(*touch.pos):
            return False
        if not self.interaction_enabled:
            self.on_status("自动求解进行中，请先点击“停止”")
            return False
        handled = self.pointer_down(x, y, touch.uid)
        if handled:
            touch.grab(self)
        return handled

    def on_touch_move(self, touch):
        if touch.grab_current is not self or self.active_touch_id != touch.uid:
            return False
        x, y = self._local(touch)
        self.pointer_move(x, y, touch.uid)
        return True

    def on_touch_up(self, touch):
        if touch.grab_current is not self or self.active_touch_id != touch.uid:
            return False
        x, y = self._local(touch)
        self.pointer_up(x, y, touch.uid)
        touch.ungrab(self)
        return True

    def pointer_down(self, x: float, y: float, touch_id=0) -> bool:
        if self.game.won:
            return False
        self.active_touch_id = touch_id
        if self.stock_hit and self._inside(x, y, self.stock_hit):
            self.active_touch_id = None
            self.on_deal()
            return True

        col_at = self._column_at(x)
        card_at = self._card_at(x, y)

        # Click-click: after selecting a group, a press in another column moves it.
        if self.selection and col_at is not None and col_at != self.selection[0]:
            if self.game.move(self.selection[0], self.selection[1], col_at):
                self._finish_move("移动完成")
            else:
                self.on_status("这组牌不能放到目标列")
                self.active_touch_id = None
                self.render()
            return True

        if card_at is None:
            if self.selection and col_at == self.selection[0]:
                self.clear_selection()
                self.on_status("已取消选择")
                self.render()
            self.active_touch_id = None
            return False

        col_index, card_index = card_at
        if self.touch_mode:
            card_index = self._maximal_run_start(col_index, card_index)
        if not self.game.movable_tail(col_index, card_index):
            self.clear_selection()
            self.on_status("只能移动同花色的连续降序牌组")
            self.render()
            return True

        already_selected = self.selection == (col_index, card_index)
        if not already_selected:
            self.selection = (col_index, card_index)
        self.hint = None
        self.press_info = {
            "x": x,
            "y": y,
            "selection": self.selection,
            "toggle_on_release": already_selected,
        }
        self.dragging = False
        self.drag_dx = self.drag_dy = 0.0
        self.hover_target = None
        run_length = len(self.game.columns[col_index]) - card_index
        if self.touch_mode and run_length > 1:
            self.on_status(
                f"已选中 {run_length} 张同花色连续牌，按住任意一张可整组拖动"
            )
        else:
            self.on_status(
                f"已选中第 {col_index + 1} 列牌组，继续按住可拖动，或点击目标列"
            )
        self.render()
        return True

    def _maximal_run_start(self, col_index: int, start_index: int) -> int:
        """Return the highest face-up same-suit predecessor of a valid tail.

        A fingertip often lands on a lower card because each card covers most
        of the previous one. In touch mode a drag therefore grabs the whole
        visible same-suit run instead of accidentally moving only its suffix.
        """
        column = self.game.columns[col_index]
        start = start_index
        while start > 0:
            left, right = column[start - 1], column[start]
            if (
                left.face_up
                and left.suit == right.suit
                and left.rank == right.rank + 1
            ):
                start -= 1
            else:
                break
        return start

    def pointer_move(self, x: float, y: float, touch_id=0) -> bool:
        if (
            self.active_touch_id != touch_id
            or self.press_info is None
            or self.selection is None
        ):
            return False
        dx = x - self.press_info["x"]
        dy = y - self.press_info["y"]
        if not self.dragging and math.hypot(dx, dy) > dp(4):
            self.dragging = True
        if not self.dragging:
            return True
        self.drag_dx, self.drag_dy = dx, dy
        target = self._column_at(x)
        if target == self.selection[0]:
            target = None
        self.hover_target = (
            target
            if target is not None
            and self.game.can_move(self.selection[0], self.selection[1], target)
            else None
        )
        self.render()
        return True

    def pointer_up(self, x: float, y: float, touch_id=0) -> bool:
        if self.active_touch_id != touch_id or self.press_info is None:
            return False
        info = self.press_info
        did_drag = self.dragging or math.hypot(
            x - info["x"], y - info["y"]
        ) > dp(4)
        target = self._column_at(x)
        selection = self.selection
        self.press_info = None
        self.active_touch_id = None
        self.dragging = False
        self.drag_dx = self.drag_dy = 0.0
        self.hover_target = None

        if not did_drag and info.get("toggle_on_release"):
            self.clear_selection()
            self.on_status("已取消选择")
            self.render()
            return True
        if (
            did_drag
            and selection is not None
            and target is not None
            and target != selection[0]
        ):
            if self.game.move(selection[0], selection[1], target):
                self._finish_move("移动完成")
                return True
            self.on_status("这里不能放置这组牌")
        elif did_drag:
            self.on_status("这里不能放置这组牌")
        self.render()
        return True

    def _finish_move(self, message: str) -> None:
        self.clear_interaction()
        self.on_action(message)

    # --------------------------------------------------------------- geometry
    @staticmethod
    def _inside(x: float, y: float, box: tuple[float, float, float, float]) -> bool:
        left, bottom, width, height = box
        return left <= x <= left + width and bottom <= y <= bottom + height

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
        for column, index, left, bottom, width, height in reversed(self.card_hits):
            if left <= x <= left + width and bottom <= y <= bottom + height:
                return column, index
        return None

    def _compute_layout(self) -> dict:
        width = max(1.0, self.width)
        height = max(1.0, self.height)
        margin_x = max(dp(12), width * 0.018)
        gap = max(dp(4), width * 0.006)
        card_w = (width - 2 * margin_x - gap * 9) / 10.0
        card_w = min(card_w, dp(120))
        gap = (width - 2 * margin_x - card_w * 10) / 9.0
        card_h = card_w * 1.43
        footer_top = self.FOOTER_HEIGHT
        play_top = height - dp(17)
        return {
            "width": width,
            "height": height,
            "margin_x": margin_x,
            "gap": gap,
            "card_w": card_w,
            "card_h": card_h,
            "play_top": play_top,
            "bottom": footer_top + dp(8),
            "footer_top": footer_top,
            "x_positions": [
                margin_x + index * (card_w + gap) for index in range(10)
            ],
        }

    def _column_offsets(self, column: list[Card]) -> list[float]:
        card_h = self.layout["card_h"]
        layout = self.layout
        available = max(card_h, layout["play_top"] - layout["bottom"])
        down_step = max(dp(3.8), card_h * (0.055 if self.touch_mode else 0.065))
        up_step = max(
            dp(13) if self.touch_mode else dp(10),
            card_h * (0.235 if self.touch_mode else 0.205),
        )
        steps = [
            down_step if not card.face_up else up_step for card in column[:-1]
        ]
        natural = sum(steps) + card_h
        if natural > available and steps:
            scale = max(0.08, (available - card_h) / sum(steps))
            steps = [step * scale for step in steps]
        offsets = [0.0]
        for step in steps:
            offsets.append(offsets[-1] + step)
        return offsets

    # ---------------------------------------------------------------- drawing
    def _texture(
        self,
        text: str,
        font_size: float,
        color: tuple[float, float, float, float],
        *,
        card_font: bool = False,
    ):
        key = (
            text,
            round(float(font_size), 1),
            tuple(round(channel, 3) for channel in color),
            card_font,
        )
        label = self._text_cache.get(key)
        if label is None:
            if len(self._text_cache) > 800:
                self._text_cache.clear()
            label = CoreLabel(
                text=text,
                font_name=(
                    theme.CARD_FONT_NAME if card_font else theme.FONT_NAME
                ),
                font_size=font_size,
                color=color,
            )
            label.refresh()
            self._text_cache[key] = label
        return label.texture

    def _draw_text(
        self,
        text: str,
        x: float,
        y: float,
        font_size: float,
        color: tuple[float, float, float, float],
        *,
        anchor_x: str = "left",
        anchor_y: str = "bottom",
        card_font: bool = False,
    ) -> tuple[int, int]:
        texture = self._texture(
            text, font_size, color, card_font=card_font
        )
        width, height = texture.size
        if anchor_x == "center":
            x -= width / 2.0
        elif anchor_x == "right":
            x -= width
        if anchor_y == "center":
            y -= height / 2.0
        elif anchor_y == "top":
            y -= height
        with self.canvas:
            Color(1, 1, 1, 1)
            Rectangle(texture=texture, pos=(round(x), round(y)), size=(width, height))
        return width, height

    def _rounded(
        self,
        x: float,
        y: float,
        width: float,
        height: float,
        radius: float,
        *,
        fill: tuple[float, float, float, float],
        outline: Optional[tuple[float, float, float, float]] = None,
        outline_width: float = 1.0,
    ) -> None:
        radius = max(1.0, min(radius, width / 2.0, height / 2.0))
        with self.canvas:
            Color(*fill)
            RoundedRectangle(
                pos=(x, y), size=(width, height), radius=[radius]
            )
            if outline is not None:
                Color(*outline)
                Line(
                    rounded_rectangle=(x, y, width, height, radius),
                    width=max(1.0, outline_width),
                )

    def render(self) -> None:
        if self.width <= 1 or self.height <= 1:
            return
        self.canvas.clear()
        with self.canvas:
            PushMatrix()
            Translate(self.x, self.y)
        self.layout = self._compute_layout()
        self.card_hits = []
        self.stock_hit = None
        self._draw_background()
        layout = self.layout
        top = layout["play_top"]
        card_w, card_h = layout["card_w"], layout["card_h"]
        for col_index, x in enumerate(layout["x_positions"]):
            outline = theme.LEGAL if self.hover_target == col_index else theme.rgba("#426b5b")
            fill = theme.rgba("#123d2e") if self.hover_target == col_index else theme.rgba("#0b3127")
            width = dp(2) if self.hover_target == col_index else dp(1.2)
            if (
                self.hint
                and self.hint.get("type") == "move"
                and self.hint.get("to") == col_index
            ):
                outline, fill, width = theme.HINT, theme.rgba("#3b3420"), dp(3)
            self._rounded(
                x, top - card_h, card_w, card_h, dp(9),
                fill=fill, outline=outline, outline_width=width,
            )

        for col_index, column in enumerate(self.game.columns):
            self._draw_column(col_index, column, layout["x_positions"][col_index])
        self._draw_hint_marker()
        if self.selection:
            self._draw_selection_overlay()
        if self.touch_mode:
            self._draw_run_badges()
        self._draw_foundations()
        self._draw_stock()
        with self.canvas:
            PopMatrix()

    def _draw_background(self) -> None:
        width, height = self.width, self.height
        bands = 20
        top = theme.rgba("#0c372b")
        bottom = theme.rgba("#041712")
        with self.canvas:
            for index in range(bands):
                ratio = index / max(1, bands - 1)
                color = tuple(
                    bottom[channel] * (1 - ratio) + top[channel] * ratio
                    for channel in range(3)
                ) + (1.0,)
                Color(*color)
                y0 = height * index / bands
                Rectangle(pos=(0, y0), size=(width, height / bands + 1))
            Color(1, 1, 1, 0)

    def _draw_column(self, col_index: int, column: list[Card], x: float) -> None:
        layout = self.layout
        card_w, card_h = layout["card_w"], layout["card_h"]
        offsets = self._column_offsets(column)
        hint = self.hint if self.hint and self.hint.get("type") == "move" else None
        for index, card in enumerate(column):
            top_y = layout["play_top"] - offsets[index]
            y = top_y - card_h
            selected = bool(
                self.selection
                and self.selection[0] == col_index
                and index >= self.selection[1]
            )
            if selected and self.dragging:
                continue
            outline, outline_width = theme.CARD_EDGE, dp(1)
            if hint:
                source = (
                    hint.get("from") == col_index
                    and index >= hint.get("start", 0)
                )
                target = (
                    hint.get("to") == col_index and index == len(column) - 1
                )
                if source or target:
                    outline, outline_width = theme.HINT, dp(4)
            if selected:
                outline, outline_width = theme.GOLD, dp(3)
            self._draw_card(x, y, card, outline, outline_width)
            self.card_hits.append((col_index, index, x, y, card_w, card_h))

    def _draw_card(
        self,
        x: float,
        y: float,
        card: Card,
        outline: tuple[float, float, float, float],
        outline_width: float,
    ) -> None:
        card_w, card_h = self.layout["card_w"], self.layout["card_h"]
        radius = max(dp(5), card_w * 0.085)
        self._rounded(
            x + dp(2), y - dp(3), card_w, card_h, radius, fill=theme.SHADOW
        )
        if not card.face_up:
            self._draw_card_back(x, y, card_w, card_h, radius)
            return
        self._rounded(
            x, y, card_w, card_h, radius,
            fill=theme.CARD, outline=outline, outline_width=outline_width,
        )
        color = theme.RED if card.suit in RED_SUITS else theme.BLACK
        rank, suit = RANK_TEXT[card.rank], SUITS[card.suit]
        pad = max(dp(7), card_w * 0.085)
        rank_size = max(sp(11), card_w * 0.16)
        suit_size = max(sp(10), card_w * 0.15)
        center_size = max(sp(23), card_w * 0.38)
        rank_w, rank_h = self._draw_text(
            rank, x + pad, y + card_h - pad, rank_size, color,
            anchor_y="top", card_font=True,
        )
        self._draw_text(
            suit, x + card_w - pad, y + card_h - pad, suit_size, color,
            anchor_x="right", anchor_y="top", card_font=True,
        )
        self._draw_text(
            suit, x + card_w / 2, y + card_h * 0.57,
            center_size, color, anchor_x="center", anchor_y="center",
            card_font=True,
        )
        self._draw_text(
            rank, x + card_w - pad, y + pad, max(sp(8), rank_size - sp(2)),
            color, anchor_x="right", card_font=True,
        )

    def _draw_card_back(
        self, x: float, y: float, card_w: float, card_h: float, radius: float
    ) -> None:
        self._rounded(
            x, y, card_w, card_h, radius,
            fill=theme.CARD_BACK, outline=theme.CARD_BACK_EDGE,
            outline_width=dp(1.3),
        )
        inset = max(dp(4), card_w * 0.085)
        self._rounded(
            x + inset, y + inset, card_w - 2 * inset, card_h - 2 * inset,
            max(dp(3), radius * 0.62), fill=theme.CARD_BACK_INNER,
            outline=theme.CARD_BACK_LINE, outline_width=dp(1),
        )
        # Three restrained diagonal bands keep the back readable without noise.
        with self.canvas:
            Color(
                theme.CARD_BACK_LINE[0],
                theme.CARD_BACK_LINE[1],
                theme.CARD_BACK_LINE[2],
                0.36,
            )
            left = x + inset + dp(5)
            right = x + card_w - inset - dp(5)
            bottom = y + inset + dp(6)
            top = y + card_h - inset - dp(6)
            for ratio in (0.28, 0.50, 0.72):
                xx = left + (right - left) * ratio
                line = Line(
                    points=[
                        left, bottom,
                        xx, top,
                    ],
                    width=dp(1),
                )
                del line
            for ratio in (0.28, 0.50, 0.72):
                xx = left + (right - left) * ratio
                Line(
                    points=[
                        right, top,
                        xx, bottom,
                    ],
                    width=dp(1),
                )
        cx, cy = x + card_w / 2, y + card_h / 2
        diamond = max(dp(6), card_w * 0.09)
        with self.canvas:
            Color(*theme.GOLD)
            Quad(points=[
                cx, cy - diamond, cx + diamond, cy,
                cx, cy + diamond, cx - diamond, cy,
            ])
            Color(*theme.HINT)
            Line(points=[
                cx, cy - diamond, cx + diamond, cy,
                cx, cy + diamond, cx - diamond, cy,
                cx, cy - diamond,
            ], width=dp(1))

    def _draw_hint_marker(self) -> None:
        if not self.hint or self.hint.get("type") != "move":
            return
        target = self.hint.get("to")
        if target is None or not 0 <= target < len(self.game.columns):
            return
        layout = self.layout
        column = self.game.columns[target]
        cx = layout["x_positions"][target] + layout["card_w"] / 2
        if column:
            offsets = self._column_offsets(column)
            card_top = layout["play_top"] - offsets[-1]
            cy = max(layout["footer_top"] + dp(14), card_top - dp(1))
        else:
            cy = layout["play_top"] - layout["card_h"] * 0.45
        self._rounded(
            cx - dp(27), cy - dp(10.5), dp(54), dp(21), dp(9),
            fill=theme.HINT, outline=theme.rgba("#fff0bc"), outline_width=dp(1),
        )
        self._draw_text(
            "放这里", cx, cy, sp(12), theme.rgba("#2b2108"),
            anchor_x="center", anchor_y="center",
        )

    def _draw_selection_overlay(self) -> None:
        if not self.selection:
            return
        col_index, start = self.selection
        column = self.game.columns[col_index]
        layout = self.layout
        x = layout["x_positions"][col_index] + (
            self.drag_dx if self.dragging else 0.0
        )
        offsets = self._column_offsets(column)
        for index in range(start, len(column)):
            top_y = layout["play_top"] - offsets[index] + (
                self.drag_dy if self.dragging else 0.0
            )
            y = top_y - layout["card_h"]
            self._draw_card(x, y, column[index], theme.GOLD, dp(3))
            self.card_hits.append(
                (col_index, index, x, y, layout["card_w"], layout["card_h"])
            )
        if self.dragging:
            self._draw_text(
                (
                    f"松开放置 · {len(column) - start} 张"
                    if self.touch_mode else "松开放置"
                ),
                x + layout["card_w"] / 2,
                layout["play_top"] - offsets[start] + self.drag_dy + dp(5),
                sp(12), theme.GOLD, anchor_x="center", anchor_y="bottom",
            )

    def _run_ranges(self, column: list[Card]) -> list[tuple[int, int]]:
        """Contiguous face-up same-suit descending runs with two or more cards."""
        runs: list[tuple[int, int]] = []
        index = 0
        while index < len(column) - 1:
            left, right = column[index], column[index + 1]
            if (
                left.face_up
                and right.face_up
                and left.suit == right.suit
                and left.rank == right.rank + 1
            ):
                start = index
                index += 1
                while index < len(column) - 1:
                    a, b = column[index], column[index + 1]
                    if (
                        a.face_up
                        and b.face_up
                        and a.suit == b.suit
                        and a.rank == b.rank + 1
                    ):
                        index += 1
                    else:
                        break
                runs.append((start, index))
            index += 1
        return runs

    def _draw_run_badges(self) -> None:
        """Show a touch-friendly count on each immediately movable run."""
        if not self.layout:
            return
        layout = self.layout
        for col_index, column in enumerate(self.game.columns):
            offsets = self._column_offsets(column)
            for start, end in self._run_ranges(column):
                count = end - start + 1
                card_top = layout["play_top"] - offsets[start]
                center_x = layout["x_positions"][col_index] + layout["card_w"] / 2
                badge_w = dp(70 if count < 10 else 78)
                badge_y = card_top - dp(23)
                self._rounded(
                    center_x - badge_w / 2, badge_y - dp(10),
                    badge_w, dp(20), dp(9),
                    fill=theme.rgba("#173d31", 0.96),
                    outline=theme.GOLD, outline_width=dp(1.2),
                )
                self._draw_text(
                    f"{count} 张可连移", center_x, badge_y,
                    sp(10.5), theme.HINT, anchor_x="center", anchor_y="center",
                )

    def _draw_foundations(self) -> None:
        layout = self.layout
        left = max(dp(14), layout["margin_x"])
        y = dp(10)
        card_w, card_h = dp(49), dp(68)
        completed = min(self.game.completed, self.game.COMPLETE_COUNT)
        self._draw_text(
            f"已完成牌组  {completed} / {self.game.COMPLETE_COUNT}",
            left, dp(85), sp(11.5), theme.MUTED,
        )
        if completed == 0:
            self._rounded(
                left, y, card_w, card_h, dp(7),
                fill=theme.rgba("#0a2a22"), outline=theme.rgba("#315548"),
                outline_width=dp(1),
            )
            self._draw_text(
                "A", left + card_w / 2, y + card_h / 2, sp(20),
                theme.rgba("#41665a"), anchor_x="center", anchor_y="center",
                card_font=True,
            )
            return
        for index in range(completed):
            suit = (
                self.game.foundations[index]
                if index < len(self.game.foundations) else 0
            )
            x = left + index * dp(42)
            color = theme.RED if suit in RED_SUITS else theme.BLACK
            self._rounded(
                x + dp(1.5), y - dp(2.2), card_w, card_h, dp(7),
                fill=theme.SHADOW,
            )
            self._rounded(
                x, y, card_w, card_h, dp(7),
                fill=theme.CARD, outline=theme.GOLD, outline_width=dp(2),
            )
            self._draw_text(
                "A", x + dp(8), y + card_h - dp(7), sp(14), color,
                anchor_y="top", card_font=True,
            )
            self._draw_text(
                SUITS[suit], x + card_w / 2, y + card_h * 0.43, sp(23),
                color, anchor_x="center", anchor_y="center", card_font=True,
            )

    def _draw_stock(self) -> None:
        layout = self.layout
        count = self.game.deals_left
        width = layout["width"]
        card_w, card_h, step = dp(47), dp(64), dp(30)
        total = max(card_w, (max(count, 1) - 1) * step + card_w)
        start = width - max(dp(14), layout["margin_x"]) - total
        y = dp(12)
        self.stock_hit = (start - dp(10), dp(2), total + dp(20), self.FOOTER_HEIGHT - dp(2))
        highlighted = bool(self.hint and self.hint.get("type") == "deal")
        if highlighted:
            self._rounded(
                start - dp(7), y - dp(7), total + dp(14), card_h + dp(14),
                dp(10), fill=theme.rgba("#3b3420"), outline=theme.HINT,
                outline_width=dp(3),
            )
        label = "点击发牌" if count else "发牌已用完"
        self._draw_text(
            label, width - max(dp(14), layout["margin_x"]), dp(85), sp(11.5),
            theme.HINT if highlighted else theme.MUTED, anchor_x="right",
        )
        if count == 0:
            self._rounded(
                start, y, card_w, card_h, dp(6),
                fill=theme.rgba("#0a2a22"), outline=theme.rgba("#315548"),
                outline_width=dp(1),
            )
            self._draw_text(
                "空", start + card_w / 2, y + card_h / 2, sp(13),
                theme.rgba("#41665a"), anchor_x="center", anchor_y="center",
            )
            return
        for index in range(count):
            x = start + index * step
            self._rounded(
                x + dp(1.5), y - dp(2.2), card_w, card_h, dp(6),
                fill=theme.SHADOW,
            )
            self._rounded(
                x, y, card_w, card_h, dp(6),
                fill=theme.CARD_BACK, outline=theme.CARD_BACK_EDGE,
                outline_width=dp(1),
            )
            self._rounded(
                x + dp(4), y + dp(4), card_w - dp(8), card_h - dp(8), dp(4),
                fill=theme.CARD_BACK_INNER, outline=theme.CARD_BACK_LINE,
                outline_width=dp(1),
            )
            cx, cy = x + card_w / 2, y + card_h / 2
            size = dp(7.5)
            with self.canvas:
                Color(*theme.GOLD)
                Quad(points=[
                    cx, cy - size, cx + size, cy,
                    cx, cy + size, cx - size, cy,
                ])
