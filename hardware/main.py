import asyncio
from ble import BleService
from sensors import Sensors
    

class Main:
    def __init__(self):
        self._ble_service = BleService()
        self._sensors = Sensors(pins=[3,4])

    async def run(self) -> None:
        print("[Main] Starting loops...")
        asyncio.create_task(self._ble_service.loop_advertise())
        while True:
            sensor_values = self._sensors.read_sensors()
            sent = self._ble_service.send_all(sensor_values)
            if sensor_values:
                print(f"[Main] Loop tick | sent={sent}")
            await asyncio.sleep_ms(200)


if __name__ == "__main__":
    asyncio.run(Main().run())