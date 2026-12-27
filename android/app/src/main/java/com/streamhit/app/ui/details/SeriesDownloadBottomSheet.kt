package com.streamhit.app.ui.details

import android.content.Intent
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Download
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.streamhit.app.data.local.MediaDownloadManager
import com.streamhit.app.data.model.DubInfo
import com.streamhit.app.data.model.SeasonInfo
import com.streamhit.app.data.model.SubjectDetail
import com.streamhit.app.data.repository.MovieRepository
import com.streamhit.app.ui.components.BackgroundDownloadPermissionDialog
import com.streamhit.app.ui.components.SponsorSupportDialog
import com.streamhit.app.ui.sponsor.SponsorWebViewActivity
import com.streamhit.app.util.BackgroundDownloadHelper
import com.streamhit.app.util.SponsorAdManager
import com.streamhit.app.ui.theme.*
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SeriesDownloadBottomSheet(
    detail: SubjectDetail,
    repository: MovieRepository,
    initialSeason: Int = 1,
    initialDub: DubInfo? = null,
    onDismiss: () -> Unit,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    val seasons = detail.seasons ?: emptyList()
    var selectedSeasonNum by remember {
        mutableIntStateOf(
            if (seasons.any { it.seasonNumber == initialSeason }) initialSeason
            else (seasons.firstOrNull()?.seasonNumber ?: 1)
        )
    }
    var seasonDropdownExpanded by remember { mutableStateOf(false) }

    val dubs = detail.dubs ?: emptyList()
    var selectedDub by remember {
        mutableStateOf<DubInfo?>(
            initialDub ?: dubs.firstOrNull { it.original == true } ?: dubs.firstOrNull()
        )
    }
    var dubDropdownExpanded by remember { mutableStateOf(false) }

    val availableResolutions = listOf(360, 480, 720, 1080)
    var selectedResolution by remember { mutableIntStateOf(480) }

    val currentSeason = seasons.firstOrNull { it.seasonNumber == selectedSeasonNum } ?: seasons.firstOrNull()
    val episodeList = remember(currentSeason) {
        val maxEp = currentSeason?.maxEp ?: 1
        val allEpStr = currentSeason?.allEp ?: ""
        if (allEpStr.isNotBlank()) {
            allEpStr.split(",").mapNotNull { it.trim().toIntOrNull() }.filter { it > 0 }
        } else {
            (1..maxEp).toList()
        }
    }

    val selectedEpisodes = remember { mutableStateListOf<Int>() }
    var pendingEpisodesToDownload by remember { mutableStateOf<List<Int>>(emptyList()) }

    // Start with episode 1 selected by default if available only once
    var initialEpisodeInitialized by remember { mutableStateOf(false) }
    LaunchedEffect(episodeList) {
        if (!initialEpisodeInitialized && episodeList.isNotEmpty()) {
            selectedEpisodes.clear()
            selectedEpisodes.add(episodeList.first())
            initialEpisodeInitialized = true
        }
    }

    var isBatchDownloading by remember { mutableStateOf(false) }
    var showDownloadSponsorDialog by remember { mutableStateOf(false) }
    var showTurboUnlockDialog by remember { mutableStateOf(false) }
    var showBgPermissionDialog by remember { mutableStateOf(false) }

    val turboUnlockLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.StartActivityForResult()
    ) { result ->
        if (result.resultCode == android.app.Activity.RESULT_OK) {
            showTurboUnlockDialog = false
            MediaDownloadManager.unlockTurbo(context)
            MediaDownloadManager.setMaxConcurrentDownloads(context, 3)
            Toast.makeText(context, "🎉 3 Simultaneous Downloads Unlocked!", Toast.LENGTH_LONG).show()
        }
    }

    fun executeBatchDownload(episodesToDownload: List<Int>) {
        if (episodesToDownload.isEmpty()) {
            Toast.makeText(context, "No episodes selected for download.", Toast.LENGTH_SHORT).show()
            return
        }
        isBatchDownloading = true
        val activeSubjectId = selectedDub?.subjectId?.ifBlank { detail.subjectId } ?: detail.subjectId
        val activeDetailPath = selectedDub?.detailPath?.ifBlank { detail.detailPath } ?: detail.detailPath
        val seriesName = detail.title
        val sNum = selectedSeasonNum

        scope.launch {
            var queuedCount = 0
            for (ep in episodesToDownload) {
                val epTitle = "$seriesName S${String.format("%02d", sNum)}E${String.format("%02d", ep)}"
                try {
                    // Try with active dub / subject first
                    var resList = repository.getStreamingResources(activeSubjectId, activeDetailPath, sNum, ep)

                    // Fallback 1: Try with main detail subjectId & detailPath
                    if (resList.isEmpty()) {
                        resList = repository.getStreamingResources(detail.subjectId, detail.detailPath, sNum, ep)
                    }

                    // Fallback 2: Try with any other dubs
                    if (resList.isEmpty()) {
                        val otherDubs = detail.dubs?.filter { it.subjectId.isNotBlank() && it.subjectId != activeSubjectId } ?: emptyList()
                        for (d in otherDubs) {
                            val fList = repository.getStreamingResources(d.subjectId, d.detailPath.ifBlank { activeDetailPath }, sNum, ep)
                            if (fList.isNotEmpty()) {
                                resList = fList
                                break
                            }
                        }
                    }

                    // Never silently jump up to 1080p/4K when exact quality isn't available!
                    val validResList = resList.filter { it.url.isNotBlank() }
                    val matchingRes = validResList.firstOrNull { (it.resolution ?: 0) == selectedResolution }
                        ?: validResList.filter { (it.resolution ?: Int.MAX_VALUE) <= selectedResolution }.maxByOrNull { it.resolution ?: 0 }
                        ?: validResList.minByOrNull { it.resolution ?: Int.MAX_VALUE }
                        ?: resList.firstOrNull()

                    if (matchingRes != null && matchingRes.url.isNotBlank()) {
                        val finalDownloadUrl = when {
                            matchingRes.url.startsWith("http://") || matchingRes.url.startsWith("https://") -> matchingRes.url
                            matchingRes.url.startsWith("/") -> "https://nxly.online${matchingRes.url}"
                            else -> "https://nxly.online/${matchingRes.url}"
                        }
                        MediaDownloadManager.startDownload(
                            context = context,
                            subjectId = activeSubjectId,
                            detailPath = activeDetailPath,
                            title = epTitle,
                            coverUrl = detail.coverUrl,
                            quality = "${matchingRes.resolution ?: selectedResolution}p",
                            downloadUrl = finalDownloadUrl,
                            isSeries = true,
                            seriesTitle = seriesName,
                            seasonNum = sNum,
                            episodeNum = ep
                        )
                        queuedCount++
                    }
                } catch (e: Exception) {
                    e.printStackTrace()
                }
            }
            isBatchDownloading = false
            onDismiss()
            if (queuedCount > 0) {
                val speedDesc = if (MediaDownloadManager.getMaxConcurrentDownloads(context) == 3) "3 at a time" else "1 at a time"
                Toast.makeText(
                    context,
                    "$queuedCount episodes queued for download ($speedDesc)!",
                    Toast.LENGTH_LONG
                ).show()
                if (!BackgroundDownloadHelper.isBatteryOptimizationIgnored(context) && !BackgroundDownloadHelper.hasPromptedInitialPermission(context)) {
                    showBgPermissionDialog = true
                }
            } else {
                Toast.makeText(
                    context,
                    "Streaming resources unavailable for selected episodes. Please try another quality or dub.",
                    Toast.LENGTH_LONG
                ).show()
            }
        }
    }

    val downloadSponsorLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.StartActivityForResult()
    ) { result ->
        if (result.resultCode == android.app.Activity.RESULT_OK) {
            showDownloadSponsorDialog = false
            executeBatchDownload(pendingEpisodesToDownload)
        }
    }

    ModalBottomSheet(
        onDismissRequest = onDismiss,
        containerColor = Color(0xF50B1224),
        shape = RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp),
        dragHandle = null
    ) {
        Column(
            modifier = modifier
                .fillMaxWidth()
                .glassDialogSurface(
                    shape = RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp),
                    accentStart = AccentEmerald,
                    accentEnd = AccentCyan
                )
                .padding(horizontal = 20.dp, vertical = 18.dp)
        ) {
            // Header Row: Title & Close 'X'
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = "Download",
                    color = Color.White,
                    fontSize = 20.sp,
                    fontWeight = FontWeight.Bold
                )
                IconButton(onClick = onDismiss) {
                    Icon(
                        imageVector = Icons.Default.Close,
                        contentDescription = "Close",
                        tint = TextMuted,
                        modifier = Modifier.size(22.dp)
                    )
                }
            }

            // Subtitle
            Text(
                text = "Resources Uploaded by NXLY CDN etc. ⓘ",
                color = TextMuted,
                fontSize = 12.sp,
                modifier = Modifier.padding(bottom = 14.dp)
            )

            // Selectors Row (Language Dub & Season Dropdowns matching user screenshot)
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                // Dub Selector
                if (dubs.isNotEmpty()) {
                    Box(modifier = Modifier.weight(1f)) {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .background(BgCard, RoundedCornerShape(10.dp))
                                .border(1.dp, Color.White.copy(alpha = 0.1f), RoundedCornerShape(10.dp))
                                .clickable { dubDropdownExpanded = true }
                                .padding(horizontal = 12.dp, vertical = 10.dp),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Text(
                                text = selectedDub?.lanName ?: "Audio",
                                color = Color.White,
                                fontSize = 13.sp,
                                fontWeight = FontWeight.Medium,
                                maxLines = 1
                            )
                            Icon(
                                imageVector = Icons.Default.KeyboardArrowDown,
                                contentDescription = "Select Audio",
                                tint = TextMuted,
                                modifier = Modifier.size(18.dp)
                            )
                        }

                        DropdownMenu(
                            expanded = dubDropdownExpanded,
                            onDismissRequest = { dubDropdownExpanded = false },
                            modifier = Modifier.background(BgCard)
                        ) {
                            dubs.forEach { dub ->
                                DropdownMenuItem(
                                    text = { Text(dub.lanName, color = if (selectedDub == dub) AccentEmerald else Color.White) },
                                    onClick = {
                                        selectedDub = dub
                                        dubDropdownExpanded = false
                                    }
                                )
                            }
                        }
                    }
                }

                // Season Selector
                if (seasons.isNotEmpty()) {
                    Box(modifier = Modifier.weight(1f)) {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .background(BgCard, RoundedCornerShape(10.dp))
                                .border(1.dp, Color.White.copy(alpha = 0.1f), RoundedCornerShape(10.dp))
                                .clickable { seasonDropdownExpanded = true }
                                .padding(horizontal = 12.dp, vertical = 10.dp),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Text(
                                text = "Season ${String.format("%02d", selectedSeasonNum)}",
                                color = Color.White,
                                fontSize = 13.sp,
                                fontWeight = FontWeight.Medium
                            )
                            Icon(
                                imageVector = Icons.Default.KeyboardArrowDown,
                                contentDescription = "Select Season",
                                tint = TextMuted,
                                modifier = Modifier.size(18.dp)
                            )
                        }

                        DropdownMenu(
                            expanded = seasonDropdownExpanded,
                            onDismissRequest = { seasonDropdownExpanded = false },
                            modifier = Modifier.background(BgCard)
                        ) {
                            seasons.forEach { s ->
                                DropdownMenuItem(
                                    text = { Text("Season ${String.format("%02d", s.se)}", color = if (s.se == selectedSeasonNum) AccentEmerald else Color.White) },
                                    onClick = {
                                        selectedSeasonNum = s.se
                                        seasonDropdownExpanded = false
                                    }
                                )
                            }
                        }
                    }
                }
            }

            Spacer(modifier = Modifier.height(14.dp))

            // Resolution Pills Selector ([480P] [720P] [1080P])
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                availableResolutions.forEach { res ->
                    val isSelected = selectedResolution == res
                    Box(
                        modifier = Modifier
                            .weight(1f)
                            .clip(RoundedCornerShape(8.dp))
                            .background(
                                if (isSelected) Brush.horizontalGradient(listOf(AccentEmerald, AccentCyan))
                                else Brush.linearGradient(listOf(BgCard, BgCard))
                            )
                            .border(
                                1.dp,
                                if (isSelected) Color.Transparent else Color.White.copy(alpha = 0.08f),
                                RoundedCornerShape(8.dp)
                            )
                            .clickable { selectedResolution = res }
                            .padding(vertical = 10.dp),
                        contentAlignment = Alignment.Center
                    ) {
                        Text(
                            text = "${res}P",
                            color = if (isSelected) Color.Black else TextMuted,
                            fontWeight = if (isSelected) FontWeight.Bold else FontWeight.SemiBold,
                            fontSize = 13.sp
                        )
                    }
                }
            }

            Spacer(modifier = Modifier.height(16.dp))

            // Episodes List Header & Select All Option
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = "Season ${String.format("%02d", selectedSeasonNum)} Episodes (${episodeList.size})",
                    color = Color.White,
                    fontSize = 14.sp,
                    fontWeight = FontWeight.SemiBold
                )

                Text(
                    text = if (selectedEpisodes.size == episodeList.size) "Deselect All" else "Select All",
                    color = AccentEmerald,
                    fontSize = 13.sp,
                    fontWeight = FontWeight.Bold,
                    modifier = Modifier
                        .clickable {
                            if (selectedEpisodes.size == episodeList.size) {
                                selectedEpisodes.clear()
                            } else {
                                selectedEpisodes.clear()
                                selectedEpisodes.addAll(episodeList)
                            }
                        }
                        .padding(4.dp)
                )
            }

            Spacer(modifier = Modifier.height(8.dp))

            // Multi-Select Episode List matching user screenshot
            LazyColumn(
                modifier = Modifier
                    .fillMaxWidth()
                    .weight(1f, fill = false)
                    .heightIn(max = 280.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                items(episodeList) { ep ->
                    val isChecked = selectedEpisodes.contains(ep)
                    val formattedEp = "S${String.format("%02d", selectedSeasonNum)} E${String.format("%02d", ep)}"
                    // Approximate size per episode based on resolution
                    val estSizeMb = when (selectedResolution) {
                        1080 -> 240
                        720 -> 160
                        480 -> 95
                        else -> 55
                    }

                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(10.dp))
                            .background(if (isChecked) Color.White.copy(alpha = 0.04f) else Color.Transparent)
                            .clickable {
                                if (isChecked) selectedEpisodes.remove(ep) else selectedEpisodes.add(ep)
                            }
                            .padding(vertical = 10.dp, horizontal = 6.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        // Radio / Checkbox Circle
                        Box(
                            modifier = Modifier
                                .size(22.dp)
                                .clip(CircleShape)
                                .background(if (isChecked) AccentEmerald else Color.Transparent)
                                .border(
                                    width = 1.5.dp,
                                    color = if (isChecked) AccentEmerald else TextMuted.copy(alpha = 0.5f),
                                    shape = CircleShape
                                ),
                            contentAlignment = Alignment.Center
                        ) {
                            if (isChecked) {
                                Icon(
                                    imageVector = Icons.Default.Check,
                                    contentDescription = "Selected",
                                    tint = Color.Black,
                                    modifier = Modifier.size(14.dp)
                                )
                            }
                        }

                        Spacer(modifier = Modifier.width(14.dp))

                        Column {
                            Text(
                                text = formattedEp,
                                color = if (isChecked) Color.White else TextPrimary,
                                fontSize = 14.sp,
                                fontWeight = if (isChecked) FontWeight.Bold else FontWeight.Medium
                            )
                            Text(
                                text = "${estSizeMb}.0MB | Ready for download",
                                color = TextMuted,
                                fontSize = 11.sp
                            )
                        }
                    }
                }
            }

            Spacer(modifier = Modifier.height(14.dp))

            // Download Speed Option: 1 by 1 vs 3 at a time (Turbo)
            val maxConcurrent by MediaDownloadManager.maxConcurrentFlow.collectAsState()
            val isTurboUnlocked = MediaDownloadManager.isTurboUnlocked(context)

            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(vertical = 4.dp),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = "Download Mode:",
                    color = TextMuted,
                    fontSize = 12.sp,
                    fontWeight = FontWeight.Medium
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    val is1Active = maxConcurrent == 1
                    Surface(
                        shape = RoundedCornerShape(8.dp),
                        color = if (is1Active) AccentEmerald.copy(alpha = 0.2f) else Color.White.copy(alpha = 0.05f),
                        border = BorderStroke(1.dp, if (is1Active) AccentEmerald else Color.White.copy(alpha = 0.1f)),
                        modifier = Modifier.clickable {
                            MediaDownloadManager.setMaxConcurrentDownloads(context, 1)
                        }
                    ) {
                        Text(
                            text = "1 by 1 (Normal)",
                            color = if (is1Active) AccentEmerald else TextSecondary,
                            fontSize = 11.sp,
                            fontWeight = FontWeight.Bold,
                            modifier = Modifier.padding(horizontal = 9.dp, vertical = 5.dp)
                        )
                    }

                    val is3Active = maxConcurrent == 3
                    Surface(
                        shape = RoundedCornerShape(8.dp),
                        color = if (is3Active) AccentCyan.copy(alpha = 0.25f) else Color.White.copy(alpha = 0.05f),
                        border = BorderStroke(1.dp, if (is3Active) AccentCyan else Color.White.copy(alpha = 0.1f)),
                        modifier = Modifier.clickable {
                            if (MediaDownloadManager.isTurboUnlocked(context) || com.streamhit.app.util.ReferralManager.isUserPremium()) {
                                MediaDownloadManager.setMaxConcurrentDownloads(context, 3)
                                Toast.makeText(context, "⚡ 3 Simultaneous Downloads Active!", Toast.LENGTH_SHORT).show()
                            } else {
                                showTurboUnlockDialog = true
                            }
                        }
                    ) {
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            modifier = Modifier.padding(horizontal = 9.dp, vertical = 5.dp)
                        ) {
                            Text(
                                text = "⚡ 3 at a time",
                                color = if (is3Active) AccentCyan else TextPrimary,
                                fontSize = 11.sp,
                                fontWeight = FontWeight.Bold
                            )
                            if (!is3Active && !isTurboUnlocked) {
                                Spacer(modifier = Modifier.width(4.dp))
                                Text(
                                    text = "VIP",
                                    color = AccentGold,
                                    fontSize = 8.sp,
                                    fontWeight = FontWeight.Black
                                )
                            }
                        }
                    }
                }
            }

            Spacer(modifier = Modifier.height(10.dp))

            // Bottom Green Action Button: "Download (N Episodes)"
            Button(
                onClick = {
                    val toDownload = selectedEpisodes.toList().sorted()
                    if (toDownload.isEmpty()) {
                        Toast.makeText(context, "Please select at least 1 episode.", Toast.LENGTH_SHORT).show()
                        return@Button
                    }
                    pendingEpisodesToDownload = toDownload

                    if (SponsorAdManager.isPlacementEnabled(SponsorAdManager.PLACEMENT_DOWNLOAD_SINGLE)) {
                        showDownloadSponsorDialog = true
                    } else {
                        executeBatchDownload(toDownload)
                    }
                },
                enabled = selectedEpisodes.isNotEmpty() && !isBatchDownloading,
                modifier = Modifier
                    .fillMaxWidth()
                    .height(52.dp),
                shape = RoundedCornerShape(12.dp),
                colors = ButtonDefaults.buttonColors(
                    containerColor = AccentEmerald,
                    disabledContainerColor = AccentEmerald.copy(alpha = 0.4f)
                )
            ) {
                if (isBatchDownloading) {
                    CircularProgressIndicator(color = Color.Black, modifier = Modifier.size(20.dp))
                    Spacer(modifier = Modifier.width(8.dp))
                    Text(
                        text = "Preparing downloads...",
                        color = Color.Black,
                        fontSize = 15.sp,
                        fontWeight = FontWeight.Bold
                    )
                } else {
                    Icon(
                        imageVector = Icons.Default.Download,
                        contentDescription = "Download",
                        tint = Color.Black,
                        modifier = Modifier.size(20.dp)
                    )
                    Spacer(modifier = Modifier.width(8.dp))
                    val countText = if (selectedEpisodes.isNotEmpty()) " (${selectedEpisodes.size})" else ""
                    Text(
                        text = "Download$countText",
                        color = Color.Black,
                        fontSize = 15.sp,
                        fontWeight = FontWeight.Bold
                    )
                }
            }
        }

        // Sponsor gate for series batch download
        if (showDownloadSponsorDialog) {
            SponsorSupportDialog(
                videoTitle = "${detail.title} (S${selectedSeasonNum})",
                onSupportClick = {
                    SponsorAdManager.launchSponsor(
                        context = context,
                        placement = SponsorAdManager.PLACEMENT_DOWNLOAD_SINGLE,
                        isDownloadAd = true,
                        eventTitle = "${detail.title} (S${selectedSeasonNum})",
                        onUnlockedDirectly = {
                            showDownloadSponsorDialog = false
                            executeBatchDownload(pendingEpisodesToDownload)
                        },
                        launchWebView = { intent -> downloadSponsorLauncher.launch(intent) }
                    )
                },
                onCancel = {
                    showDownloadSponsorDialog = false
                }
            )
        }

        // Sponsor gate for Turbo 3-concurrent downloads
        if (showTurboUnlockDialog && !com.streamhit.app.util.ReferralManager.isUserPremium()) {
            SponsorSupportDialog(
                videoTitle = "3 Simultaneous Downloads",
                onSupportClick = {
                    SponsorAdManager.launchSponsor(
                        context = context,
                        placement = SponsorAdManager.PLACEMENT_DOWNLOAD_TURBO,
                        isDownloadAd = true,
                        eventTitle = "3 Simultaneous Downloads",
                        onUnlockedDirectly = {
                            showTurboUnlockDialog = false
                            MediaDownloadManager.unlockTurbo(context)
                            MediaDownloadManager.setMaxConcurrentDownloads(context, 3)
                            Toast.makeText(context, "🎉 3 Simultaneous Downloads Unlocked!", Toast.LENGTH_LONG).show()
                        },
                        launchWebView = { intent -> turboUnlockLauncher.launch(intent) }
                    )
                },
                onCancel = {
                    showTurboUnlockDialog = false
                }
            )
        }

        // Initial background download permission explanation
        if (showBgPermissionDialog) {
            BackgroundDownloadPermissionDialog(
                onGrantClick = {
                    showBgPermissionDialog = false
                    BackgroundDownloadHelper.setPromptedInitialPermission(context, true)
                    BackgroundDownloadHelper.requestIgnoreBatteryOptimization(context)
                    Toast.makeText(context, "Background permission opened. Please select 'Allow'.", Toast.LENGTH_LONG).show()
                },
                onDismiss = {
                    showBgPermissionDialog = false
                    BackgroundDownloadHelper.setPromptedInitialPermission(context, true)
                }
            )
        }
    }
}
