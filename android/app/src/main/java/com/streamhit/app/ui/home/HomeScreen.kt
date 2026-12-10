package com.streamhit.app.ui.home

import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.*
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.focusable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsFocusedAsState
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.*
import androidx.compose.ui.res.painterResource
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowBack
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Share
import androidx.compose.material.icons.filled.SportsCricket
import androidx.compose.material.icons.filled.Tv
import com.streamhit.app.data.model.SubjectSummary
import com.streamhit.app.ui.components.AppShareDialog
import com.streamhit.app.ui.components.AppBrandHeader
import androidx.compose.material3.*
import androidx.compose.material3.pulltorefresh.PullToRefreshContainer
import androidx.compose.material3.pulltorefresh.rememberPullToRefreshState
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.draw.clipToBounds
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import com.streamhit.app.data.local.HomeCacheManager
import com.streamhit.app.data.local.RecentHistoryManager
import com.streamhit.app.data.local.WatchHistoryItem
import com.streamhit.app.data.model.BannerItem
import com.streamhit.app.data.model.HomeSection
import com.streamhit.app.data.repository.MovieRepository
import com.streamhit.app.ui.components.HeroBannerSlider
import com.streamhit.app.ui.components.MediaCard
import com.streamhit.app.ui.components.SectionHeader
import com.streamhit.app.ui.theme.*

@Composable
fun rememberShimmerBrush(): Brush {
    val transition = rememberInfiniteTransition(label = "shimmer")
    val translateAnim by transition.animateFloat(
        initialValue = 0f,
        targetValue = 1000f,
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = 1200, easing = FastOutSlowInEasing),
            repeatMode = RepeatMode.Restart
        ),
        label = "shimmer_anim"
    )
    return Brush.linearGradient(
        colors = listOf(
            Color(0xFF161C2C),
            Color(0xFF28344E),
            Color(0xFF161C2C)
        ),
        start = Offset(translateAnim - 350f, translateAnim - 350f),
        end = Offset(translateAnim, translateAnim)
    )
}

