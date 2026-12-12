"""
LOQ RGB Controller — Tactile & Ambient Glass-Light FX Engine (60 FPS, non-obstructive).

Provides:
- OS `prefers-reduced-motion` detection (Windows `SPI_GETCLIENTAREAANIMATION`).
- `AmbientFxOverlay`: Click-through (`WA_TransparentForMouseEvents`) window overlay
  rendering soft perimeter halos, organic bokeh motes, and favorite-star gold bursts.
  Auto-sleeps (0% CPU) when no particles/halos are active.
- `paint_mode_signature_fx()`: Distinct, subtle, non-obstructive ambient + on-click
  character animations for all 20 built-in RGB modes.
"""

from __future__ import annotations

import ctypes
import math
import random
import sys
import time
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QWidget

from core.hid_driver import RGB


def prefers_reduced_motion() -> bool:
    """Return True if Windows client-area animations are disabled by user accessibility settings."""
    if sys.platform != "win32":
        return False
    try:
        spi_get_client_area_animation = 0x1042
        enabled = ctypes.c_int(1)
        ok = ctypes.windll.user32.SystemParametersInfoW(
            spi_get_client_area_animation, 0, ctypes.byref(enabled), 0
        )
        return bool(ok and enabled.value == 0)
    except Exception:
        return False


def ease_out_expo_quint(t: float) -> float:
    """Smooth gaming-grade deceleration closely matching cubic-bezier(0.22, 1, 0.36, 1)."""
    t = max(0.0, min(1.0, t))
    return 1.0 - ((1.0 - t) ** 3.2)


@dataclass
class _PerimeterHalo:
    rect: QRectF
    radius: float
    color: QColor
    start_ts: float
    duration: float = 0.24
    max_expand: float = 18.0


@dataclass
class _BokehMote:
    origin: QPointF
    vx: float
    vy: float
    size: float
    color: QColor
    start_ts: float
    duration: float = 0.42


