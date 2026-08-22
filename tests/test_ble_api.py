"""BLE recovery regression tests without Home Assistant installed."""

from __future__ import annotations

import asyncio
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys
from types import ModuleType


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
