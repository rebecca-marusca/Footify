package com.footify.telemetry.time

import com.footify.telemetry.model.PeriodType
import java.time.LocalDate
import java.time.ZoneId
import java.time.temporal.ChronoUnit
import java.time.temporal.TemporalAdjusters
import java.time.DayOfWeek

data class PeriodWindow(
    val start: LocalDate,
    val endExclusive: LocalDate,
    val previousStart: LocalDate,
    val previousEndExclusive: LocalDate,
) {
    init { require(start.isBefore(endExclusive)) { "period window must not be empty" } }

    companion object {
        fun current(period: PeriodType, today: LocalDate): PeriodWindow {
            val start = when (period) {
                PeriodType.DAY -> today
                PeriodType.WEEK -> today.with(TemporalAdjusters.previousOrSame(DayOfWeek.MONDAY))
                PeriodType.MONTH -> today.withDayOfMonth(1)
                PeriodType.YEAR -> today.withDayOfYear(1)
            }
            val end = when (period) {
                PeriodType.DAY -> start.plusDays(1)
                PeriodType.WEEK -> start.plusWeeks(1)
                PeriodType.MONTH -> start.plusMonths(1)
                PeriodType.YEAR -> start.plusYears(1)
            }
            val length = ChronoUnit.DAYS.between(start, end)
            return PeriodWindow(start, end, start.minusDays(length), start)
        }

        fun explicit(start: LocalDate, endInclusive: LocalDate): PeriodWindow {
            require(!endInclusive.isBefore(start)) { "to must be on or after from" }
            val end = endInclusive.plusDays(1)
            val length = ChronoUnit.DAYS.between(start, end)
            return PeriodWindow(start, end, start.minusDays(length), start)
        }
    }

    fun startInstant(zone: ZoneId) = start.atStartOfDay(zone).toInstant()
    fun endInstant(zone: ZoneId) = endExclusive.atStartOfDay(zone).toInstant()
}
