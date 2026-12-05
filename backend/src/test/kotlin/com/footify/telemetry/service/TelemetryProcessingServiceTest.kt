package com.footify.telemetry.service

import com.footify.config.AppConfig
import com.footify.telemetry.evaluation.PressureEvaluator
import com.footify.telemetry.model.PeriodType
import com.footify.telemetry.model.SensorPacket
import com.footify.telemetry.model.SensorReading
import com.footify.telemetry.repository.InMemoryTelemetryRepository
import org.junit.jupiter.api.Assertions.*
import org.junit.jupiter.api.Test
import java.time.Instant
import java.time.ZoneId

class TelemetryProcessingServiceTest {
    private val config = AppConfig(flushIntervalMs = 1_000)
    private val repo = InMemoryTelemetryRepository()
    private val service = TelemetryProcessingService(PressureEvaluator(config), repo, config)
    private val ids = listOf("heel", "midfoot_medial", "midfoot_lateral", "forefoot_medial", "forefoot_lateral")

    private fun packet(at: Instant, sequence: Long, left: Double = 1_000.0, right: Double = 500.0) = SensorPacket(
        at, sequence,
        ids.map { SensorReading(it, left) }, ids.map { SensorReading(it, right) }, "UTC",
    )

    @Test fun `integrates valid samples and ignores long gaps`() {
        val start = Instant.parse("2026-12-05T10:01:00Z")
        val output = mutableListOf<com.footify.telemetry.model.HeatMap>()
        val collect: (com.footify.telemetry.model.HeatMap) -> Unit = { output.add(it); Unit }
        service.accept("u", "s", packet(start, 0), collect)
        service.accept("u", "s", packet(start.plusMillis(100), 1), collect)
        service.accept("u", "s", packet(start.plusMillis(2_000), 2, left = 5_000.0, right = 0.0), collect)
        assertEquals(3, output.size)
        assertEquals(66.6666666667, output[1].balanceScore, 1e-6)
        assertEquals(output[1].balanceScore, output[2].balanceScore, 1e-6)
    }

    @Test fun `flush is retry safe and statistics explain sparse data`() {
        val now = Instant.now()
        val start = now.minusSeconds(180).truncatedTo(java.time.temporal.ChronoUnit.SECONDS)
        repeat(31) { i -> service.accept("u", "s", packet(start.plusMillis(i * 100L), i.toLong()), {}) }
        service.flushDueBuckets()
        service.flushDueBuckets()
        val day = start.atZone(ZoneId.of("UTC")).toLocalDate()
        val stats = service.statistics("u", PeriodType.DAY, ZoneId.of("UTC"), today = day, from = day, to = day)
        assertEquals(31, stats.sampleCount)
        assertNotNull(stats.avgBalanceScore)
        assertNull(stats.improvementToLast)
        assertTrue(stats.overview.contains("previous-period data is too sparse") || stats.overview.contains("no previous-period data"))
    }
}
