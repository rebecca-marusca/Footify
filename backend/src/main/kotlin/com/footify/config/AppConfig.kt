package com.footify.config

import com.footify.telemetry.model.SensorRegion
import org.springframework.boot.context.properties.ConfigurationProperties
import org.springframework.context.annotation.Configuration
import org.springframework.boot.context.properties.EnableConfigurationProperties

@ConfigurationProperties(prefix = "footify.app")
data class AppConfig(
    var maxSensorGrams: Double = 5_000.0,
    var lowContactMinGrams: Double = 50.0,
    var mediumContactMinGrams: Double = 1_000.0,
    var highContactMinGrams: Double = 2_500.0,
    var overloadRatio: Double = 1.25,
    var dominanceRatio: Double = 0.60,
    var samplingHz: Int = 10,
    var heatMapHz: Int = 10,
    var flushIntervalMs: Long = 60_000,
    var aggregationIntervalMs: Long = 900_000,
    var maxIntegrationGapMs: Long = 500,
    var minimumComparisonSamples: Long = 30,
    var sensorRegions: Map<String, SensorRegion> = mapOf(
        "heel" to SensorRegion.HEEL,
        "midfoot_medial" to SensorRegion.MIDFOOT,
        "midfoot_lateral" to SensorRegion.MIDFOOT,
        "forefoot_medial" to SensorRegion.FOREFOOT,
        "forefoot_lateral" to SensorRegion.FOREFOOT,
    ),
) {
    init {
        require(maxSensorGrams > 0.0)
        require(lowContactMinGrams >= 0.0 && lowContactMinGrams < mediumContactMinGrams)
        require(mediumContactMinGrams < highContactMinGrams && highContactMinGrams <= maxSensorGrams)
        require(overloadRatio.isFinite() && overloadRatio > 1.0)
        require(dominanceRatio in 0.5..1.0)
        require(samplingHz > 0 && heatMapHz > 0)
        require(flushIntervalMs > 0 && aggregationIntervalMs > 0 && maxIntegrationGapMs > 0)
        require(minimumComparisonSamples >= 1)
    }
}

@Configuration
@EnableConfigurationProperties(AppConfig::class)
class AppConfigRegistration
