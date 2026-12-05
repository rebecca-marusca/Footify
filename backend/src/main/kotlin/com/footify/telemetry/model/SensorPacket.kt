package com.footify.telemetry.model

import com.fasterxml.jackson.annotation.JsonValue
import java.time.Instant
import java.time.ZoneId

enum class FootSide(private val label: String) {
    LEFT("left"), RIGHT("right");
    @JsonValue fun wireValue(): String = label
}
enum class SensorRegion { HEEL, MIDFOOT, FOREFOOT }

data class PhysicalReading(
    val side: String,
    val sensorId: String,
    val rawAdc: Int,
)

/** Gram-named fields in demo packets contain demonstration values, not measured grams. */
data class SourceMetadata(
    val mode: String = "real",
    val deviceId: String? = null,
    val firmwareProfile: String? = null,
    val receivedAt: Instant? = null,
    val deviceTimestampMs: Long? = null,
    val physicalReadings: List<PhysicalReading> = emptyList(),
) {
    fun validate(at: Instant) {
        require(mode in setOf("real", "simulation", "mixed")) { "Invalid source mode" }
        if (mode == "mixed") {
            require(!deviceId.isNullOrBlank()) { "Mixed data requires a device ID" }
            require(firmwareProfile in setOf("main", "hw")) { "Invalid firmware profile" }
            val received = requireNotNull(receivedAt) { "Mixed data requires receipt time" }
            require(java.time.Duration.between(received, at).toMillis() in 0..2999) { "Physical readings are stale" }
            require(physicalReadings.size == 2 && physicalReadings.map { it.side to it.sensorId }.toSet().size == 2) {
                "Mixed data requires two distinct physical positions"
            }
            require(physicalReadings.all { it.side in setOf("left", "right") && it.rawAdc in 0..65535 }) {
                "Invalid physical readings"
            }
            require(deviceTimestampMs == null || deviceTimestampMs in 0..4294967295L)
        } else {
            require(physicalReadings.isEmpty()) { "Physical demo readings require mixed mode" }
        }
    }
}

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
    val source: SourceMetadata = SourceMetadata(),
) {
    fun zoneId(): ZoneId = ZoneId.of(timeZone)
}
