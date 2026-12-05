package com.footify.telemetry.model

import com.fasterxml.jackson.annotation.JsonValue
import java.time.Instant
import java.time.LocalDate

enum class PeriodType(val wireValue: String) {
    DAY("day"), WEEK("week"), MONTH("month"), YEAR("year");

    @JsonValue fun jsonValue(): String = wireValue

    companion object {
        fun parse(value: String): PeriodType = entries.firstOrNull { it.wireValue.equals(value, ignoreCase = true) }
            ?: throw IllegalArgumentException("Unsupported period '$value'. Expected day, week, month, or year.")
    }
}

data class Statistics(
    val period: PeriodType,
    val startAt: Instant,
    val endAt: Instant,
    val avgBalanceScore: Double?,
    val improvementToLast: Double?,
    val overview: String,
    val sampleCount: Long,
    val dataset: String = "real",
)

data class MinuteBucket(
    val id: String,
    val localDate: LocalDate,
    val leftImpulse: Double,
    val rightImpulse: Double,
    val sensorImpulses: Map<String, Double>,
    val validDurationSeconds: Double,
    val sampleCount: Long,
    val startAt: Instant,
    val endAt: Instant,
)

data class DailyAggregate(
    val localDate: LocalDate,
    val leftImpulse: Double,
    val rightImpulse: Double,
    val sensorImpulses: Map<String, Double>,
    val validDurationSeconds: Double,
    val sampleCount: Long,
    val startAt: Instant?,
    val endAt: Instant?,
)
