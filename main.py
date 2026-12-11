"""
Lenovo LOQ 4-Zone RGB Controller — Lightweight Silent-Background PySide6 App.
Features Virtual 24-Zone Canvas downsampling, 60 FPS smooth animations,
Global Hotkeys, single-instance socket IPC (re-launch to show GUI),
and pure software control via ITE USB HID Feature Reports (no System Tray icon).
"""

from __future__ import annotations

import argparse
import ctypes
import logging
import signal
import sys
from typing import Any

from PySide6.QtCore import QObject, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QCloseEvent,
    QColor,
    QCursor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QColorDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.autostart import is_autostart_enabled, set_autostart
from core.config import ConfigManager
from core.engine import RGBEngine
from core.hid_driver import DeviceInfo, ITEKeyboardDriver, RGB, ZoneColors
from core.hotkeys import GlobalHotkeyManager
from core.internal_keyboard import get_internal_keyboard_monitor
from core.palettes import PALETTE_NAMES, PALETTES, get_palette, sample_palette
from core.paths import get_resource_path
from core.single_instance import SingleInstanceGuard
from modes import VIRTUAL_ZONE_COUNT, BaseMode, discover_modes
from modes.static import STATIC_PRESETS, StaticMode

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("loq_rgb")

DARK_STYLESHEET = """
QMainWindow, QWidget#CentralWidget {
    background-color: #0F1218;
    color: #E6ECF5;
    font-family: "Segoe UI", sans-serif;
    font-size: 12px;
}
QFrame#Card {
    background-color: #171B24;
    border: 1px solid #252C3A;
    border-radius: 11px;
}
QLabel#TitleLabel {
    font-size: 17px;
    font-weight: 700;
    color: #F4F7FB;
}
QLabel#SubtitleLabel {
    font-size: 11px;
    color: #8A96AC;
}
QLabel#SectionTitle {
    font-size: 11px;
    font-weight: 700;
    color: #9AA8C0;
    letter-spacing: 0.6px;
}
QLabel#ValueLabel {
    font-size: 12px;
    font-weight: 700;
    color: #00D4FF;
}
QLabel#StatusBanner {
    background-color: #11151D;
    border: 1px solid #232A38;
    border-radius: 7px;
    padding: 5px 10px;
    color: #7CE8FF;
    font-family: "Consolas", "Segoe UI", monospace;
    font-size: 11px;
}
QLabel#BadgeConnected {
    background-color: rgba(16, 185, 129, 0.14);
    color: #34D399;
    border: 1px solid rgba(52, 211, 153, 0.35);
    border-radius: 10px;
    padding: 4px 10px;
    font-size: 11px;
    font-weight: 600;
}
QLabel#BadgeDisconnected {
    background-color: rgba(245, 158, 11, 0.14);
    color: #FBBF24;
    border: 1px solid rgba(251, 191, 36, 0.35);
    border-radius: 10px;
    padding: 4px 10px;
    font-size: 11px;
    font-weight: 600;
}
QPushButton {
    background-color: #202634;
    color: #DDE5F2;
    border: 1px solid #2E374A;
    border-radius: 8px;
    padding: 6px 11px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #283042;
    border-color: #3E4A63;
}
QPushButton:pressed {
    background-color: #1A202C;
}
QPushButton#ModeButton {
    padding: 8px 10px;
    text-align: left;
    font-size: 12px;
}
QPushButton#ModeButton:checked {
    background-color: rgba(0, 212, 255, 0.15);
    border: 1px solid #00D4FF;
    color: #FFFFFF;
}
QPushButton#PowerOn {
    background-color: rgba(0, 212, 255, 0.15);
    border: 1px solid #00D4FF;
    color: #7CE8FF;
}
QPushButton#PowerOff {
    background-color: rgba(239, 68, 68, 0.15);
    border: 1px solid #EF4444;
    color: #FCA5A5;
}
QPushButton#QuitTotal {
    background-color: rgba(239, 68, 68, 0.16);
    border: 1px solid rgba(239, 68, 68, 0.65);
    color: #FCA5A5;
    padding: 5px 12px;
    font-size: 11px;
    font-weight: 700;
    border-radius: 7px;
}
QPushButton#QuitTotal:hover {
    background-color: rgba(239, 68, 68, 0.32);
    border-color: #F87171;
    color: #FFFFFF;
}
QPushButton#SmallPill {
    padding: 4px 10px;
    font-size: 11px;
    border-radius: 7px;
}
QPushButton#SmallPill:checked {
    background-color: rgba(0, 212, 255, 0.18);
    border: 1px solid #00D4FF;
    color: #FFFFFF;
}
QPushButton#PalettePill {
    padding: 5px 10px;
    font-size: 11px;
    border-radius: 7px;
    border: 1px solid #2E374A;
}
QPushButton#PalettePill:checked {
    border: 2px solid #FFFFFF;
    color: #FFFFFF;
}
QSlider::groove:horizontal {
    border: none;
    height: 5px;
    background: #252C3A;
    border-radius: 3px;
}
QSlider::sub-page:horizontal {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00A8FF, stop:1 #00E5FF);
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: #F4F7FB;
    border: 2px solid #00D4FF;
    width: 13px;
    height: 13px;
    margin: -5px 0;
    border-radius: 7px;
}
QSlider::handle:horizontal:disabled {
    background: #4B5563;
    border-color: #374151;
}
QSlider::sub-page:horizontal:disabled {
    background: #374151;
}
QCheckBox {
    spacing: 7px;
    color: #CBD5E1;
}
QCheckBox::indicator {
    width: 15px;
    height: 15px;
    border-radius: 4px;
    border: 1px solid #3D475C;
    background: #11151D;
}
QCheckBox::indicator:checked {
    background: #00D4FF;
    border-color: #00D4FF;
}
"""


def build_fallback_icon() -> QIcon:
    """Create a crisp 4-zone RGB icon programmatically if no icon asset exists on disk."""
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    p.setBrush(QColor("#141923"))
    p.setPen(QPen(QColor("#2E3A4F"), 2))
    p.drawRoundedRect(QRectF(3, 12, 58, 40), 10, 10)

    colors = [QColor("#00E5FF"), QColor("#6C5CE7"), QColor("#FF00A8"), QColor("#FF4D6D")]
    bar_w = 10.5
    gap = 2.5
    start_x = 7.5
    for idx, col in enumerate(colors):
        x = start_x + idx * (bar_w + gap)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        p.drawRoundedRect(QRectF(x, 22, bar_w, 20), 3, 3)

    p.end()
    return QIcon(pix)


def load_app_icon() -> QIcon:
    """Load bundled app icon via PyInstaller-safe path helper, with clean fallback."""
    for filename in ("app_icon.ico", "app_icon.png"):
        candidate = get_resource_path("assets", filename)
        if candidate.is_file():
            icon = QIcon(str(candidate))
            if not icon.isNull():
                return icon
    return build_fallback_icon()


class EngineBridge(QObject):
    """Thread-safe Qt signal bridge from the RGBEngine worker thread to GUI slots."""

    frame_updated = Signal(object)              # ZoneColors (4 physical zones)
    virtual_frame_updated = Signal(object)      # tuple[RGB, ...] (24 virtual zones)
    connection_changed = Signal(bool, str, str) # connected, label, error
    status_changed = Signal(str)                # live mode status text


