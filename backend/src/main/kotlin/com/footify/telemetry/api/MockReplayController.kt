package com.footify.telemetry.api

import com.footify.telemetry.ingress.MockScenario
import com.footify.telemetry.ingress.MockSoleStream
import com.footify.telemetry.model.HeatMap
import com.footify.telemetry.service.TelemetryProcessingService
import org.springframework.context.annotation.Profile
import org.springframework.security.core.context.SecurityContextHolder
import org.springframework.web.bind.annotation.PostMapping
import org.springframework.web.bind.annotation.RequestBody
import org.springframework.web.bind.annotation.RequestMapping
import org.springframework.web.bind.annotation.RestController

data class MockReplayRequest(val scenario: String, val count: Int = 100)

@RestController
@Profile("demo", "test")
@RequestMapping("/api/v1/demo")
class MockReplayController(private val mock: MockSoleStream, private val service: TelemetryProcessingService) {
    @PostMapping("/replay")
    fun replay(@RequestBody request: MockReplayRequest): List<HeatMap> {
        require(request.count in 1..10_000) { "count must be between 1 and 10000" }
        val scenario = runCatching { MockScenario.valueOf(request.scenario.uppercase().replace('-', '_').replace(' ', '_')) }
            .getOrElse { throw IllegalArgumentException("Unknown mock scenario '${request.scenario}'") }
        val uid = SecurityContextHolder.getContext().authentication?.principal as? String ?: "demo-user"
        val output = mutableListOf<HeatMap>()
        mock.replay(scenario, uid = uid, count = request.count, publish = { output.add(it); Unit })
        service.flushPending()
        return output
    }
}
