package com.streamhit.app.ui.details

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Download
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.streamhit.app.data.model.StreamResource
import com.streamhit.app.ui.theme.*

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun DownloadQualityBottomSheet(
    resources: List<StreamResource>,
    title: String,
    onDismiss: () -> Unit,
    onDownloadSelected: (StreamResource) -> Unit
) {
    val sortedResources = remember(resources) {
        resources.sortedBy { it.resolution ?: Int.MAX_VALUE }
    }
    var selectedIndex by remember(sortedResources) { mutableStateOf(0) }

    ModalBottomSheet(
        onDismissRequest = onDismiss,
        containerColor = Color(0xF50B1224),
        shape = RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp),
        dragHandle = null
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .glassDialogSurface(
                    shape = RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp),
                    accentStart = AccentEmerald,
                    accentEnd = AccentCyan
                )
                .padding(horizontal = 20.dp, vertical = 16.dp)
        ) {
            // Frosted Crystal Drag Pill
            Box(
                modifier = Modifier
                    .align(Alignment.CenterHorizontally)
                    .width(42.dp)
                    .height(4.dp)
                    .clip(CircleShape)
                    .background(Color.White.copy(alpha = 0.28f))
            )

            Spacer(modifier = Modifier.height(14.dp))

            // Header: Title and Frosted Close Circle
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column {
                    Text(
                        text = "Download Quality",
                        color = Color.White,
                        fontSize = 19.sp,
                        fontWeight = FontWeight.ExtraBold
                    )
                    Text(
                        text = "High-Speed NXLY CDN • Offline Ready",
                        color = TextMuted,
                        fontSize = 11.5.sp
                    )
                }
                GlassIconCircle(onClick = onDismiss, size = 34.dp) {
                    Icon(
                        imageVector = Icons.Default.Close,
                        contentDescription = "Close",
                        tint = Color.White,
                        modifier = Modifier.size(17.dp)
                    )
                }
            }

            Spacer(modifier = Modifier.height(16.dp))

            if (sortedResources.isEmpty()) {
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(28.dp),
                    contentAlignment = Alignment.Center
                ) {
                    CircularProgressIndicator(color = AccentEmerald, modifier = Modifier.size(26.dp))
                }
            } else {
                Column(verticalArrangement = Arrangement.spacedBy(9.dp)) {
                    sortedResources.forEachIndexed { index, res ->
                        val isSelected = selectedIndex == index
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .glassPanel(
                                    shape = RoundedCornerShape(15.dp),
                                    accentColor = if (isSelected) AccentEmerald else Color.White,
                                    elevated = isSelected,
                                    borderWidth = if (isSelected) 1.3.dp else 0.9.dp,
                                    accentGlowAlpha = if (isSelected) 0.55f else 0.14f
                                )
                                .clickable { selectedIndex = index }
                                .padding(vertical = 13.dp, horizontal = 14.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Box(
                                modifier = Modifier
                                    .size(22.dp)
                                    .clip(CircleShape)
                                    .border(
                                        2.dp,
                                        if (isSelected) AccentEmerald else Color.White.copy(alpha = 0.32f),
                                        CircleShape
                                    )
                                    .background(if (isSelected) AccentEmerald else Color.Transparent),
                                contentAlignment = Alignment.Center
                            ) {
                                if (isSelected) {
                                    Icon(
                                        imageVector = Icons.Default.Check,
                                        contentDescription = "Selected",
                                        tint = Color(0xFF031018),
                                        modifier = Modifier.size(14.dp)
                                    )
                                }
                            }

                            Spacer(modifier = Modifier.width(14.dp))

                            Column(modifier = Modifier.weight(1f)) {
                                Text(
                                    text = "${res.displayResolution} • $title",
                                    color = Color.White,
                                    fontSize = 13.5.sp,
                                    fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Medium,
                                    maxLines = 1
                                )
                                Spacer(modifier = Modifier.height(2.dp))
                                Text(
                                    text = "${res.displaySize} • Fast CDN",
                                    color = if (isSelected) AccentEmerald else TextMuted,
                                    fontSize = 11.sp,
                                    fontWeight = FontWeight.Medium
                                )
                            }
                        }
                    }
                }
            }

            Spacer(modifier = Modifier.height(22.dp))

            val selectedRes = sortedResources.getOrNull(selectedIndex) ?: sortedResources.firstOrNull()
            GlassPrimaryButton(
                onClick = {
                    if (selectedRes != null) {
                        onDownloadSelected(selectedRes)
                    }
                },
                enabled = selectedRes != null,
                height = 52.dp,
                cornerRadius = 16.dp,
                modifier = Modifier.fillMaxWidth()
            ) {
                Icon(
                    imageVector = Icons.Default.Download,
                    contentDescription = "Download",
                    tint = Color(0xFF031018),
                    modifier = Modifier.size(20.dp)
                )
                Spacer(modifier = Modifier.width(8.dp))
                Text(
                    text = if (selectedRes != null) "Download ${selectedRes.displayResolution} • ${selectedRes.displaySize}" else "Download",
                    color = Color(0xFF031018),
                    fontSize = 15.sp,
                    fontWeight = FontWeight.Black
                )
            }

            Spacer(modifier = Modifier.height(14.dp))
        }
    }
}