class HotkeyBridge(QObject):
    """Thread-safe Qt signal bridge from background hooks & single-instance IPC to GUI slots."""

    cycle_mode_requested = Signal()
    brightness_step_requested = Signal(int)     # +1 or -1
    restore_requested = Signal()                # Bring window to front from tray / secondary launch


class KeyboardPreviewWidget(QWidget):
    """
    Live Lenovo LOQ keyboard preview rendered with QPainter:
    - Top slim ribbon: 24-Zone Virtual Canvas LEDs
    - Main deck: 4 Physical Downsampled Hardware Zones (clickable in Static mode)
    """

    zone_clicked = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._zones: ZoneColors = ((0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0))
        self._virtual_zones: tuple[RGB, ...] = tuple((0, 0, 0) for _ in range(VIRTUAL_ZONE_COUNT))
        self._interactive: bool = False
        self._hovered_zone: int = -1
        self._zone_rects: list[QRectF] = []
        self.setMinimumHeight(134)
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
        h = float(self.height())
        pad_x = 14.0
        pad_top = 26.0   # Room for 24-zone virtual canvas ribbon
        pad_bottom = 24.0
        gap = 8.0
        avail_w = max(40.0, w - pad_x * 2 - gap * 3)
        zone_w = avail_w / 4.0
        zone_h = max(36.0, h - pad_top - pad_bottom)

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
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        outer = QRectF(3, 3, self.width() - 6, self.height() - 6)
        chassis_path = QPainterPath()
        chassis_path.addRoundedRect(outer, 11, 11)
        painter.fillPath(chassis_path, QColor("#0C0F14"))
        painter.setPen(QPen(QColor("#232B3A"), 1.2))
        painter.drawPath(chassis_path)

        # 1. Draw slim 24-Zone Virtual Canvas LED strip at the top bezel
        pad_x = 14.0
        strip_w = max(48.0, float(self.width()) - pad_x * 2)
        seg_gap = 2.0
        seg_w = max(2.0, (strip_w - seg_gap * (VIRTUAL_ZONE_COUNT - 1)) / VIRTUAL_ZONE_COUNT)
        for i in range(VIRTUAL_ZONE_COUNT):
            vr, vg, vb = self._virtual_zones[i] if i < len(self._virtual_zones) else (0, 0, 0)
            sx = pad_x + i * (seg_w + seg_gap)
            srect = QRectF(sx, 11.0, seg_w, 7.0)
            col = QColor(vr, vg, vb) if (vr + vg + vb) > 0 else QColor("#1A202D")
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(col)
            painter.drawRoundedRect(srect, 2.0, 2.0)

        # 2. Draw 4 Physical Downsampled LOQ Zones
        self._zone_rects = self._compute_zone_rects()
        zone_names = ("Z1 • Left", "Z2 • Mid-L", "Z3 • Mid-R", "Z4 • Numpad")

        for i, rect in enumerate(self._zone_rects):
            r, g, b = self._zones[i]
            base_col = QColor(r, g, b)

            # Soft ambient backplate bloom
            glow_center = rect.center()
            glow_radius = max(rect.width(), rect.height()) * 0.82
            radial = QRadialGradient(glow_center, glow_radius)
            radial.setColorAt(0.0, QColor(r, g, b, 90))
            radial.setColorAt(1.0, QColor(r, g, b, 0))
            painter.fillRect(rect.adjusted(-8, -8, 8, 8), radial)

            grad = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            if r == 0 and g == 0 and b == 0:
                top_col = QColor("#181D27")
                bot_col = QColor("#12161F")
            else:
                top_col = QColor(min(255, int(r * 0.96 + 10)), min(255, int(g * 0.96 + 10)), min(255, int(b * 0.96 + 10)))
                bot_col = QColor(max(18, int(r * 0.65)), max(22, int(g * 0.65)), max(30, int(b * 0.65)))

            grad.setColorAt(0.0, top_col)
            grad.setColorAt(1.0, bot_col)

            zpath = QPainterPath()
            zpath.addRoundedRect(rect, 8, 8)
            painter.fillPath(zpath, grad)

            # Stylized keycap grid overlay
            painter.save()
            painter.setClipPath(zpath)
            painter.setPen(QPen(QColor(10, 13, 19, 125), 1.0))
            rows = 4
            cols = 4 if i < 3 else 3
            cell_w = rect.width() / cols
            cell_h = rect.height() / rows
            for row in range(rows):
                for col in range(cols):
                    kr = QRectF(
                        rect.left() + col * cell_w + 2.8,
                        rect.top() + row * cell_h + 2.8,
                        max(2.0, cell_w - 5.6),
                        max(2.0, cell_h - 5.6),
                    )
                    painter.fillRect(kr, QColor(12, 16, 23, 145))
                    painter.drawRoundedRect(kr, 2.2, 2.2)
            painter.restore()

            if self._interactive and i == self._hovered_zone:
                border_pen = QPen(QColor("#FFFFFF"), 2.0)
            elif (r + g + b) > 15:
                border_pen = QPen(base_col.lighter(120), 1.3)
            else:
                border_pen = QPen(QColor("#2A3242"), 1.0)
            painter.setPen(border_pen)
            painter.drawPath(zpath)

            label_rect = QRectF(rect.left(), rect.bottom() + 3, rect.width(), 18)
            painter.setPen(QColor("#94A3B8"))
            font = QFont("Segoe UI", 8)
            font.setWeight(QFont.Weight.DemiBold)
            painter.setFont(font)
            painter.drawText(
                label_rect,
                Qt.AlignmentFlag.AlignCenter,
                f"{zone_names[i]}  #{r:02X}{g:02X}{b:02X}",
            )

        painter.end()


