package com.streamhit.app.ui.components

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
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
    listOf(Color.Transparent, Color.Transparent, Color(0xCC060913))
)
private val CARD_SPECULAR_SHEEN = Brush.verticalGradient(
    listOf(Color.White.copy(alpha = 0.14f), Color.Transparent, Color.Transparent)
)
private val GLASS_RIM_BRUSH = Brush.linearGradient(
    listOf(Color.White.copy(alpha = 0.28f), AccentCyan.copy(alpha = 0.18f), Color.White.copy(alpha = 0.06f))
)
private val GLASS_RIM_FOCUSED = Brush.linearGradient(
    listOf(AccentEmerald, AccentCyan)
)
private val BADGE_BANGLA_BRUSH = Brush.horizontalGradient(listOf(Color(0xFF00E676), Color(0xFF10F5C4)))
private val BADGE_HINDI_BRUSH = Brush.horizontalGradient(listOf(Color(0xFFFF9100), Color(0xFFFFD600)))
private val BADGE_ANIME_BRUSH = Brush.horizontalGradient(listOf(Color(0xFF9C27B0), Color(0xFFE91E63)))
private val CARD_SHAPE = RoundedCornerShape(15.dp)
private val BADGE_SHAPE = RoundedCornerShape(7.dp)

private enum class CardBadgeType { COMING_SOON, BANGLA, HINDI, ANIME, CAM, HD }

