package com.streamhit.app.util

import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.streamhit.app.data.analytics.AppAnalyticsManager
import com.streamhit.app.data.api.RetrofitClient
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import org.json.JSONObject
import java.util.concurrent.ConcurrentHashMap

object SponsorAdManager {

    const val PLACEMENT_DOWNLOAD_TURBO = "download_turbo"
    const val PLACEMENT_PLAYER_START = "player_start"
    const val PLACEMENT_PLAYER_INTERVAL = "player_interval"
    const val PLACEMENT_DOWNLOAD_SINGLE = "download_single"
    const val PLACEMENT_LIVETV = "livetv"
    const val PLACEMENT_APP_LAUNCH = "app_launch"

    private const val PREFS_NAME = "streamhit_sponsor_ad_prefs"
    private const val KEY_ADMIN_SPONSOR_URL = "admin_sponsor_url"
    private const val KEY_IS_ENABLED = "admin_ad_enabled"
    private const val KEY_AD_DURATION = "admin_ad_duration"
    private const val KEY_DURATION_CLICKED = "admin_duration_clicked"
    private const val KEY_DURATION_NO_CLICK = "admin_duration_no_click"
    private const val KEY_PLAYBACK_INTERVAL_MINUTES = "admin_playback_interval_minutes"
    private const val KEY_PLACEMENTS_JSON = "admin_placements_json"
    private const val KEY_DIALOG_TITLE = "admin_dialog_title"
    private const val KEY_DIALOG_MESSAGE = "admin_dialog_message"
    private const val KEY_BUTTON_TEXT = "admin_button_text"
    private const val KEY_CANCEL_TEXT = "admin_cancel_text"
    private const val KEY_PLAYER_WEBVIEW_ENABLED = "admin_player_webview_enabled"
    private const val KEY_PLAYER_WEBVIEW_HIDE_VIP = "admin_player_webview_hide_vip"
    private const val KEY_PLAYER_WEBVIEW_REFRESH = "admin_player_webview_refresh"
    private const val KEY_PLAYER_WEBVIEW_URLS = "admin_player_webview_urls"
    private const val KEY_PHONE_OPEN_IN_BROWSER = "admin_phone_open_in_browser"
    private const val KEY_PHONE_BROWSER_STAY_SECONDS = "admin_phone_browser_stay_seconds"
    private const val KEY_LAST_AD_UNLOCK_MS = "last_ad_unlock_timestamp_ms"
    private const val KEY_LAST_BROWSER_LAUNCH_MS = "last_browser_launch_timestamp_ms"
    private const val KEY_LAST_BROWSER_REQUIRED_SEC = "last_browser_required_sec"
    private const val RECENT_AD_COOLDOWN_MS = 45_000L
    private const val PROCESS_KILL_RECOVERY_WINDOW_MS = 180_000L

    @Volatile
    private var appContext: Context? = null

    // Initial fallback only if phone is completely offline on first launch
    private const val FALLBACK_URL = "https://uplcm.com/4/12189723"

    data class PlacementConfig(
        val enabled: Boolean = true,
        val url: String = "",
        val intervalMinutes: Int = 25
    )

    private val placementsMap = ConcurrentHashMap<String, PlacementConfig>().apply {
        put(PLACEMENT_DOWNLOAD_TURBO, PlacementConfig(enabled = true))
        put(PLACEMENT_PLAYER_START, PlacementConfig(enabled = true))
        put(PLACEMENT_PLAYER_INTERVAL, PlacementConfig(enabled = true, intervalMinutes = 25))
        put(PLACEMENT_DOWNLOAD_SINGLE, PlacementConfig(enabled = true))
        put(PLACEMENT_LIVETV, PlacementConfig(enabled = true))
        put(PLACEMENT_APP_LAUNCH, PlacementConfig(enabled = true))
    }

    @Volatile
    var hasShownLaunchAdInSession: Boolean = false

    var configVersion by mutableIntStateOf(0)
        private set

    var playerWebViewEnabled by mutableStateOf(true)
        private set

    var playerWebViewHideForVip by mutableStateOf(false)
        private set

