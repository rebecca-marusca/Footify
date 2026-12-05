package com.footify.telemetry.ingress

import com.footify.telemetry.model.HeatMap
import com.footify.telemetry.model.SensorPacket

interface TelemetryIngressInterface {
    fun accept(uid: String, sessionId: String, packet: SensorPacket, publish: (HeatMap) -> Unit)
}
