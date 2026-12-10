"""BLE recovery regression tests without Home Assistant installed."""

from __future__ import annotations

import asyncio
import logging
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys
from types import ModuleType

import pytest


def _load_ble_api():
    root = Path(__file__).resolve().parents[1]
    integration_path = root / "custom_components" / "marstek_ct"

    bleak = ModuleType("bleak")
    bleak.BleakClient = object
    sys.modules["bleak"] = bleak

    connector = ModuleType("bleak_retry_connector")

    async def establish_connection(*_args, **_kwargs):
        raise AssertionError("Unexpected BLE connection attempt")

    connector.establish_connection = establish_connection
    sys.modules["bleak_retry_connector"] = connector

    homeassistant = ModuleType("homeassistant")
    homeassistant.__path__ = []
    components = ModuleType("homeassistant.components")
    components.__path__ = []
    bluetooth = ModuleType("homeassistant.components.bluetooth")
    bluetooth.async_ble_device_from_address = lambda *_args, **_kwargs: None
    bluetooth.async_last_service_info = lambda *_args, **_kwargs: None
    core = ModuleType("homeassistant.core")
    core.HomeAssistant = object
    sys.modules.update(
        {
            "homeassistant": homeassistant,
            "homeassistant.components": components,
            "homeassistant.components.bluetooth": bluetooth,
            "homeassistant.core": core,
        }
    )

    package = ModuleType("marstek_ct")
    package.__path__ = [str(integration_path)]
    sys.modules["marstek_ct"] = package

    spec = spec_from_file_location("marstek_ct.ble_api", integration_path / "ble_api.py")
    assert spec is not None and spec.loader is not None
    module = module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


ble_api = _load_ble_api()


class _WriteFailureClient:
    is_connected = True

    def __init__(self) -> None:
        self.disconnect_called = False

    async def write_gatt_char(self, *_args, **_kwargs) -> None:
        raise ConnectionError("org.bluez.Error.Failed Not connected")

    async def disconnect(self) -> None:
        self.disconnect_called = True


class _HangingDisconnectClient:
    is_connected = True

    def __init__(self) -> None:
        self.cancelled = False

    async def disconnect(self) -> None:
        try:
            await asyncio.Future()
        finally:
            self.cancelled = True


def test_failed_gatt_request_drops_stale_connection() -> None:
    async def run() -> None:
        api = ble_api.MarstekCtBleApi(object(), "18:ce:df:98:a8:d7")
        client = _WriteFailureClient()
        api._client = client
        api._tx_char = object()
        api._rx_char = object()

        try:
            await api.async_fetch_data()
        except ConnectionError as err:
            assert "Not connected" in str(err)
        else:
            raise AssertionError("Expected the GATT write failure to propagate")

        assert client.disconnect_called
        assert api._client is None
        assert api._tx_char is None
        assert api._rx_char is None
        assert api._response_future is None

    asyncio.run(run())


def test_hanging_disconnect_is_bounded() -> None:
    async def run() -> None:
        api = ble_api.MarstekCtBleApi(object(), "18:ce:df:98:a8:d7")
        client = _HangingDisconnectClient()
        api._client = client
        api._tx_char = object()
        api._rx_char = object()
        original_timeout = ble_api.DISCONNECT_TIMEOUT
        ble_api.DISCONNECT_TIMEOUT = 0.01
        try:
            await asyncio.wait_for(api._drop_connection(), timeout=0.2)
        finally:
            ble_api.DISCONNECT_TIMEOUT = original_timeout

        assert client.cancelled
        assert api._client is None
        assert api._tx_char is None
        assert api._rx_char is None
        assert not api._closing

    asyncio.run(run())


def _frame(command: int, payload: bytes = b"") -> bytes:
    raw = bytes([0x73, len(payload) + 5, 0x23, command]) + payload
    checksum = 0
    for byte in raw:
        checksum ^= byte
    return raw + bytes([checksum])


