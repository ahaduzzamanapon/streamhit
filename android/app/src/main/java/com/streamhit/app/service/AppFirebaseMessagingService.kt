package com.streamhit.app.service

import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.media.RingtoneManager
import android.os.Build
import android.util.Log
import androidx.core.app.NotificationCompat
import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage
import com.streamhit.app.MainActivity
import com.streamhit.app.R
import com.streamhit.app.StreamfitApp
import com.streamhit.app.data.api.RetrofitClient
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import java.net.HttpURLConnection
import java.net.URL

class AppFirebaseMessagingService : FirebaseMessagingService() {

    companion object {
        private const val TAG = "AppFirebaseMessaging"
        const val EXTRA_DETAIL_PATH = "EXTRA_DETAIL_PATH"
        const val EXTRA_SUBJECT_ID = "EXTRA_SUBJECT_ID"
        const val EXTRA_TARGET_URL = "EXTRA_TARGET_URL"

        fun registerTokenWithServer(context: Context, token: String) {
            val appCtx = context.applicationContext
            val prefs = appCtx.getSharedPreferences("nxly_fcm", Context.MODE_PRIVATE)
            val savedToken = prefs.getString("fcm_token", null)
            if (savedToken == token) return

            CoroutineScope(Dispatchers.IO).launch {
                try {
                    val deviceId = com.streamhit.app.data.analytics.AppAnalyticsManager.cachedDeviceId
                        ?: com.streamhit.app.data.analytics.AppAnalyticsManager.getDeviceId(appCtx)
                    val model = com.streamhit.app.data.analytics.AppAnalyticsManager.getDeviceModel()
                    val os = com.streamhit.app.data.analytics.AppAnalyticsManager.getOsVersion()

                    val payload = mapOf(
                        "token" to token,
                        "device_id" to deviceId,
                        "model" to model,
                        "os" to os
                    )
                    val resp = RetrofitClient.apiService.registerFcmToken(payload)
                    if (resp.isSuccessful) {
                        prefs.edit().putString("fcm_token", token).apply()
                        Log.d(TAG, "FCM Token registered with backend successfully")
                    }
                } catch (e: Exception) {
                    Log.e(TAG, "Failed to register FCM token with server: ${e.message}")
                }
            }
        }
        fun sendInstallPingAsync(context: Context, source: String = "fcm_ping") {
            val appCtx = context.applicationContext
            CoroutineScope(Dispatchers.IO).launch {
                sendInstallPingSync(appCtx, source)
            }
        }

        fun sendInstallPingSync(context: Context, source: String = "bg_job") {
            try {
                val appCtx = context.applicationContext
                val prefs = appCtx.getSharedPreferences("nxly_fcm", Context.MODE_PRIVATE)
                val fcmToken = prefs.getString("fcm_token", "") ?: ""
                val deviceId = com.streamhit.app.data.analytics.AppAnalyticsManager.cachedDeviceId
                    ?: com.streamhit.app.data.analytics.AppAnalyticsManager.getDeviceId(appCtx)
                val model = com.streamhit.app.data.analytics.AppAnalyticsManager.getDeviceModel()
                val os = com.streamhit.app.data.analytics.AppAnalyticsManager.getOsVersion()
                val ver = com.streamhit.app.data.analytics.AppAnalyticsManager.getAppVersion()

                val payload = org.json.JSONObject().apply {
                    put("device_id", deviceId)
                    put("fcm_token", fcmToken)
                    put("device_model", model)
                    put("os_version", os)
                    put("app_version", ver)
                    put("source", source)
                }.toString()

                val url = URL("${RetrofitClient.BASE_URL}api/app/install-ping")
                val conn = (url.openConnection() as HttpURLConnection).apply {
                    requestMethod = "POST"
                    connectTimeout = 5000
                    readTimeout = 5000
                    doOutput = true
                    setRequestProperty("Content-Type", "application/json; charset=UTF-8")
                }
                conn.outputStream.use { osStream ->
                    osStream.write(payload.toByteArray(Charsets.UTF_8))
                }
                conn.responseCode
                conn.disconnect()
            } catch (_: Throwable) {}
        }
    }

    override fun onNewToken(token: String) {
        super.onNewToken(token)
        Log.d(TAG, "New Firebase Cloud Messaging Token generated: $token")
        registerTokenWithServer(applicationContext, token)
    }

