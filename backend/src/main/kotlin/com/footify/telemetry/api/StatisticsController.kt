package com.footify.telemetry.api

import com.footify.telemetry.model.PeriodType
import com.footify.telemetry.model.Statistics
import com.footify.telemetry.service.TelemetryProcessingService
import org.springframework.format.annotation.DateTimeFormat
import org.springframework.security.core.context.SecurityContextHolder
import org.springframework.web.bind.annotation.GetMapping
import org.springframework.web.bind.annotation.PathVariable
import org.springframework.web.bind.annotation.RequestMapping
import org.springframework.web.bind.annotation.RequestParam
import org.springframework.web.bind.annotation.RestController
import java.time.LocalDate
import java.time.ZoneId

@RestController
@RequestMapping("/api/v1/statistics")
class StatisticsController(private val service: TelemetryProcessingService) {
    @GetMapping("/{period}")
    fun getStatistics(
        @PathVariable period: String,
        @RequestParam(defaultValue = "UTC") zone: String,
        @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) from: LocalDate?,
        @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) to: LocalDate?,
        @RequestParam(defaultValue = "real") dataset: String,
    ): Statistics {
        val uid = SecurityContextHolder.getContext().authentication?.principal as? String
            ?: throw IllegalStateException("Authenticated user is required")
        val zoneId = runCatching { ZoneId.of(zone) }.getOrElse { throw IllegalArgumentException("Invalid zone '$zone'") }
        return service.statistics(uid, PeriodType.parse(period), zoneId, from = from, to = to, dataset = dataset)
    }
}
