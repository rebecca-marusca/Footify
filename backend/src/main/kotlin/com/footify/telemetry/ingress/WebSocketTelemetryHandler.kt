package com.footify.telemetry.ingress

import com.fasterxml.jackson.databind.ObjectMapper
import com.footify.analysis.AnalysisBridge
import com.footify.telemetry.model.SensorPacket
import com.footify.telemetry.service.TelemetryProcessingService
import org.springframework.context.annotation.Configuration
import org.springframework.core.env.Environment
import org.springframework.core.env.Profiles
import org.springframework.web.socket.CloseStatus
import org.springframework.web.socket.TextMessage
import org.springframework.web.socket.WebSocketSession
import org.springframework.web.socket.handler.TextWebSocketHandler
import org.springframework.web.socket.config.annotation.EnableWebSocket
import org.springframework.web.socket.config.annotation.WebSocketConfigurer
import org.springframework.web.socket.config.annotation.WebSocketHandlerRegistry
import org.springframework.web.socket.server.HandshakeInterceptor
import org.springframework.http.server.ServerHttpRequest
import org.springframework.http.server.ServerHttpResponse
import com.google.firebase.auth.FirebaseAuth
import org.springframework.beans.factory.ObjectProvider
import java.util.UUID

class WebSocketTelemetryHandler(
    private val objectMapper: ObjectMapper,
    private val ingress: TelemetryIngressInterface,
    private val analysis: AnalysisBridge? = null,
) : TextWebSocketHandler() {
    override fun afterConnectionEstablished(session: WebSocketSession) {
        session.attributes[UID_ATTRIBUTE] = session.attributes[UID_ATTRIBUTE] ?: "demo-user"
        session.attributes[SESSION_ATTRIBUTE] = UUID.randomUUID().toString()
    }

    override fun handleTextMessage(session: WebSocketSession, message: TextMessage) {
        val uid = session.attributes[UID_ATTRIBUTE] as? String ?: run { session.close(CloseStatus.NOT_ACCEPTABLE); return }
        val sessionId = session.attributes[SESSION_ATTRIBUTE] as? String ?: UUID.randomUUID().toString()
        try {
            val packet = objectMapper.readValue(message.payload, SensorPacket::class.java)
            ingress.accept(uid, sessionId, packet) { heatMap ->
                if (session.isOpen) synchronized(session) {
                    session.sendMessage(TextMessage(objectMapper.writeValueAsString(heatMap)))
                }
            }
            analysis?.onPacket(uid, sessionId, packet)
        } catch (_: Exception) {
            session.close(CloseStatus.BAD_DATA.withReason("Invalid telemetry packet"))
        }
    }

    override fun afterConnectionClosed(session: WebSocketSession, status: CloseStatus) {
        val uid = session.attributes[UID_ATTRIBUTE] as? String ?: return
        val sessionId = session.attributes[SESSION_ATTRIBUTE] as? String ?: return
        analysis?.onClose(uid, sessionId)
    }

    companion object {
        const val UID_ATTRIBUTE = "footify.uid"
        const val SESSION_ATTRIBUTE = "footify.sessionId"
    }
}

class FirebaseWebSocketHandshakeInterceptor(
    private val firebaseAuthProvider: ObjectProvider<FirebaseAuth>,
    private val environment: Environment,
) : HandshakeInterceptor {
    override fun beforeHandshake(request: ServerHttpRequest, response: ServerHttpResponse, wsHandler: org.springframework.web.socket.WebSocketHandler, attributes: MutableMap<String, Any>): Boolean {
        val headers = request.headers
        val uid = if (environment.acceptsProfiles(Profiles.of("demo", "test")) && firebaseAuthProvider.ifAvailable == null) {
            request.uri.query?.split('&')?.firstOrNull { it.startsWith("uid=") }?.substringAfter('=')?.takeIf(String::isNotBlank) ?: "demo-user"
        } else {
            val bearer = headers.getFirst("Authorization")?.takeIf { it.startsWith("Bearer ") }?.substringAfter("Bearer ") ?: return false
            runCatching { firebaseAuthProvider.ifAvailable?.verifyIdToken(bearer)?.uid }.getOrNull() ?: return false
        }
        attributes[WebSocketTelemetryHandler.UID_ATTRIBUTE] = uid
        return true
    }

    override fun afterHandshake(request: ServerHttpRequest, response: ServerHttpResponse, wsHandler: org.springframework.web.socket.WebSocketHandler, exception: Exception?) = Unit
}

@Configuration
@EnableWebSocket
class WebSocketConfig(
    private val objectMapper: ObjectMapper,
    private val ingress: TelemetryIngressInterface,
    private val firebaseAuthProvider: ObjectProvider<FirebaseAuth>,
    private val environment: Environment,
    private val analysis: AnalysisBridge,
) : WebSocketConfigurer {
    override fun registerWebSocketHandlers(registry: WebSocketHandlerRegistry) {
        registry.addHandler(WebSocketTelemetryHandler(objectMapper, ingress, analysis), "/ws/telemetry")
            .addInterceptors(FirebaseWebSocketHandshakeInterceptor(firebaseAuthProvider, environment))
            .setAllowedOriginPatterns("*")
    }
}