class AmbientFxOverlay(QWidget):
    """
    Transparent, click-through overlay mounted on the main window canvas.
    Renders soft perimeter halos and organic bokeh motes at 60 FPS while active,
    and stops its timer automatically when idle (0% CPU).
    """

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._reduced = prefers_reduced_motion()
        self._halos: list[_PerimeterHalo] = []
        self._motes: list[_BokehMote] = []

        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    def _ensure_running(self) -> None:
        if not self._timer.isActive():
            self._timer.start()

    def _map_widget_rect(self, widget: QWidget) -> QRectF:
        top_left = widget.mapTo(self.parentWidget(), widget.rect().topLeft())
        return QRectF(float(top_left.x()), float(top_left.y()), float(widget.width()), float(widget.height()))

    def emit_click_burst(
        self,
        widget: QWidget,
        colors: list[RGB] | None = None,
        radius: float = 10.0,
        mote_count: int = 6,
        max_expand: float = 18.0,
    ) -> None:
        """Emit 1 soft perimeter halo + 4-8 organic bokeh motes around `widget`."""
        if self._reduced or not self.isVisible():
            return
        rect = self._map_widget_rect(widget)
        now = time.perf_counter()
        palette = colors if colors else [(96, 165, 250), (56, 189, 248)]
        r0, g0, b0 = palette[0]
        self._halos.append(
            _PerimeterHalo(
                rect=rect,
                radius=radius,
                color=QColor(r0, g0, b0),
                start_ts=now,
                duration=0.23,
                max_expand=max_expand,
            )
        )

        count = max(0, min(10, int(mote_count)))
        cx = rect.center().x()
        cy = rect.center().y()
        for i in range(count):
            # Distribute origins organically along widget perimeter
            edge = i % 4
            if edge == 0:  # top
                px = rect.left() + random.uniform(0.12, 0.88) * rect.width()
                py = rect.top()
            elif edge == 1:  # bottom
                px = rect.left() + random.uniform(0.12, 0.88) * rect.width()
                py = rect.bottom()
            elif edge == 2:  # left
                px = rect.left()
                py = rect.top() + random.uniform(0.15, 0.85) * rect.height()
            else:  # right
                px = rect.right()
                py = rect.top() + random.uniform(0.15, 0.85) * rect.height()

            dx = px - cx
            dy = py - cy
            dist = max(1.0, math.hypot(dx, dy))
            angle = math.atan2(dy, dx) + random.uniform(-0.35, 0.35)
            travel = random.uniform(13.0, 25.0)
            cr, cg, cb = palette[i % len(palette)]
            self._motes.append(
                _BokehMote(
                    origin=QPointF(px, py),
                    vx=math.cos(angle) * travel,
                    vy=math.sin(angle) * travel,
                    size=random.uniform(2.2, 4.0),
                    color=QColor(cr, cg, cb),
                    start_ts=now,
                    duration=random.uniform(0.32, 0.48),
                )
            )
        self._ensure_running()
        self.update()

    def emit_mode_click_fx(self, widget: QWidget, mode_id: str, colors: list[RGB]) -> None:
        """Emit a mode-specific outer on-click animation around `widget`."""
        if self._reduced or not self.isVisible():
            return
        rect = self._map_widget_rect(widget)
        now = time.perf_counter()
        palette = colors if colors else [(96, 165, 250), (56, 189, 248)]
        r0, g0, b0 = palette[0]

        if mode_id == "campfire":
            # 10 glowing orange-gold embers rising UPWARD above the card
            for i in range(10):
                px = rect.left() + random.uniform(0.08, 0.92) * rect.width()
                py = rect.top() + random.uniform(0.0, 0.35) * rect.height()
                cr, cg, cb = palette[i % len(palette)]
                self._motes.append(
                    _BokehMote(
                        origin=QPointF(px, py),
                        vx=random.uniform(-10.0, 10.0),
                        vy=-random.uniform(22.0, 42.0),
                        size=random.uniform(2.4, 4.2),
                        color=QColor(cr, cg, cb),
                        start_ts=now,
                        duration=random.uniform(0.40, 0.58),
                    )
                )
        elif mode_id in ("aurora_rain", "matrix_pulse"):
            # 9 glowing drops cascading DOWNWARD below the card
            for i in range(9):
                px = rect.left() + random.uniform(0.08, 0.92) * rect.width()
                py = rect.bottom() - random.uniform(0.0, 0.25) * rect.height()
                cr, cg, cb = palette[i % len(palette)]
                self._motes.append(
                    _BokehMote(
                        origin=QPointF(px, py),
                        vx=random.uniform(-4.0, 4.0),
                        vy=random.uniform(20.0, 38.0),
                        size=random.uniform(2.2, 3.6),
                        color=QColor(cr, cg, cb),
                        start_ts=now,
                        duration=random.uniform(0.36, 0.52),
                    )
                )
        elif mode_id == "ripple_type":
            # 2 concentric expanding outer ripple halos
            for i in range(2):
                cr, cg, cb = palette[i % len(palette)]
                self._halos.append(
                    _PerimeterHalo(
                        rect=rect,
                        radius=8.0,
                        color=QColor(cr, cg, cb),
                        start_ts=now + i * 0.07,
                        duration=0.30,
                        max_expand=22.0 + i * 6.0,
                    )
                )
        elif mode_id == "heartbeat":
            # Lub-dub double-pulse crimson halos
            for delay, exp in ((0.0, 16.0), (0.14, 24.0)):
                self._halos.append(
                    _PerimeterHalo(
                        rect=rect,
                        radius=8.0,
                        color=QColor(244, 63, 94),
                        start_ts=now + delay,
                        duration=0.22,
                        max_expand=exp,
                    )
                )
        elif mode_id == "lightning_storm":
            # Crisp double-flash electric white-cyan outer halo
            for delay in (0.0, 0.11):
                self._halos.append(
                    _PerimeterHalo(
                        rect=rect,
                        radius=8.0,
                        color=QColor(224, 242, 254),
                        start_ts=now + delay,
                        duration=0.14,
                        max_expand=14.0,
                    )
                )
        elif mode_id == "glitch_cyber":
            # Offset cyan (left) & magenta (right) chromatic ghost halos
            self._halos.append(
                _PerimeterHalo(rect=rect.translated(-5.0, 0.0), radius=8.0, color=QColor(34, 211, 238), start_ts=now, duration=0.20, max_expand=8.0)
            )
            self._halos.append(
                _PerimeterHalo(rect=rect.translated(5.0, 0.0), radius=8.0, color=QColor(236, 72, 153), start_ts=now, duration=0.20, max_expand=8.0)
            )
        elif mode_id == "meteor_shower":
            # 8 diagonal shooting motes flying down-left across the card
            for i in range(8):
                px = rect.right() - random.uniform(0.0, 0.45) * rect.width()
                py = rect.top() + random.uniform(0.0, 0.45) * rect.height()
                cr, cg, cb = palette[i % len(palette)]
                self._motes.append(
                    _BokehMote(
                        origin=QPointF(px, py),
                        vx=-random.uniform(28.0, 48.0),
                        vy=random.uniform(14.0, 26.0),
                        size=random.uniform(2.2, 3.6),
                        color=QColor(cr, cg, cb),
                        start_ts=now,
                        duration=random.uniform(0.30, 0.45),
                    )
                )
        elif mode_id == "party_burst":
            # 12 vibrant radial confetti bokeh motes bursting all around
            self.emit_click_burst(widget, colors=palette, radius=8.0, mote_count=10, max_expand=22.0)
            return
        elif mode_id == "police_strobe":
            # Red left halo + blue right halo
            left_r = QRectF(rect.left(), rect.top(), rect.width() * 0.5, rect.height())
            right_r = QRectF(rect.center().x(), rect.top(), rect.width() * 0.5, rect.height())
            self._halos.append(_PerimeterHalo(rect=left_r, radius=8.0, color=QColor(239, 68, 68), start_ts=now, duration=0.22, max_expand=14.0))
            self._halos.append(_PerimeterHalo(rect=right_r, radius=8.0, color=QColor(59, 130, 246), start_ts=now + 0.09, duration=0.22, max_expand=14.0))
        else:
            self.emit_click_burst(widget, colors=palette, radius=8.0, mote_count=6, max_expand=16.0)
            return

        self._ensure_running()
        self.update()

    def emit_star_burst(self, widget: QWidget, local_center: QPointF) -> None:
        """Emit a warm gold (#F59E0B) halo + 4 soft bokeh motes around a clicked star icon."""
        if self._reduced or not self.isVisible():
            return
        pt = widget.mapTo(self.parentWidget(), local_center.toPoint())
        now = time.perf_counter()
        gold = QColor("#F59E0B")
        rect = QRectF(pt.x() - 7.0, pt.y() - 7.0, 14.0, 14.0)
        self._halos.append(
            _PerimeterHalo(
                rect=rect,
                radius=7.0,
                color=gold,
                start_ts=now,
                duration=0.25,
                max_expand=14.0,
            )
        )
        for i in range(4):
            angle = (i * math.tau / 4.0) + random.uniform(-0.25, 0.25)
            travel = random.uniform(12.0, 20.0)
            self._motes.append(
                _BokehMote(
                    origin=QPointF(float(pt.x()), float(pt.y())),
                    vx=math.cos(angle) * travel,
                    vy=math.sin(angle) * travel,
                    size=random.uniform(2.0, 3.4),
                    color=QColor("#FBBF24" if i % 2 else "#F59E0B"),
                    start_ts=now,
                    duration=0.34,
                )
            )
        self._ensure_running()
        self.update()

    def _tick(self) -> None:
        now = time.perf_counter()
        self._halos = [h for h in self._halos if (now - h.start_ts) < h.duration]
        self._motes = [m for m in self._motes if (now - m.start_ts) < m.duration]
        if not self._halos and not self._motes:
            self._timer.stop()
        self.update()

    def paintEvent(self, event) -> None:
        if not self._halos and not self._motes:
            return
        now = time.perf_counter()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        for h in self._halos:
            t = (now - h.start_ts) / h.duration
            if t < 0.0 or t >= 1.0:
                continue
            e = ease_out_expo_quint(t)
            expand = h.max_expand * e
            alpha = int(110 * ((1.0 - t) ** 1.6))
            col = QColor(h.color)
            col.setAlpha(max(0, alpha))
            r = h.rect.adjusted(-expand, -expand, expand, expand)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(col, 1.5))
            p.drawRoundedRect(r, h.radius + expand * 0.45, h.radius + expand * 0.45)

        for m in self._motes:
            t = (now - m.start_ts) / m.duration
            if t < 0.0 or t >= 1.0:
                continue
            e = ease_out_expo_quint(t)
            x = m.origin.x() + m.vx * e
            y = m.origin.y() + m.vy * e
            alpha = int(175 * ((1.0 - t) ** 1.4))
            rad = m.size * (1.0 - 0.35 * t)
            grad = QRadialGradient(QPointF(x, y), rad * 2.2)
            c_core = QColor(m.color)
            c_core.setAlpha(max(0, alpha))
            c_edge = QColor(m.color)
            c_edge.setAlpha(0)
            grad.setColorAt(0.0, c_core)
            grad.setColorAt(0.45, c_core)
            grad.setColorAt(1.0, c_edge)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(grad)
            p.drawEllipse(QPointF(x, y), rad * 2.2, rad * 2.2)

        p.end()


