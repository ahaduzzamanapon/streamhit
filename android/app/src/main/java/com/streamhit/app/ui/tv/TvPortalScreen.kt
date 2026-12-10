package com.streamhit.app.ui.tv

import android.content.Context
import android.content.Intent
import androidx.compose.animation.*
import androidx.compose.animation.core.*
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.focusable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsFocusedAsState
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Movie
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Tv
import androidx.compose.material.icons.filled.SportsCricket
import androidx.compose.material.icons.filled.ArrowBack
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.itemsIndexed
import com.streamhit.app.data.model.LiveSportItem
import com.streamhit.app.data.repository.MovieRepository
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.streamhit.app.R
import com.streamhit.app.data.model.LiveTvChannel
import com.streamhit.app.data.repository.LiveTvRepository
import com.streamhit.app.util.DeviceUtils
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

@Composable
fun TvPortalScreen(
    onSelectMovies: () -> Unit,
    onSelectLiveTv: (channel: LiveTvChannel?, streamUrl: String) -> Unit,
    onSelectLiveEvent: ((event: LiveSportItem, streamUrl: String) -> Unit)? = null,
    onSelectSearch: (() -> Unit)? = null
) {
    val context = LocalContext.current
    var isSplashDone by remember { mutableStateOf(false) }

    // Fast 650ms TV boot splash
    LaunchedEffect(Unit) {
        delay(650)
        isSplashDone = true
    }

    if (!isSplashDone) {
        TvSplashScreen()
    } else {
        TvHubMainContent(
            context = context,
            onSelectMovies = onSelectMovies,
            onSelectLiveTv = onSelectLiveTv,
            onSelectLiveEvent = onSelectLiveEvent,
            onSelectSearch = onSelectSearch
        )
    }
}

/**
 * Lightweight, instant-boot splash screen for Android TV & Google TV
 */
@Composable
fun TvSplashScreen() {
    val alphaAnim = remember { Animatable(0f) }
    LaunchedEffect(Unit) {
        alphaAnim.animateTo(1f, animationSpec = tween(350))
    }

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(
                Brush.radialGradient(
                    colors = listOf(
                        Color(0xFF0E2420),
                        Color(0xFF060A14),
                        Color(0xFF020408)
                    )
                )
            ),
        contentAlignment = Alignment.Center
    ) {
        Column(
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.Center,
            modifier = Modifier.graphicsLayer {
                alpha = alphaAnim.value
                scaleX = 0.94f + (0.06f * alphaAnim.value)
                scaleY = 0.94f + (0.06f * alphaAnim.value)
            }
        ) {
            Box(
                modifier = Modifier
                    .size(116.dp)
                    .clip(RoundedCornerShape(28.dp))
                    .background(Color.White)
                    .border(3.dp, Color(0xFF00F0FF), RoundedCornerShape(28.dp)),
                contentAlignment = Alignment.Center
            ) {
                Image(
                    painter = painterResource(id = R.drawable.app_logo),
                    contentDescription = "NXLY",
                    contentScale = ContentScale.Fit,
                    modifier = Modifier.fillMaxSize().padding(10.dp)
                )
            }

            Spacer(modifier = Modifier.height(22.dp))

            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    text = "NXLY",
                    fontSize = 34.sp,
                    fontWeight = FontWeight.Black,
                    color = Color.White,
                    letterSpacing = 2.5.sp
                )
                Text(
                    text = " STREAM",
                    fontSize = 34.sp,
                    fontWeight = FontWeight.Black,
                    color = Color(0xFF10B981),
                    letterSpacing = 2.5.sp
                )
            }

            Spacer(modifier = Modifier.height(8.dp))

            Text(
                text = "ANDROID TV & GOOGLE TV • FAST CINEMA EDITION",
                fontSize = 13.sp,
                color = Color(0xFF94A3B8),
                fontWeight = FontWeight.Bold,
                letterSpacing = 1.6.sp
            )
        }
    }
}

/**
 * Main TV Hub Screen with sleek cinema header and three D-pad focusable tiles
 */
