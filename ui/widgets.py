"""
LOQ RGB Controller v1.2.2 — Tactile Hardware-Native Widgets (unslop-crafted):
- AppHeaderWidget: Quiet 56px Storm Grey top bar with a flat 4-zone hardware mark, solid
  wordmark, live connection status dot + plain text, crisp refresh button, quiet mono version,
  and a clean 1px hairline divider (zero blobs, zero neon rails, zero looping sparks).
- KeyboardVisualizerWidget (Hero Moment): Authentic miniature Lenovo LOQ 15IRX9 matte deck
  with realistic 4-zone keycap rows (F-row, QWERTY, Spacebar, Arrows, Numpad), true key-well
  RGB light bleed, and top 24-zone LED strip.
- SlidingSegmentBar: Tactile segmented control with off-white active pill and 180ms OutCubic glide.
- AnimatedToggleSwitch: Crisp 36x20 toggle switch (160ms OutCubic, single cobalt accent).
- ModeTileWidget: Quiet neutral card with 140ms hover step, subtle top highlight & cobalt edge
  when active, zero neon glows or radial washes.
- KeycapHintBar: Physical mini keycaps (`Ctrl` `Alt` `Space` / `↑` `↓`) — product signature.
- AnimatedFadeStack: Clean 160ms opacity crossfade for Modes <-> Off transitions.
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
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.hid_driver import RGB, ZoneColors
from core.palettes import PALETTES, sample_palette
from modes import VIRTUAL_ZONE_COUNT
from ui.fx import paint_mode_signature_fx, prefers_reduced_motion
from ui.theme import (
    ACCENT,
    BG_DEEPEST,
    BG_TILE,
    BG_TILE_ACTIVE,
    BG_TILE_HOVER,
    BG_WINDOW,
    PRIMARY_FILL,
    PRIMARY_INK,
    SEMANTIC_OK,
    SEMANTIC_WARN,
    STAR_ACTIVE,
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


def make_star_icon(filled: bool, color: str = TEXT_MUTED, size: int = 16) -> QIcon:
    """Consistent 16px, 1.5px-stroke geometric star icon."""
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    cx = size / 2.0
    cy = size / 2.0
    r_outer = size * 0.42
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
        p.setPen(QPen(col, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPolygon(poly)
    p.end()
    return QIcon(pix)


class AnimatedFadeStack(QStackedWidget):
    """QStackedWidget with subtle 160ms OutCubic opacity transition."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._anim: QPropertyAnimation | None = None
        self._anim_widget: QWidget | None = None

    def setCurrentIndex(self, index: int) -> None:
        if index == self.currentIndex():
            return
        if self._anim is not None:
            try:
                self._anim.finished.disconnect()
            except (RuntimeError, TypeError):
                pass
            self._anim.stop()
            self._anim.deleteLater()
            self._anim = None
        if self._anim_widget is not None:
            self._anim_widget.setGraphicsEffect(None)
            self._anim_widget = None

        super().setCurrentIndex(index)
        w = self.currentWidget()
        if w is not None and self.isVisible():
            eff = QGraphicsOpacityEffect(w)
            w.setGraphicsEffect(eff)
            eff.setOpacity(0.25)
            anim = QPropertyAnimation(eff, b"opacity", self)
            anim.setDuration(160)
            anim.setStartValue(0.25)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)

            def _cleanup(widget: QWidget = w, finished_anim: QPropertyAnimation = anim) -> None:
                if self._anim is finished_anim:
                    self._anim = None
                    self._anim_widget = None
                widget.setGraphicsEffect(None)
                finished_anim.deleteLater()

            anim.finished.connect(_cleanup)
            self._anim = anim
            self._anim_widget = w
            anim.start()


