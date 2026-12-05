import time

SENSORS_PINS = [3, 4]
READ_INTERVAL_MS = 100


class Sensors:
    def __init__(self, pins: list[int] | None = None):
        self._pins = pins if pins is not None else SENSORS_PINS
        self._adcs = self._init_adcs(self._pins)
        self._last_time = time.ticks_ms()

    def _init_adcs(self, pins: list[int]) -> list:
        try:
            from machine import ADC, Pin
            return [ADC(Pin(pin), atten=ADC.ATTN_11DB) for pin in pins]
        except (ImportError, AttributeError, OSError) as e:
            print(f"[Sensors] ADC init failed: {e}")
            return []

    def read_sensors(self) -> list[int]:
        if not self._adcs:
            return []

        current_time = time.ticks_ms()
        if time.ticks_diff(current_time, self._last_time) >= READ_INTERVAL_MS:
            self._last_time = current_time
            values = [adc.read() for adc in self._adcs]
            print(f"[Sensors] Values: {values}")
            return values
        return []
