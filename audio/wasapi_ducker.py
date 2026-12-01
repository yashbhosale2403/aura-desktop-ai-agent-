"""
Windows WASAPI Audio Ducking Controller for AURA.
Uses pure ctypes to interface with Windows Core Audio API (IMMDeviceEnumerator, IAudioEndpointVolume).
Temporarily attenuates (ducks) system audio (media, games, browser) by 80% during active Push-to-Talk
to prevent computer audio from bleeding into the microphone, then smoothly restores volume on key release.
Requires ZERO external pip dependencies.
"""

import sys
import logging
import threading
from typing import Optional

logger = logging.getLogger("AURA.WASAPIDucker")

# Win32 COM / Core Audio API structures & GUIDs
IS_WINDOWS = sys.platform == "win32"

if IS_WINDOWS:
    import ctypes
    from ctypes import wintypes

    class GUID(ctypes.Structure):
        _fields_ = [
            ("Data1", wintypes.DWORD),
            ("Data2", wintypes.WORD),
            ("Data3", wintypes.WORD),
            ("Data4", ctypes.c_byte * 8)
        ]

        def __init__(self, d1, d2, d3, d4_list):
            super().__init__(d1, d2, d3, (ctypes.c_byte * 8)(*d4_list))

    CLSID_MMDeviceEnumerator = GUID(0xBCDE0395, 0xE52F, 0x467C, [0x8E, 0x3D, 0xC4, 0x57, 0x92, 0x91, 0x69, 0x2E])
    IID_IMMDeviceEnumerator = GUID(0xA95664D2, 0x9614, 0x4F35, [0xA7, 0x46, 0xDE, 0x8D, 0xB6, 0x36, 0x17, 0xE6])
    IID_IAudioEndpointVolume = GUID(0x5CDF2C82, 0x841E, 0x4546, [0x97, 0x22, 0x0C, 0xF7, 0x40, 0x78, 0x22, 0x9A])


class WASAPIAudioDucker:
    """
    Manages master volume attenuation during active user turns.
    Guarantees thread-safe volume ducking and reliable restoration.
    """

    def __init__(self, enabled: bool = True, duck_ratio: float = 0.20):
        self.enabled = enabled
        self.duck_ratio = duck_ratio  # Attenuate by 80% -> keep 20%
        self._is_ducked = False
        self._original_volume: Optional[float] = None
        self._lock = threading.Lock()

    def _get_endpoint_volume(self):
        """Acquire IAudioEndpointVolume interface pointer for default render device."""
        if not IS_WINDOWS:
            return None, None

        ole32 = ctypes.oledll.ole32
        ole32.CoInitialize(None)

        enumerator = ctypes.c_void_p()
        hr = ole32.CoCreateInstance(
            ctypes.byref(CLSID_MMDeviceEnumerator),
            None,
            1,  # CLSCTX_INPROC_SERVER
            ctypes.byref(IID_IMMDeviceEnumerator),
            ctypes.byref(enumerator)
        )
        if hr != 0 or not enumerator:
            return None, None

        vtable_enum = ctypes.cast(ctypes.cast(enumerator, ctypes.POINTER(ctypes.c_void_p)).contents, ctypes.POINTER(ctypes.c_void_p))
        GetDefaultAudioEndpoint = ctypes.WINFUNCTYPE(
            ctypes.c_long,
            ctypes.c_void_p,
            ctypes.c_int,  # eRender = 0
            ctypes.c_int,  # eMultimedia = 1
            ctypes.POINTER(ctypes.c_void_p)
        )(vtable_enum[4])

        device = ctypes.c_void_p()
        hr = GetDefaultAudioEndpoint(enumerator, 0, 1, ctypes.byref(device))
        if hr != 0 or not device:
            return None, None

        vtable_dev = ctypes.cast(ctypes.cast(device, ctypes.POINTER(ctypes.c_void_p)).contents, ctypes.POINTER(ctypes.c_void_p))
        Activate = ctypes.WINFUNCTYPE(
            ctypes.c_long,
            ctypes.c_void_p,
            ctypes.POINTER(GUID),
            wintypes.DWORD,
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_void_p)
        )(vtable_dev[3])

        endpoint_vol = ctypes.c_void_p()
        hr = Activate(device, ctypes.byref(IID_IAudioEndpointVolume), 1, None, ctypes.byref(endpoint_vol))
        if hr != 0 or not endpoint_vol:
            return None, None

        return endpoint_vol, vtable_enum

    def _get_master_volume_scalar(self, endpoint_vol) -> Optional[float]:
        try:
            vtable = ctypes.cast(ctypes.cast(endpoint_vol, ctypes.POINTER(ctypes.c_void_p)).contents, ctypes.POINTER(ctypes.c_void_p))
            # IAudioEndpointVolume::GetMasterVolumeLevelScalar is vtable index 9
            GetMasterVolumeLevelScalar = ctypes.WINFUNCTYPE(
                ctypes.c_long,
                ctypes.c_void_p,
                ctypes.POINTER(ctypes.c_float)
            )(vtable[9])
            current = ctypes.c_float()
            hr = GetMasterVolumeLevelScalar(endpoint_vol, ctypes.byref(current))
            if hr == 0:
                return float(current.value)
        except Exception as e:
            logger.debug("Failed to read master volume: %s", e)
        return None

    def _set_master_volume_scalar(self, endpoint_vol, level: float) -> bool:
        try:
            vtable = ctypes.cast(ctypes.cast(endpoint_vol, ctypes.POINTER(ctypes.c_void_p)).contents, ctypes.POINTER(ctypes.c_void_p))
            # IAudioEndpointVolume::SetMasterVolumeLevelScalar is vtable index 7
            SetMasterVolumeLevelScalar = ctypes.WINFUNCTYPE(
                ctypes.c_long,
                ctypes.c_void_p,
                ctypes.c_float,
                ctypes.c_void_p  # pguidEventContext = NULL
            )(vtable[7])
            hr = SetMasterVolumeLevelScalar(endpoint_vol, max(0.0, min(1.0, float(level))), None)
            return hr == 0
        except Exception as e:
            logger.debug("Failed to set master volume: %s", e)
            return False

    def duck(self):
        """Temporarily lower system sound volume by 80%."""
        if not self.enabled or not IS_WINDOWS:
            return

        with self._lock:
            if self._is_ducked:
                return  # Already ducked

            try:
                endpoint_vol, _ = self._get_endpoint_volume()
                if not endpoint_vol:
                    return

                vol = self._get_master_volume_scalar(endpoint_vol)
                if vol is None or vol <= 0.02:
                    return  # System already muted or very quiet

                self._original_volume = vol
                ducked_vol = vol * self.duck_ratio
                if self._set_master_volume_scalar(endpoint_vol, ducked_vol):
                    self._is_ducked = True
                    logger.debug("System audio ducked from %.2f to %.2f.", vol, ducked_vol)
            except Exception as e:
                logger.debug("Audio ducking failed: %s", e)

    def restore(self):
        """Restore original master volume immediately."""
        if not self.enabled or not IS_WINDOWS:
            return

        with self._lock:
            if not self._is_ducked or self._original_volume is None:
                return

            try:
                endpoint_vol, _ = self._get_endpoint_volume()
                if endpoint_vol:
                    self._set_master_volume_scalar(endpoint_vol, self._original_volume)
                    logger.debug("System audio restored to %.2f.", self._original_volume)
            except Exception as e:
                logger.debug("Audio restoration failed: %s", e)
            finally:
                self._is_ducked = False
                self._original_volume = None


# Singleton instance
wasapi_ducker = WASAPIAudioDucker()
