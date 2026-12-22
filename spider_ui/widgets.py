"""Small cross-platform Kivy widgets used by the table chrome."""

from __future__ import annotations

from kivy.graphics import Color, RoundedRectangle
from kivy.properties import ListProperty, ObjectProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.label import Label
from kivy.uix.spinner import Spinner, SpinnerOption
from kivy.metrics import sp

from . import theme


class RoundedButton(ButtonBehavior, Label):
    background_color = ListProperty(list(theme.PANEL))
    down_color = ListProperty(list(theme.PANEL_ALT))
    foreground_color = ListProperty(list(theme.TEXT))

    def __init__(self, *, background_color=None, down_color=None,
                 foreground_color=None, font_size=None, radius=None, **kwargs):
        theme.register_fonts()
        if background_color is not None:
            self.background_color = list(background_color)
        if down_color is not None:
            self.down_color = list(down_color)
        if foreground_color is not None:
            self.foreground_color = list(foreground_color)
        kwargs.setdefault("font_name", theme.FONT_NAME)
        kwargs.setdefault("font_size", font_size or sp(14))
        kwargs.setdefault("color", self.foreground_color)
        kwargs.setdefault("halign", "center")
        kwargs.setdefault("valign", "middle")
        super().__init__(**kwargs)
        self._radius = radius
        with self.canvas.before:
            self._button_color = Color(*self.background_color)
            self._button_shape = RoundedRectangle(
                pos=self.pos, size=self.size, radius=[0]
            )
        self.bind(
            pos=self._update_geometry,
            size=self._update_geometry,
            state=self._update_color,
            background_color=self._refresh,
            disabled=self._refresh,
        )
        self._update_geometry()
        self._update_color(self, self.state)
        self.bind(size=lambda *_: setattr(self, "text_size", self.size))

    def _radius_value(self) -> float:
        if self._radius is not None:
            return float(self._radius)
        return min(self.height * 0.22, 11.0)

    def _update_geometry(self, *_args) -> None:
        self._button_shape.pos = self.pos
        self._button_shape.size = self.size
        radius = self._radius_value()
        self._button_shape.radius = [radius]
        self.text_size = self.size

    def _update_color(self, *_args) -> None:
        if self.disabled:
            self._button_color.rgba = tuple(
                min(1.0, channel * 0.72) for channel in self.background_color[:3]
            ) + (self.background_color[3] * 0.65,)
        elif self.state == "down":
            self._button_color.rgba = self.down_color
        else:
            self._button_color.rgba = self.background_color

    def _refresh(self, *_args) -> None:
        self.color = self.foreground_color
        self._update_color()


class CJKSpinnerOption(SpinnerOption):
    def __init__(self, **kwargs):
        theme.register_fonts()
        kwargs.setdefault("font_name", theme.FONT_NAME)
        kwargs.setdefault("font_size", sp(15))
        kwargs.setdefault("background_normal", "")
        kwargs.setdefault("background_down", "")
        kwargs.setdefault("background_color", theme.PANEL_ALT)
        kwargs.setdefault("color", theme.TEXT)
        super().__init__(**kwargs)


class StyledSpinner(Spinner):
    option_cls = ObjectProperty(CJKSpinnerOption)

    def __init__(self, **kwargs):
        theme.register_fonts()
        kwargs.setdefault("font_name", theme.FONT_NAME)
        kwargs.setdefault("font_size", sp(15))
        kwargs.setdefault("background_normal", "")
        kwargs.setdefault("background_down", "")
        kwargs.setdefault("background_color", theme.PANEL)
        kwargs.setdefault("color", theme.TEXT)
        super().__init__(**kwargs)
