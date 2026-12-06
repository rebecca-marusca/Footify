# Sole Signal

**Real-time insole pressure feedback for athletes and trainers.** Sole Signal is a hackathon prototype that connects an ESP32 pressure-sensing insole to a mobile app. It visualizes foot loading, calculates a balance score, and explores gait and fatigue trends across a session.

> **Prototype scope:** The current hardware provides **two physical pressure readings** from one ESP32. The mobile app places them at two configurable positions in a ten-position, two-foot layout and generates the other eight readings. The resulting heatmap, foot statuses, balance score, and analysis are **demonstration outputs**. Demo-scale values called `grams` in the API are not calibrated force measurements or a validated whole-foot assessment.

## What the prototype shows

- **Home:** Bluetooth connection state, a two-foot pressure map, the current balance score, and live gait analysis when the analysis service is available.
- **Timeline:** Weekly and monthly balance summaries and the latest session report. When recorded statistics are unavailable, parts of the timeline use illustrative seeded data.
- **Sensor visualization:** Five positions per foot (two forefoot, two midfoot, one heel), with smaller colored points interpolated between sensor positions. The horizontal legend runs from low pressure in blue to high pressure in red.
- **Session analysis:** Algorithmic gait classification, anomaly and fatigue indicators, coaching suggestions, and end-of-session reporting. The currently integrated path does not require a trained model or an external AI service.

## Architecture

```mermaid
flowchart LR
    H[ESP32-C6<br/>2 ADC sensors] -- BLE notifications --> M[Expo / React Native<br/>iPhone app]
    M -- WebSocket telemetry --> B[Spring Boot backend<br/>port 8080]
    B -- Live heatmap and balance --> M
    B -- 2-second telemetry chunks --> A[FastAPI analysis service<br/>port 8000]
    A -- Gait, fatigue, reports --> B
    B -- Analysis and statistics API --> M
    A --> S[(Local SQLite)]
    B --> D[(In-memory demo history)]
```

The phone decodes the ESP32's BLE payload and composes a packet with five readings per foot. The Kotlin backend validates and evaluates that packet, returns live pressure and balance data over the WebSocket, and forwards short chunks to the Python service. The mobile app accesses analysis through the Kotlin backend; it does not call the Python service directly. If analysis is unavailable, the pressure map can continue to operate.

| Area | Implementation | Responsibility |
| --- | --- | --- |
| Firmware | MicroPython, `hardware/` | Read two ADC inputs and notify the phone over BLE. |
| Mobile | Expo SDK 58, React Native, Expo Router, `mobile/` | BLE connection, demo composition, pressure map, Home and Timeline UI. |
| Telemetry API | Kotlin, Spring Boot, Java 21, `backend/` | Validate packets, calculate live results, aggregate demo statistics, and proxy analysis. |
| Analysis | Python, FastAPI, `server/` | Extract windowed features, generate insights and reports, persist analysis data in SQLite. |

The present firmware sends an **8-byte little-endian notification**: a 32-bit device timestamp followed by two 16-bit ADC readings. Its configured read interval is **300 ms** (about 3.3 readings per second). The app considers a physical reading stale after three seconds without a notification. See the [BLE and telemetry contract](docs/ble-contract.md) for packet formats and source metadata.

## Balance and interpretation

The backend compares pressure-time integrals over the current window:

```text
Balance Score = 100 × (1 − |left integral − right integral| / (left integral + right integral))
```

A 50/50 split scores 100; a 55/45 split scores 90. Heel-heavy and forefoot-heavy statuses compare loading in those regions. An overloaded status is assigned when one foot carries at least 1.25 times the other foot's total. In this **mixed demo**, these calculations include generated positions, so they demonstrate the product behavior rather than measured bilateral biomechanics.

The analysis service works on 10-second windows and currently uses rules and statistics for its integrated gait, anomaly, fatigue, and coaching path. Reliable step analysis needs denser, validated physical data than this two-sensor, approximately 3.3 Hz prototype provides. Treat the analysis cards as an interface and pipeline demonstration, not medical or performance conclusions.

## Run locally

### Requirements

