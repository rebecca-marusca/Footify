# Welcome to your Expo app 👋

## Footify backend demo

The app's home screen sends deterministic paired mock sole readings to the Spring Boot backend over `/ws/telemetry` and renders its live heatmap. The Timeline screen requests day, week, and month statistics. The mock source has balanced, heel heavy, forefoot heavy, and overloaded scenarios; it uses the same packet interface intended for the future two-device BLE source.

Copy `.env.example` to `.env.local` and replace `YOUR_COMPUTER_LAN_IP` with the computer's LAN IP. The physical iPhone and backend computer must be able to reach each other. Start the backend from the repository root with `./gradlew :backend:bootRun` (Windows: `./gradlew.bat :backend:bootRun`), then start Expo from `mobile/` with `npx expo start`. The backend's default demo profile stores readings in memory and flushes statistics every 60 seconds. Keep the home screen sending readings, then open Timeline after a minute. `EXPO_PUBLIC_` values are part of the client bundle, so this URL must not contain a secret.

The iOS app config now declares local network access for the LAN backend. Because this changes native `Info.plist` settings, install a fresh Expo development build before testing the LAN connection on the iPhone. The iPhone may ask for Local Network permission; allow it for this demo. Subsequent TypeScript-only edits can load through Expo without another native rebuild.

The firmware BLE UUIDs and binary format are still unknown. See `../docs/ble-contract.md` before implementing the BLE decoder. The current mock and WebSocket path requires no BLE native dependency.

Without an iPhone, run `npm run verify:backend` while the demo backend is running. It sends 40 paired packets over the real WebSocket, checks all four foot statuses, forces a demo flush, and checks day/week/month statistics. Set `FOOTIFY_TEST_BACKEND_URL` if the backend is not on `127.0.0.1:8080`.

This is an [Expo](https://expo.dev) project created with [`create-expo-app`](https://www.npmjs.com/package/create-expo-app).

## Get started

1. Install dependencies

   ```bash
   npm install
   ```

2. Start the app

   ```bash
   npx expo start
   ```

In the output, you'll find options to open the app in a

- [development build](https://docs.expo.dev/develop/development-builds/introduction/)
- [Android emulator](https://docs.expo.dev/workflow/android-studio-emulator/)
- [iOS simulator](https://docs.expo.dev/workflow/ios-simulator/)
- [Expo Go](https://expo.dev/go), a limited sandbox for trying out app development with Expo

You can start developing by editing the files inside the **src/app** directory. This project uses [file-based routing](https://docs.expo.dev/router/introduction).

## Get a fresh project

When you're ready, run:

```bash
npm run reset-project
```

This command will move the starter code to the **example** directory and create a blank **src/app** directory where you can start developing.

### Other setup steps

- To set up ESLint for linting, run `npx expo lint`, or follow our guide on ["Using ESLint and Prettier"](https://docs.expo.dev/guides/using-eslint/)
- If you'd like to set up unit testing, follow our guide on ["Unit Testing with Jest"](https://docs.expo.dev/develop/unit-testing/)
- Learn more about the TypeScript setup in this template in our guide on ["Using TypeScript"](https://docs.expo.dev/guides/typescript/)

## Learn more

To learn more about developing your project with Expo, look at the following resources:

- [Expo documentation](https://docs.expo.dev/): Learn fundamentals, or go into advanced topics with our [guides](https://docs.expo.dev/guides).
- [Learn Expo tutorial](https://docs.expo.dev/tutorial/introduction/): Follow a step-by-step tutorial where you'll create a project that runs on Android, iOS, and the web.

## Join the community

Join our community of developers creating universal apps.

- [Expo on GitHub](https://github.com/expo/expo): View our open source platform and contribute.
- [Discord community](https://chat.expo.dev): Chat with Expo users and ask questions.