MODE_SIGNATURE_COLORS: dict[str, list[RGB]] = {
    "static": [(96, 165, 250), (147, 197, 253)],
    "smooth_wave": [(244, 63, 94), (250, 204, 21), (52, 211, 153), (56, 189, 248)],
    "cyberpunk_wave": [(34, 211, 238), (236, 72, 153)],
    "ripple_type": [(56, 189, 248), (129, 140, 248)],
    "pulse_scanner": [(244, 63, 94), (251, 113, 133)],
    "aurora_rain": [(52, 211, 153), (56, 189, 248), (167, 139, 250)],
    "screen_ambilight": [(56, 189, 248), (167, 139, 250), (52, 211, 153), (244, 114, 182)],
    "system_monitor": [(52, 211, 153), (56, 189, 248)],
    "breathing_glow": [(129, 140, 248), (56, 189, 248)],
    "wpm_heatmap": [(250, 204, 21), (249, 115, 22), (239, 68, 68)],
    "campfire": [(251, 146, 60), (245, 158, 11), (239, 68, 68)],
    "lightning_storm": [(224, 242, 254), (56, 189, 248)],
    "heartbeat": [(244, 63, 94), (251, 113, 133)],
    "matrix_pulse": [(34, 197, 94), (74, 222, 128)],
    "starlight": [(226, 232, 240), (147, 197, 253)],
    "police_strobe": [(239, 68, 68), (59, 130, 246)],
    "glitch_cyber": [(34, 211, 238), (236, 72, 153)],
    "party_burst": [(244, 114, 182), (56, 189, 248), (251, 191, 36), (52, 211, 153)],
    "meteor_shower": [(147, 197, 253), (224, 242, 254)],
    "dual_clash": [(56, 189, 248), (244, 114, 182)],
}