@Composable
fun TvHubMainContent(
    context: Context,
    onSelectMovies: () -> Unit,
    onSelectLiveTv: (channel: LiveTvChannel?, streamUrl: String) -> Unit,
    onSelectLiveEvent: ((event: LiveSportItem, streamUrl: String) -> Unit)? = null,
    onSelectSearch: (() -> Unit)? = null
) {
    val scope = rememberCoroutineScope()
    val liveTvRepo = remember { LiveTvRepository() }
    val movieRepo = remember { MovieRepository() }
    val moviesFocusRequester = remember { FocusRequester() }

    var showEventsOverlay by remember { mutableStateOf(false) }
    var liveEvents by remember { mutableStateOf<List<LiveSportItem>>(emptyList()) }
    var isLoadingEvents by remember { mutableStateOf(false) }

    LaunchedEffect(Unit) {
        try {
            isLoadingEvents = true
            liveEvents = movieRepo.getLiveSports()
        } catch (_: Exception) {
        } finally {
            isLoadingEvents = false
        }
    }

    // Live clock for TV top bar (updates every 30s to save CPU)
    var currentTime by remember { mutableStateOf("") }
    LaunchedEffect(Unit) {
        val sdf = SimpleDateFormat("hh:mm a", Locale.getDefault())
        while (true) {
            currentTime = sdf.format(Date())
            delay(30_000L)
        }
    }

    // Auto-focus first tile when hub opens or events overlay closes
    LaunchedEffect(showEventsOverlay) {
        if (!showEventsOverlay) {
            delay(150)
            try {
                moviesFocusRequester.requestFocus()
            } catch (_: Exception) {}
        }
    }

    val handleLiveTvLaunch: () -> Unit = {
        val (lastChannel, lastServerIdx) = DeviceUtils.getLastPlayedLiveChannel(context)
        if (lastChannel != null && lastChannel.activeServers.isNotEmpty()) {
            val sIdx = if (lastServerIdx in lastChannel.activeServers.indices) lastServerIdx else 0
            val targetUrl = lastChannel.activeServers[sIdx].url
            onSelectLiveTv(lastChannel, targetUrl)
        } else {
            scope.launch {
                val channels = liveTvRepo.getChannels(context)
                val firstChannel = channels.firstOrNull()
                val targetUrl = firstChannel?.activeServers?.firstOrNull()?.url ?: ""
                onSelectLiveTv(firstChannel, targetUrl)
            }
        }
    }

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(
                Brush.verticalGradient(
                    listOf(
                        Color(0xFF0A1122),
                        Color(0xFF050812),
                        Color(0xFF020408)
                    )
                )
            )
            .padding(horizontal = 44.dp, vertical = 28.dp)
    ) {
        Column(
            modifier = Modifier.fillMaxSize(),
            verticalArrangement = Arrangement.SpaceBetween
        ) {
            // ── Sleek Glass Top Bar ──
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(18.dp))
                    .background(Color.White.copy(alpha = 0.04f))
                    .border(1.dp, Color.White.copy(alpha = 0.08f), RoundedCornerShape(18.dp))
                    .padding(horizontal = 20.dp, vertical = 12.dp),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Box(
                        modifier = Modifier
                            .size(38.dp)
                            .clip(RoundedCornerShape(10.dp))
                            .background(Color.White),
                        contentAlignment = Alignment.Center
                    ) {
                        Image(
                            painter = painterResource(id = R.drawable.app_logo),
                            contentDescription = "NXLY",
                            contentScale = ContentScale.Fit,
                            modifier = Modifier.fillMaxSize().padding(3.dp)
                        )
                    }
                    Spacer(modifier = Modifier.width(12.dp))
                    Text(
                        text = "NXLY",
                        fontSize = 21.sp,
                        fontWeight = FontWeight.Black,
                        color = Color.White,
                        letterSpacing = 1.2.sp
                    )
                    Text(
                        text = " STREAM",
                        fontSize = 21.sp,
                        fontWeight = FontWeight.Black,
                        color = Color(0xFF10B981),
                        letterSpacing = 1.2.sp
                    )
                    Spacer(modifier = Modifier.width(12.dp))
                    Box(
                        modifier = Modifier
                            .clip(RoundedCornerShape(8.dp))
                            .background(Color(0xFF10B981).copy(alpha = 0.16f))
                            .border(1.dp, Color(0xFF10B981).copy(alpha = 0.45f), RoundedCornerShape(8.dp))
                            .padding(horizontal = 9.dp, vertical = 3.dp)
                    ) {
                        Text(
                            text = "TV EDITION",
                            color = Color(0xFF10B981),
                            fontSize = 10.5.sp,
                            fontWeight = FontWeight.Black,
                            letterSpacing = 0.8.sp
                        )
                    }
                }

                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(12.dp)
                ) {
                    if (onSelectSearch != null) {
                        val searchInteraction = remember { MutableInteractionSource() }
                        val isSearchFocused by searchInteraction.collectIsFocusedAsState()
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            modifier = Modifier
                                .clip(RoundedCornerShape(50.dp))
                                .background(
                                    if (isSearchFocused) Color(0xFF00F0FF).copy(alpha = 0.22f)
                                    else Color.White.copy(alpha = 0.07f)
                                )
                                .border(
                                    width = if (isSearchFocused) 2.dp else 1.dp,
                                    color = if (isSearchFocused) Color(0xFF00F0FF) else Color.White.copy(alpha = 0.14f),
                                    shape = RoundedCornerShape(50.dp)
                                )
                                .clickable(interactionSource = searchInteraction, indication = null) {
                                    onSelectSearch()
                                }
                                .focusable(interactionSource = searchInteraction)
                                .padding(horizontal = 14.dp, vertical = 7.dp)
                        ) {
                            Icon(
                                imageVector = Icons.Default.Search,
                                contentDescription = "Search",
                                tint = if (isSearchFocused) Color(0xFF00F0FF) else Color.White,
                                modifier = Modifier.size(16.dp)
                            )
                            Spacer(modifier = Modifier.width(6.dp))
                            Text(
                                text = "Search",
                                color = if (isSearchFocused) Color.White else Color(0xFFCBD5E1),
                                fontSize = 12.5.sp,
                                fontWeight = FontWeight.Bold
                            )
                        }
                    }

                    // VIP Status or Referral Code Badge for TV
                    val isPrem = com.streamhit.app.util.ReferralManager.isUserPremium()
                    Box(
                        modifier = Modifier
                            .clip(RoundedCornerShape(10.dp))
                            .background(
                                if (isPrem) Color(0xFFFFD700).copy(alpha = 0.16f)
                                else Color.White.copy(alpha = 0.07f)
                            )
                            .border(
                                1.dp,
                                if (isPrem) Color(0xFFFFD700).copy(alpha = 0.45f)
                                else Color.White.copy(alpha = 0.14f),
                                RoundedCornerShape(10.dp)
                            )
                            .padding(horizontal = 12.dp, vertical = 6.dp)
                    ) {
                        Text(
                            text = if (isPrem) "👑 VIP (${com.streamhit.app.util.ReferralManager.premiumDaysLeft}d)"
                                   else if (com.streamhit.app.util.ReferralManager.myReferralCode.isNotBlank()) "CODE: ${com.streamhit.app.util.ReferralManager.myReferralCode}"
                                   else "STANDARD",
                            color = if (isPrem) Color(0xFFFFD700) else Color(0xFF94A3B8),
                            fontSize = 12.sp,
                            fontWeight = FontWeight.Bold
                        )
                    }

                    if (DeviceUtils.isForcedTvMode(context)) {
                        Button(
                            onClick = {
                                DeviceUtils.setForceTvMode(context, false)
                                val intent = Intent(context, com.streamhit.app.MainActivity::class.java).apply {
                                    flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK
                                }
                                context.startActivity(intent)
                            },
                            colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFEF4444).copy(alpha = 0.2f)),
                            border = androidx.compose.foundation.BorderStroke(1.dp, Color(0xFFEF4444)),
                            contentPadding = PaddingValues(horizontal = 10.dp, vertical = 4.dp)
                        ) {
                            Text("📱 Exit TV", color = Color(0xFFEF4444), fontSize = 11.sp, fontWeight = FontWeight.Bold)
                        }
                    }

                    if (currentTime.isNotBlank()) {
                        Text(
                            text = currentTime,
                            fontSize = 15.5.sp,
                            fontWeight = FontWeight.Bold,
                            color = Color(0xFFE2E8F0)
                        )
                    }
                }
            }

            // ── Center Content: Three Cinema Hub Tiles ──
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .weight(1f),
                verticalArrangement = Arrangement.Center,
                horizontalAlignment = Alignment.CenterHorizontally
            ) {
                Text(
                    text = "Welcome to NXLY Cinema",
                    fontSize = 28.sp,
                    fontWeight = FontWeight.Black,
                    color = Color.White,
                    letterSpacing = 0.5.sp
                )
                Spacer(modifier = Modifier.height(6.dp))
                Text(
                    text = "Choose an experience below • Ultra-fast playback optimized for Android TV",
                    fontSize = 13.5.sp,
                    color = Color(0xFF94A3B8)
                )

                Spacer(modifier = Modifier.height(30.dp))

                Row(
                    modifier = Modifier.fillMaxWidth(0.98f),
                    horizontalArrangement = Arrangement.spacedBy(22.dp)
                ) {
                    // ── Tile 1: Movies & Series ──
                    TvHubCard(
                        modifier = Modifier
                            .weight(1f)
                            .focusRequester(moviesFocusRequester),
                        title = "Movies & Series",
                        subtitle = "HD Hollywood, Bollywood, Bangla & Hindi Dubbed Cinema",
                        badgeText = "CINEMA & SERIES",
                        metaPill = "4K • HD • Dubbed",
                        ctaLabel = "Browse Cinema",
                        badgeColor = Color(0xFF38BDF8),
                        icon = Icons.Default.Movie,
                        accentGradient = listOf(Color(0xFF172D5C), Color(0xFF0A1224)),
                        onClick = onSelectMovies
                    )

                    // ── Tile 2: Live Events ──
                    TvHubCard(
                        modifier = Modifier.weight(1f),
                        title = "Live Events",
                        subtitle = "Live Cricket, Football & Global Tournaments in HD",
                        badgeText = if (liveEvents.isNotEmpty()) "${liveEvents.size} LIVE MATCHES" else "LIVE SPORTS",
                        metaPill = "Auto-Failover Servers",
                        ctaLabel = "Watch Sports",
                        badgeColor = Color(0xFFFB7185),
                        icon = Icons.Default.SportsCricket,
                        accentGradient = listOf(Color(0xFF5B1622), Color(0xFF160A10)),
                        isLiveIndicator = true,
                        onClick = { showEventsOverlay = true }
                    )

                    // ── Tile 3: Live TV ──
                    TvHubCard(
                        modifier = Modifier.weight(1f),
                        title = "Live TV",
                        subtitle = "Local & International News, Sports, Kids & Entertainment",
                        badgeText = "LIVE CHANNELS",
                        metaPill = "Instant Zap • EPG Guide",
                        ctaLabel = "Watch Live TV",
                        badgeColor = Color(0xFF10B981),
                        icon = Icons.Default.Tv,
                        accentGradient = listOf(Color(0xFF084232), Color(0xFF08141A)),
                        isLiveIndicator = true,
                        onClick = handleLiveTvLaunch
                    )
                }
            }

            // ── Bottom Remote Guide ──
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.Center,
                verticalAlignment = Alignment.CenterVertically
            ) {
                TvRemoteKeyHint(keyLabel = "◄ ►", desc = "Navigate")
                Spacer(modifier = Modifier.width(22.dp))
                TvRemoteKeyHint(keyLabel = "OK", desc = "Open")
                Spacer(modifier = Modifier.width(22.dp))
                TvRemoteKeyHint(keyLabel = "▲", desc = "Search")
                Spacer(modifier = Modifier.width(22.dp))
                TvRemoteKeyHint(keyLabel = "BACK", desc = "Exit")
            }
        }

        if (showEventsOverlay) {
            TvLiveEventsOverlay(
                events = liveEvents,
                isLoading = isLoadingEvents,
                onClose = { showEventsOverlay = false },
                onPlay = { event, sUrl ->
                    showEventsOverlay = false
                    onSelectLiveEvent?.invoke(event, sUrl)
                }
            )
        }
    }
}

