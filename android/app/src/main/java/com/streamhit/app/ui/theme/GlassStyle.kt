package com.streamhit.app.ui.theme

import androidx.compose.animation.core.*
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Surface
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.composed
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin

/**
 * Living 60fps animated aurora backdrop with smoothly drifting nebula light orbs.
 * Zero heavy runtime blur overhead — makes every translucent Glassmorphism card glow organically.
 */
@Composable
fun GlassBackdrop(
    modifier: Modifier = Modifier,
    topGlowColor: Color = AccentEmerald,
    secondaryGlowColor: Color = AccentBlue,
    animated: Boolean = true,
    content: @Composable BoxScope.() -> Unit
) {
    val phase = if (animated) {
        val transition = rememberInfiniteTransition(label = "auroraDrift")
        transition.animateFloat(
            initialValue = 0f,
            targetValue = (2.0 * PI).toFloat(),
            animationSpec = infiniteRepeatable(
                animation = tween(durationMillis = 16000, easing = LinearEasing),
                repeatMode = RepeatMode.Restart
            ),
            label = "auroraPhase"
        ).value
    } else 0f

    Box(
        modifier = modifier
            .fillMaxSize()
            .background(BgDark)
    ) {
        Canvas(modifier = Modifier.fillMaxSize()) {
            val w = size.width
            val h = size.height
            val dx1 = cos(phase) * w * 0.08f
            val dy1 = sin(phase) * h * 0.03f
            val dx2 = sin(phase * 0.8f) * w * 0.07f
            val dy2 = cos(phase * 0.8f) * h * 0.04f

            // Orb 1: Luminous Emerald-Mint top-left drifting aurora
            val c1 = Offset(w * 0.16f + dx1, h * 0.07f + dy1)
            drawCircle(
                brush = Brush.radialGradient(
                    colors = listOf(
                        topGlowColor.copy(alpha = 0.18f),
                        topGlowColor.copy(alpha = 0.05f),
                        Color.Transparent
                    ),
                    center = c1,
                    radius = w * 0.82f
                ),
                radius = w * 0.82f,
                center = c1
            )

            // Orb 2: Electric Royal Blue + Cyan top-right drifting aurora
            val c2 = Offset(w * 0.90f - dx2, h * 0.24f + dy2)
            drawCircle(
                brush = Brush.radialGradient(
                    colors = listOf(
                        secondaryGlowColor.copy(alpha = 0.17f),
                        AccentCyan.copy(alpha = 0.05f),
                        Color.Transparent
                    ),
                    center = c2,
                    radius = w * 0.76f
                ),
                radius = w * 0.76f,
                center = c2
            )

            // Orb 3: Soft Nebula Violet lower-left glow behind floating glass dock
            val c3 = Offset(w * 0.24f + dx2, h * 0.84f - dy1)
            drawCircle(
                brush = Brush.radialGradient(
                    colors = listOf(
                        AccentViolet.copy(alpha = 0.14f),
                        AccentCyan.copy(alpha = 0.04f),
                        Color.Transparent
                    ),
                    center = c3,
                    radius = w * 0.70f
                ),
                radius = w * 0.70f,
                center = c3
            )
        }
        content()
    }
}

/**
 * Smooth entrance animation modifier (fade-in + subtle upward glide) for premium screen polish.
 */
fun Modifier.glassFadeSlideIn(
    delayMillis: Int = 0,
    durationMillis: Int = 420,
    offsetY: Float = 26f
): Modifier = composed {
    var visible by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) {
        if (delayMillis > 0) kotlinx.coroutines.delay(delayMillis.toLong())
        visible = true
    }
    val alpha by animateFloatAsState(
        targetValue = if (visible) 1f else 0f,
        animationSpec = tween(durationMillis = durationMillis, easing = FastOutSlowInEasing),
        label = "glassEnterAlpha"
    )
    val transY by animateFloatAsState(
        targetValue = if (visible) 0f else offsetY,
        animationSpec = spring(dampingRatio = 0.78f, stiffness = 360f),
        label = "glassEnterY"
    )
    this.graphicsLayer {
        this.alpha = alpha
        this.translationY = transY
    }
}

/**
 * Subtle diagonal crystal light-shimmer sweep for hero CTAs & VIP glass cards.
 */
fun Modifier.glassShimmerSweep(
    durationMillis: Int = 3400,
    shimmerAlpha: Float = 0.24f
): Modifier = composed {
    val transition = rememberInfiniteTransition(label = "glassShimmer")
    val progress by transition.animateFloat(
        initialValue = -0.6f,
        targetValue = 1.8f,
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = durationMillis, easing = FastOutSlowInEasing),
            repeatMode = RepeatMode.Restart
        ),
        label = "shimmerProgress"
    )
    this.drawWithContent {
        drawContent()
        val w = size.width
        val h = size.height
        if (w > 0f && h > 0f && progress in -0.4f..1.4f) {
            val startX = w * progress
            drawRect(
                brush = Brush.linearGradient(
                    colors = listOf(
                        Color.Transparent,
                        Color.White.copy(alpha = shimmerAlpha),
                        Color.Transparent
                    ),
                    start = Offset(startX - w * 0.28f, 0f),
                    end = Offset(startX + w * 0.14f, h)
                )
            )
        }
    }
}

