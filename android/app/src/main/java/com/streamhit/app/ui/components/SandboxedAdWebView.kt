package com.streamhit.app.ui.components

import android.annotation.SuppressLint
import android.os.Build
import android.view.ViewGroup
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

/**
 * Strictly sandboxed, crash-proof inline Ad WebView for Portrait Player & Details Screen:
 * - Auto-rotates randomly across admin-configured URLs every [refreshSeconds] (default 20s)
 * - Blocks ALL external app launches, Play Store / Galaxy Store redirects, intent://, market://, popups, downloads & JS dialogs
 * - Safe against missing/updating Android System WebView and Chromium renderer crashes (handles onRenderProcessGone)
 * - Safe inside LazyColumn scroll recycling (creates/destroys per AndroidView lifecycle)
 */
@SuppressLint("SetJavaScriptEnabled")
@Composable
fun SandboxedAdWebView(
    urls: List<String>,
    refreshSeconds: Int = 20,
    modifier: Modifier = Modifier,
    headerLabel: String = "Sponsored"
) {
    if (urls.isEmpty()) return

    val safeIntervalSec = refreshSeconds.coerceIn(5, 300)
    var webViewFailed by remember { mutableStateOf(false) }
    var currentUrl by remember(urls) {
        mutableStateOf(urls[Random.nextInt(urls.size)])
    }
    var lastLoadedUrl by remember { mutableStateOf("") }
    var reloadNonce by remember { mutableIntStateOf(0) }

    // Auto-rotate randomly every [safeIntervalSec] seconds (default 20s)
    LaunchedEffect(urls, safeIntervalSec) {
        if (urls.isEmpty()) return@LaunchedEffect
        var lastUrl = currentUrl
        while (true) {
            delay(safeIntervalSec * 1000L)
            val nextUrl = if (urls.size == 1) {
                urls[0]
            } else {
                val candidates = urls.filter { it != lastUrl }
                val pool = if (candidates.isNotEmpty()) candidates else urls
                pool[Random.nextInt(pool.size)]
            }
            lastUrl = nextUrl
            currentUrl = nextUrl
            reloadNonce++
        }
    }

    if (webViewFailed) return

    Surface(
        shape = RoundedCornerShape(14.dp),
        color = Color(0xFF0A0E17),
        border = BorderStroke(
            width = 1.dp,
            brush = Brush.horizontalGradient(
                listOf(
                    AccentEmerald.copy(alpha = 0.30f),
                    AccentCyan.copy(alpha = 0.25f),
                    Color.White.copy(alpha = 0.08f)
                )
            )
        ),
        modifier = modifier.clip(RoundedCornerShape(14.dp))
    ) {
        Column(modifier = Modifier.fillMaxSize()) {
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

            AndroidView(
                factory = { ctx ->
                    try {
                        WebView(ctx).apply {
                            layoutParams = ViewGroup.LayoutParams(
                                ViewGroup.LayoutParams.MATCH_PARENT,
                                ViewGroup.LayoutParams.MATCH_PARENT
                            )
                            setBackgroundColor(android.graphics.Color.parseColor("#0A0E17"))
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

                            // Block popups, new windows, and JS alert/confirm/prompt dialogs
                            webChromeClient = object : WebChromeClient() {
                                override fun onCreateWindow(
                                    view: WebView?,
                                    isDialog: Boolean,
                                    isUserGesture: Boolean,
                                    resultMsg: android.os.Message?
                                ): Boolean = false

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

                            // Strict URL sandbox + renderer crash protection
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

                                override fun onRenderProcessGone(view: WebView?, detail: RenderProcessGoneDetail?): Boolean {
                                    // Swallow renderer crash so Android NEVER kills the entire app!
                                    try {
                                        (view?.parent as? ViewGroup)?.removeView(view)
                                        view?.destroy()
                                    } catch (_: Throwable) {}
                                    webViewFailed = true
                                    return true
                                }
                            }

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
                        val target = currentUrl
                        val tagNonce = (view.tag as? Int) ?: -1
                        if (target.isNotBlank() && (target != lastLoadedUrl || tagNonce != reloadNonce)) {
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

