package com.streamhit.app.ui.sponsor

import android.annotation.SuppressLint
import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.view.MotionEvent
import android.view.ViewGroup
import android.webkit.CookieManager
import android.webkit.RenderProcessGoneDetail
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.OnBackPressedCallback
import androidx.activity.compose.setContent
import androidx.compose.animation.core.*
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import com.streamhit.app.ui.components.HUMAN_VERIFICATION_STATE_JS
import com.streamhit.app.ui.theme.*
import com.streamhit.app.util.SponsorAdManager
import kotlinx.coroutines.delay
import kotlin.math.abs

class SponsorWebViewActivity : ComponentActivity() {

    private var webView: WebView? = null
    private var hasClickedState = false
    private var isCompletedState = false
    private var isHumanVerificationState = false
    private var remainingSecondsState = 30
    private var durationClickedState = 10

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val targetUrl = intent.getStringExtra("EXTRA_TARGET_URL") ?: SponsorAdManager.sponsorUrl
        val isDownloadAd = intent.getBooleanExtra("EXTRA_IS_DOWNLOAD_AD", false)
        val durationClicked = intent.getIntExtra("EXTRA_DURATION_CLICKED", SponsorAdManager.durationClickedSeconds).coerceAtLeast(3)
        val durationNoClick = intent.getIntExtra("EXTRA_DURATION_NO_CLICK", SponsorAdManager.durationNoClickSeconds).coerceAtLeast(5)

        durationClickedState = durationClicked
        remainingSecondsState = durationNoClick

        // Strict back press handler: back is blocked during human verification AND until countdown finishes
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                if (isHumanVerificationState) {
                    Toast.makeText(
                        this@SponsorWebViewActivity,
                        "⚠️ Please complete human verification below first!",
                        Toast.LENGTH_SHORT
                    ).show()
                } else if (isCompletedState) {
                    finish()
                } else if (!hasClickedState) {
                    Toast.makeText(
                        this@SponsorWebViewActivity,
                        "⚠️ Click any ad (${durationClickedState}s) or wait (${remainingSecondsState}s)!",
                        Toast.LENGTH_SHORT
                    ).show()
                } else {
                    Toast.makeText(
                        this@SponsorWebViewActivity,
                        "⚠️ Click detected! Please wait ${remainingSecondsState} seconds.",
                        Toast.LENGTH_SHORT
                    ).show()
                }
            }
        })

        setContent {
            StreamfitTheme {
                SponsorWebScreen(
                    targetUrl = targetUrl,
                    durationClicked = durationClicked,
                    durationNoClick = durationNoClick,
                    onStatusUpdate = { clicked, remaining, complete, verifying ->
                        hasClickedState = clicked
                        remainingSecondsState = remaining
                        isCompletedState = complete
                        isHumanVerificationState = verifying
                    },
                    onTimerFinished = { wasClicked ->
                        if (!isDownloadAd) {
                            SponsorAdManager.recordAdUnlock()
                        }
                        val eventName = if (wasClicked) {
                            if (isDownloadAd) "download_ad_clicked_${durationClicked}s" else "ad_clicked_${durationClicked}s"
                        } else {
                            if (isDownloadAd) "download_ad_timeout_${durationNoClick}s" else "ad_timeout_${durationNoClick}s"
                        }
                        SponsorAdManager.recordSponsorEvent(
                            this@SponsorWebViewActivity,
                            "click",
                            eventName
                        )
                        setResult(Activity.RESULT_OK)
                        finish()
                    },
                    onBindWebView = { wv ->
                        webView = wv
                    }
                )
            }
        }
    }

    override fun onDestroy() {
        try {
            // Persist advertiser attribution & retargeting cookies before WebView teardown
            CookieManager.getInstance().flush()
        } catch (_: Throwable) {}
        try {
            webView?.apply {
                stopLoading()
                removeAllViews()
                destroy()
            }
        } catch (_: Throwable) {}
        webView = null
        super.onDestroy()
    }
}

