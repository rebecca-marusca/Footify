# BLE to backend telemetry contract

BLE scanning and decoding belong to the phone client. The client sends one paired JSON packet to the Spring Boot WebSocket endpoint at `/ws/telemetry`; the backend returns a `HeatMap` JSON object on that connection.

## Incoming packet

```json
{
  "timestamp": "2026-12-05T12:00:00Z",
  "sequence": 42,
  "timeZone": "Europe/Bucharest",
  "left": [
    { "sensorId": "heel", "rawGrams": 1200 },
    { "sensorId": "midfoot_medial", "rawGrams": 600 },
    { "sensorId": "midfoot_lateral", "rawGrams": 600 },
    { "sensorId": "forefoot_medial", "rawGrams": 900 },
    { "sensorId": "forefoot_lateral", "rawGrams": 900 }
  ],
  "right": [
    { "sensorId": "heel", "rawGrams": 1100 },
    { "sensorId": "midfoot_medial", "rawGrams": 650 },
    { "sensorId": "midfoot_lateral", "rawGrams": 650 },
    { "sensorId": "forefoot_medial", "rawGrams": 950 },
    { "sensorId": "forefoot_lateral", "rawGrams": 950 }
  ]
}
```

Each foot must contain exactly five distinct, non-empty sensor IDs. The demo IDs are `heel`, `midfoot_medial`, `midfoot_lateral`, `forefoot_medial`, and `forefoot_lateral`. `rawGrams` must be finite; valid values are clamped to 0–5,000 g for evaluation. Timestamps are ISO-8601 instants and `timeZone` is an IANA zone used to assign local calendar dates. Sequence numbers are non-negative and strictly increasing for each WebSocket connection. Timestamps must also increase on that connection.

## Live response

The server returns `timestamp`, `left`, `right`, and `balanceScore`. Each foot has `side`, `sensors` (`sensorId`, `contact`, `rawGrams`, `grams`), `totalGrams`, and `status`. Contact strings are `none`, `low`, `medium`, `high`; foot status strings are `balanced`, `overloaded`, `heel heavy`, `forefoot heavy`.

## Hardware values to fill from ESP32 firmware

There are **two ESP32-C6 BLE devices**, one per foot. The phone must identify each device's side, subscribe to five sensor readings from each, and combine a recent left and right reading into one `SensorPacket`. The backend accepts only paired packets; it does not scan for BLE devices or decode firmware bytes. If one sole is disconnected or stale, stop emitting pairs until both are current. Do not copy one sole's last value indefinitely.

The phone-side config must supply the device name/filter, service and characteristic UUIDs, side-identity rule, sensor order, binary decoder, and reconnect policy from the actual firmware. Byte order, units, packet framing, and side-field location remain unconfirmed; do not assume a ten-sensor frame from one device. The mock source in `mobile/src/telemetry/mock-sole-stream.ts` produces the JSON contract without BLE and can be replaced by a two-device BLE source later.

## Demo app connection

Run the backend in its default `demo` profile. The Expo app reads `EXPO_PUBLIC_FOOTIFY_API_URL` from `mobile/.env.local`; set it to `http://<computer LAN IP>:8080` so a physical iPhone can reach it. The app derives `ws://<computer LAN IP>:8080/ws/telemetry` for live data and calls `/api/v1/statistics/{day|week|month}?zone=<IANA zone>` for history. `localhost` on the iPhone means the phone itself. Demo mode uses in-memory storage and does not require a Firebase token. Statistics appear after the backend's 60-second flush; the app refreshes every 15 seconds. Production authentication and Firestore require a separately configured deployment.
