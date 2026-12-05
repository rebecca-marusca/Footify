package com.footify.telemetry.model

import com.fasterxml.jackson.annotation.JsonValue
import java.time.Instant

enum class ContactLevel(private val label: String) {
    NONE("none"), LOW("low"), MEDIUM("medium"), HIGH("high");
    @JsonValue fun wireValue(): String = label
}

enum class FootStatus(private val label: String) {
    BALANCED("balanced"), OVERLOADED("overloaded"), HEEL_HEAVY("heel heavy"), FOREFOOT_HEAVY("forefoot heavy");
    @JsonValue fun wireValue(): String = label
}

data class SensorHeatMap(
    val sensorId: String,
    val contact: ContactLevel,
    val rawGrams: Double,
    val grams: Double,
)

data class FootHeatMap(
    val side: FootSide,
    val sensors: List<SensorHeatMap>,
    val totalGrams: Double,
    val status: FootStatus,
)

data class HeatMap(
    val timestamp: Instant,
    val left: FootHeatMap,
    val right: FootHeatMap,
    val balanceScore: Double,
    val source: SourceMetadata = SourceMetadata(),
)