def paint_mode_signature_fx(
    p: QPainter,
    rect: QRectF,
    mode_id: str,
    phase: float,
    click_t: float,
    click_pos: QPointF,
    accent: QColor,
    intensity: float,
) -> None:
    """
    Render a distinct, clearly visible yet non-obstructive on-click + ambient signature
    animation unique to each of the 20 RGB modes (kept on card backdrop/edges so text stays crisp).
    """
    if intensity <= 0.01 and click_t >= 1.0:
        return

    w = rect.width()
    h = rect.height()
    click_fade = max(0.0, 1.0 - click_t) if click_t < 1.0 else 0.0
    click_ease = ease_out_expo_quint(click_t) if click_t < 1.0 else 1.0
    amb = max(0.0, min(1.0, intensity))

    if mode_id == "static":
        # Calm even halo + 4 glowing zone dots blooming along bottom edge
        if click_fade > 0.01:
            c = QColor(accent)
            c.setAlpha(int(140 * click_fade))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(c, 1.8))
            p.drawRoundedRect(rect.adjusted(1.5, 1.5, -1.5, -1.5), 8.0, 8.0)
        for i in range(4):
            dx = rect.left() + (0.18 + i * 0.21) * w
            dy = rect.bottom() - 4.5
            r_dot = 2.2 + 1.8 * click_fade
            c = QColor(accent)
            c.setAlpha(int(145 * amb + 110 * click_fade))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            p.drawEllipse(QPointF(dx, dy), r_dot, r_dot)

    elif mode_id == "smooth_wave":
        # Flowing horizontal rainbow sweep across backdrop on click + ribbon
        if click_fade > 0.01:
            sx = rect.left() - w * 0.4 + click_ease * (w * 1.8)
            g = QLinearGradient(sx - 55, 0, sx + 55, 0)
            for idx, hex_c in enumerate(("#F43F5E", "#FACC15", "#34D399", "#38BDF8", "#A78BFA")):
                c = QColor(hex_c)
                c.setAlpha(int(95 * click_fade))
                g.setColorAt(idx / 4.0, c)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(g)
            p.drawRect(rect)
        grad = QLinearGradient(rect.left(), 0, rect.right(), 0)
        for i in range(5):
            hue = int(((phase * 55.0) + i * 72) % 360)
            c = QColor.fromHsv(hue, 200, 250, int((75 * amb) + (120 * click_fade)))
            grad.setColorAt(i / 4.0, c)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(grad)
        p.drawRoundedRect(QRectF(rect.left() + 6, rect.bottom() - 3.0, w - 12, 2.5), 1.2, 1.2)

    elif mode_id == "cyberpunk_wave":
        # Dual cyan (L->R) & magenta (R->L) cross-sweeping neon beams
        u = click_ease if click_fade > 0.01 else ((phase * 0.45) % 1.0)
        for col_hex, x_norm in (("#22D3EE", u), ("#EC4899", 1.0 - u)):
            cx = rect.left() + x_norm * w
            grad = QRadialGradient(QPointF(cx, rect.center().y()), w * 0.42)
            c = QColor(col_hex)
            c.setAlpha(int((52 * amb) + (125 * click_fade)))
            grad.setColorAt(0.0, c)
            grad.setColorAt(1.0, QColor(0, 0, 0, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(grad)
            p.drawRect(rect)

    elif mode_id == "ripple_type":
        # 3 crisp concentric ripple rings expanding from exact click point
        if click_fade > 0.01:
            for ring in range(3):
                rt = max(0.0, click_t - ring * 0.13)
                if 0.0 < rt < 1.0:
                    rad = ease_out_expo_quint(rt) * max(w, h) * 0.78
                    c = QColor("#38BDF8" if ring % 2 == 0 else "#818CF8")
                    c.setAlpha(int(165 * (1.0 - rt)))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.setPen(QPen(c, 1.6 - ring * 0.25))
                    p.drawEllipse(click_pos, rad, rad)

    elif mode_id == "pulse_scanner":
        # Focused red-crimson Cylon scanner beam sweeping back and forth
        u = (0.5 + 0.46 * math.sin(click_t * math.pi * 2.0)) if click_fade > 0.01 else (0.5 + 0.46 * math.sin(phase * 2.2))
        cx = rect.left() + u * w
        grad = QLinearGradient(cx - 28.0, 0.0, cx + 28.0, 0.0)
        c = QColor("#F43F5E")
        c.setAlpha(int(120 * click_fade + 55 * amb))
        grad.setColorAt(0.0, QColor(0, 0, 0, 0))
        grad.setColorAt(0.5, c)
        grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(grad)
        p.drawRect(rect)

    elif mode_id == "aurora_rain":
        # Soft emerald/cyan/violet aurora wave + 6 falling bokeh droplets
        if click_fade > 0.01:
            ag = QLinearGradient(rect.left(), rect.top(), rect.right(), rect.bottom())
            for st, hex_c in ((0.0, "#34D399"), (0.5, "#38BDF8"), (1.0, "#A78BFA")):
                c = QColor(hex_c)
                c.setAlpha(int(72 * click_fade))
                ag.setColorAt(st, c)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(ag)
            p.drawRect(rect)
        for idx in range(6):
            col_hex = ("#34D399", "#38BDF8", "#A78BFA")[idx % 3]
            x = rect.left() + (0.12 + idx * 0.15) * w
            fall = click_ease if click_fade > 0.01 else ((phase * 0.4 + idx * 0.19) % 1.0)
            y = rect.top() + 4.0 + ((fall + idx * 0.15) % 1.0) * (h - 8.0)
            c = QColor(col_hex)
            c.setAlpha(int(115 * amb + 130 * click_fade))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            p.drawEllipse(QPointF(x, y), 2.2, 2.2)

    elif mode_id == "screen_ambilight":
        # 4 distinct colored edges lighting up around the card perimeter
        edges = (
            ("#38BDF8", QPointF(rect.left() + 8, rect.top() + 2), QPointF(rect.right() - 8, rect.top() + 2)),
            ("#A78BFA", QPointF(rect.right() - 2, rect.top() + 8), QPointF(rect.right() - 2, rect.bottom() - 8)),
            ("#34D399", QPointF(rect.left() + 8, rect.bottom() - 2), QPointF(rect.right() - 8, rect.bottom() - 2)),
            ("#F472B6", QPointF(rect.left() + 2, rect.top() + 8), QPointF(rect.left() + 2, rect.bottom() - 8)),
        )
        for idx, (hex_c, p1, p2) in enumerate(edges):
            c = QColor(hex_c)
            pulse = 1.0 if click_fade > 0.01 else (1.0 if int(phase * 1.4) % 4 == idx else 0.25)
            c.setAlpha(int((80 * amb * pulse) + (165 * click_fade)))
            p.setPen(QPen(c, 2.4 if click_fade > 0.01 else 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(p1, p2)

    elif mode_id == "system_monitor":
        # 6 translucent equalizer bars jumping on click & pulsing softly at rest
        base_x = rect.right() - 38.0
        base_y = rect.bottom() - 5.0
        for i in range(6):
            wave = 0.5 + 0.5 * math.sin(phase * 3.4 + i * 0.95)
            boost = 14.0 * click_fade * (0.6 + 0.4 * math.sin(click_t * 9.0 + i))
            bh = 4.0 + 9.0 * wave + boost
            c = QColor("#34D399" if i < 3 else "#38BDF8")
            c.setAlpha(int(120 * amb + 125 * click_fade))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            p.drawRoundedRect(QRectF(base_x + i * 5.0, base_y - bh, 3.0, bh), 1.2, 1.2)

    elif mode_id == "breathing_glow":
        # Lush expanding/contracting breathing aura on border & backdrop
        breath = math.sin(click_t * math.pi) if click_fade > 0.01 else (0.35 + 0.65 * (0.5 - 0.5 * math.cos(phase * 1.6)))
        bg = QColor("#818CF8")
        bg.setAlpha(int(55 * click_fade * breath + 18 * amb * breath))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bg)
        p.drawRect(rect)
        bd = QColor("#818CF8")
        bd.setAlpha(int(160 * click_fade * breath + 95 * amb * breath))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(bd, 2.0))
        p.drawRoundedRect(rect.adjusted(1.5, 1.5, -1.5, -1.5), 8.5, 8.5)

    elif mode_id == "wpm_heatmap":
        # Warm yellow -> orange -> red thermal bloom from click point
        rad = (24.0 + click_ease * 95.0) if click_fade > 0.01 else 45.0
        center = click_pos if click_fade > 0.01 else QPointF(rect.right() - 24.0, rect.bottom() - 8.0)
        grad = QRadialGradient(center, rad)
        c1 = QColor("#FACC15")
        c1.setAlpha(int(155 * click_fade + 42 * amb))
        c2 = QColor("#F97316")
        c2.setAlpha(int(115 * click_fade + 24 * amb))
        c3 = QColor("#EF4444")
        c3.setAlpha(int(65 * click_fade + 12 * amb))
        grad.setColorAt(0.0, c1)
        grad.setColorAt(0.4, c2)
        grad.setColorAt(0.75, c3)
        grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(grad)
        p.drawRect(rect)

    elif mode_id == "campfire":
        # 8 glowing orange-gold embers floating upward from bottom edge
        for i in range(8):
            u = ((click_ease * 0.9 + i * 0.13) % 1.0) if click_fade > 0.01 else ((phase * 0.45 + i * 0.17) % 1.0)
            ex = rect.left() + (0.10 + i * 0.11 + 0.03 * math.sin(phase * 3.0 + i)) * w
            ey = rect.bottom() - 3.0 - u * (h * 0.78)
            c = QColor("#F59E0B" if i % 2 else "#FB923C")
            c.setAlpha(int(180 * (1.0 - u * 0.7) * max(amb, click_fade)))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            p.drawEllipse(QPointF(ex, ey), 2.4 if click_fade > 0.01 else 1.8, 2.4 if click_fade > 0.01 else 1.8)

    elif mode_id == "lightning_storm":
        # Sharp white-blue double-flash on click + subtle electric border glint
        flash = 0.0
        if click_fade > 0.01:
            flash = 1.0 if (click_t < 0.16 or 0.28 < click_t < 0.44) else 0.25 * click_fade
        elif amb > 0.01 and (phase % 3.0) < 0.12:
            flash = 0.65 * amb
        if flash > 0.01:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(224, 242, 254, int(55 * flash)))
            p.drawRect(rect)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(186, 230, 253, int(210 * flash)), 2.2))
            p.drawRoundedRect(rect.adjusted(1.5, 1.5, -1.5, -1.5), 8.5, 8.5)

    elif mode_id == "heartbeat":
        # Unmistakable lub-dub double-pulse crimson border
        cyc = click_t if click_fade > 0.01 else ((phase * 0.85) % 1.0)
        beat = math.exp(-((cyc - 0.16) ** 2) / 0.006) + 0.75 * math.exp(-((cyc - 0.42) ** 2) / 0.008)
        c = QColor("#F43F5E")
        c.setAlpha(int((120 * amb + 135 * click_fade) * min(1.0, beat)))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(c, 2.2))
        p.drawRoundedRect(rect.adjusted(1.5, 1.5, -1.5, -1.5), 8.5, 8.5)

    elif mode_id == "matrix_pulse":
        # 6 vertical Matrix green digital rain streaks cascading down
        for i in range(6):
            u = ((click_ease + i * 0.16) % 1.0) if click_fade > 0.01 else ((phase * 0.7 + i * 0.21) % 1.0)
            x = rect.right() - 8.0 - i * 11.0
            y = rect.top() + 4.0 + u * (h - 8.0)
            c = QColor("#22C55E")
            c.setAlpha(int((135 * amb + 120 * click_fade) * (1.0 - abs(u - 0.5) * 1.4)))
            p.setPen(QPen(c, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(x, y - 9.0), QPointF(x, y))

    elif mode_id == "starlight":
        # 7 twinkling 4-point stars popping around perimeter
        for i in range(7):
            tw = (0.5 + 0.5 * math.sin(click_t * math.pi * 2.0 + i)) if click_fade > 0.01 else (0.5 + 0.5 * math.sin(phase * 2.8 + i * 1.5))
            sx = rect.left() + (0.08 + i * 0.14) * w
            sy = rect.top() + (9.0 if i % 2 == 0 else h - 8.0)
            sz = 3.6 if click_fade > 0.01 else 2.5
            c = QColor("#E2E8F0")
            c.setAlpha(int((140 * amb + 115 * click_fade) * tw))
            p.setPen(QPen(c, 1.2))
            p.drawLine(QPointF(sx - sz, sy), QPointF(sx + sz, sy))
            p.drawLine(QPointF(sx, sy - sz), QPointF(sx, sy + sz))

    elif mode_id == "police_strobe":
        # Crisp alternating red (left) and blue (right) strobe glow
        is_red = (int(click_t * 6.0) % 2 == 0) if click_fade > 0.01 else (int(phase * 3.5) % 2 == 0)
        c = QColor("#EF4444" if is_red else "#3B82F6")
        half = QRectF(rect.left(), rect.top(), w * 0.5, h) if is_red else QRectF(rect.center().x(), rect.top(), w * 0.5, h)
        c_fill = QColor(c)
        c_fill.setAlpha(int(65 * click_fade + 20 * amb))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c_fill)
        p.drawRect(half)
        c.setAlpha(int(180 * click_fade + 95 * amb))
        edge_x = rect.left() + 2.0 if is_red else rect.right() - 2.0
        p.setPen(QPen(c, 2.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(edge_x, rect.top() + 8.0), QPointF(edge_x, rect.bottom() - 8.0))

    elif mode_id == "glitch_cyber":
        # Snappy RGB chromatic shift + horizontal glitch slices on click
        if click_fade > 0.15:
            shift = 2.6 * click_fade
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(34, 211, 238, int(175 * click_fade)), 1.5))
            p.drawRoundedRect(rect.translated(-shift, 0.0).adjusted(1, 1, -1, -1), 8.5, 8.5)
            p.setPen(QPen(QColor(236, 72, 153, int(175 * click_fade)), 1.5))
            p.drawRoundedRect(rect.translated(shift, 0.0).adjusted(1, 1, -1, -1), 8.5, 8.5)
            # 2 thin glitch scan bars
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(34, 211, 238, int(90 * click_fade)))
            p.drawRect(QRectF(rect.left() + 10, rect.top() + h * 0.28, w * 0.35, 2.0))
            p.setBrush(QColor(236, 72, 153, int(90 * click_fade)))
            p.drawRect(QRectF(rect.right() - w * 0.38, rect.top() + h * 0.68, w * 0.32, 2.0))

    elif mode_id == "party_burst":
        # 10 colorful confetti bokeh dots bursting outward from click point
        if click_fade > 0.01:
            burst_cols = ("#F472B6", "#38BDF8", "#FBBF24", "#34D399", "#A78BFA")
            for i in range(10):
                ang = i * math.tau / 10.0 + 0.2
                dist = 8.0 + click_ease * (26.0 + (i % 3) * 10.0)
                px = click_pos.x() + math.cos(ang) * dist
                py = click_pos.y() + math.sin(ang) * dist
                c = QColor(burst_cols[i % len(burst_cols)])
                c.setAlpha(int(210 * click_fade))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(c)
                p.drawEllipse(QPointF(px, py), 2.8, 2.8)

    elif mode_id == "meteor_shower":
        # 4 diagonal shooting meteors streaking with glowing fading tails
        for i in range(4):
            u = ((click_ease + i * 0.22) % 1.0) if click_fade > 0.01 else ((phase * 0.75 + i * 0.28) % 1.0)
            sx = rect.right() - 8.0 - u * (w * 0.62) - i * 16.0
            sy = rect.top() + 5.0 + u * (h * 0.65)
            c = QColor("#E0F2FE" if i % 2 == 0 else "#93C5FD")
            c.setAlpha(int((140 * amb + 115 * click_fade) * (1.0 - u)))
            p.setPen(QPen(c, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(sx, sy), QPointF(sx + 15.0, sy - 7.5))

    elif mode_id == "dual_clash":
        # Two opposing orbs (cyan left, magenta right) colliding at center into a bright flash!
        u = click_t if click_fade > 0.01 else ((phase * 0.7) % 1.0)
        dist = abs(0.5 - u) * (w * 0.84)
        cy = rect.center().y() if click_fade > 0.01 else (rect.bottom() - 4.0)
        cx = rect.center().x()
        if dist < 10.0:
            rad = 14.0 if click_fade > 0.01 else 6.0
            g = QRadialGradient(QPointF(cx, cy), rad)
            g.setColorAt(0.0, QColor(248, 250, 252, int(210 * max(amb, click_fade))))
            g.setColorAt(0.5, QColor(167, 139, 250, int(140 * max(amb, click_fade))))
            g.setColorAt(1.0, QColor(0, 0, 0, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(g)
            p.drawEllipse(QPointF(cx, cy), rad, rad)
        else:
            for sign, col_hex in ((-1.0, "#38BDF8"), (1.0, "#F472B6")):
                c = QColor(col_hex)
                c.setAlpha(int(155 * amb + 100 * click_fade))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(c)
                p.drawEllipse(QPointF(cx + sign * dist, cy), 3.2 if click_fade > 0.01 else 2.2, 3.2 if click_fade > 0.01 else 2.2)
