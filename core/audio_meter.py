"""Lightweight zero-dependency Windows Core Audio peak meter (WASAPI IAudioMeterInformation).

Supports both:
- System output audio ("render") for Audio / Music Visualizer
- Microphone input ("capture") for Mic Reactive Mode

Gracefully returns (0.0, 0.0, 0.0) on non-Windows, CI, or systems without an active endpoint.
"""

from __future__ import annotations

import ctypes
import logging
import struct
import sys
import threading
import time
from ctypes import wintypes

logger = logging.getLogger(__name__)

# Flow enum values from mmdeviceapi.h
_E_RENDER = 0
_E_CAPTURE = 1
_E_CONSOLE = 0

_CLSCTX_ALL = 0x17
_COINIT_MULTITHREADED = 0x0


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


def _guid(text: str) -> _GUID:
    parts = text.strip("{}").split("-")
    b = bytes.fromhex(parts[3] + parts[4])
    return _GUID(
        int(parts[0], 16),
        int(parts[1], 16),
        int(parts[2], 16),
        (ctypes.c_ubyte * 8)(*b),
    )


_CLSID_MM_DEVICE_ENUMERATOR = _guid("BCDE0395-E52F-467C-8E3D-C4579291692E")
_IID_IMM_DEVICE_ENUMERATOR = _guid("A95664D2-9614-4F35-A746-DE8DB63617E6")
_IID_IAUDIO_METER_INFO = _guid("C02216F6-8C67-4B5B-9D00-D008E73E0064")


