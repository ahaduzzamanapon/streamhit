package com.streamhit.app

import android.app.ActivityManager
import android.app.Application
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.ComponentCallbacks2
import android.content.Context
import android.os.Build
import coil.Coil
import coil.ImageLoader
import coil.ImageLoaderFactory
import coil.disk.DiskCache
import coil.memory.MemoryCache
import com.streamhit.app.service.InstallPingJobService
import com.streamhit.app.util.CrashReporter
import com.streamhit.app.util.DeviceUtils
import java.io.File

class StreamfitApp : Application(), ImageLoaderFactory {

    companion object {
        const val CHANNEL_ID = "nxly_notifications"
        const val CHANNEL_NAME = "NXLY Notifications"
        const val CHANNEL_DESC = "Movie and TV show updates, new releases, and announcements"
    }

    override fun onCreate() {
        super.onCreate()
        CrashReporter.install(this)
        createNotificationChannel()
        InstallPingJobService.schedule(this)
    }

    override fun newImageLoader(): ImageLoader {
        val am = getSystemService(Context.ACTIVITY_SERVICE) as? ActivityManager
        val isLowRamOrTv = (am?.isLowRamDevice == true) || DeviceUtils.isTvDevice(this)
        val memPercent = if (isLowRamOrTv) 0.12 else 0.18
        val diskBytes = if (isLowRamOrTv) 40L * 1024L * 1024L else 80L * 1024L * 1024L

        return ImageLoader.Builder(this)
            .allowRgb565(true)
            .allowHardware(false)
            .crossfade(!isLowRamOrTv)
            .respectCacheHeaders(false)
            .memoryCache {
                MemoryCache.Builder(this)
                    .maxSizePercent(memPercent)
                    .build()
            }
            .diskCache {
                DiskCache.Builder()
                    .directory(File(cacheDir, "coil_image_cache"))
                    .maxSizeBytes(diskBytes)
                    .build()
            }
            .build()
    }

    override fun onTrimMemory(level: Int) {
        super.onTrimMemory(level)
        if (level >= ComponentCallbacks2.TRIM_MEMORY_RUNNING_LOW) {
            try {
                Coil.imageLoader(this).memoryCache?.clear()
            } catch (_: Exception) {}
        }
    }

    override fun onLowMemory() {
        super.onLowMemory()
        try {
            Coil.imageLoader(this).memoryCache?.clear()
        } catch (_: Exception) {}
    }

    private fun createNotificationChannel() {
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                val importance = NotificationManager.IMPORTANCE_HIGH
                val channel = NotificationChannel(CHANNEL_ID, CHANNEL_NAME, importance).apply {
                    description = CHANNEL_DESC
                    enableLights(true)
                    enableVibration(true)
                }
                val notificationManager = getSystemService(Context.NOTIFICATION_SERVICE) as? NotificationManager
                notificationManager?.createNotificationChannel(channel)
            }
        } catch (_: Throwable) {}
    }
}
