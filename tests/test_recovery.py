"""
Unit Tests for Single Instance Protection, Lifecycle, Power Notifications,
and Credential Manager.
"""

import pytest
from app.single_instance import SingleInstanceGuard
from app.lifecycle import PowerNotificationListener, WindowsStartupManager
from security.credential_manager import CredentialManager


def test_single_instance_guard():
    mutex_name = "Local\\Test_AURA_Mutex"
    guard1 = SingleInstanceGuard(mutex_name=mutex_name)
    assert guard1.is_already_running() is False

    # Second instance attempting to acquire the same mutex
    guard2 = SingleInstanceGuard(mutex_name=mutex_name)
    assert guard2.is_already_running() is True

    # Release guard1
    guard1.release()


def test_power_notification_listener():
    sleep_called = []
    wake_called = []

    listener = PowerNotificationListener(
        on_sleep=lambda: sleep_called.append(1),
        on_wake=lambda: wake_called.append(1)
    )

    # Simulate PBT_APMSUSPEND
    listener.handle_power_broadcast(0x0004)
    assert len(sleep_called) == 1

    # Simulate PBT_APMRESUMEAUTOMATIC
    listener.handle_power_broadcast(0x0012)
    assert len(wake_called) == 1


def test_credential_manager_masking():
    assert CredentialManager.mask_key(None) == "Not Configured"
    assert CredentialManager.mask_key("short") == "********"
    assert CredentialManager.mask_key("AIzaSyB1234567890abcdefghijklmnopqr") == "AIzaSy...opqr"


def test_windows_startup_manager():
    # Test setting startup enabled and disabled
    assert WindowsStartupManager.set_startup_enabled(True, start_minimized=True) is True
    assert WindowsStartupManager.is_startup_enabled() is True

    exe_path = WindowsStartupManager.get_executable_path(start_minimized=True)
    assert "--startup" in exe_path

    # Disable startup
    assert WindowsStartupManager.set_startup_enabled(False) is True
    assert WindowsStartupManager.is_startup_enabled() is False

    # Re-enable for the user
    assert WindowsStartupManager.set_startup_enabled(True, start_minimized=True) is True
    assert WindowsStartupManager.is_startup_enabled() is True

