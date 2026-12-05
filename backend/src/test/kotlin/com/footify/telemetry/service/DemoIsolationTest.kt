package com.footify.telemetry.service

import com.footify.config.AppConfig
import com.footify.telemetry.evaluation.PressureEvaluator
import com.footify.telemetry.model.*
import com.footify.telemetry.repository.InMemoryTelemetryRepository
import org.junit.jupiter.api.Assertions.*
import org.junit.jupiter.api.Test
import java.time.Instant
import java.time.ZoneId

class DemoIsolationTest {
    private val config = AppConfig()
    private val realRepository = InMemoryTelemetryRepository()
    private val service = TelemetryProcessingService(PressureEvaluator(config), realRepository, config)
    private val start = Instant.parse("2026-12-05T12:00:00Z")
    private val zone = ZoneId.of("UTC")
    private val date = start.atZone(zone).toLocalDate()
    private fun source(mode: String) = if (mode == "mixed") SourceMetadata(
        mode = mode, deviceId = "esp32", firmwareProfile = "hw", receivedAt = start,
        deviceTimestampMs = 4294967295L,
        physicalReadings = listOf(PhysicalReading("left", "heel", 4095), PhysicalReading("left", "forefoot_medial", 0)),
    ) else SourceMetadata(mode)
    private fun packet(index: Int, mode: String) = SensorPacket(
        start.plusMillis(index * 100L), index.toLong(),
        config.sensorRegions.keys.map { SensorReading(it, 1000.0) },
        config.sensorRegions.keys.map { SensorReading(it, 500.0) }, source = source(mode),
    )

    @Test fun `demo streams are isolated from real repository and real statistics`() {
        for (mode in listOf("real", "simulation", "mixed")) {
            repeat(3) { service.accept("u", mode, packet(it, mode)) {} }
        }
        service.flushPending()
        service.flushPending()
        assertEquals(3L, realRepository.findDays("u", date, date).single().sampleCount)
        val real = service.statistics("u", PeriodType.DAY, zone, today = date)
        val demo = service.statistics("u", PeriodType.DAY, zone, today = date, dataset = "demo")
        assertEquals(3L, real.sampleCount)
        assertEquals(6L, demo.sampleCount)
        assertEquals("real", real.dataset)
        assertEquals("demo", demo.dataset)
        assertEquals(0L, service.statistics("another-user", PeriodType.DAY, zone, today = date, dataset = "demo").sampleCount)
        assertEquals(real.avgBalanceScore, demo.avgBalanceScore)
    }

    @Test fun `physical source metadata is echoed without changing raw values`() {
        var result: HeatMap? = null
        service.accept("u", "mixed", packet(0, "mixed")) { result = it }
        assertEquals(source("mixed"), result!!.source)
        assertEquals(4095, result!!.source.physicalReadings.first().rawAdc)
    }

    @Test fun `rejects stale future malformed and unlabelled physical demo inputs`() {
        val p = packet(0, "mixed")
        val invalid = listOf(
            p.copy(timestamp = start.plusMillis(3000)),
            p.copy(source = p.source.copy(receivedAt = start.plusMillis(1))),
            p.copy(source = p.source.copy(firmwareProfile = "unknown")),
            p.copy(source = p.source.copy(physicalReadings = listOf(p.source.physicalReadings[0], p.source.physicalReadings[0]))),
            p.copy(source = p.source.copy(physicalReadings = listOf(PhysicalReading("left", "heel", -1), p.source.physicalReadings[1]))),
            p.copy(source = p.source.copy(mode = "real")),
        )
        invalid.forEachIndexed { index, bad ->
            assertThrows(IllegalArgumentException::class.java) { service.accept("u", "bad-$index", bad) {} }
        }
        service.flushPending()
        assertEquals(0L, service.statistics("u", PeriodType.DAY, zone, today = date, dataset = "demo").sampleCount)
    }

    @Test fun `cannot change source mode or replay sequence within a connection`() {
        service.accept("u", "s", packet(0, "simulation")) {}
        assertThrows(IllegalArgumentException::class.java) { service.accept("u", "s", packet(1, "real")) {} }
        assertThrows(IllegalArgumentException::class.java) { service.accept("u", "s", packet(0, "simulation")) {} }
        service.accept("u", "new-connection", packet(0, "simulation")) {}
        service.flushPending()
        assertEquals(2L, service.statistics("u", PeriodType.DAY, zone, today = date, dataset = "demo").sampleCount)
    }
}
