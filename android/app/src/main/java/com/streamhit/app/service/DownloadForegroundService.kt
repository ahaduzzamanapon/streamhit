package com.streamhit.app.service

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import com.streamhit.app.MainActivity
import com.streamhit.app.R
import com.streamhit.app.data.local.DownloadItem
import com.streamhit.app.data.local.DownloadStatus
import com.streamhit.app.data.local.MediaDownloadManager
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.collectLatest

class DownloadForegroundService : Service() {

    companion object {
        const val CHANNEL_ID = "streamhit_downloads_channel"
        const val CHANNEL_NAME = "Download Manager"
        const val NOTIFICATION_ID = 90210
        const val COMPLETE_NOTIFICATION_ID = 90211

        private const val WAKE_LOCK_TAG = "streamhit:DownloadWakeLock"

        fun startService(context: Context) {
            try {
                val intent = Intent(context.applicationContext, DownloadForegroundService::class.java)
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                    ContextCompat.startForegroundService(context.applicationContext, intent)
                } else {
                    context.applicationContext.startService(intent)
                }
            } catch (_: Throwable) {}
        }

        fun stopService(context: Context) {
            try {
                val intent = Intent(context.applicationContext, DownloadForegroundService::class.java)
                context.applicationContext.stopService(intent)
            } catch (_: Throwable) {}
        }
    }

    private val serviceScope = CoroutineScope(Dispatchers.Main + SupervisorJob())
    private var wakeLock: PowerManager.WakeLock? = null
    private lateinit var notificationManager: NotificationManager
    private var lastUpdateMs = 0L
    private var cachedTapPendingIntent: PendingIntent? = null

    override fun onCreate() {
        super.onCreate()
        notificationManager = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        try { createNotificationChannel() } catch (_: Throwable) {}

        // Acquire WakeLock to prevent CPU sleep during background downloads
        try {
            val powerManager = getSystemService(Context.POWER_SERVICE) as? PowerManager
            wakeLock = powerManager?.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, WAKE_LOCK_TAG)?.apply {
                setReferenceCounted(false)
                acquire(4 * 60 * 60 * 1000L) // Safety cap of 4 hours max
            }
        } catch (_: Exception) {}

        // Launch initial foreground notification safely (Android 14/15 foreground restrictions)
        try {
            val initialNotification = buildNotification("Starting download...", 0, "Preparing...")
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                startForeground(NOTIFICATION_ID, initialNotification, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
            } else {
                startForeground(NOTIFICATION_ID, initialNotification)
            }
        } catch (_: Throwable) {
            stopSelf()
            return
        }

        observeDownloads()

        // Safety auto-stop well before Android 15's 6-hour dataSync foreground service limit
        serviceScope.launch {
            delay(3L * 60L * 60L * 1000L + 30L * 60L * 1000L) // 3.5 hours max continuous FGS
            stopServiceGracefully()
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        return START_NOT_STICKY
    }

    override fun onTimeout(startId: Int, fgsType: Int) {
        // Mandatory Android 15 (API 35) handler for FOREGROUND_SERVICE_TYPE_DATA_SYNC timeout
        stopServiceGracefully(startId)
    }

    private fun stopServiceGracefully(startId: Int? = null) {
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.N) {
                stopForeground(STOP_FOREGROUND_REMOVE)
            } else {
                @Suppress("DEPRECATION")
                stopForeground(true)
            }
        } catch (_: Throwable) {}
        try {
            if (wakeLock?.isHeld == true) {
                wakeLock?.release()
            }
        } catch (_: Throwable) {}
        wakeLock = null
        try {
            if (startId != null) stopSelf(startId) else stopSelf()
        } catch (_: Throwable) {}
    }

    private fun observeDownloads() {
        var knownCompletedIds: Set<Long>? = null
        serviceScope.launch {
            MediaDownloadManager.downloadsFlow.collectLatest { list ->
                val completedNow = list.filter { it.status == DownloadStatus.COMPLETED }
                val completedIdsNow = completedNow.map { it.downloadId }.toSet()
                val newlyCompleted = if (knownCompletedIds == null) {
                    emptyList()
                } else {
                    completedNow.filter { it.downloadId !in knownCompletedIds!! }
                }
                knownCompletedIds = completedIdsNow

                val activeDownloads = list.filter { it.status == DownloadStatus.DOWNLOADING }
                val pendingDownloads = list.filter { it.status == DownloadStatus.PENDING }

                if (activeDownloads.isNotEmpty()) {
                    val current = activeDownloads.first()
                    val now = System.currentTimeMillis()
                    // Throttle notification updates to at most once every 500ms to avoid UI stutter
                    if (now - lastUpdateMs >= 500L || current.progressPercent == 100) {
                        lastUpdateMs = now
                        val title = if (activeDownloads.size > 1) {
                            "${current.title} (+${activeDownloads.size - 1} simultaneous)"
                        } else {
                            current.title
                        }
                        val progress = current.progressPercent
                        val queueInfo = if (pendingDownloads.isNotEmpty()) " • ${pendingDownloads.size} in queue" else ""
                        val infoText = "$progress% • ${DownloadItem.formatFileSize(current.downloadedBytes)} / ${DownloadItem.formatFileSize(current.totalBytes)}$queueInfo"
                        try {
                            val updatedNotification = buildNotification(title, progress, infoText)
                            notificationManager.notify(NOTIFICATION_ID, updatedNotification)
                        } catch (_: Throwable) {}
                    }
                } else if (pendingDownloads.isNotEmpty()) {
                    // Pending downloads remain in queue! Promote next if queue stalled
                    MediaDownloadManager.processQueue(applicationContext)
                    val firstPending = pendingDownloads.first()
                    val infoText = "Waiting in queue (${pendingDownloads.size} remaining)"
                    try {
                        val updatedNotification = buildNotification(firstPending.title, 0, infoText)
                        notificationManager.notify(NOTIFICATION_ID, updatedNotification)
                    } catch (_: Throwable) {}
                } else {
                    // Only show completion notification if a download actually just finished
                    newlyCompleted.firstOrNull()?.let {
                        showCompletionNotification(it.title)
                    }
                    // Stop foreground service cleanly
                    stopServiceGracefully()
                }
            }
        }
    }

    private fun getOrCreateTapPendingIntent(): PendingIntent? {
        cachedTapPendingIntent?.let { return it }
        return try {
            val tapIntent = Intent(this, MainActivity::class.java).apply {
                flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
                putExtra("OPEN_TAB", "DOWNLOADS")
            }
            PendingIntent.getActivity(
                this,
                0,
                tapIntent,
                PendingIntent.FLAG_UPDATE_CURRENT or (if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) PendingIntent.FLAG_IMMUTABLE else 0)
            ).also { cachedTapPendingIntent = it }
        } catch (_: Throwable) {
            null
        }
    }

    private fun buildNotification(title: String, progress: Int, contentText: String): android.app.Notification {
        val builder = NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(R.mipmap.ic_launcher)
            .setContentTitle(title)
            .setContentText(contentText)
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
        getOrCreateTapPendingIntent()?.let { builder.setContentIntent(it) }

        if (progress in 0..100) {
            builder.setProgress(100, progress, false)
        } else {
            builder.setProgress(0, 0, true)
        }

        return builder.build()
    }

    private fun showCompletionNotification(title: String) {
        try {
            val tapIntent = Intent(this, MainActivity::class.java).apply {
                flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
                putExtra("OPEN_TAB", "DOWNLOADS")
            }
            val pendingIntent = PendingIntent.getActivity(
                this,
                1,
                tapIntent,
                PendingIntent.FLAG_UPDATE_CURRENT or (if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) PendingIntent.FLAG_IMMUTABLE else 0)
            )

            val notification = NotificationCompat.Builder(this, CHANNEL_ID)
                .setSmallIcon(R.mipmap.ic_launcher)
                .setContentTitle("Download Complete! 🍿")
                .setContentText("$title is ready for offline playback")
                .setPriority(NotificationCompat.PRIORITY_DEFAULT)
                .setAutoCancel(true)
                .setContentIntent(pendingIntent)
                .build()

            notificationManager.notify(COMPLETE_NOTIFICATION_ID, notification)
        } catch (_: Throwable) {}
    }

    private fun createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                CHANNEL_ID,
                CHANNEL_NAME,
                NotificationManager.IMPORTANCE_LOW
            ).apply {
                description = "NXLY Stream background download live progress"
                setShowBadge(false)
            }
            notificationManager.createNotificationChannel(channel)
        }
    }

    override fun onDestroy() {
        serviceScope.cancel()
        try {
            if (wakeLock?.isHeld == true) {
                wakeLock?.release()
            }
        } catch (_: Exception) {}
        wakeLock = null
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null
}

