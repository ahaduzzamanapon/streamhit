package com.streamhit.app.ui.components

import android.annotation.SuppressLint
import android.view.ViewGroup
import android.webkit.CookieManager
import android.webkit.JsPromptResult
import android.webkit.JsResult
import android.webkit.RenderProcessGoneDetail
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import com.streamhit.app.ui.theme.AccentCyan
import com.streamhit.app.ui.theme.AccentEmerald
import com.streamhit.app.ui.theme.TextMuted
import kotlinx.coroutines.delay
import kotlin.random.Random

private val AlertRed = Color(0xFFFF1E3C)
private val AlertRedDark = Color(0xFFB80024)
private val AlertYellow = Color(0xFFFFE600)

// Mutes all audio/video inside the inline ad WebView (existing + dynamically injected + Web Audio API)
internal const val MUTE_ALL_MEDIA_JS = """
(function() {
  try {
    function muteEl(el) {
      if (!el) return;
      try {
        el.muted = true;
        el.defaultMuted = true;
        el.volume = 0;
        if (el.tagName === 'AUDIO') {
          el.pause();
        }
      } catch (e) {}
    }

    function muteDoc(doc) {
      if (!doc || !doc.querySelectorAll) return;
      var media = doc.querySelectorAll('audio, video');
      for (var i = 0; i < media.length; i++) {
        muteEl(media[i]);
      }
      var frames = doc.querySelectorAll('iframe');
      for (var j = 0; j < frames.length; j++) {
        try {
          if (frames[j].contentDocument) muteDoc(frames[j].contentDocument);
        } catch (e) {}
      }
    }

    if (!window.__nxlyMutedPatched) {
      window.__nxlyMutedPatched = true;

      if (window.HTMLMediaElement && HTMLMediaElement.prototype.play) {
        var origPlay = HTMLMediaElement.prototype.play;
        HTMLMediaElement.prototype.play = function() {
          muteEl(this);
          if (this.tagName === 'AUDIO') {
            return Promise.resolve();
          }
          return origPlay.apply(this, arguments);
        };
      }

      var AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (AudioCtx && AudioCtx.prototype) {
        var origResume = AudioCtx.prototype.resume;
        AudioCtx.prototype.resume = function() {
          try { if (this.suspend) this.suspend(); } catch (e) {}
          return Promise.resolve();
        };
        if (AudioCtx.prototype.createGain) {
          var origCreateGain = AudioCtx.prototype.createGain;
          AudioCtx.prototype.createGain = function() {
            var g = origCreateGain.apply(this, arguments);
            try { g.gain.value = 0; } catch (e) {}
            return g;
          };
        }
      }

      try {
        var root = document.documentElement || document.body;
        if (root && window.MutationObserver) {
          var obs = new MutationObserver(function() { muteDoc(document); });
          obs.observe(root, { childList: true, subtree: true });
        }
      } catch (e) {}
    }

    muteDoc(document);
  } catch (e) {}
})();
"""

