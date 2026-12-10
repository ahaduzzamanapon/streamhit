package com.streamhit.app.ui.components

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.focusable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsFocusedAsState
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Star
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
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
import com.streamhit.app.data.model.SubjectSummary
import com.streamhit.app.ui.theme.*

private val REGEX_BRACKET_TAGS = Regex(
    "\\[(bengali|hindi|cam|bangla|dual audio|multi|english|dubbed|720p|1080p|480p).*?\\]",
    RegexOption.IGNORE_CASE
)
private val REGEX_PAREN_TAGS = Regex(
    "\\((bengali|hindi|cam|bangla|dual audio|multi|english|dubbed|720p|1080p|480p).*?\\)",
    RegexOption.IGNORE_CASE
)

private val CARD_BOTTOM_SCRIM = Brush.verticalGradient(
    listOf(Color.Transparent, Color.Transparent, Color.Black.copy(alpha = 0.82f))
)
private val BADGE_BANGLA_BRUSH = Brush.horizontalGradient(listOf(Color(0xFF00C853), Color(0xFF00E676)))
private val BADGE_HINDI_BRUSH = Brush.horizontalGradient(listOf(Color(0xFFFF9100), Color(0xFFFFD600)))
private val BADGE_ANIME_BRUSH = Brush.horizontalGradient(listOf(Color(0xFF8E24AA), Color(0xFFD81B60)))
private val CARD_SHAPE = RoundedCornerShape(12.dp)
private val BADGE_SHAPE = RoundedCornerShape(5.dp)

private enum class CardBadgeType { BANGLA, HINDI, ANIME, CAM, HD }