@Composable
fun TvLiveEventsOverlay(
    events: List<LiveSportItem>,
    isLoading: Boolean,
    onClose: () -> Unit,
    onPlay: (event: LiveSportItem, streamUrl: String) -> Unit
) {
    androidx.activity.compose.BackHandler(enabled = true) {
        onClose()
    }

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(Color(0xFF020408).copy(alpha = 0.97f))
            .padding(horizontal = 40.dp, vertical = 24.dp)
    ) {
        Column(modifier = Modifier.fillMaxSize()) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    IconButton(onClick = onClose) {
                        Icon(Icons.Default.ArrowBack, contentDescription = "Back", tint = Color.White)
                    }
                    Spacer(modifier = Modifier.width(8.dp))
                    Column {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text(
                                text = "LIVE & UPCOMING EVENTS",
                                fontSize = 20.sp,
                                fontWeight = FontWeight.Black,
                                color = Color.White,
                                letterSpacing = 1.sp
                            )
                            Spacer(modifier = Modifier.width(10.dp))
                            Box(
                                modifier = Modifier
                                    .clip(RoundedCornerShape(6.dp))
                                    .background(Color(0xFFEF4444).copy(alpha = 0.2f))
                                    .border(1.dp, Color(0xFFEF4444).copy(alpha = 0.5f), RoundedCornerShape(6.dp))
                                    .padding(horizontal = 8.dp, vertical = 2.dp)
                            ) {
                                Text(
                                    text = "TV EDITION",
                                    color = Color(0xFFEF4444),
                                    fontSize = 10.sp,
                                    fontWeight = FontWeight.Bold
                                )
                            }
                        }
                        Text(
                            text = "Live Cricket, Football & Global Sports Streaming • Press OK to Play",
                            fontSize = 12.sp,
                            color = Color(0xFF94A3B8)
                        )
                    }
                }

                Row(verticalAlignment = Alignment.CenterVertically) {
                    TvRemoteKeyHint(keyLabel = "OK", desc = "Play")
                    Spacer(modifier = Modifier.width(14.dp))
                    TvRemoteKeyHint(keyLabel = "BACK", desc = "Close")
                }
            }

            Spacer(modifier = Modifier.height(18.dp))

            if (isLoading && events.isEmpty()) {
                Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    CircularProgressIndicator(color = Color(0xFFEF4444))
                }
            } else if (events.isEmpty()) {
                Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    Text(
                        text = "No live sports matches currently streaming.",
                        color = Color.Gray,
                        fontSize = 16.sp
                    )
                }
            } else {
                val firstEventFocus = remember { FocusRequester() }
                LaunchedEffect(events) {
                    if (events.isNotEmpty()) {
                        delay(120)
                        try {
                            firstEventFocus.requestFocus()
                        } catch (_: Exception) {}
                    }
                }
                LazyVerticalGrid(
                    columns = GridCells.Fixed(3),
                    modifier = Modifier.fillMaxSize(),
                    horizontalArrangement = Arrangement.spacedBy(16.dp),
                    verticalArrangement = Arrangement.spacedBy(16.dp),
                    contentPadding = PaddingValues(bottom = 20.dp)
                ) {
                    itemsIndexed(events, key = { idx, it -> "tvev_${idx}_${it.id}" }) { idx, item ->
                        TvLiveEventCard(
                            item = item,
                            modifier = if (idx == 0) Modifier.focusRequester(firstEventFocus) else Modifier,
                            onPlay = {
                                val sUrl = item.streamLinks.firstOrNull()?.url ?: ""
                                onPlay(item, sUrl)
                            }
                        )
                    }
                }
            }
        }
    }
}

