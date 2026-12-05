package com.footify.telemetry.repository

import com.footify.telemetry.model.DailyAggregate
import com.footify.telemetry.model.MinuteBucket
import java.time.LocalDate

interface TelemetryRepositoryInterface {
    /** Replaces a minute bucket and applies only its delta to the corresponding daily aggregate. */
    fun replaceMinuteAndApplyDelta(uid: String, sessionId: String, bucket: MinuteBucket)
    fun findDays(uid: String, fromInclusive: LocalDate, toInclusive: LocalDate): List<DailyAggregate>
}
