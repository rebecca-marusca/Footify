package com.footify.telemetry.repository

import com.google.cloud.firestore.Firestore
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty
import org.springframework.stereotype.Repository
import com.footify.telemetry.model.DailyAggregate
import com.footify.telemetry.model.MinuteBucket
import java.time.Instant
import java.time.LocalDate
import java.util.Date

@Repository
@ConditionalOnProperty(prefix = "footify.firebase", name = ["enabled"], havingValue = "true")
class FirestoreTelemetryRepository(private val firestore: Firestore) : TelemetryRepositoryInterface {
    override fun replaceMinuteAndApplyDelta(uid: String, sessionId: String, bucket: MinuteBucket) {
        val user = firestore.collection("users").document(uid)
        val minute = user.collection("telemetryMinutes").document("${sessionId}_${bucket.id}")
        val day = user.collection("telemetryDays").document(bucket.localDate.toString())
        firestore.runTransaction { tx ->
            val old = tx.get(minute).get().data?.toAggregateDelta()
            val oldDay = tx.get(day).get().data?.toDaily(bucket.localDate)
                ?: DailyAggregate(bucket.localDate, 0.0, 0.0, emptyMap(), 0.0, 0, null, null)
            val nextDay = oldDay.applyDelta(old, bucket)
            tx.set(minute, bucket.toFirestoreMap(sessionId))
            tx.set(day, nextDay.toFirestoreMap())
            true
        }.get()
    }

    override fun findDays(uid: String, fromInclusive: LocalDate, toInclusive: LocalDate): List<DailyAggregate> {
        if (toInclusive.isBefore(fromInclusive)) return emptyList()
        return firestore.collection("users").document(uid).collection("telemetryDays")
            .whereGreaterThanOrEqualTo("localDate", fromInclusive.toString())
            .whereLessThanOrEqualTo("localDate", toInclusive.toString())
            .get().get().documents.mapNotNull { it.data?.toDaily(runCatching { LocalDate.parse(it.id) }.getOrNull()) }
    }
}

private data class Delta(
    val left: Double, val right: Double, val sensors: Map<String, Double>,
    val duration: Double, val samples: Long, val start: Instant?, val end: Instant?,
)

private fun MinuteBucket.toAggregateDelta() = Delta(leftImpulse, rightImpulse, sensorImpulses, validDurationSeconds, sampleCount, startAt, endAt)

private fun DailyAggregate.applyDelta(old: Delta?, next: MinuteBucket): DailyAggregate {
    val sensors = sensorImpulses.toMutableMap()
    old?.sensors?.forEach { (k, v) -> sensors[k] = (sensors[k] ?: 0.0) - v }
    next.sensorImpulses.forEach { (k, v) -> sensors[k] = (sensors[k] ?: 0.0) + v }
    val starts = listOfNotNull(startAt, old?.start, next.startAt)
    val ends = listOfNotNull(endAt, old?.end, next.endAt)
    return copy(
        leftImpulse = leftImpulse - (old?.left ?: 0.0) + next.leftImpulse,
        rightImpulse = rightImpulse - (old?.right ?: 0.0) + next.rightImpulse,
        sensorImpulses = sensors.filterValues { it > 1e-9 },
        validDurationSeconds = validDurationSeconds - (old?.duration ?: 0.0) + next.validDurationSeconds,
        sampleCount = sampleCount - (old?.samples ?: 0) + next.sampleCount,
        startAt = starts.minOrNull(), endAt = ends.maxOrNull(),
    )
}

private fun MinuteBucket.toFirestoreMap(sessionId: String) = mapOf(
    "id" to id, "sessionId" to sessionId, "localDate" to localDate.toString(),
    "leftImpulse" to leftImpulse, "rightImpulse" to rightImpulse,
    "sensorImpulses" to sensorImpulses, "validDurationSeconds" to validDurationSeconds,
    "sampleCount" to sampleCount, "startAt" to Date.from(startAt), "endAt" to Date.from(endAt),
)

private fun DailyAggregate.toFirestoreMap() = mapOf(
    "localDate" to localDate.toString(), "leftImpulse" to leftImpulse, "rightImpulse" to rightImpulse,
    "sensorImpulses" to sensorImpulses, "validDurationSeconds" to validDurationSeconds,
    "sampleCount" to sampleCount, "startAt" to startAt?.let(Date::from), "endAt" to endAt?.let(Date::from),
)

private fun Map<String, Any?>.toAggregateDelta() = Delta(
    left = number("leftImpulse"), right = number("rightImpulse"),
    sensors = (this["sensorImpulses"] as? Map<*, *>)?.mapNotNull { (k, v) -> (k as? String)?.let { it to (v as? Number)?.toDouble().orZero() } }?.toMap().orEmpty(),
    duration = number("validDurationSeconds"), samples = (this["sampleCount"] as? Number)?.toLong() ?: 0L,
    start = instant("startAt"), end = instant("endAt"),
)

private fun Map<String, Any?>.toDaily(fallbackDate: LocalDate?): DailyAggregate? {
    val date = (this["localDate"] as? String)?.let { runCatching { LocalDate.parse(it) }.getOrNull() } ?: fallbackDate ?: return null
    val sensors = (this["sensorImpulses"] as? Map<*, *>)?.mapNotNull { (k, v) -> (k as? String)?.let { it to (v as? Number)?.toDouble().orZero() } }?.toMap().orEmpty()
    return DailyAggregate(date, number("leftImpulse"), number("rightImpulse"), sensors, number("validDurationSeconds"),
        (this["sampleCount"] as? Number)?.toLong() ?: 0L, instant("startAt"), instant("endAt"))
}

private fun Map<String, Any?>.number(key: String) = (this[key] as? Number)?.toDouble() ?: 0.0
private fun Map<String, Any?>.instant(key: String) = when (val value = this[key]) {
    is Date -> value.toInstant()
    is com.google.cloud.Timestamp -> value.toDate().toInstant()
    else -> null
}
private fun Double?.orZero() = this ?: 0.0