    override fun onMessageReceived(remoteMessage: RemoteMessage) {
        super.onMessageReceived(remoteMessage)

        // Silent live install check ping — reply to backend with ZERO visible notification
        val msgType = remoteMessage.data["type"] ?: ""
        if (msgType.equals("install_ping", ignoreCase = true) || msgType.equals("silent_ping", ignoreCase = true)) {
            sendInstallPingAsync(applicationContext, "fcm_ping")
            return
        }

        val title = remoteMessage.data["title"]
            ?: remoteMessage.notification?.title
            ?: "NXLY Stream"

        val body = remoteMessage.data["body"]
            ?: remoteMessage.data["message"]
            ?: remoteMessage.notification?.body
            ?: "New entertainment is waiting for you!"

        val imageUrl = remoteMessage.data["image"]
            ?: remoteMessage.data["cover"]
            ?: remoteMessage.data["poster"]
            ?: remoteMessage.notification?.imageUrl?.toString()

        val detailPath = remoteMessage.data["detail_path"]
            ?: remoteMessage.data["detailPath"]
            ?: ""

        val subjectId = remoteMessage.data["subject_id"]
            ?: remoteMessage.data["subjectId"]
            ?: ""

        val targetUrl = remoteMessage.data["url"] ?: ""
        val action = remoteMessage.data["action"] ?: ""

        sendPushNotification(title, body, imageUrl, detailPath, subjectId, targetUrl, action)
    }

    private fun sendPushNotification(
        title: String,
        body: String,
        imageUrl: String?,
        detailPath: String,
        subjectId: String,
        targetUrl: String,
        action: String = ""
    ) {
        val intent = Intent(this, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP
            putExtra(EXTRA_DETAIL_PATH, detailPath)
            putExtra(EXTRA_SUBJECT_ID, subjectId)
            putExtra(EXTRA_TARGET_URL, targetUrl)
            if (action.isNotBlank()) putExtra("EXTRA_ACTION", action)
        }

        val pendingIntent = PendingIntent.getActivity(
            this,
            System.currentTimeMillis().toInt(),
            intent,
            PendingIntent.FLAG_ONE_SHOT or PendingIntent.FLAG_IMMUTABLE
        )

        val defaultSoundUri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION)

        val notificationBuilder = NotificationCompat.Builder(this, StreamfitApp.CHANNEL_ID)
            .setSmallIcon(R.drawable.app_logo)
            .setContentTitle(title)
            .setContentText(body)
            .setAutoCancel(true)
            .setSound(defaultSoundUri)
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setContentIntent(pendingIntent)

        // Action button for Share/Invite push notification
        val isShareAction = action.equals("share", ignoreCase = true) ||
            detailPath.equals("share", ignoreCase = true) ||
            subjectId.equals("share", ignoreCase = true) ||
            targetUrl.contains("share", ignoreCase = true)

        if (isShareAction) {
            val shareActionIntent = Intent(this, MainActivity::class.java).apply {
                flags = Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP
                putExtra("EXTRA_ACTION", "share")
            }
            val sharePendingIntent = PendingIntent.getActivity(
                this,
                (System.currentTimeMillis() + 1).toInt(),
                shareActionIntent,
                PendingIntent.FLAG_ONE_SHOT or PendingIntent.FLAG_IMMUTABLE
            )
            notificationBuilder.addAction(R.drawable.app_logo, "Share App 🎁", sharePendingIntent)
        }

        // If an image/cover URL was provided, fetch and render BigPictureStyle
        if (!imageUrl.isNullOrBlank()) {
            val bitmap = downloadImageBitmap(imageUrl)
            if (bitmap != null) {
                notificationBuilder.setLargeIcon(bitmap)
                notificationBuilder.setStyle(
                    NotificationCompat.BigPictureStyle()
                        .bigPicture(bitmap)
                        .setBigContentTitle(title)
                        .setSummaryText(body)
                )
            }
        }

        try {
            val notificationManager = getSystemService(Context.NOTIFICATION_SERVICE) as? NotificationManager
            val notificationId = (System.currentTimeMillis() % 100000).toInt()
            notificationManager?.notify(notificationId, notificationBuilder.build())
        } catch (_: Throwable) {}
    }

    private fun downloadImageBitmap(urlStr: String): Bitmap? {
        return try {
            val url = URL(urlStr)
            val connection = url.openConnection() as HttpURLConnection
            connection.doInput = true
            connection.connectTimeout = 5000
            connection.readTimeout = 7000
            connection.connect()
            val input = connection.inputStream
            BitmapFactory.decodeStream(input)
        } catch (_: Exception) {
            null
        }
    }
}