    var playerWebViewRefreshSeconds by mutableIntStateOf(20)
        private set

    var playerWebViewUrls by mutableStateOf<List<String>>(emptyList())
        private set

    fun shouldShowPlayerWebView(): Boolean {
        if (!playerWebViewEnabled) return false
        if (playerWebViewUrls.isEmpty()) return false
        if (playerWebViewHideForVip && ReferralManager.isUserPremium()) return false
        return true
    }

    @Volatile
    var isSessionUnlocked: Boolean = false

    @Volatile
    var lastAdUnlockTimeMs: Long = 0L

    @Volatile
    var playbackIntervalMinutes: Int = 25
        private set

    @Volatile
    var adDurationSeconds: Int = 10
        private set

    @Volatile
    var durationClickedSeconds: Int = 10
        private set

    @Volatile
    var durationNoClickSeconds: Int = 30
        private set

    /**
     * True when the user already saw/clicked a sponsor ad within the last 45 seconds.
     * Persisted in SharedPreferences so low-RAM process kills while visiting Chrome
     * never trigger a duplicate ad immediately upon returning to the app.
     */
    fun isInRecentAdCooldown(): Boolean {
        val last = lastAdUnlockTimeMs
        if (last <= 0L) return false
        val elapsed = System.currentTimeMillis() - last
        return elapsed in 0L until RECENT_AD_COOLDOWN_MS
    }

    /**
     * Checks if ad is currently unlocked for playback intervals.
     */
    fun isAdUnlocked(): Boolean {
        return isPlaybackIntervalUnlocked()
    }

    fun isPlaybackIntervalUnlocked(): Boolean {
        if (!isEnabled || ReferralManager.isUserPremium()) return true
        if (isInRecentAdCooldown()) return true
        if (!isPlacementEnabled(PLACEMENT_PLAYER_INTERVAL)) return true
        if (!isSessionUnlocked) return false
        val elapsed = System.currentTimeMillis() - lastAdUnlockTimeMs
        val intervalMs = getPlaybackIntervalMinutes(PLACEMENT_PLAYER_INTERVAL) * 60 * 1000L
        return elapsed < intervalMs
    }

    fun isPlacementEnabled(placement: String): Boolean {
        if (!isEnabled || ReferralManager.isUserPremium()) return false
        if (isInRecentAdCooldown()) return false
        val cfg = placementsMap[placement]
        return cfg?.enabled ?: false
    }

    fun getPlacementUrl(placement: String): String {
        val customUrl = placementsMap[placement]?.url?.trim()
        if (!customUrl.isNullOrBlank() && (customUrl.startsWith("http://") || customUrl.startsWith("https://"))) {
            return customUrl
        }
        return sponsorUrl.ifBlank { FALLBACK_URL }
    }

    fun getPlaybackIntervalMinutes(placement: String = PLACEMENT_PLAYER_INTERVAL): Int {
        val cfg = placementsMap[placement]
        if (cfg != null && cfg.intervalMinutes in 1..180) {
            return cfg.intervalMinutes
        }
        return playbackIntervalMinutes.coerceIn(1, 180)
    }

    /**
     * Call when user finishes the sponsor visit. Persists timestamp so low-RAM app restarts
     * never re-show sponsor ads within the cooldown window.
     */
    fun recordAdUnlock(context: Context? = null) {
        val now = System.currentTimeMillis()
        lastAdUnlockTimeMs = now
        isSessionUnlocked = true
        hasShownLaunchAdInSession = true
        val ctx = (context ?: appContext)?.applicationContext ?: return
        try {
            ctx.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
                .edit()
                .putLong(KEY_LAST_AD_UNLOCK_MS, now)
                .remove(KEY_LAST_BROWSER_LAUNCH_MS)
                .remove(KEY_LAST_BROWSER_REQUIRED_SEC)
                .apply()
        } catch (_: Exception) {}
    }