# Synthetic HME-4 v124-compatible fixture, not a firmware 104 capture.
_RUNTIME = _frame(
    0x03, bytes.fromhex("7c e7 00 e8 00 e9 00 83 ff 80 02 f1 ff f4 01 aa bb")
)
_UNRELATED = _frame(0x14, b"\x01\x02")
_INVALID = _UNRELATED[:-1] + bytes([_UNRELATED[-1] ^ 1])


class _NotificationClient:
    is_connected = True

    def __init__(self, api, notifications=()) -> None:
        self.api = api
        self.notifications = notifications
        self.writes = []
        self.disconnect_called = False

    async def write_gatt_char(self, characteristic, data, *, response) -> None:
        self.writes.append((characteristic, data, response))
        for raw in self.notifications:
            self.api._notification(None, bytearray(raw))

    async def disconnect(self) -> None:
        self.disconnect_called = True
        self.is_connected = False


def _connected_api(notifications=()):
    api = ble_api.MarstekCtBleApi(object(), "18:ce:df:98:a8:d7")
    client = _NotificationClient(api, notifications)
    api._client = client
    api._tx_char = object()
    api._rx_char = object()
    return api, client


def _rx_messages(caplog):
    return [
        record.getMessage()
        for record in caplog.records
        if record.getMessage().startswith("Marstek CT BLE RX FF02:")
    ]


def test_debug_logs_all_notifications_and_preserves_runtime_result(caplog) -> None:
    caplog.set_level(logging.DEBUG, logger=ble_api.__name__)

    async def run() -> None:
        api, client = _connected_api((_INVALID, _UNRELATED, _RUNTIME))
        tx_char = api._tx_char
        data = await api.async_fetch_data()

        assert client.writes == [(tx_char, bytes.fromhex("73 05 23 03 56"), False)]
        assert data == {
            "device_version": 124,
            "voltage_a": 231,
            "voltage_b": 232,
            "voltage_c": 233,
            "phase_a_power": -125,
            "phase_b_power": 640,
            "phase_c_power": -15,
            "total_power": 500,
            "ble_rssi": None,
        }
        assert not client.disconnect_called
        assert api._response_future is None
        assert api._request_notification_count == 3
        assert "TX FF01:" in caplog.text
        assert "raw=73 05 23 03 56" in caplog.text
        assert "write returned:" in caplog.text
        assert "response timeout:" not in caplog.text

        messages = _rx_messages(caplog)
        assert len(messages) == 3
        for message, raw in zip(messages, (_INVALID, _UNRELATED, _RUNTIME)):
            assert f"address={api.address}" in message
            assert f"len={len(raw)} pending=True raw={raw.hex(' ')}" in message
        assert "Ignoring invalid Marstek CT BLE frame" in caplog.text
        assert "cmd=0x14" in caplog.text

    asyncio.run(run())


@pytest.mark.parametrize("raw", [_INVALID, _UNRELATED, _RUNTIME, b""])
def test_unsolicited_notifications_logged_before_filtering(caplog, raw) -> None:
    caplog.set_level(logging.DEBUG, logger=ble_api.__name__)
    api, _ = _connected_api()
    api._notification(None, bytearray(raw))
    messages = _rx_messages(caplog)
    assert len(messages) == 1
    assert f"len={len(raw)} pending=False raw={raw.hex(' ')}" in messages[0]
    assert api._response_future is None
    assert api._request_notification_count == 0


def test_debug_logging_is_opt_in_and_invalid_warning_remains(caplog) -> None:
    caplog.set_level(logging.INFO, logger=ble_api.__name__)

    async def run() -> None:
        api, client = _connected_api((_INVALID, _UNRELATED, _RUNTIME))
        data = await api.async_fetch_data()
        assert data["total_power"] == 500
        assert not client.disconnect_called

    asyncio.run(run())
    assert not _rx_messages(caplog)
    assert "TX FF01:" not in caplog.text
    assert _UNRELATED.hex(" ") not in caplog.text
    assert _RUNTIME.hex(" ") not in caplog.text
    assert "Ignoring invalid Marstek CT BLE frame" in caplog.text
    assert f"raw={_INVALID.hex(' ')}" in caplog.text


