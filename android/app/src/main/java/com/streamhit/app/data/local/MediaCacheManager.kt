package com.streamhit.app.data.local

import android.content.Context
import androidx.annotation.OptIn
import androidx.media3.common.util.UnstableApi
import androidx.media3.database.StandaloneDatabaseProvider
import androidx.media3.datasource.DataSource
import androidx.media3.datasource.DefaultDataSource
import androidx.media3.datasource.cache.CacheDataSource
import androidx.media3.datasource.cache.LeastRecentlyUsedCacheEvictor
import androidx.media3.datasource.cache.SimpleCache
import androidx.media3.datasource.okhttp.OkHttpDataSource
import okhttp3.ConnectionPool
import okhttp3.OkHttpClient
import java.io.File
import java.util.concurrent.TimeUnit

@OptIn(UnstableApi::class)
object MediaCacheManager {

    private const val MAX_CACHE_SIZE_PHONE_BYTES = 350L * 1024L * 1024L
    private const val MAX_CACHE_SIZE_TV_BYTES = 100L * 1024L * 1024L
    private const val CACHE_DIR_NAME = "stream_media_cache"

    @Volatile
    private var simpleCache: SimpleCache? = null

    @Volatile
    private var cacheDataSourceFactory: DataSource.Factory? = null

    @Volatile
    private var directDataSourceFactory: DataSource.Factory? = null

    @Volatile
    private var okHttpClient: OkHttpClient? = null

    @Synchronized
    fun getOkHttpClient(): OkHttpClient {
        if (okHttpClient == null) {
            okHttpClient = OkHttpClient.Builder()
                .connectionPool(ConnectionPool(16, 5, TimeUnit.MINUTES))
                .connectTimeout(10, TimeUnit.SECONDS)
                .readTimeout(25, TimeUnit.SECONDS)
                .retryOnConnectionFailure(true)
                .followRedirects(true)
                .followSslRedirects(true)
                .addInterceptor { chain ->
                    val req = chain.request()
                    val host = req.url.host.lowercase()
                    val reqBuilder = req.newBuilder()
                        .header("User-Agent", "okhttp/4.12.0")
                        .header("Accept", "*/*")
                        .header("Accept-Encoding", "identity")

                    // Specific host overrides
                    if (host.contains("tapmad")) {
                        reqBuilder.header("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")
                        reqBuilder.header("Referer", "https://www.tapmad.com/")
                    } else if (host.contains("bcdnxw")) {
                        reqBuilder.header("Origin", "https://123movienow.cc")
                        reqBuilder.header("Referer", "https://123movienow.cc/")
                    }
                    chain.proceed(reqBuilder.build())
                }
                .build()
        }
        return okHttpClient!!
    }

    @Synchronized
    fun getCache(context: Context): SimpleCache? {
        if (simpleCache == null) {
            try {
                val appCtx = context.applicationContext
                val cacheDir = File(appCtx.cacheDir, CACHE_DIR_NAME)
                if (!cacheDir.exists()) {
                    cacheDir.mkdirs()
                }
                val am = appCtx.getSystemService(Context.ACTIVITY_SERVICE) as? android.app.ActivityManager
                val isLowRamOrTv = (am?.isLowRamDevice == true) || com.streamhit.app.util.DeviceUtils.isTvDevice(appCtx)
                val budget = if (isLowRamOrTv) MAX_CACHE_SIZE_TV_BYTES else MAX_CACHE_SIZE_PHONE_BYTES
                val evictor = LeastRecentlyUsedCacheEvictor(budget)
                val databaseProvider = StandaloneDatabaseProvider(appCtx)
                simpleCache = SimpleCache(cacheDir, evictor, databaseProvider)
            } catch (_: Throwable) {
                simpleCache = null
            }
        }
        return simpleCache
    }

    @Synchronized
    fun getDataSourceFactory(context: Context): DataSource.Factory {
        if (cacheDataSourceFactory == null) {
            val cache = getCache(context)
            val httpDataSourceFactory = OkHttpDataSource.Factory(getOkHttpClient())
            val upstreamFactory = DefaultDataSource.Factory(context.applicationContext, httpDataSourceFactory)

            cacheDataSourceFactory = if (cache != null) {
                CacheDataSource.Factory()
                    .setCache(cache)
                    .setUpstreamDataSourceFactory(upstreamFactory)
                    .setFlags(CacheDataSource.FLAG_IGNORE_CACHE_ON_ERROR)
            } else {
                upstreamFactory
            }
        }
        return cacheDataSourceFactory!!
    }

    /**
     * Direct HTTP DataSource bypassing disk SimpleCache.
     * Prevents disk I/O bottlenecks and cache churn for live HLS streams, especially on Android TV devices.
     */
    @Synchronized
    fun getDirectDataSourceFactory(context: Context): DataSource.Factory {
        if (directDataSourceFactory == null) {
            val httpDataSourceFactory = OkHttpDataSource.Factory(getOkHttpClient())
            directDataSourceFactory = DefaultDataSource.Factory(context.applicationContext, httpDataSourceFactory)
        }
        return directDataSourceFactory!!
    }

    fun release() {
        try {
            simpleCache?.release()
            simpleCache = null
            cacheDataSourceFactory = null
            directDataSourceFactory = null
        } catch (_: Exception) {}
    }
}
