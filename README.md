name: Compilar APK Release Aura

on:
  push:
    branches: [ main, master ]
  workflow_dispatch:

jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Generar estructura Android completa
        run: python3 crear.py
      - uses: actions/setup-java@v4
        with:
          distribution: 'temurin'
          java-version: '17'
      - uses: gradle/actions/setup-gradle@v4
        with:
          gradle-version: '8.11.1'
      - name: Compilar APK Release Optimizado
        run: gradle assembleRelease --no-daemon
      - name: Subir APK listo
        uses: actions/upload-artifact@v4
        with:
          name: Aura-Music-Release-APK
          path: app/build/outputs/apk/release/app-release.apk
          import os

files = {
    "settings.gradle.kts": r'''
pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
        maven("https://jitpack.io")
    }
}
rootProject.name = "AuraMusic"
include(":app")
''',

    "build.gradle.kts": r'''
plugins {
    id("com.android.application") version "8.10.1" apply false
    id("org.jetbrains.kotlin.android") version "2.1.20" apply false
    id("org.jetbrains.kotlin.plugin.compose") version "2.1.20" apply false
}
''',

    "gradle.properties": r'''
org.gradle.jvmargs=-Xmx3072m -Dfile.encoding=UTF-8
android.useAndroidX=true
kotlin.code.style=official
android.nonTransitiveRClass=true
''',

    "app/proguard-rules.pro": r'''
-keep class com.aura.music.** { *; }
-keep class org.schabi.newpipe.** { *; }
-keep class org.mozilla.javascript.** { *; }
-keep class com.grack.nanojson.** { *; }
-keep class org.jsoup.** { *; }

-dontwarn org.schabi.newpipe.**
-dontwarn org.mozilla.javascript.**
-dontwarn okhttp3.**
-dontwarn okio.**
-dontwarn javax.annotation.**
''',

    "app/build.gradle.kts": r'''
plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

android {
    namespace = "com.aura.music"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.aura.music"
        minSdk = 29
        targetSdk = 35
        versionCode = 1
        versionName = "1.0"
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
            signingConfig = signingConfigs.getByName("debug")
        }
    }

    buildFeatures {
        compose = true
    }

    compileOptions {
        isCoreLibraryDesugaringEnabled = true
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }
}

dependencies {
    coreLibraryDesugaring("com.android.tools:desugar_jdk_libs_nio:2.1.5")

    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.activity:activity-compose:1.10.0")
    implementation(platform("androidx.compose:compose-bom:2025.01.00"))
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-graphics")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-extended")

    implementation("androidx.media3:media3-exoplayer:1.5.1")
    implementation("androidx.media3:media3-session:1.5.1")

    implementation("io.coil-kt.coil3:coil-compose:3.1.0")
    implementation("io.coil-kt.coil3:coil-network-okhttp:3.1.0")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    implementation("com.github.TeamNewPipe:NewPipeExtractor:v0.27.0")
}
''',

    "app/src/main/AndroidManifest.xml": r'''
<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android">

    <uses-permission android:name="android.permission.INTERNET" />
    <uses-permission android:name="android.permission.FOREGROUND_SERVICE" />
    <uses-permission android:name="android.permission.FOREGROUND_SERVICE_MEDIA_PLAYBACK" />
    <uses-permission android:name="android.permission.MODIFY_AUDIO_SETTINGS" />
    <uses-permission android:name="android.permission.WAKE_LOCK" />
    <uses-permission android:name="android.permission.POST_NOTIFICATIONS" />
    <uses-permission android:name="android.permission.READ_MEDIA_AUDIO" />
    <uses-permission android:name="android.permission.READ_EXTERNAL_STORAGE" android:maxSdkVersion="32" />

    <application
        android:allowBackup="true"
        android:icon="@android:drawable/sym_def_app_icon"
        android:label="AURA Music"
        android:theme="@android:style/Theme.Material.NoActionBar"
        android:enableOnBackInvokedCallback="true">

        <activity
            android:name=".MainActivity"
            android:exported="true"
            android:launchMode="singleTop">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>

        <service
            android:name=".AuraPlaybackService"
            android:exported="true"
            android:foregroundServiceType="mediaPlayback">
            <intent-filter>
                <action android:name="androidx.media3.session.MediaSessionService" />
            </intent-filter>
        </service>
    </application>
</manifest>
''',

    "app/src/main/java/com/aura/music/AudioEngine.kt": r'''
package com.aura.music

import android.content.ContentUris
import android.content.Context
import android.media.AudioAttributes as SysAudioAttributes
import android.media.AudioDeviceCallback
import android.media.AudioDeviceInfo
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioTrack
import android.media.audiofx.BassBoost
import android.media.audiofx.DynamicsProcessing
import android.media.audiofx.Equalizer
import android.media.audiofx.PresetReverb
import android.media.audiofx.Virtualizer
import android.net.Uri
import android.provider.MediaStore
import androidx.annotation.OptIn
import androidx.media3.common.AudioAttributes
import androidx.media3.common.C
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.session.MediaSession
import androidx.media3.session.MediaSessionService
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import org.schabi.newpipe.extractor.NewPipe
import org.schabi.newpipe.extractor.ServiceList
import org.schabi.newpipe.extractor.downloader.Downloader
import org.schabi.newpipe.extractor.downloader.Request
import org.schabi.newpipe.extractor.downloader.Response
import org.schabi.newpipe.extractor.services.youtube.linkHandler.YoutubeSearchQueryHandlerFactory
import org.schabi.newpipe.extractor.stream.StreamInfo
import org.schabi.newpipe.extractor.stream.StreamInfoItem
import java.net.URLEncoder
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread
import kotlin.math.sqrt
import kotlin.random.Random

data class AuraTrack(
    val id: String,
    val title: String,
    val artist: String,
    val artworkUrl: String,
    val sourceUrl: String,
    val isLocal: Boolean = false,
    val qualityLabel: String = "YTM OPUS"
)

data class LyricLine(val timeMs: Long, val text: String)

object AudioBus {
    private val _sessionId = MutableStateFlow(0)
    val sessionId = _sessionId.asStateFlow()
    fun updateSession(id: Int) { if (id > 0) _sessionId.value = id }
}

class AuraPlaybackService : MediaSessionService() {
    private var mediaSession: MediaSession? = null

    @OptIn(UnstableApi::class)
    override fun onCreate() {
        super.onCreate()
        val attrs = AudioAttributes.Builder()
            .setContentType(C.AUDIO_CONTENT_TYPE_MUSIC)
            .setUsage(C.USAGE_MEDIA)
            .build()

        val player = ExoPlayer.Builder(this)
            .setAudioAttributes(attrs, true)
            .setHandleAudioBecomingNoisy(true)
            .build()

        AudioBus.updateSession(player.audioSessionId)
        player.addListener(object : Player.Listener {
            override fun onAudioSessionIdChanged(audioSessionId: Int) {
                AudioBus.updateSession(audioSessionId)
            }
        })

        mediaSession = MediaSession.Builder(this, player).build()
    }

    override fun onGetSession(controllerInfo: MediaSession.ControllerInfo): MediaSession? = mediaSession

    override fun onDestroy() {
        mediaSession?.run {
            player.release()
            release()
            mediaSession = null
        }
        super.onDestroy()
    }
}

class NpDownloader : Downloader() {
    private val client = OkHttpClient.Builder().readTimeout(25, TimeUnit.SECONDS).build()

    override fun execute(request: Request): Response {
        val builder = okhttp3.Request.Builder()
            .url(request.url())
            .header("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:140.0) Gecko/20100101 Firefox/140.0")

        request.headers().forEach { (k, vals) -> vals.forEach { v -> builder.addHeader(k, v) } }

        val data = request.dataToSend()
        when (request.httpMethod()) {
            "POST" -> builder.post((data ?: ByteArray(0)).toRequestBody(null))
            "HEAD" -> builder.head()
            else -> builder.get()
        }

        client.newCall(builder.build()).execute().use { res ->
            return Response(res.code, res.message, res.headers.toMultimap(), res.body?.string() ?: "", res.request.url.toString())
        }
    }
}

object YouTubeMusicRepo {
    private var initialized = false
    private fun ensureInit() {
        if (!initialized) {
            NewPipe.init(NpDownloader())
            initialized = true
        }
    }

    suspend fun searchSongs(query: String): List<AuraTrack> = withContext(Dispatchers.IO) {
        ensureInit()
        runCatching {
            val ex = ServiceList.YouTube.getSearchExtractor(query, listOf(YoutubeSearchQueryHandlerFactory.MUSIC_SONGS), null)
            ex.fetchPage()
            ex.initialPage.items.filterIsInstance<StreamInfoItem>().take(15).map { item ->
                AuraTrack(
                    id = item.url,
                    title = item.name ?: "Sin título",
                    artist = item.uploaderName ?: "YouTube Music",
                    artworkUrl = item.thumbnails.lastOrNull()?.url ?: "",
                    sourceUrl = item.url,
                    isLocal = false,
                    qualityLabel = "YTM HI-RES"
                )
            }
        }.getOrElse { emptyList() }
    }

    suspend fun resolveStreamUrl(youtubeUrl: String): Pair<String, String>? = withContext(Dispatchers.IO) {
        ensureInit()
        runCatching {
            val info = StreamInfo.getInfo(ServiceList.YouTube, youtubeUrl)
            val best = info.audioStreams.maxByOrNull { it.averageBitrate }
            best?.let { it.content to "${it.format?.name ?: "OPUS"} ${it.averageBitrate}k" }
        }.getOrNull()
    }
}

object LyricsRepo {
    private val http = OkHttpClient.Builder().readTimeout(12, TimeUnit.SECONDS).build()
    private val lrcRegex = Regex("""\[(\d+):(\d+(?:\.\d+)?)\](.*)""")

    suspend fun fetchLyrics(title: String, artist: String): List<LyricLine> = withContext(Dispatchers.IO) {
        runCatching {
            val t = URLEncoder.encode(title.substringBefore("(").trim(), "UTF-8")
            val a = URLEncoder.encode(artist.substringBefore("-").trim(), "UTF-8")
            val req = okhttp3.Request.Builder().url("https://lrclib.net/api/search?track_name=$t&artist_name=$a").build()
            http.newCall(req).execute().use { res ->
                val arr = JSONArray(res.body?.string() ?: "[]")
                if (arr.length() == 0) return@use emptyList()
                val obj = arr.getJSONObject(0)
                val synced = obj.optString("syncedLyrics", "")
                if (synced.isNotBlank()) {
                    synced.lines().mapNotNull { line ->
                        val m = lrcRegex.find(line) ?: return@mapNotNull null
                        val min = m.groupValues[1].toLongOrNull() ?: 0L
                        val sec = (m.groupValues[2].toDoubleOrNull() ?: 0.0) * 1000.0
                        val txt = m.groupValues[3].trim()
                        if (txt.isBlank()) null else LyricLine(min * 60_000L + sec.toLong(), txt)
                    }
                } else {
                    val plain = obj.optString("plainLyrics", "")
                    plain.lines().filter { it.isNotBlank() }.mapIndexed { i, l -> LyricLine(i * 4000L, l) }
                }
            }
        }.getOrElse { emptyList() }
    }
}

object LocalAudioScanner {
    suspend fun scanDevice(context: Context): List<AuraTrack> = withContext(Dispatchers.IO) {
        val list = mutableListOf<AuraTrack>()
        val uri = MediaStore.Audio.Media.EXTERNAL_CONTENT_URI
        val proj = arrayOf(
            MediaStore.Audio.Media._ID,
            MediaStore.Audio.Media.TITLE,
            MediaStore.Audio.Media.ARTIST,
            MediaStore.Audio.Media.MIME_TYPE,
            MediaStore.Audio.Media.ALBUM_ID
        )
        runCatching {
            context.contentResolver.query(uri, proj, "${MediaStore.Audio.Media.IS_MUSIC} != 0", null, "${MediaStore.Audio.Media.DATE_ADDED} DESC")?.use { c ->
                val idC = c.getColumnIndexOrThrow(MediaStore.Audio.Media._ID)
                val tC = c.getColumnIndexOrThrow(MediaStore.Audio.Media.TITLE)
                val aC = c.getColumnIndexOrThrow(MediaStore.Audio.Media.ARTIST)
                val mC = c.getColumnIndexOrThrow(MediaStore.Audio.Media.MIME_TYPE)
                val alC = c.getColumnIndexOrThrow(MediaStore.Audio.Media.ALBUM_ID)
                while (c.moveToNext()) {
                    val id = c.getLong(idC)
                    val albumId = c.getLong(alC)
                    val artUri = ContentUris.withAppendedId(Uri.parse("content://media/external/audio/albumart"), albumId).toString()
                    val mime = c.getString(mC) ?: ""
                    val q = if (mime.contains("flac", true) || mime.contains("wav", true)) "FLAC LOSSLESS" else "LOCAL HI-FI"
                    list.add(
                        AuraTrack(
                            id = "loc_$id",
                            title = c.getString(tC) ?: "Pista Local",
                            artist = c.getString(aC) ?: "Desconocido",
                            artworkUrl = artUri,
                            sourceUrl = ContentUris.withAppendedId(uri, id).toString(),
                            isLocal = true,
                            qualityLabel = q
                        )
                    )
                }
            }
        }
        list
    }
}

class AmbientRainPlayer {
    @Volatile private var running = false
    @Volatile private var level = 0f

    fun setLevel(pct: Float) {
        level = pct.coerceIn(0f, 1f)
        if (level <= 0.01f) stop() else if (!running) start()
    }

    private fun start() {
        running = true
        thread(isDaemon = true) {
            val sr = 22050
            val bufSize = AudioTrack.getMinBufferSize(sr, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT).coerceAtLeast(2048)
            val at = AudioTrack.Builder()
                .setAudioAttributes(SysAudioAttributes.Builder().setUsage(SysAudioAttributes.USAGE_MEDIA).setContentType(SysAudioAttributes.CONTENT_TYPE_MUSIC).build())
                .setAudioFormat(AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT).setSampleRate(sr).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
                .setBufferSizeInBytes(bufSize)
                .build()
            at.play()
            val samples = ShortArray(bufSize / 2)
            var last = 0f
            while (running) {
                val gain = level * 4200f
                for (i in samples.indices) {
                    val white = Random.nextFloat() * 2f - 1f
                    last = (last + 0.03f * white) / 1.03f
                    samples[i] = (last * gain).toInt().coerceIn(-32767, 32767).toShort()
                }
                at.write(samples, 0, samples.size)
            }
            runCatching { at.stop(); at.release() }
        }
    }

    fun stop() { running = false }
}

class AudioDspController(context: Context) {
    private val audioManager = context.getSystemService(Context.AUDIO_SERVICE) as AudioManager
    private var dp: DynamicsProcessing? = null
    private var fallbackEq: Equalizer? = null
    private var bass: BassBoost? = null
    private var virt: Virtualizer? = null
    private var reverb: PresetReverb? = null
    val rainPlayer = AmbientRainPlayer()

    val centers = floatArrayOf(32f, 64f, 125f, 250f, 500f, 1000f, 2000f, 4000f, 8000f, 16000f)
    private val edges = FloatArray(centers.size) { i ->
        if (i < centers.lastIndex) sqrt(centers[i] * centers[i + 1]) else 20_000f
    }

    var eqGains = FloatArray(10) { 0f }
    var autoEqGains = FloatArray(10) { 0f }
    var bypass = false
    var bassStrength = 0
    var spatialStrength = 450
    var roomPreset: Short = PresetReverb.PRESET_NONE

    private val _outputDevice = MutableStateFlow("Altavoz")
    val outputDevice = _outputDevice.asStateFlow()

    private val devCallback = object : AudioDeviceCallback() {
        override fun onAudioDevicesAdded(addedDevices: Array<out AudioDeviceInfo>?) = refreshOutput()
        override fun onAudioDevicesRemoved(removedDevices: Array<out AudioDeviceInfo>?) = refreshOutput()
    }

    init {
        refreshOutput()
        audioManager.registerAudioDeviceCallback(devCallback, null)
    }

    private fun refreshOutput() {
        val outs = audioManager.getDevices(AudioManager.GET_DEVICES_OUTPUTS)
        _outputDevice.value = when {
            outs.any { it.type == AudioDeviceInfo.TYPE_USB_HEADSET || it.type == AudioDeviceInfo.TYPE_USB_DEVICE } -> "DAC / USB-C Hi-Res"
            outs.any { it.type == AudioDeviceInfo.TYPE_BLUETOOTH_A2DP } -> "Bluetooth HD / LDAC"
            outs.any { it.type == AudioDeviceInfo.TYPE_WIRED_HEADPHONES || it.type == AudioDeviceInfo.TYPE_WIRED_HEADSET } -> "Audífonos Cable"
            else -> "Altavoz"
        }
    }

    fun attachSession(sessionId: Int) {
        if (sessionId <= 0) return
        releaseEffectsOnly()
        val dpReady = runCatching {
            val cfg = DynamicsProcessing.Config.Builder(
                DynamicsProcessing.VARIANT_FAVOR_FREQUENCY_RESOLUTION,
                2, true, 10, false, 0, false, 0, true
            ).setPreferredFrameDuration(40f).build()

            dp = DynamicsProcessing(0, sessionId, cfg).apply {
                enabled = true
                setLimiterAllChannelsTo(DynamicsProcessing.Limiter(true, true, 0, 1f, 60f, 10f, -0.3f, 0f))
            }
            true
        }.getOrDefault(false)

        if (!dpReady) {
            runCatching { fallbackEq = Equalizer(0, sessionId).apply { enabled = true } }
        }
        runCatching { bass = BassBoost(0, sessionId).apply { enabled = true } }
        runCatching { virt = Virtualizer(0, sessionId).apply { enabled = true } }
        runCatching { reverb = PresetReverb(0, sessionId).apply { enabled = true } }
        applyAll()
    }

    fun applyAll() {
        val combined = FloatArray(10) { i ->
            if (bypass) 0f else (eqGains[i] + autoEqGains[i]).coerceIn(-12f, 12f)
        }
        dp?.let { proc ->
            runCatching {
                val eq = DynamicsProcessing.Eq(true, true, 10)
                combined.forEachIndexed { i, g -> eq.setBand(i, DynamicsProcessing.EqBand(true, edges[i], g)) }
                val maxBoost = combined.maxOrNull()?.coerceAtLeast(0f) ?: 0f
                proc.setInputGainAllChannelsTo(if (maxBoost > 0f && !bypass) -(maxBoost + 0.8f) else 0f)
                proc.setPreEqAllChannelsTo(eq)
            }
        }
        fallbackEq?.let { eq ->
            runCatching {
                val bands = eq.numberOfBands.toInt()
                val range = eq.bandLevelRange
                for (b in 0 until b