class RefreshIconButton(QPushButton):
    """32px quiet icon button (stroke 1.5px) that rotates 360deg only when clicked."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._angle = 0.0
        self._hovered = False
        self.setFixedSize(32, 32)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setToolTip("Reconnect HID controller")

        self._spin_anim = QVariantAnimation(self)
        self._spin_anim.setDuration(320)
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

        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        path = QPainterPath()
        path.addRoundedRect(rect, 8.0, 8.0)
        p.fillPath(path, QColor(BG_TILE_HOVER if self._hovered else BG_TILE))
        p.setPen(QPen(QColor(238, 240, 244, 34 if self._hovered else 20), 1.0))
        p.drawPath(path)

        p.translate(self.width() / 2.0, self.height() / 2.0)
        p.rotate(self._angle)

        col = QColor(TEXT_PRIMARY if self._hovered else TEXT_SECONDARY)
        p.setPen(QPen(col, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(-5.5, -5.5, 11.0, 11.0), 45 * 16, 275 * 16)

        tip = QPointF(4.0, -4.0)
        p.drawLine(tip, QPointF(tip.x() - 2.8, tip.y() - 0.5))
        p.drawLine(tip, QPointF(tip.x() - 0.3, tip.y() + 2.8))
        p.end()


class AnimatedNumberLabel(QLabel):
    """Tabular monospace metric label that smoothly tweens integer values (e.g. 25% -> 100%, 15 -> 60 FPS)."""

    def __init__(self, initial_value: int, suffix: str = "", parent: QWidget | None = None) -> None:
        super().__init__(f"{int(initial_value)}{suffix}", parent)
        self._value = int(initial_value)
        self._suffix = suffix
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(180)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_step)

    def _on_step(self, val: float) -> None:
        self._value = int(round(float(val)))
        self.setText(f"{self._value}{self._suffix}")

    def set_numeric_value(self, target: int, suffix: str | None = None, animate: bool = True) -> None:
        if suffix is not None:
            self._suffix = suffix
        target = int(target)
        if not animate or not self.isVisible() or target == self._value:
            self._anim.stop()
            self._value = target
            self.setText(f"{self._value}{self._suffix}")
            return
        self._anim.stop()
        self._anim.setStartValue(float(self._value))
        self._anim.setEndValue(float(target))
        self._anim.start()

    def set_static_text(self, text: str) -> None:
        self._anim.stop()
        self.setText(text)


class LiveStatusIndicator(QWidget):
    """Quiet hardware status dot + plain text; pulses purposefully ONLY while actively searching."""

    def __init__(self, fonts: LoadedFonts, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._fonts = fonts
        self._text = "Searching"
        self._connected = False
        self._dot_color = QColor(SEMANTIC_WARN)
        self._phase = 0.0
        self._confirm_t = 0.0
        self.setFixedHeight(32)
        self._update_width()

        self._confirm_anim = QVariantAnimation(self)
        self._confirm_anim.setDuration(260)
        self._confirm_anim.setStartValue(0.0)
        self._confirm_anim.setEndValue(1.0)
        self._confirm_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._confirm_anim.valueChanged.connect(self._on_confirm_t)
        self._confirm_anim.finished.connect(self._clear_confirm)

        self._search_timer = QTimer(self)
        self._search_timer.setInterval(50)
        self._search_timer.timeout.connect(self._tick)

    def _sync_search_timer(self) -> None:
        win = self.window()
        should_run = (
            (not self._connected)
            and self.isVisible()
            and (win is None or not win.isMinimized())
        )
        if should_run:
            if not self._search_timer.isActive():
                self._search_timer.start()
        elif self._search_timer.isActive():
            self._search_timer.stop()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._sync_search_timer()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        if self._search_timer.isActive():
            self._search_timer.stop()

    def _on_confirm_t(self, val: float) -> None:
        self._confirm_t = float(val)
        self.update()

    def _clear_confirm(self) -> None:
        self._confirm_t = 0.0
        self.update()

    def trigger_confirm_pulse(self) -> None:
        """Brief green confirmation pulse on the connected LED when a change is applied."""
        if not self._connected or not self.isVisible():
            return
        self._confirm_anim.stop()
        self._confirm_anim.start()

    def _tick(self) -> None:
        if self._connected or not self.isVisible():
            return
        self._phase = (self._phase + 0.14) % math.tau
        self.update()

    @staticmethod
    def _short_device_text(label: str) -> str:
        """Extract a concise hardware badge label without falsely hardcoding one ITE model."""
        if not label:
            return "ITE HID"
        if "8295" in label:
            return "ITE 8295"
        import re
        m = re.search(r"ITE[^()]*\((\w+)\)", label, re.IGNORECASE)
        if m:
            return f"ITE {m.group(1)}"
        m_pid = re.search(r"PID:(0x[0-9A-Fa-f]+)", label)
        if m_pid:
            return f"ITE {m_pid.group(1)}"
        return "ITE HID"

    def set_state(self, connected: bool, label: str, error: str) -> None:
        self._connected = bool(connected)
        if connected:
            self._text = self._short_device_text(label)
            self._dot_color = QColor(SEMANTIC_OK)
            self.setToolTip(f"Connected: {label}")
        else:
            self._text = "Reconnecting"
            self._dot_color = QColor(SEMANTIC_WARN)
            self.setToolTip(error or "Searching for VID 0x048D HID controller")
        self._sync_search_timer()
        self._update_width()
        self.update()

    def _update_width(self) -> None:
        f = QFont(self._fonts.mono_family)
        f.setPixelSize(12)
        f.setWeight(QFont.Weight.Medium)
        fm = QFontMetricsF(f)
        self.setFixedWidth(int(fm.horizontalAdvance(self._text)) + 24)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        cy = self.height() / 2.0
        p.setPen(Qt.PenStyle.NoPen)
        if not self._connected:
            pulse = 0.45 + 0.55 * (0.5 + 0.5 * math.sin(self._phase))
            dot_col = QColor(self._dot_color)
            dot_col.setAlpha(int(255 * pulse))
            p.setBrush(dot_col)
        else:
            if 0.0 < self._confirm_t < 1.0:
                ring_r = 3.5 + 5.5 * self._confirm_t
                ring_col = QColor(self._dot_color)
                ring_col.setAlpha(int(175 * (1.0 - self._confirm_t)))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(ring_col, 1.4))
                p.drawEllipse(QPointF(6.0, cy), ring_r, ring_r)
                p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(self._dot_color)
        p.drawEllipse(QPointF(6.0, cy), 3.5, 3.5)

        f = QFont(self._fonts.mono_family)
        f.setPixelSize(12)
        f.setWeight(QFont.Weight.Medium)
        p.setFont(f)
        p.setPen(QColor(TEXT_SECONDARY))
        p.drawText(
            QRectF(16.0, 0.0, self.width() - 16.0, self.height()),
            Qt.AlignmentFlag.AlignVCenter,
            self._text,
        )
        p.end()


class AppHeaderWidget(QWidget):
    """
    Quiet 56px matte Storm Grey top header:
    - Left: Flat 4-zone hardware mark + solid primary wordmark "LOQ RGB" + muted "4-Zone Controller"
    - Right: Quiet live status dot + "ITE 8295", 32px refresh icon button, quiet mono version text
    - Bottom: Clean 1px hairline divider (no neon rails or looping sparks)
    """

    reconnect_clicked = Signal()
    update_clicked = Signal(str)
    check_update_clicked = Signal()

    _BTN_UPDATE_IDLE_STYLE = (
        "QPushButton {{ background-color: rgba(238, 240, 244, 0.06); color: {fg}; "
        "border: 1px solid rgba(238, 240, 244, 0.14); border-radius: 6px; "
        "padding: 0px 10px; font-family: '{mono}', 'Consolas', monospace; "
        "font-size: 11px; font-weight: 500; }}"
        "QPushButton:hover {{ background-color: rgba(238, 240, 244, 0.12); color: {hover_fg}; }}"
        "QPushButton:disabled {{ color: {fg}; }}"
    )
    _BTN_UPDATE_READY_STYLE = (
        "QPushButton {{ background-color: rgba(59, 130, 246, 0.16); color: #93C5FD; "
        "border: 1px solid rgba(59, 130, 246, 0.35); border-radius: 6px; "
        "padding: 0px 10px; font-family: '{mono}', 'Consolas', monospace; "
        "font-size: 11px; font-weight: 600; }}"
        "QPushButton:hover {{ background-color: rgba(59, 130, 246, 0.26); color: #DBEAFE; }}"
    )

    def __init__(self, fonts: LoadedFonts, version: str = "v2.0.0", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._fonts = fonts
        self._version = version
        self._subtitle = "4-Zone Controller"
        self._update_url = ""
        self._zones: ZoneColors = ((0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0))
        self.setFixedHeight(56)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(20, 0, 20, 0)
        lay.setSpacing(12)
        lay.addStretch(1)

        self._idle_btn_style = self._BTN_UPDATE_IDLE_STYLE.format(
            fg=TEXT_SECONDARY, hover_fg=TEXT_PRIMARY, mono=fonts.mono_family
        )
        self._ready_btn_style = self._BTN_UPDATE_READY_STYLE.format(mono=fonts.mono_family)

        self.btn_update = QPushButton("Check Update")
        self.btn_update.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_update.setFixedHeight(26)
        self.btn_update.setToolTip("Check GitHub Releases for updates")
        self.btn_update.setStyleSheet(self._idle_btn_style)
        self.btn_update.clicked.connect(self._on_update_clicked)
        lay.addWidget(self.btn_update)

        self._update_reset_timer = QTimer(self)
        self._update_reset_timer.setSingleShot(True)
        self._update_reset_timer.timeout.connect(self._reset_update_button)

        self.status_indicator = LiveStatusIndicator(fonts, self)
        lay.addWidget(self.status_indicator)

        self.btn_reconnect = RefreshIconButton(self)
        self.btn_reconnect.clicked.connect(self.reconnect_clicked.emit)
        lay.addWidget(self.btn_reconnect)

        self.lbl_version = QLabel(version)
        self.lbl_version.setStyleSheet(
            f"color: {TEXT_MUTED}; background: transparent; border: none;"
            f"font-family: '{fonts.mono_family}', 'Consolas', monospace;"
            f"font-size: 12px; font-weight: 400;"
        )
        lay.addWidget(self.lbl_version)

    def _on_update_clicked(self) -> None:
        if self._update_url:
            self.update_clicked.emit(self._update_url)
        else:
            self.check_update_clicked.emit()

    def _reset_update_button(self) -> None:
        if self._update_url:
            return
        self.btn_update.setStyleSheet(self._idle_btn_style)
        self.btn_update.setText("Check Update")
        self.btn_update.setToolTip("Check GitHub Releases for updates")
        self.btn_update.setEnabled(True)

    def set_update_available(self, version: str, release_url: str) -> None:
        """Highlight the header pill when a newer GitHub Release is available."""
        self._update_reset_timer.stop()
        self._update_url = release_url
        self.btn_update.setStyleSheet(self._ready_btn_style)
        self.btn_update.setText(f"Update {version}")
        self.btn_update.setToolTip(f"New release {version} available — click to update")
        self.btn_update.setEnabled(True)
        self.btn_update.setVisible(True)

    def set_update_status(self, text: str, enabled: bool = False) -> None:
        """Update the header pill during in-app download/verification/install."""
        self._update_reset_timer.stop()
        self.btn_update.setText(text)
        self.btn_update.setEnabled(enabled)
        self.btn_update.setVisible(True)

    def set_check_feedback(self, text: str, reset_after_ms: int = 0) -> None:
        """Show brief manual check state on the header update pill."""
        self._update_reset_timer.stop()
        if not self._update_url:
            self.btn_update.setStyleSheet(self._idle_btn_style)
        self.btn_update.setText(text)
        self.btn_update.setEnabled(False if reset_after_ms == 0 else True)
        if reset_after_ms > 0:
            self._update_reset_timer.start(int(reset_after_ms))

    def set_zones(self, zones: ZoneColors) -> None:
        if zones != self._zones:
            self._zones = zones
            self.update()

    def set_zone_count(self, zone_count: int) -> None:
        subtitle = f"{int(zone_count)}-Zone Controller"
        if subtitle != self._subtitle:
            self._subtitle = subtitle
            self.update()

    def set_connection_state(self, connected: bool, label: str, error: str) -> None:
        self.status_indicator.set_state(connected, label, error)

    def trigger_confirm_pulse(self) -> None:
        self.status_indicator.trigger_confirm_pulse()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        w = float(self.width())
        h = float(self.height())
        p.fillRect(QRectF(0.0, 0.0, w, h), QColor(BG_WINDOW))

        # Flat geometric 4-zone hardware mark with live energy-reactive LED bars
        mark_x = 20.0
        mark_y = 16.0
        mark_rect = QRectF(mark_x, mark_y, 32.0, 24.0)
        mpath = QPainterPath()
        mpath.addRoundedRect(mark_rect, 6.0, 6.0)
        p.fillPath(mpath, QColor(BG_DEEPEST))
        p.setPen(QPen(QColor(238, 240, 244, 24), 1.0))
        p.drawPath(mpath)

        bar_w = 5.0
        bar_gap = 2.0
        sx = mark_x + 3.0
        lit = any((r + g + b) > 0 for r, g, b in self._zones)
        for i, (r, g, b) in enumerate(self._zones):
            lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
            bar_h = 6.0 + lum * 8.0 if (r + g + b) > 0 else 8.0
            by = mark_y + (24.0 - bar_h) / 2.0
            col = QColor(r, g, b) if (r + g + b) > 0 else QColor("#333640")
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(sx + i * (bar_w + bar_gap), by, bar_w, bar_h), 1.5, 1.5)

        # Solid primary wordmark "LOQ RGB" (weight 600, no gradient wordmark)
        word_font = QFont(self._fonts.ui_family)
        word_font.setPixelSize(16)
        word_font.setWeight(QFont.Weight.DemiBold)
        p.setFont(word_font)
        p.setPen(QColor(TEXT_PRIMARY))
        p.drawText(QPointF(64.0, 33.5), "LOQ RGB")

        fm = QFontMetricsF(word_font)
        sub_x = 64.0 + fm.horizontalAdvance("LOQ RGB") + 12.0
        p.setPen(QPen(QColor(238, 240, 244, 24), 1.0))
        p.drawLine(QPointF(sub_x, 20.0), QPointF(sub_x, 36.0))

        sub_font = QFont(self._fonts.ui_family)
        sub_font.setPixelSize(12)
        sub_font.setWeight(QFont.Weight.Normal)
        p.setFont(sub_font)
        p.setPen(QColor(TEXT_MUTED))
        p.drawText(QPointF(sub_x + 12.0, 32.0), self._subtitle)

        # Quiet 1px hairline with subtle live 4-zone reflection centered along the bottom edge
        p.fillRect(QRectF(0.0, h - 1.0, w, 1.0), QColor(238, 240, 244, 20))
        if lit:
            rail_grad = QLinearGradient(20.0, 0.0, w - 20.0, 0.0)
            rail_grad.setColorAt(0.0, QColor(self._zones[0][0], self._zones[0][1], self._zones[0][2], 0))
            rail_grad.setColorAt(0.18, QColor(self._zones[0][0], self._zones[0][1], self._zones[0][2], 140))
            rail_grad.setColorAt(0.42, QColor(self._zones[1][0], self._zones[1][1], self._zones[1][2], 165))
            rail_grad.setColorAt(0.62, QColor(self._zones[2][0], self._zones[2][1], self._zones[2][2], 165))
            rail_grad.setColorAt(0.84, QColor(self._zones[3][0], self._zones[3][1], self._zones[3][2], 140))
            rail_grad.setColorAt(1.0, QColor(self._zones[3][0], self._zones[3][1], self._zones[3][2], 0))
            p.fillRect(QRectF(20.0, h - 1.5, max(0.0, w - 40.0), 1.5), rail_grad)
        p.end()


class AnimatedPaletteButton(QPushButton):
    """
    Living color palette swatch button:
    - Displays the palette's real multi-color spectrum cleanly inside an 8px Storm Grey frame
    - Gently flows the spectrum horizontally when selected or hovered (pauses when hidden)
    - Tactile click ripple & smooth hover brighten
    """

    def __init__(self, palette_name: str, fonts: LoadedFonts, parent: QWidget | None = None) -> None:
        super().__init__(palette_name, parent)
        self.palette_name = palette_name
        self._fonts = fonts
        self._colors = PALETTES.get(palette_name, [(59, 130, 246), (76, 195, 138)])
        self._phase = 0.0
        self._hover_t = 0.0
        self._press_t = 0.0
        self._shimmer_t = 0.0
        self._hovered = False
        self._mouse_pos = QPointF(-100.0, -100.0)

        self.setCheckable(True)
        self.setMouseTracking(True)
        self.setFixedHeight(32)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))

        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(150)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(self._on_hover_t)

        self._press_anim = QVariantAnimation(self)
        self._press_anim.setDuration(130)
        self._press_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._press_anim.valueChanged.connect(self._on_press_t)

        self._shimmer_anim = QVariantAnimation(self)
        self._shimmer_anim.setDuration(240)
        self._shimmer_anim.setStartValue(0.0)
        self._shimmer_anim.setEndValue(1.0)
        self._shimmer_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._shimmer_anim.valueChanged.connect(self._on_shimmer_t)
        self._shimmer_anim.finished.connect(self._clear_shimmer)

        self._flow_timer = QTimer(self)
        self._flow_timer.setInterval(45)
        self._flow_timer.timeout.connect(self._tick_flow)
        self.toggled.connect(self._sync_flow_timer)

    def _sync_flow_timer(self, *_args) -> None:
        if not hasattr(self, "_flow_timer"):
            return
        win = self.window()
        should_run = (
            self.isVisible()
            and self.isEnabled()
            and (self.isChecked() or self._hovered)
            and (win is None or not win.isMinimized())
        )
        if should_run:
            if not self._flow_timer.isActive():
                self._flow_timer.start()
        elif self._flow_timer.isActive():
            self._flow_timer.stop()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._sync_flow_timer()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        if self._flow_timer.isActive():
            self._flow_timer.stop()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        self._sync_flow_timer()

    def _on_hover_t(self, val: float) -> None:
        self._hover_t = float(val)
        self.update()

    def _on_press_t(self, val: float) -> None:
        self._press_t = float(val)
        self.update()

    def _on_shimmer_t(self, val: float) -> None:
        self._shimmer_t = float(val)
        self.update()

    def _clear_shimmer(self) -> None:
        self._shimmer_t = 0.0
        self.update()

    def mouseMoveEvent(self, event) -> None:
        self._mouse_pos = event.position()
        if self._hovered:
            self.update()
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_anim.stop()
            self._press_anim.setStartValue(self._press_t)
            self._press_anim.setEndValue(1.0)
            self._press_anim.start()
            self._shimmer_anim.stop()
            self._shimmer_anim.start()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._press_anim.stop()
        self._press_anim.setStartValue(self._press_t)
        self._press_anim.setEndValue(0.0)
        self._press_anim.start()
        super().mouseReleaseEvent(event)

    def _tick_flow(self) -> None:
        if not self.isVisible() or not self.isEnabled():
            return
        if self.isChecked() or self._hovered:
            speed = 0.018 if self._hovered else 0.008
            self._phase = (self._phase + speed) % 1.0
            self.update()

    def enterEvent(self, event) -> None:
        self._hovered = True
        self._sync_flow_timer()
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_t)
        self._hover_anim.setEndValue(1.0)
        self._hover_anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self._sync_flow_timer()
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_t)
        self._hover_anim.setEndValue(0.0)
        self._hover_anim.start()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        w = float(self.width())
        h = float(self.height())
        if self._press_t > 0.01:
            scale = 1.0 - 0.04 * self._press_t
            p.translate(w / 2.0, h / 2.0)
            p.scale(scale, scale)
            p.translate(-w / 2.0, -h / 2.0)
        rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        path = QPainterPath()
        path.addRoundedRect(rect, 8.0, 8.0)

        enabled = self.isEnabled()
        checked = self.isChecked()

        # Dark matte backing for consistent contrast
        p.fillPath(path, QColor("#1D1F25"))

        # Flowing multi-stop spectrum gradient sampled cyclically from the palette
        alpha = 42 if not enabled else int(95 + self._hover_t * 45 + (55 if checked else 0))
        grad = QLinearGradient(0.0, 0.0, w, 0.0)
        steps = 6
        for i in range(steps + 1):
            t = i / float(steps)
            r, g, b = sample_palette(self._colors, (t + self._phase) % 1.0)
            grad.setColorAt(t, QColor(r, g, b, min(210, alpha)))
        p.fillPath(path, grad)

        # Crisp bottom 2.5px vivid spectrum accent ribbon + cursor proximity sheen + click shimmer
        if enabled:
            p.save()
            p.setClipPath(path)
            if self._hover_t > 0.05:
                sheen = QRadialGradient(self._mouse_pos, max(w, h) * 0.55)
                sheen.setColorAt(0.0, QColor(255, 255, 255, int(34 * self._hover_t)))
                sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
                p.fillRect(rect, sheen)
            if 0.0 < self._shimmer_t < 1.0:
                sx = -w * 0.35 + self._shimmer_t * (w * 1.7)
                sg = QLinearGradient(sx - 28.0, 0.0, sx + 28.0, 0.0)
                sa = int(120 * (1.0 - self._shimmer_t))
                sg.setColorAt(0.0, QColor(255, 255, 255, 0))
                sg.setColorAt(0.5, QColor(255, 255, 255, sa))
                sg.setColorAt(1.0, QColor(255, 255, 255, 0))
                p.fillRect(rect, sg)
            bar_grad = QLinearGradient(0.0, 0.0, w, 0.0)
            for i in range(steps + 1):
                t = i / float(steps)
                r, g, b = sample_palette(self._colors, (t + self._phase) % 1.0)
                bar_grad.setColorAt(t, QColor(r, g, b, 235 if checked else 170))
            p.fillRect(QRectF(0.0, h - 2.5, w, 2.5), bar_grad)
            p.restore()

        # Crisp border: off-white when selected, subtle hairline otherwise
        if checked and enabled:
            p.setPen(QPen(QColor(PRIMARY_FILL), 1.5))
        elif self._hover_t > 0.05 and enabled:
            p.setPen(QPen(QColor(238, 240, 244, int(35 + self._hover_t * 60)), 1.0))
        else:
            p.setPen(QPen(QColor(238, 240, 244, 22), 1.0))
        p.drawPath(path)

        f = QFont(self._fonts.ui_family)
        f.setPixelSize(12)
        f.setWeight(QFont.Weight.DemiBold if checked else QFont.Weight.Medium)
        p.setFont(f)
        p.setPen(QColor("#FFFFFF" if (checked and enabled) else (TEXT_PRIMARY if enabled else TEXT_MUTED)))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.palette_name)
        p.end()


class SlidingSegmentBar(QWidget):
    """
    Tactile segmented control on a 4px grid:
    - Recessed track (#131417) with 8px radius, 4px inset padding -> 6px inner active tab
    - Matte off-white active tab (#ECEEF2) with dark ink (#131417) for crisp contrast
    - Single 180ms OutCubic slide transition
    """

    selection_changed = Signal(object)

    def __init__(
        self,
        items: list[tuple[object, str]],
        fonts: LoadedFonts,
        height: int = 36,
        font_size: int = 12,
        use_mono: bool = False,
        off_key: object = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._items = list(items)
        self._fonts = fonts
        self._font_size = int(font_size)
        self._use_mono = use_mono
        self._off_key = off_key

        self._selected_index = 0
        self._hovered_index = -1
        self._indicator_pos = 0.0
        self._enabled = True

        self.setFixedHeight(height)
        self.setMouseTracking(True)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(180)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim_value)

    def set_bar_metrics(self, height: int, font_size: int) -> None:
        self._font_size = int(font_size)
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
        outer_r = 8.0
        inner_r = 5.0  # Nested radius: 8 - 3 = 5 (>= 4)

        track = QPainterPath()
        track.addRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), outer_r, outer_r)
        p.fillPath(track, QColor(BG_DEEPEST))
        p.setPen(QPen(QColor(238, 240, 244, 20), 1.0))
        p.drawPath(track)

        inner_w = max(1.0, w - pad * 2.0)
        seg_w = inner_w / n
        pill_h = h - pad * 2.0

        # Subtle neutral hover tint
        if self._enabled and 0 <= self._hovered_index < n and self._hovered_index != self._selected_index:
            hx = pad + self._hovered_index * seg_w
            hpath = QPainterPath()
            hpath.addRoundedRect(QRectF(hx + 1.0, pad, seg_w - 2.0, pill_h), inner_r, inner_r)
            p.fillPath(hpath, QColor(238, 240, 244, 14))

        # Sliding active segment (matte off-white or muted graphite for Off/Disabled)
        # Subtle elastic mid-glide stretch during transitions
        active_key = self._items[self._selected_index][0]
        frac = abs(self._indicator_pos - round(self._indicator_pos))
        stretch = math.sin(min(0.5, frac) * math.pi * 2.0) * min(6.0, seg_w * 0.12)
        px = pad + self._indicator_pos * seg_w - stretch * 0.5
        pill_rect = QRectF(
            max(pad, px),
            pad,
            min(inner_w, seg_w + stretch),
            pill_h,
        )
        ppath = QPainterPath()
        ppath.addRoundedRect(pill_rect, inner_r, inner_r)

        is_off = self._off_key is not None and active_key == self._off_key
        if not self._enabled:
            p.fillPath(ppath, QColor("#25272D"))
        elif is_off:
            p.fillPath(ppath, QColor("#363942"))
        else:
            p.fillPath(ppath, QColor(PRIMARY_FILL))

        fam = self._fonts.mono_family if self._use_mono else self._fonts.ui_family
        f = QFont(fam)
        f.setPixelSize(self._font_size)

        for idx, (_key, text) in enumerate(self._items):
            rx = pad + idx * seg_w
            r = QRectF(rx, 0.0, seg_w, h)
            is_sel = idx == self._selected_index
            f.setWeight(QFont.Weight.DemiBold if (is_sel and self._enabled) else QFont.Weight.Medium)
            p.setFont(f)

            if not self._enabled:
                col = QColor("#545864")
            elif is_sel:
                col = QColor(TEXT_PRIMARY if is_off else PRIMARY_INK)
            elif idx == self._hovered_index:
                col = QColor(TEXT_PRIMARY)
            else:
                col = QColor(TEXT_SECONDARY)
            p.setPen(col)
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, text)

        p.end()


class AnimatedToggleSwitch(QWidget):
    """Tactile 36x20 pill toggle switch using the single cobalt accent when enabled."""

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
        lay.setSpacing(8)

        self._label = QLabel(label)
        self._label.setStyleSheet(
            f"color: {TEXT_PRIMARY}; font-size: 13px; font-weight: 400; background: transparent;"
        )
        lay.addWidget(self._label)
        lay.addStretch(1)
        lay.addSpacing(44)

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)

    def _on_anim(self, val: float) -> None:
        self._pos = float(val)
        self.update()

    def text(self) -> str:
        return self._label.text()

    def setText(self, text: str) -> None:
        self._label.setText(text)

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

        off_col = QColor("#343741" if self._hovered else "#2C2F38")
        on_col = QColor(ACCENT)
        track_col = _lerp_color(off_col, on_col, self._pos)

        path = QPainterPath()
        path.addRoundedRect(QRectF(tx, ty, tw, th), th / 2.0, th / 2.0)
        p.fillPath(path, track_col)

        thumb_d = 14.0
        margin = 3.0
        # Subtle elastic horizontal stretch mid-glide (peaks at pos=0.5)
        stretch = 3.6 * math.sin(max(0.0, min(1.0, self._pos)) * math.pi)
        thumb_w = thumb_d + stretch
        thumb_x = tx + margin + self._pos * (tw - thumb_w - margin * 2.0)
        thumb_y = ty + margin
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(PRIMARY_FILL))
        p.drawRoundedRect(QRectF(thumb_x, thumb_y, thumb_w, thumb_d), thumb_d / 2.0, thumb_d / 2.0)
        p.end()


class KeyboardVisualizerWidget(QWidget):
    """
    Hero Product Moment — Miniature Lenovo LOQ 15IRX9 Matte Hardware Keyboard Deck:
    - Real physical laptop chassis bezel (#131417) with subtle metallic top highlight
    - 24-zone virtual LED bar cleanly recessed along the top
    - Authentic 4-zone keycap rows (Function row, QWERTY + Backspace/Enter, Shifts + wide
      Spacebar, dedicated Arrow cluster + Numpad in Zone 4) painted as matte dark keycaps
      with real RGB light bleeding softly through the key-well gaps!
    """

    zone_clicked = Signal(int)

    def __init__(self, fonts: LoadedFonts, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._fonts = fonts
        self._zones: ZoneColors = ((0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0))
        self._virtual_zones: tuple[RGB, ...] = tuple((0, 0, 0) for _ in range(VIRTUAL_ZONE_COUNT))
        self._interactive: bool = False
        self._hovered_zone: int = -1
        self._hover_alpha: float = 0.0
        self._sweep_pos: float = -1.0
        self._zone_rects: list[QRectF] = []
        self.setFixedHeight(104)
        self.setMouseTracking(True)

        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(140)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(self._on_hover_alpha)

        self._sweep_anim = QVariantAnimation(self)
        self._sweep_anim.setDuration(280)
        self._sweep_anim.setStartValue(-0.2)
        self._sweep_anim.setEndValue(1.25)
        self._sweep_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._sweep_anim.valueChanged.connect(self._on_sweep)
        self._sweep_anim.finished.connect(self._clear_sweep)

    def _on_hover_alpha(self, val: float) -> None:
        self._hover_alpha = float(val)
        self.update()

    def _on_sweep(self, val: float) -> None:
        self._sweep_pos = float(val)
        self.update()

    def _clear_sweep(self) -> None:
        self._sweep_pos = -1.0
        self.update()

    def trigger_feedback_sweep(self) -> None:
        """Subtle 280ms light sweep across the LOQ deck when switching modes or profiles."""
        if not self.isVisible():
            return
        self._sweep_anim.stop()
        self._sweep_anim.start()

    def set_visualizer_height(self, height: int) -> None:
        self.setFixedHeight(max(96, min(144, int(height))))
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
        pad_x = 12.0
        pad_top = 22.0
        pad_bottom = 22.0
        gap = 4.0
        avail_w = max(120.0, w - pad_x * 2 - gap * 3)
        # Authentic LOQ 15IRX9 proportions: Z1..Z3 main alpha deck, Z4 arrows + numpad
        weights = (0.26, 0.27, 0.25, 0.22)
        rects: list[QRectF] = []
        cx = pad_x
        zone_h = max(48.0, h - pad_top - pad_bottom)
        for wt in weights:
            zw = avail_w * wt
            rects.append(QRectF(cx, pad_top, zw, zone_h))
            cx += zw + gap
        return rects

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
            self._hover_anim.stop()
            self._hover_anim.setStartValue(self._hover_alpha)
            self._hover_anim.setEndValue(1.0 if hovered >= 0 else 0.0)
            self._hover_anim.start()

    def leaveEvent(self, event) -> None:
        if self._hovered_zone != -1:
            self._hovered_zone = -1
            self.setCursor(QCursor(Qt.CursorShape.ArrowCursor))
            self._hover_anim.stop()
            self._hover_anim.setStartValue(self._hover_alpha)
            self._hover_anim.setEndValue(0.0)
            self._hover_anim.start()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if self._interactive and event.button() == Qt.MouseButton.LeftButton:
            pos = event.position()
            for i, rect in enumerate(self._zone_rects):
                if rect.contains(pos):
                    self.zone_clicked.emit(i)
                    return
        super().mousePressEvent(event)

    def _draw_keycap_row(
        self,
        p: QPainter,
        x: float,
        y: float,
        w: float,
        h: float,
        ratios: tuple[float, ...],
        gap: float,
        rgb: RGB,
        lit: bool,
    ) -> None:
        total = sum(ratios)
        usable_w = max(4.0, w - gap * (len(ratios) - 1))
        cx = x
        r, g, b = rgb
        for ratio in ratios:
            kw = usable_w * (ratio / total)
            kr = QRectF(cx, y, max(2.0, kw), max(2.0, h))
            kpath = QPainterPath()
            kpath.addRoundedRect(kr, 2.0, 2.0)

            # Matte dark Storm Grey keycap surface (light bleeds cleanly around edges!)
            p.fillPath(kpath, QColor("#1B1C21"))
            # Subtle top material bevel + faint legend bar tinted by live LED color
            p.fillRect(QRectF(kr.left() + 1.0, kr.top(), max(0.0, kr.width() - 2.0), 1.0), QColor(255, 255, 255, 16))
            if lit and kw >= 6.0:
                leg_w = min(kw * 0.42, 8.0)
                leg_x = kr.center().x() - leg_w / 2.0
                leg_y = kr.center().y() - 0.7
                p.fillRect(QRectF(leg_x, leg_y, leg_w, 1.4), QColor(r, g, b, 195))

            cx += kw + gap

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())

        # Matte anodized LOQ deck housing
        outer = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        chassis = QPainterPath()
        chassis.addRoundedRect(outer, 8.0, 8.0)
        deck_grad = QLinearGradient(0.0, 0.0, 0.0, h)
        deck_grad.setColorAt(0.0, QColor("#16171B"))
        deck_grad.setColorAt(1.0, QColor("#111215"))
        p.fillPath(chassis, deck_grad)

        # Subtle live-synced ambient hairline around the preview deck
        avg_r = sum(z[0] for z in self._zones) // 4
        avg_g = sum(z[1] for z in self._zones) // 4
        avg_b = sum(z[2] for z in self._zones) // 4
        if (avg_r + avg_g + avg_b) > 12:
            p.setPen(QPen(QColor(avg_r, avg_g, avg_b, 58), 1.15))
        else:
            p.setPen(QPen(QColor(238, 240, 244, 22), 1.0))
        p.drawPath(chassis)

        # 1. Clean 24-Zone Virtual LED Strip inset along the top edge with soft deck reflection
        pad_x = 12.0
        strip_w = max(60.0, w - pad_x * 2)
        seg_gap = 1.5
        seg_w = max(1.5, (strip_w - seg_gap * (VIRTUAL_ZONE_COUNT - 1)) / VIRTUAL_ZONE_COUNT)
        for i in range(VIRTUAL_ZONE_COUNT):
            vr, vg, vb = self._virtual_zones[i] if i < len(self._virtual_zones) else (0, 0, 0)
            sx = pad_x + i * (seg_w + seg_gap)
            lit_seg = (vr + vg + vb) > 0
            col = QColor(vr, vg, vb) if lit_seg else QColor("#24262D")
            p.setPen(Qt.PenStyle.NoPen)
            if lit_seg:
                p.setBrush(QColor(vr, vg, vb, 48))
                p.drawRoundedRect(QRectF(sx - 1.0, 8.5, seg_w + 2.0, 7.0), 2.5, 2.5)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(sx, 10.0, seg_w, 4.0), 1.5, 1.5)

        # 2. Four realistic LOQ 15IRX9 backlit keyboard zones
        self._zone_rects = self._compute_zone_rects()
        labels = ("Z1", "Z2", "Z3", "Z4")

        # Keycap row proportions per LOQ zone (5 authentic rows: F-row, Num, QWERTY, ASDF, Bottom)
        zone_rows: tuple[tuple[tuple[float, ...], ...], ...] = (
            # Z1: Left (Esc/F1-F4, 1-4, Tab+QWER, Caps+ASDF, LShift+ZXCV)
            (
                (1.0, 1.0, 1.0, 1.0, 1.0),
                (1.0, 1.0, 1.0, 1.0, 1.0),
                (1.4, 1.0, 1.0, 1.0, 1.0),
                (1.6, 1.0, 1.0, 1.0, 1.0),
                (1.3, 1.0, 1.0, 1.7),
            ),
            # Z2: Center-left (F5-F8, 5-8, TYUI, GHJK, Spacebar)
            (
                (1.0, 1.0, 1.0, 1.0, 1.0),
                (1.0, 1.0, 1.0, 1.0, 1.0),
                (1.0, 1.0, 1.0, 1.0, 1.0),
                (1.0, 1.0, 1.0, 1.0, 1.0),
                (4.2, 1.0),  # Wide spacebar + Alt
            ),
            # Z3: Center-right (F9-F12, 9-0-=Bksp, OP[], L;'Enter, RShift)
            (
                (1.0, 1.0, 1.0, 1.0, 1.0),
                (1.0, 1.0, 1.0, 1.6),
                (1.0, 1.0, 1.0, 1.5),
                (1.0, 1.0, 1.0, 1.8),
                (1.0, 1.0, 1.0, 1.6),
            ),
            # Z4: Numpad + Arrows cluster
            (
                (1.0, 1.0, 1.0, 1.0),
                (1.0, 1.0, 1.0, 1.0),
                (1.0, 1.0, 1.0, 1.0),
                (1.0, 1.0, 1.0, 1.0),
                (1.0, 1.0, 1.0, 1.0),
            ),
        )

        for i, rect in enumerate(self._zone_rects):
            r, g, b = self._zones[i]
            lit = (r + g + b) > 0

            # Rich realistic key-well RGB light bleed beneath keycaps & across deck bezel
            if lit:
                bleed = QRadialGradient(rect.center(), rect.width() * 1.15)
                bleed.setColorAt(0.0, QColor(r, g, b, 135))
                bleed.setColorAt(0.65, QColor(r, g, b, 45))
                bleed.setColorAt(1.0, QColor(r, g, b, 0))
                p.fillRect(rect.adjusted(-12, -8, 12, 10), bleed)

            zpath = QPainterPath()
            zpath.addRoundedRect(rect, 5.0, 5.0)
            if lit:
                # Bright diffuser backplate visible through keycap gaps
                p.fillPath(zpath, QColor(r, g, b, 235))
            else:
                p.fillPath(zpath, QColor("#0E0F12"))

            # Paint 5 physical rows of matte dark keycaps on top of the backlit diffuser
            p.save()
            p.setClipPath(zpath)
            rows_spec = zone_rows[i]
            row_gap = 2.0
            col_gap = 2.0
            inset = 2.0
            inner_x = rect.left() + inset
            inner_y = rect.top() + inset
            inner_w = rect.width() - inset * 2.0
            inner_h = rect.height() - inset * 2.0

            # Top F-row slightly slimmer than main rows (just like real LOQ laptop!)
            row_weights = (0.72, 1.0, 1.0, 1.0, 1.08)
            total_rw = sum(row_weights)
            avail_h = inner_h - row_gap * (len(rows_spec) - 1)
            ry = inner_y
            for rw, ratios in zip(row_weights, rows_spec):
                rh = avail_h * (rw / total_rw)
                self._draw_keycap_row(p, inner_x, ry, inner_w, rh, ratios, col_gap, (r, g, b), lit)
                ry += rh + row_gap
            p.restore()

            if self._interactive and i == self._hovered_zone and self._hover_alpha > 0.02:
                ring = QColor(PRIMARY_FILL)
                ring.setAlpha(int(240 * self._hover_alpha))
                p.setPen(QPen(ring, 1.5))
                p.drawPath(zpath)

            # Quiet mono zone index below each zone
            lbl_font = QFont(self._fonts.mono_family)
            lbl_font.setPixelSize(11)
            lbl_font.setWeight(QFont.Weight.Medium)
            p.setFont(lbl_font)
            p.setPen(QColor(TEXT_SECONDARY if lit else TEXT_MUTED))
            p.drawText(
                QRectF(rect.left(), rect.bottom() + 4.0, rect.width(), 16.0),
                Qt.AlignmentFlag.AlignCenter,
                labels[i],
            )

        # Purposeful mode/profile-switch confirmation sweep across the deck
        if 0.0 <= self._sweep_pos <= 1.15:
            p.save()
            p.setClipPath(chassis)
            sx = self._sweep_pos * w
            sgrad = QLinearGradient(sx - 44.0, 0.0, sx + 44.0, 0.0)
            sgrad.setColorAt(0.0, QColor(238, 240, 244, 0))
            sgrad.setColorAt(0.5, QColor(238, 240, 244, 34))
            sgrad.setColorAt(1.0, QColor(238, 240, 244, 0))
            p.fillRect(QRectF(sx - 44.0, 0.0, 88.0, h), sgrad)
            p.restore()

        p.end()


def _sample_mode_preview_strip(mode_id: str, t: float) -> tuple[RGB, RGB, RGB, RGB]:
    """
    Lightweight procedural 4-zone miniature preview shown along a ModeTileWidget's bottom edge
    while hovering so each of the 16 modes reveals its actual lighting character interactively!
    """
    out: list[RGB] = []
    for i in range(4):
        u = i / 3.0
        if mode_id == "campfire":
            v = 0.55 + 0.45 * math.sin(t * 7.5 + i * 2.1 + math.sin(t * 3.3 + i))
            out.append((255, int(65 + 135 * v), int(15 * v)))
        elif mode_id == "police_strobe":
            red_on = (t * 2.4) % 1.0 < 0.5
            out.append((255, 20, 20) if (i < 2 and red_on) else ((20, 90, 255) if (i >= 2 and not red_on) else (22, 24, 30)))
        elif mode_id == "matrix_pulse":
            wave = max(0.0, math.sin(t * 4.5 - u * 4.0))
            out.append((int(30 * wave), int(40 + 215 * wave), int(55 * wave)))
        elif mode_id == "lightning_storm":
            bolt = 1.0 if ((t * 1.9 + i * 0.27) % 1.0) > 0.86 else 0.0
            out.append((210, 240, 255) if bolt else (32, 48, 130))
        elif mode_id == "heartbeat":
            p = (t * 1.15) % 1.0
            beat = math.exp(-((p - 0.16) / 0.06) ** 2) + 0.75 * math.exp(-((p - 0.34) / 0.07) ** 2)
            b = min(1.0, 0.15 + beat)
            out.append((int(255 * b), int(48 * b), int(96 * b)))
        elif mode_id == "starlight":
            tw = 0.12 + 0.88 * (0.5 + 0.5 * math.sin(t * 3.6 + i * 2.4)) ** 3
            out.append((int(215 * tw), int(230 * tw), int(255 * tw)))
        elif mode_id == "wpm_heatmap":
            heat = 0.5 + 0.5 * math.sin(t * 1.8 + u * 1.2)
            r = int(20 + 235 * heat)
            g = int(190 * (1.0 - abs(heat - 0.45) * 1.6))
            b = int(220 * (1.0 - heat))
            out.append((max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b))))
        elif mode_id == "breathing_glow":
            br = pow(0.5 - 0.5 * math.cos(t * 2.2), 2.2)
            cr, cg, cb = sample_palette(PALETTES["Cyberpunk"], (t * 0.12) % 1.0)
            out.append((int(cr * br), int(cg * br), int(cb * br)))
        elif mode_id == "cyberpunk_wave":
            out.append(sample_palette(PALETTES["Cyberpunk"], (u * 0.65 - t * 0.45) % 1.0))
        elif mode_id == "aurora_rain":
            w = 0.5 + 0.5 * math.sin(t * 2.2 + u * 3.2)
            out.append((int(30 + 110 * (1.0 - w)), int(160 + 85 * w), int(185 + 60 * (1.0 - w))))
        elif mode_id == "pulse_scanner":
            pos = 1.5 + 1.5 * math.sin(t * 3.8)
            glow = math.exp(-((i - pos) ** 2) / 0.85)
            out.append((int(40 + 200 * glow), int(90 + 145 * glow), int(255 * max(0.25, glow))))
        elif mode_id == "ripple_type":
            rad = (t * 2.4) % 2.4
            glow = math.exp(-((abs(i - 1.5) - rad) ** 2) / 0.45)
            out.append((int(20 + 40 * glow), int(180 * glow), int(255 * glow)))
        elif mode_id == "system_monitor":
            out.append((48, 210, 128) if i < 2 else (130, 110, 255))
        elif mode_id == "screen_ambilight":
            out.append(sample_palette(PALETTES["Vaporwave"], (u * 0.7 + t * 0.25) % 1.0))
        elif mode_id == "glitch_cyber":
            glitch = ((t * 4.5 + i * 0.37) % 1.0) > 0.87
            out.append((0, 245, 255) if glitch else (26, 22, 68))
        elif mode_id == "party_burst":
            out.append(sample_palette(PALETTES["Rainbow"], (math.floor(t * 5.0) * 0.27 + i * 0.23) % 1.0))
        elif mode_id == "meteor_shower":
            head = (t * 4.2) % 5.5
            behind = head - i
            glow = math.exp(-behind / 1.1) if behind >= 0 else math.exp(-(behind * behind) / 0.25)
            cr, cg, cb = sample_palette(PALETTES["Cyberpunk"], (t * 0.15) % 1.0)
            out.append((min(255, int(cr * glow + 90 * (glow ** 3))), min(255, int(cg * glow + 90 * (glow ** 3))), min(255, int(cb * glow + 90 * (glow ** 3)))))
        elif mode_id == "dual_clash":
            p = (t * 0.9) % 1.0
            pos_l = (p / 0.5) * 1.5 if p < 0.5 else 1.5 * (1.0 - (p - 0.5) / 0.5)
            pos_r = 3.0 - pos_l
            gl = math.exp(-((i - pos_l) ** 2) / 0.45)
            gr = math.exp(-((i - pos_r) ** 2) / 0.45)
            flash = math.exp(-((p - 0.5) * 10.0)) if p >= 0.5 else 0.0
            out.append((
                min(255, int(255 * gr + 220 * flash * (1.0 - abs(i - 1.5) * 0.45))),
                min(255, int(210 * gl + 220 * flash * (1.0 - abs(i - 1.5) * 0.45))),
                min(255, int(255 * gl + 200 * gr + 220 * flash * (1.0 - abs(i - 1.5) * 0.45))),
            ))
        elif mode_id == "static":
            out.append(((0, 212, 255), (56, 130, 246), (139, 92, 246), (236, 72, 153))[i])
        else:  # smooth_wave & custom plugins
            out.append(sample_palette(PALETTES["Rainbow"], (u * 0.7 - t * 0.45) % 1.0))
    return (out[0], out[1], out[2], out[3])


class ModeTileWidget(QFrame):
    """
    Interactive Storm Grey mode card with live RGB character:
    - Hovering ANY card animates a crisp 2.5px miniature live preview ribbon of THAT mode
      along the card's bottom edge!
    - The active card shows the real-time 4-zone RGB output synced to the hardware keyboard.
    - Clicking emits a clean radial ripple from the cursor position + tactile 1px press.
    """

    clicked = Signal(str)
    favorite_toggled = Signal(str, bool)
    star_burst_requested = Signal(object)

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
        self._reduced_motion = prefers_reduced_motion()
        self._hovered = False
        self._hover_t = 0.0
        self._active_t = 0.0
        self._press_t = 0.0
        self._star_scale = 1.0
        self._preview_phase = 0.0
        self._mouse_pos = QPointF(-100.0, -100.0)
        self._nudge_vec = QPointF(0.0, 0.0)
        self._nudge_t = 0.0
        self._live_zones: ZoneColors = ((59, 130, 246), (56, 189, 248), (139, 92, 246), (52, 211, 153))

        # Cursor-origin radial click ripple
        self._ripple_pos = QPointF(0.0, 0.0)
        self._ripple_t = 1.0

        self.setObjectName("ModeTile")
        self.setMouseTracking(True)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(64)

        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(160)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(self._on_hover_t)

        self._active_anim = QVariantAnimation(self)
        self._active_anim.setDuration(180)
        self._active_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._active_anim.valueChanged.connect(self._on_active_t)

        self._press_anim = QVariantAnimation(self)
        self._press_anim.setDuration(140)
        self._press_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._press_anim.valueChanged.connect(self._on_press_t)

        self._nudge_anim = QVariantAnimation(self)
        self._nudge_anim.setDuration(220)
        self._nudge_anim.setStartValue(0.0)
        self._nudge_anim.setKeyValueAt(0.32, 1.0)
        self._nudge_anim.setEndValue(0.0)
        self._nudge_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._nudge_anim.valueChanged.connect(self._on_nudge_t)

        self._ripple_anim = QVariantAnimation(self)
        self._ripple_anim.setDuration(420)
        self._ripple_anim.setStartValue(0.0)
        self._ripple_anim.setEndValue(1.0)
        self._ripple_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._ripple_anim.valueChanged.connect(self._on_ripple_t)
        self._ripple_anim.finished.connect(self._clear_ripple)

        # Favorite star spring bounce: 1.0 -> 1.35 -> 0.92 -> 1.0 in 250ms
        self._star_anim = QVariantAnimation(self)
        self._star_anim.setDuration(250)
        self._star_anim.setStartValue(1.0)
        self._star_anim.setKeyValueAt(0.40, 1.35)
        self._star_anim.setKeyValueAt(0.75, 0.92)
        self._star_anim.setEndValue(1.0)
        self._star_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._star_anim.valueChanged.connect(self._on_star_scale)

        # Runs while hovered or active (0% CPU for inactive idle cards!)
        self._hover_preview_timer = QTimer(self)
        self._hover_preview_timer.setInterval(33)  # ~30 FPS silky ambient FX
        self._hover_preview_timer.timeout.connect(self._tick_hover_preview)

        self._main_lay = QVBoxLayout(self)
        self._main_lay.setContentsMargins(16, 12, 12, 12)
        self._main_lay.setSpacing(4)

        top = QHBoxLayout()
        top.setSpacing(8)

        self.lbl_name = QLabel(name)
        self.lbl_name.setObjectName("ModeTileName")
        top.addWidget(self.lbl_name)
        top.addStretch(1)

        self._star_filled = make_star_icon(True, STAR_ACTIVE, 16)
        self._star_empty = make_star_icon(False, TEXT_MUTED, 16)

        self.btn_star = QPushButton()
        self.btn_star.setObjectName("StarButton")
        self.btn_star.setCheckable(True)
        self.btn_star.setChecked(is_favorite)
        self.btn_star.setIcon(self._star_filled if is_favorite else self._star_empty)
        self.btn_star.setIconSize(QSize(16, 16))
        self.btn_star.setFixedSize(20, 20)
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
        avail = max(80, self.width() - 28)
        fm = QFontMetricsF(self.lbl_desc.font())
        elided = fm.elidedText(self._full_desc, Qt.TextElideMode.ElideRight, float(avail))
        self.lbl_desc.setText(elided)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_elided_desc()

    def set_compact_mode(self, expanded: bool) -> None:
        if expanded:
            self.setFixedHeight(72)
            self._main_lay.setContentsMargins(16, 14, 14, 14)
            self._main_lay.setSpacing(4)
            self.lbl_name.setStyleSheet("font-size: 14px; font-weight: 500; background: transparent;")
        else:
            self.setFixedHeight(64)
            self._main_lay.setContentsMargins(16, 12, 12, 12)
            self._main_lay.setSpacing(4)
            self.lbl_name.setStyleSheet("")
        self._update_elided_desc()

    def _on_hover_t(self, val: float) -> None:
        self._hover_t = float(val)
        self.update()

    def _on_active_t(self, val: float) -> None:
        self._active_t = float(val)
        self.update()

    def _on_press_t(self, val: float) -> None:
        self._press_t = float(val)
        self.update()

    def _on_nudge_t(self, val: float) -> None:
        self._nudge_t = float(val)
        self.update()

    def trigger_nudge(self, dx: float, dy: float) -> None:
        """Subtle 1-2px physical micro-nudge away from a clicked neighboring card."""
        if not self.isVisible():
            return
        self._nudge_vec = QPointF(dx, dy)
        self._nudge_anim.stop()
        self._nudge_anim.start()

    def _on_ripple_t(self, val: float) -> None:
        self._ripple_t = float(val)
        self.update()

    def _clear_ripple(self) -> None:
        self._ripple_t = 1.0
        self.update()

    def _tick_hover_preview(self) -> None:
        if (not self._hovered and not self._active) or not self.isVisible():
            self._hover_preview_timer.stop()
            return
        self._preview_phase += 0.033
        self.update()

    def set_live_zones(self, zones: ZoneColors) -> None:
        if zones != self._live_zones:
            self._live_zones = zones
            if self._active or self._active_t > 0.02:
                self.update()

    def _on_star_scale(self, val: float) -> None:
        self._star_scale = float(val)
        sz = max(12, min(20, int(round(16 * self._star_scale))))
        self.btn_star.setIconSize(QSize(sz, sz))

    def _on_star_toggled(self, checked: bool) -> None:
        self.btn_star.setIcon(self._star_filled if checked else self._star_empty)
        self._star_anim.stop()
        self._star_anim.start()
        if checked:
            self.star_burst_requested.emit(self.btn_star.geometry().center())
        self.favorite_toggled.emit(self.mode_id, checked)

    def set_favorite(self, fav: bool) -> None:
        self.btn_star.blockSignals(True)
        self.btn_star.setChecked(fav)
        self.btn_star.setIcon(self._star_filled if fav else self._star_empty)
        self.btn_star.blockSignals(False)

    def set_active(self, active: bool) -> None:
        active = bool(active)
        if self._active == active:
            return
        self._active = active
        if active and self.isVisible() and not self._reduced_motion and not self._hover_preview_timer.isActive():
            self._hover_preview_timer.start()
        elif not active and not self._hovered:
            self._hover_preview_timer.stop()
        if self.isVisible():
            self._active_anim.stop()
            self._active_anim.setStartValue(self._active_t)
            self._active_anim.setEndValue(1.0 if active else 0.0)
            self._active_anim.start()
        else:
            self._active_t = 1.0 if active else 0.0
            self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._active and not self._reduced_motion and not self._hover_preview_timer.isActive():
            self._hover_preview_timer.start()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._hovered = False
        self._hover_t = 0.0
        self._hover_anim.stop()
        if self._hover_preview_timer.isActive():
            self._hover_preview_timer.stop()

    def mouseMoveEvent(self, event) -> None:
        self._mouse_pos = event.position()
        if self._hovered:
            self.update()
        super().mouseMoveEvent(event)

    def enterEvent(self, event) -> None:
        self._hovered = True
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_t)
        self._hover_anim.setEndValue(1.0)
        self._hover_anim.start()
        if not self._hover_preview_timer.isActive():
            self._hover_preview_timer.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        if not self._active:
            self._hover_preview_timer.stop()
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_t)
        self._hover_anim.setEndValue(0.0)
        self._hover_anim.start()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._ripple_pos = event.position()
            self._ripple_anim.stop()
            self._ripple_anim.start()
            self._press_anim.stop()
            self._press_anim.setStartValue(self._press_t)
            self._press_anim.setEndValue(1.0)
            self._press_anim.start()
            self.clicked.emit(self.mode_id)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._press_t > 0.0:
            self._press_anim.stop()
            self._press_anim.setStartValue(self._press_t)
            self._press_anim.setEndValue(0.0)
            self._press_anim.start()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        if self._nudge_t > 0.005:
            p.translate(self._nudge_vec.x() * self._nudge_t, self._nudge_vec.y() * self._nudge_t)
        if self._press_t > 0.005:
            scale = 1.0 - 0.02 * self._press_t
            p.translate(w / 2.0, h / 2.0)
            p.scale(scale, scale)
            p.translate(-w / 2.0, -h / 2.0)
        inset = self._press_t * 0.8
        rect = QRectF(0.5 + inset, 0.5 + inset, w - 1.0 - inset * 2.0, h - 1.0 - inset * 2.0)
        path = QPainterPath()
        path.addRoundedRect(rect, 8.0, 8.0)

        base = _lerp_color(QColor(BG_TILE), QColor(BG_TILE_HOVER), self._hover_t)
        bg = _lerp_color(base, QColor(BG_TILE_ACTIVE), self._active_t)
        if self._press_t > 0.01:
            bg = _lerp_color(bg, QColor("#212329"), self._press_t * 0.65)
        p.fillPath(path, bg)

        p.save()
        p.setClipPath(path)

        # Cursor proximity specular sheen following pointer across card surface
        if self._hover_t > 0.04:
            sheen = QRadialGradient(self._mouse_pos, max(w, h) * 0.55)
            sheen.setColorAt(0.0, QColor(238, 240, 244, int(24 * self._hover_t)))
            sheen.setColorAt(1.0, QColor(238, 240, 244, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(sheen)
            p.drawRect(rect)

        # Tactile click ripple expanding cleanly from exact cursor point
        if 0.0 < self._ripple_t < 1.0:
            max_r = max(w, h) * 0.72
            rad = max_r * self._ripple_t
            alpha = int(42 * (1.0 - self._ripple_t))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(238, 240, 244, alpha))
            p.drawEllipse(self._ripple_pos, rad, rad)

        # Per-mode unique ambient & click signature FX (respects prefers-reduced-motion)
        if not self._reduced_motion:
            lr, lg, lb = self._live_zones[1]
            sig_accent = QColor(lr, lg, lb) if (lr + lg + lb) > 45 else QColor(ACCENT)
            paint_mode_signature_fx(
                p=p,
                rect=rect,
                mode_id=self.mode_id,
                phase=self._preview_phase,
                click_t=self._ripple_t,
                click_pos=self._ripple_pos,
                accent=sig_accent,
                intensity=max(self._active_t * 0.85, self._hover_t * 0.65),
            )

        # Live miniature 4-zone RGB strip along bottom edge (real hardware output when active,
        # OR live animated procedural mode preview when hovering any card!)
        strip_vis = max(self._active_t, self._hover_t)
        if strip_vis > 0.02:
            strip_zones = (
                self._live_zones
                if self._active
                else _sample_mode_preview_strip(self.mode_id, self._preview_phase)
            )
            bar_h = 2.5
            bar_y = rect.bottom() - bar_h + 0.5
            sgrad = QLinearGradient(rect.left(), 0.0, rect.right(), 0.0)
            a = int(225 * strip_vis)
            for st, (r, g, b) in zip((0.0, 0.33, 0.67, 1.0), strip_zones):
                sgrad.setColorAt(st, QColor(r, g, b, a))
            p.fillRect(QRectF(rect.left(), bar_y, rect.width(), bar_h), sgrad)

            # Ultra-soft upward light reflection right above the active/preview strip
            ref_grad = QLinearGradient(rect.left(), 0.0, rect.right(), 0.0)
            ra = int(28 * strip_vis)
            for st, (r, g, b) in zip((0.0, 0.33, 0.67, 1.0), strip_zones):
                ref_grad.setColorAt(st, QColor(r, g, b, ra))
            p.fillRect(QRectF(rect.left(), bar_y - 10.0, rect.width(), 10.0), ref_grad)

        p.restore()

        # Quiet hairline border (8% idle -> 18% active)
        border_alpha = int(20 + self._hover_t * 16 + self._active_t * 28)
        p.setPen(QPen(QColor(238, 240, 244, border_alpha), 1.0))
        p.drawPath(path)

        # Crisp 1px top inset highlight + slim 3px live-tinted accent bar when active
        if self._active_t > 0.02:
            p.fillRect(
                QRectF(8.0 + inset, 1.0 + inset, max(0.0, w - 16.0 - inset * 2.0), 1.0),
                QColor(255, 255, 255, int(24 * self._active_t)),
            )
            bar_h = (h - 24.0) * self._active_t
            bar_y = (h - bar_h) / 2.0
            lr, lg, lb = self._live_zones[1]
            accent_col = QColor(lr, lg, lb) if (lr + lg + lb) > 45 else QColor(ACCENT)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(accent_col)
            p.drawRoundedRect(QRectF(4.0 + inset, bar_y, 3.0, bar_h), 1.5, 1.5)

        p.end()


class InteractiveKeycap(QWidget):
    """Single tactile physical keycap that smoothly depresses when triggered by hotkey."""

    def __init__(self, text: str, fonts: LoadedFonts, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._text = text
        self._fonts = fonts
        self._press_t = 0.0

        f = QFont(fonts.mono_family)
        f.setPixelSize(11)
        f.setWeight(QFont.Weight.Medium)
        fm = QFontMetricsF(f)
        self.setFixedSize(max(24, int(fm.horizontalAdvance(text)) + 14), 22)

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(220)
        self._anim.setStartValue(0.0)
        self._anim.setKeyValueAt(0.28, 1.0)
        self._anim.setEndValue(0.0)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_press)

    def _on_press(self, val: float) -> None:
        self._press_t = float(val)
        self.update()

    def flash_press(self) -> None:
        if not self.isVisible():
            return
        self._anim.stop()
        self._anim.start()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        w = float(self.width())
        h = float(self.height())
        drop = self._press_t * 1.5

        # Keycap base shadow lip (collapses as key depresses!)
        base_path = QPainterPath()
        base_path.addRoundedRect(QRectF(0.5, 2.0, w - 1.0, h - 2.5), 4.0, 4.0)
        p.fillPath(base_path, QColor("#0E0F12"))

        # Moving top keycap face
        top_rect = QRectF(0.5, 0.5 + drop, w - 1.0, h - 3.0)
        top_path = QPainterPath()
        top_path.addRoundedRect(top_rect, 4.0, 4.0)
        face_col = _lerp_color(QColor(BG_TILE), QColor("#323846"), self._press_t)
        p.fillPath(top_path, face_col)

        border_col = _lerp_color(QColor(238, 240, 244, 38), QColor(ACCENT), self._press_t)
        p.setPen(QPen(border_col, 1.0))
        p.drawPath(top_path)

        f = QFont(self._fonts.mono_family)
        f.setPixelSize(11)
        f.setWeight(QFont.Weight.Medium)
        p.setFont(f)
        txt_col = _lerp_color(QColor(TEXT_SECONDARY), QColor(TEXT_PRIMARY), self._press_t)
        p.setPen(txt_col)
        p.drawText(top_rect, Qt.AlignmentFlag.AlignCenter, self._text)
        p.end()


class KeycapHintBar(QWidget):
    """Product signature: tactile physical mini keycaps that depress live when hotkeys fire."""

    def __init__(self, fonts: LoadedFonts, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(4)

        self._cycle_caps: list[InteractiveKeycap] = []
        self._up_caps: list[InteractiveKeycap] = []
        self._down_caps: list[InteractiveKeycap] = []

        def add_cap(text: str) -> InteractiveKeycap:
            cap = InteractiveKeycap(text, fonts, self)
            lay.addWidget(cap)
            return cap

        def add_label(text: str) -> None:
            lbl = QLabel(text)
            lbl.setObjectName("HintText")
            lay.addSpacing(4)
            lay.addWidget(lbl)

        self._cycle_caps = [add_cap("Ctrl"), add_cap("Alt"), add_cap("Space")]
        add_label("Cycle mode")

        lay.addSpacing(12)

        c2 = add_cap("Ctrl")
        a2 = add_cap("Alt")
        up = add_cap("↑")
        dn = add_cap("↓")
        self._up_caps = [c2, a2, up]
        self._down_caps = [c2, a2, dn]
        add_label("Brightness")

        lay.addStretch(1)

    def flash_cycle(self) -> None:
        for cap in self._cycle_caps:
            cap.flash_press()

    def flash_brightness(self, delta: int) -> None:
        caps = self._up_caps if delta > 0 else self._down_caps
        for cap in caps:
            cap.flash_press()


class PowerOffIconWidget(QWidget):
    """Static crisp vector power icon (no decorative looping pulse when lights are off)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(48, 48)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        p.setPen(QPen(QColor(238, 240, 244, 20), 1.0))
        p.setBrush(QColor(BG_TILE))
        p.drawEllipse(QRectF(2.0, 2.0, 44.0, 44.0))

        pen = QPen(QColor(TEXT_SECONDARY), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(14.0, 15.0, 20.0, 20.0), 130 * 16, 280 * 16)
        p.drawLine(QPointF(24.0, 12.0), QPointF(24.0, 22.0))
        p.end()


class AnimatedHaloSlider(QSlider):
    """Minimalist horizontal slider whose line visually represents smoothness: wavy near 0% -> straight at 100%."""

    def __init__(self, orientation=Qt.Orientation.Horizontal, parent: QWidget | None = None) -> None:
        super().__init__(orientation, parent)
        self._hover_t = 0.0
        self._press_t = 0.0
        self._flow_energy = 0.0     # 0..1 phase motion while dragging/changing (0% CPU at rest)
        self._wave_phase = 0.0      # Continuous wave scroll phase while actively adjusting
        self._delta_dir = 1         # +1 increasing, -1 decreasing
        self._last_val = self.value()
        self.setFixedHeight(26)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))

        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(150)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(self._on_hover_t)

        self._press_anim = QVariantAnimation(self)
        self._press_anim.setDuration(130)
        self._press_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._press_anim.valueChanged.connect(self._on_press_t)

        self._fx_timer = QTimer(self)
        self._fx_timer.setInterval(16)
        self._fx_timer.timeout.connect(self._tick_wave_fx)

        self.valueChanged.connect(self._on_value_changed_fx)

    def _on_hover_t(self, val: float) -> None:
        self._hover_t = float(val)
        self.update()

    def _on_press_t(self, val: float) -> None:
        self._press_t = float(val)
        self.update()

    def _on_value_changed_fx(self, new_val: int) -> None:
        diff = new_val - self._last_val
        self._last_val = new_val
        if diff == 0:
            return
        self._delta_dir = 1 if diff > 0 else -1
        if not self.isVisible():
            return
        self._flow_energy = 1.0
        if not self._fx_timer.isActive():
            self._fx_timer.start()
        self.update()

    def _tick_wave_fx(self) -> None:
        self._wave_phase = (self._wave_phase + 0.22 * self._delta_dir * self._flow_energy) % math.tau
        self._flow_energy = max(0.0, self._flow_energy - 0.05)
        if self._flow_energy <= 0.005:
            self._flow_energy = 0.0
            self._fx_timer.stop()
        self.update()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        if self._fx_timer.isActive():
            self._fx_timer.stop()
        self._flow_energy = 0.0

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
            self._press_anim.stop()
            self._press_anim.setStartValue(self._press_t)
            self._press_anim.setEndValue(1.0)
            self._press_anim.start()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._press_anim.stop()
        self._press_anim.setStartValue(self._press_t)
        self._press_anim.setEndValue(0.0)
        self._press_anim.start()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        cy = h * 0.5
        pad_x = 9.0
        track_w = max(12.0, w - pad_x * 2.0)

        # Zero-delay: thumb and line endpoint always match live value immediately
        lo, hi = self.minimum(), self.maximum()
        ratio = max(0.0, min(1.0, (self.value() - lo) / max(1, hi - lo)))
        roughness = 1.0 - ratio  # 0% => 1.0 (very wavy), 100% => 0.0 (completely straight)
        tx = pad_x + ratio * track_w

        # Recessed Storm Grey inactive track
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(BG_DEEPEST))
        p.drawRoundedRect(QRectF(pad_x, cy - 2.0, track_w, 4.0), 2.0, 2.0)

        # Active line: wave intensity scales directly with roughness (0% = strong wave, 100% = straight)
        if ratio > 0.0:
            fill_w = max(4.0, tx - pad_x)
            glow_boost = max(self._hover_t * 0.45, self._press_t * 0.8, self._flow_energy)
            fill_col = QColor(ACCENT)
            fill_col.setAlpha(230 if self.isEnabled() else 80)

            amp_px = 5.4 * (roughness ** 1.15)
            line_path = QPainterPath()
            if amp_px > 0.15 and self.isEnabled() and fill_w > 6.0:
                freq = 0.16 + 0.24 * roughness
                step = 2.0
                line_path.moveTo(pad_x, cy)
                x = pad_x + step
                while x < tx:
                    t_norm = (x - pad_x) / fill_w
                    edge_fade = math.sin(min(1.0, max(0.0, t_norm)) * math.pi)
                    y = cy + math.sin((x - pad_x) * freq - self._wave_phase) * amp_px * (0.2 + 0.8 * edge_fade)
                    line_path.lineTo(x, y)
                    x += step
                line_path.lineTo(tx, cy)
            else:
                line_path.moveTo(pad_x, cy)
                line_path.lineTo(tx, cy)

            p.setBrush(Qt.BrushStyle.NoBrush)
            if self.isEnabled():
                # 1. Soft animated outer glow halo along the line
                outer_glow = QColor(59, 130, 246, int(36 + 78 * glow_boost))
                p.setPen(QPen(outer_glow, 7.5 + 3.0 * glow_boost, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                p.drawPath(line_path)

                # 2. Mid luminous ice-blue bloom
                mid_glow = QColor(125, 211, 252, int(28 + 85 * glow_boost))
                p.setPen(QPen(mid_glow, 4.8 + 1.4 * glow_boost, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                p.drawPath(line_path)

                # 3. Crisp core line with flowing highlight shimmer while moving
                if glow_boost > 0.04 and fill_w > 8.0:
                    c = (self._wave_phase / math.tau) % 1.0
                    grad = QLinearGradient(pad_x, cy, tx, cy)
                    grad.setColorAt(0.0, fill_col)
                    grad.setColorAt(max(0.0, c - 0.22), fill_col)
                    grad.setColorAt(c, QColor(219, 234, 254, int(190 + 65 * glow_boost)))
                    grad.setColorAt(min(1.0, c + 0.22), fill_col)
                    grad.setColorAt(1.0, fill_col)
                    p.setPen(QPen(grad, 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                else:
                    p.setPen(QPen(fill_col, 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                p.drawPath(line_path)
            else:
                p.setPen(QPen(fill_col, 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                p.drawPath(line_path)
            p.setPen(Qt.PenStyle.NoPen)

        # Soft focus halo ring on hover/press/motion
        halo_strength = max(self._hover_t * 0.55, self._press_t, self._flow_energy * 0.65)
        if halo_strength > 0.01 and self.isEnabled():
            halo_r = 7.5 + 4.5 * halo_strength
            halo_col = QColor(ACCENT)
            halo_col.setAlpha(int(68 * halo_strength))
            p.setBrush(halo_col)
            p.drawEllipse(QPointF(tx, cy), halo_r, halo_r)

        # Crisp tactile thumb
        thumb_r = 6.0 * (1.0 + 0.08 * self._hover_t + 0.14 * self._press_t)
        p.setBrush(QColor(PRIMARY_FILL if self.isEnabled() else "#545864"))
        p.setPen(QPen(QColor(19, 20, 23, 180), 1.0))
        p.drawEllipse(QPointF(tx, cy), thumb_r, thumb_r)
        p.end()


class TactileActionButton(QPushButton):
    """Minimalist utility button with tactile press scale (0.96), cursor sheen, and optional crimson glow."""

    def __init__(
        self,
        text: str,
        fonts: LoadedFonts,
        danger: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(text, parent)
        self._fonts = fonts
        self._danger = bool(danger)
        self._hover_t = 0.0
        self._press_t = 0.0
        self._hovered = False
        self._mouse_pos = QPointF(-100.0, -100.0)

        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))

        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(150)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(self._on_hover_t)

        self._press_anim = QVariantAnimation(self)
        self._press_anim.setDuration(120)
        self._press_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._press_anim.valueChanged.connect(self._on_press_t)

    def _on_hover_t(self, val: float) -> None:
        self._hover_t = float(val)
        self.update()

    def _on_press_t(self, val: float) -> None:
        self._press_t = float(val)
        self.update()

    def mouseMoveEvent(self, event) -> None:
        self._mouse_pos = event.position()
        if self._hovered:
            self.update()
        super().mouseMoveEvent(event)

    def enterEvent(self, event) -> None:
        self._hovered = True
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_t)
        self._hover_anim.setEndValue(1.0)
        self._hover_anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover_t)
        self._hover_anim.setEndValue(0.0)
        self._hover_anim.start()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_anim.stop()
            self._press_anim.setStartValue(self._press_t)
            self._press_anim.setEndValue(1.0)
            self._press_anim.start()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._press_anim.stop()
        self._press_anim.setStartValue(self._press_t)
        self._press_anim.setEndValue(0.0)
        self._press_anim.start()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)

        w = float(self.width())
        h = float(self.height())
        if self._press_t > 0.001:
            scale = 1.0 - 0.04 * self._press_t
            p.translate(w * 0.5, h * 0.5)
            p.scale(scale, scale)
            p.translate(-w * 0.5, -h * 0.5)

        rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        path = QPainterPath()
        path.addRoundedRect(rect, 8.0, 8.0)

        if self._danger:
            bg = QColor(229, 72, 77, int(24 + 28 * self._hover_t + 16 * self._press_t))
            border = QColor(229, 72, 77, int(72 + 95 * self._hover_t))
            txt_col = QColor("#FCA5A5" if self._hover_t > 0.35 else "#E8A0A3")
        else:
            bg = QColor(
                int(38 + 10 * self._hover_t),
                int(40 + 10 * self._hover_t),
                int(47 + 12 * self._hover_t),
            )
            border = QColor(238, 240, 244, int(20 + 26 * self._hover_t))
            txt_col = QColor(TEXT_PRIMARY if self._hover_t > 0.35 else TEXT_SECONDARY)

        p.fillPath(path, bg)

        # Subtle cursor proximity specular sheen
        if self._hover_t > 0.02 and self._mouse_pos.x() >= 0.0:
            p.save()
            p.setClipPath(path)
            sheen_col = QColor(229, 72, 77, int(36 * self._hover_t)) if self._danger else QColor(255, 255, 255, int(20 * self._hover_t))
            sheen = QRadialGradient(self._mouse_pos, max(w, h) * 0.55)
            sheen.setColorAt(0.0, sheen_col)
            sheen.setColorAt(1.0, QColor(0, 0, 0, 0))
            p.fillRect(rect, sheen)
            p.restore()

        p.setPen(QPen(border, 1.0))
        p.drawPath(path)

        f = QFont(self._fonts.ui_family)
        f.setPixelSize(12)
        f.setWeight(QFont.Weight.DemiBold)
        p.setFont(f)
        p.setPen(txt_col)
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.text())
        p.end()
