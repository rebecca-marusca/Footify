# Sole Signal iPhone demo

One ESP32 supplies two physical ADC readings. The app maps them to two positions in a ten-position demo and generates the other eight. Kotlin supplies the heat map, statuses, balance score and isolated demo statistics. The Python analysis server (`server/`, `python run.py`) adds the **Gait analysis** card on Home (activity, cadence, load split, alerts, every 10 s) and the **Last session analysis** card in Timeline (report after you leave Home). It is rule-based, not trained AI. Without it the heat map still works and the cards say the server is offline.

All mixed and simulated results are demonstration values, not measured grams or a measured whole-foot balance assessment.

## Start the backend and app

Use Java 21. From the repository root:

```powershell
$env:JAVA_HOME = 'C:\Users\User\.jdks\ms-21.0.12'
.\gradlew.bat :backend:bootRun
```

In `mobile`, set `EXPO_PUBLIC_FOOTIFY_API_URL` in `.env.local` to `http://<computer LAN IP>:8080`. Use the same reachable network on the iPhone. Then:

```powershell
npm ci
npx expo start --dev-client
```

Backend demo storage is in memory. History appears after the next 60-second flush and refreshes every 15 seconds; restarting the backend clears demo history.

## Build the iPhone client

BLE and file sharing are native dependencies: the previously installed development build must be rebuilt. The BLE config plugin adds the Bluetooth permission. Allow both Bluetooth and Local Network on the phone.

The installed app was built locally, not through EAS. Use the same Mac/Xcode signing setup and the existing bundle identifier `com.anonymous.footify`. No Expo project ID is needed. From `mobile` on that Mac:

```sh
npm ci
npx expo prebuild --platform ios
npx expo run:ios --device
```

Choose the physical iPhone and the same development signing team previously used. `expo prebuild` applies the configured native plugins; do not hand-edit generated iOS files. Copy/configure the LAN backend URL in the Mac checkout's `.env.local` as well. After installation, subsequent JavaScript changes can use `npx expo start --dev-client`.

A Windows checkout cannot run Xcode or install this native iOS build. A successful Metro export is not a native build or physical BLE test. Reloading JavaScript in the old development client will not install BLE or file-sharing native code.

## Use the demo

1. Start in **Full simulation** to check the server connection. Choose a scenario independently for each leg, or use the equal-load and left/right-overloaded presets. A foot is marked overloaded when it carries at least 1.25 times the other foot's load; choosing the overloaded scenario for one leg raises that leg's load relative to the other. **Manual sensors** is a separate simulation mode with a 0–100% control for every sensor.
2. Select **Connect hardware**. Keep the ESP32 advertising and the app in the foreground. This prototype connects to the first device advertising the configured service; keep only the intended prototype advertising nearby.
3. Keep Device setup on **HW** for the firmware in this branch: timestamp plus two values (8 bytes). **Main** remains available for older 4-byte firmware. Then Apply setup.
4. Assign each sensor to its intended demo position. Defaults are left heel and left forefoot-medial. The two assignments must differ.
5. Release a sensor and capture its released reference, then press it and capture its pressed reference. Apply setup. Defaults are 0 and 4095; this scales values into the demo, not physical grams. Falling ADC under pressure is supported.
6. Confirm both raw ADC values and the assigned displayed inputs respond. The other eight inputs follow the selected deterministic scenario.
7. Open Demo history after a minute. Mixed and simulation data share the demo dataset, isolated from real records.
8. Tap **Export raw physical readings** to share a JSONL file through the iPhone share sheet. Files are stored in the app documents directory and survive app reload. The export can recover the latest file after reload. Only actual decoded notifications are recorded; no generated samples or computed scores enter this file.

Settings survive navigation during the current app process; after a full app restart, reapply device assignments/references. Acquisition pauses on backgrounding or navigation away from the home screen. Returning starts a new WebSocket connection and demo balance accumulation.

Three seconds without a physical notification pauses mixed telemetry. Disconnecting pauses immediately. The current HW firmware sends each reading, including unchanged values, at about 10 Hz. Older Main firmware suppresses unchanged values and may pause even while connected. Full simulation is an explicitly selected fallback, never an automatic replacement for missing hardware.

## Automated checks

Use Node 24 (the tests load TypeScript using Node's built-in support).

```powershell
npm test
npx tsc --noEmit
npm run lint
npx expo export --platform ios --output-dir dist-ios-check
```

From the repository root run `.\gradlew.bat :backend:test` with Java 21.

Against a **fresh** running demo backend:

```powershell
$env:FOOTIFY_TEST_BACKEND_URL = 'http://127.0.0.1:8080'
npm run verify:backend
```

The integration check sends real WebSocket messages, exercises four scenarios and mixed metadata, checks statistics isolation, and checks malformed/stale input rejection.

## Physical acceptance checks (must be done on the iPhone)

- Press each sensor separately and confirm the correct assignment responds.
- Check Bluetooth permission denial, Bluetooth off, ESP32 disconnect/reconnect, malformed firmware profile, and stale readings.
- Stop/restart the backend and interrupt/restore Wi-Fi. Verify reconnect without duplicate updates.
- Background and foreground the app; verify fresh acquisition resumes.
- Export a raw capture and inspect that only two original ADC readings appear per record.
- Run a 30-minute session and repeat the presentation sequence three times.

These checks are not satisfied by unit tests or an iOS JavaScript bundle export.

## Verification status (December 5, 2026)

- Passed: 15 Kotlin tests, including source validation and real/demo repository isolation.
- Passed: 10 mobile tests covering decoding, composition, freshness, export filtering, transport retries, and mocked BLE connection lifecycle.
- Passed: TypeScript, Expo lint, native config introspection (Bluetooth permission/plugin), and iOS JavaScript bundle export.
- Passed: live WebSocket/REST checks against an isolated backend, including malformed/stale inputs and demo statistics isolation.
- Pending on the Mac/iPhone: native compilation/installation, actual BLE notifications, file export, physical failure scenarios, 30-minute session, and three presentation rehearsals.