@Composable
fun MediaCard(
    item: SubjectSummary,
    modifier: Modifier = Modifier.width(118.dp),
    rankNumber: Int? = null,
    onClick: () -> Unit
) {
    val context = LocalContext.current
    val interactionSource = remember { MutableInteractionSource() }
    val isPressed by interactionSource.collectIsPressedAsState()
    val isFocused by interactionSource.collectIsFocusedAsState()
    val scale by animateFloatAsState(
        targetValue = when {
            isPressed -> 0.95f
            isFocused -> 1.06f
            else -> 1.0f
        },
        animationSpec = tween(durationMillis = 110),
        label = "mediaCardScale"
    )

    val safeTitle = (item.title as String?).orEmpty()
    val safeGenres = (item.genres as String?).orEmpty()
    val cardMeta = remember(item.subjectId, safeTitle, safeGenres, item.isCam) {
        val titleLower = safeTitle.lowercase()
        val genresLower = safeGenres.lowercase()
        val badge = when {
            titleLower.contains("bengali") || titleLower.contains("bangla") -> CardBadgeType.BANGLA
            titleLower.contains("hindi") -> CardBadgeType.HINDI
            genresLower.contains("anime") || genresLower.contains("animation") || titleLower.contains("anime") -> CardBadgeType.ANIME
            (item.isCam == true) || titleLower.contains("[cam]") || titleLower.contains("(cam)") -> CardBadgeType.CAM
            else -> CardBadgeType.HD
        }
        val clean = safeTitle
            .replace(REGEX_BRACKET_TAGS, "")
            .replace(REGEX_PAREN_TAGS, "")
            .trim()
            .ifEmpty { safeTitle }
        Pair(badge, clean)
    }

    val imageRequest = remember(item.coverUrl) {
        ImageRequest.Builder(context)
            .data(item.coverUrl)
            .size(260, 380)
            .allowRgb565(true)
            .build()
    }

    Column(
        modifier = modifier
            .graphicsLayer {
                scaleX = scale
                scaleY = scale
            }
            .clip(CARD_SHAPE)
            .clickable(
                interactionSource = interactionSource,
                indication = null,
                onClick = onClick
            )
            .focusable(interactionSource = interactionSource)
    ) {
        // Poster Box with Aspect Ratio
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .aspectRatio(2f / 2.9f)
                .clip(CARD_SHAPE)
                .background(BgCard)
                .border(
                    width = if (isFocused) 2.8.dp else 0.8.dp,
                    color = if (isFocused) Color(0xFF00F0FF) else Color.White.copy(alpha = 0.09f),
                    shape = CARD_SHAPE
                )
        ) {
            AsyncImage(
                model = imageRequest,
                contentDescription = cardMeta.second,
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize()
            )

            // Subtle dark bottom gradient for text & rating contrast
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .background(CARD_BOTTOM_SCRIM)
            )

            // Top Badges (Language / Dub / Quality)
            when (cardMeta.first) {
                CardBadgeType.BANGLA -> {
                    Box(
                        modifier = Modifier
                            .padding(5.dp)
                            .align(Alignment.TopStart)
                            .background(BADGE_BANGLA_BRUSH, BADGE_SHAPE)
                            .padding(horizontal = 6.dp, vertical = 2.dp)
                    ) {
                        Text(
                            text = "🇧🇩 Bangla",
                            color = Color.Black,
                            fontSize = 8.5.sp,
                            fontWeight = FontWeight.Black
                        )
                    }
                }
                CardBadgeType.HINDI -> {
                    Box(
                        modifier = Modifier
                            .padding(5.dp)
                            .align(Alignment.TopStart)
                            .background(BADGE_HINDI_BRUSH, BADGE_SHAPE)
                            .padding(horizontal = 6.dp, vertical = 2.dp)
                    ) {
                        Text(
                            text = "🇮🇳 Hindi",
                            color = Color.Black,
                            fontSize = 8.5.sp,
                            fontWeight = FontWeight.Black
                        )
                    }
                }
                CardBadgeType.ANIME -> {
                    Box(
                        modifier = Modifier
                            .padding(5.dp)
                            .align(Alignment.TopStart)
                            .background(BADGE_ANIME_BRUSH, BADGE_SHAPE)
                            .padding(horizontal = 6.dp, vertical = 2.dp)
                    ) {
                        Text(
                            text = "⚡ Anime",
                            color = Color.White,
                            fontSize = 8.5.sp,
                            fontWeight = FontWeight.Black
                        )
                    }
                }
                CardBadgeType.CAM -> {
                    Box(
                        modifier = Modifier
                            .padding(5.dp)
                            .align(Alignment.TopStart)
                            .background(Color(0xFFE53935), BADGE_SHAPE)
                            .padding(horizontal = 5.dp, vertical = 2.dp)
                    ) {
                        Text(
                            text = "CAM",
                            color = Color.White,
                            fontSize = 8.5.sp,
                            fontWeight = FontWeight.Black
                        )
                    }
                }
                CardBadgeType.HD -> {
                    Box(
                        modifier = Modifier
                            .padding(5.dp)
                            .align(Alignment.TopStart)
                            .background(Color.Black.copy(alpha = 0.65f), RoundedCornerShape(4.dp))
                            .border(0.5.dp, Color.White.copy(alpha = 0.2f), RoundedCornerShape(4.dp))
                            .padding(horizontal = 4.dp, vertical = 1.dp)
                    ) {
                        Text(
                            text = "HD",
                            color = AccentCyan,
                            fontSize = 8.sp,
                            fontWeight = FontWeight.Bold
                        )
                    }
                }
            }

            // Rating Badge bottom right
            Box(
                modifier = Modifier
                    .padding(5.dp)
                    .align(Alignment.BottomEnd)
                    .background(Color.Black.copy(alpha = 0.78f), RoundedCornerShape(6.dp))
                    .border(0.5.dp, Color.White.copy(alpha = 0.18f), RoundedCornerShape(6.dp))
                    .padding(horizontal = 5.dp, vertical = 2.dp)
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(
                        imageVector = Icons.Default.Star,
                        contentDescription = "Rating",
                        tint = AccentGold,
                        modifier = Modifier.size(10.dp)
                    )
                    Spacer(modifier = Modifier.width(3.dp))
                    Text(
                        text = item.imdbRatingValue ?: "7.5",
                        color = Color.White,
                        fontSize = 9.5.sp,
                        fontWeight = FontWeight.Bold
                    )
                }
            }

            // Rank Number overlay (1, 2, 3...)
            if (rankNumber != null) {
                Text(
                    text = "$rankNumber",
                    color = Color.White.copy(alpha = 0.95f),
                    fontSize = 36.sp,
                    fontWeight = FontWeight.Black,
                    modifier = Modifier
                        .align(Alignment.BottomStart)
                        .offset(x = 5.dp, y = 3.dp)
                )
            }
        }

        Spacer(modifier = Modifier.height(5.dp))

        Text(
            text = cardMeta.second,
            color = if (isFocused) Color(0xFF00F0FF) else TextPrimary,
            fontSize = 12.sp,
            fontWeight = if (isFocused) FontWeight.Black else FontWeight.SemiBold,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis
        )

        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = item.releaseYear,
                color = TextMuted,
                fontSize = 10.sp
            )
            Text(
                text = if (item.subjectType == 2) "Series" else "Movie",
                color = AccentCyan.copy(alpha = 0.85f),
                fontSize = 10.sp,
                fontWeight = FontWeight.Medium
            )
        }
    }
}
