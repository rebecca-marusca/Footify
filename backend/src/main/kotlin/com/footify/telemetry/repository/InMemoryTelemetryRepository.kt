package com.footify.telemetry.repository

import com.footify.telemetry.model.DailyAggregate
import com.footify.telemetry.model.MinuteBucket
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty
import org.springframework.context.annotation.Profile
import org.springframework.stereotype.Repository
import java.time.LocalDate
import java.util.concurrent.ConcurrentHashMap

@Repository
@Profile("demo", "test")
@ConditionalOnProperty(prefix = "footify.firebase", name = ["enabled"], havingValue = "false", matchIfMissing = true)
class InMemoryTelemetryRepository : TelemetryRepositoryInterface {
    private val lock = Any()
    private val minutes = ConcurrentHashMap<String, MinuteBucket>()
    private val days = ConcurrentHashMap<Pair<String, LocalDate>, DailyAggregate>()

    override fun replaceMinuteAndApplyDelta(uid: String, sessionId: String, bucket: MinuteBucket) = synchronized(lock) {
        val id = "$uid/$sessionId/${bucket.id}"
        val old = minutes.put(id, bucket)
        val key = uid to bucket.localDate
        val current = days[key] ?: DailyAggregate(bucket.localDate, 0.0, 0.0, emptyMap(), 0.0, 0, null, null)
        val sensors = current.sensorImpulses.toMutableMap()
        old?.sensorImpulses?.forEach { (sensor, value) -> sensors[sensor] = (sensors[sensor] ?: 0.0) - value }
        bucket.sensorImpulses.forEach { (sensor, value) -> sensors[sensor] = (sensors[sensor] ?: 0.0) + value }
        val starts = listOfNotNull(current.startAt, old?.startAt, bucket.startAt)
        val ends = listOfNotNull(current.endAt, old?.endAt, bucket.endAt)
        days[key] = current.copy(
            leftImpulse = current.leftImpulse - (old?.leftImpulse ?: 0.0) + bucket.leftImpulse,
            rightImpulse = current.rightImpulse - (old?.rightImpulse ?: 0.0) + bucket.rightImpulse,
            sensorImpulses = sensors.filterValues { it > 1e-9 },
            validDurationSeconds = current.validDurationSeconds - (old?.validDurationSeconds ?: 0.0) + bucket.validDurationSeconds,
            sampleCount = current.sampleCount - (old?.sampleCount ?: 0) + bucket.sampleCount,
            startAt = starts.minOrNull(), endAt = ends.maxOrNull(),
        )
    }

    override fun findDays(uid: String, fromInclusive: LocalDate, toInclusive: LocalDate) =
        days.filterKeys { it.first == uid && it.second in fromInclusive..toInclusive }.values.sortedBy { it.localDate }
}