// Inspects visible DOM state for human-verification interstitials (e.g., AdEx "Verify you are human",
// Cloudflare, reCAPTCHA/hCaptcha) without clicking, solving, or bypassing anything:
//   "0"         -> Normal ad page (no human verification active)
//   "CHALLENGE" -> Human verification screen is visible and waiting for the human user to tap Verify
//   "VERIFYING" -> Human user tapped Verify (e.g., AdEx shows "✓ Verifying") — wait briefly then reload
//   "VERIFIED"  -> Human verification shows completed/verified — reload fresh ad & resume playback
internal const val HUMAN_VERIFICATION_STATE_JS = """
(function() {
  try {
    var href = (window.location.href || '').toLowerCase();
    var title = (document.title || '').toLowerCase();
    var bodyText = ((document.body && document.body.innerText) ? document.body.innerText : '').toLowerCase();
    var combined = title + ' ' + bodyText;

    var challengePhrases = [
      'verify you are human',
      'protected by adex',
      'adex is an online traffic quality check',
      'confirm that you are not a robot',
      'verify that you are not a robot',
      'please check the box to confirm',
      'check the box to confirm',
      'please verify you are a human',
      'human verification',
      'complete the security check',
      'checking if the site connection is secure',
      'just a moment...'
    ];

    var hasChallenge = false;
    for (var i = 0; i < challengePhrases.length; i++) {
      if (combined.indexOf(challengePhrases[i]) !== -1) {
        hasChallenge = true;
        break;
      }
    }

    if (
      !hasChallenge && (
        href.indexOf('adex.com') !== -1 ||
        href.indexOf('challenges.cloudflare.com') !== -1 ||
        href.indexOf('/cdn-cgi/challenge') !== -1
      )
    ) {
      hasChallenge = true;
    }

    if (!hasChallenge) {
      var frames = document.querySelectorAll('iframe');
      for (var j = 0; j < frames.length; j++) {
        var f = frames[j];
        var src = (f.getAttribute('src') || '').toLowerCase();
        var r = f.getBoundingClientRect();
        if (r.width >= 140 && r.height >= 55) {
          if (
            src.indexOf('adex.com') !== -1 ||
            src.indexOf('challenges.cloudflare.com') !== -1 ||
            src.indexOf('hcaptcha.com/captcha') !== -1 ||
            src.indexOf('recaptcha/api2/anchor') !== -1 ||
            src.indexOf('recaptcha/api2/bframe') !== -1
          ) {
            hasChallenge = true;
            break;
          }
        }
      }
    }

    if (!hasChallenge) return '0';

    // Check if the real human user already completed or triggered verification on this screen
    if (
      combined.indexOf('verification successful') !== -1 ||
      combined.indexOf('verification complete') !== -1 ||
      combined.indexOf('you are verified') !== -1 ||
      combined.indexOf('human verified') !== -1 ||
      /\bverified\b/.test(bodyText)
    ) {
      return 'VERIFIED';
    }

    if (
      /\bverifying\b/.test(bodyText) ||
      document.querySelector('input[type="checkbox"]:checked') !== null ||
      document.querySelector('[aria-checked="true"]') !== null
    ) {
      return 'VERIFYING';
    }

    return 'CHALLENGE';
  } catch (e) {
    return '0';
  }
})();
"""

/**
 * Strictly sandboxed, crash-proof inline Ad WebView for Portrait Player & Details Screen:
 * - Auto-rotates randomly across admin-configured URLs every [refreshSeconds] (default 20s)
 * - Freezes auto-rotation and notifies [onHumanVerificationChanged] whenever an ad network displays
 *   a "Verify you are human" check (e.g., AdEx / CAPTCHA) so the user can complete it directly
 * - Once the user completes verification, reloads the WebView to a fresh sponsor URL so it never
 *   stays stuck on the verification screen, and automatically resumes video playback
 * - Blocks ALL external app launches, Play Store / Galaxy Store redirects, intent://, market://, popups, downloads & JS dialogs
 * - Safe against missing/updating Android System WebView and Chromium renderer crashes (handles onRenderProcessGone)
 */
