"""
LOQ RGB Controller v1.1.0 — Minimalist Animated Native Widgets:
- AppHeaderWidget: Sleek 54px integrated dark header (NO rigid cyan banner) with a live 4-bar
  RGB emblem, clean "LOQ RGB · 4-Zone Controller" branding, breathing connection halo, spinning
  refresh icon, and a live 2px ambient RGB rail synced to the physical keyboard zones.
- SlidingSegmentBar: Fluid QVariantAnimation sliding-pill segmented control (Profiles, Brightness,
  Speed, FPS) with OutCubic easing.
- AnimatedToggleSwitch: Smooth iOS/Win11-style pill toggle switch with sliding thumb.
- ModeTileWidget: Smoothly animated borderless mode card (hover & active interpolation + live
  RGB accent bar + crisp vector Favorite star).
- KeyboardVisualizerWidget: Low-profile horizontal LOQ keyboard deck with thin 24-zone top ribbon
  and realistic keycap silhouette.
- PowerOffIconWidget: Clean vector power emblem with gentle breathing glow.
"""

from __future__ import annotations

import math

from PySide6.QtCore import (
    QEasingCurve,
    QPointF,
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
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.hid_driver import RGB, ZoneColors
from modes import VIRTUAL_ZONE_COUNT
from ui.theme import (
    ACCENT_BLUE,
    ACCENT_MINT,
    BG_INSET,
    BG_SURFACE,
    BG_TILE,
    BG_TILE_ACTIVE,
    BG_TILE_HOVER,
    BG_WINDOW,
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
        p.setPen(QPen(col, 1.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPolygon(poly)
    p.end()
    return QIcon(pix)


class AnimatedRefreshButton(QPushButton):
    """Minimal circular icon button that spins 360 degrees smoothly on click."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._angle = 0.0
        self._hovered = False
        self.setFixedSize(28, 28)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setToolTip("Reconnect HID controller")

        self._spin_anim = QVariantAnimation(self)
        self._spin_anim.setDuration(420)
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

        bg = QColor("#1B2842") if self._hovered else QColor("#131C2E")
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bg)
        p.drawEllipse(QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0))

        p.translate(self.width() / 2.0, self.height() / 2.0)
        p.rotate(self._angle)

        col = QColor("#F1F5F9") if self._hovered else QColor("#8B9BB4")
        p.setPen(QPen(col, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        arc_rect = QRectF(-5.5, -5.5, 11.0, 11.0)
        p.drawArc(arc_rect, 45 * 16, 275 * 16)

        tip = QPointF(4.0, -4.0)
        p.drawLine(tip, QPointF(tip.x() - 3.0, tip.y() - 0.5))
        p.drawLine(tip, QPointF(tip.x() - 0.3, tip.y() + 3.0))
        p.end()


class BreathingStatusPill(QWidget):
    """Minimalist dark status pill with a softly pulsing live LED halo."""

    def __init__(self, fonts: LoadedFonts, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._fonts = fonts
        self._text = "Searching"
        self._dot_color = QColor("#FBBF24")
        self._text_color = QColor("#FDE68A")
        self._phase = 0.0
        self.setFixedHeight(28)
        self._update_width()

        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(45)
        self._pulse_timer.timeout.connect(self._tick)
        self._pulse_timer.start()

    def _tick(self) -> None:
        if not self.isVisible():
            return
        self._phase = (self._phase + 0.09) % (math.tau)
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
        self.setFixedWidth(int(fm.horizontalAdvance(self._text)) + 36)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        path = QPainterPath()
        path.addRoundedRect(QRectF(0.0, 0.0, self.width(), self.height()), 14.0, 14.0)
        p.fillPath(path, QColor("#131C2E"))

        # Soft breathing halo around LED dot
        pulse = 0.5 + 0.5 * math.sin(self._phase)
        cx, cy = 14.0, self.height() / 2.0
        halo = QColor(self._dot_color)
        halo.setAlpha(int(28 + pulse * 55))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QPointF(cx, cy), 5.2 + pulse * 1.4, 5.2 + pulse * 1.4)

        p.setBrush(self._dot_color)
        p.drawEllipse(QPointF(cx, cy), 3.0, 3.0)

        f = QFont(self._fonts.gaming_family, 10)
        f.setWeight(QFont.Weight.Bold)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.5)
        p.setFont(f)
        p.setPen(self._text_color)
        p.drawText(
            QRectF(24.0, 0.0, self.width() - 30.0, self.height()),
            Qt.AlignmentFlag.AlignVCenter,
            self._text,
        )
        p.end()


class AppHeaderWidget(QWidget):
    """
    Completely redesigned sleek 54px minimalist dark header:
    - Integrates seamlessly into the #090D16 canvas (no jarring full-width neon box!)
    - Left: Live 4-zone mini RGB emblem + clean "LOQ RGB" title + subtle "4-Zone Controller" + v1.1.0 tag
    - Right: Breathing connection pill + spinning refresh button
    - Bottom: Silky 2px live RGB ambient accent line synced to the 4 physical zones
    """

    reconnect_clicked = Signal()

    def __init__(self, fonts: LoadedFonts, version: str = "v1.1.0", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._fonts = fonts
        self._version = version
        self._zones: ZoneColors = ((37, 99, 235), (56, 189, 248), (52, 211, 153), (129, 140, 248))
        self.setFixedHeight(54)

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
        self.lbl_version.setFixedHeight(28)
        self.lbl_version.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_version.setStyleSheet(
            f"background-color: #131C2E; color: {TEXT_SECONDARY}; border: none; "
            f"border-radius: 14px; padding: 0px 10px; "
            f"font-family: '{fonts.gaming_family}', 'Segoe UI', sans-serif; "
            f"font-size: 11px; font-weight: 700; letter-spacing: 0.5px;"
        )
        lay.addWidget(self.lbl_version)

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

        # Seamless dark header base matching the window surface
        p.fillRect(QRectF(0.0, 0.0, w, h), QColor(BG_WINDOW))

        # Check if keyboard lighting is currently active
        lit = any((r + g + b) > 0 for r, g, b in self._zones)

        # Left Brand Emblem: Live 4-bar miniature RGB keyboard glyph
        emblem_x = 18.0
        emblem_y = 14.0
        emblem_rect = QRectF(emblem_x, emblem_y, 34.0, 24.0)
        epath = QPainterPath()
        epath.addRoundedRect(emblem_rect, 6.0, 6.0)
        p.fillPath(epath, QColor("#131C2E"))

        bar_w = 5.2
        bar_gap = 2.0
        start_x = emblem_x + 3.6
        for i, (r, g, b) in enumerate(self._zones):
            bx = start_x + i * (bar_w + bar_gap)
            col = QColor(r, g, b) if (r + g + b) > 0 else QColor("#253350")
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(bx, emblem_y + 5.5, bar_w, 13.0), 2.0, 2.0)

        # Brand Title: "LOQ RGB" (clean, original project identity)
        title_font = QFont(self._fonts.gaming_family, 16)
        title_font.setWeight(QFont.Weight.Bold)
        title_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.4)
        p.setFont(title_font)
        p.setPen(QColor(TEXT_PRIMARY))
        p.drawText(QPointF(62.0, 32.5), "LOQ RGB")

        # Subtle vertical divider + minimalist subtitle "4-Zone Controller"
        fm_title = QFontMetricsF(title_font)
        sub_x = 62.0 + fm_title.horizontalAdvance("LOQ RGB") + 12.0
        p.setPen(QPen(QColor("#22304D"), 1.2))
        p.drawLine(QPointF(sub_x, 18.0), QPointF(sub_x, 34.0))

        sub_font = QFont(self._fonts.ui_family, 9)
        sub_font.setWeight(QFont.Weight.Medium)
        p.setFont(sub_font)
        p.setPen(QColor(TEXT_MUTED))
        p.drawText(QPointF(sub_x + 11.0, 30.0), "4-Zone Controller")

        # Bottom Live Ambient 2px RGB Rail (synced to 4 physical zones)
        rail_y = h - 2.0
        if lit:
            grad = QLinearGradient(16.0, 0.0, w - 16.0, 0.0)
            stops = (0.0, 0.33, 0.67, 1.0)
            for st, (r, g, b) in zip(stops, self._zones):
                grad.setColorAt(st, QColor(r, g, b, 220))
            p.fillRect(QRectF(16.0, rail_y, max(0.0, w - 32.0), 2.0), grad)

            # Ultra-soft upward ambient reflection right above the rail
            glow_grad = QLinearGradient(16.0, 0.0, w - 16.0, 0.0)
            for st, (r, g, b) in zip(stops, self._zones):
                glow_grad.setColorAt(st, QColor(r, g, b, 24))
            p.fillRect(QRectF(16.0, rail_y - 6.0, max(0.0, w - 32.0), 6.0), glow_grad)
        else:
            p.fillRect(QRectF(16.0, rail_y, max(0.0, w - 32.0), 1.0), QColor("#182236"))

        p.end()


class SlidingSegmentBar(QWidget):
    """
    Modern animated segmented pill bar with a smooth sliding active indicator
    (QVariantAnimation + OutCubic easing). Works for Profiles, Brightness, Speed, and FPS.
    """

    selection_changed = Signal(object)  # emits selected option key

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
        self._anim.setDuration(210)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim_value)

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

        # Outer minimalist track
        track = QPainterPath()
        track.addRoundedRect(QRectF(0.0, 0.0, w, h), self._pill_radius, self._pill_radius)
        p.fillPath(track, QColor(BG_INSET if self._enabled else "#0C111E"))

        inner_w = max(1.0, w - pad * 2.0)
        seg_w = inner_w / n
        pill_h = h - pad * 2.0
        inner_r = max(4.0, self._pill_radius - pad)

        # Hover tint on non-selected item
        if self._enabled and 0 <= self._hovered_index < n and self._hovered_index != self._selected_index:
            hx = pad + self._hovered_index * seg_w
            hpath = QPainterPath()
            hpath.addRoundedRect(QRectF(hx + 1.0, pad, seg_w - 2.0, pill_h), inner_r, inner_r)
            p.fillPath(hpath, QColor(255, 255, 255, 11))

        # Sliding Active Pill
        active_key = self._items[self._selected_index][0]
        px = pad + self._indicator_pos * seg_w
        pill_rect = QRectF(px, pad, seg_w, pill_h)
        ppath = QPainterPath()
        ppath.addRoundedRect(pill_rect, inner_r, inner_r)

        if not self._enabled:
            p.fillPath(ppath, QColor("#182338"))
        elif self._off_key is not None and active_key == self._off_key:
            p.fillPath(ppath, QColor("#293752"))
        else:
            grad = QLinearGradient(pill_rect.topLeft(), pill_rect.bottomRight())
            grad.setColorAt(0.0, QColor("#2563EB"))
            grad.setColorAt(1.0, QColor("#1D4ED8"))
            p.fillPath(ppath, grad)

        # Segment labels
        fam = self._fonts.gaming_family if self._use_gaming_font else self._fonts.ui_family
        f = QFont(fam)
        f.setPixelSize(int(round(self._font_size)))
        f.setWeight(QFont.Weight.Bold if self._use_gaming_font else QFont.Weight.DemiBold)
        p.setFont(f)

        for idx, (_key, text) in enumerate(self._items):
            rx = pad + idx * seg_w
            r = QRectF(rx, 0.0, seg_w, h)
            if not self._enabled:
                col = QColor("#3E4E6B")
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
    """Smooth animated pill toggle switch with label (replaces stiff square checkboxes)."""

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
        self._label.setStyleSheet(f"color: {TEXT_PRIMARY}; font-size: 11.5px; background: transparent;")
        lay.addWidget(self._label)
        lay.addStretch(1)
        # Reserve right space for the 36px painted pill switch
        lay.addSpacing(40)

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(180)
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

        tw, th = 36.0, 20.0
        tx = float(self.width()) - tw
        ty = (float(self.height()) - th) / 2.0

        off_track = QColor("#21304D" if self._hovered else "#1A263E")
        on_track = QColor("#2563EB")
        track_col = _lerp_color(off_track, on_track, self._pos)

        path = QPainterPath()
        path.addRoundedRect(QRectF(tx, ty, tw, th), th / 2.0, th / 2.0)
        p.fillPath(path, track_col)

        # Sliding circular thumb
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
    Minimalist low-profile LOQ 4-zone keyboard visualizer (82px height):
    - Thin 3px 24-zone virtual top strip
    - 4 horizontal keyboard blocks with realistic subtle keycap grid + spacebar silhouette
    - Soft ambient glow, clickable in Static mode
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
        self.setFixedHeight(84)
        self.setMouseTracking(True)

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
        pad_x = 10.0
        pad_top = 18.0
        gap = 4.0
        avail_w = max(80.0, w - pad_x * 2 - gap * 3)
        zone_w = avail_w / 4.0
        zone_h = 44.0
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

        outer = QRectF(0.0, 0.0, self.width(), self.height())
        chassis = QPainterPath()
        chassis.addRoundedRect(outer, 10.0, 10.0)
        p.fillPath(chassis, QColor(BG_INSET))

        # 1. Thin 3px 24-Zone ribbon
        pad_x = 10.0
        strip_w = max(48.0, float(self.width()) - pad_x * 2)
        seg_gap = 1.4
        seg_w = max(1.5, (strip_w - seg_gap * (VIRTUAL_ZONE_COUNT - 1)) / VIRTUAL_ZONE_COUNT)
        for i in range(VIRTUAL_ZONE_COUNT):
            vr, vg, vb = self._virtual_zones[i] if i < len(self._virtual_zones) else (0, 0, 0)
            sx = pad_x + i * (seg_w + seg_gap)
            col = QColor(vr, vg, vb) if (vr + vg + vb) > 0 else QColor("#182236")
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(sx, 8.0, seg_w, 3.2), 1.5, 1.5)

        # 2. Four sleek keyboard zone blocks
        self._zone_rects = self._compute_zone_rects()
        labels = ("Z1", "Z2", "Z3", "Z4")

        for i, rect in enumerate(self._zone_rects):
            r, g, b = self._zones[i]
            lit = (r + g + b) > 0

            if lit:
                radial = QRadialGradient(rect.center(), rect.width() * 0.95)
                radial.setColorAt(0.0, QColor(r, g, b, 85))
                radial.setColorAt(1.0, QColor(r, g, b, 0))
                p.fillRect(rect.adjusted(-8, -6, 8, 6), radial)

            zpath = QPainterPath()
            zpath.addRoundedRect(rect, 6.0, 6.0)

            grad = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            if lit:
                grad.setColorAt(0.0, QColor(min(255, int(r * 0.96 + 10)), min(255, int(g * 0.96 + 10)), min(255, int(b * 0.96 + 10))))
                grad.setColorAt(1.0, QColor(max(14, int(r * 0.50)), max(18, int(g * 0.50)), max(28, int(b * 0.50))))
            else:
                grad.setColorAt(0.0, QColor("#141E32"))
                grad.setColorAt(1.0, QColor("#101829"))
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
                    # Wide spacebar silhouette in Zone 2 bottom row
                    sr = QRectF(rect.left() + 2.2, rect.top() + row * ch + 1.8, rect.width() - 4.4, max(2.0, ch - 3.6))
                    p.fillRect(sr, QColor(9, 13, 22, 150))
                    continue
                for c_idx in range(cols):
                    kr = QRectF(
                        rect.left() + c_idx * cw + 2.0,
                        rect.top() + row * ch + 1.8,
                        max(2.0, cw - 4.0),
                        max(2.0, ch - 3.6),
                    )
                    p.fillRect(kr, QColor(9, 13, 22, 150))
            p.restore()

            if self._interactive and i == self._hovered_zone:
                p.setPen(QPen(QColor("#FFFFFF"), 1.5))
                p.drawPath(zpath)

            lbl_font = QFont(self._fonts.gaming_family, 8)
            lbl_font.setWeight(QFont.Weight.Bold)
            p.setFont(lbl_font)
            p.setPen(QColor(TEXT_MUTED))
            p.drawText(
                QRectF(rect.left(), rect.bottom() + 2, rect.width(), 15),
                Qt.AlignmentFlag.AlignCenter,
                labels[i],
            )

        p.end()


class ModeTileWidget(QFrame):
    """
    Smoothly animated minimalist mode card:
    - Interpolates hover & active states smoothly via QVariantAnimation (non-rigid feel!)
    - Active card shows a slim left live-accent pill synced to the current keyboard RGB accent
    - Clean 56px height, crisp 1-line summary, vector Favorite star
    """

    clicked = Signal(str)
    favorite_toggled = Signal(str, bool)

    def __init__(
        self,
        mode_id: str,
        name: str,
        short_desc: str,
        is_favorite: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.mode_id = mode_id
        self._active = False
        self._hover_t = 0.0
        self._active_t = 0.0
        self._accent_color = QColor(ACCENT_BLUE)

        self.setObjectName("ModeTile")
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setFixedHeight(56)

        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(150)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(self._on_hover_t)

        self._active_anim = QVariantAnimation(self)
        self._active_anim.setDuration(200)
        self._active_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._active_anim.valueChanged.connect(self._on_active_t)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 8, 10, 8)
        lay.setSpacing(2)

        top = QHBoxLayout()
        top.setSpacing(6)

        self.lbl_name = QLabel(name)
        self.lbl_name.setObjectName("ModeTileName")
        top.addWidget(self.lbl_name)
        top.addStretch(1)

        self._star_filled = make_star_icon(True, "#FBBF24", 14)
        self._star_empty = make_star_icon(False, "#4B5D7C", 14)

        self.btn_star = QPushButton()
        self.btn_star.setObjectName("StarButton")
        self.btn_star.setCheckable(True)
        self.btn_star.setChecked(is_favorite)
        self.btn_star.setIcon(self._star_filled if is_favorite else self._star_empty)
        self.btn_star.setIconSize(QSize(14, 14))
        self.btn_star.setFixedSize(20, 20)
        self.btn_star.setToolTip("Favorite mode")
        self.btn_star.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_star.toggled.connect(self._on_star_toggled)
        top.addWidget(self.btn_star)

        lay.addLayout(top)

        self.lbl_desc = QLabel(short_desc)
        self.lbl_desc.setObjectName("ModeTileDesc")
        lay.addWidget(self.lbl_desc)

    def _on_hover_t(self, val: float) -> None:
        self._hover_t = float(val)
        self.update()

    def _on_active_t(self, val: float) -> None:
        self._active_t = float(val)
        self.update()

    def _on_star_toggled(self, checked: bool) -> None:
        self.btn_star.setIcon(self._star_filled if checked else self._star_empty)
        self.favorite_toggled.emit(self.mode_id, checked)

    def set_favorite(self, fav: bool) -> None:
        self.btn_star.blockSignals(True)
        self.btn_star.setChecked(fav)
        self.btn_star.setIcon(self._star_filled if fav else self._star_empty)
        self.btn_star.blockSignals(False)

    def set_accent_color(self, rgb: RGB) -> None:
        r, g, b = rgb
        col = QColor(r, g, b) if (r + g + b) > 35 else QColor(ACCENT_BLUE)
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
        else:
            self._active_t = 1.0 if active else 0.0
            self.update()

    def enterEvent(self, event) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_t)
        self._hover_anim.setEndValue(1.0)
        self._hover_anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_t)
        self._hover_anim.setEndValue(0.0)
        self._hover_anim.start()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.mode_id)
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        path = QPainterPath()
        path.addRoundedRect(rect, 10.0, 10.0)

        base = _lerp_color(QColor(BG_TILE), QColor(BG_TILE_HOVER), self._hover_t)
        bg = _lerp_color(base, QColor(BG_TILE_ACTIVE), self._active_t)
        p.fillPath(path, bg)

        if self._active_t > 0.02:
            ring = QColor(self._accent_color)
            ring.setAlpha(int(95 * self._active_t))
            p.setPen(QPen(ring, 1.0))
            p.drawPath(path)

            bar_h = (self.height() - 22.0) * self._active_t
            bar_y = (self.height() - bar_h) / 2.0
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(self._accent_color)
            p.drawRoundedRect(QRectF(4.0, bar_y, 3.2, bar_h), 1.6, 1.6)

        p.end()


class PowerOffIconWidget(QWidget):
    """Minimal vector power emblem with a subtle idle breathing ring."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._phase = 0.0
        self.setFixedSize(56, 56)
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
        # Soft pulsing ambient circle
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(37, 99, 235, int(14 + pulse * 18)))
        p.drawEllipse(QPointF(28.0, 28.0), 22.0 + pulse * 3.0, 22.0 + pulse * 3.0)

        pen = QPen(QColor("#4B6699"), 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(15.0, 16.0, 26.0, 26.0), 130 * 16, 280 * 16)
        p.drawLine(QPointF(28.0, 12.0), QPointF(28.0, 25.0))
        p.end()