@pytest.mark.parametrize("notifications", [(), (_INVALID,), (_UNRELATED,), (_INVALID, _UNRELATED)])
def test_timeout_counts_notifications_without_accepting_wrong_frames(
    caplog, monkeypatch, notifications
) -> None:
    assert ble_api.RESPONSE_TIMEOUT == 3.0
    monkeypatch.setattr(ble_api, "RESPONSE_TIMEOUT", 0.1)
    caplog.set_level(logging.DEBUG, logger=ble_api.__name__)

    async def run() -> None:
        api, client = _connected_api(notifications)
        # Simulate the counter left behind by a previous successful request.
        api._request_notification_count = 99
        with pytest.raises(TimeoutError):
            await api.async_fetch_data()

        assert client.disconnect_called
        assert api._client is None
        assert api._tx_char is None
        assert api._rx_char is None
        assert api._response_future is None
        assert api._request_notification_count == len(notifications)
        assert f"timeout=0.1s notifications={len(notifications)}" in caplog.text
        assert len(_rx_messages(caplog)) == len(notifications)

    asyncio.run(run())


def test_completed_future_is_not_overwritten_by_duplicate_notification(caplog) -> None:
    caplog.set_level(logging.DEBUG, logger=ble_api.__name__)

    async def run() -> None:
        api, _ = _connected_api()
        future = asyncio.get_running_loop().create_future()
        api._response_future = future
        api._notification(None, bytearray(_RUNTIME))
        api._notification(None, bytearray(_RUNTIME))
        assert future.result() == _RUNTIME
        assert api._request_notification_count == 1
        assert "pending=True" in _rx_messages(caplog)[0]
        assert "pending=False" in _rx_messages(caplog)[1]

    asyncio.run(run())


def test_short_runtime_frame_is_logged_but_not_accepted(caplog) -> None:
    caplog.set_level(logging.DEBUG, logger=ble_api.__name__)
    raw = _frame(0x03, b"\x68")

    async def run() -> None:
        api, client = _connected_api((raw,))
        with pytest.raises(ValueError, match="payload too short"):
            await api.async_fetch_data()
        assert client.disconnect_called
        assert api._response_future is None

    asyncio.run(run())
    assert f"raw={raw.hex(' ')}" in _rx_messages(caplog)[0]
    assert "response timeout:" not in caplog.text


def test_response_arriving_after_write_is_accepted(caplog, monkeypatch) -> None:
    caplog.set_level(logging.DEBUG, logger=ble_api.__name__)

    async def run() -> None:
        api, client = _connected_api()

        async def write(*_args, **_kwargs):
            loop = asyncio.get_running_loop()
            loop.call_soon(api._notification, None, bytearray(_UNRELATED))
            loop.call_soon(api._notification, None, bytearray(_RUNTIME))

        monkeypatch.setattr(client, "write_gatt_char", write)
        assert (await api.async_fetch_data())["total_power"] == 500
        assert api._request_notification_count == 2
        assert api._response_future is None
        assert not client.disconnect_called

    asyncio.run(run())
    messages = [record.getMessage() for record in caplog.records]
    write_index = next(i for i, msg in enumerate(messages) if "write returned:" in msg)
    rx_index = next(i for i, msg in enumerate(messages) if "RX FF02:" in msg)
    assert write_index < rx_index


def test_gatt_write_timeout_is_not_reported_as_response_timeout(
    caplog, monkeypatch
) -> None:
    caplog.set_level(logging.DEBUG, logger=ble_api.__name__)

    async def run() -> None:
        api, client = _connected_api()

        async def write(*_args, **_kwargs):
            raise TimeoutError("GATT write timed out")

        monkeypatch.setattr(client, "write_gatt_char", write)
        with pytest.raises(TimeoutError, match="GATT write timed out"):
            await api.async_fetch_data()
        assert client.disconnect_called
        assert api._response_future is None

    asyncio.run(run())
    assert "TX FF01:" in caplog.text
    assert "write returned:" not in caplog.text
    assert "response timeout:" not in caplog.text