@Composable
fun HomeScreenShimmer(brush: Brush) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(BgDark)
            .padding(horizontal = 14.dp, vertical = 10.dp)
    ) {
        // Search bar skeleton
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(44.dp)
                .clip(RoundedCornerShape(24.dp))
                .background(brush)
        )
        Spacer(modifier = Modifier.height(14.dp))

        // Category pills skeleton
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            repeat(5) {
                Box(
                    modifier = Modifier
                        .width(72.dp)
                        .height(30.dp)
                        .clip(RoundedCornerShape(16.dp))
                        .background(brush)
                )
            }
        }
        Spacer(modifier = Modifier.height(16.dp))

        // Hero banner skeleton
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(215.dp)
                .clip(RoundedCornerShape(16.dp))
                .background(brush)
        )
        Spacer(modifier = Modifier.height(22.dp))

        // Section title skeleton
        Box(
            modifier = Modifier
                .width(140.dp)
                .height(20.dp)
                .clip(RoundedCornerShape(4.dp))
                .background(brush)
        )
        Spacer(modifier = Modifier.height(14.dp))

        // Media cards skeleton row
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            repeat(4) {
                Column {
                    Box(
                        modifier = Modifier
                            .width(115.dp)
                            .height(165.dp)
                            .clip(RoundedCornerShape(10.dp))
                            .background(brush)
                    )
                    Spacer(modifier = Modifier.height(6.dp))
                    Box(
                        modifier = Modifier
                            .width(80.dp)
                            .height(12.dp)
                            .clip(RoundedCornerShape(3.dp))
                            .background(brush)
                    )
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun HomeScreen(
    repository: MovieRepository,
    onMediaClick: (detailPath: String, subjectId: String, subjectType: Int) -> Unit,
    onPlayDirect: (
        streamUrl: String,
        title: String,
        subjectId: String,
        detailPath: String,
        coverUrl: String,
        seasonNum: Int,
        episodeNum: Int,
        startPositionMs: Long,
        dubLanguage: String?,
        dubSubjectId: String?,
        dubDetailPath: String?,
        dubName: String?
    ) -> Unit = { _, _, _, _, _, _, _, _, _, _, _, _ -> },
    onNavigateToSearch: () -> Unit = {},
    onNavigateToLiveEvents: () -> Unit = {},
    onNavigateToLiveTv: (() -> Unit)? = null,
    onBackToTvHub: (() -> Unit)? = null,
    onSelectLiveEvent: (com.streamhit.app.data.model.LiveSportItem, List<com.streamhit.app.data.model.LiveSportItem>) -> Unit = { _, _ -> },
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val isTvDevice = remember { com.streamhit.app.util.DeviceUtils.isTvDevice(context) }
    val gridCols = if (isTvDevice) 5 else 3
    val rowCardWidth = if (isTvDevice) 142.dp else 118.dp
    var banners by remember { mutableStateOf<List<BannerItem>>(emptyList()) }
    var sections by remember { mutableStateOf<List<HomeSection>>(emptyList()) }
    var recentHistory by remember { mutableStateOf<List<WatchHistoryItem>>(emptyList()) }
    var liveSports by remember { mutableStateOf<List<com.streamhit.app.data.model.LiveSportItem>>(emptyList()) }
    var isLoading by remember { mutableStateOf(true) }
    var selectedCategoryIndex by remember { mutableStateOf(0) }
    var showShareDialog by remember { mutableStateOf(false) }

    val pullRefreshState = rememberPullToRefreshState()

    val categories = listOf("Trending", "Movies", "TV Shows", "Bengali", "Hindi Dub", "Anime")
    val categoryIcons = listOf("🔥", "🎬", "📺", "🇧🇩", "🇮🇳", "⚡")

    val listState = rememberLazyListState()
    val categoryData = remember { mutableStateMapOf<Int, List<SubjectSummary>>() }
    val categoryPageMap = remember { mutableStateMapOf<Int, Int>() }
    val canLoadMoreMap = remember { mutableStateMapOf<Int, Boolean>() }
    var isCategoryLoading by remember { mutableStateOf(false) }
    var isLoadingMoreCategory by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()

    fun fetchCategory(catIndex: Int, page: Int = 1, append: Boolean = false) {
        val cat = categories[catIndex]
        scope.launch {
            if (!append) isCategoryLoading = true else isLoadingMoreCategory = true
            val items = if (catIndex == 0) {
                repository.filterContent(page = page, sort = "recommend")
            } else {
                repository.getCategoryContent(cat, page = page)
            }
            if (append) {
                val cur = categoryData[catIndex] ?: emptyList()
                val combined = (cur + items).distinctBy { it.subjectId.ifEmpty { it.detailPath } }
                if (combined.size == cur.size || items.isEmpty()) {
                    canLoadMoreMap[catIndex] = false
                }
                categoryData[catIndex] = combined
            } else {
                categoryData[catIndex] = items
                canLoadMoreMap[catIndex] = items.isNotEmpty()
            }
            categoryPageMap[catIndex] = page
            isCategoryLoading = false
            isLoadingMoreCategory = false
        }
    }

    LaunchedEffect(selectedCategoryIndex) {
        listState.scrollToItem(0)
        if (!categoryData.containsKey(selectedCategoryIndex)) {
            fetchCategory(selectedCategoryIndex, page = 1)
        }
    }

    val shouldLoadMore = remember {
        derivedStateOf {
            val layoutInfo = listState.layoutInfo
            val totalItems = layoutInfo.totalItemsCount
            val lastVisibleItemIndex = layoutInfo.visibleItemsInfo.lastOrNull()?.index ?: 0
            val canLoadMore = canLoadMoreMap[selectedCategoryIndex] ?: true
            totalItems > 0 && lastVisibleItemIndex >= totalItems - 3 && canLoadMore
        }
    }

    LaunchedEffect(shouldLoadMore.value) {
        if (shouldLoadMore.value && !isCategoryLoading && !isLoadingMoreCategory) {
            val curPage = categoryPageMap[selectedCategoryIndex] ?: 1
            fetchCategory(selectedCategoryIndex, page = curPage + 1, append = true)
        }
    }

    suspend fun refreshHomeFeed() {
        if (selectedCategoryIndex > 0) {
            fetchCategory(selectedCategoryIndex, page = 1)
            return
        }
        try {
            coroutineScope {
                val histDef = async { RecentHistoryManager.getRecentHistory(context) }
                val bDef = async { repository.getBanners() }
                val sDef = async { repository.getHomeFeed() }
                recentHistory = histDef.await()
                val b = bDef.await()
                val s = sDef.await()
                val finalBanners = if (b.isNotEmpty()) b else (s.firstOrNull { it.banner != null && it.banner.items.isNotEmpty() }?.banner?.items ?: emptyList())
                if (finalBanners.isNotEmpty() || s.isNotEmpty()) {
                    banners = finalBanners
                    sections = s
                    HomeCacheManager.saveHomeCache(context, finalBanners, s)
                }
            }
        } catch (_: Exception) {}
    }

    if (pullRefreshState.isRefreshing) {
        LaunchedEffect(true) {
            val startTime = System.currentTimeMillis()
            refreshHomeFeed()
            val elapsed = System.currentTimeMillis() - startTime
            if (elapsed < 350) delay(350 - elapsed)
            pullRefreshState.endRefresh()
        }
    }

    // Live refresh when returning to HomeScreen from PlayerActivity
    val lifecycleOwner = androidx.compose.ui.platform.LocalLifecycleOwner.current
    DisposableEffect(lifecycleOwner) {
        val observer = androidx.lifecycle.LifecycleEventObserver { _, event ->
            if (event == androidx.lifecycle.Lifecycle.Event.ON_RESUME) {
                recentHistory = RecentHistoryManager.getRecentHistory(context)
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose {
            lifecycleOwner.lifecycle.removeObserver(observer)
        }
    }

    LaunchedEffect(Unit) {
        recentHistory = RecentHistoryManager.getRecentHistory(context)
        val cachedBanners = HomeCacheManager.getCachedBanners(context)
        val cachedSections = HomeCacheManager.getCachedSections(context)
        val isExpired = HomeCacheManager.isCacheExpired(context)

        // Show cache instantly if available
        if (cachedBanners.isNotEmpty() || cachedSections.isNotEmpty()) {
            banners = cachedBanners
            sections = cachedSections
            val seedItems = cachedSections.flatMap { it.subjects ?: emptyList() }
            if (seedItems.isNotEmpty() && !categoryData.containsKey(0)) {
                categoryData[0] = seedItems
            }
            isLoading = false
        }

        // Fetch fresh data once a day (or if cache is empty)
        if (isExpired || cachedSections.isEmpty()) {
            try {
                val b = repository.getBanners()
                val s = repository.getHomeFeed()
                val finalBanners = if (b.isNotEmpty()) b else (s.firstOrNull { it.banner != null && it.banner.items.isNotEmpty() }?.banner?.items ?: emptyList())
                if (finalBanners.isNotEmpty() || s.isNotEmpty()) {
                    banners = finalBanners
                    sections = s
                    val seedItems = s.flatMap { it.subjects ?: emptyList() }
                    if (seedItems.isNotEmpty() && (categoryData[0]?.isEmpty() != false)) {
                        categoryData[0] = seedItems
                    }
                    HomeCacheManager.saveHomeCache(context, finalBanners, s)
                }
            } catch (_: Exception) {}
            isLoading = false
        }

        if (!categoryData.containsKey(0)) {
            fetchCategory(0, page = 1)
        }
        try {
            liveSports = repository.getLiveSports()
        } catch (_: Exception) {}
    }

    if (isLoading) {
        val shimmerBrush = rememberShimmerBrush()
        HomeScreenShimmer(shimmerBrush)
        return
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(BgDark)
    ) {
        // Ultra-compact Luxury Cinema Header (Brand + Search Capsule + Share)
        Surface(
            color = Color(0xFF070B14).copy(alpha = 0.98f),
            border = androidx.compose.foundation.BorderStroke(0.8.dp, Color.White.copy(alpha = 0.05f)),
            modifier = Modifier.fillMaxWidth()
        ) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .statusBarsPadding()
                    .padding(horizontal = 14.dp, vertical = 5.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                // Left: TV Hub Back (on TV) + Logo & Typography
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    if (isTvDevice && onBackToTvHub != null) {
                        val hubInteraction = remember { MutableInteractionSource() }
                        val isHubFocused by hubInteraction.collectIsFocusedAsState()
                        Surface(
                            shape = RoundedCornerShape(12.dp),
                            color = if (isHubFocused) Color(0xFF00F0FF).copy(alpha = 0.25f) else Color.White.copy(alpha = 0.08f),
                            border = androidx.compose.foundation.BorderStroke(
                                if (isHubFocused) 2.dp else 1.dp,
                                if (isHubFocused) Color(0xFF00F0FF) else Color.White.copy(alpha = 0.14f)
                            ),
                            modifier = Modifier
                                .clickable(interactionSource = hubInteraction, indication = null) { onBackToTvHub() }
                                .focusable(interactionSource = hubInteraction)
                        ) {
                            Row(
                                modifier = Modifier.padding(horizontal = 10.dp, vertical = 5.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(4.dp)
                            ) {
                                Icon(
                                    imageVector = Icons.Default.ArrowBack,
                                    contentDescription = "TV Hub",
                                    tint = if (isHubFocused) Color(0xFF00F0FF) else Color.White,
                                    modifier = Modifier.size(14.dp)
                                )
                                Text(
                                    text = "Hub",
                                    color = Color.White,
                                    fontSize = 12.sp,
                                    fontWeight = FontWeight.Bold
                                )
                            }
                        }
                    }

                    Box(
                        modifier = Modifier
                            .size(24.dp)
                            .clip(RoundedCornerShape(6.dp))
                            .background(Color.White)
                    ) {
                        Image(
                            painter = painterResource(id = com.streamhit.app.R.drawable.app_logo),
                            contentDescription = "NXLY",
                            contentScale = ContentScale.Fit,
                            modifier = Modifier.fillMaxSize()
                        )
                    }
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(
                            text = "NXLY",
                            color = Color.White,
                            fontSize = if (isTvDevice) 16.5.sp else 15.sp,
                            fontWeight = FontWeight.Black,
                            letterSpacing = 0.5.sp
                        )
                        Text(
                            text = " STREAM",
                            color = AccentEmerald,
                            fontSize = if (isTvDevice) 16.5.sp else 15.sp,
                            fontWeight = FontWeight.Black,
                            letterSpacing = 0.5.sp
                        )
                    }
                }

                // Right: Focusable Search, Live TV (on TV), & Share
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    if (isTvDevice && onNavigateToLiveTv != null) {
                        val tvInteraction = remember { MutableInteractionSource() }
                        val isTvBtnFocused by tvInteraction.collectIsFocusedAsState()
                        Surface(
                            shape = RoundedCornerShape(20.dp),
                            color = if (isTvBtnFocused) AccentEmerald.copy(alpha = 0.28f) else Color.White.copy(alpha = 0.08f),
                            border = androidx.compose.foundation.BorderStroke(
                                if (isTvBtnFocused) 2.dp else 1.dp,
                                if (isTvBtnFocused) AccentEmerald else Color.White.copy(alpha = 0.14f)
                            ),
                            modifier = Modifier
                                .clickable(interactionSource = tvInteraction, indication = null) { onNavigateToLiveTv() }
                                .focusable(interactionSource = tvInteraction)
                        ) {
                            Row(
                                modifier = Modifier.padding(horizontal = 12.dp, vertical = 5.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(5.dp)
                            ) {
                                Icon(
                                    imageVector = Icons.Default.Tv,
                                    contentDescription = "Live TV",
                                    tint = AccentEmerald,
                                    modifier = Modifier.size(14.dp)
                                )
                                Text(
                                    text = "Live TV",
                                    color = Color.White,
                                    fontSize = 12.sp,
                                    fontWeight = FontWeight.Bold
                                )
                            }
                        }
                    }

                    val searchInteraction = remember { MutableInteractionSource() }
                    val isSearchFocused by searchInteraction.collectIsFocusedAsState()
                    Surface(
                        shape = RoundedCornerShape(20.dp),
                        color = if (isSearchFocused) Color(0xFF00F0FF).copy(alpha = 0.25f) else Color.White.copy(alpha = 0.08f),
                        border = androidx.compose.foundation.BorderStroke(
                            if (isSearchFocused) 2.dp else 1.dp,
                            if (isSearchFocused) Color(0xFF00F0FF) else Color.White.copy(alpha = 0.12f)
                        ),
                        modifier = Modifier
                            .clickable(interactionSource = searchInteraction, indication = null) { onNavigateToSearch() }
                            .focusable(interactionSource = searchInteraction)
                    ) {
                        Row(
                            modifier = Modifier.padding(horizontal = if (isTvDevice) 13.dp else 10.dp, vertical = 5.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(5.dp)
                        ) {
                            Icon(
                                imageVector = Icons.Default.Search,
                                contentDescription = "Search",
                                tint = AccentCyan,
                                modifier = Modifier.size(if (isTvDevice) 14.dp else 13.dp)
                            )
                            Text(
                                text = "Search...",
                                color = if (isSearchFocused) Color.White else TextMuted,
                                fontSize = if (isTvDevice) 12.sp else 11.5.sp,
                                fontWeight = FontWeight.Medium
                            )
                        }
                    }

                    if (!isTvDevice) {
                        Surface(
                            shape = RoundedCornerShape(16.dp),
                            color = AccentEmerald.copy(alpha = 0.15f),
                            border = androidx.compose.foundation.BorderStroke(1.dp, AccentEmerald.copy(alpha = 0.50f)),
                            modifier = Modifier.clickable { showShareDialog = true }
                        ) {
                            Row(
                                modifier = Modifier.padding(horizontal = 9.dp, vertical = 4.5.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(4.dp)
                            ) {
                                Icon(
                                    imageVector = Icons.Default.Share,
                                    contentDescription = "Share",
                                    tint = AccentEmerald,
                                    modifier = Modifier.size(13.dp)
                                )
                                Text(
                                    text = "Share",
                                    color = AccentEmerald,
                                    fontSize = 11.sp,
                                    fontWeight = FontWeight.Bold
                                )
                            }
                        }
                    }
                }
            }
        }

        Box(
            modifier = Modifier
                .fillMaxSize()
                .clipToBounds()
                .then(if (!isTvDevice) Modifier.nestedScroll(pullRefreshState.nestedScrollConnection) else Modifier)
        ) {
            LazyColumn(
                state = listState,
                modifier = Modifier
                    .fillMaxSize()
                    .background(BgDark),
                contentPadding = PaddingValues(bottom = 90.dp)
            ) {
        // Category Filter Row (Directly below header - saves massive space)
        item {
            LazyRow(
                horizontalArrangement = Arrangement.spacedBy(6.dp),
                contentPadding = PaddingValues(horizontal = 14.dp, vertical = 6.dp)
            ) {
                itemsIndexed(categories) { index, cat ->
                    val isSelected = selectedCategoryIndex == index
                    val interactionSource = remember { MutableInteractionSource() }
                    val isPressed by interactionSource.collectIsPressedAsState()
                    val isFocused by interactionSource.collectIsFocusedAsState()

                    val chipScale by animateFloatAsState(
                        targetValue = when {
                            isPressed -> 0.94f
                            isFocused -> 1.07f
                            else -> 1.0f
                        },
                        animationSpec = tween(durationMillis = 100),
                        label = "catChipScale"
                    )

                    val bgColor by animateColorAsState(
                        targetValue = when {
                            isFocused -> Color(0xFF00F0FF).copy(alpha = 0.30f)
                            isSelected -> AccentEmerald.copy(alpha = 0.22f)
                            else -> Color.White.copy(alpha = 0.04f)
                        },
                        label = "catBg"
                    )
                    val borderColor by animateColorAsState(
                        targetValue = when {
                            isFocused -> Color(0xFF00F0FF)
                            isSelected -> AccentEmerald
                            else -> Color.White.copy(alpha = 0.10f)
                        },
                        label = "catBorder"
                    )
                    val textColor by animateColorAsState(
                        targetValue = when {
                            isFocused -> Color.White
                            isSelected -> AccentEmerald
                            else -> TextSecondary
                        },
                        label = "catText"
                    )

                    Surface(
                        shape = RoundedCornerShape(14.dp),
                        color = bgColor,
                        border = androidx.compose.foundation.BorderStroke(if (isFocused) 2.5.dp else 1.dp, borderColor),
                        modifier = Modifier
                            .graphicsLayer {
                                scaleX = chipScale
                                scaleY = chipScale
                            }
                            .clickable(
                                interactionSource = interactionSource,
                                indication = null
                            ) { selectedCategoryIndex = index }
                            .focusable(interactionSource = interactionSource)
                    ) {
                        Row(
                            modifier = Modifier.padding(horizontal = 11.dp, vertical = 6.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(5.dp)
                        ) {
                            Text(
                                text = categoryIcons[index],
                                fontSize = if (isFocused) 13.sp else 11.5.sp
                            )
                            Text(
                                text = cat,
                                color = textColor,
                                fontSize = if (isFocused) 12.5.sp else 11.5.sp,
                                fontWeight = if (isSelected || isFocused) FontWeight.Black else FontWeight.Medium
                            )
                        }
                    }
                }
            }
        }

        // Hero Banner
        if (banners.isNotEmpty() && selectedCategoryIndex == 0) {
            item {
                HeroBannerSlider(
                    banners = banners,
                    onBannerClick = { item ->
                        val path = item.detailPath.ifEmpty { item.subjectId }
                        onMediaClick(path, item.subjectId, item.subjectType)
                    }
                )
            }
        }

        // Continue Watching / Recently Viewed
        if (recentHistory.isNotEmpty() && selectedCategoryIndex == 0) {
            item {
                Column(modifier = Modifier.padding(vertical = 12.dp)) {
                    SectionHeader(title = "Continue Watching")

                    LazyRow(
                        contentPadding = PaddingValues(horizontal = if (isTvDevice) 24.dp else 16.dp),
                        horizontalArrangement = Arrangement.spacedBy(12.dp)
                    ) {
                        itemsIndexed(recentHistory, key = { idx, item -> "hist_${idx}_${item.subjectId.ifEmpty { item.detailPath }}_${item.seasonNum}_${item.episodeNum}" }) { _, item ->
                            ContinueWatchingCard(
                                item = item,
                                onClick = {
                                    val path = item.detailPath.ifEmpty { item.subjectId }
                                    onMediaClick(path, item.subjectId, item.subjectType)
                                },
                                onResumeClick = {
                                    val path = item.detailPath.ifEmpty { item.subjectId }
                                    onPlayDirect(
                                        item.streamUrl,
                                        item.title,
                                        item.subjectId,
                                        path,
                                        item.coverUrl,
                                        item.seasonNum,
                                        item.episodeNum,
                                        item.positionMs,
                                        item.dubLanguage,
                                        item.dubSubjectId,
                                        item.dubDetailPath,
                                        item.dubName
                                    )
                                }
                            )
                        }
                    }
                }
            }
        }

        // Live Sports & Events Section (After Continue Watching)
        if (liveSports.isNotEmpty() && selectedCategoryIndex == 0) {
            item {
                Column(modifier = Modifier.padding(vertical = 10.dp)) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 16.dp, vertical = 6.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Box(
                                modifier = Modifier
                                    .size(8.dp)
                                    .clip(CircleShape)
                                    .background(Color(0xFFEF4444))
                            )
                            Spacer(modifier = Modifier.width(8.dp))
                            Text(
                                text = "LIVE EVENTS",
                                fontSize = 15.sp,
                                fontWeight = FontWeight.Black,
                                color = Color.White,
                                letterSpacing = 0.5.sp
                            )
                        }
                        Text(
                            text = "View All →",
                            color = Color(0xFF00E5FF),
                            fontSize = 13.sp,
                            fontWeight = FontWeight.Bold,
                            modifier = Modifier
                                .clickable { onNavigateToLiveEvents() }
                                .padding(4.dp)
                        )
                    }

                    LazyRow(
                        contentPadding = PaddingValues(horizontal = if (isTvDevice) 24.dp else 16.dp),
                        horizontalArrangement = Arrangement.spacedBy(12.dp)
                    ) {
                        itemsIndexed(liveSports.take(8), key = { idx, sport -> "sport_${idx}_${sport.id}" }) { _, sport ->
                            HomeLiveEventCard(
                                item = sport,
                                onClick = { onSelectLiveEvent(sport, liveSports) }
                            )
                        }
                    }
                }
            }
        }

        // Share App Invite Card (Mobile only - cleaner cinema look on TV)
        if (selectedCategoryIndex == 0 && !isTvDevice) {
            item {
                Surface(
                    shape = RoundedCornerShape(16.dp),
                    color = Color(0xFF0F1524),
                    border = androidx.compose.foundation.BorderStroke(
                        0.8.dp,
                        Brush.horizontalGradient(
                            listOf(
                                AccentEmerald.copy(alpha = 0.45f),
                                AccentCyan.copy(alpha = 0.45f),
                                Color.White.copy(alpha = 0.05f)
                            )
                        )
                    ),
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 14.dp, vertical = 6.dp)
                        .clickable { showShareDialog = true }
                ) {
                    Row(
                        modifier = Modifier.padding(14.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Box(
                            modifier = Modifier
                                .size(40.dp)
                                .clip(CircleShape)
                                .background(
                                    Brush.linearGradient(
                                        listOf(AccentEmerald.copy(alpha = 0.25f), AccentCyan.copy(alpha = 0.15f))
                                    )
                                )
                                .border(1.dp, AccentEmerald.copy(alpha = 0.35f), CircleShape),
                            contentAlignment = Alignment.Center
                        ) {
                            Icon(
                                imageVector = Icons.Default.Share,
                                contentDescription = null,
                                tint = AccentEmerald,
                                modifier = Modifier.size(18.dp)
                            )
                        }
                        Spacer(modifier = Modifier.width(12.dp))
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = "Invite Friends & Stream Free",
                                color = Color.White,
                                fontWeight = FontWeight.Bold,
                                fontSize = 13.5.sp
                            )
                            Text(
                                text = "Share NXLY with family & friends! 🍿",
                                color = TextSecondary,
                                fontSize = 11.sp
                            )
                        }
                        Box(
                            modifier = Modifier
                                .clip(RoundedCornerShape(20.dp))
                                .background(
                                    Brush.horizontalGradient(listOf(AccentEmerald, AccentCyan))
                                )
                                .clickable { showShareDialog = true }
                                .padding(horizontal = 14.dp, vertical = 6.dp)
                        ) {
                            Text(
                                text = "Share",
                                color = Color.Black,
                                fontWeight = FontWeight.Black,
                                fontSize = 11.5.sp
                            )
                        }
                    }
                }
            }
        }

        if (selectedCategoryIndex == 0) {
            // Home Sections (Trending Movies & Series)
            val nonEmptySections = sections.filter { !it.subjects.isNullOrEmpty() }
            itemsIndexed(
                items = nonEmptySections,
                key = { idx, sec -> "sec_${idx}_${sec.title ?: ""}" }
            ) { sectionIndex, section ->
                val subjects = section.subjects ?: emptyList()
                val title = section.title ?: "Trending"
                val isRankedSection = sectionIndex == 0 || title.contains("Top", ignoreCase = true) || title.contains("Trending", ignoreCase = true)

                Column(modifier = Modifier.padding(vertical = if (isTvDevice) 8.dp else 4.dp)) {
                    SectionHeader(title = title)

                    LazyRow(
                        contentPadding = PaddingValues(horizontal = if (isTvDevice) 24.dp else 14.dp),
                        horizontalArrangement = Arrangement.spacedBy(if (isTvDevice) 14.dp else 10.dp)
                    ) {
                        itemsIndexed(
                            items = subjects,
                            key = { idx, s -> "${sectionIndex}_${idx}_${s.subjectId.ifEmpty { s.detailPath }}" }
                        ) { index, subject ->
                            MediaCard(
                                item = subject,
                                modifier = Modifier.width(rowCardWidth),
                                rankNumber = if (isRankedSection && index < 10) (index + 1) else null,
                                onClick = {
                                    val path = subject.detailPath.ifEmpty { subject.subjectId }
                                    onMediaClick(path, subject.subjectId, subject.subjectType)
                                }
                            )
                        }
                    }
                }
            }

            if (sections.isEmpty() && (categoryData[0]?.isEmpty() != false)) {
                item {
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(top = 100.dp),
                        contentAlignment = Alignment.Center
                    ) {
                        Text(
                            text = "No content found. Check connection.",
                            color = TextMuted,
                            fontSize = 14.sp
                        )
                    }
                }
            } else {
                // Responsive Grid: 5-Column Cinema Grid on Android TV, 3-Column on Phone
                val homeGridItems = categoryData[0] ?: emptyList()
                if (homeGridItems.isNotEmpty()) {
                    item(key = "home_grid_hdr") {
                        SectionHeader(title = "🔥 Popular & Latest Releases")
                    }

                    val chunked = homeGridItems.chunked(gridCols)
                    itemsIndexed(
                        items = chunked,
                        key = { rIdx, rowItems -> "hrow_${rIdx}_${rowItems.firstOrNull()?.subjectId ?: ""}" }
                    ) { _, rowItems ->
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(horizontal = if (isTvDevice) 24.dp else 12.dp, vertical = if (isTvDevice) 7.dp else 4.dp),
                            horizontalArrangement = Arrangement.spacedBy(if (isTvDevice) 14.dp else 8.dp)
                        ) {
                            rowItems.forEach { subject ->
                                Box(modifier = Modifier.weight(1f)) {
                                    MediaCard(
                                        item = subject,
                                        modifier = Modifier.fillMaxWidth(),
                                        onClick = {
                                            val path = subject.detailPath.ifEmpty { subject.subjectId }
                                            onMediaClick(path, subject.subjectId, subject.subjectType)
                                        }
                                    )
                                }
                            }
                            repeat(gridCols - rowItems.size) {
                                Spacer(modifier = Modifier.weight(1f))
                            }
                        }
                    }

                    if (isLoadingMoreCategory) {
                        item {
                            Box(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(vertical = 18.dp),
                                contentAlignment = Alignment.Center
                            ) {
                                Row(
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                                ) {
                                    CircularProgressIndicator(
                                        modifier = Modifier.size(20.dp),
                                        color = AccentEmerald,
                                        strokeWidth = 2.dp
                                    )
                                    Text(
                                        text = "Loading more titles...",
                                        color = TextSecondary,
                                        fontSize = 12.sp,
                                        fontWeight = FontWeight.Medium
                                    )
                                }
                            }
                        }
                    }
                }
            }
        } else {
            // Dedicated Rich Category View (Bengali, Hindi Dub, Anime, Movies, TV Shows)
            val catItems = categoryData[selectedCategoryIndex] ?: emptyList()

            item {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 16.dp, vertical = 10.dp),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Box(
                            modifier = Modifier
                                .width(3.5.dp)
                                .height(18.dp)
                                .background(
                                    Brush.verticalGradient(listOf(AccentCyan, AccentEmerald)),
                                    RoundedCornerShape(2.dp)
                                )
                        )
                        Spacer(modifier = Modifier.width(8.dp))
                        Text(
                            text = "${categories[selectedCategoryIndex]} Collection",
                            color = Color.White,
                            fontSize = 17.5.sp,
                            fontWeight = FontWeight.Bold
                        )
                    }
                    if (catItems.isNotEmpty()) {
                        Surface(
                            shape = RoundedCornerShape(12.dp),
                            color = AccentEmerald.copy(alpha = 0.15f),
                            border = androidx.compose.foundation.BorderStroke(1.dp, AccentEmerald.copy(alpha = 0.35f))
                        ) {
                            Text(
                                text = "${catItems.size}+ Titles",
                                color = AccentEmerald,
                                fontSize = 11.sp,
                                fontWeight = FontWeight.Bold,
                                modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp)
                            )
                        }
                    }
                }
            }

            if (isCategoryLoading && catItems.isEmpty()) {
                // Category Shimmer 3-column Grid
                item {
                    val brush = rememberShimmerBrush()
                    Column(modifier = Modifier.padding(horizontal = 14.dp)) {
                        repeat(4) {
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(vertical = 6.dp),
                                horizontalArrangement = Arrangement.spacedBy(10.dp)
                            ) {
                                repeat(3) {
                                    Column(modifier = Modifier.weight(1f)) {
                                        Box(
                                            modifier = Modifier
                                                .fillMaxWidth()
                                                .aspectRatio(2f / 2.9f)
                                                .clip(RoundedCornerShape(12.dp))
                                                .background(brush)
                                        )
                                        Spacer(modifier = Modifier.height(6.dp))
                                        Box(
                                            modifier = Modifier
                                                .fillMaxWidth(0.8f)
                                                .height(10.dp)
                                                .clip(RoundedCornerShape(3.dp))
                                                .background(brush)
                                        )
                                    }
                                }
                            }
                        }
                    }
                }
            } else if (catItems.isEmpty()) {
                item {
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(top = 70.dp),
                        contentAlignment = Alignment.Center
                    ) {
                        Column(horizontalAlignment = Alignment.CenterHorizontally) {
                            Text(
                                text = "No ${categories[selectedCategoryIndex]} titles found.",
                                color = TextMuted,
                                fontSize = 14.sp
                            )
                            Spacer(modifier = Modifier.height(12.dp))
                            OutlinedButton(
                                onClick = { fetchCategory(selectedCategoryIndex, page = 1) },
                                border = androidx.compose.foundation.BorderStroke(1.dp, AccentEmerald.copy(alpha = 0.5f))
                            ) {
                                Text("Retry", color = AccentEmerald)
                            }
                        }
                    }
                }
            } else {
                // Responsive Grid: 5-Column on TV, 3-Column on Phone
                val chunked = catItems.chunked(gridCols)
                itemsIndexed(
                    items = chunked,
                    key = { rIdx, rowItems -> "crow_${selectedCategoryIndex}_${rIdx}_${rowItems.firstOrNull()?.subjectId ?: ""}" }
                ) { _, rowItems ->
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = if (isTvDevice) 24.dp else 12.dp, vertical = if (isTvDevice) 7.dp else 4.dp),
                        horizontalArrangement = Arrangement.spacedBy(if (isTvDevice) 14.dp else 8.dp)
                    ) {
                        rowItems.forEach { subject ->
                            Box(modifier = Modifier.weight(1f)) {
                                MediaCard(
                                    item = subject,
                                    modifier = Modifier.fillMaxWidth(),
                                    onClick = {
                                        val path = subject.detailPath.ifEmpty { subject.subjectId }
                                        onMediaClick(path, subject.subjectId, subject.subjectType)
                                    }
                                )
                            }
                        }
                        repeat(gridCols - rowItems.size) {
                            Spacer(modifier = Modifier.weight(1f))
                        }
                    }
                }

                // Infinite Auto-loading indicator & End of catalog status
                if (isLoadingMoreCategory) {
                    item {
                        Box(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(vertical = 18.dp),
                            contentAlignment = Alignment.Center
                        ) {
                            Row(
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(8.dp)
                            ) {
                                CircularProgressIndicator(
                                    modifier = Modifier.size(20.dp),
                                    color = AccentEmerald,
                                    strokeWidth = 2.dp
                                )
                                Text(
                                    text = "Loading more ${categories[selectedCategoryIndex]}...",
                                    color = TextSecondary,
                                    fontSize = 12.sp,
                                    fontWeight = FontWeight.Medium
                                )
                            }
                        }
                    }
                } else if (canLoadMoreMap[selectedCategoryIndex] == false && catItems.isNotEmpty()) {
                    item {
                        Box(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(vertical = 16.dp),
                            contentAlignment = Alignment.Center
                        ) {
                            Text(
                                text = "✓ You've reached the end",
                                color = TextMuted,
                                fontSize = 11.5.sp
                            )
                        }
                    }
                }
            }
        }
    }

    if (!isTvDevice && (pullRefreshState.isRefreshing || pullRefreshState.verticalOffset > 0.5f)) {
        PullToRefreshContainer(
            state = pullRefreshState,
            modifier = Modifier.align(Alignment.TopCenter),
            containerColor = Color(0xFF0F172A),
            contentColor = AccentEmerald
        )
    }
}

