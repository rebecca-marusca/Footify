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

Each foot must contain exactly five distinct, non-empty sensor IDs. `rawGrams` must be finite; valid values are clamped to 0–5,000 g for evaluation. Timestamps are ISO-8601 instants and `timeZone` is an IANA zone used to assign local calendar dates. Sequence numbers are non-negative and monotonic per device session.

## Live response

The server returns `timestamp`, `left`, `right`, and `balanceScore`. Each foot has `side`, `sensors` (`sensorId`, `contact`, `rawGrams`, `grams`), `totalGrams`, and `status`. Contact strings are `none`, `low`, `medium`, `high`; foot status strings are `balanced`, `overloaded`, `heel heavy`, `forefoot heavy`.

## Hardware values to fill from ESP32 firmware

The phone-side config must supply the ESP32-C6 device name/filter, service UUID, characteristic UUID, reconnect policy, and binary decoder. Suggested binary v1 payload: version byte, unsigned 16-bit sequence, then ten unsigned 16-bit little-endian gram readings in a documented left-then-right sensor order. The actual UUIDs, device name, sensor order, and framing remain firmware-owned and must be confirmed before live BLE integration. These values are intentionally not embedded in the backend.