    private fun markBrowserLaunchPersisted(context: Context, requiredSec: Int) {
        try {
            val now = System.currentTimeMillis()
            context.applicationContext
                .getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
                .edit()
                .putLong(KEY_LAST_BROWSER_LAUNCH_MS, now)
                .putInt(KEY_LAST_BROWSER_REQUIRED_SEC, requiredSec)
                .commit() // Synchronous flush before Chrome opens so low-RAM process kill never loses it
        } catch (_: Exception) {}
    }

    @Volatile
    var sponsorUrl: String = FALLBACK_URL
        private set

    @Volatile
    var isEnabled: Boolean = true
        private set

    @Volatile
    var phoneOpenInBrowser: Boolean = true
        private set

    @Volatile
    var phoneBrowserStaySeconds: Int = 10
        private set

    data class PendingBrowserGate(
        val placement: String,
        val isDownloadAd: Boolean,
        val eventTitle: String,
        val targetUrl: String,
        val requiredSeconds: Int,
        val leftAtMs: Long,
        val hasLeftApp: Boolean = false,
        val remainingSeconds: Int = 0,
        val needsReopenPrompt: Boolean = false
    )

    var pendingBrowserCheck by mutableStateOf<PendingBrowserGate?>(null)
        private set

    var browserGateCancelSeq by mutableIntStateOf(0)
        private set

    @Volatile
    private var pendingBrowserAction: (() -> Unit)? = null

    @Volatile
    var dialogTitle: String = "VIP Sponsor Center"
        private set

    @Volatile
    var dialogMessage: String = "Support NXLY Stream! Wait 10 seconds or click any ad to continue."
        private set

    @Volatile
    var buttonText: String = "🚀 Continue to Sponsor (10s)"
        private set

    @Volatile
    var cancelText: String = "✕ Watch Directly"
        private set

    private var syncJob: Job? = null

    /**
     * Starts lightweight background sync polling (every 2 minutes) using applicationContext to avoid Activity leaks.
     */
    fun startRealtimeSync(context: Context) {
        if (syncJob?.isActive == true) return
        val appCtx = context.applicationContext
        syncJob = CoroutineScope(Dispatchers.IO).launch {
            while (isActive) {
                delay(120_000L)
                try {
                    fetchRemoteConfig(appCtx)
                } catch (_: Exception) {}
            }
        }
    }