if (showShareDialog) {
    AppShareDialog(onDismiss = { showShareDialog = false })
}
}
}

@Composable
fun ContinueWatchingCard(
    item: WatchHistoryItem,
    onClick: () -> Unit,
    onResumeClick: () -> Unit = onClick
) {
    val context = LocalContext.current
    val interactionSource = remember { MutableInteractionSource() }
    val isFocused by interactionSource.collectIsFocusedAsState()
    val isPressed by interactionSource.collectIsPressedAsState()
    val scale by animateFloatAsState(
        targetValue = when {
            isPressed -> 0.95f
            isFocused -> 1.05f
            else -> 1.0f
        },
        animationSpec = tween(durationMillis = 110),
        label = "cwScale"
    )
    val cwImgReq = remember(item.coverUrl) {
        coil.request.ImageRequest.Builder(context)
            .data(item.coverUrl)
            .size(300, 170)
            .allowRgb565(true)
            .build()
    }

    Card(
        modifier = Modifier
            .width(150.dp)
            .graphicsLayer {
                scaleX = scale
                scaleY = scale
            }
            .clickable(
                interactionSource = interactionSource,
                indication = null,
                onClick = onClick
            )
            .focusable(interactionSource = interactionSource),
        shape = RoundedCornerShape(14.dp),
        border = androidx.compose.foundation.BorderStroke(
            width = if (isFocused) 3.dp else 1.dp,
            color = if (isFocused) Color(0xFF00F0FF) else Color.White.copy(alpha = 0.08f)
        ),
        colors = CardDefaults.cardColors(containerColor = Color(0xFF101422))
    ) {
        Column {
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(85.dp)
                    .background(Color.Black)
            ) {
                AsyncImage(
                    model = cwImgReq,
                    contentDescription = item.title,
                    contentScale = ContentScale.Crop,
                    modifier = Modifier.fillMaxSize()
                )

                // Play Icon Overlay
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .background(Color.Black.copy(alpha = 0.35f)),
                    contentAlignment = Alignment.Center
                ) {
                    Box(
                        modifier = Modifier
                            .size(36.dp)
                            .background(Color.Black.copy(alpha = 0.65f), CircleShape)
                            .border(1.5.dp, AccentEmerald, CircleShape)
                            .clickable(onClick = onResumeClick),
                        contentAlignment = Alignment.Center
                    ) {
                        Icon(
                            imageVector = Icons.Default.PlayArrow,
                            contentDescription = "Resume",
                            tint = AccentEmerald,
                            modifier = Modifier.size(22.dp)
                        )
                    }
                }

                // Gradient Progress Line at bottom of thumbnail
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(3.5.dp)
                        .align(Alignment.BottomCenter)
                        .background(Color.White.copy(alpha = 0.15f))
                ) {
                    Box(
                        modifier = Modifier
                            .fillMaxHeight()
                            .fillMaxWidth(fraction = (item.progressPercent / 100f).coerceIn(0f, 1f))
                            .background(Brush.horizontalGradient(listOf(AccentEmerald, AccentCyan)))
                    )
                }
            }

            Column(modifier = Modifier.padding(8.dp)) {
                Text(
                    text = item.title,
                    color = Color.White,
                    fontSize = 12.sp,
                    fontWeight = FontWeight.Bold,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
                Spacer(modifier = Modifier.height(2.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = if (item.subjectType == 2) item.episodeBadge.ifBlank { "Series" } else "Movie",
                        color = AccentCyan,
                        fontSize = 10.sp,
                        fontWeight = FontWeight.Bold
                    )
                    Text(
                        text = "${item.progressPercent}%",
                        color = TextMuted,
                        fontSize = 10.sp
                    )
                }
            }
        }
    }
}