@SuppressLint("SetJavaScriptEnabled")
@Composable
fun SandboxedAdWebView(
    urls: List<String>,
    refreshSeconds: Int = 20,
    modifier: Modifier = Modifier,
    headerLabel: String = "Sponsored",
    onHumanVerificationChanged: (Boolean) -> Unit = {}
) {
    if (urls.isEmpty()) return

    val safeIntervalSec = refreshSeconds.coerceIn(5, 300)
    var webViewFailed by remember { mutableStateOf(false) }
    var currentUrl by remember(urls) {
        mutableStateOf(urls[Random.nextInt(urls.size)])
    }
    var lastLoadedUrl by remember { mutableStateOf("") }
    var reloadNonce by remember { mutableIntStateOf(0) }

    var activeWebView by remember { mutableStateOf<WebView?>(null) }
    var isHumanVerificationActive by remember { mutableStateOf(false) }
    var isVerifyingProgress by remember { mutableStateOf(false) }
    var verifyingStartMs by remember { mutableLongStateOf(0L) }
    var consecutiveClearChecks by remember { mutableIntStateOf(0) }
    var verificationCooldownUntilMs by remember { mutableLongStateOf(0L) }
    val latestOnVerifyChanged by rememberUpdatedState(onHumanVerificationChanged)

    fun pickNextUrl(exclude: String): String {
        return if (urls.size == 1) {
            urls[0]
        } else {
            val candidates = urls.filter { it != exclude }
            val pool = if (candidates.isNotEmpty()) candidates else urls
            pool[Random.nextInt(pool.size)]
        }
    }

    fun finishVerificationAndReloadWebView() {
        isHumanVerificationActive = false
        isVerifyingProgress = false
        verifyingStartMs = 0L
        consecutiveClearChecks = 0
        // Short 2.5s cooldown so the old DOM isn't re-detected during the reload transition
        verificationCooldownUntilMs = System.currentTimeMillis() + 2500L
        latestOnVerifyChanged(false)

        // Reload WebView cleanly to a fresh sponsor URL so it does NOT stay stuck on the AdEx screen
        val nextUrl = pickNextUrl(currentUrl)
        currentUrl = nextUrl
        reloadNonce++
        activeWebView?.let { wv ->
            try {
                lastLoadedUrl = nextUrl
                wv.tag = reloadNonce
                wv.stopLoading()
                wv.loadUrl(nextUrl)
            } catch (_: Throwable) {}
        }
    }

    fun handleVerificationState(state: String) {
        val now = System.currentTimeMillis()
        if (now < verificationCooldownUntilMs) return

        when (state) {
            "CHALLENGE" -> {
                consecutiveClearChecks = 0
                isVerifyingProgress = false
                verifyingStartMs = 0L
                if (!isHumanVerificationActive) {
                    isHumanVerificationActive = true
                    latestOnVerifyChanged(true)
                }
            }
            "VERIFYING" -> {
                consecutiveClearChecks = 0
                if (!isHumanVerificationActive) {
                    isHumanVerificationActive = true
                    latestOnVerifyChanged(true)
                }
                if (!isVerifyingProgress) {
                    isVerifyingProgress = true
                    verifyingStartMs = now
                } else if (verifyingStartMs > 0L && (now - verifyingStartMs) >= 3500L) {
                    // User ticked Verify and AdEx finished/stalled on "✓ Verifying": reload fresh ad & resume!
                    finishVerificationAndReloadWebView()
                }
            }
            "VERIFIED" -> {
                consecutiveClearChecks = 0
                if (isHumanVerificationActive) {
                    if (!isVerifyingProgress) {
                        isVerifyingProgress = true
                        verifyingStartMs = now
                    } else if (verifyingStartMs > 0L && (now - verifyingStartMs) >= 1200L) {
                        // Verification confirmed complete: reload fresh ad & resume playback!
                        finishVerificationAndReloadWebView()
                    }
                }
            }
            else -> {
                // "0": Normal page (no verification screen present)
                if (isHumanVerificationActive) {
                    consecutiveClearChecks++
                    if (consecutiveClearChecks >= 2) {
                        finishVerificationAndReloadWebView()
                    }
                }
            }
        }
    }

    fun muteWebViewAudio(wv: WebView?) {
        if (wv == null || webViewFailed) return
        try {
            wv.evaluateJavascript(MUTE_ALL_MEDIA_JS, null)
        } catch (_: Throwable) {}
    }

    fun inspectWebViewForVerification(wv: WebView?) {
        if (wv == null || webViewFailed) return
        if (System.currentTimeMillis() < verificationCooldownUntilMs) return
        try {
            wv.evaluateJavascript(HUMAN_VERIFICATION_STATE_JS) { rawResult ->
                val state = rawResult?.trim()?.replace("\"", "") ?: "0"
                handleVerificationState(state)
            }
        } catch (_: Throwable) {}
    }

    // Clear verification pause state if this composable leaves the screen
    DisposableEffect(Unit) {
        onDispose {
            latestOnVerifyChanged(false)
        }
    }

    // Auto-rotate randomly every [safeIntervalSec] seconds — PAUSED while human verification is active
    LaunchedEffect(urls, safeIntervalSec) {
        if (urls.isEmpty()) return@LaunchedEffect
        var elapsedSec = 0
        while (true) {
            delay(1000L)
            if (isHumanVerificationActive) {
                continue
            }
            elapsedSec++
            if (elapsedSec >= safeIntervalSec) {
                elapsedSec = 0
                val nextUrl = pickNextUrl(currentUrl)
                currentUrl = nextUrl
                reloadNonce++
            }
        }
    }

    // Periodically inspect visible DOM every 800ms to keep ads muted and detect verification arrival & completion
    LaunchedEffect(activeWebView, webViewFailed) {
        val wv = activeWebView ?: return@LaunchedEffect
        while (!webViewFailed) {
            delay(800L)
            muteWebViewAudio(wv)
            inspectWebViewForVerification(wv)
        }
    }

    if (webViewFailed) return

    Surface(
        shape = RoundedCornerShape(14.dp),
        color = Color(0xFF0A0E17),
        border = if (isHumanVerificationActive) {
            BorderStroke(3.dp, AlertRed)
        } else {
            BorderStroke(
                width = 1.dp,
                brush = Brush.horizontalGradient(
                    listOf(
                        AccentEmerald.copy(alpha = 0.30f),
                        AccentCyan.copy(alpha = 0.25f),
                        Color.White.copy(alpha = 0.08f)
                    )
                )
            )
        },
        modifier = modifier.clip(RoundedCornerShape(14.dp))
    ) {
        Column(modifier = Modifier.fillMaxSize()) {
            if (isHumanVerificationActive) {
                // High-impact Bold RED Banner right above the verification box
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .background(
                            Brush.horizontalGradient(
                                listOf(AlertRed, AlertRedDark)
                            )
                        )
                        .padding(horizontal = 12.dp, vertical = 10.dp),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = if (isVerifyingProgress) "VERIFYING... RELOADING AD" else "HUMAN VERIFICATION REQUIRED",
                        color = Color.White,
                        fontSize = 14.sp,
                        fontWeight = FontWeight.Black,
                        letterSpacing = 0.5.sp
                    )
                    Box(
                        modifier = Modifier
                            .background(Color(0xFF5A0010), RoundedCornerShape(6.dp))
                            .padding(horizontal = 8.dp, vertical = 3.dp)
                    ) {
                        Text(
                            text = if (isVerifyingProgress) "PLEASE WAIT" else "TAP BELOW ↓",
                            color = AlertYellow,
                            fontSize = 10.5.sp,
                            fontWeight = FontWeight.Black,
                            letterSpacing = 0.6.sp
                        )
                    }
                }
            } else {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .background(Color(0xFF0E1422))
                        .padding(horizontal = 12.dp, vertical = 5.dp),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = headerLabel,
                        color = TextMuted,
                        fontSize = 10.5.sp,
                        fontWeight = FontWeight.SemiBold
                    )
                    Box(
                        modifier = Modifier
                            .background(AccentEmerald.copy(alpha = 0.14f), RoundedCornerShape(4.dp))
                            .padding(horizontal = 6.dp, vertical = 1.dp)
                    ) {
                        Text(
                            text = "AD",
                            color = AccentEmerald,
                            fontSize = 9.sp,
                            fontWeight = FontWeight.Black,
                            letterSpacing = 0.5.sp
                        )
                    }
                }
            }

            AndroidView(
                factory = { ctx ->
                    try {
                        WebView(ctx).apply {
                            layoutParams = ViewGroup.LayoutParams(
                                ViewGroup.LayoutParams.MATCH_PARENT,
                                ViewGroup.LayoutParams.MATCH_PARENT
                            )
                            setBackgroundColor(android.graphics.Color.parseColor("#0A0E17"))
                            // Enable 1st + 3rd party cookies so RTB bidders & attribution work properly for higher CPM
                            try {
                                val cm = CookieManager.getInstance()
                                cm.setAcceptCookie(true)
                                cm.setAcceptThirdPartyCookies(this, true)
                            } catch (_: Throwable) {}

                            settings.apply {
                                javaScriptEnabled = true
                                domStorageEnabled = true
                                loadsImagesAutomatically = true
                                mixedContentMode = WebSettings.MIXED_CONTENT_ALWAYS_ALLOW
                                useWideViewPort = true
                                loadWithOverviewMode = true
                                mediaPlaybackRequiresUserGesture = true
                                javaScriptCanOpenWindowsAutomatically = false
                                setSupportMultipleWindows(true)
                                cacheMode = WebSettings.LOAD_DEFAULT
                            }

                            // Block any silent APK/file downloads
                            setDownloadListener { _, _, _, _, _ -> }

                            // Allow genuine user-gesture HTTP/HTTPS offer clicks inside WebView; block auto popups & JS dialogs
                            val parentWebView = this
                            webChromeClient = object : WebChromeClient() {
                                override fun onCreateWindow(
                                    view: WebView?,
                                    isDialog: Boolean,
                                    isUserGesture: Boolean,
                                    resultMsg: android.os.Message?
                                ): Boolean {
                                    if (!isUserGesture) return false
                                    val transport = resultMsg?.obj as? WebView.WebViewTransport ?: return false
                                    val tempWv = WebView(ctx).apply {
                                        webViewClient = object : WebViewClient() {
                                            private fun isSafeOfferUrl(u: String?): Boolean {
                                                if (u.isNullOrBlank()) return false
                                                val low = u.lowercase()
                                                if (!low.startsWith("http://") && !low.startsWith("https://")) return false
                                                if (low.contains("play.google.com/store") || low.contains("onelink.me") || low.contains(".app.link") || low.endsWith(".apk")) return false
                                                return true
                                            }
                                            override fun shouldOverrideUrlLoading(v: WebView?, req: WebResourceRequest?): Boolean {
                                                val next = req?.url?.toString()
                                                if (isSafeOfferUrl(next) && next != null) {
                                                    parentWebView.loadUrl(next)
                                                }
                                                try { v?.destroy() } catch (_: Throwable) {}
                                                return true
                                            }
                                            override fun onPageStarted(v: WebView?, u: String?, fav: android.graphics.Bitmap?) {
                                                if (isSafeOfferUrl(u) && u != null) {
                                                    parentWebView.loadUrl(u)
                                                }
                                                try { v?.stopLoading(); v?.destroy() } catch (_: Throwable) {}
                                            }
                                        }
                                    }
                                    transport.webView = tempWv
                                    resultMsg.sendToTarget()
                                    return true
                                }

                                override fun onJsAlert(view: WebView?, url: String?, message: String?, result: JsResult?): Boolean {
                                    result?.cancel()
                                    return true
                                }

                                override fun onJsConfirm(view: WebView?, url: String?, message: String?, result: JsResult?): Boolean {
                                    result?.cancel()
                                    return true
                                }

                                override fun onJsPrompt(
                                    view: WebView?,
                                    url: String?,
                                    message: String?,
                                    defaultValue: String?,
                                    result: JsPromptResult?
                                ): Boolean {
                                    result?.cancel()
                                    return true
                                }

                                override fun onJsBeforeUnload(view: WebView?, url: String?, message: String?, result: JsResult?): Boolean {
                                    result?.cancel()
                                    return true
                                }
                            }

                            // Strict URL sandbox + renderer crash protection + verification check
                            webViewClient = object : WebViewClient() {
                                private fun isBlockedExternalNavigation(rawUrl: String?, uri: android.net.Uri?): Boolean {
                                    val urlLower = (rawUrl ?: "").trim().lowercase()
                                    val scheme = uri?.scheme?.lowercase() ?: ""
                                    val host = uri?.host?.lowercase() ?: ""

                                    // Block every non-http(s) URI scheme (intent://, market://, play://, tel:, tg:, whatsapp:, etc.)
                                    if (scheme != "http" && scheme != "https") return true

                                    // Block Play Store, Galaxy Store, App Store, and deep-link gateways
                                    if (
                                        host == "play.google.com" ||
                                        host.endsWith(".play.google.com") ||
                                        host == "market.android.com" ||
                                        host == "play.app.goo.gl" ||
                                        host == "apps.apple.com" ||
                                        host == "itunes.apple.com" ||
                                        host.endsWith(".app.link") ||
                                        host.endsWith(".onelink.me") ||
                                        host == "onelink.me" ||
                                        host.contains("galaxystore") ||
                                        host.contains("appgallery") ||
                                        urlLower.contains("play.google.com/store") ||
                                        urlLower.contains("market://") ||
                                        urlLower.contains("intent://") ||
                                        urlLower.endsWith(".apk")
                                    ) {
                                        return true
                                    }
                                    return false
                                }

                                override fun shouldOverrideUrlLoading(view: WebView?, request: WebResourceRequest?): Boolean {
                                    val uri = request?.url
                                    val raw = uri?.toString()
                                    return isBlockedExternalNavigation(raw, uri)
                                }

                                @Deprecated("Deprecated in Java")
                                override fun shouldOverrideUrlLoading(view: WebView?, url: String?): Boolean {
                                    val uri = try { android.net.Uri.parse(url ?: "") } catch (_: Exception) { null }
                                    return isBlockedExternalNavigation(url, uri)
                                }

                                override fun onPageStarted(view: WebView?, url: String?, favicon: android.graphics.Bitmap?) {
                                    super.onPageStarted(view, url, favicon)
                                    muteWebViewAudio(view)
                                }

                                override fun onPageFinished(view: WebView?, url: String?) {
                                    super.onPageFinished(view, url)
                                    try { CookieManager.getInstance().flush() } catch (_: Throwable) {}
                                    muteWebViewAudio(view)
                                    inspectWebViewForVerification(view)
                                }

                                override fun onRenderProcessGone(view: WebView?, detail: RenderProcessGoneDetail?): Boolean {
                                    // Swallow renderer crash so Android NEVER kills the entire app!
                                    try {
                                        (view?.parent as? ViewGroup)?.removeView(view)
                                        view?.destroy()
                                    } catch (_: Throwable) {}
                                    activeWebView = null
                                    webViewFailed = true
                                    isHumanVerificationActive = false
                                    latestOnVerifyChanged(false)
                                    return true
                                }
                            }

                            activeWebView = this
                            lastLoadedUrl = currentUrl
                            loadUrl(currentUrl)
                        }
                    } catch (_: Throwable) {
                        webViewFailed = true
                        android.view.View(ctx)
                    }
                },
                update = { view ->
                    if (view is WebView && !webViewFailed) {
                        if (activeWebView !== view) activeWebView = view
                        val target = currentUrl
                        val tagNonce = (view.tag as? Int) ?: -1
                        if (!isHumanVerificationActive && target.isNotBlank() && (target != lastLoadedUrl || tagNonce != reloadNonce)) {
                            lastLoadedUrl = target
                            view.tag = reloadNonce
                            try {
                                view.stopLoading()
                                view.loadUrl(target)
                            } catch (_: Throwable) {}
                        }
                    }
                },
                onRelease = { view ->
                    if (view is WebView) {
                        if (activeWebView === view) activeWebView = null
                        try {
                            view.stopLoading()
                            view.loadUrl("about:blank")
                            view.clearHistory()
                            view.removeAllViews()
                            view.destroy()
                        } catch (_: Throwable) {}
                    }
                },
                modifier = Modifier
                    .fillMaxWidth()
                    .weight(1f)
            )
        }
    }
}