    /**
     * Initialize dynamic settings from local cache and fetch latest from Admin Panel.
     */
    fun init(context: Context) {
        appContext = context.applicationContext
        try {
            val prefs = context.applicationContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            val now = System.currentTimeMillis()

            // Restore persisted ad unlock timestamp (survives low-RAM process kills)
            val savedUnlockMs = prefs.getLong(KEY_LAST_AD_UNLOCK_MS, 0L)
            if (savedUnlockMs > 0L && savedUnlockMs <= now) {
                lastAdUnlockTimeMs = savedUnlockMs
                val intervalMs = prefs.getInt(KEY_PLAYBACK_INTERVAL_MINUTES, 25).coerceIn(1, 180) * 60_000L
                if ((now - savedUnlockMs) < intervalMs) {
                    isSessionUnlocked = true
                }
                if ((now - savedUnlockMs) < RECENT_AD_COOLDOWN_MS) {
                    hasShownLaunchAdInSession = true
                }
            }

            // Recover external browser visit if Android killed the app while user was in Chrome
            val savedBrowserLaunchMs = prefs.getLong(KEY_LAST_BROWSER_LAUNCH_MS, 0L)
            if (savedBrowserLaunchMs > 0L && savedBrowserLaunchMs <= now) {
                val elapsedSinceLaunch = now - savedBrowserLaunchMs
                val reqSec = prefs.getInt(KEY_LAST_BROWSER_REQUIRED_SEC, 10).coerceIn(0, 120)
                if (elapsedSinceLaunch in (reqSec * 1000L)..PROCESS_KILL_RECOVERY_WINDOW_MS) {
                    // User stayed long enough in Chrome and returned after process restart -> treat as unlocked + start 45s cooldown!
                    lastAdUnlockTimeMs = now
                    isSessionUnlocked = true
                    hasShownLaunchAdInSession = true
                    prefs.edit()
                        .putLong(KEY_LAST_AD_UNLOCK_MS, now)
                        .remove(KEY_LAST_BROWSER_LAUNCH_MS)
                        .remove(KEY_LAST_BROWSER_REQUIRED_SEC)
                        .apply()
                } else if (elapsedSinceLaunch > PROCESS_KILL_RECOVERY_WINDOW_MS) {
                    prefs.edit()
                        .remove(KEY_LAST_BROWSER_LAUNCH_MS)
                        .remove(KEY_LAST_BROWSER_REQUIRED_SEC)
                        .apply()
                }
            }

            val savedUrl = prefs.getString(KEY_ADMIN_SPONSOR_URL, null)
            if (!savedUrl.isNullOrBlank()) {
                sponsorUrl = savedUrl
            }
            isEnabled = prefs.getBoolean(KEY_IS_ENABLED, true)
            phoneOpenInBrowser = prefs.getBoolean(KEY_PHONE_OPEN_IN_BROWSER, true)
            phoneBrowserStaySeconds = prefs.getInt(KEY_PHONE_BROWSER_STAY_SECONDS, 10).coerceIn(0, 120)
            durationClickedSeconds = prefs.getInt(KEY_DURATION_CLICKED, prefs.getInt(KEY_AD_DURATION, 10))
            durationNoClickSeconds = prefs.getInt(KEY_DURATION_NO_CLICK, 30)
            adDurationSeconds = durationClickedSeconds
            playbackIntervalMinutes = prefs.getInt(KEY_PLAYBACK_INTERVAL_MINUTES, 25).coerceIn(1, 180)

            val savedPlacementsJson = prefs.getString(KEY_PLACEMENTS_JSON, null)
            if (!savedPlacementsJson.isNullOrBlank()) {
                try {
                    val rootObj = JSONObject(savedPlacementsJson)
                    val keys = rootObj.keys()
                    while (keys.hasNext()) {
                        val key = keys.next()
                        val obj = rootObj.optJSONObject(key)
                        if (obj != null) {
                            val enabled = obj.optBoolean("enabled", true)
                            val url = obj.optString("url", "")
                            val interval = obj.optInt("interval_minutes", 25)
                            placementsMap[key] = PlacementConfig(enabled, url, interval)
                        }
                    }
                } catch (_: Exception) {}
            }

            prefs.getString(KEY_DIALOG_TITLE, null)?.let { if (it.isNotBlank()) dialogTitle = it }
            prefs.getString(KEY_DIALOG_MESSAGE, null)?.let { if (it.isNotBlank()) dialogMessage = it }
            prefs.getString(KEY_BUTTON_TEXT, null)?.let { if (it.isNotBlank()) buttonText = it }
                ?: run { buttonText = "🚀 Continue to Sponsor (${durationClickedSeconds}s)" }
            prefs.getString(KEY_CANCEL_TEXT, null)?.let { if (it.isNotBlank()) cancelText = it }

            playerWebViewEnabled = prefs.getBoolean(KEY_PLAYER_WEBVIEW_ENABLED, true)
            playerWebViewHideForVip = prefs.getBoolean(KEY_PLAYER_WEBVIEW_HIDE_VIP, false)
            playerWebViewRefreshSeconds = prefs.getInt(KEY_PLAYER_WEBVIEW_REFRESH, 20).coerceIn(5, 300)
            val savedPwUrls = prefs.getString(KEY_PLAYER_WEBVIEW_URLS, null)
            if (!savedPwUrls.isNullOrBlank()) {
                try {
                    val arr = org.json.JSONArray(savedPwUrls)
                    val list = mutableListOf<String>()
                    for (i in 0 until arr.length()) {
                        val u = arr.optString(i, "").trim()
                        if (u.startsWith("http://") || u.startsWith("https://")) {
                            list.add(u)
                        }
                    }
                    playerWebViewUrls = list
                } catch (_: Exception) {}
            }
        } catch (_: Exception) {}

        // Fetch latest dynamic configuration from Admin Panel API immediately
        fetchRemoteConfig(context)
    }

