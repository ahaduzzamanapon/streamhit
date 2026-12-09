package com.streamhit.app.ui.player

import android.annotation.SuppressLint
import android.content.Context
import android.content.Intent
import android.view.GestureDetector
import android.view.MotionEvent
import android.view.View
import android.webkit.JsPromptResult
import android.webkit.JsResult
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.annotation.OptIn
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import coil.compose.AsyncImage
import com.streamhit.app.data.model.LiveSportItem
import androidx.media3.common.util.UnstableApi
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.ui.AspectRatioFrameLayout
import androidx.media3.ui.PlayerView
import com.streamhit.app.data.model.*
import com.streamhit.app.ui.theme.*
import com.streamhit.app.util.SponsorAdManager
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlin.math.abs
import kotlin.random.Random

@OptIn(UnstableApi::class)
@Composable
fun PortraitVideoPlayerBox(
    exoPlayer: ExoPlayer?,
    currentVideoTitle: String,
    showControls: Boolean,
    isBuffering: Boolean,
    loadingStatusText: String,
    isPlaying: Boolean,
    currentPosition: Long,
    totalDuration: Long,
    bufferedPosition: Long,
    bufferedAheadMs: Long,
    isFastForwarding2x: Boolean,
    onFastForward2xChange: (Boolean) -> Unit,
    playbackSpeed: Float,
    hasNextEpisode: Boolean,
    onPlayNextEpisode: () -> Unit,
    onEnterFullscreen: () -> Unit,
    onBack: () -> Unit,
    onEnterPip: () -> Unit,
    onTogglePlayPause: () -> Unit,
    onRewind10: () -> Unit,
    onForward10: () -> Unit,
    onSeekTo: (Long) -> Unit,
    gestureDetector: GestureDetector,
    isLiveStream: Boolean,
    channelNumber: Int = 0,
    onNextChannel: (() -> Unit)? = null,
    onPrevChannel: (() -> Unit)? = null,
    onSwitchLiveServer: ((Int) -> Unit)? = null,
    currentServerIndex: Int = 0,
    serverCount: Int = 0,
    audioSyncOffsetMs: Long = 0L,
    onOpenAudioSync: () -> Unit = {}
) {
    var initialTouchX by remember { mutableFloatStateOf(0f) }
    var initialTouchY by remember { mutableFloatStateOf(0f) }
    var isHorizontalScrub by remember { mutableStateOf(false) }
    var scrubStartPos by remember { mutableLongStateOf(0L) }
    var showSeekOverlay by remember { mutableStateOf(false) }
    var seekTargetTime by remember { mutableLongStateOf(0L) }
    var seekDeltaText by remember { mutableStateOf("") }

    val currentExoPlayer by rememberUpdatedState(exoPlayer)
    val currentPlaybackSpeed by rememberUpdatedState(playbackSpeed)
    val currentIsFastForwarding by rememberUpdatedState(isFastForwarding2x)
    val currentTotalDuration by rememberUpdatedState(totalDuration)

    Box(
        modifier = Modifier
            .fillMaxWidth()
            .aspectRatio(16f / 9f)
            .background(Color.Black)
    ) {
        AndroidView(
            factory = { ctx ->
                PlayerView(ctx).apply {
                    useController = false
                    this.resizeMode = AspectRatioFrameLayout.RESIZE_MODE_FIT
                    this.player = exoPlayer
                }
            },
            update = { view ->
                view.player = exoPlayer
            },
            modifier = Modifier.fillMaxSize()
        )

        // Touch & Gesture listener on portrait player (Supports 2X Hold, Taps, Swipe-to-Seek, and Double Tap Seek)
        AndroidView(
            factory = { ctx ->
                View(ctx)
            },
            update = { view ->
                view.setOnTouchListener { _, event ->
                    if (currentIsFastForwarding) {
                        isHorizontalScrub = false
                        showSeekOverlay = false
                        if (event.action == MotionEvent.ACTION_UP || event.action == MotionEvent.ACTION_CANCEL) {
                            onFastForward2xChange(false)
                            currentExoPlayer?.setPlaybackSpeed(currentPlaybackSpeed)
                        }
                        return@setOnTouchListener true
                    }

                    gestureDetector.onTouchEvent(event)

                    val displayMetrics = view.context.resources.displayMetrics
                    val widthPx = displayMetrics.widthPixels.toFloat()

                    when (event.action) {
                        MotionEvent.ACTION_DOWN -> {
                            initialTouchX = event.x
                            initialTouchY = event.y
                            isHorizontalScrub = false
                            scrubStartPos = currentExoPlayer?.currentPosition ?: 0L
                        }
                        MotionEvent.ACTION_MOVE -> {
                            val deltaX = event.x - initialTouchX
                            val deltaY = initialTouchY - event.y

                            if (!isHorizontalScrub && abs(deltaX) > 40 && abs(deltaX) > abs(deltaY) * 1.3f) {
                                isHorizontalScrub = true
                            }

                            if (isHorizontalScrub && widthPx > 0f) {
                                val duration = if (currentTotalDuration > 0L) currentTotalDuration else (currentExoPlayer?.duration ?: 0L)
                                val seekDeltaMs = ((deltaX / widthPx) * 90000f).toLong()
                                val target = (scrubStartPos + seekDeltaMs).coerceIn(0L, if (duration > 0L) duration else Long.MAX_VALUE)
                                seekTargetTime = target
                                seekDeltaText = if (seekDeltaMs >= 0) "+${seekDeltaMs / 1000}s" else "${seekDeltaMs / 1000}s"
                                showSeekOverlay = true
                            }
                        }
                        MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                            if (isHorizontalScrub && showSeekOverlay) {
                                currentExoPlayer?.seekTo(seekTargetTime)
                                onSeekTo(seekTargetTime)
                                showSeekOverlay = false
                                isHorizontalScrub = false
                            }
                            onFastForward2xChange(false)
                            currentExoPlayer?.setPlaybackSpeed(currentPlaybackSpeed)
                        }
                    }
                    true
                }
            },
            modifier = Modifier.fillMaxSize()
        )

        // Scrub Seeking Overlay (Portrait)
        if (showSeekOverlay) {
            Box(
                modifier = Modifier
                    .align(Alignment.Center)
                    .background(Color.Black.copy(alpha = 0.85f), RoundedCornerShape(16.dp))
                    .border(1.dp, AccentEmerald, RoundedCornerShape(16.dp))
                    .padding(horizontal = 20.dp, vertical = 12.dp),
                contentAlignment = Alignment.Center
            ) {
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    Text(
                        text = seekDeltaText,
                        color = AccentEmerald,
                        fontWeight = FontWeight.Bold,
                        fontSize = 20.sp
                    )
                    Spacer(modifier = Modifier.height(4.dp))
                    Text(
                        text = "${formatDuration(seekTargetTime)} / ${formatDuration(totalDuration)}",
                        color = Color.White,
                        fontSize = 12.sp
                    )
                }
            }
        }

        // 2X Speed Hold Indicator Badge (Portrait)
        if (isFastForwarding2x) {
            Box(
                modifier = Modifier
                    .align(Alignment.TopCenter)
                    .padding(top = 16.dp)
                    .background(Color.Black.copy(alpha = 0.85f), RoundedCornerShape(20.dp))
                    .border(1.dp, AccentEmerald, RoundedCornerShape(20.dp))
                    .padding(horizontal = 14.dp, vertical = 6.dp),
                contentAlignment = Alignment.Center
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(
                        imageVector = Icons.Default.FastForward,
                        contentDescription = null,
                        tint = AccentEmerald,
                        modifier = Modifier.size(16.dp)
                    )
                    Spacer(modifier = Modifier.width(6.dp))
                    Text(
                        text = "2X Speed >>",
                        color = Color.White,
                        fontWeight = FontWeight.Bold,
                        fontSize = 13.sp
                    )
                }
            }
        }

        // Next Episode Countdown card (Portrait)
        if (hasNextEpisode && totalDuration > 45000L && (totalDuration - currentPosition) in 1000L..35000L) {
            val remainingSecs = ((totalDuration - currentPosition) / 1000L).coerceAtLeast(1)
            Box(
                modifier = Modifier
                    .align(Alignment.BottomEnd)
                    .padding(end = 10.dp, bottom = 32.dp)
                    .background(Color.Black.copy(alpha = 0.85f), RoundedCornerShape(10.dp))
                    .border(1.dp, AccentEmerald, RoundedCornerShape(10.dp))
                    .clickable { onPlayNextEpisode() }
                    .padding(horizontal = 10.dp, vertical = 5.dp)
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column {
                        Text("Next Ep in ${remainingSecs}s", color = Color.White, fontSize = 10.sp, fontWeight = FontWeight.Bold)
                        Text("Play Now", color = AccentEmerald, fontSize = 9.sp)
                    }
                    Spacer(modifier = Modifier.width(4.dp))
                    Icon(Icons.Default.PlayArrow, contentDescription = null, tint = AccentEmerald, modifier = Modifier.size(14.dp))
                }
            }
        }

        // Always show buffer loader if buffering and controls hidden
        if (isBuffering && !showControls) {
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .background(Color.Black.copy(alpha = 0.35f)),
                contentAlignment = Alignment.Center
            ) {
                PlayerBufferingIndicator(
                    statusText = loadingStatusText,
                    isLarge = false
                )
            }
        }

        // Portrait Player Controls Overlay
        AnimatedVisibility(
            visible = showControls,
            enter = fadeIn(),
            exit = fadeOut()
        ) {
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .background(Color.Black.copy(alpha = 0.45f))
            ) {
                // Top Bar: Back, Title, PiP
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .align(Alignment.TopCenter)
                        .padding(horizontal = 8.dp, vertical = 4.dp),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.weight(1f)) {
                        IconButton(onClick = onBack, modifier = Modifier.size(30.dp)) {
                            Icon(Icons.Default.ArrowBack, contentDescription = "Back", tint = Color.White)
                        }
                        Spacer(modifier = Modifier.width(6.dp))
                        Text(
                            text = currentVideoTitle,
                            color = Color.White,
                            fontSize = 12.sp,
                            fontWeight = FontWeight.Bold,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                        if (isLiveStream && serverCount > 1) {
                            Spacer(modifier = Modifier.width(6.dp))
                            Surface(
                                shape = RoundedCornerShape(10.dp),
                                color = AccentEmerald.copy(alpha = 0.2f),
                                border = BorderStroke(0.8.dp, AccentEmerald),
                                modifier = Modifier.clickable {
                                    val nextSrv = (currentServerIndex + 1) % serverCount
                                    onSwitchLiveServer?.invoke(nextSrv)
                                }
                            ) {
                                Text(
                                    text = "⚡ S${currentServerIndex + 1}/$serverCount",
                                    color = AccentEmerald,
                                    fontSize = 9.5.sp,
                                    fontWeight = FontWeight.Bold,
                                    modifier = Modifier.padding(horizontal = 5.dp, vertical = 2.dp)
                                )
                            }
                        }
                    }

                    Row(verticalAlignment = Alignment.CenterVertically) {
                        IconButton(onClick = onOpenAudioSync, modifier = Modifier.size(30.dp)) {
                            Icon(
                                imageVector = Icons.Default.GraphicEq,
                                contentDescription = "Audio Sync",
                                tint = if (audioSyncOffsetMs != 0L) AccentEmerald else Color.White,
                                modifier = Modifier.size(18.dp)
                            )
                        }
                        IconButton(onClick = onEnterPip, modifier = Modifier.size(30.dp)) {
                            Icon(Icons.Default.PictureInPictureAlt, contentDescription = "PiP", tint = Color.White)
                        }
                    }
                }

                // Center Play / Rewind / Forward OR Buffering Loader
                if (isBuffering) {
                    Box(
                        modifier = Modifier.align(Alignment.Center),
                        contentAlignment = Alignment.Center
                    ) {
                        PlayerBufferingIndicator(
                            statusText = loadingStatusText,
                            isLarge = false
                        )
                    }
                } else {
                    Row(
                        modifier = Modifier.align(Alignment.Center),
                        horizontalArrangement = Arrangement.spacedBy(22.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        if (isLiveStream && onPrevChannel != null) {
                            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                                IconButton(
                                    onClick = onPrevChannel,
                                    modifier = Modifier.background(Color.Black.copy(alpha = 0.6f), CircleShape).size(42.dp)
                                ) {
                                    Icon(Icons.Default.SkipPrevious, contentDescription = "Previous Channel", tint = Color.White, modifier = Modifier.size(24.dp))
                                }
                                Spacer(modifier = Modifier.height(2.dp))
                                Text("Prev", color = TextSecondary, fontSize = 9.sp, fontWeight = FontWeight.Bold)
                            }
                        } else {
                            IconButton(
                                onClick = onRewind10,
                                modifier = Modifier.background(Color.Black.copy(alpha = 0.5f), CircleShape).size(36.dp)
                            ) {
                                Icon(Icons.Default.Replay10, contentDescription = "Rewind", tint = Color.White)
                            }
                        }

                        IconButton(
                            onClick = onTogglePlayPause,
                            modifier = Modifier.background(AccentEmerald, CircleShape).size(48.dp)
                        ) {
                            Icon(
                                imageVector = if (isPlaying) Icons.Default.Pause else Icons.Default.PlayArrow,
                                contentDescription = "Play/Pause",
                                tint = Color.Black,
                                modifier = Modifier.size(24.dp)
                            )
                        }

                        if (isLiveStream && onNextChannel != null) {
                            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                                IconButton(
                                    onClick = onNextChannel,
                                    modifier = Modifier.background(Color.Black.copy(alpha = 0.6f), CircleShape).size(42.dp)
                                ) {
                                    Icon(Icons.Default.SkipNext, contentDescription = "Next Channel", tint = Color.White, modifier = Modifier.size(24.dp))
                                }
                                Spacer(modifier = Modifier.height(2.dp))
                                Text("Next", color = TextSecondary, fontSize = 9.sp, fontWeight = FontWeight.Bold)
                            }
                        } else {
                            IconButton(
                                onClick = onForward10,
                                modifier = Modifier.background(Color.Black.copy(alpha = 0.5f), CircleShape).size(36.dp)
                            ) {
                                Icon(Icons.Default.Forward10, contentDescription = "Forward", tint = Color.White)
                            }

                            if (hasNextEpisode) {
                                IconButton(
                                    onClick = onPlayNextEpisode,
                                    modifier = Modifier.background(Color.Black.copy(alpha = 0.5f), CircleShape).size(36.dp)
                                ) {
                                    Icon(Icons.Default.SkipNext, contentDescription = "Next Episode", tint = AccentEmerald)
                                }
                            }
                        }
                    }
                }

                // Bottom Bar: Progress / LIVE indicator + Fullscreen Button
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .align(Alignment.BottomCenter)
                        .padding(horizontal = 8.dp, vertical = 4.dp)
                ) {
                    if (isLiveStream) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Row(
                                verticalAlignment = Alignment.CenterVertically,
                                modifier = Modifier
                                    .background(Color.Red.copy(alpha = 0.2f), RoundedCornerShape(4.dp))
                                    .padding(horizontal = 6.dp, vertical = 2.dp)
                            ) {
                                Box(modifier = Modifier.size(6.dp).background(Color.Red, CircleShape))
                                Spacer(modifier = Modifier.width(5.dp))
                                Text("LIVE STREAM", color = Color.Red, fontSize = 10.sp, fontWeight = FontWeight.Bold)
                            }

                            if (bufferedAheadMs > 0L) {
                                Text(
                                    text = "Buffer: ${formatBufferedAhead(bufferedAheadMs)}",
                                    color = Color.White.copy(alpha = 0.75f),
                                    fontSize = 10.sp
                                )
                            }

                            IconButton(
                                onClick = onEnterFullscreen,
                                modifier = Modifier.size(28.dp)
                            ) {
                                Icon(
                                    imageVector = Icons.Default.Fullscreen,
                                    contentDescription = "Rotate to Landscape",
                                    tint = Color.White
                                )
                            }
                        }
                    } else {
                        Column {
                            val bufferedRatio = if (totalDuration > 0L) {
                                (bufferedPosition.toFloat() / totalDuration.toFloat()).coerceIn(0f, 1f)
                            } else 0f

                            Box(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .height(20.dp),
                                contentAlignment = Alignment.CenterStart
                            ) {
                                // Base track & buffered track
                                Box(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .padding(horizontal = 6.dp)
                                        .height(3.5.dp)
                                        .clip(RoundedCornerShape(2.dp))
                                        .background(Color.White.copy(alpha = 0.2f)),
                                    contentAlignment = Alignment.CenterStart
                                ) {
                                    if (bufferedRatio > 0f) {
                                        Box(
                                            modifier = Modifier
                                                .fillMaxHeight()
                                                .fillMaxWidth(fraction = bufferedRatio)
                                                .background(Color.White.copy(alpha = 0.5f), RoundedCornerShape(2.dp))
                                        )
                                    }
                                }

                                Slider(
                                    value = currentPosition.toFloat(),
                                    onValueChange = { newPos -> onSeekTo(newPos.toLong()) },
                                    valueRange = 0f..totalDuration.coerceAtLeast(1L).toFloat(),
                                    colors = SliderDefaults.colors(
                                        thumbColor = AccentEmerald,
                                        activeTrackColor = AccentEmerald,
                                        inactiveTrackColor = Color.Transparent
                                    ),
                                    modifier = Modifier.fillMaxWidth()
                                )
                            }

                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Row(verticalAlignment = Alignment.CenterVertically) {
                                    Text(
                                        text = "${formatDuration(currentPosition)} / ${formatDuration(totalDuration)}",
                                        color = Color.White,
                                        fontSize = 10.sp,
                                        fontWeight = FontWeight.SemiBold
                                    )
                                    if (bufferedAheadMs > 0L) {
                                        Spacer(modifier = Modifier.width(6.dp))
                                        Text(
                                            text = "•  Buf: ${formatBufferedAhead(bufferedAheadMs)}",
                                            color = AccentEmerald.copy(alpha = 0.85f),
                                            fontSize = 9.5.sp,
                                            fontWeight = FontWeight.Medium
                                        )
                                    }
                                }

                                IconButton(
                                    onClick = onEnterFullscreen,
                                    modifier = Modifier.size(24.dp)
                                ) {
                                    Icon(
                                        imageVector = Icons.Default.Fullscreen,
                                        contentDescription = "Rotate to Landscape",
                                        tint = Color.White,
                                        modifier = Modifier.size(20.dp)
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
fun PortraitMediaDetails(
    context: Context,
    detail: SubjectDetail?,
    currentVideoTitle: String,
    isLiveStream: Boolean,
    isOffline: Boolean = false,
    isLiveEvent: Boolean = false,
    liveEvents: List<LiveSportItem> = emptyList(),
    onSwitchLiveEvent: (LiveSportItem) -> Unit = {},
    currentChannel: LiveTvChannel?,
    activeServers: List<StreamLinkItem>,
    currentServerIndex: Int,
    onSwitchLiveServer: (Int) -> Unit,
    relatedChannels: List<LiveTvChannel>,
    onSwitchLiveChannel: (LiveTvChannel) -> Unit,
    currentSeasonNum: Int,
    currentEpisodeNum: Int,
    selectedDub: DubInfo?,
    resources: List<StreamResource>,
    currentStreamUrl: String = "",
    recommendations: List<SubjectSummary>,
    onSwitchDub: (DubInfo) -> Unit,
    onSwitchEpisode: (Int, Int) -> Unit,
    onSwitchQuality: (StreamResource) -> Unit,
    onOpenDownloadSheet: () -> Unit,
    onRecommendationClick: (SubjectSummary) -> Unit,
    audioSyncOffsetMs: Long = 0L,
    onOpenAudioSync: () -> Unit = {},
    onOpenTranslator: () -> Unit = {},
    modifier: Modifier = Modifier
) {
    val scrollState = rememberScrollState()
    Column(
        modifier = modifier
            .fillMaxWidth()
            .verticalScroll(scrollState)
            .padding(horizontal = 12.dp, vertical = 8.dp)
    ) {
        // Title
        Text(
            text = detail?.title ?: currentVideoTitle,
            color = Color.White,
            fontSize = 17.sp,
            fontWeight = FontWeight.Bold,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis
        )

        Spacer(modifier = Modifier.height(4.dp))

        if (isLiveEvent && !isOffline) {
            // Live Sports Event Details
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    Box(
                        modifier = Modifier
                            .background(Color(0xFFEF4444).copy(alpha = 0.2f), RoundedCornerShape(4.dp))
                            .border(1.dp, Color(0xFFEF4444).copy(alpha = 0.5f), RoundedCornerShape(4.dp))
                            .padding(horizontal = 6.dp, vertical = 2.dp)
                    ) {
                        Text("LIVE EVENT", color = Color(0xFFEF4444), fontSize = 10.sp, fontWeight = FontWeight.Bold)
                    }
                    Text("🏏 Cricket & World Sports", color = TextMuted, fontSize = 11.sp)
                }

                IconButton(
                    onClick = {
                        val shareIntent = Intent(Intent.ACTION_SEND).apply {
                            type = "text/plain"
                            putExtra(Intent.EXTRA_TEXT, "Watch $currentVideoTitle live on NXLY Sports: https://nxly.online")
                        }
                        context.startActivity(Intent.createChooser(shareIntent, "Share with"))
                    },
                    modifier = Modifier.size(32.dp).background(BgCard, CircleShape)
                ) {
                    Icon(Icons.Default.Share, contentDescription = "Share", tint = Color.White, modifier = Modifier.size(15.dp))
                }
            }

            // Alternative Streaming Servers
            if (activeServers.isNotEmpty()) {
                Spacer(modifier = Modifier.height(10.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text("Streaming Servers", color = TextPrimary, fontSize = 13.sp, fontWeight = FontWeight.Bold)
                    Text("${activeServers.size} Servers Available", color = TextMuted, fontSize = 11.sp)
                }
                Spacer(modifier = Modifier.height(6.dp))
                LazyRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    items(activeServers.size) { idx ->
                        val srv = activeServers[idx]
                        val isSelected = currentServerIndex == idx
                        Surface(
                            shape = RoundedCornerShape(8.dp),
                            color = if (isSelected) AccentCyan.copy(alpha = 0.2f) else BgCard,
                            border = BorderStroke(
                                1.dp,
                                if (isSelected) AccentCyan else Color.White.copy(alpha = 0.08f)
                            ),
                            modifier = Modifier
                                .height(36.dp)
                                .clickable { onSwitchLiveServer(idx) }
                        ) {
                            Row(
                                modifier = Modifier.padding(horizontal = 12.dp),
                                horizontalArrangement = Arrangement.Center,
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Box(
                                    modifier = Modifier
                                        .size(6.dp)
                                        .background(if (isSelected) AccentCyan else TextMuted, CircleShape)
                                )
                                Spacer(modifier = Modifier.width(6.dp))
                                Text(
                                    text = srv.label,
                                    color = if (isSelected) AccentCyan else Color.White,
                                    fontSize = 11.sp,
                                    fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Medium
                                )
                            }
                        }
                    }
                }
            }

            // Related / Other Live Sports Matches
            val otherEvents = remember(liveEvents, currentVideoTitle) {
                liveEvents.filter { !it.matchTitle.equals(currentVideoTitle, ignoreCase = true) }
            }
            if (otherEvents.isNotEmpty()) {
                Spacer(modifier = Modifier.height(16.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text("🏏 Live & Upcoming Matches", color = TextPrimary, fontSize = 14.sp, fontWeight = FontWeight.Bold)
                        Text("(${otherEvents.size})", color = TextMuted, fontSize = 12.sp)
                    }
                    Text(
                        text = "Sports",
                        color = Color(0xFF00E5FF),
                        fontSize = 11.5.sp,
                        fontWeight = FontWeight.Bold
                    )
                }
                Spacer(modifier = Modifier.height(10.dp))

                otherEvents.forEach { ev ->
                    Surface(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(12.dp))
                            .clickable { onSwitchLiveEvent(ev) },
                        color = Color(0xFF1E293B),
                        shape = RoundedCornerShape(12.dp),
                        border = BorderStroke(1.dp, Color.White.copy(alpha = 0.08f))
                    ) {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(10.dp),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            if (ev.coverUrl.isNotBlank()) {
                                AsyncImage(
                                    model = coil.request.ImageRequest.Builder(LocalContext.current)
                                        .data(ev.coverUrl)
                                        .crossfade(true)
                                        .build(),
                                    contentDescription = ev.matchTitle,
                                    modifier = Modifier
                                        .size(width = 62.dp, height = 42.dp)
                                        .clip(RoundedCornerShape(6.dp)),
                                    contentScale = ContentScale.Crop
                                )
                                Spacer(modifier = Modifier.width(10.dp))
                            }
                            Column(modifier = Modifier.weight(1f)) {
                                Row(verticalAlignment = Alignment.CenterVertically) {
                                    val isEvLive = ev.matchTime == "LIVE NOW" || ev.title.contains("Live", ignoreCase = true)
                                    Box(
                                        modifier = Modifier
                                            .clip(RoundedCornerShape(4.dp))
                                            .background(if (isEvLive) Color(0xFFEF4444).copy(alpha = 0.2f) else Color(0xFF38BDF8).copy(alpha = 0.2f))
                                            .padding(horizontal = 5.dp, vertical = 2.dp)
                                    ) {
                                        Text(
                                            text = if (isEvLive) "LIVE" else ev.matchTime.ifBlank { "UPCOMING" },
                                            color = if (isEvLive) Color(0xFFEF4444) else Color(0xFF38BDF8),
                                            fontSize = 9.5.sp,
                                            fontWeight = FontWeight.Bold
                                        )
                                    }
                                    Spacer(modifier = Modifier.width(6.dp))
                                    Text(
                                        text = ev.league.ifBlank { "Sports" },
                                        color = TextMuted,
                                        fontSize = 10.5.sp,
                                        maxLines = 1
                                    )
                                }
                                Spacer(modifier = Modifier.height(4.dp))
                                Text(
                                    text = ev.matchTitle,
                                    color = Color.White,
                                    fontSize = 13.5.sp,
                                    fontWeight = FontWeight.Bold,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis
                                )
                                Spacer(modifier = Modifier.height(2.dp))
                                val sc = ev.streamLinks.size
                                Text(
                                    text = if (sc > 1) "$sc Servers Available" else "1 Server Available",
                                    color = if (sc > 1) Color(0xFF10B981) else Color(0xFF64748B),
                                    fontSize = 11.sp
                                )
                            }
                            Icon(
                                imageVector = Icons.Default.PlayArrow,
                                contentDescription = "Play",
                                tint = Color(0xFF00E5FF),
                                modifier = Modifier.size(24.dp)
                            )
                        }
                    }
                    Spacer(modifier = Modifier.height(8.dp))
                }
            }
        } else if (isLiveStream && !isOffline) {
            // Live TV Details
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    Box(
                        modifier = Modifier
                            .background(AccentEmerald.copy(alpha = 0.15f), RoundedCornerShape(4.dp))
                            .padding(horizontal = 6.dp, vertical = 2.dp)
                    ) {
                        Text("LIVE TV", color = AccentEmerald, fontSize = 10.sp, fontWeight = FontWeight.Bold)
                    }
                    Text(currentChannel?.category ?: "BDIX", color = TextMuted, fontSize = 11.sp)
                }

                IconButton(
                    onClick = {
                        val shareIntent = Intent(Intent.ACTION_SEND).apply {
                            type = "text/plain"
                            putExtra(Intent.EXTRA_TEXT, "Watch $currentVideoTitle on NXLY Live TV: https://nxly.online")
                        }
                        context.startActivity(Intent.createChooser(shareIntent, "Share with"))
                    },
                    modifier = Modifier.size(32.dp).background(BgCard, CircleShape)
                ) {
                    Icon(Icons.Default.Share, contentDescription = "Share", tint = Color.White, modifier = Modifier.size(15.dp))
                }
            }

            // Alternative Streaming Servers
            if (activeServers.isNotEmpty()) {
                Spacer(modifier = Modifier.height(10.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text("Streaming Servers", color = TextPrimary, fontSize = 13.sp, fontWeight = FontWeight.Bold)
                    Text("${activeServers.size} Servers Available", color = TextMuted, fontSize = 11.sp)
                }
                Spacer(modifier = Modifier.height(6.dp))
                LazyRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    items(activeServers.size) { idx ->
                        val srv = activeServers[idx]
                        val isSelected = currentServerIndex == idx
                        Surface(
                            shape = RoundedCornerShape(8.dp),
                            color = if (isSelected) AccentEmerald.copy(alpha = 0.2f) else BgCard,
                            border = BorderStroke(
                                1.dp,
                                if (isSelected) AccentEmerald else Color.White.copy(alpha = 0.08f)
                            ),
                            modifier = Modifier
                                .height(36.dp)
                                .clickable { onSwitchLiveServer(idx) }
                        ) {
                            Row(
                                modifier = Modifier.padding(horizontal = 12.dp),
                                horizontalArrangement = Arrangement.Center,
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Box(
                                    modifier = Modifier
                                        .size(6.dp)
                                        .background(if (isSelected) AccentEmerald else TextMuted, CircleShape)
                                )
                                Spacer(modifier = Modifier.width(6.dp))
                                Text(
                                    text = srv.label,
                                    color = if (isSelected) AccentEmerald else Color.White,
                                    fontSize = 11.sp,
                                    fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Medium
                                )
                            }
                        }
                    }
                }
            }

            // Related / All Live Channels Grid (Vertical Y-Scroll)
            if (relatedChannels.isNotEmpty()) {
                Spacer(modifier = Modifier.height(16.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text("📺 Live Channels", color = TextPrimary, fontSize = 14.sp, fontWeight = FontWeight.Bold)
                        Text("(${relatedChannels.size})", color = TextMuted, fontSize = 12.sp)
                    }
                    Text(
                        text = currentChannel?.category ?: "Live TV", 
                        color = Color(0xFFFF4B6E), 
                        fontSize = 11.5.sp, 
                        fontWeight = FontWeight.Bold
                    )
                }
                Spacer(modifier = Modifier.height(10.dp))

                relatedChannels.chunked(3).forEach { rowChannels ->
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        rowChannels.forEach { ch ->
                            Box(modifier = Modifier.weight(1f)) {
                                LiveTvMiniCard(
                                    channel = ch,
                                    isSelected = currentChannel?.name.equals(ch.name, ignoreCase = true),
                                    onClick = { onSwitchLiveChannel(ch) }
                                )
                            }
                        }
                        repeat(3 - rowChannels.size) {
                            Spacer(modifier = Modifier.weight(1f))
                        }
                    }
                    Spacer(modifier = Modifier.height(8.dp))
                }
            }
        } else {
            // Movie / Series Metadata Row
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Default.Star, contentDescription = null, tint = AccentGold, modifier = Modifier.size(14.dp))
                    Spacer(modifier = Modifier.width(3.dp))
                    Text(detail?.imdbRatingValue ?: "8.4", color = TextPrimary, fontSize = 12.sp, fontWeight = FontWeight.Bold)
                }

                Text(detail?.releaseDate?.split("-")?.firstOrNull() ?: "2026", color = TextSecondary, fontSize = 12.sp)
                Text(detail?.countryName ?: "HD", color = TextMuted, fontSize = 12.sp)
                Text(detail?.duration ?: "-- min", color = TextMuted, fontSize = 12.sp)

                Box(
                    modifier = Modifier
                        .background((if (isOffline) AccentEmerald else AccentCyan).copy(alpha = 0.15f), RoundedCornerShape(4.dp))
                        .padding(horizontal = 5.dp, vertical = 2.dp)
                ) {
                    Text(if (isOffline) "OFFLINE" else if (detail?.subjectType == 2) "TV Series" else "Movie", color = if (isOffline) AccentEmerald else AccentCyan, fontSize = 10.sp, fontWeight = FontWeight.Bold)
                }
            }

            Spacer(modifier = Modifier.height(8.dp))

            // Action Buttons Row (Download, AI Dub, Audio Sync & Share)
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                if (!isOffline) {
                    Button(
                        onClick = onOpenDownloadSheet,
                        colors = ButtonDefaults.buttonColors(containerColor = BgCard),
                        shape = RoundedCornerShape(8.dp),
                        border = BorderStroke(1.dp, Color.White.copy(alpha = 0.1f)),
                        contentPadding = PaddingValues(horizontal = 4.dp, vertical = 4.dp),
                        modifier = Modifier.weight(1f).height(36.dp)
                    ) {
                        Icon(Icons.Default.Download, contentDescription = "Download", tint = AccentEmerald, modifier = Modifier.size(14.dp))
                        Spacer(modifier = Modifier.width(3.dp))
                        Text("Download", color = Color.White, fontSize = 10.5.sp, fontWeight = FontWeight.Bold)
                    }
                }

                Button(
                    onClick = onOpenTranslator,
                    colors = ButtonDefaults.buttonColors(
                        containerColor = if (com.streamhit.app.util.SubtitleTtsManager.isEnabled) AccentEmerald.copy(alpha = 0.25f) else BgCard
                    ),
                    shape = RoundedCornerShape(8.dp),
                    border = BorderStroke(
                        1.dp,
                        if (com.streamhit.app.util.SubtitleTtsManager.isEnabled) AccentEmerald else Color.White.copy(alpha = 0.1f)
                    ),
                    contentPadding = PaddingValues(horizontal = 4.dp, vertical = 4.dp),
                    modifier = Modifier.weight(1.05f).height(36.dp)
                ) {
                    Icon(
                        Icons.Default.RecordVoiceOver,
                        contentDescription = "AI Dub",
                        tint = if (com.streamhit.app.util.SubtitleTtsManager.isEnabled) AccentEmerald else Color.White,
                        modifier = Modifier.size(14.dp)
                    )
                    Spacer(modifier = Modifier.width(3.dp))
                    Text(
                        text = if (com.streamhit.app.util.SubtitleTtsManager.isEnabled) "AI Dub: ${com.streamhit.app.util.SubtitleTtsManager.targetLanguage.uppercase()}" else "AI Dub",
                        color = if (com.streamhit.app.util.SubtitleTtsManager.isEnabled) AccentEmerald else Color.White,
                        fontSize = 10.5.sp,
                        fontWeight = FontWeight.Bold
                    )
                }

                Button(
                    onClick = onOpenAudioSync,
                    colors = ButtonDefaults.buttonColors(containerColor = BgCard),
                    shape = RoundedCornerShape(8.dp),
                    border = BorderStroke(
                        1.dp,
                        if (audioSyncOffsetMs != 0L) AccentEmerald else Color.White.copy(alpha = 0.1f)
                    ),
                    contentPadding = PaddingValues(horizontal = 4.dp, vertical = 4.dp),
                    modifier = Modifier.weight(1f).height(36.dp)
                ) {
                    Icon(
                        Icons.Default.GraphicEq,
                        contentDescription = "Audio Sync",
                        tint = if (audioSyncOffsetMs != 0L) AccentEmerald else Color.White,
                        modifier = Modifier.size(14.dp)
                    )
                    Spacer(modifier = Modifier.width(3.dp))
                    Text(
                        text = if (audioSyncOffsetMs != 0L) "${if (audioSyncOffsetMs > 0) "+" else ""}${audioSyncOffsetMs}ms" else "Audio Sync",
                        color = if (audioSyncOffsetMs != 0L) AccentEmerald else Color.White,
                        fontSize = 10.5.sp,
                        fontWeight = FontWeight.Bold
                    )
                }

                Button(
                    onClick = {
                        val shareIntent = Intent(Intent.ACTION_SEND).apply {
                            type = "text/plain"
                            val path = detail?.detailPath ?: ""
                            putExtra(Intent.EXTRA_TEXT, "Watch ${detail?.title ?: currentVideoTitle} on NXLY: https://nxly.online/movie/${path}")
                        }
                        context.startActivity(Intent.createChooser(shareIntent, "Share with"))
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = BgCard),
                    shape = RoundedCornerShape(8.dp),
                    border = BorderStroke(1.dp, Color.White.copy(alpha = 0.1f)),
                    contentPadding = PaddingValues(horizontal = 4.dp, vertical = 4.dp),
                    modifier = Modifier.weight(0.9f).height(36.dp)
                ) {
                    Icon(Icons.Default.Share, contentDescription = "Share", tint = Color.White, modifier = Modifier.size(14.dp))
                    Spacer(modifier = Modifier.width(3.dp))
                    Text("Share", color = Color.White, fontSize = 10.5.sp, fontWeight = FontWeight.Bold)
                }
            }

            Spacer(modifier = Modifier.height(8.dp))

            // Compact 1-line Synopsis
            if (!detail?.description.isNullOrBlank()) {
                Text(
                    text = detail?.description ?: "",
                    color = TextSecondary,
                    fontSize = 11.sp,
                    lineHeight = 15.sp,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
                Spacer(modifier = Modifier.height(8.dp))
            }

            // Prepare clean ascending quality list (360p, 480p, 720p, 1080p ONLY — no extra text)
            val dubs = detail?.dubs ?: emptyList()
            val validSeasons = detail?.seasons?.filter { it.episodes.isNotEmpty() } ?: emptyList()
            val qualityItems = remember(resources) {
                val sorted = resources
                    .filter { it.url.isNotBlank() }
                    .sortedBy { val r = it.resolution ?: 0; if (r > 0) r else Int.MAX_VALUE }
                val seen = LinkedHashMap<String, StreamResource>()
                for (r in sorted) {
                    val resVal = r.resolution ?: 0
                    val cleanLabel = if (resVal > 0) {
                        "${resVal}p"
                    } else {
                        r.displayResolution.replace(Regex("\\s+.*"), "").trim().ifBlank { "HD" }
                    }
                    if (!seen.containsKey(cleanLabel)) {
                        seen[cleanLabel] = r
                    }
                }
                seen.entries.map { Pair(it.key, it.value) }
            }
            val activeQualityPair = remember(qualityItems, currentStreamUrl) {
                qualityItems.firstOrNull { it.second.url == currentStreamUrl }
                    ?: qualityItems.firstOrNull()
            }

            // Same-Row Header: Resources (Left) & Streaming Server / Quality (Right)
            if (dubs.isNotEmpty() || validSeasons.isNotEmpty() || qualityItems.isNotEmpty()) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text("Resources", color = TextPrimary, fontSize = 12.5.sp, fontWeight = FontWeight.Bold)
                        Spacer(modifier = Modifier.width(5.dp))
                        Text("By NXLY", color = AccentEmerald, fontSize = 10.sp, fontWeight = FontWeight.SemiBold)
                    }
                    if (qualityItems.isNotEmpty()) {
                        Text("Streaming Server", color = TextMuted, fontSize = 11.sp, fontWeight = FontWeight.SemiBold)
                    }
                }

                Spacer(modifier = Modifier.height(5.dp))

                // Single Compact Row: Audio Dub + Season + Streaming Quality Dropdown (360p / 480p / 720p / 1080p only)
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    if (dubs.isNotEmpty()) {
                        var langDropdownOpen by remember { mutableStateOf(false) }
                        Box(modifier = Modifier.weight(1f)) {
                            Surface(
                                shape = RoundedCornerShape(8.dp),
                                color = BgCard,
                                border = BorderStroke(1.dp, Color.White.copy(alpha = 0.1f)),
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .height(34.dp)
                                    .clickable { langDropdownOpen = true }
                            ) {
                                Row(
                                    modifier = Modifier.padding(horizontal = 8.dp),
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    Text(
                                        text = selectedDub?.name?.ifBlank { selectedDub?.language } ?: "Audio",
                                        color = TextPrimary,
                                        fontSize = 11.sp,
                                        fontWeight = FontWeight.Bold,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis,
                                        modifier = Modifier.weight(1f)
                                    )
                                    Icon(Icons.Default.ArrowDropDown, contentDescription = null, tint = TextMuted, modifier = Modifier.size(16.dp))
                                }
                            }

                            DropdownMenu(
                                expanded = langDropdownOpen,
                                onDismissRequest = { langDropdownOpen = false },
                                modifier = Modifier.background(BgCard)
                            ) {
                                dubs.forEach { dub ->
                                    val isDubActive = (selectedDub?.subjectId?.isNotBlank() == true && selectedDub?.subjectId == dub.subjectId) ||
                                                      (selectedDub == dub)
                                    DropdownMenuItem(
                                        text = {
                                            Text(
                                                text = dub.name.ifBlank { dub.language },
                                                color = if (isDubActive) AccentEmerald else TextPrimary,
                                                fontWeight = if (isDubActive) FontWeight.Bold else FontWeight.Normal,
                                                fontSize = 12.sp
                                            )
                                        },
                                        onClick = {
                                            langDropdownOpen = false
                                            onSwitchDub(dub)
                                        }
                                    )
                                }
                            }
                        }
                    }

                    if (validSeasons.isNotEmpty()) {
                        var seasonDropdownOpen by remember { mutableStateOf(false) }
                        Box(modifier = Modifier.weight(0.95f)) {
                            Surface(
                                shape = RoundedCornerShape(8.dp),
                                color = BgCard,
                                border = BorderStroke(1.dp, Color.White.copy(alpha = 0.1f)),
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .height(34.dp)
                                    .clickable { seasonDropdownOpen = true }
                            ) {
                                Row(
                                    modifier = Modifier.padding(horizontal = 8.dp),
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    Text(
                                        text = "S${if (currentSeasonNum < 10) "0$currentSeasonNum" else "$currentSeasonNum"}",
                                        color = TextPrimary,
                                        fontSize = 11.sp,
                                        fontWeight = FontWeight.Bold,
                                        maxLines = 1
                                    )
                                    Icon(Icons.Default.ArrowDropDown, contentDescription = null, tint = TextMuted, modifier = Modifier.size(16.dp))
                                }
                            }

                            DropdownMenu(
                                expanded = seasonDropdownOpen,
                                onDismissRequest = { seasonDropdownOpen = false },
                                modifier = Modifier.background(BgCard)
                            ) {
                                validSeasons.forEach { s ->
                                    DropdownMenuItem(
                                        text = {
                                            Text(
                                                text = "Season ${s.seasonNumber}",
                                                color = if (currentSeasonNum == s.seasonNumber) AccentEmerald else TextPrimary,
                                                fontWeight = if (currentSeasonNum == s.seasonNumber) FontWeight.Bold else FontWeight.Normal,
                                                fontSize = 12.sp
                                            )
                                        },
                                        onClick = {
                                            seasonDropdownOpen = false
                                            val firstEp = s.episodes.firstOrNull()?.episodeNumber ?: 1
                                            onSwitchEpisode(s.seasonNumber, firstEp)
                                        }
                                    )
                                }
                            }
                        }
                    }

                    if (qualityItems.isNotEmpty()) {
                        var qualityDropdownOpen by remember { mutableStateOf(false) }
                        Box(modifier = Modifier.weight(0.88f)) {
                            Surface(
                                shape = RoundedCornerShape(8.dp),
                                color = AccentEmerald.copy(alpha = 0.14f),
                                border = BorderStroke(1.dp, AccentEmerald.copy(alpha = 0.55f)),
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .height(34.dp)
                                    .clickable { qualityDropdownOpen = true }
                            ) {
                                Row(
                                    modifier = Modifier.padding(horizontal = 8.dp),
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    Text(
                                        text = activeQualityPair?.first ?: "360p",
                                        color = AccentEmerald,
                                        fontSize = 11.5.sp,
                                        fontWeight = FontWeight.Black,
                                        maxLines = 1
                                    )
                                    Icon(Icons.Default.ArrowDropDown, contentDescription = "Quality", tint = AccentEmerald, modifier = Modifier.size(17.dp))
                                }
                            }

                            DropdownMenu(
                                expanded = qualityDropdownOpen,
                                onDismissRequest = { qualityDropdownOpen = false },
                                modifier = Modifier.background(BgCard)
                            ) {
                                qualityItems.forEach { (label, res) ->
                                    val isCurrent = activeQualityPair?.second?.url == res.url
                                    DropdownMenuItem(
                                        text = {
                                            Text(
                                                text = label,
                                                color = if (isCurrent) AccentEmerald else TextPrimary,
                                                fontWeight = if (isCurrent) FontWeight.Black else FontWeight.SemiBold,
                                                fontSize = 12.5.sp
                                            )
                                        },
                                        onClick = {
                                            qualityDropdownOpen = false
                                            onSwitchQuality(res)
                                        }
                                    )
                                }
                            }
                        }
                    }
                }
                Spacer(modifier = Modifier.height(8.dp))
            }

            // Horizontal Scrollable Episodes Row with Clear "More →" Indicator
            val activeSeason = validSeasons.firstOrNull { it.seasonNumber == currentSeasonNum } ?: validSeasons.firstOrNull()
            val episodes = activeSeason?.episodes ?: emptyList()

            if (episodes.isNotEmpty()) {
                val epListState = rememberLazyListState()
                val epScope = rememberCoroutineScope()
                val canScrollMore by remember { derivedStateOf { epListState.canScrollForward } }
                val remainingCount by remember(episodes.size) {
                    derivedStateOf {
                        val lastIdx = epListState.layoutInfo.visibleItemsInfo.lastOrNull()?.index ?: 0
                        (episodes.size - 1 - lastIdx).coerceAtLeast(0)
                    }
                }

                LaunchedEffect(currentSeasonNum, currentEpisodeNum, episodes.size) {
                    val idx = episodes.indexOfFirst { it.episodeNumber == currentEpisodeNum }
                    if (idx >= 0) {
                        epListState.scrollToItem((idx - 1).coerceAtLeast(0))
                    }
                }

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = "Episodes (${episodes.size})",
                        color = TextPrimary,
                        fontSize = 12.sp,
                        fontWeight = FontWeight.Bold
                    )
                    if (canScrollMore) {
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            modifier = Modifier
                                .clip(RoundedCornerShape(10.dp))
                                .background(AccentCyan.copy(alpha = 0.14f))
                                .border(0.8.dp, AccentCyan.copy(alpha = 0.45f), RoundedCornerShape(10.dp))
                                .clickable {
                                    epScope.launch {
                                        val nextIdx = (epListState.firstVisibleItemIndex + 4).coerceAtMost(episodes.lastIndex)
                                        epListState.animateScrollToItem(nextIdx)
                                    }
                                }
                                .padding(horizontal = 7.dp, vertical = 2.dp)
                        ) {
                            Text(
                                text = if (remainingCount > 0) "+$remainingCount More" else "Scroll",
                                color = AccentCyan,
                                fontSize = 10.sp,
                                fontWeight = FontWeight.Bold
                            )
                            Icon(
                                imageVector = Icons.Default.ChevronRight,
                                contentDescription = "More episodes",
                                tint = AccentCyan,
                                modifier = Modifier.size(13.dp)
                            )
                        }
                    }
                }

                Spacer(modifier = Modifier.height(5.dp))

                Box(modifier = Modifier.fillMaxWidth()) {
                    LazyRow(
                        state = epListState,
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                        contentPadding = PaddingValues(end = if (canScrollMore) 30.dp else 0.dp),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        items(episodes, key = { "${currentSeasonNum}_${it.episodeNumber}" }) { ep ->
                            val isSelected = currentEpisodeNum == ep.episodeNumber
                            Surface(
                                shape = RoundedCornerShape(8.dp),
                                color = if (isSelected) AccentEmerald else BgCard,
                                border = BorderStroke(
                                    1.dp,
                                    if (isSelected) AccentEmerald else Color.White.copy(alpha = 0.10f)
                                ),
                                modifier = Modifier
                                    .width(48.dp)
                                    .height(34.dp)
                                    .clickable {
                                        onSwitchEpisode(currentSeasonNum, ep.episodeNumber)
                                    }
                            ) {
                                Box(
                                    modifier = Modifier.fillMaxSize(),
                                    contentAlignment = Alignment.Center
                                ) {
                                    Text(
                                        text = if (ep.episodeNumber < 10) "0${ep.episodeNumber}" else "${ep.episodeNumber}",
                                        color = if (isSelected) Color.Black else TextPrimary,
                                        fontSize = 12.sp,
                                        fontWeight = FontWeight.Bold
                                    )
                                }
                            }
                        }
                    }

                    // Subtle right-edge fade + arrow affordance whenever more episodes exist to the right
                    if (canScrollMore) {
                        Box(
                            modifier = Modifier
                                .align(Alignment.CenterEnd)
                                .width(34.dp)
                                .height(34.dp)
                                .background(
                                    Brush.horizontalGradient(
                                        listOf(Color.Transparent, BgDark.copy(alpha = 0.92f), BgDark)
                                    )
                                )
                                .clickable {
                                    epScope.launch {
                                        val nextIdx = (epListState.firstVisibleItemIndex + 4).coerceAtMost(episodes.lastIndex)
                                        epListState.animateScrollToItem(nextIdx)
                                    }
                                },
                            contentAlignment = Alignment.CenterEnd
                        ) {
                            Icon(
                                imageVector = Icons.Default.ChevronRight,
                                contentDescription = "Scroll right for more episodes",
                                tint = AccentEmerald,
                                modifier = Modifier.size(20.dp)
                            )
                        }
                    }
                }
                Spacer(modifier = Modifier.height(10.dp))
            }

            // Hardened Sandboxed Auto-Rotating Ad WebView (replaces "For You" section)
            val adVersion = SponsorAdManager.configVersion
            val showPlayerAd = remember(
                adVersion,
                SponsorAdManager.playerWebViewEnabled,
                SponsorAdManager.playerWebViewHideForVip,
                SponsorAdManager.playerWebViewUrls
            ) {
                SponsorAdManager.shouldShowPlayerWebView()
            }
            if (showPlayerAd) {
                PlayerSandboxedAdWebView(
                    urls = SponsorAdManager.playerWebViewUrls,
                    refreshSeconds = SponsorAdManager.playerWebViewRefreshSeconds,
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(370.dp)
                )
            }
        }
    }
}