/**
 * Animated pulsing LIVE sonar dot (concentric expanding glow ring + crisp core).
 */
@Composable
fun GlassLivePulseDot(
    color: Color = AccentPink,
    coreSize: Dp = 7.dp,
    modifier: Modifier = Modifier
) {
    val transition = rememberInfiniteTransition(label = "liveSonar")
    val ringScale by transition.animateFloat(
        initialValue = 1.0f,
        targetValue = 2.4f,
        animationSpec = infiniteRepeatable(
            animation = tween(1200, easing = FastOutSlowInEasing),
            repeatMode = RepeatMode.Restart
        ),
        label = "sonarScale"
    )
    val ringAlpha by transition.animateFloat(
        initialValue = 0.65f,
        targetValue = 0f,
        animationSpec = infiniteRepeatable(
            animation = tween(1200, easing = FastOutSlowInEasing),
            repeatMode = RepeatMode.Restart
        ),
        label = "sonarAlpha"
    )
    Box(
        modifier = modifier.size(coreSize * 2.2f),
        contentAlignment = Alignment.Center
    ) {
        Box(
            modifier = Modifier
                .size(coreSize)
                .graphicsLayer {
                    scaleX = ringScale
                    scaleY = ringScale
                    alpha = ringAlpha
                }
                .background(color, CircleShape)
        )
        Box(
            modifier = Modifier
                .size(coreSize)
                .background(color, CircleShape)
        )
    }
}

/**
 * Frosted Glassmorphism surface modifier with multi-layer translucent gradient fill,
 * inner top-edge crystal specular sheen, and directional refractive border.
 */
fun Modifier.glassPanel(
    shape: Shape = RoundedCornerShape(18.dp),
    accentColor: Color = AccentCyan,
    elevated: Boolean = false,
    borderWidth: Dp = 1.dp,
    accentGlowAlpha: Float = 0.24f
): Modifier = this
    .clip(shape)
    .background(
        brush = Brush.linearGradient(
            colors = if (elevated) {
                listOf(GlassElevatedTop, GlassElevatedBottom)
            } else {
                listOf(GlassSurfaceTop, GlassSurfaceBottom)
            }
        ),
        shape = shape
    )
    .background(
        brush = Brush.verticalGradient(
            colors = listOf(
                Color.White.copy(alpha = if (elevated) 0.13f else 0.08f),
                Color.Transparent,
                accentColor.copy(alpha = 0.05f)
            )
        ),
        shape = shape
    )
    .border(
        width = borderWidth,
        brush = Brush.linearGradient(
            colors = listOf(
                Color.White.copy(alpha = if (elevated) 0.32f else 0.22f),
                accentColor.copy(alpha = accentGlowAlpha),
                Color.White.copy(alpha = 0.07f)
            )
        ),
        shape = shape
    )

/**
 * Translucent dark-glass top app bar with top specular wash and luminous bottom hairline.
 */
fun Modifier.glassHeaderBar(
    accentColor: Color = AccentCyan
): Modifier = this
    .background(
        Brush.verticalGradient(
            colors = listOf(
                Color(0xEB070C19),
                Color(0xD40A1224)
            )
        )
    )
    .drawBehind {
        drawLine(
            brush = Brush.horizontalGradient(
                colors = listOf(
                    Color.White.copy(alpha = 0.07f),
                    accentColor.copy(alpha = 0.40f),
                    Color.White.copy(alpha = 0.14f),
                    Color.White.copy(alpha = 0.05f)
                )
            ),
            start = Offset(0f, size.height - 1f),
            end = Offset(size.width, size.height - 1f),
            strokeWidth = 1.2.dp.toPx()
        )
    }

/**
 * Frosted glass dialog surface with high contrast readability & refractive edge ring.
 */
fun Modifier.glassDialogSurface(
    shape: Shape = RoundedCornerShape(26.dp),
    accentStart: Color = AccentEmerald,
    accentEnd: Color = AccentCyan
): Modifier = this
    .shadow(elevation = 24.dp, shape = shape, spotColor = accentStart.copy(alpha = 0.38f))
    .clip(shape)
    .background(
        Brush.verticalGradient(
            colors = listOf(
                Color(0xF0162240),
                Color(0xF60A1020)
            )
        ),
        shape = shape
    )
    .background(
        Brush.linearGradient(
            colors = listOf(
                Color.White.copy(alpha = 0.12f),
                Color.Transparent,
                accentEnd.copy(alpha = 0.07f)
            )
        ),
        shape = shape
    )
    .border(
        width = 1.25.dp,
        brush = Brush.linearGradient(
            colors = listOf(
                Color.White.copy(alpha = 0.34f),
                accentStart.copy(alpha = 0.55f),
                accentEnd.copy(alpha = 0.38f),
                Color.White.copy(alpha = 0.09f)
            )
        ),
        shape = shape
    )

