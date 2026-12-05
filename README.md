# Footify

Open this repository root as a Gradle project in IntelliJ IDEA. Use **JDK 21** for the Gradle JVM; the project wrapper uses Gradle 8.9, and the backend compiles with Java 21. IntelliJ's project SDK can be configured separately from its Gradle JVM.

On Windows, verify the project and run the backend tests from the root:

```powershell
.\gradlew.bat projects
.\gradlew.bat :backend:test
```

See [backend/README.md](backend/README.md) for running the demo service and configuring Firestore.
