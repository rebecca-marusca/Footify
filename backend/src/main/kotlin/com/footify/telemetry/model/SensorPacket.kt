package com.footify.telemetry.model

import com.fasterxml.jackson.annotation.JsonValue
import java.time.Instant
import java.time.ZoneId

enum class FootSide(private val label: String) {
    LEFT("left"), RIGHT("right");
    @JsonValue fun wireValue(): String = label
}
enum class SensorRegion { HEEL, MIDFOOT, FOREFOOT }

data class SensorReading(
    val sensorId: String,
    val rawGrams: Double,
)

data class FootReadings(
    val side: FootSide,
    val sensors: List<SensorReading>,
)

data class SensorPacket(
    val timestamp: Instant,
    val sequence: Long,
    val left: List<SensorReading>,
    val right: List<SensorReading>,
    val timeZone: String = "UTC",
) {
    fun zoneId(): ZoneId = ZoneId.of(timeZone)
}
