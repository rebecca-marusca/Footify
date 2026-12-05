package com.footify.config

import com.google.firebase.auth.FirebaseAuth
import jakarta.servlet.FilterChain
import jakarta.servlet.http.HttpServletRequest
import jakarta.servlet.http.HttpServletResponse
import org.springframework.context.annotation.Bean
import org.springframework.context.annotation.Configuration
import org.springframework.core.env.Environment
import org.springframework.core.env.Profiles
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken
import org.springframework.security.config.annotation.web.builders.HttpSecurity
import org.springframework.security.core.context.SecurityContextHolder
import org.springframework.security.web.SecurityFilterChain
import org.springframework.security.web.authentication.UsernamePasswordAuthenticationFilter
import org.springframework.boot.web.servlet.FilterRegistrationBean
import org.springframework.stereotype.Component
import org.springframework.web.filter.OncePerRequestFilter

@Component
class FirebaseAuthenticationFilter(
    private val firebaseAuthProvider: org.springframework.beans.factory.ObjectProvider<FirebaseAuth>,
    private val environment: Environment,
) : OncePerRequestFilter() {
    override fun doFilterInternal(request: HttpServletRequest, response: HttpServletResponse, chain: FilterChain) {
        val firebaseAuth = firebaseAuthProvider.ifAvailable
        if (firebaseAuth == null) {
            if (environment.acceptsProfiles(Profiles.of("demo", "test"))) {
                SecurityContextHolder.getContext().authentication = UsernamePasswordAuthenticationToken("demo-user", null, emptyList())
                chain.doFilter(request, response)
            } else {
                response.sendError(HttpServletResponse.SC_UNAUTHORIZED, "Firebase authentication is not configured")
            }
            return
        }
        val token = request.getHeader("Authorization")?.takeIf { it.startsWith("Bearer ") }?.substringAfter("Bearer ")
        if (token.isNullOrBlank()) {
            response.sendError(HttpServletResponse.SC_UNAUTHORIZED, "Bearer Firebase ID token required")
            return
        }
        val uid = try {
            firebaseAuth.verifyIdToken(token).uid
        } catch (_: Exception) {
            response.sendError(HttpServletResponse.SC_UNAUTHORIZED, "Invalid Firebase ID token")
            return
        }
        SecurityContextHolder.getContext().authentication = UsernamePasswordAuthenticationToken(uid, null, emptyList())
        chain.doFilter(request, response)
    }
}

@Configuration
class SecurityConfig {
    @Bean
    fun disableContainerRegistration(firebaseFilter: FirebaseAuthenticationFilter) =
        FilterRegistrationBean(firebaseFilter).apply { isEnabled = false }

    @Bean
    fun securityFilterChain(http: HttpSecurity, firebaseFilter: FirebaseAuthenticationFilter): SecurityFilterChain =
        http.csrf { it.disable() }
            .authorizeHttpRequests { it.anyRequest().authenticated() }
            .addFilterBefore(firebaseFilter, UsernamePasswordAuthenticationFilter::class.java)
            .build()
}
