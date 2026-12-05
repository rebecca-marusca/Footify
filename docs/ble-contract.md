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

The server returns `timestamp`, `left`, `right`, and `balanceScore`. Each foot has `side`, `sensors` (`sensorId`, `contact`, `rawGrams`, `grams`), `totalGrams`, and `status`. Contact strings are `none`, `low`, `medium`, `high`; foot status strings are `balanced`, `overloaded`, `heel heavy`, `forefoot heavy`. `Overloaded` is assigned to the heavier foot when its total is at least 1.25 times the other foot's total; otherwise each foot is classified by heel-versus-forefoot dominance or as balanced.

## Current two-sensor mixed demo

The current demo uses **one ESP32-C6 and two physical sensors**, mapped to two configurable positions in the paired ten-position packet. The other eight readings are deterministic synthetic values. The whole response is a simulated result, including balance and foot status. Full simulation offers independent leg scenarios or a separate manual mode with a level for every sensor. In a per-leg scenario, overloaded raises that leg's total load relative to the other leg. A future complete two-insole hardware setup is not implemented by this mixed demo.

Service: `4fafc201-1fb5-459e-8fcc-c5c9c331914b`. Read/notify characteristic: `1b9a473a-4493-4536-8b2b-9d4133488256`. The app scans by service UUID.

| Profile | Payload | Length |
| --- | --- | --- |
| `main` (legacy) | two unsigned 16-bit little-endian ADC readings | 4 bytes |
| `hw` (current) | unsigned 32-bit little-endian device timestamp, then two unsigned 16-bit little-endian ADC readings | 8 bytes |

Sensor order is firmware ADC order. Foot/position assignments are app setup, not decoded hardware fields. Neither format contains gram calibration. The app retains the unsigned device tick verbatim (it may wrap/reset), and uses phone monotonic receipt time for freshness.

Mixed packets append `source` metadata:

```json
{
  "mode": "mixed",
  "deviceId": "phone-visible-device-id",
  "firmwareProfile": "hw",
  "receivedAt": "2026-12-05T12:00:00Z",
  "deviceTimestampMs": 123456,
  "physicalReadings": [
    { "side": "left", "sensorId": "heel", "rawAdc": 812 },
    { "side": "left", "sensorId": "forefoot_medial", "rawAdc": 1200 }
  ]
}
```

The backend echoes `source` on each heat map. Full simulation uses `{"mode":"simulation"}`; omitted metadata retains the legacy real-data interpretation. Source mode cannot change within a WebSocket connection. Mixed metadata requires two distinct configured positions and physical receipt age below 3 seconds relative to the packet timestamp.

For compatibility, the evaluator input still uses `rawGrams` and the response uses `grams`, but in `mixed`/`simulation` mode these are **demo-scale values, not measured grams**. Each physical ADC reading is mapped as `clamp((raw - released) / (pressed - released), 0, 1) * 5000`. Equal reference endpoints are invalid. The current HW firmware samples and notifies at about 10 Hz, including unchanged values. The app composes packets at 10 Hz while tracking the physical receipt time independently; it pauses when disconnected, backgrounded, or stale. Legacy Main firmware suppresses unchanged samples, which may legitimately trigger the stale indicator.

Raw export is JSONL with `schemaVersion: 1`, `deviceId`, `firmwareProfile`, `receivedAt`, `receivedMonotonicMs`, optional `deviceTimestampMs`, and `rawAdc: [value0, value1]`. It contains no generated positions or model outputs. Monotonic time is relative to that phone runtime; `receivedAt` supplies the absolute receipt time. The share action is initiated by the user.

## Demo app connection

Run the backend in its default `demo` profile. The Expo app reads `EXPO_PUBLIC_FOOTIFY_API_URL` from `mobile/.env.local`; set it to `http://<computer LAN IP>:8080` so a physical iPhone can reach it. The app derives `/ws/telemetry` and requests `/api/v1/statistics/{day|week|month}?zone=<IANA zone>&dataset=demo`. `dataset=real` is the API default. Responses include `dataset`. Demo records are isolated in their own in-memory repository, even when the real repository uses Firestore. Mock replay also writes exclusively to demo history.

`localhost` on the iPhone means the phone itself. Demo mode requires no Firebase token. Statistics appear after the 60-second flush; the app refreshes every 15 seconds. The iPhone needs a rebuilt development client containing BLE/file-sharing native modules. See `../mobile/README.md` for setup and physical acceptance checks.