@Composable
fun HomeLiveEventCard(
    item: com.streamhit.app.data.model.LiveSportItem,
    onClick: () -> Unit
) {
    val context = LocalContext.current
    val serverCount = item.streamLinks.size
    val isLive = (item.matchTime == "LIVE NOW" || item.title.contains("Live", ignoreCase = true)) && serverCount > 0
    val interactionSource = remember { MutableInteractionSource() }
    val isFocused by interactionSource.collectIsFocusedAsState()
    val imageToShow = item.coverUrl.ifBlank { item.thumbnailRaw ?: item.logo }
    val eventImgReq = remember(imageToShow) {
        if (imageToShow.isBlank()) null
        else coil.request.ImageRequest.Builder(context)
            .data(imageToShow)
            .size(360, 200)
            .allowRgb565(true)
            .build()
    }

    Surface(
        modifier = Modifier
            .width(225.dp)
            .height(118.dp)
            .graphicsLayer {
                scaleX = if (isFocused) 1.05f else 1.0f
                scaleY = if (isFocused) 1.05f else 1.0f
            }
            .clip(RoundedCornerShape(14.dp))
            .clickable(interactionSource = interactionSource, indication = null) { onClick() }
            .focusable(interactionSource = interactionSource),
        color = Color(0xFF0F172A),
        border = androidx.compose.foundation.BorderStroke(
            if (isFocused) 2.5.dp else 1.dp,
            when {
                isFocused -> Color(0xFF00F0FF)
                isLive -> Color(0xFFEF4444).copy(alpha = 0.45f)
                else -> Color.White.copy(alpha = 0.08f)
            }
        ),
        shape = RoundedCornerShape(14.dp)
    ) {
        Box(modifier = Modifier.fillMaxSize()) {
            if (eventImgReq != null) {
                AsyncImage(
                    model = eventImgReq,
                    contentDescription = item.matchTitle,
                    modifier = Modifier.fillMaxSize(),
                    contentScale = ContentScale.Crop
                )
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .background(
                            Brush.verticalGradient(
                                listOf(
                                    Color.Black.copy(alpha = 0.55f),
                                    Color(0xEE0B111E),
                                    Color(0xFF0B111E)
                                )
                            )
                        )
                )
            }

            Column(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(12.dp),
                verticalArrangement = Arrangement.SpaceBetween
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = item.league.ifBlank { "International" },
                        fontSize = 10.5.sp,
                        color = Color(0xFF94A3B8),
                        maxLines = 1,
                        modifier = Modifier.weight(1f)
                    )
                    if (isLive) {
                        Box(
                            modifier = Modifier
                                .clip(RoundedCornerShape(4.dp))
                                .background(Color(0xFFEF4444).copy(alpha = 0.2f))
                                .padding(horizontal = 5.dp, vertical = 2.dp)
                        ) {
                            Text(
                                text = "LIVE",
                                color = Color(0xFFEF4444),
                                fontSize = 9.5.sp,
                                fontWeight = FontWeight.Bold
                            )
                        }
                    } else {
                        Text(
                            text = item.matchTime.ifBlank { "UPCOMING" },
                            color = Color(0xFF38BDF8),
                            fontSize = 9.5.sp,
                            fontWeight = FontWeight.Bold
                        )
                    }
                }

                Text(
                    text = item.matchTitle,
                    fontSize = 13.sp,
                    fontWeight = FontWeight.Bold,
                    color = Color.White,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis
                )

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = if (serverCount > 1) "$serverCount Servers" else if (serverCount == 1) "1 Server" else "Upcoming",
                        fontSize = 10.5.sp,
                        color = if (serverCount > 0) Color(0xFF10B981) else Color(0xFF64748B),
                        fontWeight = FontWeight.SemiBold
                    )

                    Box(
                        modifier = Modifier
                            .size(24.dp)
                            .clip(CircleShape)
                            .background(if (isLive) Color(0xFFEF4444) else Color(0xFF0284C7)),
                        contentAlignment = Alignment.Center
                    ) {
                        Icon(
                            imageVector = Icons.Default.PlayArrow,
                            contentDescription = null,
                            tint = Color.White,
                            modifier = Modifier.size(14.dp)
                        )
                    }
                }
            }
        }
    }
}
