"""
LOQ RGB Controller v2.0.0 — Multi-Device (4-Zone & 24-Zone) Animated PySide6 UI.
Features:
- Integrated dark live-RGB header ("LOQ RGB · 4-Zone Controller") with breathing status indicator
- Smooth sliding-pill segmented controls, animated toggle switches, and live-accent mode cards
- Profiles 1–4 + Off & Favorites persisted in config.json
- Virtual 24-Zone Canvas downsampling + 60 FPS smooth animations
- Win32 Native `RegisterHotKey` Global Shortcuts & Internal-Keyboard-Only Ripple/WPM (Win32 Raw Input)
- Full silent background (--minimized), Socket IPC re-launch, & Sleep/Wake recovery
"""

from __future__ import annotations

import argparse
import ctypes
import logging
import platform
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

from PySide6.QtCore import QEasingCurve, QObject, QPropertyAnimation, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QColor,
    QCursor,
    QDesktopServices,
    QIcon,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QButtonGroup,
    QColorDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from core.autostart import is_autostart_enabled, set_autostart
from core.config import DEFAULT_CONFIG, ConfigManager
from core.drivers import (
    DriverManager,
    LAMP_ARRAY_USAGE,
    LAMP_ARRAY_USAGE_PAGE,
)
from core.drivers.ite_4zone import ITE_4ZONE_PID_MASK, ITE_4ZONE_PID_PREFIX
from core.engine import RGBEngine
from core.hid_driver import (
    TARGET_USAGE,
    TARGET_USAGE_PAGE,
    VENDOR_ID,
    DeviceInfo,
    RGB,
    ZoneColors,
)
from core.hotkeys import GlobalHotkeyManager
from core.internal_keyboard import get_internal_keyboard_monitor
from core.palettes import PALETTE_NAMES, get_palette, sample_palette
from core.paths import get_config_dir, get_resource_path, is_frozen
from core.single_instance import SingleInstanceGuard
from core.updater import (
    UpdateInfo,
    check_for_updates_async,
    download_and_verify_installer,
    is_installed_via_setup,
    launch_silent_installer,
)
from modes import VIRTUAL_ZONE_COUNT, BaseMode, discover_modes
from modes.static import STATIC_PRESETS, StaticMode
from ui.fx import MODE_SIGNATURE_COLORS, AmbientFxOverlay
from ui.theme import (
    PRIMARY_INK,
    TEXT_SECONDARY,
    LoadedFonts,
    build_app_stylesheet,
    load_local_fonts,
)
from ui.widgets import (
    AnimatedFadeStack,
    AnimatedHaloSlider,
    AnimatedNumberLabel,
    AnimatedPaletteButton,
    AnimatedToggleSwitch,
    AppHeaderWidget,
    KeyboardVisualizerWidget,
    KeycapHintBar,
    ModeTileWidget,
    PowerOffIconWidget,
    SlidingSegmentBar,
    TactileActionButton,
    make_star_icon,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("loq_rgb")

APP_VERSION = "v2.1.0-beta.1"
UPDATE_RECHECK_COOLDOWN_SEC = 7200.0  # 2h cooldown after a successful check; immediate retry if offline
PROFILE_IDS = ("profile_1", "profile_2", "profile_3", "profile_4")

# Short, concrete 3-5 word summaries (fit cleanly at all widths without ellipsis or trailing periods)
MODE_SHORT_DESCRIPTIONS: dict[str, str] = {
    "static": "Custom color per zone",
    "smooth_wave": "Continuous 24-zone color wave",
    "cyberpunk_wave": "Cyan to magenta neon wave",
    "ripple_type": "Ripples on internal keypresses",
    "pulse_scanner": "Center pulse or Cylon scan",
    "aurora_rain": "Polar drift or soft raindrops",
    "screen_ambilight": "Live match to display edge",
    "system_monitor": "CPU and RAM usage gauge",
    "breathing_glow": "Gamma-curved palette fade",
    "wpm_heatmap": "Color shifts with typing speed",
    "campfire": "Flickering embers and sparks",
    "lightning_storm": "Dark clouds and sharp strikes",
    "heartbeat": "Double-pulse palette rhythm",
    "matrix_pulse": "Green digital pulse streams",
    "starlight": "Soft random star twinkles",
    "police_strobe": "Alternating red and blue flash",
    "glitch_cyber": "Calm base with neon glitch bursts",
    "party_burst": "Energetic random zone color bursts",
    "meteor_shower": "Streaking meteors with fading trails",
    "dual_clash": "Opposing orbs collide and rebound",
}


class CompactStackedWidget(QStackedWidget):
    """QStackedWidget that sizes itself strictly to the active page instead of the tallest page."""

    def sizeHint(self) -> QSize:
        cur = self.currentWidget()
        return cur.sizeHint() if cur is not None else super().sizeHint()

    def minimumSizeHint(self) -> QSize:
        cur = self.currentWidget()
        return cur.minimumSizeHint() if cur is not None else super().minimumSizeHint()

    def setCurrentIndex(self, index: int) -> None:
        super().setCurrentIndex(index)
        self.updateGeometry()


def build_fallback_icon() -> QIcon:
    """Create a crisp 4-zone RGB icon programmatically if no icon asset exists on disk."""
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    p.setBrush(QColor("#090D16"))
    p.setPen(QPen(QColor("#233252"), 2))
    p.drawRoundedRect(3, 12, 58, 40, 10, 10)

    colors = [QColor("#2563EB"), QColor("#38BDF8"), QColor("#34D399"), QColor("#F472B6")]
    for idx, col in enumerate(colors):
        x = int(8 + idx * 12.5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        p.drawRoundedRect(x, 22, 10, 20, 3, 3)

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
    restore_requested = Signal()                # Bring window to front on re-launch
    ipc_command_requested = Signal(str)         # CLI IPC command (ON/OFF/TOGGLE/PROFILE/MODE)
    update_available = Signal(object)           # UpdateInfo from background update check
    update_check_finished = Signal(bool, bool)  # (found_update, network_ok) for manual check
    update_status = Signal(str)                 # Progress text for header update pill
    update_ready = Signal(str)                  # Verified local Setup.exe path ready to launch
    update_failed = Signal(str)                 # Error detail if download/SHA-256 fails


class MainWindow(QMainWindow):
    """Minimalist animated 2-column desktop window (silent background, no System Tray)."""

    def __init__(
        self,
        app_icon: QIcon,
        fonts: LoadedFonts,
        initial_mode_override: str | None = None,
        initial_profile_override: str | None = None,
        initial_power_override: str | None = None,
        instance_guard: SingleInstanceGuard | None = None,
    ) -> None:
        super().__init__()
        self._app_icon = app_icon
        self._fonts = fonts
        self._instance_guard = instance_guard
        self._is_quitting = False
        self._loading_profile = False
        self._favorites_only = False
        self._grid_cols: int = 2
        self._expanded_ui: bool = False
        self._entrance_played: bool = False
        self._entrance_anims: list[QPropertyAnimation] = []
        self._tray_icon: QSystemTrayIcon | None = None
        self._tray_menu: QMenu | None = None
        self._pending_update: UpdateInfo | None = None
        self._updating: bool = False
        self._checking_update: bool = False
        self._last_update_ok_ts: float = 0.0

        self._latest_zones: ZoneColors = ((0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0))
        self._latest_virtual_zones: tuple[RGB, ...] = tuple((0, 0, 0) for _ in range(VIRTUAL_ZONE_COUNT))

        self.config = ConfigManager()
        saved_fps = max(10, min(60, int(self.config.get("fps", 60))))
        self.driver = DriverManager(reconnect_cooldown=0.5, auto_connect=True)
        self.engine = RGBEngine(self.driver, target_fps=float(saved_fps))
        self.bridge = EngineBridge()
        self.hotkey_bridge = HotkeyBridge()

        plugin_errors: list[str] = []
        self.modes: list[BaseMode] = discover_modes(errors=plugin_errors)
        if plugin_errors:
            logger.warning("Plugin discovery reported %d issue(s).", len(plugin_errors))
        self.engine.register_modes(self.modes)

        # Apply saved settings to modes & engine before starting
        saved = self.config.snapshot()
        for mode in self.modes:
            mode.configure(saved)

        self.engine.set_brightness(int(self.config.get("brightness", 4)))
        self.engine.set_speed(int(self.config.get("speed", 4)))
        self.engine.set_smoothness(int(self.config.get("smoothness", 55)))
        self.engine.set_palette(str(self.config.get("palette", "Cyberpunk")))

        self._active_profile: str = str(self.config.get("active_profile", "profile_1"))
        if self._active_profile not in (*PROFILE_IDS, "off"):
            self._active_profile = "profile_1"

        # Resolve initial mode / profile / Off state EARLY and start the HID engine
        # BEFORE building Qt widgets so keyboard LEDs illuminate immediately on boot!
        saved_active_mode = str(self.config.get("active_mode", "ripple_type"))
        saved_was_off = (saved_active_mode.lower() == "off") or (self._active_profile == "off")
        if initial_power_override == "off":
            start_off = True
        elif initial_power_override == "on":
            start_off = False
        elif initial_power_override == "toggle":
            start_off = not saved_was_off
        elif initial_mode_override is not None or initial_profile_override is not None:
            start_off = False
        else:
            start_off = saved_was_off

        self._shutdown_done = False

        # Debounce timers so slider changes via track-click, wheel, or arrows persist reliably
        self._smoothness_save_timer = QTimer(self)
        self._smoothness_save_timer.setSingleShot(True)
        self._smoothness_save_timer.setInterval(250)
        self._smoothness_save_timer.timeout.connect(self._persist_current_profile)

        self._ambilight_save_timer = QTimer(self)
        self._ambilight_save_timer.setSingleShot(True)
        self._ambilight_save_timer.setInterval(250)
        self._ambilight_save_timer.timeout.connect(self.config.save)

        initial_mode_id = _resolve_initial_mode_id(
            initial_mode_override=initial_mode_override,
            saved_active_mode=saved_active_mode,
            last_active_mode=str(self.config.get("last_active_mode", "ripple_type")),
            start_off=start_off,
        )

        if self.engine.get_mode(initial_mode_id) is None and self.modes:
            initial_mode_id = self.modes[0].mode_id

        if start_off:
            self.engine.set_lights_enabled(False)
        elif initial_mode_id:
            self.engine.set_mode(initial_mode_id)
        self.engine.start()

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

        self.setWindowTitle("LOQ RGB Controller")
        self.setWindowIcon(self._app_icon)
        # Strict 4px grid proportions; fits cleanly above taskbar even at 150% DPI scaling
        self.setMinimumSize(880, 680)
        self.resize(980, 700)

        self._mode_tiles: dict[str, ModeTileWidget] = {}
        self._palette_buttons: dict[str, QPushButton] = {}
        self._zone_swatch_buttons: list[QPushButton] = []

        self._build_ui()
        # Prevent Space/Enter from triggering focused buttons (e.g. Favorites/Quit) while typing in Ripple/WPM
        for btn in self.findChildren(QAbstractButton):
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        # Sync header connection badge now that UI exists
        self._emit_connection_signal(
            self.driver.is_connected, self.driver.device_info, self.driver.last_error
        )

        # Wire global keyboard shortcuts & single-instance socket IPC
        self.hotkey_bridge.cycle_mode_requested.connect(self._on_hotkey_cycle_mode)
        self.hotkey_bridge.brightness_step_requested.connect(self._on_hotkey_brightness_step)
        self.hotkey_bridge.restore_requested.connect(self._restore_from_background)
        self.hotkey_bridge.ipc_command_requested.connect(self._on_ipc_command)
        self.hotkey_bridge.update_available.connect(self._on_update_available)
        self.hotkey_bridge.update_check_finished.connect(self._on_update_check_finished)
        self.hotkey_bridge.update_status.connect(lambda txt: self.header.set_update_status(txt, enabled=False))
        self.hotkey_bridge.update_ready.connect(self._on_update_ready)
        self.hotkey_bridge.update_failed.connect(self._on_update_failed)
        self._maybe_check_for_updates(delay_sec=2.5)
        if self._instance_guard is not None:
            self._instance_guard.set_show_callback(lambda: self.hotkey_bridge.restore_requested.emit())
            self._instance_guard.set_command_callback(
                lambda cmd: self.hotkey_bridge.ipc_command_requested.emit(cmd)
            )
        self.hotkeys = GlobalHotkeyManager(
            on_cycle_mode=lambda: self.hotkey_bridge.cycle_mode_requested.emit(),
            on_brightness_up=lambda: self.hotkey_bridge.brightness_step_requested.emit(1),
            on_brightness_down=lambda: self.hotkey_bridge.brightness_step_requested.emit(-1),
        )
        if not self.hotkeys.start():
            logger.warning(
                "Global hotkeys failed to register: %s",
                ", ".join(self.hotkeys.failed_hotkeys) or "unknown error",
            )
        elif self.hotkeys.failed_hotkeys:
            logger.warning(
                "Some global hotkeys failed to register: %s",
                ", ".join(self.hotkeys.failed_hotkeys),
            )

        if sys.platform == "win32":
            # Ensure native Win32 HWND exists even when launched silently (--minimized)
            # so WM_POWERBROADCAST (sleep/wake) and WM_ENDSESSION are always delivered.
            self.winId()

        if start_off:
            self._set_power_state(False, persist=bool(initial_power_override))
        else:
            self._select_mode(initial_mode_id, persist=bool(initial_mode_override))
            if initial_profile_override in PROFILE_IDS:
                self._on_profile_tab_clicked(initial_profile_override)
            else:
                prof = self._active_profile if self._active_profile in PROFILE_IDS else "profile_1"
                self._active_profile = prof
                self.profile_bar.set_selected_key(prof, animate=False)
                if initial_power_override in ("on", "toggle"):
                    self._set_power_state(True, persist=True)

    def _emit_connection_signal(
        self, connected: bool, info: DeviceInfo | None, error: str | None
    ) -> None:
        label = info.display_label if info else self.driver.driver_name
        self.bridge.connection_changed.emit(connected, label, error or "")

    # ------------------------------------------------------------------ UI Layout

    def _build_ui(self) -> None:
        self.root_canvas = QWidget(self)
        self.root_canvas.setObjectName("RootContainer")
        self.setCentralWidget(self.root_canvas)

        outer = QVBoxLayout(self.root_canvas)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # 1. Quiet 56px Storm Grey Header with flat 4-zone mark and 1px hairline
        self.header = AppHeaderWidget(self._fonts, version=APP_VERSION)
        self.header.reconnect_clicked.connect(self.engine.trigger_reconnect)
        self.header.update_clicked.connect(self._open_update_url)
        self.header.check_update_clicked.connect(self._on_manual_check_update)
        outer.addWidget(self.header)

        # 2. Responsive 2-Column Body on strict 4px spacing grid
        self._body_layout = QHBoxLayout()
        self._body_layout.setContentsMargins(20, 16, 20, 16)
        self._body_layout.setSpacing(16)

        left_card = self._build_left_column()
        right_panel = self._build_right_column()

        self._body_layout.addWidget(left_card, 1)
        self._body_layout.addWidget(right_panel, 0)
        outer.addLayout(self._body_layout, 1)

        # Click-through ambient FX overlay (perimeter halos + organic bokeh motes, 0% CPU at rest)
        self.fx_overlay = AmbientFxOverlay(self.root_canvas)
        self.fx_overlay.setGeometry(self.root_canvas.rect())
        self.fx_overlay.raise_()

    def _build_left_column(self) -> QFrame:
        self._left_card = QFrame()
        self._left_card.setObjectName("SurfacePanel")
        self._left_lay = QVBoxLayout(self._left_card)
        self._left_lay.setContentsMargins(16, 16, 16, 16)
        self._left_lay.setSpacing(12)

        # Top row: Profile segmented bar + Favorites toggle
        top_row = QHBoxLayout()
        top_row.setSpacing(8)

        self.profile_bar = SlidingSegmentBar(
            items=[
                ("profile_1", "Profile 1"),
                ("profile_2", "Profile 2"),
                ("profile_3", "Profile 3"),
                ("profile_4", "Profile 4"),
                ("off", "Off"),
            ],
            fonts=self._fonts,
            height=36,
            font_size=12,
            use_mono=False,
            off_key="off",
        )
        self.profile_bar.selection_changed.connect(self._on_profile_tab_clicked)
        top_row.addWidget(self.profile_bar, 1)

        self._fav_icon_idle = make_star_icon(False, TEXT_SECONDARY, 16)
        self._fav_icon_active = make_star_icon(True, PRIMARY_INK, 16)
        self.btn_fav_filter = QPushButton(" Favorites")
        self.btn_fav_filter.setObjectName("SmallPill")
        self.btn_fav_filter.setIcon(self._fav_icon_idle)
        self.btn_fav_filter.setIconSize(QSize(16, 16))
        self.btn_fav_filter.setFixedHeight(36)
        self.btn_fav_filter.setCheckable(True)
        self.btn_fav_filter.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_fav_filter.setToolTip("Show starred favorite modes")
        self.btn_fav_filter.toggled.connect(self._on_favorites_filter_toggled)
        top_row.addWidget(self.btn_fav_filter)

        self._left_lay.addLayout(top_row)

        # Main Stack with 160ms opacity transition: Page 0 = Modes | Page 1 = Off
        self.left_stack = AnimatedFadeStack()
        self.left_stack.addWidget(self._build_modes_page())  # index 0
        self.left_stack.addWidget(self._build_off_page())    # index 1
        self._left_lay.addWidget(self.left_stack, 1)

        # Signature detail: tactile physical mini keycaps that depress live on shortcut trigger
        self.keycap_bar = KeycapHintBar(self._fonts)
        self._left_lay.addWidget(self.keycap_bar)

        return self._left_card

    def _build_modes_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        # Scrollable 2/3-Column Mode Grid
        scroll = QScrollArea()
        scroll.setObjectName("ModeScroll")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._grid_host = QWidget()
        grid_outer = QVBoxLayout(self._grid_host)
        grid_outer.setContentsMargins(0, 0, 8, 0)
        grid_outer.setSpacing(8)

        self._modes_grid = QGridLayout()
        self._modes_grid.setContentsMargins(0, 0, 0, 0)
        self._modes_grid.setSpacing(8)
        self._modes_grid.setColumnStretch(0, 1)
        self._modes_grid.setColumnStretch(1, 1)

        fav_set = set(self.config.get("favorite_modes", []))
        for mode in self.modes:
            short_desc = MODE_SHORT_DESCRIPTIONS.get(mode.mode_id)
            if not short_desc:
                words = mode.description.rstrip(".").split()
                short_desc = " ".join(words[:5])
            tile = ModeTileWidget(
                mode_id=mode.mode_id,
                name=mode.name,
                short_desc=short_desc,
                is_favorite=(mode.mode_id in fav_set),
            )
            tile.clicked.connect(lambda mid: self._on_mode_tile_clicked(mid))
            tile.favorite_toggled.connect(self._on_mode_favorite_toggled)
            tile.star_burst_requested.connect(
                lambda pt, t=tile: self.fx_overlay.emit_star_burst(t, pt)
            )
            self._mode_tiles[mode.mode_id] = tile

        self._rebuild_mode_grid()
        grid_outer.addLayout(self._modes_grid)
        grid_outer.addStretch(1)
        scroll.setWidget(self._grid_host)
        lay.addWidget(scroll, 1)

        # Live Telemetry Strip (visible for System Monitor, WPM Heatmap, Ripple, Ambilight)
        self.lbl_status_banner = QLabel("")
        self.lbl_status_banner.setObjectName("StatusTelemetry")
        self.lbl_status_banner.setVisible(False)
        lay.addWidget(self.lbl_status_banner)

        # Contextual Mode Options Strip docked below the grid
        self.options_strip = QFrame()
        self.options_strip.setObjectName("OptionsStrip")
        self.options_strip.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        opt_lay = QVBoxLayout(self.options_strip)
        opt_lay.setContentsMargins(12, 8, 12, 8)
        opt_lay.setSpacing(0)

        self.options_stack = CompactStackedWidget()
        self.options_stack.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self.options_stack.addWidget(self._build_static_options_page())     # 0: static
        self.options_stack.addWidget(self._build_wave_options_page())       # 1: smooth_wave
        self.options_stack.addWidget(self._build_ripple_options_page())     # 2: ripple_type
        self.options_stack.addWidget(self._build_pulse_options_page())      # 3: pulse_scanner
        self.options_stack.addWidget(self._build_aurora_options_page())     # 4: aurora_rain
        self.options_stack.addWidget(self._build_ambilight_options_page())  # 5: screen_ambilight
        self.options_stack.addWidget(self._build_generic_options_page())    # 6: generic / others
        self.options_stack.addWidget(self._build_accent_options_page())         # 7: dual_clash / audio_visualizer
        self.options_stack.addWidget(self._build_single_accent_page())          # 8: single-color accent modes
        opt_lay.addWidget(self.options_stack)
        lay.addWidget(self.options_strip)

        return page

    def _build_off_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.setSpacing(12)

        icon_widget = PowerOffIconWidget()
        lay.addWidget(icon_widget, alignment=Qt.AlignmentFlag.AlignCenter)

        title = QLabel("Keyboard lighting is off")
        title.setObjectName("OffTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(title)

        sub = QLabel("Choose a profile or mode to resume")
        sub.setObjectName("OffSubtitle")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(sub)

        btn_resume = QPushButton("Turn on")
        btn_resume.setObjectName("PrimaryAction")
        btn_resume.setFixedSize(144, 36)
        btn_resume.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn_resume.clicked.connect(lambda: self._on_profile_tab_clicked(
            str(self.config.get("last_active_profile", "profile_1"))
        ))
        lay.addSpacing(4)
        lay.addWidget(btn_resume, alignment=Qt.AlignmentFlag.AlignCenter)

        return page

    def _build_right_column(self) -> QWidget:
        self._right_container = QWidget()
        self._right_container.setFixedWidth(344)
        col = QVBoxLayout(self._right_container)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(12)

        # ---- Top Surface: Hero Product Moment (Miniature LOQ Keyboard Deck) ----
        self._vis_card = QFrame()
        self._vis_card.setObjectName("SurfacePanel")
        v_lay = QVBoxLayout(self._vis_card)
        v_lay.setContentsMargins(16, 12, 16, 12)
        v_lay.setSpacing(8)

        v_head = QHBoxLayout()
        v_title = QLabel("Live preview")
        v_title.setObjectName("SectionLabel")
        self.lbl_preview_hint = AnimatedNumberLabel(int(self.engine.target_fps), " FPS")
        self.lbl_preview_hint.setObjectName("MetricValue")
        v_head.addWidget(v_title)
        v_head.addStretch(1)
        v_head.addWidget(self.lbl_preview_hint)
        v_lay.addLayout(v_head)

        self.preview_widget = KeyboardVisualizerWidget(self._fonts)
        self.preview_widget.zone_clicked.connect(self._pick_static_zone_color)
        v_lay.addWidget(self.preview_widget)
        col.addWidget(self._vis_card)

        # ---- Bottom Surface: Minimalist Controls on 4px Grid ----
        self._ctrl_card = QFrame()
        self._ctrl_card.setObjectName("SurfacePanel")
        c_lay = QVBoxLayout(self._ctrl_card)
        c_lay.setContentsMargins(16, 12, 16, 12)
        c_lay.setSpacing(8)

        # 1. Brightness (1–4)
        b_group = QVBoxLayout()
        b_group.setSpacing(4)
        b_lvl = max(1, min(4, int(self.config.get("brightness", 4))))
        b_head = QHBoxLayout()
        b_lbl = QLabel("Brightness")
        b_lbl.setObjectName("SectionLabel")
        self.lbl_brightness_val = AnimatedNumberLabel(b_lvl * 25, "%")
        self.lbl_brightness_val.setObjectName("MetricValue")
        b_head.addWidget(b_lbl)
        b_head.addStretch(1)
        b_head.addWidget(self.lbl_brightness_val)
        b_group.addLayout(b_head)

        self.brightness_bar = SlidingSegmentBar(
            items=[(1, "1"), (2, "2"), (3, "3"), (4, "4")],
            fonts=self._fonts,
            height=30,
            font_size=12,
            use_mono=True,
        )
        self.brightness_bar.set_selected_key(b_lvl, animate=False)
        self.brightness_bar.selection_changed.connect(lambda v: self._on_brightness_changed(int(v)))
        b_group.addWidget(self.brightness_bar)
        c_lay.addLayout(b_group)

        # 2. Speed (1–4)
        s_group = QVBoxLayout()
        s_group.setSpacing(4)
        s_lvl = max(1, min(4, int(self.config.get("speed", 4))))
        s_head = QHBoxLayout()
        s_lbl = QLabel("Speed")
        s_lbl.setObjectName("SectionLabel")
        self.lbl_speed_val = QLabel(self._format_speed_short(s_lvl))
        self.lbl_speed_val.setObjectName("MetricValue")
        s_head.addWidget(s_lbl)
        s_head.addStretch(1)
        s_head.addWidget(self.lbl_speed_val)
        s_group.addLayout(s_head)

        self.speed_bar = SlidingSegmentBar(
            items=[(1, "1"), (2, "2"), (3, "3"), (4, "4")],
            fonts=self._fonts,
            height=30,
            font_size=12,
            use_mono=True,
        )
        self.speed_bar.set_selected_key(s_lvl, animate=False)
        self.speed_bar.selection_changed.connect(lambda v: self._on_speed_changed(int(v)))
        s_group.addWidget(self.speed_bar)
        c_lay.addLayout(s_group)

        # 3. Smoothness Animated Halo Slider
        sm_group = QVBoxLayout()
        sm_group.setSpacing(2)
        sm_val = int(self.config.get("smoothness", 55))
        sm_head = QHBoxLayout()
        sm_lbl = QLabel("Smoothness")
        sm_lbl.setObjectName("SectionLabel")
        self.lbl_smoothness_val = AnimatedNumberLabel(sm_val, "%")
        self.lbl_smoothness_val.setObjectName("MetricValue")
        sm_head.addWidget(sm_lbl)
        sm_head.addStretch(1)
        sm_head.addWidget(self.lbl_smoothness_val)
        sm_group.addLayout(sm_head)

        self.slider_smoothness = AnimatedHaloSlider(Qt.Orientation.Horizontal)
        self.slider_smoothness.setRange(0, 100)
        self.slider_smoothness.setValue(sm_val)
        self.slider_smoothness.setToolTip("Transition smoothing (0% instant, 100% slow glide)")
        self.slider_smoothness.valueChanged.connect(self._on_smoothness_changed)
        self.slider_smoothness.sliderReleased.connect(self._persist_current_profile)
        sm_group.addWidget(self.slider_smoothness)
        c_lay.addLayout(sm_group)

        # 4. Refresh rate (FPS)
        fps_row = QHBoxLayout()
        fps_row.setSpacing(8)
        fps_lbl = QLabel("Refresh rate")
        fps_lbl.setObjectName("SectionLabel")
        fps_row.addWidget(fps_lbl)
        fps_row.addStretch(1)

        cur_fps = int(self.engine.target_fps)
        self.fps_bar = SlidingSegmentBar(
            items=[(15, "15"), (30, "30"), (45, "45"), (60, "60")],
            fonts=self._fonts,
            height=28,
            font_size=12,
            use_mono=True,
        )
        self.fps_bar.setFixedWidth(168)
        self.fps_bar.set_selected_key(cur_fps if cur_fps in (15, 30, 45, 60) else 60, animate=False)
        self.fps_bar.selection_changed.connect(lambda f: self._on_fps_selected(int(f)))
        fps_row.addWidget(self.fps_bar)
        c_lay.addLayout(fps_row)

        # 5. Color Palette (Second Color Moment)
        pal_group = QVBoxLayout()
        pal_group.setSpacing(6)
        pal_head = QHBoxLayout()
        pal_lbl = QLabel("Palette")
        pal_lbl.setObjectName("SectionLabel")
        self.lbl_palette_hint = QLabel("")
        self.lbl_palette_hint.setObjectName("HintText")
        pal_head.addWidget(pal_lbl)
        pal_head.addStretch(1)
        pal_head.addWidget(self.lbl_palette_hint)
        pal_group.addLayout(pal_head)

        pal_grid = QGridLayout()
        pal_grid.setSpacing(8)
        self._palette_group = QButtonGroup(self)
        self._palette_group.setExclusive(True)
        active_palette = str(self.config.get("palette", "Cyberpunk"))
        for idx, pal_name in enumerate(PALETTE_NAMES):
            pbtn = AnimatedPaletteButton(pal_name, self._fonts)
            pbtn.setFixedHeight(32)
            pbtn.setChecked(pal_name == active_palette)
            pbtn.clicked.connect(lambda _c=False, pn=pal_name: self._on_palette_selected(pn))
            self._palette_group.addButton(pbtn)
            self._palette_buttons[pal_name] = pbtn
            pal_grid.addWidget(pbtn, idx // 2, idx % 2)
        pal_group.addLayout(pal_grid)
        c_lay.addLayout(pal_group)

        c_lay.addStretch(1)

        # Quiet 8% hairline divider
        divider = QFrame()
        divider.setFixedHeight(1)
        divider.setStyleSheet("background-color: rgba(238, 240, 244, 0.08);")
        c_lay.addWidget(divider)

        # 5. Compact 2-Column Utility Toggles: Auto-start + Tray icon
        reg_autostart = is_autostart_enabled()
        if reg_autostart != bool(self.config.get("start_with_windows", False)):
            self.config.set("start_with_windows", reg_autostart, autosave=True)
        elif reg_autostart and is_frozen():
            set_autostart(True)

        toggles_row = QHBoxLayout()
        toggles_row.setSpacing(12)

        self.chk_autostart = AnimatedToggleSwitch("Auto-start", checked=reg_autostart)
        self.chk_autostart.setToolTip("Start with Windows silently in background (--minimized)")
        self.chk_autostart.toggled.connect(self._on_autostart_toggled)
        toggles_row.addWidget(self.chk_autostart, 1)

        show_tray = bool(self.config.get("show_tray_icon", False))
        self.chk_tray_icon = AnimatedToggleSwitch("Tray icon", checked=show_tray)
        self.chk_tray_icon.setToolTip(
            "Optional Windows System Tray icon (off = full silent background)"
        )
        self.chk_tray_icon.toggled.connect(self._on_tray_icon_toggled)
        toggles_row.addWidget(self.chk_tray_icon, 1)
        c_lay.addLayout(toggles_row)
        if show_tray:
            self._set_tray_icon_enabled(True)

        # 6. Bottom Actions: Tactile Hide + Quit
        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(8)

        self.btn_hide = TactileActionButton("Hide", self._fonts, danger=False)
        self.btn_hide.setFixedHeight(34)
        self.btn_hide.setToolTip("Hide to background without taskbar icon")
        self.btn_hide.clicked.connect(self._hide_to_background)
        bottom_row.addWidget(self.btn_hide, 1)

        self.btn_quit = TactileActionButton("Quit", self._fonts, danger=True)
        self.btn_quit.setFixedHeight(34)
        self.btn_quit.setToolTip("Stop engine, release hotkeys and HID handle, and exit")
        self.btn_quit.clicked.connect(self.quit_application)
        bottom_row.addWidget(self.btn_quit, 1)

        c_lay.addLayout(bottom_row)
        col.addWidget(self._ctrl_card, 1)

        return self._right_container

    # ------------------------------------------------------------ Mode Option Pages

    def _build_static_options_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        top = QHBoxLayout()
        lbl = QLabel("Static zones")
        lbl.setObjectName("SectionLabel")
        self.chk_sync_all = AnimatedToggleSwitch(
            "Sync all", checked=bool(self.config.get("static_sync_all", False))
        )
        self.chk_sync_all.setFixedWidth(108)
        self.chk_sync_all.toggled.connect(
            lambda checked: self.config.set("static_sync_all", checked, autosave=True)
        )
        top.addWidget(lbl)
        top.addStretch(1)
        top.addWidget(self.chk_sync_all)
        lay.addLayout(top)

        swatch_row = QHBoxLayout()
        swatch_row.setSpacing(8)
        self._zone_swatch_buttons.clear()
        for i in range(4):
            btn = QPushButton(f"Z{i + 1}")
            btn.setFixedHeight(28)
            btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            btn.clicked.connect(lambda _c=False, idx=i: self._pick_static_zone_color(idx))
            self._zone_swatch_buttons.append(btn)
            swatch_row.addWidget(btn)
        lay.addLayout(swatch_row)

        preset_row = QHBoxLayout()
        preset_row.setSpacing(6)
        for preset_name in STATIC_PRESETS:
            pbtn = QPushButton(preset_name)
            pbtn.setObjectName("SmallPill")
            pbtn.setFixedHeight(28)
            pbtn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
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
        lay.setSpacing(12)

        lbl = QLabel("Flow")
        lbl.setObjectName("SectionLabel")
        lay.addWidget(lbl)

        self.wave_dir_bar = SlidingSegmentBar(
            items=[("right", "Left → Right"), ("left", "Right → Left")],
            fonts=self._fonts,
            height=28,
            font_size=12,
        )
        self.wave_dir_bar.setFixedWidth(224)
        self.wave_dir_bar.set_selected_key(
            "left" if self.config.get("wave_direction", "right") == "left" else "right",
            animate=False,
        )
        self.wave_dir_bar.selection_changed.connect(lambda d: self._set_wave_direction(str(d)))
        lay.addWidget(self.wave_dir_bar)
        lay.addStretch(1)
        return page

    def _build_ripple_options_page(self) -> QWidget:
        page = QWidget()
        lay = QHBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(16)

        self.chk_reactive_palette = AnimatedToggleSwitch(
            "Palette", checked=bool(self.config.get("reactive_use_palette", True))
        )
        self.chk_reactive_palette.setFixedWidth(104)
        self.chk_reactive_palette.setToolTip("Use active color palette for keystroke ripples")
        self.chk_reactive_palette.toggled.connect(lambda _c: self._on_reactive_options_changed())
        lay.addWidget(self.chk_reactive_palette)

        self.chk_reactive_glow = AnimatedToggleSwitch(
            "Idle glow", checked=bool(self.config.get("reactive_base_glow", False))
        )
        self.chk_reactive_glow.setFixedWidth(116)
        self.chk_reactive_glow.setToolTip("Faint idle backlight (off keeps keys completely dark)")
        self.chk_reactive_glow.toggled.connect(lambda _c: self._on_reactive_options_changed())
        lay.addWidget(self.chk_reactive_glow)

        lay.addStretch(1)

        self.btn_reactive_color = QPushButton("Accent")
        self.btn_reactive_color.setObjectName("SmallPill")
        self.btn_reactive_color.setFixedHeight(28)
        self.btn_reactive_color.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_reactive_color.clicked.connect(self._pick_reactive_accent_color)
        lay.addWidget(self.btn_reactive_color)

        self._refresh_reactive_accent_button()
        return page

    def _build_pulse_options_page(self) -> QWidget:
        page = QWidget()
        lay = QHBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        lbl = QLabel("Style")
        lbl.setObjectName("SectionLabel")
        lay.addWidget(lbl)

        self.pulse_style_bar = SlidingSegmentBar(
            items=[("pulse_center", "Pulse Center"), ("cylon_scanner", "Cylon Scanner")],
            fonts=self._fonts,
            height=28,
            font_size=12,
        )
        self.pulse_style_bar.setFixedWidth(240)
        self.pulse_style_bar.set_selected_key(
            "cylon_scanner" if self.config.get("pulse_submode", "pulse_center") == "cylon_scanner" else "pulse_center",
            animate=False,
        )
        self.pulse_style_bar.selection_changed.connect(lambda s: self._set_pulse_submode(str(s)))
        lay.addWidget(self.pulse_style_bar)
        lay.addStretch(1)

        aup = self.config.get("accent_use_palette", {})
        self.chk_pulse_palette = AnimatedToggleSwitch(
            "Palette", checked=bool(aup.get("pulse_scanner", True)) if isinstance(aup, dict) else True
        )
        self.chk_pulse_palette.setFixedWidth(96)
        self.chk_pulse_palette.setToolTip("Use active color palette (off uses custom Accent color)")
        self.chk_pulse_palette.toggled.connect(lambda c: self._on_mode_accent_toggle("pulse_scanner", c))
        lay.addWidget(self.chk_pulse_palette)

        self.btn_pulse_accent = QPushButton("Accent")
        self.btn_pulse_accent.setObjectName("SmallPill")
        self.btn_pulse_accent.setFixedHeight(28)
        self.btn_pulse_accent.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_pulse_accent.clicked.connect(lambda: self._pick_mode_accent_color("pulse_scanner"))
        lay.addWidget(self.btn_pulse_accent)
        self._refresh_mode_accent_button(self.btn_pulse_accent, "pulse_scanner")
        return page

    def _build_accent_options_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        top = QHBoxLayout()
        self.lbl_accent_section = QLabel("Custom color")
        self.lbl_accent_section.setObjectName("SectionLabel")
        self.chk_dual_sync_both = AnimatedToggleSwitch(
            "Sync both", checked=bool(self.config.get("dual_clash_sync_both", False))
        )
        self.chk_dual_sync_both.setFixedWidth(112)
        self.chk_dual_sync_both.setToolTip("Keep Left Orb and Right Orb the same color")
        self.chk_dual_sync_both.toggled.connect(self._on_dual_sync_toggled)
        self.chk_dual_sync_both.setVisible(False)
        self.chk_mode_accent_palette = AnimatedToggleSwitch("Palette", checked=True)
        self.chk_mode_accent_palette.setFixedWidth(104)
        self.chk_mode_accent_palette.setToolTip("On = cycle active color palette; Off = lock to your custom color(s)")
        self.chk_mode_accent_palette.toggled.connect(
            lambda c: self._on_mode_accent_toggle(self._active_accent_mode_id, c)
        )
        top.addWidget(self.lbl_accent_section)
        top.addStretch(1)
        top.addWidget(self.chk_dual_sync_both)
        top.addSpacing(12)
        top.addWidget(self.chk_mode_accent_palette)
        lay.addLayout(top)

        swatch_row = QHBoxLayout()
        swatch_row.setSpacing(8)
        self.btn_mode_accent = QPushButton("Accent")
        self.btn_mode_accent.setFixedHeight(28)
        self.btn_mode_accent.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_mode_accent.clicked.connect(
            lambda: self._pick_mode_accent_color(self._active_accent_mode_id)
        )
        swatch_row.addWidget(self.btn_mode_accent, 1)

        self.btn_dual_right_accent = QPushButton("Right Orb")
        self.btn_dual_right_accent.setFixedHeight(28)
        self.btn_dual_right_accent.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_dual_right_accent.clicked.connect(self._pick_dual_clash_right_color)
        swatch_row.addWidget(self.btn_dual_right_accent, 1)
        self.btn_dual_right_accent.setVisible(False)

        self._audio_zone_buttons: list[QPushButton] = []
        for i in range(4):
            zbtn = QPushButton(f"Z{i + 1}")
            zbtn.setFixedHeight(28)
            zbtn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            zbtn.clicked.connect(lambda _c=False, idx=i: self._pick_audio_zone_color(idx))
            zbtn.setVisible(False)
            self._audio_zone_buttons.append(zbtn)
            swatch_row.addWidget(zbtn, 1)

        lay.addLayout(swatch_row)

        self.audio_style_row = QWidget()
        as_lay = QHBoxLayout(self.audio_style_row)
        as_lay.setContentsMargins(0, 0, 0, 0)
        as_lay.setSpacing(10)
        as_lbl = QLabel("Style")
        as_lbl.setObjectName("SectionLabel")
        as_lay.addWidget(as_lbl)
        self.audio_style_bar = SlidingSegmentBar(
            items=[
                ("center_out", "Center Out"),
                ("left_right", "Left → Right"),
            ],
            fonts=self._fonts,
            height=28,
            font_size=11,
        )
        self.audio_style_bar.setFixedWidth(210)
        cur_as = str(self.config.get("audio_style", "center_out"))
        self.audio_style_bar.set_selected_key(
            "left_right" if cur_as == "left_right" else "center_out",
            animate=False,
        )
        self.audio_style_bar.selection_changed.connect(lambda s: self._set_audio_style(str(s)))
        as_lay.addWidget(self.audio_style_bar)
        as_lay.addStretch(1)
        self.audio_style_row.setVisible(False)
        lay.addWidget(self.audio_style_row)

        preset_row = QHBoxLayout()
        preset_row.setSpacing(6)
        self._accent_preset_buttons: list[QPushButton] = []
        for preset_name in STATIC_PRESETS:
            pbtn = QPushButton(preset_name)
            pbtn.setObjectName("SmallPill")
            pbtn.setFixedHeight(28)
            pbtn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            pbtn.clicked.connect(lambda _c=False, name=preset_name: self._apply_accent_preset(name))
            self._accent_preset_buttons.append(pbtn)
            preset_row.addWidget(pbtn)
        preset_row.addStretch(1)
        lay.addLayout(preset_row)

        self._active_accent_mode_id = "dual_clash"
        self._refresh_accent_page_swatches(self._active_accent_mode_id)
        return page

    def _build_single_accent_page(self) -> QWidget:
        """Compact single-row bar matching Ripple Type: [Palette toggle] ... [Accent pill]."""
        page = QWidget()
        lay = QHBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(16)

        self.chk_single_palette = AnimatedToggleSwitch("Palette", checked=True)
        self.chk_single_palette.setFixedWidth(104)
        self.chk_single_palette.setToolTip("On = cycle active color palette; Off = use custom Accent color")
        self.chk_single_palette.toggled.connect(
            lambda c: self._on_mode_accent_toggle(self._active_accent_mode_id, c)
        )
        lay.addWidget(self.chk_single_palette)

        lay.addStretch(1)

        self.btn_single_accent = QPushButton("Accent")
        self.btn_single_accent.setObjectName("SmallPill")
        self.btn_single_accent.setFixedHeight(28)
        self.btn_single_accent.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_single_accent.clicked.connect(
            lambda: self._pick_mode_accent_color(self._active_accent_mode_id)
        )
        lay.addWidget(self.btn_single_accent)
        return page

    def _build_aurora_options_page(self) -> QWidget:
        page = QWidget()
        lay = QHBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        lbl = QLabel("Style")
        lbl.setObjectName("SectionLabel")
        lay.addWidget(lbl)

        self.aurora_style_bar = SlidingSegmentBar(
            items=[("aurora", "Aurora Borealis"), ("raindrop", "Raindrop Shimmer")],
            fonts=self._fonts,
            height=28,
            font_size=12,
        )
        self.aurora_style_bar.setFixedWidth(264)
        self.aurora_style_bar.set_selected_key(
            "raindrop" if self.config.get("aurora_submode", "aurora") == "raindrop" else "aurora",
            animate=False,
        )
        self.aurora_style_bar.selection_changed.connect(lambda s: self._set_aurora_submode(str(s)))
        lay.addWidget(self.aurora_style_bar)
        lay.addStretch(1)
        return page

    def _build_ambilight_options_page(self) -> QWidget:
        page = QWidget()
        lay = QHBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        lbl = QLabel("Vibrance")
        lbl.setObjectName("SectionLabel")
        lay.addWidget(lbl)

        boost_val = int(self.config.get("ambilight_boost", 135))
        self.slider_ambilight_boost = AnimatedHaloSlider(Qt.Orientation.Horizontal)
        self.slider_ambilight_boost.setRange(100, 180)
        self.slider_ambilight_boost.setValue(boost_val)
        self.slider_ambilight_boost.valueChanged.connect(self._on_ambilight_boost_changed)
        self.slider_ambilight_boost.sliderReleased.connect(self.config.save)
        lay.addWidget(self.slider_ambilight_boost, 1)

        self.lbl_ambilight_boost = AnimatedNumberLabel(boost_val, "%")
        self.lbl_ambilight_boost.setObjectName("MetricValue")
        lay.addWidget(self.lbl_ambilight_boost)
        return page

    def _build_generic_options_page(self) -> QWidget:
        page = QWidget()
        lay = QHBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        self.lbl_generic_info = QLabel("Tune brightness, speed, smoothness, or palette on the right")
        self.lbl_generic_info.setObjectName("HintText")
        lay.addWidget(self.lbl_generic_info)
        return page

    # -------------------------------------------------------- Mode Grid & Favorites

    def _rebuild_mode_grid(self) -> None:
        while self._modes_grid.count():
            item = self._modes_grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)

        cols = max(2, int(self._grid_cols))
        for c in range(4):
            self._modes_grid.setColumnStretch(c, 1 if c < cols else 0)

        favs = set(self.config.get("favorite_modes", []))
        visible_modes = [
            m for m in self.modes
            if (not self._favorites_only) or (m.mode_id in favs)
        ]
        for idx, mode in enumerate(visible_modes):
            tile = self._mode_tiles[mode.mode_id]
            tile.setParent(self._grid_host)
            tile.show()
            self._modes_grid.addWidget(tile, idx // cols, idx % cols)

    def _apply_responsive_layout(self, width: int, height: int) -> None:
        """
        Adapt grid columns, card proportions, keyboard deck height, and control sizing
        on the strict 4px grid when resizing or entering fullscreen / maximized mode.
        """
        target_cols = 3 if width >= 1320 else 2
        # Require height >= 760 so expanded right-panel controls never crush pal_grid
        expanded = (width >= 1200) and (height >= 760)

        # Keep right control column well-proportioned on 8px increments (344px .. 400px)
        raw_w = max(344, min(400, int(width * 0.30)))
        target_right_w = (raw_w // 8) * 8
        if self._right_container.width() != target_right_w:
            self._right_container.setFixedWidth(target_right_w)

        if target_cols != self._grid_cols:
            self._grid_cols = target_cols
            self._rebuild_mode_grid()

        if expanded != self._expanded_ui:
            self._expanded_ui = expanded
            if expanded:
                self._body_layout.setContentsMargins(24, 20, 24, 20)
                self._body_layout.setSpacing(20)
                self._left_lay.setContentsMargins(20, 20, 20, 16)
                self._modes_grid.setSpacing(12)
                self.profile_bar.set_bar_metrics(40, 13)
                self.btn_fav_filter.setFixedHeight(40)
                self.preview_widget.set_visualizer_height(120)
                self.brightness_bar.set_bar_metrics(36, 13)
                self.speed_bar.set_bar_metrics(36, 13)
                self.fps_bar.set_bar_metrics(32, 12)
                self.fps_bar.setFixedWidth(184)
                for pbtn in self._palette_buttons.values():
                    pbtn.setFixedHeight(36)
                self.btn_hide.setFixedHeight(40)
                self.btn_quit.setFixedHeight(40)
            else:
                self._body_layout.setContentsMargins(20, 16, 20, 16)
                self._body_layout.setSpacing(16)
                self._left_lay.setContentsMargins(16, 16, 16, 16)
                self._modes_grid.setSpacing(8)
                self.profile_bar.set_bar_metrics(36, 12)
                self.btn_fav_filter.setFixedHeight(36)
                self.preview_widget.set_visualizer_height(104)
                self.brightness_bar.set_bar_metrics(32, 12)
                self.speed_bar.set_bar_metrics(32, 12)
                self.fps_bar.set_bar_metrics(28, 12)
                self.fps_bar.setFixedWidth(168)
                for pbtn in self._palette_buttons.values():
                    pbtn.setFixedHeight(32)
                self.btn_hide.setFixedHeight(36)
                self.btn_quit.setFixedHeight(36)

            for tile in self._mode_tiles.values():
                tile.set_compact_mode(expanded)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._apply_responsive_layout(self.width(), self.height())
        if hasattr(self, "fx_overlay"):
            self.fx_overlay.setGeometry(self.root_canvas.rect())
            self.fx_overlay.raise_()

    def _on_mode_tile_clicked(self, mode_id: str) -> None:
        """Select mode + emit subtle perimeter halo, bokeh motes, and neighbor micro-nudge."""
        self._select_mode(mode_id, persist=True)
        tile = self._mode_tiles.get(mode_id)
        if tile is None or not hasattr(self, "fx_overlay"):
            return
        pal_name = str(self.config.get("palette", "Cyberpunk"))
        burst_colors = MODE_SIGNATURE_COLORS.get(mode_id) or get_palette(pal_name)
        self.fx_overlay.emit_mode_click_fx(tile, mode_id, colors=burst_colors)
        self.header.trigger_confirm_pulse()

        # Subtle 1.5px micro-nudge on immediate grid neighbors
        visible_ids = [
            m.mode_id
            for m in self.modes
            if (not self._favorites_only) or (m.mode_id in set(self.config.get("favorite_modes", [])))
        ]
        if mode_id in visible_ids:
            idx = visible_ids.index(mode_id)
            cols = max(2, int(self._grid_cols))
            r0, c0 = divmod(idx, cols)
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nr, nc = r0 + dr, c0 + dc
                if 0 <= nc < cols:
                    nidx = nr * cols + nc
                    if 0 <= nidx < len(visible_ids):
                        ntile = self._mode_tiles.get(visible_ids[nidx])
                        if ntile is not None:
                            ntile.trigger_nudge(dc * 1.6, dr * 1.6)

    def _on_favorites_filter_toggled(self, checked: bool) -> None:
        self._favorites_only = bool(checked)
        self.btn_fav_filter.setIcon(self._fav_icon_active if checked else self._fav_icon_idle)
        self._rebuild_mode_grid()

    def _on_mode_favorite_toggled(self, mode_id: str, is_fav: bool) -> None:
        favs = list(self.config.get("favorite_modes", []))
        if is_fav and mode_id not in favs:
            favs.append(mode_id)
        elif not is_fav and mode_id in favs:
            favs.remove(mode_id)
        self.config.set("favorite_modes", favs, autosave=True)
        if self._favorites_only:
            self._rebuild_mode_grid()

    # -------------------------------------------------------- Profiles 1..4 & Off

    def _on_profile_tab_clicked(self, profile_id: object) -> None:
        pid = str(profile_id)
        if pid == "off":
            self._set_power_state(False, persist=True)
            return

        if pid not in PROFILE_IDS:
            pid = "profile_1"

        self._active_profile = pid
        self.config.set("active_profile", pid, autosave=False)
        self.config.set("last_active_profile", pid, autosave=False)
        self.profile_bar.set_selected_key(pid, animate=True)

        prof = self.config.get_profile(pid)
        target_mode = str(prof.get("mode", "smooth_wave"))
        if self.engine.get_mode(target_mode) is None and self.modes:
            target_mode = self.modes[0].mode_id

        self._loading_profile = True
        try:
            self._apply_brightness_ui_and_engine(int(prof.get("brightness", 4)), persist=False)
            self._apply_speed_ui_and_engine(int(prof.get("speed", 4)), persist=False)
            self._apply_smoothness_ui_and_engine(int(prof.get("smoothness", 55)))
            self._apply_palette_ui_and_engine(str(prof.get("palette", "Cyberpunk")), persist=False)
            self._select_mode(target_mode, persist=True)
        finally:
            self._loading_profile = False
        self.config.save()

    def _persist_current_profile(self) -> None:
        """Sync active controls into the currently active Profile 1-4 slot in config.json."""
        if self._loading_profile or self._active_profile not in PROFILE_IDS:
            self.config.save()
            return
        active = self.engine.active_mode
        updates: dict[str, Any] = {
            "palette": str(self.config.get("palette", "Cyberpunk")),
            "speed": int(self.config.get("speed", 4)),
            "brightness": int(self.config.get("brightness", 4)),
            "smoothness": int(self.config.get("smoothness", 55)),
        }
        if active is not None:
            updates["mode"] = active.mode_id
        self.config.update_profile(self._active_profile, updates, autosave=True)

    # -------------------------------------------------------- Silent Background & Power

    def _hide_to_background(self) -> None:
        self.hide()

    def _restore_from_background(self) -> None:
        was_minimized = self.isMinimized()
        was_maximized = bool(self.windowState() & Qt.WindowState.WindowMaximized)
        self.setWindowState(
            (self.windowState() & ~Qt.WindowState.WindowMinimized) | Qt.WindowState.WindowActive
        )
        if was_maximized:
            self.showMaximized()
        elif was_minimized:
            self.showNormal()
        else:
            self.show()
        self.raise_()
        self.activateWindow()

        if sys.platform == "win32":
            try:
                user32 = ctypes.WinDLL("user32", use_last_error=True)
                hwnd = int(self.winId())
                sw_cmd = 3 if was_maximized else (9 if was_minimized else 5)
                user32.ShowWindow(ctypes.c_void_p(hwnd), sw_cmd)
                user32.SetForegroundWindow(ctypes.c_void_p(hwnd))
            except Exception:
                pass

        self.preview_widget.set_zones(self._latest_zones)
        self.preview_widget.set_virtual_zones(self._latest_virtual_zones)
        self._maybe_check_for_updates(delay_sec=0.0)
        self.header.set_zones(self._latest_zones)
        self.preview_widget.update()

    def _play_entrance_animation(self) -> None:
        """One calm staggered fade-in across the main panels on initial open (240ms OutCubic)."""
        targets = (self.header, self._left_card, self._vis_card, self._ctrl_card)
        self._entrance_anims.clear()
        for idx, widget in enumerate(targets):
            eff = QGraphicsOpacityEffect(widget)
            eff.setOpacity(0.0)
            widget.setGraphicsEffect(eff)

            anim = QPropertyAnimation(eff, b"opacity", self)
            anim.setDuration(240)
            anim.setStartValue(0.0)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            anim.finished.connect(lambda w=widget: w.setGraphicsEffect(None))
            self._entrance_anims.append(anim)
            QTimer.singleShot(idx * 45, anim.start)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._apply_responsive_layout(self.width(), self.height())
        self.preview_widget.set_zones(self._latest_zones)
        self.preview_widget.set_virtual_zones(self._latest_virtual_zones)
        self._maybe_check_for_updates(delay_sec=0.0)
        self.header.set_zones(self._latest_zones)
        if not self._entrance_played:
            self._entrance_played = True
            self._play_entrance_animation()

    def nativeEvent(self, event_type, message):
        """Handle WM_POWERBROADCAST (Sleep/Wake recovery) and WM_ENDSESSION (Restart/Shutdown)."""
        if sys.platform == "win32" and event_type in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            try:
                from ctypes import wintypes

                msg = wintypes.MSG.from_address(int(message))
                if msg.message == 0x0218 and msg.wParam in (0x0012, 0x0007):
                    logger.info("WM_POWERBROADCAST resume received — scheduling fast HID recovery.")
                    QTimer.singleShot(400, self.engine.handle_system_resume)
                elif msg.message == 0x0016 and msg.wParam:
                    self.shutdown_cleanly()
            except Exception:
                pass
        return super().nativeEvent(event_type, message)

    def _on_autostart_toggled(self, checked: bool) -> None:
        ok, _detail = set_autostart(checked)
        if not ok:
            self.chk_autostart.setChecked(is_autostart_enabled(), animate=True)
            return
        self.config.set("start_with_windows", checked, autosave=True)

    # ------------------------------------------------------------ Mode & Controls

    def _select_mode(self, mode_id: str, persist: bool = True) -> None:
        mode = self.engine.get_mode(mode_id)
        if mode is None:
            return

        self.engine.set_mode(mode_id)
        self.left_stack.setCurrentIndex(0)

        if self._active_profile == "off":
            self._active_profile = str(self.config.get("last_active_profile", "profile_1"))
            if self._active_profile not in PROFILE_IDS:
                self._active_profile = "profile_1"
        self.profile_bar.set_selected_key(self._active_profile, animate=True)

        if persist:
            self.config.set("active_profile", self._active_profile, autosave=False)
            self.config.set("last_active_profile", self._active_profile, autosave=False)
            self.config.set("active_mode", mode_id, autosave=False)
            self.config.set("last_active_mode", mode_id, autosave=False)
            self._persist_current_profile()

        for mid, tile in self._mode_tiles.items():
            tile.set_active(mid == mode_id)

        self.speed_bar.set_enabled_state(mode.supports_speed)
        self.lbl_speed_val.setEnabled(mode.supports_speed)

        self._sync_palette_buttons_enabled(mode)

        is_static = mode_id == "static"
        self.preview_widget.set_interactive(is_static)
        if is_static:
            self.lbl_preview_hint.set_static_text("Click zones")
        else:
            self.lbl_preview_hint.set_numeric_value(int(self.engine.target_fps), " FPS", animate=False)
        if persist:
            self.preview_widget.trigger_feedback_sweep()

        single_accent_modes = ("breathing_glow", "heartbeat", "matrix_pulse")
        multi_accent_modes = ("dual_clash", "audio_visualizer", "step_ladder")
        page_map = {
            "static": 0,
            "smooth_wave": 1,
            "ripple_type": 2,
            "pulse_scanner": 3,
            "aurora_rain": 4,
            "screen_ambilight": 5,
            **{mid: 7 for mid in multi_accent_modes},
            **{mid: 8 for mid in single_accent_modes},
        }
        if mode_id in multi_accent_modes:
            self._sync_accent_options_page(mode_id)
        elif mode_id in single_accent_modes:
            self._active_accent_mode_id = mode_id
            aup = self.config.get("accent_use_palette", {})
            use_pal = bool(aup.get(mode_id, mode_id != "matrix_pulse")) if isinstance(aup, dict) else (mode_id != "matrix_pulse")
            self.chk_single_palette.blockSignals(True)
            self.chk_single_palette.setChecked(use_pal)
            self.chk_single_palette.blockSignals(False)
            self._refresh_mode_accent_button(self.btn_single_accent, mode_id)
        elif mode_id == "pulse_scanner" and hasattr(self, "btn_pulse_accent"):
            aup = self.config.get("accent_use_palette", {})
            self.chk_pulse_palette.blockSignals(True)
            self.chk_pulse_palette.setChecked(bool(aup.get("pulse_scanner", True)) if isinstance(aup, dict) else True)
            self.chk_pulse_palette.blockSignals(False)
            self._refresh_mode_accent_button(self.btn_pulse_accent, "pulse_scanner")
        self.options_stack.setCurrentIndex(page_map.get(mode_id, 6))
        self.options_strip.updateGeometry()

        if mode_id == "system_monitor":
            self.lbl_generic_info.setText(
                "Z1–Z2 show CPU load (green to red)  •  Z3–Z4 show RAM usage (cyan to magenta)"
            )
            self.lbl_status_banner.setVisible(True)
        elif mode_id == "wpm_heatmap":
            self.lbl_generic_info.setText(
                "Shifts from cool blue through green and orange to red as typing speed climbs"
            )
            self.lbl_status_banner.setVisible(True)
        elif mode_id in ("ripple_type", "pulse_scanner", "aurora_rain", "screen_ambilight", "audio_visualizer"):
            self.lbl_status_banner.setVisible(True)
        else:
            self.lbl_generic_info.setText(
                "Rendered on the 24-zone virtual canvas with exponential smoothing"
            )
            self.lbl_status_banner.setVisible(False)

    def _set_power_state(self, enabled: bool, persist: bool = True) -> None:
        self.engine.set_lights_enabled(enabled)

        if not enabled:
            if self._active_profile in PROFILE_IDS:
                self.config.set("last_active_profile", self._active_profile, autosave=False)
            self._active_profile = "off"
            self.profile_bar.set_selected_key("off", animate=True)
            self.left_stack.setCurrentIndex(1)
            self.preview_widget.set_interactive(False)
            self.lbl_preview_hint.set_static_text("Off")
            black4 = ((0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0))
            black24 = tuple((0, 0, 0) for _ in range(VIRTUAL_ZONE_COUNT))
            self._latest_zones = black4
            self._latest_virtual_zones = black24
            self.preview_widget.set_zones(black4)
            self.preview_widget.set_virtual_zones(black24)
            self.header.set_zones(black4)
            for tile in self._mode_tiles.values():
                tile.set_active(False)
            if persist:
                self.config.set("active_profile", "off", autosave=False)
                self.config.set("active_mode", "off", autosave=True)
        else:
            target_prof = str(self.config.get("last_active_profile", "profile_1"))
            if target_prof not in PROFILE_IDS:
                target_prof = "profile_1"
            self._active_profile = target_prof
            self.profile_bar.set_selected_key(target_prof, animate=True)
            active = self.engine.active_mode
            target_mode_id = active.mode_id if active is not None else str(
                self.config.get("last_active_mode", "ripple_type")
            )
            if self.engine.get_mode(target_mode_id) is None and self.modes:
                target_mode_id = self.modes[0].mode_id
            if target_mode_id:
                self._select_mode(target_mode_id, persist=persist)

    def _on_hotkey_cycle_mode(self) -> None:
        """
        Ctrl+Alt+Space (Win32 RegisterHotKey with MOD_NOREPEAT):
        - If >= 2 favorite modes are starred: cycles Favorites -> Off -> first Favorite.
        - If < 2 favorite modes (0 or 1 starred): cycles all 20 modes -> Off -> first mode.
        """
        self.keycap_bar.flash_cycle()
        if not self.modes:
            return

        all_ids = [m.mode_id for m in self.modes]
        fav_set = set(self.config.get("favorite_modes", []))
        fav_ids = [mid for mid in all_ids if mid in fav_set]
        # Only restrict cycling to Favorites when at least 2 favorites exist
        cycle_ids = fav_ids if len(fav_ids) >= 2 else all_ids

        if not self.engine.lights_enabled:
            self._select_mode(cycle_ids[0], persist=True)
            return

        active = self.engine.active_mode
        if active is None or active.mode_id not in cycle_ids:
            self._select_mode(cycle_ids[0], persist=True)
            return

        idx = cycle_ids.index(active.mode_id)
        if idx + 1 < len(cycle_ids):
            self._select_mode(cycle_ids[idx + 1], persist=True)
        else:
            self._set_power_state(False, persist=True)

    def _on_hotkey_brightness_step(self, delta: int) -> None:
        """Ctrl+Alt+Up / Down (Win32 RegisterHotKey): Brightness 1..4."""
        self.keycap_bar.flash_brightness(delta)
        current = int(self.config.get("brightness", 4))
        target = max(1, min(4, current + int(delta)))
        if target != current:
            self._on_brightness_changed(target)

    def _on_ipc_command(self, command: str) -> None:
        """Handle lightweight CLI IPC commands (ON, OFF, TOGGLE, PROFILE:<id>, MODE:<id>)."""
        cmd = command.strip()
        upper = cmd.upper()
        if upper == "SHOW":
            self._restore_from_background()
        elif upper == "ON":
            self._set_power_state(True, persist=True)
        elif upper == "OFF":
            self._set_power_state(False, persist=True)
        elif upper == "TOGGLE":
            self._set_power_state(not self.engine.lights_enabled, persist=True)
        elif upper.startswith("PROFILE:"):
            pid = cmd.split(":", 1)[1].strip().lower()
            if pid in PROFILE_IDS:
                self._on_profile_tab_clicked(pid)
            elif pid == "off":
                self._set_power_state(False, persist=True)
            else:
                logger.warning("Ignoring unknown IPC profile '%s'.", pid)
        elif upper.startswith("MODE:"):
            mid = cmd.split(":", 1)[1].strip()
            if self.engine.get_mode(mid) is not None:
                self._select_mode(mid, persist=True)
            else:
                logger.warning("Ignoring unknown IPC mode '%s'.", mid)
        else:
            logger.warning("Ignoring unsupported IPC command: %r", command)

    @staticmethod
    def _format_speed_short(level: int) -> str:
        return {1: "Slow", 2: "Normal", 3: "Fast", 4: "Max"}.get(max(1, min(4, int(level))), "Max")

    def _apply_brightness_ui_and_engine(self, level: int, persist: bool = True) -> None:
        lvl = max(1, min(4, int(level)))
        self.brightness_bar.set_selected_key(lvl, animate=True)
        self.lbl_brightness_val.set_numeric_value(lvl * 25, "%", animate=True)
        self.engine.set_brightness(lvl)
        self.config.set("brightness", lvl, autosave=False)
        if persist:
            self._persist_current_profile()

    def _apply_speed_ui_and_engine(self, level: int, persist: bool = True) -> None:
        lvl = max(1, min(4, int(level)))
        self.speed_bar.set_selected_key(lvl, animate=True)
        self.lbl_speed_val.setText(self._format_speed_short(lvl))
        self.engine.set_speed(lvl)
        self.config.set("speed", lvl, autosave=False)
        if persist:
            self._persist_current_profile()

    def _apply_smoothness_ui_and_engine(self, value: int) -> None:
        v = max(0, min(100, int(value)))
        self.slider_smoothness.blockSignals(True)
        self.slider_smoothness.setValue(v)
        self.slider_smoothness.blockSignals(False)
        self.lbl_smoothness_val.set_numeric_value(v, "%", animate=True)
        self.engine.set_smoothness(v)
        self.config.set("smoothness", v, autosave=False)

    def _apply_palette_ui_and_engine(self, palette_name: str, persist: bool = True) -> None:
        if palette_name in self._palette_buttons:
            self._palette_buttons[palette_name].setChecked(True)
        self.config.set("palette", palette_name, autosave=False)
        ripple_mode = self.engine.get_mode("ripple_type")
        if ripple_mode is not None:
            ripple_mode.configure({"palette": palette_name})

        active = self.engine.active_mode
        if active is not None and active.mode_id == "static" and not self._loading_profile:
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
            self.engine.set_palette(palette_name)

        if persist:
            self._persist_current_profile()

    def _on_brightness_changed(self, level: int) -> None:
        self._apply_brightness_ui_and_engine(level, persist=True)

    def _on_speed_changed(self, level: int) -> None:
        self._apply_speed_ui_and_engine(level, persist=True)

    def _on_smoothness_changed(self, value: int) -> None:
        self.lbl_smoothness_val.set_numeric_value(value, "%", animate=False)
        self.engine.set_smoothness(value)
        self.config.set("smoothness", value, autosave=False)
        self._smoothness_save_timer.start()

    def _on_fps_selected(self, fps: int) -> None:
        self.engine.set_fps(fps)
        self.config.set("fps", int(fps), autosave=True)
        active = self.engine.active_mode
        if active is not None and active.mode_id != "static" and self.engine.lights_enabled:
            self.lbl_preview_hint.set_numeric_value(int(fps), " FPS", animate=True)

    def _on_palette_selected(self, palette_name: str) -> None:
        self._apply_palette_ui_and_engine(palette_name, persist=True)
        pbtn = self._palette_buttons.get(palette_name)
        if pbtn is not None and hasattr(self, "fx_overlay"):
            self.fx_overlay.emit_click_burst(
                pbtn,
                colors=get_palette(palette_name),
                radius=8.0,
                mote_count=6,
                max_expand=14.0,
            )
        self.header.trigger_confirm_pulse()
        self.preview_widget.trigger_feedback_sweep()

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

    def _sync_accent_options_page(self, mode_id: str) -> None:
        self._active_accent_mode_id = mode_id
        aup = self.config.get("accent_use_palette", {})
        use_pal = bool(aup.get(mode_id, mode_id != "matrix_pulse")) if isinstance(aup, dict) else (mode_id != "matrix_pulse")
        self.chk_mode_accent_palette.blockSignals(True)
        self.chk_mode_accent_palette.setChecked(use_pal)
        self.chk_mode_accent_palette.blockSignals(False)
        is_dual = mode_id == "dual_clash"
        is_audio = mode_id == "audio_visualizer"
        is_four_zone = mode_id in ("audio_visualizer", "step_ladder")
        self.lbl_accent_section.setText(
            "Dual Clash colors"
            if is_dual
            else ("Music Visualizer color" if is_audio else "Step Ladder colors")
        )
        self.chk_dual_sync_both.setVisible(is_dual or is_four_zone)
        self.chk_dual_sync_both.setText("Sync all" if is_four_zone else "Sync both")
        self.chk_dual_sync_both.setToolTip(
            "Keep all 4 zone colors the same" if is_four_zone else "Keep Left Orb and Right Orb the same color"
        )
        self.btn_dual_right_accent.setVisible(is_dual)
        self.btn_mode_accent.setVisible(not is_four_zone)
        for zbtn in self._audio_zone_buttons:
            zbtn.setVisible(is_four_zone)
        self.audio_style_row.setVisible(is_audio)
        if is_dual or is_four_zone:
            skey = (
                "audio_sync_all"
                if is_audio
                else ("step_ladder_sync_all" if mode_id == "step_ladder" else "dual_clash_sync_both")
            )
            sync_val = False if use_pal else bool(self.config.get(skey, False))
            self.chk_dual_sync_both.blockSignals(True)
            self.chk_dual_sync_both.setChecked(sync_val)
            self.chk_dual_sync_both.blockSignals(False)
        if is_audio:
            cur_as = str(self.config.get("audio_style", "center_out"))
            self.audio_style_bar.set_selected_key(
                "left_right" if cur_as == "left_right" else "center_out",
                animate=False,
            )
        self._refresh_accent_page_swatches(mode_id)

    def _set_audio_style(self, style: str) -> None:
        if style not in ("center_out", "left_right"):
            return
        self.config.set("audio_style", style, autosave=True)
        mode = self.engine.get_mode("audio_visualizer")
        if mode is not None:
            mode.configure({"audio_style": style})
            self.engine.request_refresh()

    def _zone_color_keys(self, mode_id: str) -> tuple[str, str]:
        if mode_id == "step_ladder":
            return "step_ladder_zone_colors", "step_ladder_sync_all"
        return "audio_zone_colors", "audio_sync_all"

    def _on_dual_sync_toggled(self, synced: bool) -> None:
        mid = self._active_accent_mode_id
        if mid in ("audio_visualizer", "step_ladder"):
            zkey, skey = self._zone_color_keys(mid)
        else:
            zkey, skey = "", "dual_clash_sync_both"
        self.config.set(skey, bool(synced), autosave=False)
        if synced:
            aup = dict(self.config.get("accent_use_palette", {}))
            aup[mid] = False
            if zkey:
                cur_z = self.config.get(zkey, DEFAULT_CONFIG[zkey])
                first = list(cur_z[0])
                self.config.set(zkey, [list(first) for _ in range(4)], autosave=False)
            else:
                ac = dict(self.config.get("accent_colors", {}))
                left = list(ac.get("dual_clash", [0, 210, 255]))
                self.config.set("dual_clash_right_color", left, autosave=False)
            self.config.set("accent_use_palette", aup, autosave=True)
            self.chk_mode_accent_palette.blockSignals(True)
            self.chk_mode_accent_palette.setChecked(False)
            self.chk_mode_accent_palette.blockSignals(False)
            self._refresh_accent_page_swatches(mid)
            self._sync_palette_buttons_enabled()
            mode = self.engine.get_mode(mid)
            if mode is not None:
                mode.configure(self.config.snapshot())
                self.engine.request_refresh()
        else:
            self.config.save()

    def _on_mode_accent_toggle(self, mode_id: str, use_palette: bool) -> None:
        aup = dict(self.config.get("accent_use_palette", {}))
        aup[mode_id] = bool(use_palette)
        self.config.set("accent_use_palette", aup, autosave=False)
        if mode_id in ("dual_clash", "audio_visualizer", "step_ladder") and use_palette and self.chk_dual_sync_both.isChecked():
            self.chk_dual_sync_both.blockSignals(True)
            self.chk_dual_sync_both.setChecked(False)
            self.chk_dual_sync_both.blockSignals(False)
            skey = (
                "audio_sync_all"
                if mode_id == "audio_visualizer"
                else ("step_ladder_sync_all" if mode_id == "step_ladder" else "dual_clash_sync_both")
            )
            self.config.set(skey, False, autosave=False)
        self.config.save()
        self._sync_palette_buttons_enabled()
        mode = self.engine.get_mode(mode_id)
        if mode is not None:
            mode.configure(self.config.snapshot())
            self.engine.request_refresh()

    def _sync_palette_buttons_enabled(self, mode: Any = None) -> None:
        if mode is None:
            mode = self.engine.active_mode
        if mode is None:
            return
        mid = mode.mode_id
        if mid == "ripple_type":
            use_pal = bool(self.config.get("reactive_use_palette", True))
            enabled = use_pal
            hint = "" if enabled else "(Custom)"
            tip = "Click to switch active color palette" if enabled else "Palette toggle is off (using custom Accent color)"
            if hasattr(self, "btn_reactive_color"):
                self.btn_reactive_color.setEnabled(not use_pal)
                self.btn_reactive_color.setToolTip(
                    "Turn off Palette to pick a custom Accent color" if use_pal else "Click to pick a custom Accent color"
                )
        elif mid in ("pulse_scanner", "breathing_glow", "heartbeat", "matrix_pulse", "dual_clash", "step_ladder", "audio_visualizer"):
            aup = self.config.get("accent_use_palette", {})
            use_pal = bool(aup.get(mid, mid != "matrix_pulse")) if isinstance(aup, dict) else (mid != "matrix_pulse")
            enabled = use_pal
            hint = "" if enabled else "(Custom)"
            tip = "Click to switch active color palette" if enabled else "Palette toggle is off (using custom color)"
            custom_on = not use_pal
            if mid == "pulse_scanner" and hasattr(self, "btn_pulse_accent"):
                self.btn_pulse_accent.setEnabled(custom_on)
                self.btn_pulse_accent.setToolTip(
                    "Turn off Palette to pick a custom Accent color" if use_pal else "Click to pick a custom Accent color"
                )
            elif mid in ("breathing_glow", "heartbeat", "matrix_pulse") and hasattr(self, "btn_single_accent"):
                self.btn_single_accent.setEnabled(custom_on)
                self.btn_single_accent.setToolTip(
                    "Turn off Palette to pick a custom Accent color" if use_pal else "Click to pick a custom Accent color"
                )
            elif hasattr(self, "btn_mode_accent"):
                self.btn_mode_accent.setEnabled(custom_on)
                self.btn_dual_right_accent.setEnabled(custom_on)
                for zbtn in getattr(self, "_audio_zone_buttons", ()):
                    zbtn.setEnabled(custom_on)
                for pbtn in getattr(self, "_accent_preset_buttons", ()):
                    pbtn.setEnabled(custom_on)
        else:
            enabled = bool(mode.supports_palette)
            hint = "" if enabled else "(Auto)"
            tip = "Click to switch active color palette" if enabled else "Auto-colored mode"
        for pbtn in self._palette_buttons.values():
            pbtn.setEnabled(enabled)
            pbtn.setToolTip(tip)
        self.lbl_palette_hint.setText(hint)

    def _pick_mode_accent_color(self, mode_id: str) -> None:
        ac = dict(self.config.get("accent_colors", {}))
        cur = ac.get(mode_id, [0, 230, 255])
        chosen = QColorDialog.getColor(QColor(cur[0], cur[1], cur[2]), self, "Select Accent Color")
        if not chosen.isValid():
            return
        rgb = [chosen.red(), chosen.green(), chosen.blue()]
        ac[mode_id] = rgb
        aup = dict(self.config.get("accent_use_palette", {}))
        aup[mode_id] = False
        self.config.set("accent_colors", ac, autosave=False)
        if mode_id == "dual_clash" and self.chk_dual_sync_both.isChecked():
            self.config.set("dual_clash_right_color", list(rgb), autosave=False)
        self.config.set("accent_use_palette", aup, autosave=True)
        if mode_id == "pulse_scanner":
            self.chk_pulse_palette.blockSignals(True)
            self.chk_pulse_palette.setChecked(False)
            self.chk_pulse_palette.blockSignals(False)
            self._refresh_mode_accent_button(self.btn_pulse_accent, mode_id)
        elif mode_id in ("breathing_glow", "heartbeat", "matrix_pulse"):
            self.chk_single_palette.blockSignals(True)
            self.chk_single_palette.setChecked(False)
            self.chk_single_palette.blockSignals(False)
            self._refresh_mode_accent_button(self.btn_single_accent, mode_id)
        else:
            self.chk_mode_accent_palette.blockSignals(True)
            self.chk_mode_accent_palette.setChecked(False)
            self.chk_mode_accent_palette.blockSignals(False)
            self._refresh_accent_page_swatches(mode_id)
        self._sync_palette_buttons_enabled()
        mode = self.engine.get_mode(mode_id)
        if mode is not None:
            mode.configure(self.config.snapshot())
            self.engine.request_refresh()

    def _pick_dual_clash_right_color(self) -> None:
        cur = self.config.get("dual_clash_right_color", [255, 40, 180])
        chosen = QColorDialog.getColor(QColor(cur[0], cur[1], cur[2]), self, "Select Right Orb Color")
        if not chosen.isValid():
            return
        rgb = [chosen.red(), chosen.green(), chosen.blue()]
        aup = dict(self.config.get("accent_use_palette", {}))
        aup["dual_clash"] = False
        if self.chk_dual_sync_both.isChecked():
            ac = dict(self.config.get("accent_colors", {}))
            ac["dual_clash"] = list(rgb)
            self.config.set("accent_colors", ac, autosave=False)
        self.config.set("dual_clash_right_color", rgb, autosave=False)
        self.config.set("accent_use_palette", aup, autosave=True)
        self.chk_mode_accent_palette.blockSignals(True)
        self.chk_mode_accent_palette.setChecked(False)
        self.chk_mode_accent_palette.blockSignals(False)
        self._refresh_accent_page_swatches("dual_clash")
        self._sync_palette_buttons_enabled()
        mode = self.engine.get_mode("dual_clash")
        if mode is not None:
            mode.configure(self.config.snapshot())
            self.engine.request_refresh()

    def _pick_audio_zone_color(self, zone_index: int) -> None:
        mid = self._active_accent_mode_id
        zkey, _skey = self._zone_color_keys(mid)
        colors = [list(c) for c in self.config.get(zkey, DEFAULT_CONFIG[zkey])]
        cur = colors[zone_index]
        title = "Step Ladder" if mid == "step_ladder" else "Music Visualizer"
        chosen = QColorDialog.getColor(QColor(cur[0], cur[1], cur[2]), self, f"Select {title} Zone {zone_index + 1}")
        if not chosen.isValid():
            return
        rgb = [chosen.red(), chosen.green(), chosen.blue()]
        if self.chk_dual_sync_both.isChecked():
            colors = [list(rgb) for _ in range(4)]
        else:
            colors[zone_index] = rgb
        aup = dict(self.config.get("accent_use_palette", {}))
        aup[mid] = False
        self.config.set(zkey, colors, autosave=False)
        self.config.set("accent_use_palette", aup, autosave=True)
        self.chk_mode_accent_palette.blockSignals(True)
        self.chk_mode_accent_palette.setChecked(False)
        self.chk_mode_accent_palette.blockSignals(False)
        self._refresh_accent_page_swatches(mid)
        self._sync_palette_buttons_enabled()
        mode = self.engine.get_mode(mid)
        if mode is not None:
            mode.configure(self.config.snapshot())
            self.engine.request_refresh()

    def _apply_accent_preset(self, preset_name: str) -> None:
        preset = STATIC_PRESETS.get(preset_name)
        if not preset:
            return
        mode_id = self._active_accent_mode_id
        ac = dict(self.config.get("accent_colors", {}))
        ac[mode_id] = list(preset[0])
        aup = dict(self.config.get("accent_use_palette", {}))
        aup[mode_id] = False
        self.config.set("accent_colors", ac, autosave=False)
        if mode_id == "dual_clash":
            right_rgb = list(preset[0]) if self.chk_dual_sync_both.isChecked() else list(preset[3])
            self.config.set("dual_clash_right_color", right_rgb, autosave=False)
        elif mode_id in ("audio_visualizer", "step_ladder"):
            zkey, _skey = self._zone_color_keys(mode_id)
            zcols = [list(preset[0]) for _ in range(4)] if self.chk_dual_sync_both.isChecked() else [list(c) for c in preset]
            self.config.set(zkey, zcols, autosave=False)
        self.config.set("accent_use_palette", aup, autosave=True)
        self.chk_mode_accent_palette.blockSignals(True)
        self.chk_mode_accent_palette.setChecked(False)
        self.chk_mode_accent_palette.blockSignals(False)
        self._refresh_accent_page_swatches(mode_id)
        self._sync_palette_buttons_enabled()
        mode = self.engine.get_mode(mode_id)
        if mode is not None:
            mode.configure(self.config.snapshot())
            self.engine.request_refresh()

    def _refresh_accent_page_swatches(self, mode_id: str) -> None:
        if mode_id in ("audio_visualizer", "step_ladder"):
            zkey, _skey = self._zone_color_keys(mode_id)
            colors = self.config.get(zkey, DEFAULT_CONFIG[zkey])
            for idx, zbtn in enumerate(self._audio_zone_buttons):
                self._style_swatch_button(zbtn, colors[idx], f"Z{idx + 1}")
            return
        ac = self.config.get("accent_colors", {})
        left_rgb = ac.get(mode_id, [0, 230, 255]) if isinstance(ac, dict) else [0, 230, 255]
        if mode_id == "dual_clash":
            self.btn_mode_accent.setMinimumWidth(0)
            self.btn_mode_accent.setMaximumWidth(16777215)
            self._style_swatch_button(self.btn_mode_accent, left_rgb, "Left Orb")
            right_rgb = self.config.get("dual_clash_right_color", [255, 40, 180])
            self._style_swatch_button(self.btn_dual_right_accent, right_rgb, "Right Orb")
        else:
            # Single-color modes use a compact "Accent" pill (matching Ripple Type & Pulse & Scanner)
            self.btn_mode_accent.setFixedWidth(92)
            self.btn_mode_accent.setText("Accent")
            r, g, b = int(left_rgb[0]), int(left_rgb[1]), int(left_rgb[2])
            self.btn_mode_accent.setToolTip(f"Accent: #{r:02X}{g:02X}{b:02X} (click to pick color)")
            self._style_swatch_button(self.btn_mode_accent, left_rgb, label=None, pad_x=12, weight=600)

    def _style_swatch_button(
        self,
        btn: QPushButton,
        rgb: Any,
        label: str | None = None,
        pad_x: int = 0,
        weight: int = 700,
    ) -> None:
        r, g, b = int(rgb[0]), int(rgb[1]), int(rgb[2])
        lum = 0.299 * r + 0.587 * g + 0.114 * b
        fg = "#090D16" if lum > 145 else "#F1F5F9"
        dr, dg, db = int(r * 0.28 + 18), int(g * 0.28 + 18), int(b * 0.28 + 22)
        if label is not None:
            btn.setText(f"{label}  •  #{r:02X}{g:02X}{b:02X}")
            btn.setToolTip(f"{label}: #{r:02X}{g:02X}{b:02X} (click to pick color)")
        pad_css = f"padding: 0px {pad_x}px; " if pad_x else ""
        btn.setStyleSheet(
            f"QPushButton {{ background-color: rgb({r},{g},{b}); color: {fg}; "
            f"border: none; border-radius: 7px; {pad_css}font-weight: {weight}; font-size: 11px; }} "
            f"QPushButton:disabled {{ background-color: rgb({dr},{dg},{db}); color: #64748B; }}"
        )

    def _refresh_mode_accent_button(self, btn: QPushButton, mode_id: str) -> None:
        ac = self.config.get("accent_colors", {})
        rgb = ac.get(mode_id, [0, 230, 255]) if isinstance(ac, dict) else [0, 230, 255]
        self._style_swatch_button(btn, rgb, label=None, pad_x=12, weight=600)

    def _set_aurora_submode(self, submode: str) -> None:
        self.config.set("aurora_submode", submode, autosave=True)
        mode = self.engine.get_mode("aurora_rain")
        if mode is not None:
            mode.configure({"aurora_submode": submode})

    def _on_ambilight_boost_changed(self, value: int) -> None:
        self.lbl_ambilight_boost.set_numeric_value(value, "%", animate=False)
        self.config.set("ambilight_boost", value, autosave=False)
        mode = self.engine.get_mode("screen_ambilight")
        if mode is not None:
            mode.configure({"ambilight_boost": value})
        self._ambilight_save_timer.start()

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
            fg = "#090D16" if lum > 145 else "#F1F5F9"
            btn.setText(f"Z{idx + 1}")
            btn.setToolTip(f"Zone {idx + 1}: #{r:02X}{g:02X}{b:02X} (click to pick color)")
            btn.setStyleSheet(
                f"background-color: rgb({r},{g},{b}); color: {fg}; "
                f"border: none; border-radius: 7px; font-weight: 700; font-size: 11px;"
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
        self._sync_palette_buttons_enabled()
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
        if self.chk_reactive_palette.isChecked():
            self.chk_reactive_palette.blockSignals(True)
            self.chk_reactive_palette.setChecked(False)
            self.chk_reactive_palette.blockSignals(False)
            self.config.set("reactive_use_palette", False, autosave=False)
        self.config.set("reactive_color", rgb, autosave=True)
        self._refresh_reactive_accent_button()
        self._sync_palette_buttons_enabled()
        mode = self.engine.get_mode("ripple_type")
        if mode is not None:
            mode.configure(self.config.snapshot())
            self.engine.request_refresh()

    def _refresh_reactive_accent_button(self) -> None:
        self._style_swatch_button(
            self.btn_reactive_color,
            self.config.get("reactive_color", [0, 230, 255]),
            label=None,
            pad_x=12,
            weight=600,
        )

    # ------------------------------------------------------------ Engine Signals

    def _on_frame_updated(self, zones: Any) -> None:
        if not self.engine.lights_enabled:
            return
        self._latest_zones = zones
        if self.isVisible() and not self.isMinimized():
            self.preview_widget.set_zones(zones)
            self.header.set_zones(zones)
            active = self.engine.active_mode
            if active is not None and active.mode_id in self._mode_tiles:
                self._mode_tiles[active.mode_id].set_live_zones(zones)

    def _on_virtual_frame_updated(self, v_zones: Any) -> None:
        if not self.engine.lights_enabled:
            return
        self._latest_virtual_zones = v_zones
        if self.isVisible() and not self.isMinimized():
            self.preview_widget.set_virtual_zones(v_zones)

    def _on_connection_changed(self, connected: bool, label: str, error: str) -> None:
        self.header.set_zone_count(self.driver.zone_count)
        self.header.set_connection_state(connected, label, error)

    def _on_status_changed(self, status_text: str) -> None:
        is_error_msg = bool(status_text) and (
            status_text.startswith("Mode error") or "failed" in status_text.lower()
        )
        if status_text and (self.engine.lights_enabled or is_error_msg):
            self.lbl_status_banner.setText(status_text)
            self.lbl_status_banner.setVisible(True)
        else:
            self.lbl_status_banner.setVisible(False)

    # ------------------------------------------------------------ Shutdown Lifecycle

    def closeEvent(self, event: QCloseEvent) -> None:
        # Pressing X always hides silently to background; only Quit App exits completely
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

    def _on_manual_check_update(self) -> None:
        if self._updating:
            return
        if self._pending_update is not None:
            self._open_update_url(self._pending_update.release_url)
            return
        if self._checking_update:
            return
        self.header.set_check_feedback("Checking…")
        self._maybe_check_for_updates(delay_sec=0.0, manual=True)

    def _on_update_check_finished(self, found: bool, ok: bool) -> None:
        if found:
            return
        if ok:
            self.header.set_check_feedback("Up to date", reset_after_ms=2200)
        else:
            self.header.set_check_feedback("Offline", reset_after_ms=2200)

    def _maybe_check_for_updates(self, delay_sec: float = 0.0, manual: bool = False) -> None:
        if self._updating or self._checking_update or self._pending_update is not None:
            return
        now = time.monotonic()
        if (
            not manual
            and self._last_update_ok_ts > 0.0
            and (now - self._last_update_ok_ts) < UPDATE_RECHECK_COOLDOWN_SEC
        ):
            return
        self._checking_update = True
        found_flag = [False]

        def _on_found(info: UpdateInfo) -> None:
            found_flag[0] = True
            self.hotkey_bridge.update_available.emit(info)

        def _done(ok: bool) -> None:
            self._checking_update = False
            if ok:
                self._last_update_ok_ts = time.monotonic()
            if manual:
                self.hotkey_bridge.update_check_finished.emit(found_flag[0], ok)

        check_for_updates_async(
            APP_VERSION,
            _on_found,
            delay_sec=delay_sec,
            on_complete=_done,
        )

    def _on_update_available(self, info: object) -> None:
        if isinstance(info, UpdateInfo):
            self._pending_update = info
            self.header.set_update_available(info.version, info.release_url)

    def _open_update_url(self, url: str) -> None:
        if self._updating:
            return
        info = self._pending_update
        can_auto = (
            info is not None
            and is_installed_via_setup()
            and bool(info.installer_url)
            and bool(info.checksums_url)
        )
        if not can_auto:
            if isinstance(url, str) and url.startswith("https://github.com/"):
                QDesktopServices.openUrl(QUrl(url))
            return

        reply = QMessageBox.question(
            self,
            "Update Available",
            f"Download and install LOQ RGB Controller {info.version}?\n\n"
            "The installer will be verified via SHA-256 and your settings will be preserved.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self._updating = True
        self.header.set_update_status("Downloading…", enabled=False)

        def _worker(upd: UpdateInfo = info) -> None:
            try:
                def _on_prog(pct: int) -> None:
                    label = "Verifying…" if pct >= 100 else f"Updating {pct}%"
                    self.hotkey_bridge.update_status.emit(label)

                installer_path = download_and_verify_installer(upd, on_progress=_on_prog)
                self.hotkey_bridge.update_ready.emit(str(installer_path))
            except Exception as exc:
                self.hotkey_bridge.update_failed.emit(str(exc))

        threading.Thread(target=_worker, name="LOQ-AutoUpdate", daemon=True).start()

    def _on_update_ready(self, installer_path: str) -> None:
        self.header.set_update_status("Installing…", enabled=False)
        try:
            launch_silent_installer(Path(installer_path))
            self.quit_application()
        except Exception as exc:
            self._on_update_failed(_format_update_error(exc))

    def _on_update_failed(self, detail: str) -> None:
        self._updating = False
        if self._pending_update is not None:
            self.header.set_update_available(
                self._pending_update.version, self._pending_update.release_url
            )
        QMessageBox.warning(
            self,
            "Update Failed",
            f"Automatic update could not be completed:\n{detail}\n\n"
            "You can download the release manually from GitHub.",
        )

    def _on_tray_icon_toggled(self, checked: bool) -> None:
        enabled = bool(checked)
        if not self._set_tray_icon_enabled(enabled) and enabled:
            self.chk_tray_icon.blockSignals(True)
            self.chk_tray_icon.setChecked(False)
            self.chk_tray_icon.blockSignals(False)
            return
        self.config.set("show_tray_icon", enabled, autosave=True)

    def _set_tray_icon_enabled(self, enabled: bool) -> bool:
        if not enabled:
            if self._tray_icon is not None:
                self._tray_icon.hide()
                self._tray_icon.deleteLater()
                self._tray_icon = None
            if self._tray_menu is not None:
                self._tray_menu.deleteLater()
                self._tray_menu = None
            return True

        if not QSystemTrayIcon.isSystemTrayAvailable():
            logger.warning("System tray is not available on this desktop session.")
            return False

        if self._tray_icon is None:
            tray = QSystemTrayIcon(self._app_icon, self)
            tray.setToolTip(f"LOQ RGB Controller {APP_VERSION}")
            menu = QMenu()

            act_open = QAction("Open LOQ RGB Controller", menu)
            act_open.triggered.connect(self._restore_from_background)
            menu.addAction(act_open)
            menu.addSeparator()

            for idx, pid in enumerate(PROFILE_IDS, start=1):
                act_p = QAction(f"Profile {idx}", menu)
                act_p.triggered.connect(lambda _c=False, p=pid: self._on_profile_tab_clicked(p))
                menu.addAction(act_p)

            act_toggle = QAction("Toggle LEDs (On / Off)", menu)
            act_toggle.triggered.connect(
                lambda _c=False: self._set_power_state(not self.engine.lights_enabled, persist=True)
            )
            menu.addAction(act_toggle)
            menu.addSeparator()

            act_quit = QAction("Quit", menu)
            act_quit.triggered.connect(self.quit_application)
            menu.addAction(act_quit)

            tray.setContextMenu(menu)
            tray.activated.connect(self._on_tray_activated)
            self._tray_menu = menu
            self._tray_icon = tray
        self._tray_icon.show()
        return True

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            if self.isVisible() and not self.isMinimized():
                self._hide_to_background()
            else:
                self._restore_from_background()

    def shutdown_cleanly(self) -> None:
        """Idempotent clean shutdown: stop IPC, hotkeys, raw input monitor, save config, stop engine."""
        if getattr(self, "_shutdown_done", False):
            return
        self._shutdown_done = True
        if hasattr(self, "_smoothness_save_timer") and self._smoothness_save_timer.isActive():
            self._smoothness_save_timer.stop()
            self._persist_current_profile()
        if hasattr(self, "_ambilight_save_timer") and self._ambilight_save_timer.isActive():
            self._ambilight_save_timer.stop()
        self._set_tray_icon_enabled(False)
        if self._instance_guard is not None:
            self._instance_guard.release()
        if hasattr(self, "hotkeys") and self.hotkeys is not None:
            self.hotkeys.stop()
        self.config.save()
        self.engine.stop(turn_off=bool(self.config.get("turn_off_on_exit", False)))
        get_internal_keyboard_monitor().stop()


def _resolve_initial_mode_id(
    initial_mode_override: str | None,
    saved_active_mode: str,
    last_active_mode: str,
    start_off: bool,
) -> str:
    """Choose startup mode ID without losing `last_active_mode` when waking from Off."""
    if initial_mode_override:
        return initial_mode_override
    if start_off or str(saved_active_mode).strip().lower() == "off":
        return str(last_active_mode or "ripple_type")
    return str(saved_active_mode)


def _format_update_error(exc: Exception) -> str:
    """Translate Defender/SmartScreen launch blocks into a clear user message."""
    winerr = getattr(exc, "winerror", None)
    if isinstance(exc, (FileNotFoundError, PermissionError)) or winerr in (2, 5, 225, 226):
        return (
            "The downloaded installer was blocked or quarantined (likely by Windows Defender / "
            f"SmartScreen).\nDetail: {exc}"
        )
    return str(exc)


def _detect_laptop_model() -> str:
    if sys.platform != "win32":
        return platform.node() or "Unknown"
    try:
        proc = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-Command",
                "(Get-CimInstance Win32_ComputerSystem | Select-Object -ExpandProperty Model)",
            ],
            capture_output=True,
            text=True,
            timeout=4.0,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
        )
        return (proc.stdout or "").strip() or "Windows PC"
    except Exception:
        return "Windows PC"


def build_diagnose_report(
    devices: list[dict[str, Any]] | None = None,
    model: str | None = None,
) -> str:
    """Build a read-only HID hardware diagnostic report for GitHub compatibility issues."""
    sys_model = model if model is not None else _detect_laptop_model()
    os_ver = f"{platform.system()} {platform.release()} (Build {platform.version()})"
    lines = [
        f"LOQ RGB Controller Diagnostic Report ({APP_VERSION})",
        f"System : {sys_model}",
        f"OS     : {os_ver}",
        f"Python : {platform.python_version()} ({'frozen' if is_frozen() else 'source'})",
        f"Targets: 24-Zone LampArray (VID=0x{VENDOR_ID:04X}, UsagePage=0x{LAMP_ARRAY_USAGE_PAGE:04X}, Usage=0x{LAMP_ARRAY_USAGE:04X})"
        f" | 4-Zone ITE (VID=0x{VENDOR_ID:04X}, UsagePage=0x{TARGET_USAGE_PAGE:04X}, Usage=0x{TARGET_USAGE:04X})",
        "",
        "Detected ITE HID Interfaces (VID 0x048D):",
    ]

    if devices is None:
        try:
            import hid
            devices = list(hid.enumerate(VENDOR_ID, 0))
        except Exception as exc:
            lines.append(f"  ERROR enumerating HID: {exc}")
            return "\n".join(lines) + "\n"

    if not devices:
        lines.append("  (none found — laptop may use white backlight or non-ITE RGB controller)")
    else:
        matched_4 = 0
        matched_24 = 0
        for d in devices:
            pid = int(d.get("product_id", 0))
            up = int(d.get("usage_page", 0))
            us = int(d.get("usage", 0))
            iface = d.get("interface_number", -1)
            prod = d.get("product_string") or "ITE HID"
            is_24 = (up == LAMP_ARRAY_USAGE_PAGE and us == LAMP_ARRAY_USAGE)
            is_4 = (
                up == TARGET_USAGE_PAGE
                and us == TARGET_USAGE
                and (pid & ITE_4ZONE_PID_MASK) == ITE_4ZONE_PID_PREFIX
            )
            if is_24:
                matched_24 += 1
                tag = " [MATCH 24-Zone LampArray]"
            elif is_4:
                matched_4 += 1
                tag = " [MATCH 4-Zone]"
            else:
                tag = ""
            lines.append(
                f"  - {prod} | PID=0x{pid:04X} | UsagePage=0x{up:04X} | Usage=0x{us:04X} | IF={iface}{tag}"
            )
        lines.append("")
        lines.append(
            f"Summary: {len(devices)} ITE interface(s) found, "
            f"{matched_24} matching 24-Zone LampArray, {matched_4} matching 4-Zone RGB target."
        )

    return "\n".join(lines) + "\n"


def _resolve_ipc_command_from_args(args: argparse.Namespace) -> str:
    """Map CLI arguments to the IPC command forwarded when an instance is already running."""
    if args.cmd:
        return str(args.cmd).upper()
    if args.profile:
        return f"PROFILE:{args.profile}"
    if args.mode:
        return f"MODE:{args.mode}"
    return "SHOW"


def main() -> int:
    parser = argparse.ArgumentParser(description="LOQ 4-Zone RGB Controller")
    parser.add_argument(
        "--mode",
        type=str,
        default=None,
        help="Set lighting mode ID (e.g., static, smooth_wave, breathing_glow).",
    )
    parser.add_argument(
        "--profile",
        choices=PROFILE_IDS,
        default=None,
        help="Switch to a saved profile (profile_1 .. profile_4).",
    )
    parser.add_argument(
        "--cmd",
        choices=("on", "off", "toggle", "show"),
        default=None,
        help="Control lighting state via CLI (forwarded to running instance via local IPC).",
    )
    parser.add_argument(
        "--minimized",
        action="store_true",
        help="Start silently in background without showing GUI, taskbar, or tray icon.",
    )
    parser.add_argument(
        "--diagnose",
        action="store_true",
        help="Dump read-only ITE HID hardware diagnostics to stdout and %%APPDATA%%\\LOQ-RGB-Controller\\loq-rgb-diagnose.txt.",
    )
    args, qt_args = parser.parse_known_args()

    if args.diagnose:
        report = build_diagnose_report()
        out_path = get_config_dir() / "loq-rgb-diagnose.txt"
        saved = False
        try:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(report, encoding="utf-8")
            saved = True
        except OSError as exc:
            logger.warning("Could not save diagnostic file %s: %s", out_path, exc)
        print(report, end="")
        if saved:
            print(f"\nSaved report to: {out_path}")
            print(r"Open %APPDATA%\LOQ-RGB-Controller\loq-rgb-diagnose.txt, copy its contents, and paste it into your GitHub Issue.")
        else:
            print(f"\nCould not save report to {out_path}. Please copy the output above and paste it into your GitHub Issue.")
        return 0

    # Single-instance guard: if already running, forward CLI command (or SHOW) via 127.0.0.1:49152
    ipc_cmd = _resolve_ipc_command_from_args(args)
    instance_guard = SingleInstanceGuard()
    if not instance_guard.acquire(initial_command=ipc_cmd):
        logger.info("Existing instance running in background — sent %s command and exiting.", ipc_cmd)
        return 0

    app = QApplication([sys.argv[0], *qt_args])
    app.setApplicationName("LOQ RGB Controller")
    app.setQuitOnLastWindowClosed(False)

    fonts = load_local_fonts()
    app.setStyleSheet(build_app_stylesheet(fonts))

    app_icon = load_app_icon()
    app.setWindowIcon(app_icon)

    power_override = args.cmd if args.cmd in ("on", "off", "toggle") else None
    window = MainWindow(
        app_icon=app_icon,
        fonts=fonts,
        initial_mode_override=args.mode,
        initial_profile_override=args.profile,
        initial_power_override=power_override,
        instance_guard=instance_guard,
    )
    app.aboutToQuit.connect(window.shutdown_cleanly)

    signal.signal(signal.SIGINT, lambda *_: window.quit_application())
    sig_timer = QTimer()
    sig_timer.start(250)
    sig_timer.timeout.connect(lambda: None)

    start_hidden = args.minimized or (args.cmd in ("on", "off", "toggle"))
    if not start_hidden:
        window.show()
    else:
        logger.info("Started silently in background. Re-launch app to show GUI.")

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
