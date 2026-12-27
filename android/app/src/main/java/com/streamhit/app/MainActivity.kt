package com.streamhit.app

import android.content.Intent
import android.os.Bundle
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.compose.ui.platform.LocalContext
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.FileDownload
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Movie
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material.icons.filled.Download
import androidx.compose.material.icons.filled.SystemUpdate
import androidx.compose.material.icons.filled.Person
import com.streamhit.app.ui.account.AccountScreen
import androidx.compose.material3.*
import androidx.compose.animation.*
import androidx.compose.animation.core.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.zIndex
import androidx.compose.material.icons.filled.Tv
import com.streamhit.app.ui.sponsor.SponsorWebViewActivity
import com.streamhit.app.data.model.AppVersionInfo
import com.streamhit.app.data.repository.MovieRepository
import com.streamhit.app.ui.details.DetailsScreen
import com.streamhit.app.ui.downloads.DownloadsScreen
import com.streamhit.app.ui.explore.ExploreScreen
import com.streamhit.app.ui.home.HomeScreen
import com.streamhit.app.ui.livetv.LiveTvScreen
import com.streamhit.app.ui.liveevents.LiveEventsScreen
import com.streamhit.app.ui.player.PlayerActivity
import com.streamhit.app.ui.search.SearchScreen
import androidx.compose.material.icons.filled.SportsCricket
import android.net.Uri
import android.os.Build
import android.content.pm.PackageManager
import androidx.core.content.ContextCompat
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import com.streamhit.app.service.AppFirebaseMessagingService
import com.streamhit.app.ui.components.AppShareDialog
import com.streamhit.app.ui.components.SponsorSupportDialog
import com.streamhit.app.ui.components.BrowserStayVerifyDialog
import com.streamhit.app.ui.components.AppNoticeDialog
import com.streamhit.app.ui.components.ReferralFirstLaunchDialog
import com.streamhit.app.util.SponsorAdManager
import com.streamhit.app.util.AppNoticePopupManager
import com.streamhit.app.util.ReferralManager
import com.streamhit.app.ui.splash.SplashScreen
import com.streamhit.app.util.DeviceUtils
import com.streamhit.app.ui.tv.TvPortalScreen
import com.streamhit.app.ui.theme.*
import com.streamhit.app.update.AppUpdateManager
import com.streamhit.app.data.analytics.AppAnalyticsManager
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {

    private val repository = MovieRepository()
    private val pendingDeepLink = mutableStateOf<Pair<String, String>?>(null)
    private val pendingShareDialog = mutableStateOf(false)

    override fun dispatchKeyEvent(event: android.view.KeyEvent): Boolean {
        return try {
            super.dispatchKeyEvent(event)
        } catch (e: IllegalStateException) {
            // Prevent Jetpack Compose TwoDimensionalFocusSearch detached LayoutCoordinate crash on Android TV D-Pad
            true
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        // Register device & start telemetry heartbeat safely
        try { AppAnalyticsManager.getDeviceId(this) } catch (_: Throwable) {}
        try { AppAnalyticsManager.startHeartbeat(this, lifecycleScope) } catch (_: Throwable) {}
        try { ReferralManager.init(this) } catch (_: Throwable) {}
        try { SponsorAdManager.init(this) } catch (_: Throwable) {}
        try { SponsorAdManager.startRealtimeSync(this) } catch (_: Throwable) {}
        try { AppNoticePopupManager.init(this) } catch (_: Throwable) {}
        try { AppNoticePopupManager.startRealtimeSync(this) } catch (_: Throwable) {}

        // Handle incoming deep link or notification intent
        try { handleIncomingIntent(intent) } catch (_: Throwable) {}

        // Fetch FCM Token & register with backend
        try {
            com.google.firebase.messaging.FirebaseMessaging.getInstance().token
                .addOnCompleteListener { task ->
                    if (task.isSuccessful) {
                        val token = task.result
                        if (!token.isNullOrBlank()) {
                            AppFirebaseMessagingService.registerTokenWithServer(this, token)
                        }
                    }
                    AppFirebaseMessagingService.sendInstallPingAsync(this, "app_launch")
                }
        } catch (_: Exception) {}

        setContent {
            StreamfitTheme {
                // On Android TV, TvPortalScreen already renders the fast TV boot splash; skip double mobile splash!
                var showSplash by remember { mutableStateOf(!DeviceUtils.isTvDevice(this@MainActivity)) }

                if (showSplash) {
                    SplashScreen(
                        onSplashFinished = {
                            showSplash = false
                        }
                    )
                } else {
                    MainAppScreen(
                        repository = repository,
                        pendingDeepLink = pendingDeepLink.value,
                        onClearDeepLink = { pendingDeepLink.value = null },
                        pendingShareDialog = pendingShareDialog.value,
                        onClearShareDialog = { pendingShareDialog.value = false },
                        onPlayVideo = { url, title, subjectId, detailPath, coverUrl, seasonNum, episodeNum, startPositionMs, dubLanguage, dubSubjectId, dubDetailPath, dubName ->
                            val intent = Intent(this, PlayerActivity::class.java).apply {
                                putExtra("EXTRA_STREAM_URL", url)
                                putExtra("EXTRA_VIDEO_TITLE", title)
                                putExtra("EXTRA_SUBJECT_ID", subjectId)
                                putExtra("EXTRA_DETAIL_PATH", detailPath)
                                putExtra("EXTRA_COVER_URL", coverUrl)
                                putExtra("EXTRA_SEASON_NUM", seasonNum)
                                putExtra("EXTRA_EPISODE_NUM", episodeNum)
                                putExtra("EXTRA_START_POSITION_MS", startPositionMs)
                                if (!dubLanguage.isNullOrBlank()) putExtra("EXTRA_DUB_LANGUAGE", dubLanguage)
                                if (!dubSubjectId.isNullOrBlank()) putExtra("EXTRA_DUB_SUBJECT_ID", dubSubjectId)
                                if (!dubDetailPath.isNullOrBlank()) putExtra("EXTRA_DUB_DETAIL_PATH", dubDetailPath)
                                if (!dubName.isNullOrBlank()) putExtra("EXTRA_DUB_NAME", dubName)
                            }
                            startActivity(intent)
                        }
                    )
                }
            }
        }
    }

    override fun onPause() {
        super.onPause()
        SponsorAdManager.onHostPaused()
    }

    override fun onResume() {
        super.onResume()
        // Verify external browser sponsor stay time before unlocking
        SponsorAdManager.onHostResumed(this)
        // Synchronize latest dynamic sponsor settings and in-app popup from admin panel
        SponsorAdManager.fetchRemoteConfig(this)
        AppNoticePopupManager.fetchRemoteConfig(this)
        ReferralManager.syncWithServer(this)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handleIncomingIntent(intent)
    }

    private fun handleIncomingIntent(intent: Intent?) {
        if (intent == null) return

        val extraAction = intent.getStringExtra("EXTRA_ACTION") ?: intent.getStringExtra("action") ?: ""
        val extraPath = intent.getStringExtra(AppFirebaseMessagingService.EXTRA_DETAIL_PATH) ?: ""
        val extraId = intent.getStringExtra(AppFirebaseMessagingService.EXTRA_SUBJECT_ID) ?: ""
        val extraUrl = intent.getStringExtra(AppFirebaseMessagingService.EXTRA_TARGET_URL) ?: ""

        // 1. Check for Share action / deep link from notification
        if (extraAction.equals("share", ignoreCase = true) || extraAction.equals("invite", ignoreCase = true) ||
            extraPath.equals("share", ignoreCase = true) || extraPath.equals("invite", ignoreCase = true) ||
            extraId.equals("share", ignoreCase = true) || extraUrl.contains("share", ignoreCase = true) ||
            extraUrl.contains("invite", ignoreCase = true)) {
            pendingShareDialog.value = true
            return
        }

        // 2. From FCM Notification PendingIntent
        if (!extraPath.isNullOrBlank()) {
            pendingDeepLink.value = Pair(extraPath, extraId)
            return
        }

        // 3. From URI Deep Link: supports movies, series, tv, share, or detail
        val data: Uri? = intent.data
        if (data != null) {
            val scheme = data.scheme ?: ""
            val host = data.host ?: ""
            val path = data.path ?: ""

            // Share URI deep link: nxly://share or https://nxly.online/share or https://streamhit.lc-synergy.ltd/share
            if ((scheme == "nxly" && (host == "share" || path.contains("share") || path.contains("invite"))) ||
                ((host == "nxly.online" || host == "streamhit.lc-synergy.ltd") && (path == "/share" || path == "/invite"))) {
                pendingShareDialog.value = true
                return
            }

            val regex = Regex("^/(?:movie|series|tv|detail)/(.*)$")
            val match = regex.find(path)
            if (match != null) {
                val detailPath = match.groupValues[1]
                val subjectId = data.getQueryParameter("id") ?: data.getQueryParameter("subject_id") ?: ""
                if (detailPath.isNotBlank()) {
                    pendingDeepLink.value = Pair(detailPath, subjectId)
                    return
                }
            }

            // Custom scheme: nxly://movie/{path} or nxly://series/{path} or nxly://open?detail_path=...
            if (scheme == "nxly") {
                val subPath = path.removePrefix("/")
                val qPath = data.getQueryParameter("detail_path") ?: data.getQueryParameter("path")
                val target = if (!qPath.isNullOrBlank()) qPath else subPath
                val targetId = data.getQueryParameter("subject_id") ?: data.getQueryParameter("id") ?: ""
                if (target.isNotBlank()) {
                    pendingDeepLink.value = Pair(target, targetId)
                }
            }
        }
    }
}

sealed class Screen(val title: String, val icon: ImageVector) {
    object Home : Screen("Home", Icons.Default.Home)
    object LiveEvents : Screen("Live Events", Icons.Default.SportsCricket)
    object LiveTv : Screen("Live TV", Icons.Default.Tv)
    object Downloads : Screen("Downloads", Icons.Default.FileDownload)
    object Account : Screen("Account", Icons.Default.Person)
    object Search : Screen("Search", Icons.Default.Search)
}

data class PendingPlayRequest(
    val url: String,
    val title: String,
    val subjectId: String,
    val detailPath: String,
    val coverUrl: String,
    val seasonNum: Int,
    val episodeNum: Int,
    val startPositionMs: Long,
    val dubLanguage: String?,
    val dubSubjectId: String?,
    val dubDetailPath: String?,
    val dubName: String?,
    val placement: String = SponsorAdManager.PLACEMENT_PLAYER_START
)

@Composable
fun MainAppScreen(
    repository: MovieRepository,
    pendingDeepLink: Pair<String, String>? = null,
    onClearDeepLink: () -> Unit = {},
    pendingShareDialog: Boolean = false,
    onClearShareDialog: () -> Unit = {},
    onPlayVideo: (streamUrl: String, title: String, subjectId: String, detailPath: String, coverUrl: String, seasonNum: Int, episodeNum: Int, startPositionMs: Long, dubLanguage: String?, dubSubjectId: String?, dubDetailPath: String?, dubName: String?) -> Unit
) {
    val context = LocalContext.current
    val activity = context as? ComponentActivity
    var lastBackPressedTime by remember { mutableLongStateOf(0L) }
    var showAppShareModal by remember { mutableStateOf(false) }

    var showNoticePopup by remember { mutableStateOf(false) }
    var showAppLaunchSponsorDialog by remember { mutableStateOf(false) }
    var showReferralPrompt by remember { mutableStateOf(!ReferralManager.hasClaimed && !ReferralManager.hasPromptedFirstLaunch) }

    val adConfigVersion = SponsorAdManager.configVersion
    val popupConfigVersion = AppNoticePopupManager.popupVersion

    LaunchedEffect(adConfigVersion, popupConfigVersion) {
        if (!AppNoticePopupManager.hasShownInCurrentSession && AppNoticePopupManager.isEnabled) {
            AppNoticePopupManager.hasShownInCurrentSession = true
            showNoticePopup = true
        } else if (!SponsorAdManager.hasShownLaunchAdInSession && SponsorAdManager.isPlacementEnabled(SponsorAdManager.PLACEMENT_APP_LAUNCH)) {
            SponsorAdManager.hasShownLaunchAdInSession = true
            showAppLaunchSponsorDialog = true
        }
    }

    var pendingPlayRequest by remember { mutableStateOf<PendingPlayRequest?>(null) }

    val appLaunchSponsorLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.StartActivityForResult()
    ) { _ ->
        showAppLaunchSponsorDialog = false
    }

    val sponsorActivityLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.StartActivityForResult()
    ) { result ->
        if (result.resultCode == android.app.Activity.RESULT_OK) {
            // Successfully completed sponsor visit!
            pendingPlayRequest?.let { toPlay ->
                pendingPlayRequest = null
                onPlayVideo(
                    toPlay.url, toPlay.title, toPlay.subjectId, toPlay.detailPath,
                    toPlay.coverUrl, toPlay.seasonNum, toPlay.episodeNum, toPlay.startPositionMs,
                    toPlay.dubLanguage, toPlay.dubSubjectId, toPlay.dubDetailPath, toPlay.dubName
                )
            }
        } else {
            // User backed out
            pendingPlayRequest = null
        }
    }

    val triggerPlayWithSponsorCheck: (String, String, String, String, String, Int, Int, Long, String?, String?, String?, String?) -> Unit = { url, title, subjectId, detailPath, coverUrl, seasonNum, episodeNum, startPositionMs, dubLanguage, dubSubjectId, dubDetailPath, dubName ->
        if (!SponsorAdManager.isPlacementEnabled(SponsorAdManager.PLACEMENT_PLAYER_START)) {
            // If sponsor ad disabled in admin: play directly!
            onPlayVideo(url, title, subjectId, detailPath, coverUrl, seasonNum, episodeNum, startPositionMs, dubLanguage, dubSubjectId, dubDetailPath, dubName)
        } else {
            // Ad enabled in admin: prompt user to complete sponsor visit to unlock
            pendingPlayRequest = PendingPlayRequest(
                url = url,
                title = title,
                subjectId = subjectId,
                detailPath = detailPath,
                coverUrl = coverUrl,
                seasonNum = seasonNum,
                episodeNum = episodeNum,
                startPositionMs = startPositionMs,
                dubLanguage = dubLanguage,
                dubSubjectId = dubSubjectId,
                dubDetailPath = dubDetailPath,
                dubName = dubName,
                placement = SponsorAdManager.PLACEMENT_PLAYER_START
            )
        }
    }

    LaunchedEffect(pendingShareDialog) {
        if (pendingShareDialog) {
            showAppShareModal = true
            onClearShareDialog()
        }
    }

    // Request Notification Permission for Android 13+ (TIRAMISU) — staggered before in-app dialogs
    var notificationPermResolved by remember {
        mutableStateOf(
            Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU ||
                ContextCompat.checkSelfPermission(
                    context,
                    android.Manifest.permission.POST_NOTIFICATIONS
                ) == PackageManager.PERMISSION_GRANTED
        )
    }

    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
        val permissionLauncher = rememberLauncherForActivityResult(
            contract = ActivityResultContracts.RequestPermission()
        ) {
            notificationPermResolved = true
        }

        LaunchedEffect(Unit) {
            if (!notificationPermResolved) {
                kotlinx.coroutines.delay(350L)
                try {
                    permissionLauncher.launch(android.Manifest.permission.POST_NOTIFICATIONS)
                } catch (_: Throwable) {
                    notificationPermResolved = true
                }
            }
        }
    }

    var currentTab by remember { mutableStateOf<Screen>(Screen.Home) }
    val tabBackStack = remember { mutableStateListOf<Screen>() }

    // Navigation state to DetailsScreen & stack for nested details
    var activeDetailPath by remember { mutableStateOf<String?>(null) }
    var activeSubjectId by remember { mutableStateOf<String?>(null) }
    val detailBackStack = remember { mutableStateListOf<Pair<String, String>>() }

    // Handle incoming deep link navigation (movie & series)
    LaunchedEffect(pendingDeepLink) {
        if (pendingDeepLink != null) {
            if (activeDetailPath != null) {
                detailBackStack.add(Pair(activeDetailPath!!, activeSubjectId ?: ""))
            }
            activeDetailPath = pendingDeepLink.first
            activeSubjectId = pendingDeepLink.second
            onClearDeepLink()
        }
    }

    fun navigateToDetails(path: String, id: String) {
        if (activeDetailPath != null) {
            detailBackStack.add(Pair(activeDetailPath!!, activeSubjectId ?: ""))
        }
        activeDetailPath = path
        activeSubjectId = id
    }

    fun popDetails() {
        if (detailBackStack.isNotEmpty()) {
            val prev = detailBackStack.removeAt(detailBackStack.size - 1)
            activeDetailPath = prev.first
            activeSubjectId = prev.second
        } else {
            activeDetailPath = null
            activeSubjectId = null
        }
    }

    fun switchTab(newTab: Screen) {
        if (currentTab != newTab) {
            tabBackStack.remove(newTab)
            tabBackStack.add(currentTab)
            currentTab = newTab
        }
    }

    // In-app Version Control State
    var updateInfo by remember { mutableStateOf<AppVersionInfo?>(null) }
    var showUpdateDialog by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()

    val isTvDevice = remember { DeviceUtils.isTvDevice(context) }
    var showTvPortal by remember { mutableStateOf(isTvDevice) }

    // Android System Back Button Handler
    BackHandler(enabled = true) {
        if (showUpdateDialog && updateInfo?.mustUpdate == true) {
            val now = System.currentTimeMillis()
            if (now - lastBackPressedTime < 2000L) {
                activity?.finish()
            } else {
                lastBackPressedTime = now
                Toast.makeText(context, "App update is required. Press back again to exit", Toast.LENGTH_SHORT).show()
            }
            return@BackHandler
        }
        if (activeDetailPath != null) {
            // 1. If currently in Details page, back returns to previous page / details
            popDetails()
        } else if (tabBackStack.isNotEmpty()) {
            // 2. If navigated from other tabs, back returns to previous tab
            val prevTab = tabBackStack.removeAt(tabBackStack.size - 1)
            currentTab = prevTab
        } else if (isTvDevice && !showTvPortal) {
            // 3. On TV, going back from movie catalog returns to TV Hub
            showTvPortal = true
        } else if (currentTab != Screen.Home) {
            // 4. Fallback: If not on Home, back goes to Home page
            currentTab = Screen.Home
        } else {
            // 5. On Home / TV Hub: Double-back to exit within 2 seconds
            val now = System.currentTimeMillis()
            if (now - lastBackPressedTime < 2000L) {
                activity?.finish()
            } else {
                lastBackPressedTime = now
                Toast.makeText(context, "Press back again to exit", Toast.LENGTH_SHORT).show()
            }
        }
    }

    // TV Hub First Page for Android TV & Google TV devices
    if (isTvDevice && showTvPortal) {
        TvPortalScreen(
            onSelectMovies = {
                showTvPortal = false
                currentTab = Screen.Home
            },
            onSelectLiveTv = { channel, streamUrl ->
                val title = channel?.name ?: "Live TV"
                if (SponsorAdManager.isPlacementEnabled(SponsorAdManager.PLACEMENT_LIVETV)) {
                    pendingPlayRequest = PendingPlayRequest(
                        url = streamUrl,
                        title = title,
                        subjectId = "",
                        detailPath = "",
                        coverUrl = "",
                        seasonNum = 1,
                        episodeNum = 1,
                        startPositionMs = 0L,
                        dubLanguage = null,
                        dubSubjectId = null,
                        dubDetailPath = null,
                        dubName = null,
                        placement = SponsorAdManager.PLACEMENT_LIVETV
                    )
                } else {
                    val intent = Intent(context, PlayerActivity::class.java).apply {
                        putExtra("EXTRA_STREAM_URL", streamUrl)
                        putExtra("EXTRA_VIDEO_TITLE", title)
                    }
                    context.startActivity(intent)
                }
            },
            onSelectLiveEvent = { event, streamUrl ->
                val chosenUrl = streamUrl.ifBlank { event.streamLinks.firstOrNull()?.url ?: "" }
                if (chosenUrl.isNotBlank()) {
                    val licKey = event.streamLinks.firstOrNull { it.url == chosenUrl }?.licenseKey
                        ?: event.streamLinks.firstOrNull()?.licenseKey ?: ""
                    val intent = Intent(context, PlayerActivity::class.java).apply {
                        putExtra("EXTRA_STREAM_URL", chosenUrl)
                        putExtra("EXTRA_VIDEO_TITLE", event.matchTitle)
                        putExtra("EXTRA_IS_LIVE_EVENT", true)
                        putExtra("EXTRA_LICENSE_KEY", licKey)
                        putExtra("EXTRA_SERVERS_JSON", com.google.gson.Gson().toJson(event.streamLinks))
                        putExtra("EXTRA_ALL_EVENTS_JSON", com.google.gson.Gson().toJson(listOf(event)))
                    }
                    context.startActivity(intent)
                } else {
                    Toast.makeText(context, "Match is upcoming. Live stream has not started yet.", Toast.LENGTH_SHORT).show()
                }
            },
            onSelectSearch = {
                showTvPortal = false
                currentTab = Screen.Search
            }
        )
        return
    }

    // Check version update against backend admin panel
    LaunchedEffect(Unit) {
        try {
            val update = AppUpdateManager.checkForUpdate()
            if (update != null) {
                updateInfo = update
                showUpdateDialog = true
            }
        } catch (_: Exception) {}
    }

    Scaffold(
        contentWindowInsets = WindowInsets(0, 0, 0, 0),
        containerColor = BgDark
    ) { _ ->
        GlassBackdrop(
            modifier = Modifier.fillMaxSize()
        ) {
            val detailPathNow = activeDetailPath
            if (detailPathNow != null) {
                DetailsScreen(
                    repository = repository,
                    detailPath = detailPathNow,
                    subjectId = activeSubjectId ?: "",
                    onBackClick = {
                        popDetails()
                    },
                    onPlayClick = { url, title, cover, seasonNum, episodeNum, startPos, dubLanguage, dubSubjectId, dubDetailPath, dubName ->
                        triggerPlayWithSponsorCheck(url, title, activeSubjectId ?: "", activeDetailPath ?: "", cover, seasonNum, episodeNum, startPos, dubLanguage, dubSubjectId, dubDetailPath, dubName)
                    },
                    onNavigateToDownloads = {
                        activeDetailPath = null
                        activeSubjectId = null
                        detailBackStack.clear()
                        switchTab(Screen.Downloads)
                    }
                )
            } else {
                Crossfade(
                    targetState = currentTab,
                    animationSpec = tween(260, easing = FastOutSlowInEasing),
                    label = "tabCrossfade"
                ) { tab ->
                    when (tab) {
                        Screen.Home -> HomeScreen(
                            repository = repository,
                            onMediaClick = { path, id, _ ->
                                navigateToDetails(path, id)
                            },
                            onPlayDirect = { url, title, subjectId, detailPath, coverUrl, seasonNum, episodeNum, startPos, dubLanguage, dubSubjectId, dubDetailPath, dubName ->
                                triggerPlayWithSponsorCheck(url, title, subjectId, detailPath, coverUrl, seasonNum, episodeNum, startPos, dubLanguage, dubSubjectId, dubDetailPath, dubName)
                            },
                            onNavigateToSearch = {
                                switchTab(Screen.Search)
                            },
                            onNavigateToLiveEvents = {
                                switchTab(Screen.LiveEvents)
                            },
                            onNavigateToLiveTv = if (isTvDevice) {
                                {
                                    val (lastChannel, lastServerIdx) = DeviceUtils.getLastPlayedLiveChannel(context)
                                    val targetUrl = lastChannel?.activeServers?.getOrNull(lastServerIdx)?.url
                                        ?: lastChannel?.activeServers?.firstOrNull()?.url
                                        ?: ""
                                    val intent = Intent(context, PlayerActivity::class.java).apply {
                                        putExtra("EXTRA_STREAM_URL", targetUrl)
                                        putExtra("EXTRA_VIDEO_TITLE", lastChannel?.name ?: "Live TV")
                                    }
                                    context.startActivity(intent)
                                }
                            } else null,
                            onBackToTvHub = if (isTvDevice) {
                                { showTvPortal = true }
                            } else null,
                            onSelectLiveEvent = { event, allEvents ->
                                val s = event.streamLinks.firstOrNull()
                                if (s != null && s.url.isNotBlank()) {
                                    val sUrl = s.url
                                    val licKey = s.licenseKey
                                    val intent = Intent(context, PlayerActivity::class.java).apply {
                                        putExtra("EXTRA_STREAM_URL", sUrl)
                                        putExtra("EXTRA_VIDEO_TITLE", event.matchTitle)
                                        putExtra("EXTRA_IS_LIVE_EVENT", true)
                                        putExtra("EXTRA_LICENSE_KEY", licKey)
                                        putExtra("EXTRA_SERVERS_JSON", com.google.gson.Gson().toJson(event.streamLinks))
                                        putExtra("EXTRA_ALL_EVENTS_JSON", com.google.gson.Gson().toJson(allEvents))
                                    }
                                    context.startActivity(intent)
                                } else {
                                    Toast.makeText(context, "Match is upcoming. Live stream has not started yet.", Toast.LENGTH_SHORT).show()
                                }
                            }
                        )
                        Screen.LiveEvents -> LiveEventsScreen(
                            repository = repository,
                            onPlayEvent = { title, streamUrl, servers, allEvents ->
                                if (streamUrl.isNotBlank() && servers.isNotEmpty()) {
                                    val licKey = servers.firstOrNull { it.url == streamUrl }?.licenseKey
                                        ?: servers.firstOrNull()?.licenseKey ?: ""
                                    val intent = Intent(context, PlayerActivity::class.java).apply {
                                        putExtra("EXTRA_STREAM_URL", streamUrl)
                                        putExtra("EXTRA_VIDEO_TITLE", title)
                                        putExtra("EXTRA_IS_LIVE_EVENT", true)
                                        putExtra("EXTRA_LICENSE_KEY", licKey)
                                        putExtra("EXTRA_SERVERS_JSON", com.google.gson.Gson().toJson(servers))
                                        putExtra("EXTRA_ALL_EVENTS_JSON", com.google.gson.Gson().toJson(allEvents))
                                    }
                                    context.startActivity(intent)
                                } else {
                                    Toast.makeText(context, "Match is upcoming. Live stream has not started yet.", Toast.LENGTH_SHORT).show()
                                }
                            }
                        )
                        Screen.LiveTv -> LiveTvScreen(
                            onPlayStream = { url, title ->
                                if (SponsorAdManager.isPlacementEnabled(SponsorAdManager.PLACEMENT_LIVETV)) {
                                    pendingPlayRequest = PendingPlayRequest(
                                        url = url,
                                        title = title,
                                        subjectId = "",
                                        detailPath = "",
                                        coverUrl = "",
                                        seasonNum = 1,
                                        episodeNum = 1,
                                        startPositionMs = 0L,
                                        dubLanguage = null,
                                        dubSubjectId = null,
                                        dubDetailPath = null,
                                        dubName = null,
                                        placement = SponsorAdManager.PLACEMENT_LIVETV
                                    )
                                } else {
                                    onPlayVideo(url, title, "", "", "", 1, 1, 0L, null, null, null, null)
                                }
                            }
                        )
                        Screen.Downloads -> DownloadsScreen(
                            repository = repository,
                            onPlayOffline = { item ->
                                val intent = Intent(context, PlayerActivity::class.java).apply {
                                    putExtra("EXTRA_STREAM_URL", item.playUri)
                                    putExtra("EXTRA_VIDEO_TITLE", item.title)
                                    putExtra("EXTRA_SUBJECT_ID", item.subjectId)
                                    putExtra("EXTRA_DETAIL_PATH", item.detailPath)
                                    putExtra("EXTRA_COVER_URL", item.coverUrl)
                                    putExtra("EXTRA_SEASON_NUM", item.seasonNum)
                                    putExtra("EXTRA_EPISODE_NUM", item.episodeNum)
                                    putExtra("EXTRA_START_POSITION_MS", 0L)
                                    putExtra("EXTRA_IS_OFFLINE", true)
                                }
                                context.startActivity(intent)
                            },
                            onNavigateToDetails = { path, id ->
                                navigateToDetails(path, id)
                            }
                        )
                        Screen.Search -> SearchScreen(
                            repository = repository,
                            onMediaClick = { path, id, _ ->
                                navigateToDetails(path, id)
                            }
                        )
                        Screen.Account -> AccountScreen(
                            onShareApp = {
                                showAppShareModal = true
                            }
                        )
                    }
                }
            }

            // ─── FLOATING LIQUID-GLASS BOTTOM NAVIGATION DOCK (WITH GLIDING GLASS PILL) ───
            if (!isTvDevice && activeDetailPath == null && !(showUpdateDialog && updateInfo?.mustUpdate == true)) {
                val tabs = remember { listOf(Screen.Home, Screen.LiveEvents, Screen.LiveTv, Screen.Downloads, Screen.Account) }
                val selectedIdx = tabs.indexOf(currentTab).coerceAtLeast(0)
                Box(
                    modifier = Modifier
                        .align(Alignment.BottomCenter)
                        .fillMaxWidth()
                        .background(
                            androidx.compose.ui.graphics.Brush.verticalGradient(
                                listOf(
                                    Color.Transparent,
                                    BgDark.copy(alpha = 0.72f),
                                    BgDark.copy(alpha = 0.94f)
                                )
                            )
                        )
                        .navigationBarsPadding()
                        .padding(horizontal = 14.dp, vertical = 10.dp)
                        .zIndex(20f)
                ) {
                    BoxWithConstraints(
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(62.dp)
                            .glassDialogSurface(
                                shape = RoundedCornerShape(31.dp),
                                accentStart = AccentEmerald,
                                accentEnd = AccentCyan
                            )
                            .padding(horizontal = 6.dp, vertical = 5.dp)
                    ) {
                        val slotWidth = maxWidth / tabs.size
                        val indicatorOffset by animateDpAsState(
                            targetValue = slotWidth * selectedIdx,
                            animationSpec = spring(
                                dampingRatio = 0.68f,
                                stiffness = Spring.StiffnessMediumLow
                            ),
                            label = "dockSlideOffset"
                        )

                        // Smoothly gliding frosted-glass active pill
                        Box(
                            modifier = Modifier
                                .offset(x = indicatorOffset)
                                .width(slotWidth)
                                .fillMaxHeight()
                                .clip(RoundedCornerShape(24.dp))
                                .background(
                                    androidx.compose.ui.graphics.Brush.verticalGradient(
                                        listOf(
                                            AccentEmerald.copy(alpha = 0.28f),
                                            AccentCyan.copy(alpha = 0.12f)
                                        )
                                    )
                                )
                                .border(
                                    width = 1.dp,
                                    brush = androidx.compose.ui.graphics.Brush.verticalGradient(
                                        listOf(
                                            Color.White.copy(alpha = 0.36f),
                                            AccentEmerald.copy(alpha = 0.35f)
                                        )
                                    ),
                                    shape = RoundedCornerShape(24.dp)
                                )
                        )

                        Row(
                            modifier = Modifier.fillMaxSize(),
                            horizontalArrangement = Arrangement.SpaceAround,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            tabs.forEach { tab ->
                                val isSelected = currentTab == tab
                                val iconScale by animateFloatAsState(
                                    targetValue = if (isSelected) 1.16f else 1.0f,
                                    animationSpec = spring(
                                        dampingRatio = 0.52f,
                                        stiffness = Spring.StiffnessMediumLow
                                    ),
                                    label = "tabIconScale"
                                )
                                val iconOffsetY by animateDpAsState(
                                    targetValue = if (isSelected) (-1.5).dp else 0.dp,
                                    animationSpec = spring(dampingRatio = 0.6f, stiffness = 420f),
                                    label = "tabIconLift"
                                )
                                val tintColor by animateColorAsState(
                                    targetValue = if (isSelected) AccentEmerald else TextSecondary.copy(alpha = 0.72f),
                                    animationSpec = tween(220),
                                    label = "tabColor"
                                )

                                Box(
                                    modifier = Modifier
                                        .weight(1f)
                                        .fillMaxHeight()
                                        .clip(RoundedCornerShape(24.dp))
                                        .clickable(
                                            interactionSource = remember { androidx.compose.foundation.interaction.MutableInteractionSource() },
                                            indication = null
                                        ) { switchTab(tab) },
                                    contentAlignment = Alignment.Center
                                ) {
                                    Column(
                                        horizontalAlignment = Alignment.CenterHorizontally,
                                        verticalArrangement = Arrangement.Center
                                    ) {
                                        Icon(
                                            imageVector = tab.icon,
                                            contentDescription = tab.title,
                                            tint = tintColor,
                                            modifier = Modifier
                                                .offset(y = iconOffsetY)
                                                .size(20.dp)
                                                .graphicsLayer {
                                                    scaleX = iconScale
                                                    scaleY = iconScale
                                                }
                                        )
                                        Spacer(modifier = Modifier.height(2.dp))
                                        Text(
                                            text = tab.title,
                                            color = tintColor,
                                            fontSize = 9.5.sp,
                                            fontWeight = if (isSelected) FontWeight.ExtraBold else FontWeight.Medium,
                                            maxLines = 1
                                        )
                                        AnimatedVisibility(
                                            visible = isSelected,
                                            enter = fadeIn(tween(180)) + scaleIn(tween(220)),
                                            exit = fadeOut(tween(150))
                                        ) {
                                            Box(
                                                modifier = Modifier
                                                    .padding(top = 2.dp)
                                                    .width(18.dp)
                                                    .height(2.5.dp)
                                                    .background(
                                                        androidx.compose.ui.graphics.Brush.horizontalGradient(
                                                            listOf(AccentEmerald, AccentCyan)
                                                        ),
                                                        CircleShape
                                                    )
                                            )
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }

            // ─── STRICT MANDATORY UPDATE LOCK SCREEN ───
            val mandatoryUpdateInfo = updateInfo
            if (showUpdateDialog && mandatoryUpdateInfo != null && mandatoryUpdateInfo.mustUpdate) {
                val info = mandatoryUpdateInfo
                val context = androidx.compose.ui.platform.LocalContext.current
                var isDownloading by remember { mutableStateOf(false) }

                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .background(BgDark)
                        .zIndex(999f)
                        .padding(24.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Card(
                        colors = CardDefaults.cardColors(containerColor = BgSurface),
                        shape = RoundedCornerShape(20.dp),
                        border = androidx.compose.foundation.BorderStroke(1.dp, Color(0xFFE50914).copy(alpha = 0.45f)),
                        elevation = CardDefaults.cardElevation(defaultElevation = 14.dp),
                        modifier = Modifier
                            .fillMaxWidth()
                            .wrapContentHeight()
                    ) {
                        Column(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(22.dp),
                            horizontalAlignment = Alignment.CenterHorizontally
                        ) {
                            // High-contrast Warning Pill
                            Surface(
                                color = Color(0xFFE50914).copy(alpha = 0.15f),
                                shape = RoundedCornerShape(50),
                                border = androidx.compose.foundation.BorderStroke(1.dp, Color(0xFFE50914).copy(alpha = 0.5f))
                            ) {
                                Row(
                                    modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp),
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    Icon(
                                        imageVector = Icons.Default.Warning,
                                        contentDescription = "Alert",
                                        tint = Color(0xFFFF4D4D),
                                        modifier = Modifier.size(15.dp)
                                    )
                                    Spacer(modifier = Modifier.width(6.dp))
                                    Text(
                                        text = "CRITICAL UPDATE REQUIRED",
                                        color = Color(0xFFFF4D4D),
                                        fontSize = 11.sp,
                                        fontWeight = FontWeight.Bold,
                                        letterSpacing = 0.5.sp
                                    )
                                }
                            }

                            Spacer(modifier = Modifier.height(14.dp))

                            Text(
                                text = "App Update Required",
                                color = Color.White,
                                fontSize = 20.sp,
                                fontWeight = FontWeight.Bold,
                                textAlign = TextAlign.Center
                            )

                            Spacer(modifier = Modifier.height(4.dp))

                            Text(
                                text = "v${com.streamhit.app.BuildConfig.VERSION_NAME} ➔ v${info.versionName}",
                                color = AccentEmerald,
                                fontSize = 13.sp,
                                fontWeight = FontWeight.SemiBold
                            )

                            Spacer(modifier = Modifier.height(12.dp))

                            Text(
                                text = "This update is required to continue streaming movies and live TV. Please update the app to proceed.",
                                color = TextSecondary,
                                fontSize = 13.sp,
                                lineHeight = 18.sp,
                                textAlign = TextAlign.Center
                            )

                            if (!info.releaseNotes.isNullOrBlank()) {
                                Spacer(modifier = Modifier.height(12.dp))
                                Surface(
                                    color = Color.White.copy(alpha = 0.04f),
                                    shape = RoundedCornerShape(10.dp),
                                    border = androidx.compose.foundation.BorderStroke(1.dp, Color.White.copy(alpha = 0.08f)),
                                    modifier = Modifier.fillMaxWidth()
                                ) {
                                    Column(modifier = Modifier.padding(12.dp)) {
                                        Text(
                                            text = "What's New in v${info.versionName}:",
                                            color = Color.White,
                                            fontSize = 12.sp,
                                            fontWeight = FontWeight.SemiBold
                                        )
                                        Spacer(modifier = Modifier.height(4.dp))
                                        Text(
                                            text = info.releaseNotes,
                                            color = TextMuted,
                                            fontSize = 12.sp,
                                            lineHeight = 16.sp
                                        )
                                    }
                                }
                            }

                            if (isDownloading) {
                                Spacer(modifier = Modifier.height(16.dp))
                                LinearProgressIndicator(
                                    modifier = Modifier.fillMaxWidth().height(6.dp),
                                    color = AccentEmerald,
                                    trackColor = Color.White.copy(alpha = 0.1f)
                                )
                                Spacer(modifier = Modifier.height(8.dp))
                                Text(
                                    text = "Downloading update package in background... Installation will start automatically once downloaded.",
                                    color = AccentEmerald,
                                    fontSize = 11.5.sp,
                                    textAlign = TextAlign.Center
                                )
                            }

                            Spacer(modifier = Modifier.height(18.dp))

                            // Action Buttons
                            Button(
                                onClick = {
                                    isDownloading = true
                                    AppUpdateManager.startDownloadAndInstall(context, info)
                                },
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .height(44.dp),
                                colors = ButtonDefaults.buttonColors(containerColor = AccentEmerald),
                                shape = RoundedCornerShape(10.dp)
                            ) {
                                Icon(
                                    imageVector = Icons.Default.Download,
                                    contentDescription = "Update",
                                    tint = Color.Black,
                                    modifier = Modifier.size(18.dp)
                                )
                                Spacer(modifier = Modifier.width(8.dp))
                                Text(
                                    text = if (isDownloading) "Downloading..." else "Update Now",
                                    color = Color.Black,
                                    fontWeight = FontWeight.Bold,
                                    fontSize = 14.sp
                                )
                            }

                            Spacer(modifier = Modifier.height(8.dp))

                            OutlinedButton(
                                onClick = {
                                    AppUpdateManager.openBrowserDownload(context, info)
                                },
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .height(40.dp),
                                colors = ButtonDefaults.outlinedButtonColors(contentColor = Color.White),
                                border = androidx.compose.foundation.BorderStroke(1.dp, Color.White.copy(alpha = 0.25f)),
                                shape = RoundedCornerShape(10.dp)
                            ) {
                                Text("Download via Browser", fontSize = 13.sp)
                            }

                            Spacer(modifier = Modifier.height(6.dp))

                            TextButton(
                                onClick = { activity?.finish() }
                            ) {
                                Text("Exit App", color = TextMuted, fontSize = 12.sp)
                            }
                        }
                    }
                }
            }

            // ─── OPTIONAL UPDATE DIALOG ───
            val optionalUpdateInfo = updateInfo
            if (showUpdateDialog && optionalUpdateInfo != null && !optionalUpdateInfo.mustUpdate) {
                val info = optionalUpdateInfo
                val context = androidx.compose.ui.platform.LocalContext.current
                var isDownloading by remember { mutableStateOf(false) }

                AlertDialog(
                    onDismissRequest = {
                        if (!info.mustUpdate) {
                            showUpdateDialog = false
                        }
                    },
                    properties = DialogProperties(
                        dismissOnBackPress = !info.mustUpdate,
                        dismissOnClickOutside = !info.mustUpdate
                    ),
                    title = {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Icon(
                                imageVector = Icons.Default.SystemUpdate,
                                contentDescription = "Update",
                                tint = AccentEmerald,
                                modifier = Modifier.size(20.dp)
                            )
                            Spacer(modifier = Modifier.width(8.dp))
                            Text(
                                text = if (info.mustUpdate) "Mandatory Update (v${info.versionName})" else "Update Available (v${info.versionName})",
                                color = Color.White,
                                fontWeight = FontWeight.Bold,
                                fontSize = 17.sp
                            )
                        }
                    },
                    text = {
                        Column {
                            Text(
                                text = info.releaseNotes ?: "A newer version of NXLY Stream is available with improvements and fixes.",
                                color = TextSecondary,
                                fontSize = 13.sp,
                                lineHeight = 18.sp
                            )
                            if (info.mustUpdate) {
                                Spacer(modifier = Modifier.height(8.dp))
                                Text(
                                    text = "⚠️ This update is required to continue using the app.",
                                    color = Color(0xFFFF5252),
                                    fontSize = 12.sp,
                                    fontWeight = FontWeight.SemiBold
                                )
                            }
                            if (isDownloading) {
                                Spacer(modifier = Modifier.height(14.dp))
                                LinearProgressIndicator(
                                    modifier = Modifier.fillMaxWidth().height(6.dp),
                                    color = AccentEmerald,
                                    trackColor = Color.White.copy(alpha = 0.1f)
                                )
                                Spacer(modifier = Modifier.height(8.dp))
                                Text(
                                    text = "Downloading APK in background... You can also tap Browser to download directly.",
                                    color = TextMuted,
                                    fontSize = 11.sp
                                )
                            }
                        }
                    },
                    confirmButton = {
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            OutlinedButton(
                                onClick = {
                                    AppUpdateManager.openBrowserDownload(context, info)
                                    if (!info.mustUpdate) {
                                        showUpdateDialog = false
                                    }
                                },
                                colors = ButtonDefaults.outlinedButtonColors(contentColor = Color.White),
                                border = androidx.compose.foundation.BorderStroke(1.dp, Color.White.copy(alpha = 0.3f)),
                                shape = RoundedCornerShape(8.dp)
                            ) {
                                Text("Browser", fontSize = 13.sp)
                            }

                            Button(
                                onClick = {
                                    isDownloading = true
                                    AppUpdateManager.startDownloadAndInstall(context, info)
                                    if (!info.mustUpdate) {
                                        showUpdateDialog = false
                                    }
                                },
                                colors = ButtonDefaults.buttonColors(containerColor = AccentEmerald),
                                shape = RoundedCornerShape(8.dp)
                            ) {
                                Text(
                                    text = if (isDownloading) "Downloading..." else "Update Now",
                                    color = Color.Black,
                                    fontWeight = FontWeight.Bold,
                                    fontSize = 13.sp
                                )
                            }
                        }
                    },
                    dismissButton = if (!info.mustUpdate) {
                        {
                            TextButton(onClick = { showUpdateDialog = false }) {
                                Text("Later", color = TextMuted)
                            }
                        }
                    } else null,
                    containerColor = BgSurface,
                    shape = RoundedCornerShape(16.dp)
                )
            }

            if (showAppShareModal) {
                AppShareDialog(onDismiss = { showAppShareModal = false })
            }

            val isReferralDialogActive =
                notificationPermResolved && !showUpdateDialog &&
                    showReferralPrompt && !ReferralManager.hasClaimed && !ReferralManager.hasPromptedFirstLaunch

            val isNoticeDialogActive =
                notificationPermResolved && !showUpdateDialog &&
                    !isReferralDialogActive && showNoticePopup

            val isLaunchSponsorDialogActive =
                notificationPermResolved && !showUpdateDialog &&
                    !isReferralDialogActive && !isNoticeDialogActive && showAppLaunchSponsorDialog

            // First Launch Referral Program Prompt (shown after notification permission)
            if (isReferralDialogActive) {
                ReferralFirstLaunchDialog(
                    onDismiss = { showReferralPrompt = false }
                )
            }

            // In-App Notice Pop-up (shown only after referral dialog closes)
            if (isNoticeDialogActive) {
                AppNoticeDialog(
                    onDismiss = {
                        showNoticePopup = false
                        if (!SponsorAdManager.hasShownLaunchAdInSession && SponsorAdManager.isPlacementEnabled(SponsorAdManager.PLACEMENT_APP_LAUNCH)) {
                            SponsorAdManager.hasShownLaunchAdInSession = true
                            showAppLaunchSponsorDialog = true
                        }
                    }
                )
            }

            // App Launch Sponsor Dialog (shown only when no other startup dialog is active)
            if (isLaunchSponsorDialogActive) {
                LaunchedEffect(Unit) {
                    SponsorAdManager.recordSponsorEvent(context, "impression", "App Launch")
                }
                SponsorSupportDialog(
                    videoTitle = "NXLY Stream VIP Access",
                    onSupportClick = {
                        SponsorAdManager.launchSponsor(
                            context = context,
                            placement = SponsorAdManager.PLACEMENT_APP_LAUNCH,
                            eventTitle = "App Launch",
                            onUnlockedDirectly = { showAppLaunchSponsorDialog = false },
                            launchWebView = { intent -> appLaunchSponsorLauncher.launch(intent) }
                        )
                    },
                    onCancel = {
                        showAppLaunchSponsorDialog = false
                        SponsorAdManager.recordSponsorEvent(context, "cancel", "App Launch")
                    }
                )
            }

            // Mandatory Sponsor Unlock Dialog for this session
            if (pendingPlayRequest != null) {
                val req = pendingPlayRequest!!
                LaunchedEffect(req.url) {
                    SponsorAdManager.recordSponsorEvent(context, "impression", req.title)
                }
                SponsorSupportDialog(
                    videoTitle = req.title,
                    onSupportClick = {
                        SponsorAdManager.launchSponsor(
                            context = context,
                            placement = req.placement,
                            eventTitle = req.title,
                            onUnlockedDirectly = {
                                pendingPlayRequest?.let { toPlay ->
                                    pendingPlayRequest = null
                                    onPlayVideo(
                                        toPlay.url, toPlay.title, toPlay.subjectId, toPlay.detailPath,
                                        toPlay.coverUrl, toPlay.seasonNum, toPlay.episodeNum, toPlay.startPositionMs,
                                        toPlay.dubLanguage, toPlay.dubSubjectId, toPlay.dubDetailPath, toPlay.dubName
                                    )
                                }
                            },
                            launchWebView = { intent -> sponsorActivityLauncher.launch(intent) }
                        )
                    },
                    onCancel = {
                        val title = pendingPlayRequest?.title ?: ""
                        pendingPlayRequest = null
                        SponsorAdManager.recordSponsorEvent(context, "cancel", title)
                    }
                )
            }

            // External browser stay-time verification prompt (Android Phone mode)
            val browserGate = SponsorAdManager.pendingBrowserCheck
            if (browserGate != null && browserGate.needsReopenPrompt) {
                BrowserStayVerifyDialog(
                    remainingSeconds = browserGate.remainingSeconds.coerceAtLeast(1),
                    onReopen = { SponsorAdManager.reopenPendingBrowser(context) },
                    onCancel = { SponsorAdManager.cancelPendingBrowser() }
                )
            }
        }
    }
}
