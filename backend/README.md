# Footify backend

Kotlin/Spring Boot telemetry backend. Java 21 is required. Open the repository root as the Gradle project; its wrapper includes this backend module.

## Run in demo mode

The default `demo` profile uses an in-memory repository and demo authentication. From the repository root, start the app with `./gradlew :backend:bootRun` (or `gradlew.bat :backend:bootRun` on Windows), then replay a scenario:

```http
POST http://localhost:8080/api/v1/demo/replay
Content-Type: application/json

{"scenario":"balanced","count":100}
```

Supported scenarios: `balanced`, `heel-heavy`, `forefoot-heavy`, `overloaded`. Each response entry is a live `HeatMap` from the same processing path used by `/ws/telemetry`; the endpoint force-flushes replay data so statistics are queryable immediately.

Run the unit tests from the repository root with `./gradlew :backend:test` (or `gradlew.bat :backend:test` on Windows).

## Firestore deployment

Activate a non-demo profile, set `FOOTIFY_FIREBASE_ENABLED=true`, `FIREBASE_PROJECT_ID`, and Application Default Credentials (or a service-account credential source). The service verifies Firebase ID tokens for REST and WebSocket connections and stores minute buckets and daily rollups in Firestore. Configure Firebase security and credentials outside source control.

Statistics: `GET /api/v1/statistics/{day|week|month|year}?zone=Europe/Bucharest`. Optional `from` and `to` use inclusive ISO local dates and must be provided together. `dataset=real` is the default; use `dataset=demo` for mock/mixed recordings. Responses identify the dataset. Demo recordings always use a separate in-memory repository and are never written to Firestore. Replay results are now found in the demo dataset.

The iPhone mixed demo sends `source.mode=mixed` with two original ADC readings and receipt metadata. Its ten-position packet contains eight generated readings, so all evaluated results are simulated; gram-named wire fields contain demo-scale values. See `../docs/ble-contract.md` and `../mobile/README.md`.