class _ComObj:
    """Minimal COM vtable caller for read-only WASAPI interfaces."""

    def __init__(self, ptr: ctypes.c_void_p) -> None:
        self.ptr = ptr

    def vcall(self, index: int, restype, *argtypes_and_args):
        vtable = ctypes.cast(self.ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        argtypes = [ctypes.c_void_p] + [a[0] for a in argtypes_and_args]
        args = [self.ptr] + [a[1] for a in argtypes_and_args]
        fn = ctypes.WINFUNCTYPE(restype, *argtypes)(vtable[index])
        return fn(*args)

    def release(self) -> None:
        if self.ptr:
            try:
                self.vcall(2, ctypes.c_ulong)
            except Exception:
                pass
            self.ptr = ctypes.c_void_p(None)


# winmm waveIn structures for active microphone capture (needed because
# IAudioMeterInformation returns 0.0 on idle capture endpoints without a stream).
_WAVE_MAPPER = wintypes.UINT(-1)
_WAVE_FORMAT_PCM = 1
_CALLBACK_NULL = 0
_WHDR_DONE = 0x00000001


class _WAVEFORMATEX(ctypes.Structure):
    _fields_ = [
        ("wFormatTag", wintypes.WORD),
        ("nChannels", wintypes.WORD),
        ("nSamplesPerSec", wintypes.DWORD),
        ("nAvgBytesPerSec", wintypes.DWORD),
        ("nBlockAlign", wintypes.WORD),
        ("wBitsPerSample", wintypes.WORD),
        ("cbSize", wintypes.WORD),
    ]


class _WAVEHDR(ctypes.Structure):
    _fields_ = [
        ("lpData", ctypes.c_char_p),
        ("dwBufferLength", wintypes.DWORD),
        ("dwBytesRecorded", wintypes.DWORD),
        ("dwUser", ctypes.c_size_t),
        ("dwFlags", wintypes.DWORD),
        ("dwLoops", wintypes.DWORD),
        ("lpNext", ctypes.c_void_p),
        ("reserved", ctypes.c_size_t),
    ]


class _WinmmMicReader:
    """Lightweight shared-mode winmm PCM capture reader returning live peak [0.0..1.0]."""

    _SAMPLE_RATE = 16000
    _CHUNK_SAMPLES = 512  # ~32 ms per chunk
    _NUM_BUFS = 3

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hwi = ctypes.c_void_p(None)
        self._buffers: list[ctypes.Array[ctypes.c_char]] = []
        self._headers: list[_WAVEHDR] = []
        self._available = False
        self._last_init_try = 0.0
        self._peak = 0.0

    @property
    def available(self) -> bool:
        return self._available

    def _ensure_open_locked(self) -> bool:
        if sys.platform != "win32":
            return False
        if self._hwi.value:
            return True
        now = time.monotonic()
        if (now - self._last_init_try) < 2.0:
            return False
        self._last_init_try = now

        try:
            winmm = ctypes.windll.winmm
            fmt = _WAVEFORMATEX(
                wFormatTag=_WAVE_FORMAT_PCM,
                nChannels=1,
                nSamplesPerSec=self._SAMPLE_RATE,
                nAvgBytesPerSec=self._SAMPLE_RATE * 2,
                nBlockAlign=2,
                wBitsPerSample=16,
                cbSize=0,
            )
            hwi = ctypes.c_void_p()
            rc = winmm.waveInOpen(
                ctypes.byref(hwi),
                _WAVE_MAPPER,
                ctypes.byref(fmt),
                0,
                0,
                _CALLBACK_NULL,
            )
            if rc != 0 or not hwi.value:
                self._available = False
                return False

            buf_bytes = self._CHUNK_SAMPLES * 2
            self._buffers = []
            self._headers = []
            for _ in range(self._NUM_BUFS):
                buf = ctypes.create_string_buffer(buf_bytes)
                hdr = _WAVEHDR(lpData=ctypes.cast(buf, ctypes.c_char_p), dwBufferLength=buf_bytes)
                winmm.waveInPrepareHeader(hwi, ctypes.byref(hdr), ctypes.sizeof(hdr))
                winmm.waveInAddBuffer(hwi, ctypes.byref(hdr), ctypes.sizeof(hdr))
                self._buffers.append(buf)
                self._headers.append(hdr)

            winmm.waveInStart(hwi)
            self._hwi = hwi
            self._available = True
            return True
        except Exception as exc:
            logger.debug("Winmm mic capture open failed: %s", exc)
            self._close_locked()
            return False

    def read(self) -> tuple[float, float, float]:
        with self._lock:
            if not self._ensure_open_locked():
                return (0.0, 0.0, 0.0)
            try:
                winmm = ctypes.windll.winmm
                frame_peak = 0.0
                got_chunk = False
                for idx, hdr in enumerate(self._headers):
                    if hdr.dwFlags & _WHDR_DONE:
                        got_chunk = True
                        n_bytes = min(int(hdr.dwBytesRecorded), int(hdr.dwBufferLength))
                        n_bytes -= n_bytes % 2
                        if n_bytes >= 2:
                            raw = self._buffers[idx].raw[:n_bytes]
                            samples = struct.unpack(f"<{n_bytes // 2}h", raw)[::2]
                            if samples:
                                mx = max(abs(s) for s in samples) / 32768.0
                                if mx > frame_peak:
                                    frame_peak = mx
                        hdr.dwBytesRecorded = 0
                        winmm.waveInAddBuffer(self._hwi, ctypes.byref(hdr), ctypes.sizeof(hdr))
                if got_chunk:
                    self._peak = max(0.0, min(1.0, frame_peak))
                return (self._peak, self._peak, self._peak)
            except Exception as exc:
                logger.debug("Winmm mic read failed: %s", exc)
                self._close_locked()
                return (0.0, 0.0, 0.0)

    def _close_locked(self) -> None:
        if self._hwi.value and sys.platform == "win32":
            winmm = ctypes.windll.winmm
            try:
                winmm.waveInReset(self._hwi)
                for hdr in self._headers:
                    try:
                        winmm.waveInUnprepareHeader(self._hwi, ctypes.byref(hdr), ctypes.sizeof(hdr))
                    except Exception:
                        pass
                winmm.waveInClose(self._hwi)
            except Exception:
                pass
        self._hwi = ctypes.c_void_p(None)
        self._buffers.clear()
        self._headers.clear()
        self._available = False
        self._peak = 0.0

    def close(self) -> None:
        with self._lock:
            self._close_locked()


class AudioPeakMeter:
    """Thread-safe Windows Core Audio peak reader (master, left, right in [0.0, 1.0])."""

    def __init__(self, flow: str = "render") -> None:
        self._flow = _E_CAPTURE if flow == "capture" else _E_RENDER
        self._mic: _WinmmMicReader | None = _WinmmMicReader() if self._flow == _E_CAPTURE else None
        self._lock = threading.Lock()
        self._meter: _ComObj | None = None
        self._last_init_try: float = 0.0
        self._com_inited: bool = False
        self._available: bool = False

    @property
    def available(self) -> bool:
        if self._mic is not None:
            return self._mic.available
        return self._available

    def _ensure_meter(self) -> _ComObj | None:
        if sys.platform != "win32":
            return None
        if self._meter is not None:
            return self._meter
        now = time.monotonic()
        if (now - self._last_init_try) < 2.0:
            return None
        self._last_init_try = now

        try:
            ole32 = ctypes.windll.ole32
            if not self._com_inited:
                ole32.CoInitializeEx(None, _COINIT_MULTITHREADED)
                self._com_inited = True

            enum_ptr = ctypes.c_void_p()
            hr = ole32.CoCreateInstance(
                ctypes.byref(_CLSID_MM_DEVICE_ENUMERATOR),
                None,
                _CLSCTX_ALL,
                ctypes.byref(_IID_IMM_DEVICE_ENUMERATOR),
                ctypes.byref(enum_ptr),
            )
            if hr != 0 or not enum_ptr.value:
                self._available = False
                return None
            enumerator = _ComObj(enum_ptr)

            dev_ptr = ctypes.c_void_p()
            try:
                # IMMDeviceEnumerator::GetDefaultAudioEndpoint (vtable index 4)
                hr = enumerator.vcall(
                    4,
                    ctypes.HRESULT,
                    (ctypes.c_int, self._flow),
                    (ctypes.c_int, _E_CONSOLE),
                    (ctypes.POINTER(ctypes.c_void_p), ctypes.byref(dev_ptr)),
                )
            finally:
                enumerator.release()

            if hr != 0 or not dev_ptr.value:
                self._available = False
                return None
            device = _ComObj(dev_ptr)

            meter_ptr = ctypes.c_void_p()
            try:
                # IMMDevice::Activate (vtable index 3)
                hr = device.vcall(
                    3,
                    ctypes.HRESULT,
                    (ctypes.POINTER(_GUID), ctypes.byref(_IID_IAUDIO_METER_INFO)),
                    (wintypes.DWORD, _CLSCTX_ALL),
                    (ctypes.c_void_p, None),
                    (ctypes.POINTER(ctypes.c_void_p), ctypes.byref(meter_ptr)),
                )
            finally:
                device.release()

            if hr != 0 or not meter_ptr.value:
                self._available = False
                return None
            self._meter = _ComObj(meter_ptr)
            self._available = True
            return self._meter
        except Exception as exc:
            logger.debug("AudioPeakMeter (%s) unavailable: %s", self._flow, exc)
            self._available = False
            return None

    def read(self) -> tuple[float, float, float]:
        """Return (peak_master, peak_left, peak_right) normalized to [0.0, 1.0]."""
        if self._mic is not None:
            return self._mic.read()
        with self._lock:
            meter = self._ensure_meter()
            if meter is None:
                return (0.0, 0.0, 0.0)
            try:
                peak = ctypes.c_float(0.0)
                # IAudioMeterInformation::GetPeakValue (vtable index 3)
                hr = meter.vcall(3, ctypes.c_long, (ctypes.POINTER(ctypes.c_float), ctypes.byref(peak)))
                if hr != 0:
                    self._close_locked()
                    return (0.0, 0.0, 0.0)
                master = max(0.0, min(1.0, float(peak.value)))

                # Try stereo channels (index 4: GetMeteringChannelCount, index 5: GetChannelsPeakValues)
                ch_count = wintypes.UINT(0)
                hr_c = meter.vcall(4, ctypes.c_long, (ctypes.POINTER(wintypes.UINT), ctypes.byref(ch_count)))
                if hr_c == 0 and ch_count.value >= 2:
                    n = min(int(ch_count.value), 8)
                    buf = (ctypes.c_float * n)()
                    hr_v = meter.vcall(
                        5,
                        ctypes.c_long,
                        (wintypes.UINT, n),
                        (ctypes.POINTER(ctypes.c_float), buf),
                    )
                    if hr_v == 0:
                        left = max(0.0, min(1.0, float(buf[0])))
                        right = max(0.0, min(1.0, float(buf[1])))
                        return (master, left, right)
                return (master, master, master)
            except Exception:
                self._close_locked()
                return (0.0, 0.0, 0.0)

    def _close_locked(self) -> None:
        if self._meter is not None:
            self._meter.release()
            self._meter = None
        self._available = False

    def close(self) -> None:
        if self._mic is not None:
            self._mic.close()
            return
        with self._lock:
            self._close_locked()
            if self._com_inited and sys.platform == "win32":
                try:
                    ctypes.windll.ole32.CoUninitialize()
                except Exception:
                    pass
                self._com_inited = False
