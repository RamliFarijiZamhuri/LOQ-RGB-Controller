"""
LOQ RGB Controller v1.1.0 — Vibrant Animated Native Widgets:
- AmbientRootWidget: Luminous midnight-indigo canvas with slow-drifting ambient aurora orbs
  synced gently to the active 4-zone RGB colors (never flat black).
- AppHeaderWidget: 56px colorful translucent header with live 4-bar emblem, crisp "LOQ" +
  vivid gradient "RGB", breathing status halo, spinning refresh button, and animated sheen
  along the 3px live RGB rail.
- SlidingSegmentBar: Smooth QVariantAnimation sliding-pill control with vibrant gradient fill
  and subtle outer glow.
- AnimatedToggleSwitch: Silky pill toggle switch with cyan-blue gradient active track.
- ModeTileWidget: Brighter colorful mode card with per-mode signature glow dot, hover diagonal
  glass shimmer sweep, click pulse animation, and live RGB accent bar.
- KeyboardVisualizerWidget: Responsive keyboard silhouette that scales gracefully in fullscreen
  with vibrant keycap glow and soft underglow.
- AnimatedFadeStack: QStackedWidget with smooth opacity crossfade transitions.
"""

from __future__ import annotations

import math

from PySide6.QtCore import (
    QEasingCurve,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QFontMetricsF,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.hid_driver import RGB, ZoneColors
from modes import VIRTUAL_ZONE_COUNT
from ui.theme import (
    ACCENT_BLUE,
    ACCENT_CYAN,
    ACCENT_MINT,
    ACCENT_VIOLET,
    BG_INSET,
    BG_TILE,
    BG_TILE_ACTIVE,
    BG_TILE_HOVER,
    BG_WINDOW,
    BG_WINDOW_ALT,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    LoadedFonts,
)


def _lerp_color(c1: QColor, c2: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, float(t)))
    return QColor(
        int(round(c1.red() + (c2.red() - c1.red()) * t)),
        int(round(c1.green() + (c2.green() - c1.green()) * t)),
        int(round(c1.blue() + (c2.blue() - c1.blue()) * t)),
        int(round(c1.alpha() + (c2.alpha() - c1.alpha()) * t)),
    )