@Composable
fun TvLiveEventCard(
    item: LiveSportItem,
    modifier: Modifier = Modifier,
    onPlay: () -> Unit
) {
    val interactionSource = remember { MutableInteractionSource() }
    val isFocused by interactionSource.collectIsFocusedAsState()

    val scale by animateFloatAsState(
        targetValue = if (isFocused) 1.035f else 1.0f,
        animationSpec = tween(durationMillis = 110),
        label = "tvEventCardScale"
    )

    val borderBrush = if (isFocused) {
        Brush.horizontalGradient(listOf(Color(0xFFEF4444), Color(0xFFF59E0B)))
    } else {
        Brush.linearGradient(listOf(Color.White.copy(alpha = 0.08f), Color.White.copy(alpha = 0.04f)))
    }

    val isLive = item.matchTime == "LIVE NOW" || item.title.contains("Live", ignoreCase = true)
    val serverCount = item.streamLinks.size

    Surface(
        modifier = modifier
            .fillMaxWidth()
            .graphicsLayer {
                scaleX = scale
                scaleY = scale
            }
            .clip(RoundedCornerShape(14.dp))
            .border(
                width = if (isFocused) 2.dp else 1.dp,
                brush = borderBrush,
                shape = RoundedCornerShape(14.dp)
            )
            .clickable(
                interactionSource = interactionSource,
                indication = null,
                onClick = onPlay
            )
            .focusable(interactionSource = interactionSource),
        color = if (isFocused) Color(0xFF1E1424) else Color(0xFF0F1524),
        shape = RoundedCornerShape(14.dp)
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(14.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = item.league.ifBlank { "International Sports" },
                    fontSize = 11.sp,
                    color = Color(0xFF94A3B8),
                    maxLines = 1,
                    modifier = Modifier.weight(1f)
                )

                if (isLive) {
                    Box(
                        modifier = Modifier
                            .clip(RoundedCornerShape(4.dp))
                            .background(Color(0xFFEF4444).copy(alpha = 0.25f))
                            .padding(horizontal = 6.dp, vertical = 2.dp)
                    ) {
                        Text(
                            text = "LIVE NOW",
                            color = Color(0xFFEF4444),
                            fontSize = 10.sp,
                            fontWeight = FontWeight.Black
                        )
                    }
                } else {
                    Text(
                        text = item.matchTime.ifBlank { "UPCOMING" },
                        color = Color(0xFF38BDF8),
                        fontSize = 10.5.sp,
                        fontWeight = FontWeight.Bold
                    )
                }
            }

            Spacer(modifier = Modifier.height(10.dp))

            Text(
                text = item.matchTitle,
                fontSize = 14.5.sp,
                fontWeight = FontWeight.Bold,
                color = if (isFocused) Color.White else Color(0xFFE2E8F0),
                maxLines = 2
            )

            Spacer(modifier = Modifier.height(12.dp))

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = if (serverCount > 1) "$serverCount Servers (Auto-Failover)" else "1 Server Available",
                    fontSize = 11.sp,
                    color = if (serverCount > 1) Color(0xFF10B981) else Color(0xFF64748B),
                    fontWeight = FontWeight.SemiBold
                )

                Box(
                    modifier = Modifier
                        .size(28.dp)
                        .clip(CircleShape)
                        .background(if (isFocused) Color(0xFFEF4444) else Color(0xFF1E293B)),
                    contentAlignment = Alignment.Center
                ) {
                    Icon(
                        imageVector = Icons.Default.PlayArrow,
                        contentDescription = null,
                        tint = Color.White,
                        modifier = Modifier.size(16.dp)
                    )
                }
            }
        }
    }
}

