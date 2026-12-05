package com.footify.analysis

import com.fasterxml.jackson.databind.JsonNode
import org.springframework.http.HttpStatus
import org.springframework.http.ResponseEntity
import org.springframework.security.core.context.SecurityContextHolder
import org.springframework.web.bind.annotation.ExceptionHandler
import org.springframework.web.bind.annotation.GetMapping
import org.springframework.web.bind.annotation.PathVariable
import org.springframework.web.bind.annotation.PostMapping
import org.springframework.web.bind.annotation.RequestMapping
import org.springframework.web.bind.annotation.RequestParam
import org.springframework.web.bind.annotation.RestController
import java.util.concurrent.ConcurrentHashMap

/**
 * What the app calls for analysis. Live data comes from the backend's memory; history comes from the
 * analysis server through a short cache, so many app screens refreshing never multiply server load.
 */
@RestController
@RequestMapping("/api/v1/analysis")
class AnalysisController(
    private val bridge: AnalysisBridge,
    private val client: AnalysisServerClient,
    private val props: AnalysisProperties,
) {
    private data class Cached(val at: Long, val value: JsonNode)
    private val cache = ConcurrentHashMap<String, Cached>()

    private fun uid(): String = SecurityContextHolder.getContext().authentication?.principal as? String
        ?: throw IllegalStateException("Authenticated user is required")

    private fun cached(path: String, ttlMs: Long = props.cacheTtlMs): JsonNode {
        val now = System.currentTimeMillis()
        cache[path]?.takeIf { now - it.at < ttlMs }?.let { return it.value }
        return client.get(path).also { cache[path] = Cached(now, it) }
    }

    /** Current recording: latest window, fatigue and alerts. Never calls the server. */
    @GetMapping("/live")
    fun live(): Map<String, Any?> = bridge.liveSnapshot(uid())

    @GetMapping("/sessions")
    fun sessions(@RequestParam(defaultValue = "20") limit: Int): JsonNode =
        cached("/sessions?user_id=${AnalysisServerClient.enc(uid())}&limit=$limit")

    /** Full report (gait, anomalies, fatigue, coaching, health). Ended sessions are cached for good. */
    @GetMapping("/sessions/{id}/report")
    fun report(@PathVariable id: String): JsonNode {
        checkOwner(id)
        bridge.cachedReport(id)?.let { return it }
        return client.get("/sessions/$id/report").also { bridge.rememberReport(id, it) }
    }

    @GetMapping("/sessions/{id}/windows")
    fun windows(@PathVariable id: String): JsonNode {
        checkOwner(id)
        return cached("/sessions/$id/windows")
    }

    @GetMapping("/insights")
    fun insights(@RequestParam(defaultValue = "false") unacknowledged: Boolean): JsonNode =
        cached("/users/${AnalysisServerClient.enc(uid())}/insights?unacknowledged=$unacknowledged&limit=50")

    @PostMapping("/insights/{id}/ack")
    fun ack(@PathVariable id: String): JsonNode {
        cache.keys.removeIf { it.startsWith("/users/") }
        return client.post("/insights/$id/ack", null)
    }

    /**
     * Trained screening model (Parkinson's-like walking pattern). Result for an ended session never changes,
     * so it is cached for good; for a session still recording it is reused for the normal cache time.
     */
    @GetMapping("/sessions/{id}/screening")
    fun screening(@PathVariable id: String): JsonNode {
        checkOwner(id)
        screenings[id]?.let { return it }
        val result = cached("/ai/sessions/$id/screening")
        val ended = cached("/sessions/$id", props.cacheTtlMs).path("status").asText() == "ended"
        if (ended && result.path("available").asBoolean()) screenings[id] = result
        return result
    }

    /** Whether the server has the trained model loaded, plus its evaluation report. */
    @GetMapping("/screening/model")
    fun screeningModel(): JsonNode = cached("/ai/screening/model", props.cacheTtlMs * 10)

    private val screenings = ConcurrentHashMap<String, JsonNode>()

    /** Long-term trends; changes at most once per session, so cached longer. */
    @GetMapping("/health")
    fun health(): JsonNode = cached("/ai/users/${AnalysisServerClient.enc(uid())}/health", props.cacheTtlMs * 10)

    private fun checkOwner(sessionId: String) {
        val owner = cached("/sessions/$sessionId", props.cacheTtlMs * 10).path("user_id").asText()
        if (owner != uid()) throw AnalysisServerException(404, "session $sessionId not found")
    }

    @ExceptionHandler(AnalysisServerException::class)
    fun serverError(e: AnalysisServerException): ResponseEntity<Map<String, String>> =
        ResponseEntity.status(if (e.status == 404) HttpStatus.NOT_FOUND else HttpStatus.BAD_GATEWAY)
            .body(mapOf("detail" to (e.message ?: "analysis server error")))

    @ExceptionHandler(java.io.IOException::class)
    fun unreachable(e: java.io.IOException): ResponseEntity<Map<String, String>> =
        ResponseEntity.status(HttpStatus.SERVICE_UNAVAILABLE).body(mapOf("detail" to "analysis server unreachable: ${e.message}"))
}
