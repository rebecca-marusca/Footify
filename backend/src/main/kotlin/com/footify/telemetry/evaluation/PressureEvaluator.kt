package com.footify.telemetry.evaluation

import com.footify.config.AppConfig
import com.footify.telemetry.model.ContactLevel
import com.footify.telemetry.model.FootHeatMap
import com.footify.telemetry.model.FootReadings
import com.footify.telemetry.model.FootSide
import com.footify.telemetry.model.FootStatus
import com.footify.telemetry.model.HeatMap
import com.footify.telemetry.model.SensorHeatMap
import com.footify.telemetry.model.SensorPacket
import com.footify.telemetry.model.SensorRegion
import org.springframework.stereotype.Component

@Component
class PressureEvaluator(private val config: AppConfig) {
    fun evaluate(packet: SensorPacket, leftImpulse: Double = 0.0, rightImpulse: Double = 0.0): HeatMap {
        packet.source.validate(packet.timestamp)
        require(packet.source.physicalReadings.all { it.sensorId in config.sensorRegions }) { "Unknown physical sensor position" }
        require(packet.sequence >= 0) { "sequence must be non-negative" }
        require(leftImpulse.isFinite() && leftImpulse >= 0.0 && rightImpulse.isFinite() && rightImpulse >= 0.0) {
            "pressure-time integrals must be finite and non-negative"
        }
        val zone = runCatching { packet.zoneId() }.getOrElse { throw IllegalArgumentException("Invalid timeZone '${packet.timeZone}'") }
        require(packet.left.size == 5 && packet.right.size == 5) { "exactly five sensors per foot are required" }
        val left = evaluateFoot(FootSide.LEFT, FootReadings(FootSide.LEFT, packet.left))
        val right = evaluateFoot(FootSide.RIGHT, FootReadings(FootSide.RIGHT, packet.right))
        val leftStatus = if (
            left.totalGrams > right.totalGrams &&
            left.totalGrams >= right.totalGrams * config.overloadRatio
        ) {
            FootStatus.OVERLOADED
        } else {
            left.status
        }
        val rightStatus = if (
            right.totalGrams > left.totalGrams &&
            right.totalGrams >= left.totalGrams * config.overloadRatio
        ) {
            FootStatus.OVERLOADED
        } else {
            right.status
        }
        return HeatMap(
            packet.timestamp.atZone(zone).toInstant(),
            left.copy(status = leftStatus),
            right.copy(status = rightStatus),
            balanceScore(leftImpulse, rightImpulse),
            packet.source,
        )
    }

    fun balanceScore(leftImpulse: Double, rightImpulse: Double): Double {
        require(leftImpulse.isFinite() && leftImpulse >= 0 && rightImpulse.isFinite() && rightImpulse >= 0)
        val total = leftImpulse + rightImpulse
        if (total == 0.0) return 100.0
        return (100.0 * (1.0 - kotlin.math.abs(leftImpulse - rightImpulse) / total)).coerceIn(0.0, 100.0)
    }

    private fun evaluateFoot(side: FootSide, readings: FootReadings): FootHeatMap {
        val ids = readings.sensors.map { it.sensorId }
        require(ids.all(String::isNotBlank) && ids.toSet().size == 5) { "$side sensor IDs must be non-empty and unique" }
        require(ids.all { it in config.sensorRegions }) { "all sensor IDs must have a configured region" }
        val sensors = readings.sensors.map { reading ->
            require(reading.rawGrams.isFinite()) { "${reading.sensorId} reading must be finite" }
            val grams = reading.rawGrams.coerceIn(0.0, config.maxSensorGrams)
            SensorHeatMap(reading.sensorId, contactFor(grams), reading.rawGrams, grams)
        }
        val total = sensors.sumOf { it.grams }
        val heel = sensors.filter { config.sensorRegions[it.sensorId] == SensorRegion.HEEL }.sumOf { it.grams }
        val forefoot = sensors.filter { config.sensorRegions[it.sensorId] == SensorRegion.FOREFOOT }.sumOf { it.grams }
        val heelForefoot = heel + forefoot
        val status = when {
            heelForefoot > 0 && heel / heelForefoot >= config.dominanceRatio -> FootStatus.HEEL_HEAVY
            heelForefoot > 0 && forefoot / heelForefoot >= config.dominanceRatio -> FootStatus.FOREFOOT_HEAVY
            else -> FootStatus.BALANCED
        }
        return FootHeatMap(side, sensors, total, status)
    }

    private fun contactFor(grams: Double): ContactLevel = when {
        grams < config.lowContactMinGrams -> ContactLevel.NONE
        grams < config.mediumContactMinGrams -> ContactLevel.LOW
        grams < config.highContactMinGrams -> ContactLevel.MEDIUM
        else -> ContactLevel.HIGH
    }
}
