package com.footify.telemetry.service

import com.footify.config.AppConfig
import com.footify.telemetry.evaluation.PressureEvaluator
import com.footify.telemetry.ingress.TelemetryIngressInterface
import com.footify.telemetry.model.DailyAggregate
import com.footify.telemetry.model.HeatMap
import com.footify.telemetry.model.MinuteBucket
import com.footify.telemetry.model.PeriodType
import com.footify.telemetry.model.SensorPacket
import com.footify.telemetry.model.Statistics
import com.footify.telemetry.repository.TelemetryRepositoryInterface
import com.footify.telemetry.repository.InMemoryTelemetryRepository
import com.footify.telemetry.time.PeriodWindow
import org.springframework.scheduling.annotation.Scheduled
import org.springframework.stereotype.Service
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.temporal.ChronoUnit
import java.util.concurrent.ConcurrentHashMap

@Service
class TelemetryProcessingService(
    private val evaluator: PressureEvaluator,
    private val repository: TelemetryRepositoryInterface,
    private val config: AppConfig,
) : TelemetryIngressInterface {
    private data class BucketAccumulator(
        val id: String,
        val localDate: LocalDate,
        var leftImpulse: Double = 0.0,
        var rightImpulse: Double = 0.0,
        val sensorImpulses: MutableMap<String, Double> = mutableMapOf(),
        var validDurationSeconds: Double = 0.0,
        var sampleCount: Long = 0,
        var startAt: Instant? = null,
        var endAt: Instant? = null,
        var lastPersistedSnapshot: MinuteBucket? = null,
    ) {
        fun snapshot(): MinuteBucket = MinuteBucket(id, localDate, leftImpulse, rightImpulse, sensorImpulses.toMap(),
            validDurationSeconds, sampleCount, startAt ?: Instant.EPOCH, endAt ?: Instant.EPOCH)
    }

    private data class SessionState(
        val sourceMode: String,
        val lock: Any = Any(),
        var previousAt: Instant? = null,
        var previousSequence: Long? = null,
        var previousLeft: Map<String, Double>? = null,
        var previousRight: Map<String, Double>? = null,
        var leftImpulse: Double = 0.0,
        var rightImpulse: Double = 0.0,
        var lastHeatMapAt: Instant? = null,
        val buckets: MutableMap<String, BucketAccumulator> = linkedMapOf(),
    )

    private val sessions = ConcurrentHashMap<String, SessionState>()
    // Demo data never enters the real repository, including when Firestore is configured.
    private val demoRepository = InMemoryTelemetryRepository()

    override fun accept(uid: String, sessionId: String, packet: SensorPacket, publish: (HeatMap) -> Unit) {
        require(uid.isNotBlank() && sessionId.isNotBlank()) { "uid and sessionId are required" }
        val key = "$uid/$sessionId"
        val state = sessions.computeIfAbsent(key) { SessionState(sourceMode = packet.source.mode) }
        synchronized(state.lock) {
            require(state.sourceMode == packet.source.mode) { "Source mode cannot change within a connection" }
            val lastSequence = state.previousSequence
            val lastTimestamp = state.previousAt
            require(lastSequence == null || packet.sequence > lastSequence) {
                "sequence numbers must increase during a telemetry session"
            }
            require(lastTimestamp == null || packet.timestamp.isAfter(lastTimestamp)) {
                "packet timestamps must increase during a telemetry session"
            }
            val preliminary = evaluator.evaluate(packet, state.leftImpulse, state.rightImpulse)
            val left = preliminary.left.sensors.associate { it.sensorId to it.grams }
            val right = preliminary.right.sensors.associate { it.sensorId to it.grams }
            val previousAt = state.previousAt
            val elapsedMs = previousAt?.let { ChronoUnit.MILLIS.between(it, packet.timestamp) }
            if (elapsedMs != null && elapsedMs in 1..config.maxIntegrationGapMs) {
                val dt = elapsedMs / 1_000.0
                val oldLeft = state.previousLeft!!
                val oldRight = state.previousRight!!
                require(oldLeft.keys == left.keys && oldRight.keys == right.keys) {
                    "sensor IDs must remain stable during a telemetry session"
                }
                val left0 = oldLeft.values.sum(); val left1 = left.values.sum()
                val right0 = oldRight.values.sum(); val right1 = right.values.sum()
                val leftArea = (left0 + left1) * 0.5 * dt
                val rightArea = (right0 + right1) * 0.5 * dt
                state.leftImpulse += leftArea
                state.rightImpulse += rightArea
                val minuteStart = packet.timestamp.truncatedTo(ChronoUnit.MINUTES)
                val bucketId = minuteStart.toEpochMilli().toString()
                val date = packet.timestamp.atZone(packet.zoneId()).toLocalDate()
                val bucket = state.buckets.getOrPut(bucketId) { BucketAccumulator(bucketId, date) }
                bucket.leftImpulse += leftArea
                bucket.rightImpulse += rightArea
                bucket.validDurationSeconds += dt
                oldLeft.forEach { (sensorId, oldValue) ->
                    val area = (oldValue + left.getValue(sensorId)) * 0.5 * dt
                    bucket.sensorImpulses["left:$sensorId"] = (bucket.sensorImpulses["left:$sensorId"] ?: 0.0) + area
                }
                oldRight.forEach { (sensorId, oldValue) ->
                    val area = (oldValue + right.getValue(sensorId)) * 0.5 * dt
                    bucket.sensorImpulses["right:$sensorId"] = (bucket.sensorImpulses["right:$sensorId"] ?: 0.0) + area
                }
                bucket.startAt = minOf(bucket.startAt ?: packet.timestamp, previousAt!!)
                bucket.endAt = maxOf(bucket.endAt ?: packet.timestamp, packet.timestamp)
            }
            val minuteStart = packet.timestamp.truncatedTo(ChronoUnit.MINUTES)
            val bucketId = minuteStart.toEpochMilli().toString()
            val date = packet.timestamp.atZone(packet.zoneId()).toLocalDate()
            val sampleBucket = state.buckets.getOrPut(bucketId) { BucketAccumulator(bucketId, date) }
            sampleBucket.sampleCount += 1
            sampleBucket.startAt = minOf(sampleBucket.startAt ?: packet.timestamp, packet.timestamp)
            sampleBucket.endAt = maxOf(sampleBucket.endAt ?: packet.timestamp, packet.timestamp)
            state.previousAt = packet.timestamp
            state.previousSequence = packet.sequence
            state.previousLeft = left
            state.previousRight = right

            val cadenceMs = 1_000L / config.heatMapHz.coerceAtLeast(1)
            val last = state.lastHeatMapAt
            if (last == null || ChronoUnit.MILLIS.between(last, packet.timestamp) >= cadenceMs) {
                state.lastHeatMapAt = packet.timestamp
                publish(evaluator.evaluate(packet, state.leftImpulse, state.rightImpulse))
            }
        }
    }

    @Scheduled(fixedDelayString = "\${footify.app.flush-interval-ms:60000}")
    fun flushDueBuckets() {
        flushBuckets(Instant.now(), force = false)
    }

    fun flushPending() {
        flushBuckets(Instant.now(), force = true)
    }

    private fun flushBuckets(now: Instant, force: Boolean) {
        sessions.forEach { (key, state) ->
            val split = key.indexOf('/')
            if (split <= 0) return@forEach
            val uid = key.substring(0, split)
            val sessionId = key.substring(split + 1)
            val pending = synchronized(state.lock) {
                state.buckets.values.mapNotNull { accumulator ->
                    val snapshot = accumulator.snapshot()
                    if (force || snapshot != accumulator.lastPersistedSnapshot) accumulator to snapshot else null
                }
            }
            pending.forEach { (accumulator, snapshot) ->
                val target = if (state.sourceMode == "real") repository else demoRepository
                target.replaceMinuteAndApplyDelta(uid, sessionId, snapshot)
                synchronized(state.lock) {
                    accumulator.lastPersistedSnapshot = snapshot
                    val isOlderMinute = accumulator.id.toLongOrNull()?.let {
                        it < now.truncatedTo(ChronoUnit.MINUTES).toEpochMilli()
                    } == true
                    if (isOlderMinute && state.buckets[accumulator.id] === accumulator && accumulator.snapshot() == snapshot) {
                        state.buckets.remove(accumulator.id)
                    }
                }
            }
        }
    }

    fun statistics(
        uid: String,
        period: PeriodType,
        zone: ZoneId,
        today: LocalDate = LocalDate.now(zone),
        from: LocalDate? = null,
        to: LocalDate? = null,
        dataset: String = "real",
    ): Statistics {
        require(dataset in setOf("real", "demo")) { "dataset must be real or demo" }
        val target = if (dataset == "demo") demoRepository else repository
        require((from == null) == (to == null)) { "from and to must be supplied together" }
        val window = if (from != null && to != null) PeriodWindow.explicit(from, to) else PeriodWindow.current(period, today)
        val currentDays = target.findDays(uid, window.start, window.endExclusive.minusDays(1))
        val previousDays = target.findDays(uid, window.previousStart, window.previousEndExclusive.minusDays(1))
        val current = aggregate(currentDays)
        val previous = aggregate(previousDays)
        val currentScore = scoreOrNull(current)
        val previousScore = scoreOrNull(previous)
        val enough = current.sampleCount >= config.minimumComparisonSamples && previous.sampleCount >= config.minimumComparisonSamples
        val improvement = if (enough && currentScore != null && previousScore != null) currentScore - previousScore else null
        val overview = when {
            currentScore == null -> "No usable pressure data is available for this ${period.wireValue}."
            current.sampleCount < config.minimumComparisonSamples -> "Limited data: balance score is ${currentScore.roundToInt()}% from ${current.sampleCount} paired samples."
            previous.sampleCount == 0L -> "Balance score was ${currentScore.roundToInt()}% from ${current.sampleCount} paired samples; no previous-period data is available."
            improvement == null -> "Balance score was ${currentScore.roundToInt()}% from ${current.sampleCount} paired samples; previous-period data is too sparse to compare."
            else -> "Balance score was ${currentScore.roundToInt()}%, ${if (improvement >= 0) "up" else "down"} ${kotlin.math.abs(improvement).roundToInt()} points from the previous period."
        }
        return Statistics(period, window.startInstant(zone), window.endInstant(zone), currentScore, improvement, overview, current.sampleCount, dataset)
    }

    private data class Totals(val left: Double, val right: Double, val sampleCount: Long)
    private fun aggregate(days: List<DailyAggregate>) = Totals(days.sumOf { it.leftImpulse }, days.sumOf { it.rightImpulse }, days.sumOf { it.sampleCount })
    private fun scoreOrNull(totals: Totals): Double? {
        if (totals.sampleCount == 0L || totals.left + totals.right <= 0.0) return null
        return evaluator.balanceScore(totals.left, totals.right)
    }

    private fun Double.roundToInt() = kotlin.math.round(this).toInt()
}
