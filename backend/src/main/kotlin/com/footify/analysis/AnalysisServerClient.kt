package com.footify.analysis

import com.fasterxml.jackson.databind.JsonNode
import com.fasterxml.jackson.databind.ObjectMapper
import org.springframework.boot.context.properties.ConfigurationProperties
import org.springframework.boot.context.properties.EnableConfigurationProperties
import org.springframework.context.annotation.Configuration
import org.springframework.stereotype.Component
import java.net.URI
import java.net.URLEncoder
import java.net.http.HttpClient
import java.net.http.HttpRequest
import java.net.http.HttpResponse
import java.time.Duration

/** Where the Python analysis server (server/run.py) lives. */
@ConfigurationProperties(prefix = "footify.analysis")
data class AnalysisProperties(
    var enabled: Boolean = true,
    var baseUrl: String = "http://localhost:8000",
    var apiKey: String = "",
    /** Telemetry is forwarded to the server in chunks of this length. */
    var chunkMs: Long = 2_000,
    /** How long list/health answers are reused before the server is asked again. */
    var cacheTtlMs: Long = 30_000,
    var timeoutMs: Long = 5_000,
)

@Configuration
@EnableConfigurationProperties(AnalysisProperties::class)
class AnalysisPropertiesRegistration

class AnalysisServerException(val status: Int, message: String) : RuntimeException(message)

/** Thin JSON/HTTP client for the analysis server's /api/v1 API. */
@Component
class AnalysisServerClient(
    private val props: AnalysisProperties,
    private val mapper: ObjectMapper,
) {
    private val http = HttpClient.newBuilder().version(HttpClient.Version.HTTP_1_1).connectTimeout(Duration.ofMillis(props.timeoutMs)).build()

    fun get(path: String): JsonNode = send("GET", path, null)
    fun post(path: String, body: Any?): JsonNode = send("POST", path, body)

    fun ensureUser(uid: String) {
        try {
            get("/users/${enc(uid)}")
        } catch (e: AnalysisServerException) {
            if (e.status != 404) throw e
            post("/users", mapOf("id" to uid, "name" to uid, "role" to "general"))
        }
    }

    private fun send(method: String, path: String, body: Any?): JsonNode {
        val builder = HttpRequest.newBuilder(URI.create(props.baseUrl.trimEnd('/') + "/api/v1" + path))
            .timeout(Duration.ofMillis(props.timeoutMs))
            .header("Accept", "application/json")
        if (props.apiKey.isNotBlank()) builder.header("X-API-Key", props.apiKey)
        val publisher = if (body == null) HttpRequest.BodyPublishers.noBody()
        else HttpRequest.BodyPublishers.ofString(mapper.writeValueAsString(body))
        if (body != null) builder.header("Content-Type", "application/json")
        val response = http.send(builder.method(method, publisher).build(), HttpResponse.BodyHandlers.ofString())
        if (response.statusCode() !in 200..299) {
            throw AnalysisServerException(response.statusCode(), "analysis server $method $path -> ${response.statusCode()}: ${response.body()}")
        }
        return if (response.body().isNullOrBlank()) mapper.createObjectNode() else mapper.readTree(response.body())
    }

    companion object {
        fun enc(value: String): String = URLEncoder.encode(value, Charsets.UTF_8)
    }
}