class MainWindow(QMainWindow):
    """Main desktop window for Lenovo LOQ 4-Zone RGB (silent background, no System Tray)."""

    def __init__(
        self,
        app_icon: QIcon,
        initial_mode_override: str | None = None,
        instance_guard: SingleInstanceGuard | None = None,
    ) -> None:
        super().__init__()
        self._app_icon = app_icon
        self._instance_guard = instance_guard
        self._is_quitting = False
        self._latest_zones: ZoneColors = ((0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0))
        self._latest_virtual_zones: tuple[RGB, ...] = tuple((0, 0, 0) for _ in range(VIRTUAL_ZONE_COUNT))

        self.config = ConfigManager()
        saved_fps = max(10, min(60, int(self.config.get("fps", 60))))
        self.driver = ITEKeyboardDriver(reconnect_cooldown=2.0, auto_connect=True)
        self.engine = RGBEngine(self.driver, target_fps=float(saved_fps))
        self.bridge = EngineBridge()
        self.hotkey_bridge = HotkeyBridge()

        self.modes: list[BaseMode] = discover_modes()
        self.engine.register_modes(self.modes)

        # Apply saved settings to modes & engine before starting
        saved = self.config.snapshot()
        for mode in self.modes:
            mode.configure(saved)

        self.engine.set_brightness(int(self.config.get("brightness", 4)))
        self.engine.set_speed(int(self.config.get("speed", 4)))
        self.engine.set_smoothness(int(self.config.get("smoothness", 55)))
        self.engine.set_palette(str(self.config.get("palette", "Cyberpunk")))

        # Wire thread-safe engine callbacks -> Qt signals
        self.bridge.frame_updated.connect(self._on_frame_updated)
        self.bridge.virtual_frame_updated.connect(self._on_virtual_frame_updated)
        self.bridge.connection_changed.connect(self._on_connection_changed)
        self.bridge.status_changed.connect(self._on_status_changed)
        self.engine.set_callbacks(
            on_frame=lambda z: self.bridge.frame_updated.emit(z),
            on_virtual_frame=lambda vz: self.bridge.virtual_frame_updated.emit(vz),
            on_connection_changed=self._emit_connection_signal,
            on_status_changed=lambda s: self.bridge.status_changed.emit(s),
        )

        self.setWindowTitle("LOQ 4-Zone RGB Controller")
        self.setWindowIcon(self._app_icon)
        self.setMinimumSize(600, 705)
        self.resize(630, 760)

        self._mode_buttons: dict[str, QPushButton] = {}
        self._palette_buttons: dict[str, QPushButton] = {}
        self._zone_swatch_buttons: list[QPushButton] = []

        self._build_ui()

        # Wire global keyboard shortcuts & single-instance socket IPC restore
        self.hotkey_bridge.cycle_mode_requested.connect(self._on_hotkey_cycle_mode)
        self.hotkey_bridge.brightness_step_requested.connect(self._on_hotkey_brightness_step)
        self.hotkey_bridge.restore_requested.connect(self._restore_from_background)
        if self._instance_guard is not None:
            self._instance_guard.set_show_callback(lambda: self.hotkey_bridge.restore_requested.emit())
        self.hotkeys = GlobalHotkeyManager(
            on_cycle_mode=lambda: self.hotkey_bridge.cycle_mode_requested.emit(),
            on_brightness_up=lambda: self.hotkey_bridge.brightness_step_requested.emit(1),
            on_brightness_down=lambda: self.hotkey_bridge.brightness_step_requested.emit(-1),
        )
        self.hotkeys.start()

        saved_active = str(self.config.get("active_mode", "ripple_type"))
        start_off = (initial_mode_override is None) and (saved_active.lower() == "off")
        if initial_mode_override:
            initial_mode_id = initial_mode_override
        elif start_off:
            initial_mode_id = str(self.config.get("last_active_mode", "ripple_type"))
        else:
            initial_mode_id = saved_active

        if self.engine.get_mode(initial_mode_id) is None and self.modes:
            initial_mode_id = self.modes[0].mode_id

        self._select_mode(initial_mode_id, persist=False)
        self.engine.start()
        if start_off:
            self._set_power_state(False, persist=False)

    def _emit_connection_signal(
        self, connected: bool, info: DeviceInfo | None, error: str | None
    ) -> None:
        label = info.display_label if info else "ITE 4-Zone RGB"
        self.bridge.connection_changed.emit(connected, label, error or "")

    # ------------------------------------------------------------------ UI setup

    def _build_ui(self) -> None:
        central = QWidget(self)
        central.setObjectName("CentralWidget")
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        # 1. Header Row
        header = QHBoxLayout()
        header.setSpacing(8)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        title = QLabel("LOQ 4-Zone RGB")
        title.setObjectName("TitleLabel")
        self.lbl_subtitle = QLabel(
            f"Lenovo LOQ 15IRX9 • Virtual 24-Zone Engine ({int(self.engine.target_fps)} FPS)"
        )
        self.lbl_subtitle.setObjectName("SubtitleLabel")
        title_col.addWidget(title)
        title_col.addWidget(self.lbl_subtitle)
        header.addLayout(title_col, 1)

        self.badge_conn = QLabel("● Searching HID...")
        self.badge_conn.setObjectName("BadgeDisconnected")
        header.addWidget(self.badge_conn)

        self.btn_reconnect = QPushButton("↻")
        self.btn_reconnect.setObjectName("SmallPill")
        self.btn_reconnect.setToolTip("Reconnect to ITE HID controller")
        self.btn_reconnect.setFixedWidth(30)
        self.btn_reconnect.clicked.connect(self.engine.trigger_reconnect)
        header.addWidget(self.btn_reconnect)

        self.btn_power = QPushButton("LEDs ON")
        self.btn_power.setObjectName("PowerOn")
        self.btn_power.setCheckable(True)
        self.btn_power.setChecked(True)
        self.btn_power.setFixedWidth(80)
        self.btn_power.clicked.connect(self._on_power_toggled)
        header.addWidget(self.btn_power)

        root.addLayout(header)

        # 2. Live 24-Zone Virtual -> 4-Zone Physical Preview Card
        preview_card = QFrame()
        preview_card.setObjectName("Card")
        pv_layout = QVBoxLayout(preview_card)
        pv_layout.setContentsMargins(11, 8, 11, 9)
        pv_layout.setSpacing(4)

        pv_header = QHBoxLayout()
        pv_title = QLabel("VIRTUAL 24-ZONE CANVAS → 4 PHYSICAL ZONES")
        pv_title.setObjectName("SectionTitle")
        self.lbl_preview_hint = QLabel("")
        self.lbl_preview_hint.setObjectName("SubtitleLabel")
        pv_header.addWidget(pv_title)
        pv_header.addStretch(1)
        pv_header.addWidget(self.lbl_preview_hint)
        pv_layout.addLayout(pv_header)

        self.preview_widget = KeyboardPreviewWidget()
        self.preview_widget.zone_clicked.connect(self._pick_static_zone_color)
        pv_layout.addWidget(self.preview_widget)
        root.addWidget(preview_card)

        # 3. Lighting Modes Grid Card (2x4 or responsive)
        mode_card = QFrame()
        mode_card.setObjectName("Card")
        mc_layout = QVBoxLayout(mode_card)
        mc_layout.setContentsMargins(12, 10, 12, 10)
        mc_layout.setSpacing(7)

        mc_title = QLabel("LIGHTING MODES (PLUGINS)")
        mc_title.setObjectName("SectionTitle")
        mc_layout.addWidget(mc_title)

        grid = QGridLayout()
        grid.setSpacing(6)
        self._mode_btn_group = QButtonGroup(self)
        self._mode_btn_group.setExclusive(True)

        cols = 4 if len(self.modes) >= 7 else 2
        for idx, mode in enumerate(self.modes):
            btn = QPushButton(mode.name)
            btn.setObjectName("ModeButton")
            btn.setCheckable(True)
            btn.setToolTip(mode.description)
            btn.clicked.connect(lambda _checked=False, mid=mode.mode_id: self._select_mode(mid))
            self._mode_btn_group.addButton(btn)
            self._mode_buttons[mode.mode_id] = btn
            grid.addWidget(btn, idx // cols, idx % cols)

        mc_layout.addLayout(grid)

        self.lbl_mode_desc = QLabel("")
        self.lbl_mode_desc.setObjectName("SubtitleLabel")
        self.lbl_mode_desc.setWordWrap(True)
        mc_layout.addWidget(self.lbl_mode_desc)

        self.lbl_status_banner = QLabel("")
        self.lbl_status_banner.setObjectName("StatusBanner")
        self.lbl_status_banner.setVisible(False)
        mc_layout.addWidget(self.lbl_status_banner)

        root.addWidget(mode_card)

        # 4. Brightness, Speed, Smoothness & Palette Controls Card
        ctrl_card = QFrame()
        ctrl_card.setObjectName("Card")
        cc_layout = QVBoxLayout(ctrl_card)
        cc_layout.setContentsMargins(12, 10, 12, 10)
        cc_layout.setSpacing(8)

        # Brightness row (discrete 1..4 scale, default 4 = 100%) + Live FPS selector
        b_lvl = max(1, min(4, int(self.config.get("brightness", 4))))
        cur_fps = int(self.engine.target_fps)
        b_head = QHBoxLayout()
        b_lbl = QLabel("BRIGHTNESS (1–4)")
        b_lbl.setObjectName("SectionTitle")
        self.lbl_brightness_val = QLabel(self._format_brightness_label(b_lvl))
        self.lbl_brightness_val.setObjectName("ValueLabel")

        fps_lbl = QLabel("FPS:")
        fps_lbl.setObjectName("SubtitleLabel")

        b_head.addWidget(b_lbl)
        b_head.addSpacing(6)
        b_head.addWidget(self.lbl_brightness_val)
        b_head.addStretch(1)
        b_head.addWidget(fps_lbl)

        self._fps_group = QButtonGroup(self)
        self._fps_group.setExclusive(True)
        for fps_opt in (15, 30, 45, 60):
            fbtn = QPushButton(f"{fps_opt}")
            fbtn.setObjectName("SmallPill")
            fbtn.setCheckable(True)
            fbtn.setChecked(cur_fps == fps_opt)
            fbtn.setToolTip(f"Set hardware refresh rate to {fps_opt} FPS")
            fbtn.clicked.connect(lambda _c=False, f=fps_opt: self._on_fps_selected(f))
            self._fps_group.addButton(fbtn)
            b_head.addWidget(fbtn)

        cc_layout.addLayout(b_head)

        self.slider_brightness = QSlider(Qt.Orientation.Horizontal)
        self.slider_brightness.setRange(1, 4)
        self.slider_brightness.setSingleStep(1)
        self.slider_brightness.setPageStep(1)
        self.slider_brightness.setTickInterval(1)
        self.slider_brightness.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.slider_brightness.setValue(b_lvl)
        self.slider_brightness.valueChanged.connect(self._on_brightness_changed)
        cc_layout.addWidget(self.slider_brightness)

        # Side-by-side: Discrete Speed (1..4) & Smoothness (0..100%) sliders
        dual_sliders = QHBoxLayout()
        dual_sliders.setSpacing(16)

        # Speed column (discrete 1..4, default 4)
        s_lvl = max(1, min(4, int(self.config.get("speed", 4))))
        speed_col = QVBoxLayout()
        speed_col.setSpacing(4)
        s_head = QHBoxLayout()
        s_lbl = QLabel("SPEED (1–4)")
        s_lbl.setObjectName("SectionTitle")
        self.lbl_speed_val = QLabel(self._format_speed_label(s_lvl))
        self.lbl_speed_val.setObjectName("ValueLabel")
        s_head.addWidget(s_lbl)
        s_head.addStretch(1)
        s_head.addWidget(self.lbl_speed_val)
        speed_col.addLayout(s_head)

        self.slider_speed = QSlider(Qt.Orientation.Horizontal)
        self.slider_speed.setRange(1, 4)
        self.slider_speed.setSingleStep(1)
        self.slider_speed.setPageStep(1)
        self.slider_speed.setTickInterval(1)
        self.slider_speed.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.slider_speed.setValue(s_lvl)
        self.slider_speed.valueChanged.connect(self._on_speed_changed)
        speed_col.addWidget(self.slider_speed)
        dual_sliders.addLayout(speed_col, 1)

        # Smoothness column
        smooth_col = QVBoxLayout()
        smooth_col.setSpacing(4)
        sm_head = QHBoxLayout()
        sm_lbl = QLabel("SMOOTHNESS (LERP)")
        sm_lbl.setObjectName("SectionTitle")
        self.lbl_smoothness_val = QLabel(f"{int(self.config.get('smoothness', 65))}%")
        self.lbl_smoothness_val.setObjectName("ValueLabel")
        sm_head.addWidget(sm_lbl)
        sm_head.addStretch(1)
        sm_head.addWidget(self.lbl_smoothness_val)
        smooth_col.addLayout(sm_head)

        self.slider_smoothness = QSlider(Qt.Orientation.Horizontal)
        self.slider_smoothness.setRange(0, 100)
        self.slider_smoothness.setValue(int(self.config.get("smoothness", 65)))
        self.slider_smoothness.setToolTip(
            "Controls exponential smoothing between frames (0% = instant, 100% = ultra-creamy glide)."
        )
        self.slider_smoothness.valueChanged.connect(self._on_smoothness_changed)
        self.slider_smoothness.sliderReleased.connect(self.config.save)
        smooth_col.addWidget(self.slider_smoothness)
        dual_sliders.addLayout(smooth_col, 1)

        cc_layout.addLayout(dual_sliders)

        # Palette selector row
        pal_row = QHBoxLayout()
        pal_row.setSpacing(8)
        pal_lbl = QLabel("COLOR PALETTE")
        pal_lbl.setObjectName("SectionTitle")
        pal_row.addWidget(pal_lbl)

        self.lbl_palette_hint = QLabel("")
        self.lbl_palette_hint.setObjectName("SubtitleLabel")
        pal_row.addWidget(self.lbl_palette_hint)
        pal_row.addSpacing(4)

        self._palette_group = QButtonGroup(self)
        self._palette_group.setExclusive(True)
        active_palette = str(self.config.get("palette", "Cyberpunk"))

        for pal_name in PALETTE_NAMES:
            pbtn = QPushButton(pal_name)
            pbtn.setObjectName("PalettePill")
            pbtn.setCheckable(True)
            pbtn.setChecked(pal_name == active_palette)
            pbtn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            pbtn.setStyleSheet(self._palette_button_style(pal_name))
            pbtn.clicked.connect(lambda _c=False, pn=pal_name: self._on_palette_selected(pn))
            self._palette_group.addButton(pbtn)
            self._palette_buttons[pal_name] = pbtn
            pal_row.addWidget(pbtn, 1)

        cc_layout.addLayout(pal_row)
        root.addWidget(ctrl_card)

        # 5. Contextual Mode Options Card
        self.options_card = QFrame()
        self.options_card.setObjectName("Card")
        opt_layout = QVBoxLayout(self.options_card)
        opt_layout.setContentsMargins(12, 10, 12, 10)
        opt_layout.setSpacing(6)

        self.options_stack = QStackedWidget()
        self.options_stack.addWidget(self._build_static_options_page())     # 0: static
        self.options_stack.addWidget(self._build_wave_options_page())       # 1: smooth_wave
        self.options_stack.addWidget(self._build_ripple_options_page())     # 2: ripple_type
        self.options_stack.addWidget(self._build_pulse_options_page())      # 3: pulse_scanner
        self.options_stack.addWidget(self._build_aurora_options_page())     # 4: aurora_rain
        self.options_stack.addWidget(self._build_ambilight_options_page())  # 5: screen_ambilight
        self.options_stack.addWidget(self._build_generic_options_page())    # 6: generic / others
        opt_layout.addWidget(self.options_stack)
        root.addWidget(self.options_card)

        # 6. Global Shortcuts Hint Bar + Silent Background Footer Row
        hotkey_bar = QLabel(
            "Shortcuts (Internal Keyboard Only):   Ctrl + Alt + Space  →  Cycle Mode / Off"
            "     •     Ctrl + Alt + ↑ / ↓  →  Brightness (1–4)"
        )
        hotkey_bar.setObjectName("StatusBanner")
        hotkey_bar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(hotkey_bar)

        footer = QHBoxLayout()
        footer.setSpacing(8)

        reg_autostart = is_autostart_enabled()
        if reg_autostart != bool(self.config.get("start_with_windows", False)):
            self.config.set("start_with_windows", reg_autostart, autosave=True)
        elif reg_autostart:
            # Keep Registry path fresh in case the .exe was moved
            set_autostart(True)

        self.chk_autostart = QCheckBox("Start with Windows (--minimized)")
        self.chk_autostart.setChecked(reg_autostart)
        self.chk_autostart.setToolTip(
            "Register in HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run to start silently on login"
        )
        self.chk_autostart.toggled.connect(self._on_autostart_toggled)
        footer.addWidget(self.chk_autostart)
        footer.addStretch(1)

        btn_hide_bg = QPushButton("Hide to Background")
        btn_hide_bg.setObjectName("SmallPill")
        btn_hide_bg.setToolTip("Close (X) also hides silently to background; re-open app to show GUI")
        btn_hide_bg.clicked.connect(self._hide_to_background)
        footer.addWidget(btn_hide_bg)

        btn_quit = QPushButton("Quit App (Matikan Total)")
        btn_quit.setObjectName("QuitTotal")
        btn_quit.setToolTip("Stop background RGB engine, release shortcuts & HID handle, and exit completely")
        btn_quit.clicked.connect(self.quit_application)
        footer.addWidget(btn_quit)

        root.addLayout(footer)

    @staticmethod
    def _palette_button_style(palette_name: str) -> str:
        """Render a vibrant gradient pill when enabled, and a clearly muted state when disabled."""
        colors = PALETTES.get(palette_name, [(0, 212, 255), (255, 0, 175)])
        stops = []
        n = max(1, len(colors) - 1)
        for idx, (r, g, b) in enumerate(colors):
            stops.append(f"stop:{idx / n:.2f} rgba({r},{g},{b},0.36)")
        grad = ", ".join(stops)
        return (
            f"QPushButton#PalettePill {{"
            f"  background: qlineargradient(x1:0, y1:0, x2:1, y2:0, {grad});"
            f"  color: #F1F5F9; font-weight: 700; border: 1px solid rgba(255,255,255,0.22);"
            f"  border-radius: 7px; padding: 5px 8px;"
            f"}}"
            f"QPushButton#PalettePill:hover {{"
            f"  border: 1px solid #00D4FF;"
            f"}}"
            f"QPushButton#PalettePill:checked {{"
            f"  border: 2px solid #FFFFFF; color: #FFFFFF;"
            f"}}"
            f"QPushButton#PalettePill:disabled {{"
            f"  background: #161A22; color: #525E73; border: 1px solid #232A38;"
            f"}}"
        )

    def _build_static_options_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        top = QHBoxLayout()
        lbl = QLabel("STATIC ZONE COLORS")
        lbl.setObjectName("SectionTitle")
        self.chk_sync_all = QCheckBox("Sync all 4 zones")
        self.chk_sync_all.setChecked(bool(self.config.get("static_sync_all", False)))
        self.chk_sync_all.toggled.connect(
            lambda checked: self.config.set("static_sync_all", checked, autosave=True)
        )
        top.addWidget(lbl)
        top.addStretch(1)
        top.addWidget(self.chk_sync_all)
        lay.addLayout(top)

        swatch_row = QHBoxLayout()
        swatch_row.setSpacing(6)
        self._zone_swatch_buttons.clear()
        for i in range(4):
            btn = QPushButton(f"Zone {i + 1}")
            btn.setMinimumHeight(28)
            btn.clicked.connect(lambda _c=False, idx=i: self._pick_static_zone_color(idx))
            self._zone_swatch_buttons.append(btn)
            swatch_row.addWidget(btn)
        lay.addLayout(swatch_row)

        preset_row = QHBoxLayout()
        preset_row.setSpacing(5)
        p_lbl = QLabel("Presets:")
        p_lbl.setObjectName("SubtitleLabel")
        preset_row.addWidget(p_lbl)
        for preset_name in STATIC_PRESETS:
            pbtn = QPushButton(preset_name)
            pbtn.setObjectName("SmallPill")
            pbtn.clicked.connect(lambda _c=False, name=preset_name: self._apply_static_preset(name))
            preset_row.addWidget(pbtn)
        preset_row.addStretch(1)
        lay.addLayout(preset_row)

        self._refresh_static_swatches()
        return page

    def _build_wave_options_page(self) -> QWidget:
        page = QWidget()
        lay = QHBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        lbl = QLabel("WAVE DIRECTION")
        lbl.setObjectName("SectionTitle")
        lay.addWidget(lbl)

        self.btn_wave_right = QPushButton("Left → Right")
        self.btn_wave_right.setObjectName("SmallPill")
        self.btn_wave_right.setCheckable(True)
        self.btn_wave_left = QPushButton("Right → Left")
        self.btn_wave_left.setObjectName("SmallPill")
        self.btn_wave_left.setCheckable(True)

        wgroup = QButtonGroup(self)
        wgroup.addButton(self.btn_wave_right)
        wgroup.addButton(self.btn_wave_left)
        if self.config.get("wave_direction", "right") == "left":
            self.btn_wave_left.setChecked(True)
        else:
            self.btn_wave_right.setChecked(True)

        self.btn_wave_right.clicked.connect(lambda: self._set_wave_direction("right"))
        self.btn_wave_left.clicked.connect(lambda: self._set_wave_direction("left"))

        lay.addWidget(self.btn_wave_right)
        lay.addWidget(self.btn_wave_left)
        lay.addStretch(1)

        hint = QLabel("Uses the selected Color Palette above.")
        hint.setObjectName("SubtitleLabel")
        lay.addWidget(hint)
        return page

    def _build_ripple_options_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        lbl = QLabel("RIPPLE TYPE OPTIONS (INTERNAL LOQ 15IRX9 KEYBOARD ONLY)")
        lbl.setObjectName("SectionTitle")
        lay.addWidget(lbl)

        row = QHBoxLayout()
        row.setSpacing(12)

        self.chk_reactive_palette = QCheckBox("Use active Color Palette")
        self.chk_reactive_palette.setChecked(bool(self.config.get("reactive_use_palette", True)))
        self.chk_reactive_palette.toggled.connect(self._on_reactive_options_changed)
        row.addWidget(self.chk_reactive_palette)

        self.chk_reactive_glow = QCheckBox("Faint idle glow (unchecked = pitch black)")
        self.chk_reactive_glow.setChecked(bool(self.config.get("reactive_base_glow", False)))
        self.chk_reactive_glow.setToolTip(
            "Leave unchecked for 100% pitch-black keyboard until a key is pressed."
        )
        self.chk_reactive_glow.toggled.connect(self._on_reactive_options_changed)
        row.addWidget(self.chk_reactive_glow)

        row.addStretch(1)

        self.btn_reactive_color = QPushButton("Custom Accent")
        self.btn_reactive_color.setObjectName("SmallPill")
        self.btn_reactive_color.clicked.connect(self._pick_reactive_accent_color)
        row.addWidget(self.btn_reactive_color)

        lay.addLayout(row)
        self._refresh_reactive_accent_button()
        return page

    def _build_pulse_options_page(self) -> QWidget:
        page = QWidget()
        lay = QHBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        lbl = QLabel("EFFECT STYLE")
        lbl.setObjectName("SectionTitle")
        lay.addWidget(lbl)

        self.btn_pulse_center = QPushButton("Pulse Center (Outward)")
        self.btn_pulse_center.setObjectName("SmallPill")
        self.btn_pulse_center.setCheckable(True)
        self.btn_cylon_scan = QPushButton("Cylon Scanner (Back & Forth)")
        self.btn_cylon_scan.setObjectName("SmallPill")
        self.btn_cylon_scan.setCheckable(True)

        pgroup = QButtonGroup(self)
        pgroup.addButton(self.btn_pulse_center)
        pgroup.addButton(self.btn_cylon_scan)
        if self.config.get("pulse_submode", "pulse_center") == "cylon_scanner":
            self.btn_cylon_scan.setChecked(True)
        else:
            self.btn_pulse_center.setChecked(True)

        self.btn_pulse_center.clicked.connect(lambda: self._set_pulse_submode("pulse_center"))
        self.btn_cylon_scan.clicked.connect(lambda: self._set_pulse_submode("cylon_scanner"))

        lay.addWidget(self.btn_pulse_center)
        lay.addWidget(self.btn_cylon_scan)
        lay.addStretch(1)
        return page

    def _build_aurora_options_page(self) -> QWidget:
        page = QWidget()
        lay = QHBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        lbl = QLabel("AMBIENT STYLE")
        lbl.setObjectName("SectionTitle")
        lay.addWidget(lbl)

        self.btn_aurora_mode = QPushButton("Aurora Borealis")
        self.btn_aurora_mode.setObjectName("SmallPill")
        self.btn_aurora_mode.setCheckable(True)
        self.btn_rain_mode = QPushButton("Raindrop Shimmer")
        self.btn_rain_mode.setObjectName("SmallPill")
        self.btn_rain_mode.setCheckable(True)

        agroup = QButtonGroup(self)
        agroup.addButton(self.btn_aurora_mode)
        agroup.addButton(self.btn_rain_mode)
        if self.config.get("aurora_submode", "aurora") == "raindrop":
            self.btn_rain_mode.setChecked(True)
        else:
            self.btn_aurora_mode.setChecked(True)

        self.btn_aurora_mode.clicked.connect(lambda: self._set_aurora_submode("aurora"))
        self.btn_rain_mode.clicked.connect(lambda: self._set_aurora_submode("raindrop"))

        lay.addWidget(self.btn_aurora_mode)
        lay.addWidget(self.btn_rain_mode)
        lay.addStretch(1)
        return page

    def _build_ambilight_options_page(self) -> QWidget:
        page = QWidget()
        lay = QHBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        lbl = QLabel("COLOR VIBRANCE BOOST")
        lbl.setObjectName("SectionTitle")
        lay.addWidget(lbl)

        boost_val = int(self.config.get("ambilight_boost", 135))
        self.slider_ambilight_boost = QSlider(Qt.Orientation.Horizontal)
        self.slider_ambilight_boost.setRange(100, 180)
        self.slider_ambilight_boost.setValue(boost_val)
        self.slider_ambilight_boost.valueChanged.connect(self._on_ambilight_boost_changed)
        lay.addWidget(self.slider_ambilight_boost, 1)

        self.lbl_ambilight_boost = QLabel(f"{boost_val}%")
        self.lbl_ambilight_boost.setObjectName("ValueLabel")
        lay.addWidget(self.lbl_ambilight_boost)
        return page

    def _build_generic_options_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        self.lbl_generic_info = QLabel("Adjust Brightness, Speed, and Smoothness sliders above.")
        self.lbl_generic_info.setObjectName("SubtitleLabel")
        self.lbl_generic_info.setWordWrap(True)
        lay.addWidget(self.lbl_generic_info)
        return page

    # -------------------------------------------------------- Silent Background

    def _hide_to_background(self) -> None:
        """Hide GUI completely (no Taskbar button, no System Tray icon) while keeping engine & hotkeys active."""
        self.hide()

    def _restore_from_background(self) -> None:
        """Bring the hidden GUI back to the foreground thread-safely (triggered via local socket IPC)."""
        self.setWindowState(
            (self.windowState() & ~Qt.WindowState.WindowMinimized) | Qt.WindowState.WindowActive
        )
        self.show()
        self.showNormal()
        self.raise_()
        self.activateWindow()

        if sys.platform == "win32":
            try:
                user32 = ctypes.WinDLL("user32", use_last_error=True)
                hwnd = int(self.winId())
                user32.ShowWindow(ctypes.c_void_p(hwnd), 9)  # SW_RESTORE
                user32.SetForegroundWindow(ctypes.c_void_p(hwnd))
            except Exception:
                pass

        # Flush latest cached frames immediately so live preview is never stale
        self.preview_widget.set_zones(self._latest_zones)
        self.preview_widget.set_virtual_zones(self._latest_virtual_zones)
        self.preview_widget.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.preview_widget.set_zones(self._latest_zones)
        self.preview_widget.set_virtual_zones(self._latest_virtual_zones)

    def nativeEvent(self, event_type, message):
        """
        Handle native Windows power & session lifecycle events:
        - WM_POWERBROADCAST (Resume from Sleep/Modern Standby): reconnect HID & re-apply colors.
        - WM_ENDSESSION (Windows Restart/Shutdown): save config & close HID cleanly.
        """
        if sys.platform == "win32" and event_type in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            try:
                from ctypes import wintypes

                msg = wintypes.MSG.from_address(int(message))
                if msg.message == 0x0218:  # WM_POWERBROADCAST
                    # PBT_APMRESUMEAUTOMATIC (0x12) or PBT_APMRESUMESUSPEND (0x07)
                    if msg.wParam in (0x0012, 0x0007):
                        logger.info("WM_POWERBROADCAST resume received — scheduling HID recovery.")
                        QTimer.singleShot(1500, self.engine.handle_system_resume)
                elif msg.message == 0x0016 and msg.wParam:  # WM_ENDSESSION
                    self.shutdown_cleanly()
            except Exception:
                pass
        return super().nativeEvent(event_type, message)

    def _on_autostart_toggled(self, checked: bool) -> None:
        ok, _detail = set_autostart(checked)
        if not ok:
            self.chk_autostart.blockSignals(True)
            self.chk_autostart.setChecked(is_autostart_enabled())
            self.chk_autostart.blockSignals(False)
            return
        self.config.set("start_with_windows", checked, autosave=True)

    # ------------------------------------------------------------ Mode & Controls

    def _select_mode(self, mode_id: str, persist: bool = True) -> None:
        mode = self.engine.get_mode(mode_id)
        if mode is None:
            return

        self.engine.set_mode(mode_id)
        if persist:
            self.config.set("active_mode", mode_id, autosave=False)
            self.config.set("last_active_mode", mode_id, autosave=True)

        # Ensure power button reflects ON whenever a mode is selected
        self._sync_power_button_visual(True)

        if mode_id in self._mode_buttons:
            self._mode_buttons[mode_id].setChecked(True)

        self.lbl_mode_desc.setText(mode.description)
        self.slider_speed.setEnabled(mode.supports_speed)
        self.lbl_speed_val.setEnabled(mode.supports_speed)

        for pbtn in self._palette_buttons.values():
            pbtn.setEnabled(mode.supports_palette)
            pbtn.setToolTip(
                "Click to switch active color palette"
                if mode.supports_palette
                else "Not used by this mode (switch to Static, Smooth Wave, Ripple Type, Pulse & Scanner, or Aurora & Rain)"
            )
        self.lbl_palette_hint.setText("" if mode.supports_palette else "(Auto)")

        is_static = mode_id == "static"
        self.preview_widget.set_interactive(is_static)
        self.lbl_preview_hint.setText(
            "Click any zone to pick a color"
            if is_static
            else f"{int(self.engine.target_fps)} FPS Live Output"
        )

        page_map = {
            "static": 0,
            "smooth_wave": 1,
            "ripple_type": 2,
            "pulse_scanner": 3,
            "aurora_rain": 4,
            "screen_ambilight": 5,
        }
        self.options_stack.setCurrentIndex(page_map.get(mode_id, 6))

        if mode_id == "system_monitor":
            self.lbl_generic_info.setText(
                "Zones 1–2 show live CPU load (Green → Amber → Red). "
                "Zones 3–4 show RAM usage (Cyan → Violet → Magenta)."
            )
            self.lbl_status_banner.setVisible(True)
        elif mode_id in ("ripple_type", "pulse_scanner", "aurora_rain", "screen_ambilight"):
            self.lbl_status_banner.setVisible(True)
        else:
            self.lbl_generic_info.setText(
                "Rendered on the Virtual 24-Zone Canvas with exponential smoothing. "
                "Drop extra .py plugins into modes/ or plugins/ to extend."
            )
            self.lbl_status_banner.setVisible(False)

    def _sync_power_button_visual(self, enabled: bool) -> None:
        self.btn_power.blockSignals(True)
        self.btn_power.setChecked(enabled)
        self.btn_power.setText("LEDs ON" if enabled else "LEDs OFF")
        self.btn_power.setObjectName("PowerOn" if enabled else "PowerOff")
        self.btn_power.style().unpolish(self.btn_power)
        self.btn_power.style().polish(self.btn_power)
        self.btn_power.blockSignals(False)

    def _on_power_toggled(self, checked: bool) -> None:
        self._set_power_state(checked, persist=True)

    def _set_power_state(self, enabled: bool, persist: bool = True) -> None:
        self.engine.set_lights_enabled(enabled)
        self._sync_power_button_visual(enabled)

        if not enabled:
            if persist:
                self.config.set("active_mode", "off", autosave=True)
            # Visually clear active mode highlight so Off state is unmistakable
            self._mode_btn_group.setExclusive(False)
            for btn in self._mode_buttons.values():
                btn.setChecked(False)
            self._mode_btn_group.setExclusive(True)
            self.lbl_mode_desc.setText(
                "Backlight is OFF (Engine paused). Press Ctrl+Alt+Space or choose a mode to turn ON."
            )
            self.lbl_preview_hint.setText("LEDs OFF (Paused)")
            self.preview_widget.set_interactive(False)
            self.lbl_status_banner.setText("LEDs Off (Engine Paused)")
            self.lbl_status_banner.setVisible(True)
        else:
            active = self.engine.active_mode
            if active is not None:
                self._select_mode(active.mode_id, persist=persist)

    def _on_hotkey_cycle_mode(self) -> None:
        """
        Thread-safe slot for Ctrl+Alt+Space:
        Mode 1 -> Mode 2 -> ... -> Last Mode -> Off (Paused) -> Mode 1.
        """
        if not self.modes:
            return

        if not self.engine.lights_enabled:
            # Currently Off -> turn ON back to Mode 1
            self._select_mode(self.modes[0].mode_id, persist=True)
            return

        active = self.engine.active_mode
        mode_ids = [m.mode_id for m in self.modes]
        if active is None or active.mode_id not in mode_ids:
            self._select_mode(mode_ids[0], persist=True)
            return

        idx = mode_ids.index(active.mode_id)
        if idx + 1 < len(mode_ids):
            self._select_mode(mode_ids[idx + 1], persist=True)
        else:
            # Passed last mode -> enter Off state (pause engine + RGB 0,0,0)
            self._set_power_state(False)

    def _on_hotkey_brightness_step(self, delta: int) -> None:
        """Thread-safe slot for Ctrl+Alt+Up / Down (discrete Brightness 1..4)."""
        current = self.slider_brightness.value()
        target = max(1, min(4, current + int(delta)))
        if target != current:
            self.slider_brightness.setValue(target)

    @staticmethod
    def _format_brightness_label(level: int) -> str:
        pct = max(1, min(4, int(level))) * 25
        return f"Level {level} ({pct}%)"

    @staticmethod
    def _format_speed_label(level: int) -> str:
        names = {1: "Slow", 2: "Normal", 3: "Fast", 4: "Max"}
        clamped = max(1, min(4, int(level)))
        return f"Level {clamped} ({names[clamped]})"

    def _on_fps_selected(self, fps: int) -> None:
        self.engine.set_fps(fps)
        self.config.set("fps", int(fps), autosave=True)
        self.lbl_subtitle.setText(f"Lenovo LOQ 15IRX9 • Virtual 24-Zone Engine ({fps} FPS)")
        active = self.engine.active_mode
        if active is not None and active.mode_id != "static" and self.engine.lights_enabled:
            self.lbl_preview_hint.setText(f"{fps} FPS Live Output")

    def _on_brightness_changed(self, level: int) -> None:
        self.lbl_brightness_val.setText(self._format_brightness_label(level))
        self.engine.set_brightness(level)
        self.config.set("brightness", level, autosave=True)

    def _on_speed_changed(self, level: int) -> None:
        self.lbl_speed_val.setText(self._format_speed_label(level))
        self.engine.set_speed(level)
        self.config.set("speed", level, autosave=True)

    def _on_smoothness_changed(self, value: int) -> None:
        self.lbl_smoothness_val.setText(f"{value}%")
        self.engine.set_smoothness(value)
        self.config.set("smoothness", value, autosave=False)

    def _on_palette_selected(self, palette_name: str) -> None:
        self.config.set("palette", palette_name, autosave=True)
        ripple_mode = self.engine.get_mode("ripple_type")
        if ripple_mode is not None:
            ripple_mode.configure({"palette": palette_name})

        # If currently in Static mode, update the 4 zone colors FIRST, then wake engine ONCE
        active = self.engine.active_mode
        if active is not None and active.mode_id == "static":
            static_mode = self._get_static_mode()
            if static_mode is not None:
                pal_colors = get_palette(palette_name)
                sampled = [sample_palette(pal_colors, i / 4.0) for i in range(4)]
                static_mode.set_all_colors(sampled)
                self._persist_static_colors(static_mode.get_colors())
                self._refresh_static_swatches()
            self.engine.set_palette(palette_name)
            self.engine.request_refresh()
        else:
            # Animated mode: smoothly crossfade to the new palette on the steady metronome
            self.engine.set_palette(palette_name)

    # ------------------------------------------------------------ Mode Option Callbacks

    def _set_wave_direction(self, direction: str) -> None:
        self.config.set("wave_direction", direction, autosave=True)
        mode = self.engine.get_mode("smooth_wave")
        if mode is not None:
            mode.configure({"wave_direction": direction})

    def _set_pulse_submode(self, submode: str) -> None:
        self.config.set("pulse_submode", submode, autosave=True)
        mode = self.engine.get_mode("pulse_scanner")
        if mode is not None:
            mode.configure({"pulse_submode": submode})

    def _set_aurora_submode(self, submode: str) -> None:
        self.config.set("aurora_submode", submode, autosave=True)
        mode = self.engine.get_mode("aurora_rain")
        if mode is not None:
            mode.configure({"aurora_submode": submode})

    def _on_ambilight_boost_changed(self, value: int) -> None:
        self.lbl_ambilight_boost.setText(f"{value}%")
        self.config.set("ambilight_boost", value, autosave=False)
        mode = self.engine.get_mode("screen_ambilight")
        if mode is not None:
            mode.configure({"ambilight_boost": value})

    # ------------------------------------------------------------ Static helpers

    def _get_static_mode(self) -> StaticMode | None:
        mode = self.engine.get_mode("static")
        return mode if isinstance(mode, StaticMode) else None

    def _refresh_static_swatches(self) -> None:
        static_mode = self._get_static_mode()
        if static_mode is None:
            return
        colors = static_mode.get_colors()
        for idx, btn in enumerate(self._zone_swatch_buttons):
            r, g, b = colors[idx]
            lum = 0.299 * r + 0.587 * g + 0.114 * b
            fg = "#0D1117" if lum > 145 else "#F8FAFC"
            btn.setText(f"Z{idx + 1}  #{r:02X}{g:02X}{b:02X}")
            btn.setStyleSheet(
                f"background-color: rgb({r},{g},{b}); color: {fg}; "
                f"border: 1px solid rgba(255,255,255,0.22); border-radius: 7px; font-weight: 700;"
            )

    def _pick_static_zone_color(self, zone_index: int) -> None:
        static_mode = self._get_static_mode()
        if static_mode is None:
            return
        cur = static_mode.get_colors()[zone_index]
        chosen = QColorDialog.getColor(QColor(*cur), self, f"Select Color for Zone {zone_index + 1}")
        if not chosen.isValid():
            return
        rgb: RGB = (chosen.red(), chosen.green(), chosen.blue())
        if self.chk_sync_all.isChecked():
            static_mode.set_all_colors([rgb, rgb, rgb, rgb])
        else:
            static_mode.set_zone_color(zone_index, rgb)

        self._persist_static_colors(static_mode.get_colors())
        self._refresh_static_swatches()
        self.engine.request_refresh()

    def _apply_static_preset(self, preset_name: str) -> None:
        static_mode = self._get_static_mode()
        preset = STATIC_PRESETS.get(preset_name)
        if static_mode is None or preset is None:
            return
        static_mode.set_all_colors(list(preset))
        self._persist_static_colors(static_mode.get_colors())
        self._refresh_static_swatches()
        self.engine.request_refresh()

    def _persist_static_colors(self, colors: list[RGB]) -> None:
        self.config.set("static_colors", [list(c) for c in colors], autosave=True)

    # ------------------------------------------------------------ Ripple helpers

    def _on_reactive_options_changed(self) -> None:
        use_palette = self.chk_reactive_palette.isChecked()
        base_glow = self.chk_reactive_glow.isChecked()
        self.config.set("reactive_use_palette", use_palette, autosave=False)
        self.config.set("reactive_base_glow", base_glow, autosave=True)
        mode = self.engine.get_mode("ripple_type")
        if mode is not None:
            mode.configure(self.config.snapshot())
            self.engine.request_refresh()

    def _pick_reactive_accent_color(self) -> None:
        cur = self.config.get("reactive_color", [0, 230, 255])
        chosen = QColorDialog.getColor(QColor(cur[0], cur[1], cur[2]), self, "Select Ripple Accent Color")
        if not chosen.isValid():
            return
        rgb = [chosen.red(), chosen.green(), chosen.blue()]
        self.config.set("reactive_color", rgb, autosave=True)
        self._refresh_reactive_accent_button()
        mode = self.engine.get_mode("ripple_type")
        if mode is not None:
            mode.configure(self.config.snapshot())
            self.engine.request_refresh()

    def _refresh_reactive_accent_button(self) -> None:
        r, g, b = self.config.get("reactive_color", [0, 230, 255])
        lum = 0.299 * r + 0.587 * g + 0.114 * b
        fg = "#0D1117" if lum > 145 else "#F8FAFC"
        self.btn_reactive_color.setStyleSheet(
            f"background-color: rgb({r},{g},{b}); color: {fg}; "
            f"border: 1px solid rgba(255,255,255,0.25); border-radius: 7px; padding: 4px 10px;"
        )

    # ------------------------------------------------------------ Engine Signals

    def _on_frame_updated(self, zones: Any) -> None:
        self._latest_zones = zones
        if self.isVisible() and not self.isMinimized():
            self.preview_widget.set_zones(zones)

    def _on_virtual_frame_updated(self, v_zones: Any) -> None:
        self._latest_virtual_zones = v_zones
        if self.isVisible() and not self.isMinimized():
            self.preview_widget.set_virtual_zones(v_zones)

    def _on_connection_changed(self, connected: bool, label: str, error: str) -> None:
        if connected:
            self.badge_conn.setText("● Connected")
            self.badge_conn.setToolTip(label)
            self.badge_conn.setObjectName("BadgeConnected")
        else:
            self.badge_conn.setText("● Reconnecting...")
            self.badge_conn.setToolTip(error or "Waiting for ITE HID controller...")
            self.badge_conn.setObjectName("BadgeDisconnected")
        self.badge_conn.style().unpolish(self.badge_conn)
        self.badge_conn.style().polish(self.badge_conn)

    def _on_status_changed(self, status_text: str) -> None:
        if status_text:
            self.lbl_status_banner.setText(status_text)
            self.lbl_status_banner.setVisible(True)
        else:
            self.lbl_status_banner.setVisible(False)

    # ------------------------------------------------------------ Shutdown Lifecycle

    def closeEvent(self, event: QCloseEvent) -> None:
        # Pressing X always hides silently to background; only Quit App (Matikan Total) exits!
        if not self._is_quitting:
            event.ignore()
            self._hide_to_background()
            return

        self.shutdown_cleanly()
        event.accept()

    def quit_application(self) -> None:
        self._is_quitting = True
        self.shutdown_cleanly()
        QApplication.instance().quit()

    def shutdown_cleanly(self) -> None:
        """Idempotent clean shutdown: stop IPC, hotkeys, raw input monitor, save config, stop engine."""
        if self._instance_guard is not None:
            self._instance_guard.release()
        if hasattr(self, "hotkeys") and self.hotkeys is not None:
            self.hotkeys.stop()
        self.config.save()
        if self.engine.is_running or self.driver.is_connected:
            self.engine.stop(turn_off=bool(self.config.get("turn_off_on_exit", False)))
        get_internal_keyboard_monitor().stop()


def main() -> int:
    parser = argparse.ArgumentParser(description="Lenovo LOQ 4-Zone RGB Controller")
    parser.add_argument(
        "--mode",
        type=str,
        default=None,
        help="Optional initial lighting mode ID (e.g., static, smooth_wave).",
    )
    parser.add_argument(
        "--minimized",
        action="store_true",
        help="Start silently in background without showing GUI, taskbar, or tray icon.",
    )
    args, qt_args = parser.parse_known_args()

    # Single-instance guard: if already running, send SHOW to 127.0.0.1:49152 and exit immediately
    instance_guard = SingleInstanceGuard()
    if not instance_guard.acquire():
        logger.info("Existing instance running in background — sent SHOW command and exiting.")
        return 0

    app = QApplication([sys.argv[0], *qt_args])
    app.setApplicationName("LOQ 4-Zone RGB Controller")
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(DARK_STYLESHEET)

    app_icon = load_app_icon()
    app.setWindowIcon(app_icon)

    window = MainWindow(
        app_icon=app_icon,
        initial_mode_override=args.mode,
        instance_guard=instance_guard,
    )
    app.aboutToQuit.connect(window.shutdown_cleanly)

    signal.signal(signal.SIGINT, lambda *_: window.quit_application())
    sig_timer = QTimer()
    sig_timer.start(250)
    sig_timer.timeout.connect(lambda: None)

    if not args.minimized:
        window.show()
    else:
        logger.info("Started silently in background (--minimized). Re-launch app to show GUI.")

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