/**
 * Strictly sandboxed inline Ad WebView for Portrait Player:
 * - Auto-rotates randomly across admin-configured URLs every [refreshSeconds] (default 20s)
 * - Blocks ALL external app launches, Play Store redirects, intent://, market://, popups, downloads & JS dialogs
 * - Never calls startActivity() so the user NEVER leaves the player screen
 */
@SuppressLint("SetJavaScriptEnabled")
@Composable
fun PlayerSandboxedAdWebView(
    urls: List<String>,
    refreshSeconds: Int = 20,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val safeIntervalSec = refreshSeconds.coerceIn(5, 300)

    val webViewRef = remember { mutableStateOf<WebView?>(null) }

    // Create a single hardened WebView instance and clean it up strictly on dispose
    val webView = remember {
        WebView(context).apply {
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

            // Strict URL sandbox: block all external app schemes, Play Store / app stores, & deep links
            webViewClient = object : WebViewClient() {
                private fun isBlockedExternalNavigation(rawUrl: String?, uri: android.net.Uri?): Boolean {
                    val urlLower = (rawUrl ?: "").trim().lowercase()
                    val scheme = uri?.scheme?.lowercase() ?: ""
                    val host = uri?.host?.lowercase() ?: ""

                    // Block every non-http(s) URI scheme (intent://, market://, play://, tel:, tg:, whatsapp:, etc.)
                    if (scheme != "http" && scheme != "https") return true

                    // Block Play Store, App Store, and common app-redirect / deep-link gateways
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
                    if (isBlockedExternalNavigation(raw, uri)) {
                        // Swallow completely — never open Play Store or external apps!
                        return true
                    }
                    // Allow normal http/https navigation strictly inside this inline WebView
                    return false
                }

                @Deprecated("Deprecated in Java")
                override fun shouldOverrideUrlLoading(view: WebView?, url: String?): Boolean {
                    val uri = try { android.net.Uri.parse(url ?: "") } catch (_: Exception) { null }
                    if (isBlockedExternalNavigation(url, uri)) {
                        return true
                    }
                    return false
                }
            }
        }
    }

    LaunchedEffect(webView) {
        webViewRef.value = webView
    }

    DisposableEffect(Unit) {
        onDispose {
            try {
                webView.stopLoading()
                webView.loadUrl("about:blank")
                webView.clearHistory()
                webView.removeAllViews()
                webView.destroy()
            } catch (_: Exception) {}
            webViewRef.value = null
        }
    }

    // Auto-rotate randomly every [safeIntervalSec] seconds (default 20s)
    LaunchedEffect(urls, safeIntervalSec) {
        if (urls.isEmpty()) return@LaunchedEffect
        var lastUrl = ""
        while (true) {
            val nextUrl = if (urls.size == 1) {
                urls[0]
            } else {
                val candidates = urls.filter { it != lastUrl }
                val pool = if (candidates.isNotEmpty()) candidates else urls
                pool[Random.nextInt(pool.size)]
            }
            lastUrl = nextUrl
            try {
                webView.stopLoading()
                webView.loadUrl(nextUrl)
            } catch (_: Exception) {}
            delay(safeIntervalSec * 1000L)
        }
    }

    Surface(
        shape = RoundedCornerShape(12.dp),
        color = Color(0xFF0A0E17),
        border = BorderStroke(1.dp, Color.White.copy(alpha = 0.09f)),
        modifier = modifier.clip(RoundedCornerShape(12.dp))
    ) {
        Column(modifier = Modifier.fillMaxSize()) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(Color(0xFF0E1422))
                    .padding(horizontal = 10.dp, vertical = 4.dp),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = "Sponsored",
                    color = TextMuted,
                    fontSize = 10.sp,
                    fontWeight = FontWeight.SemiBold
                )
                Text(
                    text = "AD",
                    color = AccentEmerald.copy(alpha = 0.8f),
                    fontSize = 9.5.sp,
                    fontWeight = FontWeight.Bold
                )
            }

            AndroidView(
                factory = { webView },
                modifier = Modifier
                    .fillMaxWidth()
                    .weight(1f)
            )
        }
    }
}
