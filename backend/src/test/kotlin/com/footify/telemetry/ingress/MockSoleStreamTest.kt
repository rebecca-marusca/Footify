package com.footify.telemetry.ingress

import com.footify.config.AppConfig
import com.footify.telemetry.evaluation.PressureEvaluator
import com.footify.telemetry.model.FootStatus
import com.footify.telemetry.repository.InMemoryTelemetryRepository
import com.footify.telemetry.service.TelemetryProcessingService
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Test

class MockSoleStreamTest {
    @Test fun `four replay scenarios exercise the shared telemetry pipeline`() {
        val config = AppConfig()
        val service = TelemetryProcessingService(PressureEvaluator(config), InMemoryTelemetryRepository(), config)
        val stream = MockSoleStream(service)
        val expected = mapOf(
            MockScenario.BALANCED to FootStatus.BALANCED,
            MockScenario.HEEL_HEAVY to FootStatus.HEEL_HEAVY,
            MockScenario.FOREFOOT_HEAVY to FootStatus.FOREFOOT_HEAVY,
            MockScenario.OVERLOADED to FootStatus.OVERLOADED,
        )
        expected.forEach { (scenario, status) ->
            val outputs = mutableListOf<com.footify.telemetry.model.HeatMap>()
            stream.replay(scenario, sessionId = "test-$scenario", count = 2, publish = { outputs.add(it); Unit })
            assertEquals(2, outputs.size)
            assertEquals(status, outputs.last().left.status)
            if (scenario == MockScenario.OVERLOADED) {
                assertEquals(FootStatus.BALANCED, outputs.last().right.status)
            }
        }
    }
}