    /**
     * Synchronize latest sponsor ad configuration dynamically from Admin Panel / Backend.
     */
    fun fetchRemoteConfig(context: Context? = null) {
        CoroutineScope(Dispatchers.IO).launch {
            try {
                val res = RetrofitClient.apiService.getAdConfig()
                if (res.isSuccessful) {
                    val body = res.body()
                    val remoteUrl = body?.get("sponsor_url")?.toString()?.trim()
                    if (!remoteUrl.isNullOrBlank() && remoteUrl.startsWith("http")) {
                        if (remoteUrl != sponsorUrl) {
                            sponsorUrl = remoteUrl
                            isSessionUnlocked = false
                        }
                    }
                    val remoteEnabled = body?.get("enabled")
                    if (remoteEnabled != null) {
                        val parsedEnabled = when (remoteEnabled) {
                            is Boolean -> remoteEnabled
                            is Number -> remoteEnabled.toInt() == 1
                            is String -> remoteEnabled.equals("true", ignoreCase = true) || remoteEnabled == "1"
                            else -> true
                        }
                        if (parsedEnabled != isEnabled) {
                            isEnabled = parsedEnabled
                            if (parsedEnabled) {
                                isSessionUnlocked = false
                            }
                        }
                    }
                    val remotePhoneBrowser = body?.get("phone_open_in_browser")
                    if (remotePhoneBrowser != null) {
                        phoneOpenInBrowser = when (remotePhoneBrowser) {
                            is Boolean -> remotePhoneBrowser
                            is Number -> remotePhoneBrowser.toInt() == 1
                            is String -> remotePhoneBrowser.equals("true", ignoreCase = true) || remotePhoneBrowser == "1"
                            else -> true
                        }
                    }
                    val remotePhoneStay = body?.get("phone_browser_stay_seconds")
                    if (remotePhoneStay != null) {
                        val parsedStay = when (remotePhoneStay) {
                            is Number -> remotePhoneStay.toInt()
                            is String -> remotePhoneStay.toDoubleOrNull()?.toInt() ?: 10
                            else -> 10
                        }
                        phoneBrowserStaySeconds = parsedStay.coerceIn(0, 120)
                    }
                    val remoteDuration = body?.get("duration_clicked") ?: body?.get("duration")
                    if (remoteDuration != null) {
                        val parsedDuration = when (remoteDuration) {
                            is Number -> remoteDuration.toInt()
                            is String -> remoteDuration.toDoubleOrNull()?.toInt() ?: 10
                            else -> 10
                        }
                        if (parsedDuration in 3..300) {
                            durationClickedSeconds = parsedDuration
                            adDurationSeconds = parsedDuration
                        }
                    }

                    val remoteNoClick = body?.get("duration_no_click")
                    if (remoteNoClick != null) {
                        val parsedNoClick = when (remoteNoClick) {
                            is Number -> remoteNoClick.toInt()
                            is String -> remoteNoClick.toDoubleOrNull()?.toInt() ?: 30
                            else -> 30
                        }
                        if (parsedNoClick in 5..300) {
                            durationNoClickSeconds = parsedNoClick
                        }
                    }

                    val remotePlaybackInterval = body?.get("playback_interval_minutes")
                    if (remotePlaybackInterval != null) {
                        val parsedInterval = when (remotePlaybackInterval) {
                            is Number -> remotePlaybackInterval.toInt()
                            is String -> remotePlaybackInterval.toDoubleOrNull()?.toInt() ?: 25
                            else -> 25
                        }
                        if (parsedInterval in 1..180) {
                            playbackIntervalMinutes = parsedInterval
                        }
                    }

                    var placementsJsonStr: String? = null
                    val remotePlacements = body?.get("placements")
                    if (remotePlacements is Map<*, *>) {
                        val jsonPlacements = JSONObject()
                        for ((k, v) in remotePlacements) {
                            val key = k?.toString() ?: continue
                            if (v is Map<*, *>) {
                                val enabled = when (val en = v["enabled"]) {
                                    is Boolean -> en
                                    is Number -> en.toInt() == 1
                                    is String -> en.equals("true", ignoreCase = true) || en == "1"
                                    else -> true
                                }
                                val url = v["url"]?.toString()?.trim() ?: ""
                                val interval = when (val iv = v["interval_minutes"]) {
                                    is Number -> iv.toInt()
                                    is String -> iv.toDoubleOrNull()?.toInt() ?: 25
                                    else -> 25
                                }
                                placementsMap[key] = PlacementConfig(enabled, url, interval)
                                val obj = JSONObject()
                                obj.put("enabled", enabled)
                                obj.put("url", url)
                                obj.put("interval_minutes", interval)
                                jsonPlacements.put(key, obj)
                            }
                        }
                        placementsJsonStr = jsonPlacements.toString()
                    }

                    val rTitle = body?.get("dialog_title")?.toString()?.trim()
                    if (!rTitle.isNullOrBlank()) dialogTitle = rTitle

                    val rMsg = body?.get("dialog_message")?.toString()?.trim()
                    if (!rMsg.isNullOrBlank()) dialogMessage = rMsg

                    val rBtn = body?.get("button_text")?.toString()?.trim()
                    if (!rBtn.isNullOrBlank()) {
                        buttonText = rBtn
                    } else {
                        buttonText = "🚀 Continue to Sponsor (${durationClickedSeconds}s)"
                    }

                    val rCancel = body?.get("cancel_text")?.toString()?.trim()
                    if (!rCancel.isNullOrBlank()) cancelText = rCancel

                    var pwUrlsJsonStr: String? = null
                    val remotePw = body?.get("player_webview")
                    if (remotePw is Map<*, *>) {
                        val pwEn = when (val en = remotePw["enabled"]) {
                            is Boolean -> en
                            is Number -> en.toInt() == 1
                            is String -> en.equals("true", ignoreCase = true) || en == "1"
                            else -> true
                        }
                        val pwHideVip = when (val hv = remotePw["hide_for_vip"]) {
                            is Boolean -> hv
                            is Number -> hv.toInt() == 1
                            is String -> hv.equals("true", ignoreCase = true) || hv == "1"
                            else -> false
                        }
                        val pwRefresh = when (val rs = remotePw["refresh_seconds"]) {
                            is Number -> rs.toInt().coerceIn(5, 300)
                            is String -> (rs.toDoubleOrNull()?.toInt() ?: 20).coerceIn(5, 300)
                            else -> 20
                        }
                        val parsedUrls = mutableListOf<String>()
                        val rawUrls = remotePw["urls"]
                        if (rawUrls is List<*>) {
                            val jArr = org.json.JSONArray()
                            for (uObj in rawUrls) {
                                val u = uObj?.toString()?.trim() ?: ""
                                if (u.startsWith("http://") || u.startsWith("https://")) {
                                    if (!parsedUrls.contains(u)) {
                                        parsedUrls.add(u)
                                        jArr.put(u)
                                    }
                                }
                            }
                            pwUrlsJsonStr = jArr.toString()
                        }
                        CoroutineScope(Dispatchers.Main).launch {
                            playerWebViewEnabled = pwEn
                            playerWebViewHideForVip = pwHideVip
                            playerWebViewRefreshSeconds = pwRefresh
                            if (pwUrlsJsonStr != null) {
                                playerWebViewUrls = parsedUrls
                            }
                            configVersion++
                        }
                    } else {
                        // Trigger Compose UI update in real time
                        CoroutineScope(Dispatchers.Main).launch {
                            configVersion++
                        }
                    }

                    // Save to SharedPreferences
                    context?.let { ctx ->
                        try {
                            val prefs = ctx.applicationContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
                            val editor = prefs.edit()
                                .putString(KEY_ADMIN_SPONSOR_URL, sponsorUrl)
                                .putBoolean(KEY_IS_ENABLED, isEnabled)
                                .putBoolean(KEY_PHONE_OPEN_IN_BROWSER, phoneOpenInBrowser)
                                .putInt(KEY_PHONE_BROWSER_STAY_SECONDS, phoneBrowserStaySeconds)
                                .putInt(KEY_AD_DURATION, durationClickedSeconds)
                                .putInt(KEY_DURATION_CLICKED, durationClickedSeconds)
                                .putInt(KEY_DURATION_NO_CLICK, durationNoClickSeconds)
                                .putInt(KEY_PLAYBACK_INTERVAL_MINUTES, playbackIntervalMinutes)
                                .putString(KEY_DIALOG_TITLE, dialogTitle)
                                .putString(KEY_DIALOG_MESSAGE, dialogMessage)
                                .putString(KEY_BUTTON_TEXT, buttonText)
                                .putString(KEY_CANCEL_TEXT, cancelText)
                            if (placementsJsonStr != null) {
                                editor.putString(KEY_PLACEMENTS_JSON, placementsJsonStr)
                            }
                            if (remotePw is Map<*, *>) {
                                val pwEn = when (val en = remotePw["enabled"]) {
                                    is Boolean -> en
                                    is Number -> en.toInt() == 1
                                    is String -> en.equals("true", ignoreCase = true) || en == "1"
                                    else -> true
                                }
                                val pwHideVip = when (val hv = remotePw["hide_for_vip"]) {
                                    is Boolean -> hv
                                    is Number -> hv.toInt() == 1
                                    is String -> hv.equals("true", ignoreCase = true) || hv == "1"
                                    else -> false
                                }
                                val pwRefresh = when (val rs = remotePw["refresh_seconds"]) {
                                    is Number -> rs.toInt().coerceIn(5, 300)
                                    is String -> (rs.toDoubleOrNull()?.toInt() ?: 20).coerceIn(5, 300)
                                    else -> 20
                                }
                                editor.putBoolean(KEY_PLAYER_WEBVIEW_ENABLED, pwEn)
                                editor.putBoolean(KEY_PLAYER_WEBVIEW_HIDE_VIP, pwHideVip)
                                editor.putInt(KEY_PLAYER_WEBVIEW_REFRESH, pwRefresh)
                                if (pwUrlsJsonStr != null) {
                                    editor.putString(KEY_PLAYER_WEBVIEW_URLS, pwUrlsJsonStr)
                                }
                            }
                            editor.apply()
                        } catch (_: Exception) {}
                    }
                }
            } catch (_: Exception) {}
        }
    }

