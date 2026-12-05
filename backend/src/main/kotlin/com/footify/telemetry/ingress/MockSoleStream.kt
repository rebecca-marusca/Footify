package com.footify.telemetry.ingress

import com.footify.telemetry.model.HeatMap
import com.footify.telemetry.model.SensorPacket
import com.footify.telemetry.model.SensorReading
import com.footify.telemetry.model.SourceMetadata
import org.springframework.stereotype.Component
import java.time.Instant
import java.util.UUID
import kotlin.math.max

enum class MockScenario { BALANCED, HEEL_HEAVY, FOREFOOT_HEAVY, OVERLOADED }

@Component
class MockSoleStream(private val ingress: TelemetryIngressInterface) {
    private val ids = listOf("heel", "midfoot_medial", "midfoot_lateral", "forefoot_medial", "forefoot_lateral")

    fun replay(
        scenario: MockScenario,
        uid: String = "demo-user",
        sessionId: String = "mock-${UUID.randomUUID()}",
        count: Int = 100,
        startAt: Instant = Instant.now(),
        publish: (HeatMap) -> Unit,
    ) {
        require(count > 0) { "count must be positive" }
        repeat(count) { index ->
            val pair = values(scenario, index)
            ingress.accept(uid, sessionId, SensorPacket(
                timestamp = startAt.plusMillis(index * 100L), sequence = index.toLong(),
                left = ids.zip(pair.first).map { (id, value) -> SensorReading(id, value) },
                right = ids.zip(pair.second).map { (id, value) -> SensorReading(id, value) },
                timeZone = "UTC",
                source = SourceMetadata(mode = "simulation"),
            ), publish)
        }
    }

    private fun values(scenario: MockScenario, index: Int): Pair<List<Double>, List<Double>> {
        val wobble = (index % 5) * 5.0
        val base = when (scenario) {
            MockScenario.BALANCED -> listOf(2_000.0, 900.0, 900.0, 1_000.0, 1_000.0)
            MockScenario.HEEL_HEAVY -> listOf(3_200.0, 300.0, 300.0, 200.0, 200.0)
            MockScenario.FOREFOOT_HEAVY -> listOf(200.0, 300.0, 300.0, 1_600.0, 1_600.0)
            MockScenario.OVERLOADED -> listOf(5_000.0, 5_000.0, 5_000.0, 2_000.0, 2_000.0)
        }
        val left = base.map { (it + wobble).coerceAtMost(5_000.0) }
        val right = when (scenario) {
            MockScenario.BALANCED -> base.map { (it + wobble).coerceAtMost(5_000.0) }
            MockScenario.OVERLOADED -> listOf(2_000.0, 900.0, 900.0, 1_000.0, 1_000.0)
                .map { (it + wobble).coerceAtMost(5_000.0) }
            else -> base.mapIndexed { i, value -> (max(0.0, value * if (i % 2 == 0) 0.92 else 1.08) + wobble).coerceAtMost(5_000.0) }
        }
        return left to right
    }
}
