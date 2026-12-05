package com.footify.telemetry.time

import com.footify.telemetry.model.PeriodType
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Test
import java.time.LocalDate

class PeriodWindowTest {
    @Test fun `calendar periods use Monday week boundaries`() {
        val today = LocalDate.parse("2026-12-05") // Saturday
        val week = PeriodWindow.current(PeriodType.WEEK, today)
        assertEquals(LocalDate.parse("2026-11-30"), week.start)
        assertEquals(LocalDate.parse("2026-12-07"), week.endExclusive)
        assertEquals(LocalDate.parse("2026-11-23"), week.previousStart)
        assertEquals(LocalDate.parse("2026-11-30"), week.previousEndExclusive)
    }

    @Test fun `month and year are calendar aligned`() {
        val date = LocalDate.parse("2026-12-05")
        assertEquals(LocalDate.parse("2026-12-01"), PeriodWindow.current(PeriodType.MONTH, date).start)
        assertEquals(LocalDate.parse("2027-01-01"), PeriodWindow.current(PeriodType.MONTH, date).endExclusive)
        assertEquals(LocalDate.parse("2026-01-01"), PeriodWindow.current(PeriodType.YEAR, date).start)
        assertEquals(LocalDate.parse("2027-01-01"), PeriodWindow.current(PeriodType.YEAR, date).endExclusive)
    }
}