- **Java 21** for the Gradle/Spring Boot backend. Use the repository root as the Gradle project in IntelliJ IDEA.
- **Python 3.13** for the analysis service, following its [setup guide](server/README.md).
- **Node.js and npm** for the Expo app. Node 24 is used for the mobile test command.
- For an **iPhone BLE demo**, a Mac with Xcode, an iPhone, and a signed Expo development build containing the native BLE module. Expo Go cannot supply this project's native BLE code.
- A local network on which the phone can reach the computer running the backend.

Start each service in a separate terminal, in this order:

**1. Analysis service**

```sh
cd server
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python run.py
```

The Python service listens on port 8000 by default. Windows activation and launch commands are in the [server README](server/README.md). The pressure map can still work if this service is stopped; analysis endpoints then become unavailable.

**2. Telemetry backend**

```sh
./gradlew :backend:bootRun
```

On Windows, use `gradlew.bat :backend:bootRun`. The default `demo` profile listens on port 8080, uses demo authentication, and stores demo statistics in memory. Restarting it clears that history. It expects the Python service at `http://localhost:8000` unless the analysis URL is configured differently in [`backend/src/main/resources/application.yml`](backend/src/main/resources/application.yml).

**3. Mobile app**

```sh
cd mobile
cp .env.example .env.local
npm ci
npx expo start --dev-client
```

In `mobile/.env.local`, set the API URL variable supplied by [`.env.example`](mobile/.env.example) to the computer's reachable LAN address, for example `http://192.168.1.20:8080`. `localhost` on an iPhone refers to the phone itself. Install a development build on the iPhone before opening the Metro server; on a configured Mac, run `npx expo run:ios --device` from `mobile/`. Rebuild after changing native dependencies or app configuration. See the [mobile setup guide](mobile/README.md) and [Expo's development-build documentation](https://docs.expo.dev/develop/development-builds/introduction/) for details.

The current Home screen starts with the pressure map offline until BLE readings arrive. Its connection control starts or stops the BLE connection. The firmware and app must use the same BLE service and payload profile; see the [telemetry contract](docs/ble-contract.md).

## Verify the project

```sh
./gradlew :backend:test
cd server && .venv/bin/python -m pytest -q
cd ../mobile && npm test
npx expo lint
npx tsc --noEmit
```

Run the backend, server, and mobile commands in their respective directories. These checks cover code behavior, but they do not prove physical BLE reception, native installation, sustained sampling, or sensor calibration. The [mobile acceptance checklist](mobile/README.md#physical-acceptance-checks-must-be-done-on-the-iphone) describes the device tests.

## Data, configuration, and limitations

- **Demo isolation:** Mixed and simulated packets are identified by source metadata. The Kotlin demo profile keeps their statistics in an in-memory repository separate from real-data storage. The analysis service maintains its own local SQLite data.
- **Optional integrations:** Non-demo backend configuration supports Firebase authentication and Firestore. The Python service can optionally mirror selected records to Firestore and can optionally use Claude to phrase coaching text. Neither integration is required for the local demo.
- **Prototype constraints:** Two readings cannot reconstruct measured pressure across both feet. ADC reference values scale the demo display but do not calibrate physical grams. The present sampling interval is below the analysis service's stated target for reliable step detection. Timeline seed values are illustrative where historical data is absent.
- **Next validation steps:** Connect and calibrate all ten planned physical positions, raise the sample rate, test BLE and network recovery on device, and compare outputs with repeated athlete trials before using the scores for decisions.

## Repository guide

| Path | Contents |
| --- | --- |
| [`mobile/`](mobile/README.md) | Expo client, BLE handling, UI, local setup, and device acceptance checks. |
| [`backend/`](backend/README.md) | Spring Boot telemetry API, scoring, demo storage, and optional Firestore configuration. |
| [`server/`](server/README.md) | FastAPI analysis pipeline, SQLite storage, simulator, and analysis API documentation. |
| [`hardware/`](hardware/) | ESP32 sensor polling and BLE notification firmware. |
| [`docs/ble-contract.md`](docs/ble-contract.md) | BLE payload, mobile packet, backend response, and demo source contract. |

## License

Released under the [MIT License](LICENSE).