/**
 * Individual remote-focusable hub card with scale & glowing border on D-pad focus
 */
@Composable
fun TvHubCard(
    modifier: Modifier = Modifier,
    title: String,
    subtitle: String,
    badgeText: String,
    metaPill: String = "",
    ctaLabel: String = "Press OK to Open",
    badgeColor: Color,
    icon: androidx.compose.ui.graphics.vector.ImageVector,
    accentGradient: List<Color>,
    isLiveIndicator: Boolean = false,
    onClick: () -> Unit
) {
    val interactionSource = remember { MutableInteractionSource() }
    val isFocused by interactionSource.collectIsFocusedAsState()

    val scale by animateFloatAsState(
        targetValue = if (isFocused) 1.045f else 1.0f,
        animationSpec = tween(durationMillis = 120),
        label = "cardScale"
    )

    val borderColor = if (isFocused) badgeColor else Color.White.copy(alpha = 0.09f)
    val borderWidth = if (isFocused) 3.dp else 1.dp

    Box(
        modifier = modifier
            .graphicsLayer {
                scaleX = scale
                scaleY = scale
            }
            .height(258.dp)
            .clip(RoundedCornerShape(24.dp))
            .background(
                Brush.verticalGradient(
                    if (isFocused) listOf(accentGradient[0].copy(alpha = 0.98f), accentGradient[1])
                    else listOf(accentGradient[0].copy(alpha = 0.45f), Color(0xFF0A101D))
                )
            )
            .border(borderWidth, borderColor, RoundedCornerShape(24.dp))
            .clickable(
                interactionSource = interactionSource,
                indication = null,
                onClick = onClick
            )
            .focusable(interactionSource = interactionSource)
            .padding(24.dp)
    ) {
        Column(
            modifier = Modifier.fillMaxSize(),
            verticalArrangement = Arrangement.SpaceBetween
        ) {
            // Header Row: Badge & Icon
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    modifier = Modifier
                        .clip(RoundedCornerShape(999.dp))
                        .background(badgeColor.copy(alpha = 0.18f))
                        .border(1.dp, badgeColor.copy(alpha = 0.55f), RoundedCornerShape(999.dp))
                        .padding(horizontal = 10.dp, vertical = 4.dp)
                ) {
                    if (isLiveIndicator) {
                        Box(
                            modifier = Modifier
                                .size(7.dp)
                                .clip(CircleShape)
                                .background(badgeColor)
                        )
                        Spacer(modifier = Modifier.width(6.dp))
                    }
                    Text(
                        text = badgeText,
                        color = badgeColor,
                        fontSize = 10.5.sp,
                        fontWeight = FontWeight.Black,
                        letterSpacing = 0.6.sp,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis
                    )
                }

                Box(
                    modifier = Modifier
                        .size(48.dp)
                        .clip(RoundedCornerShape(14.dp))
                        .background(if (isFocused) badgeColor else Color.White.copy(alpha = 0.08f)),
                    contentAlignment = Alignment.Center
                ) {
                    Icon(
                        imageVector = icon,
                        contentDescription = null,
                        tint = if (isFocused) Color(0xFF041016) else Color.White,
                        modifier = Modifier.size(26.dp)
                    )
                }
            }

            // Bottom Content
            Column {
                Text(
                    text = title,
                    fontSize = 24.sp,
                    fontWeight = FontWeight.Black,
                    color = Color.White
                )
                Spacer(modifier = Modifier.height(5.dp))
                Text(
                    text = subtitle,
                    fontSize = 12.5.sp,
                    color = Color(0xFFCBD5E1),
                    lineHeight = 18.sp,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis
                )
                Spacer(modifier = Modifier.height(14.dp))

                if (isFocused) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        modifier = Modifier
                            .clip(RoundedCornerShape(10.dp))
                            .background(badgeColor)
                            .padding(horizontal = 14.dp, vertical = 7.dp)
                    ) {
                        Icon(
                            imageVector = Icons.Default.PlayArrow,
                            contentDescription = null,
                            tint = Color(0xFF041016),
                            modifier = Modifier.size(16.dp)
                        )
                        Spacer(modifier = Modifier.width(6.dp))
                        Text(
                            text = ctaLabel,
                            fontSize = 12.sp,
                            fontWeight = FontWeight.Black,
                            color = Color(0xFF041016)
                        )
                    }
                } else if (metaPill.isNotBlank()) {
                    Text(
                        text = metaPill,
                        fontSize = 11.5.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = badgeColor.copy(alpha = 0.85f)
                    )
                }
            }
        }
    }
}

@Composable
fun TvRemoteKeyHint(keyLabel: String, desc: String) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Box(
            modifier = Modifier
                .clip(RoundedCornerShape(6.dp))
                .background(Color.White.copy(alpha = 0.12f))
                .border(1.dp, Color.White.copy(alpha = 0.2f), RoundedCornerShape(6.dp))
                .padding(horizontal = 8.dp, vertical = 2.dp)
        ) {
            Text(
                text = keyLabel,
                color = Color.White,
                fontSize = 11.sp,
                fontWeight = FontWeight.Bold
            )
        }
        Spacer(modifier = Modifier.width(6.dp))
        Text(
            text = desc,
            color = Color(0xFF64748B),
            fontSize = 12.sp
        )
    }
}

