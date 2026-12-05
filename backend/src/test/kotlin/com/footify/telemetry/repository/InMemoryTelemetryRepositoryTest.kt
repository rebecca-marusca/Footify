package com.footify.telemetry.repository

import com.footify.telemetry.model.MinuteBucket
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Test
import java.time.Instant
import java.time.LocalDate

class InMemoryTelemetryRepositoryTest {
    @Test fun `replacing a minute applies only its delta to daily rollup`() {
        val repository = InMemoryTelemetryRepository()
        val date = LocalDate.parse("2026-12-05")
        val start = Instant.parse("2026-12-05T10:00:00Z")
        val first = MinuteBucket("minute-1", date, 45.0, 55.0, mapOf("left:heel" to 20.0), 1.0, 30, start, start.plusSeconds(1))
        repository.replaceMinuteAndApplyDelta("u", "s", first)
        repository.replaceMinuteAndApplyDelta("u", "s", first)
        assertEquals(30L, repository.findDays("u", date, date).single().sampleCount)

        val corrected = first.copy(leftImpulse = 50.0, rightImpulse = 50.0, sampleCount = 31)
        repository.replaceMinuteAndApplyDelta("u", "s", corrected)
        val rollup = repository.findDays("u", date, date).single()
        assertEquals(31L, rollup.sampleCount)
        assertEquals(50.0, rollup.leftImpulse, 1e-9)
        assertEquals(50.0, rollup.rightImpulse, 1e-9)
    }
}