@SuppressLint("SetJavaScriptEnabled", "ClickableViewAccessibility")
@Composable
fun SponsorWebScreen(
    targetUrl: String,
    durationClicked: Int = 10,
    durationNoClick: Int = 30,
    onStatusUpdate: (Boolean, Int, Boolean, Boolean) -> Unit,
    onTimerFinished: (Boolean) -> Unit,
    onBindWebView: (WebView) -> Unit
) {
    var hasClicked by remember { mutableStateOf(false) }
    var secondsRemaining by remember { mutableIntStateOf(durationNoClick) }
    var isComplete by remember { mutableStateOf(false) }

    // Human verification gate states (pauses countdown & blocks return until user verifies)
    var activeWebView by remember { mutableStateOf<WebView?>(null) }
    var isHumanVerificationActive by remember { mutableStateOf(false) }
    var isVerifyingProgress by remember { mutableStateOf(false) }
    var verifyingStartMs by remember { mutableLongStateOf(0L) }
    var consecutiveClearChecks by remember { mutableIntStateOf(0) }
    var verificationCooldownUntilMs by remember { mutableLongStateOf(0L) }

    // Report status to Activity for back press handling
    LaunchedEffect(hasClicked, secondsRemaining, isComplete, isHumanVerificationActive) {
        onStatusUpdate(hasClicked, secondsRemaining, isComplete, isHumanVerificationActive)
    }

    fun finishVerificationAndReloadAd() {
        isHumanVerificationActive = false
        isVerifyingProgress = false
        verifyingStartMs = 0L
        consecutiveClearChecks = 0
        // Reset click flag so tapping the Verify checkbox doesn't count as an ad click
        hasClicked = false
        // Ensure enough time remains to actually display the reloaded ad before returning
        if (secondsRemaining < durationClicked) {
            secondsRemaining = durationClicked
        }
        verificationCooldownUntilMs = System.currentTimeMillis() + 2500L

        // Reload sponsor URL cleanly so AdEx doesn't stay stuck and the real ad loads
        activeWebView?.let { wv ->
            try {
                wv.stopLoading()
                wv.loadUrl(targetUrl)
            } catch (_: Throwable) {}
        }
    }

    fun handleVerificationState(state: String) {
        val now = System.currentTimeMillis()
        if (now < verificationCooldownUntilMs || isComplete) return

        when (state) {
            "CHALLENGE" -> {
                consecutiveClearChecks = 0
                isVerifyingProgress = false
                verifyingStartMs = 0L
                isHumanVerificationActive = true
            }
            "VERIFYING" -> {
                consecutiveClearChecks = 0
                isHumanVerificationActive = true
                if (!isVerifyingProgress) {
                    isVerifyingProgress = true
                    verifyingStartMs = now
                } else if (verifyingStartMs > 0L && (now - verifyingStartMs) >= 3500L) {
                    // User completed Verify & AdEx finished/stalled on "✓ Verifying" -> reload real ad & resume timer
                    finishVerificationAndReloadAd()
                }
            }
            "VERIFIED" -> {
                consecutiveClearChecks = 0
                if (isHumanVerificationActive) {
                    if (!isVerifyingProgress) {
                        isVerifyingProgress = true
                        verifyingStartMs = now
                    } else if (verifyingStartMs > 0L && (now - verifyingStartMs) >= 1200L) {
                        finishVerificationAndReloadAd()
                    }
                }
            }
            else -> {
                if (isHumanVerificationActive) {
                    consecutiveClearChecks++
                    if (consecutiveClearChecks >= 2) {
                        finishVerificationAndReloadAd()
                    }
                }
            }
        }
    }

    fun inspectWebViewForVerification(wv: WebView?) {
        if (wv == null || isComplete) return
        if (System.currentTimeMillis() < verificationCooldownUntilMs) return
        try {
            wv.evaluateJavascript(HUMAN_VERIFICATION_STATE_JS) { rawResult ->
                val state = rawResult?.trim()?.replace("\"", "") ?: "0"
                handleVerificationState(state)
            }
        } catch (_: Throwable) {}
    }

    // Function called whenever user clicks on a real ad (ignored while human verification is active)
    val registerClick: () -> Unit = {
        if (!isHumanVerificationActive && !hasClicked && !isComplete) {
            hasClicked = true
            // If user clicked, switch timer to durationClicked (e.g. 10s)
            if (secondsRemaining > durationClicked) {
                secondsRemaining = durationClicked
            }
        }
    }

    // Countdown timer loop — COMPLETELY PAUSED while human verification is required!
    LaunchedEffect(Unit) {
        while (true) {
            delay(1000L)
            if (isHumanVerificationActive) {
                continue
            }
            if (secondsRemaining > 1) {
                secondsRemaining--
            } else {
                secondsRemaining = 0
                isComplete = true
                delay(500L)
                onTimerFinished(hasClicked)
                break
            }
        }
    }

    // Periodically inspect visible WebView DOM every 800ms for human verification arrival & completion
    LaunchedEffect(activeWebView) {
        val wv = activeWebView ?: return@LaunchedEffect
        while (!isComplete) {
            delay(800L)
            inspectWebViewForVerification(wv)
        }
    }

    // Glow pulse animation for timer badge
    val infiniteTransition = rememberInfiniteTransition(label = "timerPulse")
    val glowAlpha by infiniteTransition.animateFloat(
        initialValue = 0.4f,
        targetValue = 0.95f,
        animationSpec = infiniteRepeatable(
            animation = tween(600, easing = FastOutSlowInEasing),
            repeatMode = RepeatMode.Reverse
        ),
        label = "glowAlpha"
    )

    val alertRed = Color(0xFFFF1E3C)
    val alertRedDark = Color(0xFFB80024)
    val alertYellow = Color(0xFFFFE600)

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(BgDark)
    ) {
        if (isHumanVerificationActive) {
            // High-impact Bold RED Top Banner when human verification is active
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(Brush.horizontalGradient(listOf(alertRed, alertRedDark)))
                    .statusBarsPadding()
                    .padding(horizontal = 16.dp, vertical = 14.dp),
                horizontalAlignment = Alignment.CenterHorizontally
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = if (isVerifyingProgress) "VERIFYING... RELOADING AD" else "HUMAN VERIFICATION REQUIRED",
                        color = Color.White,
                        fontSize = 15.5.sp,
                        fontWeight = FontWeight.Black,
                        letterSpacing = 0.5.sp,
                        modifier = Modifier.weight(1f)
                    )
                    Spacer(modifier = Modifier.width(8.dp))
                    Surface(
                        shape = RoundedCornerShape(16.dp),
                        color = Color(0xFF5A0010),
                        border = BorderStroke(1.5.dp, alertYellow)
                    ) {
                        Text(
                            text = if (isVerifyingProgress) "WAIT..." else "PAUSED",
                            color = alertYellow,
                            fontSize = 11.5.sp,
                            fontWeight = FontWeight.Black,
                            letterSpacing = 0.6.sp,
                            modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp)
                        )
                    }
                }
                Spacer(modifier = Modifier.height(6.dp))
                Text(
                    text = if (isVerifyingProgress) {
                        "Verification detected! Reloading sponsor ad automatically..."
                    } else {
                        "Timer is paused! Please complete the human verification below so the ad can load and unlock your video."
                    },
                    color = Color.White,
                    fontSize = 13.sp,
                    fontWeight = FontWeight.Bold,
                    lineHeight = 17.sp,
                    textAlign = TextAlign.Start,
                    modifier = Modifier.fillMaxWidth()
                )
                if (!isVerifyingProgress) {
                    Spacer(modifier = Modifier.height(8.dp))
                    Surface(
                        shape = RoundedCornerShape(20.dp),
                        color = Color(0xFF5A0010),
                        border = BorderStroke(1.5.dp, alertYellow)
                    ) {
                        Text(
                            text = "↓  TAP VERIFY IN THE BOX BELOW  ↓",
                            color = alertYellow,
                            fontSize = 12.sp,
                            fontWeight = FontWeight.Black,
                            letterSpacing = 0.6.sp,
                            modifier = Modifier.padding(horizontal = 16.dp, vertical = 6.dp)
                        )
                    }
                }
            }
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(3.dp)
                    .background(alertYellow)
            )
        } else {
            // Frosted Glassmorphism Sponsor Header with Smooth Countdown Progress Bar
            val totalSecs = (if (hasClicked) durationClicked else durationNoClick).coerceAtLeast(1)
            val progressFrac by animateFloatAsState(
                targetValue = (1f - (secondsRemaining.toFloat() / totalSecs.toFloat())).coerceIn(0f, 1f),
                animationSpec = tween(450, easing = FastOutSlowInEasing),
                label = "sponsorProgress"
            )
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .glassHeaderBar(accentColor = if (hasClicked || isComplete) AccentEmerald else AccentPink)
            ) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .statusBarsPadding()
                        .padding(horizontal = 16.dp, vertical = 11.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.weight(1f)) {
                        Box(
                            modifier = Modifier
                                .size(34.dp)
                                .clip(CircleShape)
                                .background(
                                    Brush.linearGradient(
                                        if (hasClicked || isComplete) listOf(AccentEmerald.copy(alpha = 0.25f), AccentCyan.copy(alpha = 0.15f))
                                        else listOf(AccentPink.copy(alpha = 0.28f), AccentGold.copy(alpha = 0.14f))
                                    )
                                )
                                .border(1.dp, Color.White.copy(alpha = 0.24f), CircleShape),
                            contentAlignment = Alignment.Center
                        ) {
                            Text(
                                text = if (hasClicked) "⚡" else "💖",
                                fontSize = 16.sp
                            )
                        }
                        Spacer(modifier = Modifier.width(10.dp))
                        Column {
                            Text(
                                text = "NXLY Stream • Sponsor Center",
                                color = Color.White,
                                fontSize = 13.5.sp,
                                fontWeight = FontWeight.ExtraBold
                            )
                            Text(
                                text = when {
                                    isComplete -> "Unlocked! Returning to stream..."
                                    hasClicked -> "✅ Offer opened! Finishing in ${secondsRemaining}s..."
                                    else -> "💡 Tap any offer below to unlock in ${durationClicked}s"
                                },
                                color = when {
                                    isComplete || hasClicked -> AccentEmerald
                                    else -> TextSecondary
                                },
                                fontSize = 11.sp
                            )
                        }
                    }

                    // Glowing frosted countdown timer capsule
                    val badgeColor = when {
                        isComplete || hasClicked -> AccentEmerald
                        else -> AccentPink
                    }

                    Box(
                        modifier = Modifier
                            .clip(RoundedCornerShape(50))
                            .border(
                                1.1.dp,
                                badgeColor.copy(alpha = glowAlpha),
                                RoundedCornerShape(50)
                            )
                            .background(
                                badgeColor.copy(alpha = 0.18f),
                                RoundedCornerShape(50)
                            )
                            .padding(horizontal = 13.dp, vertical = 6.dp),
                        contentAlignment = Alignment.Center
                    ) {
                        Text(
                            text = when {
                                isComplete -> "✅ Done!"
                                hasClicked -> "⚡ ${secondsRemaining}s"
                                else -> "⏳ ${secondsRemaining}s"
                            },
                            color = badgeColor,
                            fontSize = 13.sp,
                            fontWeight = FontWeight.Black
                        )
                    }
                }

                // Thin glowing progress track
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(2.5.dp)
                        .background(Color.White.copy(alpha = 0.08f))
                ) {
                    Box(
                        modifier = Modifier
                            .fillMaxHeight()
                            .fillMaxWidth(fraction = progressFrac)
                            .background(
                                Brush.horizontalGradient(
                                    if (hasClicked || isComplete) listOf(AccentEmerald, AccentCyan)
                                    else listOf(AccentPink, AccentGold)
                                )
                            )
                    )
                }
            }
        }

        // High-CPM Native WebView: Genuine UA, 1st+3rd-party Cookies, Rich Video Ads, Native Tap Detection & Clean Offer Window Routing
        AndroidView(
            factory = { context ->
                try {
                WebView(context).apply {
                    layoutParams = ViewGroup.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        ViewGroup.LayoutParams.MATCH_PARENT
                    )

                    // Enable 1st & 3rd party cookies for RTB bidding & offer conversion attribution (critical for High CPM)
                    try {
                        val cm = CookieManager.getInstance()
                        cm.setAcceptCookie(true)
                        cm.setAcceptThirdPartyCookies(this, true)
                    } catch (_: Throwable) {}

                    settings.apply {
                        javaScriptEnabled = true
                        domStorageEnabled = true
                        loadsImagesAutomatically = true
                        useWideViewPort = true
                        loadWithOverviewMode = true
                        mixedContentMode = WebSettings.MIXED_CONTENT_ALWAYS_ALLOW
                        mediaPlaybackRequiresUserGesture = false
                        cacheMode = WebSettings.LOAD_DEFAULT
                        setSupportMultipleWindows(true)
                        javaScriptCanOpenWindowsAutomatically = true
                        // Do NOT hardcode fake Chrome/124 UA — genuine native WebView UA matches real TLS/Client Hints!
                    }

                    // Native touch tap detector (no suspicious window.AndroidBridge JS injection into ad DOM!)
                    var downX = 0f
                    var downY = 0f
                    var downTime = 0L
                    setOnTouchListener { _, ev ->
                        when (ev.actionMasked) {
                            MotionEvent.ACTION_DOWN -> {
                                downX = ev.x
                                downY = ev.y
                                downTime = System.currentTimeMillis()
                            }
                            MotionEvent.ACTION_UP -> {
                                val dist = abs(ev.x - downX) + abs(ev.y - downY)
                                val elapsed = System.currentTimeMillis() - downTime
                                if (dist < 28f && elapsed in 25L..600L && !isHumanVerificationActive) {
                                    registerClick()
                                }
                            }
                        }
                        false // Always pass touch unmodified to WebView
                    }

                    var pageLoadTime = System.currentTimeMillis()

                    webViewClient = object : WebViewClient() {
                        private fun handleUrl(view: WebView?, url: String, hasGesture: Boolean): Boolean {
                            if (hasGesture && !isHumanVerificationActive) {
                                registerClick()
                            }

                            if (url.startsWith("http://") || url.startsWith("https://")) {
                                return false // Let WebView load HTTP/HTTPS normally
                            }

                            // Non-http schemes (market://, intent://) indicate store or external offer action
                            if (!isHumanVerificationActive && (hasGesture || (System.currentTimeMillis() - pageLoadTime > 2500L))) {
                                registerClick()
                            }

                            try {
                                val intent = if (url.startsWith("intent://")) {
                                    Intent.parseUri(url, Intent.URI_INTENT_SCHEME)
                                } else {
                                    Intent(Intent.ACTION_VIEW, Uri.parse(url))
                                }
                                intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                                view?.context?.startActivity(intent)
                                return true
                            } catch (_: Exception) {
                                try {
                                    if (url.startsWith("intent://")) {
                                        val parsedIntent = Intent.parseUri(url, Intent.URI_INTENT_SCHEME)
                                        val fallbackUrl = parsedIntent.getStringExtra("browser_fallback_url")
                                        if (!fallbackUrl.isNullOrBlank()) {
                                            view?.loadUrl(fallbackUrl)
                                            return true
                                        }
                                    } else if (url.startsWith("market://details?id=")) {
                                        val pkgName = url.substringAfter("market://details?id=").substringBefore("&")
                                        view?.loadUrl("https://play.google.com/store/apps/details?id=$pkgName")
                                        return true
                                    }
                                } catch (_: Exception) {}
                            }
                            return true
                        }

                        override fun onPageStarted(view: WebView?, url: String?, favicon: android.graphics.Bitmap?) {
                            super.onPageStarted(view, url, favicon)
                            pageLoadTime = System.currentTimeMillis()
                        }

                        override fun onPageFinished(view: WebView?, url: String?) {
                            super.onPageFinished(view, url)
                            try { CookieManager.getInstance().flush() } catch (_: Throwable) {}
                            inspectWebViewForVerification(view)
                        }

                        override fun shouldOverrideUrlLoading(view: WebView?, request: WebResourceRequest?): Boolean {
                            val target = request?.url?.toString() ?: return false
                            val hasGesture = request.hasGesture()
                            return handleUrl(view, target, hasGesture)
                        }

                        @Deprecated("Deprecated in Java")
                        override fun shouldOverrideUrlLoading(view: WebView?, url: String?): Boolean {
                            if (url.isNullOrBlank()) return false
                            return handleUrl(view, url, false)
                        }

                        override fun onReceivedError(view: WebView?, errorCode: Int, description: String?, failingUrl: String?) {
                            if (failingUrl?.startsWith("market://") == true || failingUrl?.startsWith("intent://") == true) {
                                return
                            }
                            super.onReceivedError(view, errorCode, description, failingUrl)
                        }

                        override fun onRenderProcessGone(view: WebView?, detail: RenderProcessGoneDetail?): Boolean {
                            try {
                                (view?.parent as? ViewGroup)?.removeView(view)
                                view?.destroy()
                            } catch (_: Throwable) {}
                            activeWebView = null
                            isHumanVerificationActive = false
                            return true
                        }
                    }

                    // Route genuine user-gesture window.open / target="_blank" offer clicks cleanly so advertiser landing pages actually load!
                    val parentWebView = this
                    webChromeClient = object : WebChromeClient() {
                        override fun onCreateWindow(
                            view: WebView?,
                            isDialog: Boolean,
                            isUserGesture: Boolean,
                            resultMsg: android.os.Message?
                        ): Boolean {
                            if (!isUserGesture) return false
                            if (!isHumanVerificationActive) {
                                registerClick()
                            }
                            val transport = resultMsg?.obj as? WebView.WebViewTransport ?: return false
                            val tempWebView = WebView(context).apply {
                                webViewClient = object : WebViewClient() {
                                    override fun shouldOverrideUrlLoading(v: WebView?, req: WebResourceRequest?): Boolean {
                                        val nextUrl = req?.url?.toString() ?: return true
                                        if (nextUrl.startsWith("http://") || nextUrl.startsWith("https://")) {
                                            parentWebView.loadUrl(nextUrl)
                                        }
                                        try { v?.destroy() } catch (_: Throwable) {}
                                        return true
                                    }
                                    override fun onPageStarted(v: WebView?, u: String?, fav: android.graphics.Bitmap?) {
                                        if (!u.isNullOrBlank() && (u.startsWith("http://") || u.startsWith("https://"))) {
                                            parentWebView.loadUrl(u)
                                        }
                                        try { v?.stopLoading(); v?.destroy() } catch (_: Throwable) {}
                                    }
                                }
                            }
                            transport.webView = tempWebView
                            resultMsg.sendToTarget()
                            return true
                        }
                    }

                    activeWebView = this
                    onBindWebView(this)
                    loadUrl(targetUrl)
                }
                } catch (_: Throwable) {
                    android.view.View(context)
                }
            },
            modifier = Modifier
                .fillMaxWidth()
                .weight(1f)
                .then(if (isHumanVerificationActive) Modifier.border(3.dp, alertRed) else Modifier)
        )
    }
}
