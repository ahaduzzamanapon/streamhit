package com.streamhit.app.ui.components

import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.tween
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

    // Auto rotate every 6 seconds (pauses when focused on TV so focus never jumps away)
    LaunchedEffect(banners, isBannerButtonFocused) {
        if (isBannerButtonFocused) return@LaunchedEffect
        while (true) {
            delay(6000)
            if (banners.size > 1 && !isBannerButtonFocused) {
                val nextPage = (pagerState.currentPage + 1) % banners.size
                pagerState.animateScrollToPage(nextPage, animationSpec = tween(550))
            }
        }
    }

    Box(
        modifier = modifier
            .fillMaxWidth()
            .height(if (isTvDevice) 285.dp else 215.dp)
            .padding(horizontal = if (isTvDevice) 24.dp else 0.dp)
            .clip(if (isTvDevice) RoundedCornerShape(20.dp) else RoundedCornerShape(0.dp))
    ) {
        HorizontalPager(
            state = pagerState,
            beyondBoundsPageCount = 0,
            modifier = Modifier.fillMaxSize()
        ) { page ->
            val item = banners.getOrNull(page) ?: return@HorizontalPager
            val sub = item.subject
            val rawTitle = (item.title as String?).orEmpty()
            val title = rawTitle.ifEmpty { sub?.title ?: "Trending" }
            val rating = sub?.imdbRatingValue ?: "7.5"
            val genres = sub?.genres ?: "Action"
            val imgUrl = item.image.ifEmpty { sub?.coverUrl ?: "" }

            val bannerImgReq = remember(imgUrl, isTvDevice) {
                ImageRequest.Builder(context)
                    .data(imgUrl)
                    .size(if (isTvDevice) 960 else 720, if (isTvDevice) 540 else 405)
                    .allowRgb565(true)
                    .build()
            }

            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .clickable { onBannerClick(item) }
            ) {
                AsyncImage(
                    model = bannerImgReq,
                    contentDescription = title,
                    contentScale = ContentScale.Crop,
                    modifier = Modifier.fillMaxSize()
                )

                // Cinematic Vignette (Left-to-Right for TV widescreen + Bottom fade)
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .background(
                            Brush.horizontalGradient(
                                colors = listOf(
                                    BgDark.copy(alpha = if (isTvDevice) 0.90f else 0.45f),
                                    BgDark.copy(alpha = if (isTvDevice) 0.45f else 0.10f),
                                    Color.Transparent
                                )
                            )
                        )
                )
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .background(
                            Brush.verticalGradient(
                                colors = listOf(
                                    Color.Black.copy(alpha = 0.25f),
                                    Color.Transparent,
                                    BgDark.copy(alpha = 0.55f),
                                    BgDark.copy(alpha = 0.92f),
                                    BgDark
                                )
                            )
                        )
                )

                // Banner Details & Play Action
                Column(
                    modifier = Modifier
                        .align(Alignment.BottomStart)
                        .fillMaxWidth(if (isTvDevice) 0.65f else 1f)
                        .padding(horizontal = if (isTvDevice) 28.dp else 14.dp, vertical = if (isTvDevice) 22.dp else 14.dp)
                ) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        Box(
                            modifier = Modifier
                                .background(AccentEmerald.copy(alpha = 0.20f), RoundedCornerShape(20.dp))
                                .border(1.dp, AccentEmerald.copy(alpha = 0.55f), RoundedCornerShape(20.dp))
                                .padding(horizontal = 10.dp, vertical = 3.dp)
                        ) {
                            Text(
                                text = genres.split(",").firstOrNull()?.trim() ?: "Featured",
                                color = AccentEmerald,
                                fontSize = if (isTvDevice) 11.5.sp else 11.sp,
                                fontWeight = FontWeight.Bold
                            )
                        }
                        if (isTvDevice) {
                            Box(
                                modifier = Modifier
                                    .background(Color.White.copy(alpha = 0.12f), RoundedCornerShape(20.dp))
                                    .padding(horizontal = 9.dp, vertical = 3.dp)
                            ) {
                                Text(
                                    text = "ULTRA HD",
                                    color = AccentCyan,
                                    fontSize = 10.sp,
                                    fontWeight = FontWeight.Black,
                                    letterSpacing = 0.8.sp
                                )
                            }
                        }
                    }

                    Spacer(modifier = Modifier.height(if (isTvDevice) 8.dp else 4.dp))

                    Text(
                        text = title,
                        color = Color.White,
                        fontSize = if (isTvDevice) 26.sp else 18.sp,
                        fontWeight = FontWeight.Black,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis
                    )

                    Spacer(modifier = Modifier.height(if (isTvDevice) 10.dp else 4.dp))

                    // Meta: rating + Dual Action Buttons (Watch Now + Details)
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Icon(
                                imageVector = Icons.Default.Star,
                                contentDescription = "Rating",
                                tint = AccentGold,
                                modifier = Modifier.size(16.dp)
                            )
                            Spacer(modifier = Modifier.width(4.dp))
                            Text(
                                text = rating,
                                color = TextPrimary,
                                fontSize = if (isTvDevice) 14.sp else 12.5.sp,
                                fontWeight = FontWeight.Bold
                            )
                        }

                        val watchInteractionSource = remember { MutableInteractionSource() }
                        val isWatchFocused by watchInteractionSource.collectIsFocusedAsState()

                        val detailsInteractionSource = remember { MutableInteractionSource() }
                        val isDetailsFocused by detailsInteractionSource.collectIsFocusedAsState()

                        LaunchedEffect(isWatchFocused, isDetailsFocused) {
                            isBannerButtonFocused = isWatchFocused || isDetailsFocused
                        }

                        Box(
                            modifier = Modifier
                                .height(if (isTvDevice) 38.dp else 34.dp)
                                .graphicsLayer {
                                    scaleX = if (isWatchFocused) 1.07f else 1.0f
                                    scaleY = if (isWatchFocused) 1.07f else 1.0f
                                }
                                .clip(RoundedCornerShape(50.dp))
                                .background(
                                    Brush.horizontalGradient(listOf(AccentEmerald, AccentCyan))
                                )
                                .border(
                                    BorderStroke(if (isWatchFocused) 2.5.dp else 0.dp, Color.White),
                                    RoundedCornerShape(50.dp)
                                )
                                .clickable(
                                    interactionSource = watchInteractionSource,
                                    indication = null
                                ) { onBannerClick(item) }
                                .focusable(interactionSource = watchInteractionSource)
                                .padding(horizontal = if (isTvDevice) 20.dp else 16.dp),
                            contentAlignment = Alignment.Center
                        ) {
                            Row(
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(5.dp)
                            ) {
                                Icon(
                                    imageVector = Icons.Default.PlayArrow,
                                    contentDescription = "Play",
                                    tint = Color.Black,
                                    modifier = Modifier.size(17.dp)
                                )
                                Text(
                                    text = "Watch Now",
                                    color = Color.Black,
                                    fontSize = if (isTvDevice) 13.5.sp else 12.5.sp,
                                    fontWeight = FontWeight.Black
                                )
                            }
                        }

                        Surface(
                            shape = RoundedCornerShape(50.dp),
                            color = if (isDetailsFocused) Color(0xFF00F0FF).copy(alpha = 0.25f) else Color.White.copy(alpha = 0.12f),
                            border = BorderStroke(if (isDetailsFocused) 2.5.dp else 1.dp, if (isDetailsFocused) Color(0xFF00F0FF) else Color.White.copy(alpha = 0.22f)),
                            modifier = Modifier
                                .height(if (isTvDevice) 38.dp else 34.dp)
                                .graphicsLayer {
                                    scaleX = if (isDetailsFocused) 1.07f else 1.0f
                                    scaleY = if (isDetailsFocused) 1.07f else 1.0f
                                }
                                .clickable(
                                    interactionSource = detailsInteractionSource,
                                    indication = null
                                ) { onBannerClick(item) }
                                .focusable(interactionSource = detailsInteractionSource)
                        ) {
                            Row(
                                modifier = Modifier.padding(horizontal = if (isTvDevice) 18.dp else 14.dp),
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

        // Pager Dots Indicator (Animated Gradient Pill)
        Row(
            modifier = Modifier
                .align(Alignment.BottomEnd)
                .padding(end = 16.dp, bottom = 26.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(5.dp)
        ) {
            repeat(banners.size.coerceAtMost(8)) { index ->
                val isSelected = pagerState.currentPage == index
                val dotWidth by animateDpAsState(
                    targetValue = if (isSelected) 18.dp else 5.dp,
                    animationSpec = tween(350),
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
                                    listOf(Color.White.copy(alpha = 0.35f), Color.White.copy(alpha = 0.35f))
                                )
                            }
                        )
                )
            }
        }
    }
}