    /**
     * Record an ad event (click, impression, cancel) to the backend for Admin Panel reporting.
     */
    fun recordSponsorEvent(context: Context, eventType: String, videoTitle: String = "") {
        CoroutineScope(Dispatchers.IO).launch {
            try {
                val payload = mapOf(
                    "event" to eventType, // "click", "impression", "cancel"
                    "device_id" to AppAnalyticsManager.getDeviceId(context),
                    "device_model" to AppAnalyticsManager.getDeviceModel(),
                    "video_title" to videoTitle,
                    "app_version" to AppAnalyticsManager.getAppVersion()
                )
                RetrofitClient.apiService.recordAdEvent(payload)
            } catch (_: Exception) {}
        }
    }

    /**
     * Launch sponsor link according to device type & Admin Panel toggle:
     * - Android TV: ALWAYS opens in SponsorWebViewActivity (unchanged)
     * - Android Phone: opens in default browser when phoneOpenInBrowser is ON, else SponsorWebViewActivity
     */
    fun launchSponsor(
        context: Context,
        placement: String,
        isDownloadAd: Boolean = false,
        eventTitle: String = "",
        onUnlockedDirectly: () -> Unit,
        launchWebView: (Intent) -> Unit
    ) {
        val targetUrl = getPlacementUrl(placement)
        if (!DeviceUtils.isTvDevice(context) && phoneOpenInBrowser) {
            recordSponsorEvent(context, "click", eventTitle.ifBlank { placement })
            val requiredSec = phoneBrowserStaySeconds.coerceIn(0, 120)
            if (requiredSec <= 0) {
                recordAdUnlock(context)
                if (openUrlInBrowser(context, targetUrl)) {
                    onUnlockedDirectly()
                    return
                }
            } else {
                markBrowserLaunchPersisted(context, requiredSec)
                pendingBrowserAction = onUnlockedDirectly
                pendingBrowserCheck = PendingBrowserGate(
                    placement = placement,
                    isDownloadAd = isDownloadAd,
                    eventTitle = eventTitle.ifBlank { placement },
                    targetUrl = targetUrl,
                    requiredSeconds = requiredSec,
                    leftAtMs = System.currentTimeMillis(),
                    hasLeftApp = false,
                    needsReopenPrompt = false
                )
                if (openUrlInBrowser(context, targetUrl)) {
                    return
                } else {
                    // Fallback to in-app WebView if no external browser is available
                    pendingBrowserCheck = null
                    pendingBrowserAction = null
                }
            }
        }
        val intent = Intent(context, com.streamhit.app.ui.sponsor.SponsorWebViewActivity::class.java).apply {
            putExtra("EXTRA_TARGET_URL", targetUrl)
            if (isDownloadAd) {
                putExtra("EXTRA_IS_DOWNLOAD_AD", true)
            }
        }
        launchWebView(intent)
    }