/**
 * Tactile spring press scale modifier for smooth, user-friendly button & card feedback.
 */
fun Modifier.glassPressScale(
    pressedScale: Float = 0.96f,
    onClick: () -> Unit
): Modifier = composed {
    val interactionSource = remember { MutableInteractionSource() }
    val isPressed by interactionSource.collectIsPressedAsState()
    val scale by animateFloatAsState(
        targetValue = if (isPressed) pressedScale else 1f,
        animationSpec = spring(dampingRatio = 0.62f, stiffness = 520f),
        label = "glassPressScale"
    )
    this
        .graphicsLayer {
            scaleX = scale
            scaleY = scale
        }
        .clickable(
            interactionSource = interactionSource,
            indication = null,
            onClick = onClick
        )
}

/**
 * Circular frosted glass icon button (Back, Search, Refresh, Share, Close).
 */
@Composable
fun GlassIconCircle(
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    size: Dp = 36.dp,
    accentColor: Color = Color.White,
    accentTintAlpha: Float = 0.10f,
    content: @Composable BoxScope.() -> Unit
) {
    Box(
        modifier = modifier
            .size(size)
            .glassPressScale(0.90f, onClick)
            .clip(CircleShape)
            .background(
                Brush.linearGradient(
                    listOf(
                        accentColor.copy(alpha = accentTintAlpha + 0.07f),
                        Color(0x9E0D162C)
                    )
                )
            )
            .border(
                width = 1.dp,
                brush = Brush.linearGradient(
                    listOf(
                        Color.White.copy(alpha = 0.30f),
                        accentColor.copy(alpha = 0.34f),
                        Color.White.copy(alpha = 0.09f)
                    )
                ),
                shape = CircleShape
            ),
        contentAlignment = Alignment.Center,
        content = content
    )
}

/**
 * Vibrant emerald-to-cyan glowing pill primary CTA button with animated light shimmer sweep.
 */
@Composable
fun GlassPrimaryButton(
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
    shimmer: Boolean = true,
    height: Dp = 48.dp,
    cornerRadius: Dp = 16.dp,
    gradientColors: List<Color> = listOf(AccentEmerald, AccentCyan),
    content: @Composable RowScope.() -> Unit
) {
    val shape = RoundedCornerShape(cornerRadius)
    val interactionSource = remember { MutableInteractionSource() }
    val isPressed by interactionSource.collectIsPressedAsState()
    val scale by animateFloatAsState(
        targetValue = if (isPressed && enabled) 0.96f else 1f,
        animationSpec = spring(dampingRatio = 0.60f, stiffness = 520f),
        label = "glassPrimaryScale"
    )
    Box(
        modifier = modifier
            .height(height)
            .graphicsLayer {
                scaleX = scale
                scaleY = scale
                alpha = if (enabled) 1f else 0.45f
            }
            .shadow(
                elevation = if (enabled) 16.dp else 0.dp,
                shape = shape,
                spotColor = gradientColors.first().copy(alpha = 0.60f)
            )
            .clip(shape)
            .background(Brush.horizontalGradient(gradientColors), shape)
            .background(
                Brush.verticalGradient(
                    listOf(Color.White.copy(alpha = 0.28f), Color.Transparent)
                ),
                shape
            )
            .then(if (enabled && shimmer) Modifier.glassShimmerSweep(durationMillis = 3200, shimmerAlpha = 0.26f) else Modifier)
            .border(1.dp, Color.White.copy(alpha = 0.42f), shape)
            .then(
                if (enabled) {
                    Modifier.clickable(
                        interactionSource = interactionSource,
                        indication = null,
                        onClick = onClick
                    )
                } else Modifier
            ),
        contentAlignment = Alignment.Center
    ) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.Center,
            modifier = Modifier.padding(horizontal = 16.dp),
            content = content
        )
    }
}

/**
 * Reusable frosted glass chip/pill for filter tabs, genres, badges, and status tags.
 */
@Composable
fun GlassPillSurface(
    selected: Boolean = false,
    accentColor: Color = AccentEmerald,
    shape: Shape = RoundedCornerShape(50),
    modifier: Modifier = Modifier,
    content: @Composable () -> Unit
) {
    Surface(
        shape = shape,
        color = if (selected) accentColor.copy(alpha = 0.22f) else Color(0x78141E38),
        border = BorderStroke(
            width = if (selected) 1.3.dp else 1.dp,
            brush = if (selected) {
                Brush.horizontalGradient(listOf(accentColor, AccentCyan))
            } else {
                Brush.linearGradient(listOf(Color.White.copy(alpha = 0.24f), Color.White.copy(alpha = 0.08f)))
            }
        ),
        modifier = modifier,
        content = content
    )
}
