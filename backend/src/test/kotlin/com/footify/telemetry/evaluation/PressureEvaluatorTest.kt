package com.footify.telemetry.evaluation

import com.footify.config.AppConfig
import com.footify.telemetry.model.ContactLevel
import com.footify.telemetry.model.FootStatus
import com.footify.telemetry.model.SensorPacket
import com.footify.telemetry.model.SensorReading
import org.junit.jupiter.api.Assertions.*
import org.junit.jupiter.api.Test
import java.time.Instant

class PressureEvaluatorTest {
    private val evaluator = PressureEvaluator(AppConfig())
    private val ids = listOf("heel", "midfoot_medial", "midfoot_lateral", "forefoot_medial", "forefoot_lateral")

    private fun packet(left: List<Double>, right: List<Double> = left) = SensorPacket(
        Instant.parse("2026-12-05T10:00:00Z"), 1,
        ids.zip(left).map { SensorReading(it.first, it.second) },
        ids.zip(right).map { SensorReading(it.first, it.second) },
    )

    @Test fun `contact bands have exact boundaries and values clamp`() {
        val bands = evaluator.evaluate(packet(listOf(0.0, 49.0, 999.0, 2_499.0, 2_500.0)))
        assertEquals(listOf(ContactLevel.NONE, ContactLevel.NONE, ContactLevel.LOW, ContactLevel.MEDIUM, ContactLevel.HIGH), bands.left.sensors.map { it.contact })
        val clamped = evaluator.evaluate(packet(listOf(-5.0, 50.0, 999.0, 1_000.0, 5_500.0)))
        assertEquals(0.0, clamped.left.sensors.first().grams)
        assertEquals(5_000.0, clamped.left.sensors.last().grams)
        assertEquals(5_500.0, clamped.left.sensors.last().rawGrams)
    }

    @Test fun `overload marks only the foot carrying at least twenty five percent more load`() {
        val equalHighLoad = evaluator.evaluate(packet(
            listOf(5_000.0, 5_000.0, 5_000.0, 2_000.0, 2_000.0),
        ))
        assertNotEquals(FootStatus.OVERLOADED, equalHighLoad.left.status)
        assertNotEquals(FootStatus.OVERLOADED, equalHighLoad.right.status)

        val belowThreshold = evaluator.evaluate(packet(List(5) { 240.0 }, List(5) { 200.0 }))
        assertNotEquals(FootStatus.OVERLOADED, belowThreshold.left.status)
        assertNotEquals(FootStatus.OVERLOADED, belowThreshold.right.status)

        val atThreshold = evaluator.evaluate(packet(List(5) { 250.0 }, List(5) { 200.0 }))
        assertEquals(FootStatus.OVERLOADED, atThreshold.left.status)
        assertEquals(FootStatus.FOREFOOT_HEAVY, atThreshold.right.status)

        val reversed = evaluator.evaluate(packet(List(5) { 200.0 }, List(5) { 250.0 }))
        assertEquals(FootStatus.OVERLOADED, reversed.right.status)
        assertNotEquals(FootStatus.OVERLOADED, reversed.left.status)

        val empty = evaluator.evaluate(packet(List(5) { 0.0 }, List(5) { 0.0 }))
        assertNotEquals(FootStatus.OVERLOADED, empty.left.status)
        assertNotEquals(FootStatus.OVERLOADED, empty.right.status)
    }

    @Test fun `heel and forefoot dominance classify`() {
        assertEquals(FootStatus.HEEL_HEAVY, evaluator.evaluate(packet(listOf(3_200.0, 300.0, 300.0, 200.0, 200.0))).left.status)
        assertEquals(FootStatus.FOREFOOT_HEAVY, evaluator.evaluate(packet(listOf(200.0, 300.0, 300.0, 1_600.0, 1_600.0))).left.status)
        assertEquals(FootStatus.BALANCED, evaluator.evaluate(packet(listOf(1_000.0, 500.0, 500.0, 500.0, 500.0))).left.status)
    }

    @Test fun `balance score gives 90 for 45 55 and 100 for empty`() {
        assertEquals(90.0, evaluator.balanceScore(45.0, 55.0), 1e-9)
        assertEquals(100.0, evaluator.balanceScore(0.0, 0.0), 1e-9)
    }

    @Test fun `invalid packet is rejected`() {
        assertThrows(IllegalArgumentException::class.java) { evaluator.evaluate(packet(List(4) { 1.0 })) }
        assertThrows(IllegalArgumentException::class.java) { evaluator.evaluate(packet(listOf(1.0, 1.0, Double.NaN, 1.0, 1.0))) }
    }
}