@Composable
fun MediaCard(
    item: SubjectSummary,
    modifier: Modifier = Modifier.width(120.dp),
    rankNumber: Int? = null,
    onClick: () -> Unit
) {
    val context = LocalContext.current
    val interactionSource = remember { MutableInteractionSource() }
    val isPressed by interactionSource.collectIsPressedAsState()
    val isFocused by interactionSource.collectIsFocusedAsState()
    val scale by animateFloatAsState(
        targetValue = when {
            isPressed -> 0.94f
            isFocused -> 1.06f
            else -> 1.0f
        },
        animationSpec = spring(dampingRatio = 0.65f, stiffness = 500f),
        label = "mediaCardScale"
    )

    val safeTitle = (item.title as String?).orEmpty()
    val safeGenres = (item.genres as String?).orEmpty()
    val cardMeta = remember(item.subjectId, safeTitle, safeGenres, item.isCam, item.hasResource) {
        val titleLower = safeTitle.lowercase()
        val genresLower = safeGenres.lowercase()
        val badge = when {
            item.hasResource == false -> CardBadgeType.COMING_SOON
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
            .crossfade(260)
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
        // Frosted Glass Framed Poster Box
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .aspectRatio(2f / 2.9f)
                .clip(CARD_SHAPE)
                .background(BgCard)
                .border(
                    width = if (isFocused) 2.5.dp else 1.dp,
                    brush = if (isFocused) GLASS_RIM_FOCUSED else GLASS_RIM_BRUSH,
                    shape = CARD_SHAPE
                )
        ) {
            AsyncImage(
                model = imageRequest,
                contentDescription = cardMeta.second,
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize()
            )

            // Subtle crystal top specular reflection + bottom contrast scrim
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(44.dp)
                    .background(CARD_SPECULAR_SHEEN)
            )
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .background(CARD_BOTTOM_SCRIM)
            )

            // Top-Left Quality / Language Pill Badge
            when (cardMeta.first) {
                CardBadgeType.COMING_SOON -> {
                    Box(
                        modifier = Modifier
                            .padding(6.dp)
                            .align(Alignment.TopStart)
                            .background(Color(0xE6F59E0B), BADGE_SHAPE)
                            .border(0.6.dp, Color(0xFFFFD54F), BADGE_SHAPE)
                            .padding(horizontal = 6.dp, vertical = 2.dp)
                    ) {
                        Text(
                            text = "SOON",
                            color = Color(0xFF1A1000),
                            fontSize = 8.5.sp,
                            fontWeight = FontWeight.Black
                        )
                    }
                }
                CardBadgeType.BANGLA -> {
                    Box(
                        modifier = Modifier
                            .padding(6.dp)
                            .align(Alignment.TopStart)
                            .background(BADGE_BANGLA_BRUSH, BADGE_SHAPE)
                            .padding(horizontal = 6.dp, vertical = 2.5.dp)
                    ) {
                        Text(
                            text = "🇧🇩 Bangla",
                            color = Color(0xFF031018),
                            fontSize = 8.5.sp,
                            fontWeight = FontWeight.Black
                        )
                    }
                }
                CardBadgeType.HINDI -> {
                    Box(
                        modifier = Modifier
                            .padding(6.dp)
                            .align(Alignment.TopStart)
                            .background(BADGE_HINDI_BRUSH, BADGE_SHAPE)
                            .padding(horizontal = 6.dp, vertical = 2.5.dp)
                    ) {
                        Text(
                            text = "🇮🇳 Hindi",
                            color = Color(0xFF140C00),
                            fontSize = 8.5.sp,
                            fontWeight = FontWeight.Black
                        )
                    }
                }
                CardBadgeType.ANIME -> {
                    Box(
                        modifier = Modifier
                            .padding(6.dp)
                            .align(Alignment.TopStart)
                            .background(BADGE_ANIME_BRUSH, BADGE_SHAPE)
                            .padding(horizontal = 6.dp, vertical = 2.5.dp)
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
                            .padding(6.dp)
                            .align(Alignment.TopStart)
                            .background(Color(0xDCE53935), BADGE_SHAPE)
                            .border(0.6.dp, Color.White.copy(alpha = 0.25f), BADGE_SHAPE)
                            .padding(horizontal = 6.dp, vertical = 2.dp)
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
                            .padding(6.dp)
                            .align(Alignment.TopStart)
                            .background(Color(0x99070C19), BADGE_SHAPE)
                            .border(0.7.dp, Color.White.copy(alpha = 0.24f), BADGE_SHAPE)
                            .padding(horizontal = 5.5.dp, vertical = 2.dp)
                    ) {
                        Text(
                            text = "HD",
                            color = AccentEmerald,
                            fontSize = 8.sp,
                            fontWeight = FontWeight.ExtraBold
                        )
                    }
                }
            }

            // Frosted Glass Rating Capsule (Bottom Right)
            Box(
                modifier = Modifier
                    .padding(6.dp)
                    .align(Alignment.BottomEnd)
                    .background(Color(0xA6070C19), RoundedCornerShape(8.dp))
                    .border(0.7.dp, Color.White.copy(alpha = 0.22f), RoundedCornerShape(8.dp))
                    .padding(horizontal = 5.5.dp, vertical = 2.5.dp)
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(
                        imageVector = Icons.Default.Star,
                        contentDescription = "Rating",
                        tint = AccentGold,
                        modifier = Modifier.size(10.dp)
                    )
                    Spacer(modifier = Modifier.width(2.5.dp))
                    Text(
                        text = item.imdbRatingValue ?: "7.5",
                        color = Color.White,
                        fontSize = 9.5.sp,
                        fontWeight = FontWeight.ExtraBold
                    )
                }
            }

            // Luminous Top 10 Rank Badge (Bottom Left)
            if (rankNumber != null) {
                Box(
                    modifier = Modifier
                        .align(Alignment.BottomStart)
                        .padding(6.dp)
                        .background(
                            Brush.linearGradient(listOf(AccentEmerald.copy(alpha = 0.90f), AccentCyan.copy(alpha = 0.85f))),
                            RoundedCornerShape(8.dp)
                        )
                        .border(0.8.dp, Color.White.copy(alpha = 0.45f), RoundedCornerShape(8.dp))
                        .padding(horizontal = 6.dp, vertical = 2.dp)
                ) {
                    Text(
                        text = "#$rankNumber",
                        color = Color(0xFF031018),
                        fontSize = 11.sp,
                        fontWeight = FontWeight.Black
                    )
                }
            }
        }

        Spacer(modifier = Modifier.height(6.dp))

        Text(
            text = cardMeta.second,
            color = if (isFocused) AccentEmerald else TextPrimary,
            fontSize = 12.sp,
            fontWeight = if (isFocused) FontWeight.Black else FontWeight.SemiBold,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier.padding(horizontal = 2.dp)
        )

        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 2.dp, vertical = 1.dp),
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
                color = AccentCyan.copy(alpha = 0.88f),
                fontSize = 10.sp,
                fontWeight = FontWeight.SemiBold
            )
        }
    }
}
