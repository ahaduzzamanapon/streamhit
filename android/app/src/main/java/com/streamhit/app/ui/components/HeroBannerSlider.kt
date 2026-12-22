package com.streamhit.app.ui.components

import androidx.compose.animation.core.*
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.focusable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsFocusedAsState
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Star
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.draw.shadow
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
import coil.request.ImageRequest
import com.streamhit.app.data.model.BannerItem
import com.streamhit.app.ui.theme.*
import com.streamhit.app.util.DeviceUtils
import kotlinx.coroutines.delay
import kotlin.math.absoluteValue

@OptIn(ExperimentalFoundationApi::class)
@Composable
fun HeroBannerSlider(
    banners: List<BannerItem>,
    modifier: Modifier = Modifier,
    onBannerClick: (BannerItem) -> Unit
) {
    if (banners.isEmpty()) return

    val context = LocalContext.current
    val isTvDevice = remember { DeviceUtils.isTvDevice(context) }
    val pagerState = rememberPagerState(pageCount = { banners.size })
    var isBannerButtonFocused by remember { mutableStateOf(false) }

    // Auto rotate every 5.8 seconds (pauses when focused on TV)
    LaunchedEffect(banners, isBannerButtonFocused) {
        if (isBannerButtonFocused) return@LaunchedEffect
        while (true) {
            delay(5800)
            if (banners.size > 1 && !isBannerButtonFocused) {
                val nextPage = (pagerState.currentPage + 1) % banners.size
                pagerState.animateScrollToPage(nextPage, animationSpec = tween(650, easing = FastOutSlowInEasing))
            }
        }
    }

    val cardShape = RoundedCornerShape(if (isTvDevice) 26.dp else 24.dp)

    Column(
        modifier = modifier
            .fillMaxWidth()
            .glassFadeSlideIn(durationMillis = 460, offsetY = 22f)
    ) {
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = if (isTvDevice) 24.dp else 14.dp, vertical = 4.dp)
                .height(if (isTvDevice) 305.dp else 268.dp)
                .shadow(
                    elevation = 22.dp,
                    shape = cardShape,
                    spotColor = AccentEmerald.copy(alpha = 0.30f)
                )
                .clip(cardShape)
                .border(
                    width = 1.2.dp,
                    brush = Brush.linearGradient(
                        listOf(
                            Color.White.copy(alpha = 0.34f),
                            AccentEmerald.copy(alpha = 0.34f),
                            AccentCyan.copy(alpha = 0.22f),
                            Color.White.copy(alpha = 0.08f)
                        )
                    ),
                    shape = cardShape
                )
        ) {
            HorizontalPager(
                state = pagerState,
                beyondBoundsPageCount = 0,
                pageSpacing = 0.dp,
                modifier = Modifier
                    .fillMaxSize()
                    .clipToBounds()
            ) { page ->
                val item = banners.getOrNull(page) ?: return@HorizontalPager
                val sub = item.subject
                val rawTitle = (item.title as String?).orEmpty()
                val title = rawTitle.ifEmpty { sub?.title ?: "Trending" }
                val rating = sub?.imdbRatingValue ?: "7.5"
                val genres = sub?.genres ?: "Featured"
                val imgUrl = item.image.ifEmpty { sub?.coverUrl ?: "" }

                val pageOffset = ((pagerState.currentPage - page) + pagerState.currentPageOffsetFraction).absoluteValue.coerceIn(0f, 1f)

                val bannerImgReq = remember(imgUrl, isTvDevice) {
                    ImageRequest.Builder(context)
                        .data(imgUrl)
                        .size(if (isTvDevice) 960 else 760, if (isTvDevice) 540 else 480)
                        .crossfade(280)
                        .allowRgb565(true)
                        .build()
                }

                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .clipToBounds()
                        .clickable { onBannerClick(item) }
                ) {
                    // Strictly clipped cinema poster image (zero neighbor bleed)
                    AsyncImage(
                        model = bannerImgReq,
                        contentDescription = title,
                        contentScale = ContentScale.Crop,
                        modifier = Modifier.fillMaxSize()
                    )

                    // Rich Cinema Vignette Gradients
                    Box(
                        modifier = Modifier
                            .fillMaxSize()
                            .background(
                                Brush.verticalGradient(
                                    colors = listOf(
                                        Color(0x44060913),
                                        Color.Transparent,
                                        Color(0x88060913),
                                        Color(0xE8060913)
                                    )
                                )
                            )
                    )

                    // Top-Left Frosted Rating + Featured Genre Pills
                    Row(
                        modifier = Modifier
                            .align(Alignment.TopStart)
                            .padding(12.dp),
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Box(
                            modifier = Modifier
                                .clip(RoundedCornerShape(50))
                                .background(Color(0xA6070C19))
                                .border(0.9.dp, AccentGold.copy(alpha = 0.45f), RoundedCornerShape(50))
                                .padding(horizontal = 9.dp, vertical = 4.dp)
                        ) {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Icon(
                                    imageVector = Icons.Default.Star,
                                    contentDescription = "Rating",
                                    tint = AccentGold,
                                    modifier = Modifier.size(12.dp)
                                )
                                Spacer(modifier = Modifier.width(3.dp))
                                Text(
                                    text = rating,
                                    color = Color.White,
                                    fontSize = 11.sp,
                                    fontWeight = FontWeight.ExtraBold
                                )
                            }
                        }

                        Box(
                            modifier = Modifier
                                .clip(RoundedCornerShape(50))
                                .background(AccentEmerald.copy(alpha = 0.22f))
                                .border(0.9.dp, AccentEmerald.copy(alpha = 0.60f), RoundedCornerShape(50))
                                .padding(horizontal = 9.dp, vertical = 4.dp)
                        ) {
                            Text(
                                text = genres.split(",").firstOrNull()?.trim() ?: "Featured",
                                color = AccentEmerald,
                                fontSize = 10.5.sp,
                                fontWeight = FontWeight.ExtraBold
                            )
                        }
                    }

                    // Bottom Floating Frosted Glass Info Dock inside Hero
                    Column(
                        modifier = Modifier
                            .align(Alignment.BottomStart)
                            .fillMaxWidth(if (isTvDevice) 0.64f else 1f)
                            .padding(10.dp)
                            .graphicsLayer {
                                alpha = 1f - (pageOffset * 0.45f)
                                translationY = pageOffset * 14f
                            }
                            .clip(RoundedCornerShape(18.dp))
                            .background(
                                Brush.verticalGradient(
                                    listOf(
                                        Color(0x9E121C36),
                                        Color(0xD4080E1F)
                                    )
                                )
                            )
                            .border(
                                width = 1.dp,
                                brush = Brush.linearGradient(
                                    listOf(
                                        Color.White.copy(alpha = 0.28f),
                                        AccentCyan.copy(alpha = 0.22f),
                                        Color.White.copy(alpha = 0.06f)
                                    )
                                ),
                                shape = RoundedCornerShape(18.dp)
                            )
                            .padding(horizontal = 13.dp, vertical = 11.dp)
                    ) {
                        Text(
                            text = title,
                            color = Color.White,
                            fontSize = if (isTvDevice) 24.sp else 18.sp,
                            fontWeight = FontWeight.Black,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )

                        Spacer(modifier = Modifier.height(9.dp))

                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(9.dp)
                        ) {
                            val watchInteractionSource = remember { MutableInteractionSource() }
                            val isWatchFocused by watchInteractionSource.collectIsFocusedAsState()

                            val detailsInteractionSource = remember { MutableInteractionSource() }
                            val isDetailsFocused by detailsInteractionSource.collectIsFocusedAsState()

                            LaunchedEffect(isWatchFocused, isDetailsFocused) {
                                isBannerButtonFocused = isWatchFocused || isDetailsFocused
                            }

                            // Shimmering Emerald-Cyan Watch Now Pill
                            Box(
                                modifier = Modifier
                                    .height(if (isTvDevice) 40.dp else 36.dp)
                                    .graphicsLayer {
                                        scaleX = if (isWatchFocused) 1.06f else 1.0f
                                        scaleY = if (isWatchFocused) 1.06f else 1.0f
                                    }
                                    .shadow(12.dp, RoundedCornerShape(50), spotColor = AccentEmerald.copy(alpha = 0.60f))
                                    .clip(RoundedCornerShape(50))
                                    .background(Brush.horizontalGradient(listOf(AccentEmerald, AccentCyan)))
                                    .background(Brush.verticalGradient(listOf(Color.White.copy(alpha = 0.25f), Color.Transparent)))
                                    .glassShimmerSweep(durationMillis = 3200, shimmerAlpha = 0.28f)
                                    .border(
                                        BorderStroke(if (isWatchFocused) 2.5.dp else 1.dp, Color.White.copy(alpha = if (isWatchFocused) 1f else 0.45f)),
                                        RoundedCornerShape(50)
                                    )
                                    .clickable(
                                        interactionSource = watchInteractionSource,
                                        indication = null
                                    ) { onBannerClick(item) }
                                    .focusable(interactionSource = watchInteractionSource)
                                    .padding(horizontal = if (isTvDevice) 22.dp else 17.dp),
                                contentAlignment = Alignment.Center
                            ) {
                                Row(
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(5.dp)
                                ) {
                                    Icon(
                                        imageVector = Icons.Default.PlayArrow,
                                        contentDescription = "Play",
                                        tint = Color(0xFF031018),
                                        modifier = Modifier.size(18.dp)
                                    )
                                    Text(
                                        text = "Watch Now",
                                        color = Color(0xFF031018),
                                        fontSize = if (isTvDevice) 13.5.sp else 12.5.sp,
                                        fontWeight = FontWeight.Black
                                    )
                                }
                            }

                            // Frosted Crystal Details Pill
                            Box(
                                modifier = Modifier
                                    .height(if (isTvDevice) 40.dp else 36.dp)
                                    .graphicsLayer {
                                        scaleX = if (isDetailsFocused) 1.06f else 1.0f
                                        scaleY = if (isDetailsFocused) 1.06f else 1.0f
                                    }
                                    .clip(RoundedCornerShape(50))
                                    .background(
                                        if (isDetailsFocused) AccentCyan.copy(alpha = 0.28f)
                                        else Color.White.copy(alpha = 0.12f)
                                    )
                                    .border(
                                        width = if (isDetailsFocused) 2.2.dp else 1.dp,
                                        brush = Brush.linearGradient(
                                            listOf(
                                                if (isDetailsFocused) AccentCyan else Color.White.copy(alpha = 0.36f),
                                                Color.White.copy(alpha = 0.12f)
                                            )
                                        ),
                                        shape = RoundedCornerShape(50)
                                    )
                                    .clickable(
                                        interactionSource = detailsInteractionSource,
                                        indication = null
                                    ) { onBannerClick(item) }
                                    .focusable(interactionSource = detailsInteractionSource)
                                    .padding(horizontal = if (isTvDevice) 18.dp else 14.dp),
                                contentAlignment = Alignment.Center
                            ) {
                                Row(
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(4.dp)
                                ) {
                                    Icon(
                                        imageVector = Icons.Default.Info,
                                        contentDescription = "Details",
                                        tint = Color.White,
                                        modifier = Modifier.size(15.dp)
                                    )
                                    Text(
                                        text = "Details",
                                        color = Color.White,
                                        fontSize = if (isTvDevice) 13.sp else 12.sp,
                                        fontWeight = FontWeight.Bold
                                    )
                                }
                            }
                        }
                    }
                }
            }

            // Frosted Glass Pager Indicator Capsule (Top Right)
            Box(
                modifier = Modifier
                    .align(Alignment.TopEnd)
                    .padding(12.dp)
                    .clip(RoundedCornerShape(50))
                    .background(Color(0x99070C19))
                    .border(0.8.dp, Color.White.copy(alpha = 0.22f), RoundedCornerShape(50))
                    .padding(horizontal = 8.dp, vertical = 5.dp)
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(4.dp)
                ) {
                    repeat(banners.size.coerceAtMost(7)) { index ->
                        val isSelected = pagerState.currentPage % banners.size.coerceAtMost(7) == index
                        val dotWidth by animateDpAsState(
                            targetValue = if (isSelected) 18.dp else 5.dp,
                            animationSpec = spring(dampingRatio = 0.65f, stiffness = 420f),
                            label = "dotWidth"
                        )
                        Box(
                            modifier = Modifier
                                .height(4.5.dp)
                                .width(dotWidth)
                                .clip(CircleShape)
                                .background(
                                    if (isSelected) {
                                        Brush.horizontalGradient(listOf(AccentEmerald, AccentCyan))
                                    } else {
                                        Brush.horizontalGradient(
                                            listOf(Color.White.copy(alpha = 0.34f), Color.White.copy(alpha = 0.34f))
                                        )
                                    }
                                )
                        )
                    }
                }
            }
        }
    }
}
