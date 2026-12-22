package com.streamhit.app.util

import android.content.Context
import android.os.Build
import com.streamhit.app.BuildConfig
import com.streamhit.app.data.analytics.AppAnalyticsManager
import com.streamhit.app.data.api.RetrofitClient
import org.json.JSONObject
import java.io.OutputStreamWriter
import java.io.PrintWriter
import java.io.StringWriter
import java.net.HttpURLConnection
import java.net.URL

/**
 * Lightweight crash telemetry reporter:
 * - Persists uncaught exceptions synchronously to SharedPreferences before process death
 * - Attempts an immediate best-effort POST to /api/app/crash-log
 * - Automatically flushes any unsent crash report on the very next app startup
 */
object CrashReporter {

    private const val PREFS_NAME = "nxly_crash_reporter"
    private const val KEY_PENDING_CRASH = "pending_crash_json"
    private const val CRASH_ENDPOINT = "${RetrofitClient.BASE_URL}api/app/crash-log"

    @Volatile
    private var installed = false

    fun install(context: Context) {
        if (installed) return
        installed = true
        val appCtx = context.applicationContext

        // 1. Flush any crash persisted from a previous run
        flushPendingAsync(appCtx)

        // 2. Wrap default uncaught exception handler
        val previousHandler = Thread.getDefaultUncaughtExceptionHandler()
        Thread.setDefaultUncaughtExceptionHandler { thread, throwable ->
            try {
                val jsonPayload = buildCrashJson(appCtx, thread, throwable)
                // Synchronous commit so crash survives immediate OS process termination
                appCtx.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
                    .edit()
                    .putString(KEY_PENDING_CRASH, jsonPayload)
                    .commit()

                // Best-effort quick send before handing off to system crash handler
                val sender = Thread {
                    if (postJsonSync(jsonPayload)) {
                        try {
                            appCtx.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
                                .edit()
                                .remove(KEY_PENDING_CRASH)
                                .commit()
                        } catch (_: Throwable) {}
                    }
                }
                sender.isDaemon = true
                sender.start()
                try {
                    sender.join(1400L)
                } catch (_: InterruptedException) {}
            } catch (_: Throwable) {
                // Never throw from inside crash handler
            } finally {
                previousHandler?.uncaughtException(thread, throwable)
            }
        }
    }

    private fun flushPendingAsync(appCtx: Context) {
        val t = Thread {
            try {
                val prefs = appCtx.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
                val pending = prefs.getString(KEY_PENDING_CRASH, null)
                if (!pending.isNullOrBlank()) {
                    if (postJsonSync(pending)) {
                        prefs.edit().remove(KEY_PENDING_CRASH).apply()
                    }
                }
            } catch (_: Throwable) {}
        }
        t.isDaemon = true
        t.start()
    }

    private fun buildCrashJson(appCtx: Context, thread: Thread, throwable: Throwable): String {
        val sw = StringWriter()
        throwable.printStackTrace(PrintWriter(sw))
        val fullTrace = sw.toString()
        val cappedTrace = if (fullTrace.length > 8000) fullTrace.substring(0, 8000) else fullTrace

        val deviceId = try {
            AppAnalyticsManager.cachedDeviceId ?: AppAnalyticsManager.getDeviceId(appCtx)
        } catch (_: Throwable) {
            "unknown"
        }

        return JSONObject().apply {
            put("device_id", deviceId)
            put("device_model", "${Build.MANUFACTURER} ${Build.MODEL}".trim())
            put("os_version", "Android ${Build.VERSION.RELEASE} (API ${Build.VERSION.SDK_INT})")
            put("app_version", "${BuildConfig.VERSION_NAME} (${BuildConfig.VERSION_CODE})")
            put("thread_name", thread.name ?: "unknown")
            put("exception_class", throwable.javaClass.name)
            put("message", (throwable.message ?: "").take(500))
            put("stack_trace", cappedTrace)
            put("client_ts", System.currentTimeMillis())
        }.toString()
    }

    private fun postJsonSync(jsonBody: String): Boolean {
        var conn: HttpURLConnection? = null
        return try {
            conn = (URL(CRASH_ENDPOINT).openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"
                connectTimeout = 1500
                readTimeout = 2000
                doOutput = true
                setRequestProperty("Content-Type", "application/json; charset=UTF-8")
                setRequestProperty("User-Agent", "NXLY-CrashReporter/${BuildConfig.VERSION_NAME}")
            }
            OutputStreamWriter(conn.outputStream, Charsets.UTF_8).use { writer ->
                writer.write(jsonBody)
                writer.flush()
            }
            conn.responseCode in 200..299
        } catch (_: Throwable) {
            false
        } finally {
            try { conn?.disconnect() } catch (_: Throwable) {}
        }
    }
}