    fun onHostPaused() {
        val gate = pendingBrowserCheck ?: return
        if (!gate.needsReopenPrompt && !gate.hasLeftApp) {
            pendingBrowserCheck = gate.copy(hasLeftApp = true, leftAtMs = System.currentTimeMillis())
        }
    }

    fun onHostResumed(context: Context) {
        val gate = pendingBrowserCheck ?: return
        if (gate.needsReopenPrompt || !gate.hasLeftApp) return

        val elapsedSec = ((System.currentTimeMillis() - gate.leftAtMs) / 1000L).toInt().coerceAtLeast(0)
        if (elapsedSec >= gate.requiredSeconds) {
            val action = pendingBrowserAction
            pendingBrowserAction = null
            pendingBrowserCheck = null
            recordAdUnlock(context)
            android.widget.Toast.makeText(
                context,
                "✅ Verified! Unlocking now...",
                android.widget.Toast.LENGTH_SHORT
            ).show()
            action?.invoke()
        } else {
            val remaining = (gate.requiredSeconds - elapsedSec).coerceAtLeast(1)
            pendingBrowserCheck = gate.copy(
                hasLeftApp = false,
                remainingSeconds = remaining,
                needsReopenPrompt = true
            )
        }
    }

    fun reopenPendingBrowser(context: Context) {
        val gate = pendingBrowserCheck ?: return
        val nextRequired = if (gate.remainingSeconds > 0) gate.remainingSeconds else gate.requiredSeconds
        markBrowserLaunchPersisted(context, nextRequired)
        pendingBrowserCheck = gate.copy(
            requiredSeconds = nextRequired,
            leftAtMs = System.currentTimeMillis(),
            hasLeftApp = false,
            remainingSeconds = 0,
            needsReopenPrompt = false
        )
        if (!openUrlInBrowser(context, gate.targetUrl)) {
            val action = pendingBrowserAction
            pendingBrowserAction = null
            pendingBrowserCheck = null
            if (!gate.isDownloadAd) recordAdUnlock()
            action?.invoke()
        }
    }

    fun cancelPendingBrowser() {
        pendingBrowserAction = null
        pendingBrowserCheck = null
        browserGateCancelSeq++
        appContext?.let { ctx ->
            try {
                ctx.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
                    .edit()
                    .remove(KEY_LAST_BROWSER_LAUNCH_MS)
                    .remove(KEY_LAST_BROWSER_REQUIRED_SEC)
                    .apply()
            } catch (_: Exception) {}
        }
    }

    /**
     * Open a specific URL in user's default browser.
     */
    fun openUrlInBrowser(context: Context, rawUrl: String): Boolean {
        return try {
            var url = rawUrl.trim().ifBlank { sponsorUrl.trim().ifBlank { FALLBACK_URL } }
            if (!url.startsWith("http://") && !url.startsWith("https://")) {
                url = "https://$url"
            }
            val intent = Intent(Intent.ACTION_VIEW, Uri.parse(url)).apply {
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }
            context.startActivity(intent)
            true
        } catch (e: Exception) {
            e.printStackTrace()
            false
        }
    }

    /**
     * Open the sponsor URL in user's browser.
     */
    fun openSponsorLink(context: Context): Boolean {
        return openUrlInBrowser(context, sponsorUrl)
    }
}
