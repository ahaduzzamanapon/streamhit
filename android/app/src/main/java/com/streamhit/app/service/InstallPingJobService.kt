package com.streamhit.app.service

import android.app.job.JobInfo
import android.app.job.JobParameters
import android.app.job.JobScheduler
import android.app.job.JobService
import android.content.ComponentName
import android.content.Context
import android.os.Build

/**
 * Lightweight periodic background ping (every 12 hours when network is available)
 * so the admin dashboard can track live currently-installed devices without any
 * foreground service, notification, or extra Gradle dependencies.
 */
class InstallPingJobService : JobService() {

    companion object {
        private const val JOB_ID = 9412
        private const val INTERVAL_MS = 12L * 60L * 60L * 1000L // 12 hours

        fun schedule(context: Context) {
            try {
                val appCtx = context.applicationContext
                val scheduler = appCtx.getSystemService(Context.JOB_SCHEDULER_SERVICE) as? JobScheduler ?: return
                val existing = scheduler.getPendingJob(JOB_ID)
                if (existing != null) return

                val component = ComponentName(appCtx, InstallPingJobService::class.java)
                val builder = JobInfo.Builder(JOB_ID, component)
                    .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                    .setPeriodic(INTERVAL_MS)
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                    builder.setRequiresBatteryNotLow(true)
                }
                scheduler.schedule(builder.build())
            } catch (_: Throwable) {}
        }
    }

    override fun onStartJob(params: JobParameters?): Boolean {
        val appCtx = applicationContext
        val worker = Thread {
            try {
                AppFirebaseMessagingService.sendInstallPingSync(appCtx, "bg_job")
            } catch (_: Throwable) {
            } finally {
                try {
                    jobFinished(params, false)
                } catch (_: Throwable) {}
            }
        }
        worker.isDaemon = true
        worker.start()
        return true
    }

    override fun onStopJob(params: JobParameters?): Boolean = false
}

