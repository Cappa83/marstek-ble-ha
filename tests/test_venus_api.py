"""Offline regression for independent freshness of Venus BMS samples."""

import asyncio
from datetime import datetime, timedelta, timezone
from importlib import import_module

from test_ble_api import ble_api  # Load the existing isolated BLE/HA stubs.
from test_protocol import _frame

venus_api = import_module("marstek_ct.venus_api")
VenusDevice = import_module("marstek_ct.models").VenusDevice


def test_last_good_sample_is_independent_per_device(monkeypatch):
    devices = tuple(
        VenusDevice(f"02:00:00:00:00:0{i}", f"Synthetic {i}")
        for i in range(1, 4)
    )
    a, b, c = (device.key for device in devices)
    api = venus_api.MarstekVenusBleApi(object(), devices)
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    clock = start
    cycle = 0

    class Clock:
        @staticmethod
        def now(tz):
            assert tz == timezone.utc
            return clock

    monkeypatch.setattr(venus_api, "datetime", Clock, raising=False)

    async def fetch(device):
        if device.key == a and cycle in (1, 2, 3, 4):
            if cycle == 2:
                # A received frame that fails the existing parser.
                return venus_api.parse_venus_bms(b"invalid")
            raise ConnectionError("synthetic transport failure")
        if device.key == c and cycle == 0:
            raise ConnectionError("no initial sample")
        payload = bytearray(48)
        payload[8:10] = (42 if device.key == a else 65).to_bytes(2, "little")
        return venus_api.parse_venus_bms(_frame(0x14, bytes(payload)))

    monkeypatch.setattr(api, "_fetch_one", fetch)

    async def run():
        nonlocal clock, cycle
        initial = await api.async_fetch_all()
        assert initial[a]["soc"] == 42
        assert initial[a]["last_successful_sample"] == start.isoformat()
        assert initial[a]["last_poll_success"] is True
        assert initial[c]["last_successful_sample"] is None
        assert initial[c]["last_poll_success"] is False
        for cycle in range(1, 5):
            clock = start + timedelta(seconds=150 * cycle)
            current = await api.async_fetch_all()
            assert current[a]["soc"] == 42
            assert current[a]["last_successful_sample"] == start.isoformat()
            assert current[a]["last_poll_success"] is False
            for key in (b, c):
                assert current[key]["last_successful_sample"] == clock.isoformat()
                assert current[key]["last_poll_success"] is True
            assert initial[a]["last_poll_success"] is True
        cycle = 5
        clock = start + timedelta(seconds=750)
        recovered = await api.async_fetch_all()
        assert recovered[a]["soc"] == 42
        assert recovered[a]["last_successful_sample"] == clock.isoformat()
        assert recovered[a]["last_poll_success"] is True

    asyncio.run(run())
