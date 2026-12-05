# ble.py
import aioble
import asyncio
import bluetooth
import struct


SERVICE_UUID = bluetooth.UUID("4fafc201-1fb5-459e-8fcc-c5c9c331914b")
PRESSURE_ALL_UUID = bluetooth.UUID("1b9a473a-4493-4536-8b2b-9d4133488256")


class BleService:
    __slots__ = ("_name", "_adv_interval_us", "_char", "_connected")

    def __init__(self, name: str = "ESP32C6_Pressure", adv_interval_us: int = 250_000):
        self._name = name
        self._adv_interval_us = adv_interval_us
        self._connected = False

        ble = bluetooth.BLE()
        ble.active(True)
        ble.config(gap_name=self._name)

        service = aioble.Service(SERVICE_UUID)
        self._char = aioble.Characteristic(service, PRESSURE_ALL_UUID, read=True, notify=True)
        aioble.register_services(service)
        print(f"[BLE] Initialized as '{self._name}'")

    def _build_payload(self, values: list[int] | tuple[int, ...]) -> bytes:
        clamped = [max(0, min(65535, int(v))) for v in values]
        return struct.pack(f"<{len(clamped)}H", *clamped)

    def send_all(self, values: list[int] | tuple[int, ...]) -> bool:
        if not values:
            return False

        clamped = [max(0, min(65535, int(v))) for v in values]
        if not self._check_values(clamped):
            print(f"[BLE] Skipped send (unchanged): {clamped}")
            return False

<<<<<<< refs/remotes/origin/training_ai
        payload = self._build_payload(clamped)
        self._char.write(payload, send_update=True)
        print(f"[BLE] Sent values: {clamped} | bytes: {payload}")
=======
        timestamp_ms = time.ticks_ms()
        payload = self._build_payload(clamped, timestamp_ms)
        self._char.write(payload, send_update=True) #timestamp first, then values
        print(f"[BLE] Sent timestamp: {timestamp_ms} ms | values: {clamped} | bytes: {payload}")
>>>>>>> local
        return True

    async def loop_advertise(self) -> None:
        while True:
            self._connected = False
            print(f"[BLE] Advertising as '{self._name}'...")
            async with await aioble.advertise(
                self._adv_interval_us,
                name=self._name,
                services=[SERVICE_UUID],
            ) as conn:
                self._connected = True
                print(f"[BLE] Connected: {conn.device}")
                await conn.disconnected()
                print(f"[BLE] Disconnected: {conn.device}")

    def _check_values(self, values: list[int]) -> bool:
        if self._last_values is None or len(values) != len(self._last_values):
            self._last_values = list(values)
            return True

        for curr_val, last_val in zip(values, self._last_values):
            if curr_val != last_val:
                self._last_values = list(values)
                return True

        return False