def make_star_icon(filled: bool, color: str = "#FBBF24", size: int = 15) -> QIcon:
    """Render a crisp 5-point vector star icon (zero unicode font dependency)."""
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    cx = size / 2.0
    cy = size / 2.0
    r_outer = size * 0.44
    r_inner = size * 0.19
    pts = []
    for i in range(10):
        angle = math.radians(-90 + i * 36)
        rad = r_outer if i % 2 == 0 else r_inner
        pts.append(QPointF(cx + rad * math.cos(angle), cy + rad * math.sin(angle)))
    poly = QPolygonF(pts)

    col = QColor(color)
    if filled:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        p.drawPolygon(poly)
    else:
        p.setPen(QPen(col, 1.35, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPolygon(poly)
    p.end()
    return QIcon(pix)


class AmbientRootWidget(QWidget):
    """
    Luminous indigo-aurora central window canvas with slow-drifting soft colorful orbs
    that subtly harmonize with the live 4-zone RGB keyboard output.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("RootContainer")
        self._phase = 0.0
        self._orb_left = QColor(56, 189, 248)   # Electric cyan
        self._orb_right = QColor(139, 92, 246)  # Vivid violet
        self._orb_bottom = QColor(52, 211, 153) # Soft emerald

        self._timer = QTimer(self)
        self._timer.setInterval(70)  # Gentle ~14 FPS background ambient drift (<0.2% CPU)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _tick(self) -> None:
        if not self.isVisible():
            return
        self._phase = (self._phase + 0.025) % math.tau
        self.update()

    def set_ambient_zones(self, zones: ZoneColors) -> None:
        z0, z1, z2, z3 = zones
        lit = any((r + g + b) > 30 for r, g, b in zones)
        if lit:
            # Blend live keyboard hues smoothly into the aurora orbs (never overly harsh)
            t_left = QColor(
                int(z0[0] * 0.55 + 56 * 0.45),
                int(z0[1] * 0.55 + 189 * 0.45),
                int(z0[2] * 0.55 + 248 * 0.45),
            )
            t_right = QColor(
                int(z3[0] * 0.55 + 139 * 0.45),
                int(z3[1] * 0.55 + 92 * 0.45),
                int(z3[2] * 0.55 + 246 * 0.45),
            )
            t_bot = QColor(
                int(z2[0] * 0.5 + 52 * 0.5),
                int(z2[1] * 0.5 + 211 * 0.5),
                int(z2[2] * 0.5 + 153 * 0.5),
            )
        else:
            t_left = QColor(56, 189, 248)
            t_right = QColor(139, 92, 246)
            t_bot = QColor(52, 211, 153)

        self._orb_left = _lerp_color(self._orb_left, t_left, 0.14)
        self._orb_right = _lerp_color(self._orb_right, t_right, 0.14)
        self._orb_bottom = _lerp_color(self._orb_bottom, t_bot, 0.14)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())

        # Brighter, rich midnight-indigo diagonal base gradient
        base = QLinearGradient(0.0, 0.0, w, h)
        base.setColorAt(0.0, QColor(BG_WINDOW))
        base.setColorAt(0.5, QColor("#141E38"))
        base.setColorAt(1.0, QColor(BG_WINDOW_ALT))
        p.fillRect(QRectF(0.0, 0.0, w, h), base)

        # Orb 1: Drifting upper-left colorful aurora wash
        ox1 = w * (0.14 + 0.05 * math.sin(self._phase))
        oy1 = h * (0.16 + 0.04 * math.cos(self._phase * 0.8))
        r1 = max(w, h) * 0.46
        g1 = QRadialGradient(QPointF(ox1, oy1), r1)
        c1 = QColor(self._orb_left)
        c1.setAlpha(46)
        g1.setColorAt(0.0, c1)
        g1.setColorAt(1.0, QColor(c1.red(), c1.green(), c1.blue(), 0))
        p.fillRect(QRectF(0.0, 0.0, w, h), g1)

        # Orb 2: Drifting upper-right violet/magenta aurora wash
        ox2 = w * (0.86 + 0.05 * math.cos(self._phase * 0.7))
        oy2 = h * (0.20 + 0.05 * math.sin(self._phase * 0.9))
        r2 = max(w, h) * 0.44
        g2 = QRadialGradient(QPointF(ox2, oy2), r2)
        c2 = QColor(self._orb_right)
        c2.setAlpha(42)
        g2.setColorAt(0.0, c2)
        g2.setColorAt(1.0, QColor(c2.red(), c2.green(), c2.blue(), 0))
        p.fillRect(QRectF(0.0, 0.0, w, h), g2)

        # Orb 3: Soft bottom-center luminous reflection
        ox3 = w * (0.50 + 0.06 * math.sin(self._phase * 0.6 + 1.4))
        oy3 = h * 0.96
        r3 = max(w, h) * 0.42
        g3 = QRadialGradient(QPointF(ox3, oy3), r3)
        c3 = QColor(self._orb_bottom)
        c3.setAlpha(30)
        g3.setColorAt(0.0, c3)
        g3.setColorAt(1.0, QColor(c3.red(), c3.green(), c3.blue(), 0))
        p.fillRect(QRectF(0.0, 0.0, w, h), g3)

        p.end()


class AnimatedFadeStack(QStackedWidget):
    """QStackedWidget with silky opacity fade-in when switching pages."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._anim: QPropertyAnimation | None = None

    def setCurrentIndex(self, index: int) -> None:
        if index == self.currentIndex():
            return
        super().setCurrentIndex(index)
        w = self.currentWidget()
        if w is not None and self.isVisible():
            eff = w.graphicsEffect()
            if not isinstance(eff, QGraphicsOpacityEffect):
                eff = QGraphicsOpacityEffect(w)
                w.setGraphicsEffect(eff)
            eff.setOpacity(0.18)
            anim = QPropertyAnimation(eff, b"opacity", self)
            anim.setDuration(190)
            anim.setStartValue(0.18)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._anim = anim
            anim.start()


class AnimatedRefreshButton(QPushButton):
    """Minimal circular icon button that spins 360 degrees smoothly on click."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._angle = 0.0
        self._hovered = False
        self.setFixedSize(30, 30)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setToolTip("Reconnect HID controller")

        self._spin_anim = QVariantAnimation(self)
        self._spin_anim.setDuration(440)
        self._spin_anim.setStartValue(0.0)
        self._spin_anim.setEndValue(360.0)
        self._spin_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._spin_anim.valueChanged.connect(self._on_angle_changed)
        self.clicked.connect(self._trigger_spin)

    def _trigger_spin(self) -> None:
        self._spin_anim.stop()
        self._spin_anim.start()

    def _on_angle_changed(self, value: float) -> None:
        self._angle = float(value)
        self.update()

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        bg = QColor("#2D4270") if self._hovered else QColor("#203054")
        p.setPen(QPen(QColor(148, 180, 240, 42), 1.0))
        p.setBrush(bg)
        p.drawEllipse(QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0))

        p.translate(self.width() / 2.0, self.height() / 2.0)
        p.rotate(self._angle)

        col = QColor("#FFFFFF") if self._hovered else QColor("#CBD5E1")
        p.setPen(QPen(col, 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(-5.8, -5.8, 11.6, 11.6), 45 * 16, 275 * 16)

        tip = QPointF(4.2, -4.2)
        p.drawLine(tip, QPointF(tip.x() - 3.0, tip.y() - 0.5))
        p.drawLine(tip, QPointF(tip.x() - 0.3, tip.y() + 3.0))
        p.end()


class BreathingStatusPill(QWidget):
    """Bright translucent status pill with a softly pulsing emerald/amber halo."""

    def __init__(self, fonts: LoadedFonts, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._fonts = fonts
        self._text = "Searching"
        self._dot_color = QColor("#FBBF24")
        self._text_color = QColor("#FDE68A")
        self._phase = 0.0
        self.setFixedHeight(30)
        self._update_width()

        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(45)
        self._pulse_timer.timeout.connect(self._tick)
        self._pulse_timer.start()

    def _tick(self) -> None:
        if not self.isVisible():
            return
        self._phase = (self._phase + 0.095) % math.tau
        self.update()

    def set_state(self, connected: bool, label: str, error: str) -> None:
        if connected:
            self._text = "ITE 8295"
            self._dot_color = QColor(ACCENT_MINT)
            self._text_color = QColor("#A7F3D0")
            self.setToolTip(f"Connected: {label}")
        else:
            self._text = "Reconnecting"
            self._dot_color = QColor("#FBBF24")
            self._text_color = QColor("#FDE68A")
            self.setToolTip(error or "Searching for VID 0x048D HID controller...")
        self._update_width()
        self.update()

    def _update_width(self) -> None:
        f = QFont(self._fonts.gaming_family, 10)
        f.setWeight(QFont.Weight.Bold)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.5)
        fm = QFontMetricsF(f)
        self.setFixedWidth(int(fm.horizontalAdvance(self._text)) + 38)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        path = QPainterPath()
        path.addRoundedRect(QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0), 14.5, 14.5)
        p.fillPath(path, QColor(32, 48, 84, 215))
        p.setPen(QPen(QColor(148, 180, 240, 38), 1.0))
        p.drawPath(path)

        pulse = 0.5 + 0.5 * math.sin(self._phase)
        cx, cy = 15.0, self.height() / 2.0
        halo = QColor(self._dot_color)
        halo.setAlpha(int(36 + pulse * 68))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QPointF(cx, cy), 5.4 + pulse * 1.8, 5.4 + pulse * 1.8)

        p.setBrush(self._dot_color)
        p.drawEllipse(QPointF(cx, cy), 3.1, 3.1)

        f = QFont(self._fonts.gaming_family, 10)
        f.setWeight(QFont.Weight.Bold)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.5)
        p.setFont(f)
        p.setPen(self._text_color)
        p.drawText(
            QRectF(25.0, 0.0, self.width() - 31.0, self.height()),
            Qt.AlignmentFlag.AlignVCenter,
            self._text,
        )
        p.end()


class AppHeaderWidget(QWidget):
    """
    Vibrant integrated 56px header:
    - Transparent over the luminous aurora backdrop (no heavy black block)
    - Left: Live glowing 4-bar RGB emblem + crisp white "LOQ" + colorful gradient "RGB" + "4-Zone Controller"
    - Right: Breathing status pill + spinning refresh + colorful v1.1.0 pill
    - Bottom: 2.5px live RGB rail with a gentle flowing light-sheen animation
    """

    reconnect_clicked = Signal()

    def __init__(self, fonts: LoadedFonts, version: str = "v1.1.0", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._fonts = fonts
        self._version = version
        self._zones: ZoneColors = ((56, 189, 248), (129, 140, 248), (244, 63, 158), (52, 211, 153))
        self._sheen = 0.0
        self.setFixedHeight(56)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 0, 16, 2)
        lay.setSpacing(8)
        lay.addStretch(1)

        self.status_pill = BreathingStatusPill(fonts, self)
        lay.addWidget(self.status_pill)

        self.btn_reconnect = AnimatedRefreshButton(self)
        self.btn_reconnect.clicked.connect(self.reconnect_clicked.emit)
        lay.addWidget(self.btn_reconnect)

        self.lbl_version = QLabel(version)
        self.lbl_version.setFixedHeight(30)
        self.lbl_version.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_version.setStyleSheet(
            f"background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(59,130,246,0.28), stop:1 rgba(139,92,246,0.28));"
            f"color: #E0F2FE; border: 1px solid rgba(125, 211, 252, 0.25);"
            f"border-radius: 15px; padding: 0px 11px; "
            f"font-family: '{fonts.gaming_family}', 'Segoe UI', sans-serif; "
            f"font-size: 11px; font-weight: 700; letter-spacing: 0.6px;"
        )
        lay.addWidget(self.lbl_version)

        self._sheen_timer = QTimer(self)
        self._sheen_timer.setInterval(45)
        self._sheen_timer.timeout.connect(self._tick_sheen)
        self._sheen_timer.start()

    def _tick_sheen(self) -> None:
        if not self.isVisible():
            return
        self._sheen = (self._sheen + 0.012) % 1.0
        self.update()

    def set_zones(self, zones: ZoneColors) -> None:
        if zones != self._zones:
            self._zones = zones
            self.update()

    def set_connection_state(self, connected: bool, label: str, error: str) -> None:
        self.status_pill.set_state(connected, label, error)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        w = float(self.width())
        h = float(self.height())
        lit = any((r + g + b) > 0 for r, g, b in self._zones)

        # Left Brand Emblem: Live 4-bar miniature RGB keyboard glyph with soft glow
        emblem_x = 18.0
        emblem_y = 14.0
        emblem_rect = QRectF(emblem_x, emblem_y, 36.0, 26.0)
        epath = QPainterPath()
        epath.addRoundedRect(emblem_rect, 7.0, 7.0)
        p.fillPath(epath, QColor(32, 48, 84, 225))
        p.setPen(QPen(QColor(148, 180, 240, 48), 1.0))
        p.drawPath(epath)

        bar_w = 5.6
        bar_gap = 2.0
        start_x = emblem_x + 3.8
        for i, (r, g, b) in enumerate(self._zones):
            bx = start_x + i * (bar_w + bar_gap)
            col = QColor(r, g, b) if (r + g + b) > 0 else QColor("#354973")
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(bx, emblem_y + 6.0, bar_w, 14.0), 2.2, 2.2)

        # Brand Title: crisp white "LOQ" + vibrant colorful "RGB"
        title_font = QFont(self._fonts.gaming_family, 17)
        title_font.setWeight(QFont.Weight.Bold)
        title_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.4)
        p.setFont(title_font)
        fm = QFontMetricsF(title_font)

        x_cur = 64.0
        baseline = 34.0
        p.setPen(QColor(TEXT_PRIMARY))
        p.drawText(QPointF(x_cur, baseline), "LOQ ")
        x_cur += fm.horizontalAdvance("LOQ ")

        rgb_letters = (("R", "#38BDF8"), ("G", "#A78BFA"), ("B", "#34D399"))
        for ch, hex_col in rgb_letters:
            p.setPen(QColor(hex_col))
            p.drawText(QPointF(x_cur, baseline), ch)
            x_cur += fm.horizontalAdvance(ch)

        # Subtle vertical divider + bright readable subtitle "4-Zone Controller"
        sub_x = x_cur + 12.0
        p.setPen(QPen(QColor(148, 180, 240, 55), 1.2))
        p.drawLine(QPointF(sub_x, 18.0), QPointF(sub_x, 36.0))

        sub_font = QFont(self._fonts.ui_family, 9)
        sub_font.setWeight(QFont.Weight.Medium)
        p.setFont(sub_font)
        p.setPen(QColor(TEXT_SECONDARY))
        p.drawText(QPointF(sub_x + 11.0, 31.0), "4-Zone Controller")

        # Bottom Live 2.5px RGB Ambient Rail with gentle flowing highlight sheen
        rail_y = h - 2.5
        rail_w = max(0.0, w - 32.0)
        if lit:
            grad = QLinearGradient(16.0, 0.0, w - 16.0, 0.0)
            for st, (r, g, b) in zip((0.0, 0.33, 0.67, 1.0), self._zones):
                grad.setColorAt(st, QColor(r, g, b, 240))
            p.fillRect(QRectF(16.0, rail_y, rail_w, 2.5), grad)

            # Soft glowing ambient reflection above the rail
            glow_grad = QLinearGradient(16.0, 0.0, w - 16.0, 0.0)
            for st, (r, g, b) in zip((0.0, 0.33, 0.67, 1.0), self._zones):
                glow_grad.setColorAt(st, QColor(r, g, b, 34))
            p.fillRect(QRectF(16.0, rail_y - 7.0, rail_w, 7.0), glow_grad)

            # Flowing luminous sheen spark gliding smoothly left -> right
            sx = 16.0 + self._sheen * rail_w
            sheen_grad = QRadialGradient(QPointF(sx, rail_y + 1.0), 68.0)
            sheen_grad.setColorAt(0.0, QColor(255, 255, 255, 165))
            sheen_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.fillRect(QRectF(16.0, rail_y - 1.0, rail_w, 3.5), sheen_grad)
        else:
            # Calm colorful muted aurora line even when LEDs are Off
            idle_grad = QLinearGradient(16.0, 0.0, w - 16.0, 0.0)
            idle_grad.setColorAt(0.0, QColor(56, 189, 248, 55))
            idle_grad.setColorAt(0.5, QColor(139, 92, 246, 55))
            idle_grad.setColorAt(1.0, QColor(52, 211, 153, 55))
            p.fillRect(QRectF(16.0, rail_y, rail_w, 1.5), idle_grad)

        p.end()


class SlidingSegmentBar(QWidget):
    """
    Modern animated segmented pill bar with vibrant cyan-blue gradient sliding indicator
    (QVariantAnimation + OutCubic easing).
    """

    selection_changed = Signal(object)

    def __init__(
        self,
        items: list[tuple[object, str]],
        fonts: LoadedFonts,
        height: int = 34,
        pill_radius: int = 17,
        font_size: float = 11.5,
        use_gaming_font: bool = False,
        off_key: object = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._items = list(items)
        self._fonts = fonts
        self._pill_radius = float(pill_radius)
        self._font_size = float(font_size)
        self._use_gaming_font = use_gaming_font
        self._off_key = off_key

        self._selected_index = 0
        self._hovered_index = -1
        self._indicator_pos = 0.0
        self._enabled = True

        self.setFixedHeight(height)
        self.setMouseTracking(True)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(220)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim_value)

    def set_bar_metrics(self, height: int, pill_radius: int, font_size: float) -> None:
        self._pill_radius = float(pill_radius)
        self._font_size = float(font_size)
        self.setFixedHeight(height)
        self.update()

    def _on_anim_value(self, val: float) -> None:
        self._indicator_pos = float(val)
        self.update()

    def set_enabled_state(self, enabled: bool) -> None:
        self._enabled = bool(enabled)
        self.setCursor(
            QCursor(Qt.CursorShape.PointingHandCursor if self._enabled else Qt.CursorShape.ArrowCursor)
        )
        self.update()

    def current_key(self) -> object:
        if not self._items:
            return None
        return self._items[self._selected_index][0]

    def set_selected_key(self, key: object, animate: bool = True) -> None:
        for idx, (k, _lbl) in enumerate(self._items):
            if k == key:
                self._set_selected_index(idx, animate=animate)
                return

    def _set_selected_index(self, idx: int, animate: bool = True) -> None:
        idx = max(0, min(len(self._items) - 1, idx))
        if idx == self._selected_index and not self._anim.state():
            return
        self._selected_index = idx
        if animate and self.isVisible():
            self._anim.stop()
            self._anim.setStartValue(self._indicator_pos)
            self._anim.setEndValue(float(idx))
            self._anim.start()
        else:
            self._anim.stop()
            self._indicator_pos = float(idx)
            self.update()

    def _index_at(self, x: float) -> int:
        n = len(self._items)
        if n <= 0:
            return -1
        pad = 3.0
        inner_w = max(1.0, self.width() - pad * 2.0)
        seg_w = inner_w / n
        idx = int((x - pad) // seg_w)
        return max(0, min(n - 1, idx))

    def mouseMoveEvent(self, event) -> None:
        if not self._enabled:
            return
        idx = self._index_at(event.position().x())
        if idx != self._hovered_index:
            self._hovered_index = idx
            self.update()

    def leaveEvent(self, event) -> None:
        if self._hovered_index != -1:
            self._hovered_index = -1
            self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if self._enabled and event.button() == Qt.MouseButton.LeftButton:
            idx = self._index_at(event.position().x())
            if 0 <= idx < len(self._items):
                self._set_selected_index(idx, animate=True)
                self.selection_changed.emit(self._items[idx][0])
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        w = float(self.width())
        h = float(self.height())
        n = max(1, len(self._items))
        pad = 3.0

        # Luminous indigo inset track
        track = QPainterPath()
        track.addRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), self._pill_radius, self._pill_radius)
        p.fillPath(track, QColor(BG_INSET if self._enabled else "#131C33"))
        p.setPen(QPen(QColor(148, 180, 240, 28), 1.0))
        p.drawPath(track)

        inner_w = max(1.0, w - pad * 2.0)
        seg_w = inner_w / n
        pill_h = h - pad * 2.0
        inner_r = max(4.0, self._pill_radius - pad)

        # Soft hover tint
        if self._enabled and 0 <= self._hovered_index < n and self._hovered_index != self._selected_index:
            hx = pad + self._hovered_index * seg_w
            hpath = QPainterPath()
            hpath.addRoundedRect(QRectF(hx + 1.0, pad, seg_w - 2.0, pill_h), inner_r, inner_r)
            p.fillPath(hpath, QColor(148, 180, 240, 26))

        # Sliding Vibrant Gradient Pill
        active_key = self._items[self._selected_index][0]
        px = pad + self._indicator_pos * seg_w
        pill_rect = QRectF(px, pad, seg_w, pill_h)
        ppath = QPainterPath()
        ppath.addRoundedRect(pill_rect, inner_r, inner_r)

        if not self._enabled:
            p.fillPath(ppath, QColor("#223052"))
        elif self._off_key is not None and active_key == self._off_key:
            off_grad = QLinearGradient(pill_rect.topLeft(), pill_rect.bottomRight())
            off_grad.setColorAt(0.0, QColor("#475569"))
            off_grad.setColorAt(1.0, QColor("#334155"))
            p.fillPath(ppath, off_grad)
        else:
            grad = QLinearGradient(pill_rect.topLeft(), pill_rect.bottomRight())
            grad.setColorAt(0.0, QColor("#3B82F6"))
            grad.setColorAt(0.6, QColor("#2563EB"))
            grad.setColorAt(1.0, QColor("#06B6D4"))
            p.fillPath(ppath, grad)

        # Segment Labels
        fam = self._fonts.gaming_family if self._use_gaming_font else self._fonts.ui_family
        f = QFont(fam)
        f.setPixelSize(int(round(self._font_size)))
        f.setWeight(QFont.Weight.Bold if self._use_gaming_font else QFont.Weight.DemiBold)
        p.setFont(f)

        for idx, (_key, text) in enumerate(self._items):
            rx = pad + idx * seg_w
            r = QRectF(rx, 0.0, seg_w, h)
            if not self._enabled:
                col = QColor("#54678A")
            elif idx == self._selected_index:
                col = QColor("#FFFFFF")
            elif idx == self._hovered_index:
                col = QColor(TEXT_PRIMARY)
            else:
                col = QColor(TEXT_SECONDARY)
            p.setPen(col)
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, text)

        p.end()


class AnimatedToggleSwitch(QWidget):
    """Smooth animated pill toggle switch with vibrant cyan-blue active gradient."""

    toggled = Signal(bool)

    def __init__(self, label: str = "", checked: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._checked = bool(checked)
        self._pos = 1.0 if self._checked else 0.0
        self._hovered = False

        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setFixedHeight(24)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        self._label = QLabel(label)
        self._label.setStyleSheet(f"color: {TEXT_PRIMARY}; font-size: 12px; background: transparent;")
        lay.addWidget(self._label)
        lay.addStretch(1)
        lay.addSpacing(42)

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(190)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)

    def _on_anim(self, val: float) -> None:
        self._pos = float(val)
        self.update()

    def text(self) -> str:
        return self._label.text()

    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, checked: bool, animate: bool = False) -> None:
        checked = bool(checked)
        if checked == self._checked:
            return
        self._checked = checked
        if animate and self.isVisible():
            self._anim.stop()
            self._anim.setStartValue(self._pos)
            self._anim.setEndValue(1.0 if checked else 0.0)
            self._anim.start()
        else:
            self._anim.stop()
            self._pos = 1.0 if checked else 0.0
            self.update()

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.setChecked(not self._checked, animate=True)
            self.toggled.emit(self._checked)
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        tw, th = 38.0, 20.0
        tx = float(self.width()) - tw
        ty = (float(self.height()) - th) / 2.0

        path = QPainterPath()
        path.addRoundedRect(QRectF(tx, ty, tw, th), th / 2.0, th / 2.0)

        off_col = QColor("#2D406B" if self._hovered else "#24355C")
        if self._pos > 0.02:
            on_grad = QLinearGradient(tx, ty, tx + tw, ty)
            on_grad.setColorAt(0.0, _lerp_color(off_col, QColor("#3B82F6"), self._pos))
            on_grad.setColorAt(1.0, _lerp_color(off_col, QColor("#06B6D4"), self._pos))
            p.fillPath(path, on_grad)
        else:
            p.fillPath(path, off_col)

        thumb_d = 14.0
        margin = 3.0
        thumb_x = tx + margin + self._pos * (tw - thumb_d - margin * 2.0)
        thumb_y = ty + margin
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QRectF(thumb_x, thumb_y, thumb_d, thumb_d))
        p.end()


class KeyboardVisualizerWidget(QWidget):
    """
    Responsive, luminous LOQ 4-zone keyboard preview:
    - Dynamically scales height smoothly in fullscreen / maximized views
    - Thin glowing 24-zone top ribbon + 4 horizontal keyboard blocks with keycap silhouette
    - Soft ambient neon glow + click pulse ripple in Static mode
    """

    zone_clicked = Signal(int)

    def __init__(self, fonts: LoadedFonts, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._fonts = fonts
        self._zones: ZoneColors = ((0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0))
        self._virtual_zones: tuple[RGB, ...] = tuple((0, 0, 0) for _ in range(VIRTUAL_ZONE_COUNT))
        self._interactive: bool = False
        self._hovered_zone: int = -1
        self._zone_rects: list[QRectF] = []
        self.setFixedHeight(88)
        self.setMouseTracking(True)

    def set_visualizer_height(self, height: int) -> None:
        self.setFixedHeight(max(82, min(140, int(height))))
        self.update()

    def set_zones(self, zones: ZoneColors) -> None:
        if zones != self._zones:
            self._zones = zones
            self.update()

    def set_virtual_zones(self, v_zones: tuple[RGB, ...]) -> None:
        if v_zones != self._virtual_zones:
            self._virtual_zones = v_zones
            self.update()

    def set_interactive(self, enabled: bool) -> None:
        self._interactive = bool(enabled)
        if not self._interactive:
            self._hovered_zone = -1
            self.setCursor(QCursor(Qt.CursorShape.ArrowCursor))
        self.update()

    def _compute_zone_rects(self) -> list[QRectF]:
        w = float(self.width())
        h = float(self.height())
        pad_x = 11.0
        pad_top = 20.0
        pad_bottom = 20.0
        gap = 5.0
        avail_w = max(80.0, w - pad_x * 2 - gap * 3)
        zone_w = avail_w / 4.0
        zone_h = max(40.0, h - pad_top - pad_bottom)
        return [QRectF(pad_x + i * (zone_w + gap), pad_top, zone_w, zone_h) for i in range(4)]

    def mouseMoveEvent(self, event) -> None:
        if not self._interactive:
            return
        pos = event.position()
        hovered = -1
        for i, rect in enumerate(self._zone_rects):
            if rect.contains(pos):
                hovered = i
                break
        if hovered != self._hovered_zone:
            self._hovered_zone = hovered
            self.setCursor(
                QCursor(Qt.CursorShape.PointingHandCursor if hovered >= 0 else Qt.CursorShape.ArrowCursor)
            )
            self.update()

    def leaveEvent(self, event) -> None:
        if self._hovered_zone != -1:
            self._hovered_zone = -1
            self.setCursor(QCursor(Qt.CursorShape.ArrowCursor))
            self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if self._interactive and event.button() == Qt.MouseButton.LeftButton:
            pos = event.position()
            for i, rect in enumerate(self._zone_rects):
                if rect.contains(pos):
                    self.zone_clicked.emit(i)
                    return
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        outer = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        chassis = QPainterPath()
        chassis.addRoundedRect(outer, 11.0, 11.0)
        p.fillPath(chassis, QColor("#131D36"))
        p.setPen(QPen(QColor(148, 180, 240, 26), 1.0))
        p.drawPath(chassis)

        # 1. Thin luminous 24-Zone ribbon
        pad_x = 11.0
        strip_w = max(48.0, float(self.width()) - pad_x * 2)
        seg_gap = 1.5
        seg_w = max(1.5, (strip_w - seg_gap * (VIRTUAL_ZONE_COUNT - 1)) / VIRTUAL_ZONE_COUNT)
        for i in range(VIRTUAL_ZONE_COUNT):
            vr, vg, vb = self._virtual_zones[i] if i < len(self._virtual_zones) else (0, 0, 0)
            sx = pad_x + i * (seg_w + seg_gap)
            col = QColor(vr, vg, vb) if (vr + vg + vb) > 0 else QColor("#243356")
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(sx, 8.5, seg_w, 3.6), 1.8, 1.8)

        # 2. Four sleek glowing keyboard zone blocks
        self._zone_rects = self._compute_zone_rects()
        labels = ("Z1", "Z2", "Z3", "Z4")

        for i, rect in enumerate(self._zone_rects):
            r, g, b = self._zones[i]
            lit = (r + g + b) > 0

            if lit:
                radial = QRadialGradient(rect.center(), rect.width() * 1.05)
                radial.setColorAt(0.0, QColor(r, g, b, 115))
                radial.setColorAt(1.0, QColor(r, g, b, 0))
                p.fillRect(rect.adjusted(-10, -8, 10, 8), radial)

            zpath = QPainterPath()
            zpath.addRoundedRect(rect, 7.0, 7.0)

            grad = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            if lit:
                grad.setColorAt(
                    0.0,
                    QColor(min(255, int(r * 0.98 + 16)), min(255, int(g * 0.98 + 16)), min(255, int(b * 0.98 + 16))),
                )
                grad.setColorAt(
                    1.0,
                    QColor(max(22, int(r * 0.58)), max(28, int(g * 0.58)), max(44, int(b * 0.58))),
                )
            else:
                grad.setColorAt(0.0, QColor("#1F2D4E"))
                grad.setColorAt(1.0, QColor("#182340"))
            p.fillPath(zpath, grad)

            # Minimalist laptop keycap silhouette (with wide spacebar on bottom row Z2)
            p.save()
            p.setClipPath(zpath)
            rows = 4
            cols = 4 if i < 3 else 3
            cw = rect.width() / cols
            ch = rect.height() / rows
            p.setPen(Qt.PenStyle.NoPen)
            for row in range(rows):
                if row == 3 and i == 1:
                    sr = QRectF(rect.left() + 2.2, rect.top() + row * ch + 1.8, rect.width() - 4.4, max(2.0, ch - 3.6))
                    p.fillRect(sr, QColor(15, 23, 42, 130))
                    continue
                for c_idx in range(cols):
                    kr = QRectF(
                        rect.left() + c_idx * cw + 2.0,
                        rect.top() + row * ch + 1.8,
                        max(2.0, cw - 4.0),
                        max(2.0, ch - 3.6),
                    )
                    p.fillRect(kr, QColor(15, 23, 42, 130))
            p.restore()

            if self._interactive and i == self._hovered_zone:
                p.setPen(QPen(QColor("#FFFFFF"), 1.7))
                p.drawPath(zpath)

            lbl_font = QFont(self._fonts.gaming_family, 9)
            lbl_font.setWeight(QFont.Weight.Bold)
            p.setFont(lbl_font)
            p.setPen(QColor(TEXT_SECONDARY if lit else TEXT_MUTED))
            p.drawText(
                QRectF(rect.left(), rect.bottom() + 2, rect.width(), 16),
                Qt.AlignmentFlag.AlignCenter,
                labels[i],
            )

        p.end()


class ModeTileWidget(QFrame):
    """
    Vibrant, smoothly animated colorful mode card:
    - Each mode carries its own signature luminous color dot + soft ambient tint
    - Smooth QVariantAnimation for hover bloom, diagonal glass shimmer sweep, click pulse,
      and active state with live RGB accent bar
    - Supports responsive card height & font scaling for fullscreen/maximized layouts
    """

    clicked = Signal(str)
    favorite_toggled = Signal(str, bool)

    def __init__(
        self,
        mode_id: str,
        name: str,
        short_desc: str,
        signature_color: str = "#38BDF8",
        is_favorite: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.mode_id = mode_id
        self._active = False
        self._hover_t = 0.0
        self._active_t = 0.0
        self._shimmer_t = -0.35
        self._pulse_t = 0.0

        self._signature_color = QColor(signature_color)
        self._accent_color = QColor(signature_color)

        self.setObjectName("ModeTile")
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(60)

        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(170)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(self._on_hover_t)

        self._active_anim = QVariantAnimation(self)
        self._active_anim.setDuration(220)
        self._active_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._active_anim.valueChanged.connect(self._on_active_t)

        self._shimmer_anim = QVariantAnimation(self)
        self._shimmer_anim.setDuration(420)
        self._shimmer_anim.setStartValue(-0.35)
        self._shimmer_anim.setEndValue(1.35)
        self._shimmer_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._shimmer_anim.valueChanged.connect(self._on_shimmer_t)

        self._pulse_anim = QVariantAnimation(self)
        self._pulse_anim.setDuration(260)
        self._pulse_anim.setStartValue(1.0)
        self._pulse_anim.setEndValue(0.0)
        self._pulse_anim.setEasingCurve(QEasingCurve.Type.OutQuad)
        self._pulse_anim.valueChanged.connect(self._on_pulse_t)

        self._main_lay = QVBoxLayout(self)
        self._main_lay.setContentsMargins(16, 9, 10, 9)
        self._main_lay.setSpacing(2)

        top = QHBoxLayout()
        top.setSpacing(8)
        # Reserve subtle space on the left for the painted glowing signature color dot
        top.addSpacing(12)

        self.lbl_name = QLabel(name)
        self.lbl_name.setObjectName("ModeTileName")
        top.addWidget(self.lbl_name)
        top.addStretch(1)

        self._star_filled = make_star_icon(True, "#FBBF24", 15)
        self._star_empty = make_star_icon(False, "#6E84AC", 15)

        self.btn_star = QPushButton()
        self.btn_star.setObjectName("StarButton")
        self.btn_star.setCheckable(True)
        self.btn_star.setChecked(is_favorite)
        self.btn_star.setIcon(self._star_filled if is_favorite else self._star_empty)
        self.btn_star.setIconSize(QSize(15, 15))
        self.btn_star.setFixedSize(22, 22)
        self.btn_star.setToolTip("Favorite mode")
        self.btn_star.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_star.toggled.connect(self._on_star_toggled)
        top.addWidget(self.btn_star)

        self._main_lay.addLayout(top)

        self._full_desc = short_desc
        self.lbl_desc = QLabel(short_desc)
        self.lbl_desc.setObjectName("ModeTileDesc")
        self.lbl_desc.setMinimumWidth(0)
        self.lbl_desc.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._main_lay.addWidget(self.lbl_desc)

    def _update_elided_desc(self) -> None:
        avail = max(60, self.width() - 28)
        fm = QFontMetricsF(self.lbl_desc.font())
        elided = fm.elidedText(self._full_desc, Qt.TextElideMode.ElideRight, float(avail))
        self.lbl_desc.setText(elided)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_elided_desc()

    def set_compact_mode(self, expanded: bool) -> None:
        """Scale tile height & breathing room naturally when window enters fullscreen/maximized."""
        if expanded:
            self.setFixedHeight(74)
            self._main_lay.setContentsMargins(18, 12, 12, 12)
            self._main_lay.setSpacing(4)
            self.lbl_name.setStyleSheet("font-size: 14px; font-weight: 600; background: transparent;")
            self.lbl_desc.setStyleSheet("font-size: 11.5px; background: transparent;")
        else:
            self.setFixedHeight(60)
            self._main_lay.setContentsMargins(16, 9, 10, 9)
            self._main_lay.setSpacing(2)
            self.lbl_name.setStyleSheet("")
            self.lbl_desc.setStyleSheet("")
        self._update_elided_desc()

    def _on_hover_t(self, val: float) -> None:
        self._hover_t = float(val)
        self.update()

    def _on_active_t(self, val: float) -> None:
        self._active_t = float(val)
        self.update()

    def _on_shimmer_t(self, val: float) -> None:
        self._shimmer_t = float(val)
        self.update()

    def _on_pulse_t(self, val: float) -> None:
        self._pulse_t = float(val)
        self.update()

    def _on_star_toggled(self, checked: bool) -> None:
        self.btn_star.setIcon(self._star_filled if checked else self._star_empty)
        self._pulse_anim.stop()
        self._pulse_anim.start()
        self.favorite_toggled.emit(self.mode_id, checked)

    def set_favorite(self, fav: bool) -> None:
        self.btn_star.blockSignals(True)
        self.btn_star.setChecked(fav)
        self.btn_star.setIcon(self._star_filled if fav else self._star_empty)
        self.btn_star.blockSignals(False)

    def set_accent_color(self, rgb: RGB) -> None:
        r, g, b = rgb
        col = QColor(r, g, b) if (r + g + b) > 40 else QColor(self._signature_color)
        if col != self._accent_color:
            self._accent_color = col
            if self._active or self._active_t > 0.01:
                self.update()

    def set_active(self, active: bool) -> None:
        active = bool(active)
        if self._active == active:
            return
        self._active = active
        if self.isVisible():
            self._active_anim.stop()
            self._active_anim.setStartValue(self._active_t)
            self._active_anim.setEndValue(1.0 if active else 0.0)
            self._active_anim.start()
            if active:
                self._pulse_anim.stop()
                self._pulse_anim.start()
        else:
            self._active_t = 1.0 if active else 0.0
            self.update()

    def enterEvent(self, event) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_t)
        self._hover_anim.setEndValue(1.0)
        self._hover_anim.start()

        self._shimmer_anim.stop()
        self._shimmer_anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_t)
        self._hover_anim.setEndValue(0.0)
        self._hover_anim.start()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._pulse_anim.stop()
            self._pulse_anim.start()
            self.clicked.emit(self.mode_id)
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        path = QPainterPath()
        path.addRoundedRect(rect, 11.0, 11.0)

        # Base luminous tile fill with smooth hover & active interpolation
        base = _lerp_color(QColor(BG_TILE), QColor(BG_TILE_HOVER), self._hover_t)
        bg = _lerp_color(base, QColor(BG_TILE_ACTIVE), self._active_t)
        p.fillPath(path, bg)

        p.save()
        p.setClipPath(path)

        # Signature colorful ambient wash in top-left corner (blooms on hover & active!)
        tint_col = _lerp_color(self._signature_color, self._accent_color, self._active_t)
        glow_alpha = int(26 + self._hover_t * 28 + self._active_t * 52 + self._pulse_t * 45)
        rad = QRadialGradient(QPointF(24.0, h * 0.35), max(110.0, w * 0.55))
        c_in = QColor(tint_col)
        c_in.setAlpha(min(140, glow_alpha))
        rad.setColorAt(0.0, c_in)
        rad.setColorAt(1.0, QColor(c_in.red(), c_in.green(), c_in.blue(), 0))
        p.fillRect(rect, rad)

        # Subtle glass shimmer sweep gliding across card on hover
        if -0.30 < self._shimmer_t < 1.30:
            sx = self._shimmer_t * w
            sgrad = QLinearGradient(sx - 55.0, 0.0, sx + 55.0, h)
            sgrad.setColorAt(0.0, QColor(255, 255, 255, 0))
            sgrad.setColorAt(0.5, QColor(255, 255, 255, 26))
            sgrad.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.fillRect(rect, sgrad)

        p.restore()

        # Subtle luminous border (brighter & tinted with mode accent when hovered/active)
        border_col = _lerp_color(
            QColor(148, 180, 240, 28),
            QColor(tint_col.red(), tint_col.green(), tint_col.blue(), 175),
            max(self._hover_t * 0.45, self._active_t),
        )
        p.setPen(QPen(border_col, 1.1 if self._active_t > 0.2 else 1.0))
        p.drawPath(path)

        # Colorful glowing dot next to mode title
        dot_x = 18.0
        dot_y = 19.0 if h < 68.0 else 23.0
        halo_c = QColor(tint_col)
        halo_c.setAlpha(int(65 + self._hover_t * 55 + self._active_t * 75))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo_c)
        p.drawEllipse(QPointF(dot_x, dot_y), 5.2 + self._active_t * 1.2, 5.2 + self._active_t * 1.2)
        p.setBrush(tint_col)
        p.drawEllipse(QPointF(dot_x, dot_y), 3.0, 3.0)

        # Animated left live accent bar when active
        if self._active_t > 0.02:
            bar_h = (h - 22.0) * self._active_t
            bar_y = (h - bar_h) / 2.0
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(tint_col)
            p.drawRoundedRect(QRectF(4.0, bar_y, 3.4, bar_h), 1.7, 1.7)

        p.end()


class PowerOffIconWidget(QWidget):
    """Luminous vector power emblem with a gentle colorful breathing ring."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._phase = 0.0
        self.setFixedSize(62, 62)
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _tick(self) -> None:
        if not self.isVisible():
            return
        self._phase = (self._phase + 0.08) % math.tau
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        pulse = 0.5 + 0.5 * math.sin(self._phase)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(56, 189, 248, int(22 + pulse * 26)))
        p.drawEllipse(QPointF(31.0, 31.0), 23.0 + pulse * 4.0, 23.0 + pulse * 4.0)

        pen = QPen(QColor("#7DD3FC"), 2.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(18.0, 19.0, 26.0, 26.0), 130 * 16, 280 * 16)
        p.drawLine(QPointF(31.0, 14.0), QPointF(31.0, 27.0))
        p.end()
