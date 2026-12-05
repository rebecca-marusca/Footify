package com.footify.analysis

import com.fasterxml.jackson.databind.JsonNode
import com.footify.config.AppConfig
import com.footify.telemetry.model.SensorPacket
import jakarta.annotation.PreDestroy
import org.slf4j.LoggerFactory
import org.springframework.stereotype.Service
import java.time.Instant
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.Executors

/**
 * Forwards live telemetry to the analysis server and keeps its latest answers in memory.
 *
 * The backend keeps doing the cheap live work itself (heat map, balance). Every [AnalysisProperties.chunkMs]
 * the buffered packets go to the server as one chunk; the server returns gait/fatigue/alerts, which are cached
 * here so the app can poll the backend without ever reaching the server. All server calls run on one
 * background thread, in order, and a slow or missing server never blocks or breaks the telemetry stream.
 */
@Service
class AnalysisBridge(
    private val client: AnalysisServerClient,
    private val props: AnalysisProperties,
    private val appConfig: AppConfig,
) {
    private val log = LoggerFactory.getLogger(javaClass)
    private val worker = Executors.newSingleThreadExecutor { Thread(it, "analysis-bridge").apply { isDaemon = true } }

    /** Same sensor order for every frame; positions use the server's frame (x: -1 lateral..+1 medial, y: heel 0..toes 1). */
    private val sensorIds: List<String> = appConfig.sensorRegions.keys.toList()
    private val layout = sensorIds.map { id ->
        val medial = id.contains("medial"); val lateral = id.contains("lateral")
        val x = if (medial) 0.5 else if (lateral) -0.5 else 0.0
        when {
            id.startsWith("heel") -> mapOf("name" to id, "x" to x, "y" to 0.1, "region" to "heel")
            id.startsWith("midfoot") -> mapOf("name" to id, "x" to x, "y" to 0.45, "region" to "midfoot")
            id.startsWith("toe") -> mapOf("name" to id, "x" to x, "y" to 0.92, "region" to "toes")
            else -> mapOf("name" to id, "x" to x, "y" to 0.72, "region" to "forefoot")
        }
    }

    private class Live(val uid: String, val mode: String, val startedAt: Instant) {
        @Volatile var serverSessionId: String? = null
        @Volatile var failed = false
        var seq = 0
        val buffer = mutableListOf<Map<String, Any>>()
        var bufferStartMs = 0L
        val alerts = ArrayDeque<JsonNode>()
        @Volatile var lastWindow: JsonNode? = null
        @Volatile var fatigue: JsonNode? = null
    }

    private val live = ConcurrentHashMap<String, Live>()           // key: uid/connectionId
    private val latestByUser = ConcurrentHashMap<String, String>()  // uid -> key of the newest connection
    private val reports = ConcurrentHashMap<String, JsonNode>()     // server session id -> final report

    fun onPacket(uid: String, connectionId: String, packet: SensorPacket) {
        if (!props.enabled) return
        val key = "$uid/$connectionId"
        val state = live.computeIfAbsent(key) {
            Live(uid, packet.source.mode, packet.timestamp).also { s ->
                latestByUser[uid] = key
                worker.execute { startSession(s) }
            }
        }
        if (state.failed) return
        val t = packet.timestamp.toEpochMilli() - state.startedAt.toEpochMilli()
        val chunk: List<Map<String, Any>>? = synchronized(state) {
            if (state.buffer.isEmpty()) state.bufferStartMs = t
            state.buffer += frame(t, "L", packet.left.associate { it.sensorId to it.rawGrams })
            state.buffer += frame(t, "R", packet.right.associate { it.sensorId to it.rawGrams })
            if (t - state.bufferStartMs >= props.chunkMs) state.buffer.toList().also { state.buffer.clear() } else null
        }
        if (chunk != null) worker.execute { sendChunk(state, chunk) }
    }

    /** Connection closed: flush what is left and ask the server for the end-of-session report. */
    fun onClose(uid: String, connectionId: String) {
        val state = live.remove("$uid/$connectionId") ?: return
        val rest = synchronized(state) { state.buffer.toList().also { state.buffer.clear() } }
        worker.execute {
            if (rest.isNotEmpty()) sendChunk(state, rest)
            val sid = state.serverSessionId ?: return@execute
            runCatching { reports[sid] = client.post("/sessions/$sid/end", mapOf("audience" to "general", "use_llm" to false)) }
                .onFailure { log.warn("could not end analysis session {}: {}", sid, it.message) }
        }
    }

    /** What the backend already knows about the user's current recording - no server call. */
    fun liveSnapshot(uid: String): Map<String, Any?> {
        val state = latestByUser[uid]?.let { live[it] }
            ?: return mapOf("recording" to false)
        return mapOf(
            "recording" to true,
            "sessionId" to state.serverSessionId,
            "analysisAvailable" to (state.serverSessionId != null && !state.failed),
            "window" to state.lastWindow,
            "fatigue" to state.fatigue,
            "alerts" to synchronized(state) { state.alerts.toList() },
        )
    }

    fun cachedReport(sessionId: String): JsonNode? = reports[sessionId]
    fun rememberReport(sessionId: String, report: JsonNode) {
        if (report.path("session").path("status").asText() == "ended") reports[sessionId] = report
    }

    private fun frame(t: Long, side: String, values: Map<String, Double>): Map<String, Any> =
        mapOf("t" to t, "side" to side, "p" to sensorIds.map { Math.round((values[it] ?: 0.0).coerceIn(0.0, appConfig.maxSensorGrams)).toInt() })

    private fun startSession(state: Live) {
        try {
            client.ensureUser(state.uid)
            val session = client.post("/sessions", mapOf(
                "user_id" to state.uid, "activity_type" to "free", "title" to "${state.mode} recording",
                "sides" to listOf("L", "R"), "sensor_count" to sensorIds.size, "layout" to layout,
                "sample_rate_hz" to appConfig.samplingHz, "started_at" to state.startedAt.toString(),
            ))
            state.serverSessionId = session.path("id").asText()
        } catch (e: Exception) {
            state.failed = true
            log.warn("analysis server unavailable, live heat map continues without analysis: {}", e.message)
        }
    }

    private fun sendChunk(state: Live, frames: List<Map<String, Any>>) {
        val sid = state.serverSessionId ?: return
        try {
            val result = client.post("/sessions/$sid/chunks", mapOf("seq" to state.seq, "frames" to frames))
            state.seq += 1
            result.path("windows").lastOrNull()?.let { state.lastWindow = it }
            result.path("fatigue").takeIf { !it.isMissingNode && !it.isNull }?.let { state.fatigue = it }
            synchronized(state) {
                result.path("insights").forEach { state.alerts.addLast(it) }
                while (state.alerts.size > 20) state.alerts.removeFirst()
            }
        } catch (e: Exception) {
            log.warn("analysis chunk {} for {} failed: {}", state.seq, sid, e.message)
        }
    }

    @PreDestroy
    fun shutdown() {
        worker.shutdown()
    }
}
