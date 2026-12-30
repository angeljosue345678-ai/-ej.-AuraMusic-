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
                for (b in 0 until bands) {
                    val mapped = combined[((b * 10) / bands).coerceIn(0, 9)] / 12f
                    val lvl = (mapped * range[1]).toInt().coerceIn(range[0].toInt(), range[1].toInt())
                    eq.setBandLevel(b.toShort(), lvl.toShort())
                }
            }
        }
        runCatching {
            bass?.setStrength(if (bypass) 0 else bassStrength.toShort())
            virt?.setStrength(if (bypass) 0 else spatialStrength.toShort())
            reverb?.preset = if (bypass) PresetReverb.PRESET_NONE else roomPreset
        }
    }

    private fun releaseEffectsOnly() {
        runCatching { dp?.release(); fallbackEq?.release(); bass?.release(); virt?.release(); reverb?.release() }
        dp = null; fallbackEq = null; bass = null; virt = null; reverb = null
    }

    fun release() {
        releaseEffectsOnly()
        rainPlayer.stop()
        runCatching { audioManager.unregisterAudioDeviceCallback(devCallback) }
    }
}

object GeminiClient {
    private val http = OkHttpClient.Builder().readTimeout(20, TimeUnit.SECONDS).build()

    suspend fun ask(apiKey: String, prompt: String): String = withContext(Dispatchers.IO) {
        if (apiKey.isBlank()) {
            return@withContext "Pega tu Gemini API Key arriba para conversar en vivo. Mientras tanto puedo ejecutar comandos directos como 'Sony', 'Pixel Buds', 'Espacial' o 'Rejilla Cyber'."
        }
        runCatching {
            val bodyJson = JSONObject().apply {
                put("systemInstruction", JSONObject().put("parts", JSONArray().put(JSONObject().put("text", "Eres Aura IA en español dentro de una app de música Liquid Glass estilo Voxtrona y Mochy. Sé breve y útil."))))
                put("contents", JSONArray().put(JSONObject().put("parts", JSONArray().put(JSONObject().put("text", prompt)))))
            }
            val req = okhttp3.Request.Builder()
                .url("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent?key=${apiKey.trim()}")
                .post(bodyJson.toString().toRequestBody("application/json".toMediaType()))
                .build()
            http.newCall(req).execute().use { res ->
                val json = JSONObject(res.body?.string() ?: "{}")
                json.optJSONArray("candidates")?.optJSONObject(0)?.optJSONObject("content")
                    ?.optJSONArray("parts")?.optJSONObject(0)?.optString("text")
                    ?: "Revisa tu API Key de Gemini."
            }
        }.getOrElse { "Error de red: ${it.localizedMessage}" }
    }
}
''',

    "app/src/main/java/com/aura/music/MainActivity.kt": r'''
package com.aura.music

import android.Manifest
import android.content.ComponentName
import android.content.Context
import android.content.pm.PackageManager
import android.graphics.RuntimeShader
import android.media.audiofx.PresetReverb
import android.os.Build
import android.os.Bundle
import android.os.PowerManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.blur
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.draw.scale
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.ShaderBrush
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.common.PlaybackParameters
import androidx.media3.common.Player
import androidx.media3.session.MediaController
import androidx.media3.session.SessionToken
import coil3.compose.AsyncImage
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.math.atan2
import kotlin.math.hypot
import kotlin.math.roundToInt

data class CollabTheme(val id: String, val name: String, val c1: Color, val c2: Color, val c3: Color)

val collabThemes = listOf(
    CollabTheme("obsidian", "Obsidiana Pura", Color(0xFF38E8FF), Color(0xFF7B61FF), Color(0xFFFF3B7F)),
    CollabTheme("cyber", "Rejilla Cyber", Color(0xFF00F0FF), Color(0xFF0066FF), Color(0xFFFF007A)),
    CollabTheme("crimson", "Espada Carmesí", Color(0xFFFF3B5C), Color(0xFF8A0F2E), Color(0xFFFF8C42)),
    CollabTheme("gold", "Tubo Dorado", Color(0xFFFFD166), Color(0xFFD96B43), Color(0xFF4ECDC4)),
    CollabTheme("sakura", "Sakura Cristal", Color(0xFFFF85B3), Color(0xFF9B5DE5), Color(0xFFFEE440)),
    CollabTheme("arcane", "Arcano Místico", Color(0xFF9D4EDD), Color(0xFF3C096C), Color(0xFFFF9E00))
)

const val LIQUID_SHADER = """
uniform float2 uRes;
uniform float uTime;
uniform float3 uC1;
uniform float3 uC2;
uniform float3 uC3;

half4 main(float2 fragCoord) {
    float2 uv = fragCoord / uRes;
    float t = uTime * 0.25;
    float2 p1 = float2(0.25 + 0.2 * sin(t), 0.2 + 0.15 * cos(t * 1.2));
    float2 p2 = float2(0.75 + 0.2 * cos(t * 0.9), 0.78 + 0.18 * sin(t * 1.1));
    float2 p3 = float2(0.5 + 0.22 * sin(t * 1.3), 0.48 + 0.2 * cos(t * 0.8));

    float d1 = smoothstep(0.75, 0.0, distance(uv, p1));
    float d2 = smoothstep(0.85, 0.0, distance(uv, p2));
    float d3 = smoothstep(0.65, 0.0, distance(uv, p3));

    float3 col = float3(0.02, 0.025, 0.045);
    col += uC1 * d1 * 0.36;
    col += uC2 * d2 * 0.34;
    col += uC3 * d3 * 0.20;
    return half4(col, 1.0);
}
"""

class MainActivity : ComponentActivity() {
    private lateinit var dsp: AudioDspController

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        dsp = AudioDspController(this)
        setContent { AuraApp(dsp) }
    }

    override fun onDestroy() {
        dsp.release()
        super.onDestroy()
    }
}

@Composable
fun AuraApp(dsp: AudioDspController) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val powerSave = remember { (ctx.getSystemService(Context.POWER_SERVICE) as PowerManager).isPowerSaveMode }

    var controller by remember { mutableStateOf<MediaController?>(null) }
    var activeTab by remember { mutableIntStateOf(0) }
    var showPlayer by remember { mutableStateOf(false) }
    var driveMode by remember { mutableStateOf(false) }
    var theme by remember { mutableStateOf(collabThemes[0]) }
    var shaderEnabled by remember { mutableStateOf(!powerSave) }

    var searchQuery by remember { mutableStateOf("Synthwave Night Drive") }
    val queue = remember { mutableStateListOf<AuraTrack>() }
    var localTracks by remember { mutableStateOf<List<AuraTrack>>(emptyList()) }
    var loadingSearch by remember { mutableStateOf(false) }

    var currentIdx by remember { mutableIntStateOf(-1) }
    val currentTrack = queue.getOrNull(currentIdx)
    var isPlaying by remember { mutableStateOf(false) }
    var positionMs by remember { mutableLongStateOf(0L) }
    var durationMs by remember { mutableLongStateOf(1L) }
    var playerStyle by remember { mutableIntStateOf(0) }
    var fineVolume by remember { mutableFloatStateOf(0.85f) }
    var sleepMinutes by remember { mutableIntStateOf(0) }
    var lyrics by remember { mutableStateOf<List<LyricLine>>(emptyList()) }

    val eqLabels = listOf("32", "64", "125", "250", "500", "1K", "2K", "4K", "8K", "16K")
    val eqSliders = remember { mutableStateListOf(0f, 0f, 0f, 0f, 0f, 0f, 0f, 0f, 0f, 0f) }
    var autoEqName by remember { mutableStateOf("Plano") }
    var bassPct by remember { mutableFloatStateOf(0f) }
    var spatialPct by remember { mutableFloatStateOf(0.45f) }
    var dolbyRoom by remember { mutableStateOf(false) }
    var bypassOn by remember { mutableStateOf(false) }
    var speedVal by remember { mutableFloatStateOf(1f) }
    var rainPct by remember { mutableFloatStateOf(0f) }
    val outputDev by dsp.outputDevice.collectAsState()

    var geminiKey by remember { mutableStateOf("") }
    var aiInput by remember { mutableStateOf("") }
    val chatMessages = remember { mutableStateListOf("Aura IA" to "Estoy en mi espacio aparte. Busca música real de YouTube Music, calibra AutoEq o pega tu Gemini API Key arriba.") }

    val notifLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {}

    fun playAtIndex(idx: Int) {
        val tr = queue.getOrNull(idx) ?: return
        if (Build.VERSION.SDK_INT >= 33 && ContextCompat.checkSelfPermission(ctx, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            notifLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
        }
        currentIdx = idx
        lyrics = emptyList()
        scope.launch {
            val streamUrl = if (tr.isLocal) tr.sourceUrl else {
                YouTubeMusicRepo.resolveStreamUrl(tr.sourceUrl)?.first ?: return@launch
            }
            val item = MediaItem.Builder()
                .setUri(streamUrl)
                .setMediaMetadata(
                    MediaMetadata.Builder()
                        .setTitle(tr.title)
                        .setArtist(tr.artist)
                        .setArtworkUri(if (tr.artworkUrl.isNotBlank()) android.net.Uri.parse(tr.artworkUrl) else null)
                        .build()
                ).build()
            controller?.apply {
                setMediaItem(item)
                volume = fineVolume
                setPlaybackParameters(PlaybackParameters(speedVal, if (speedVal == 1f) 1f else speedVal))
                prepare()
                play()
            }
            lyrics = LyricsRepo.fetchLyrics(tr.title, tr.artist)
        }
    }

    fun playNext() { if (queue.isNotEmpty()) playAtIndex((currentIdx + 1) % queue.size) }
    fun playPrev() { if (queue.isNotEmpty()) playAtIndex((currentIdx - 1 + queue.size) % queue.size) }

    DisposableEffect(Unit) {
        val token = SessionToken(ctx, ComponentName(ctx, AuraPlaybackService::class.java))
        val future = MediaController.Builder(ctx, token).buildAsync()
        future.addListener({
            val mc = future.get()
            controller = mc
            mc.addListener(object : Player.Listener {
                override fun onIsPlayingChanged(playing: Boolean) { isPlaying = playing }
                override fun onPlaybackStateChanged(state: Int) { if (state == Player.STATE_ENDED) playNext() }
            })
        }, ContextCompat.getMainExecutor(ctx))
        onDispose { controller?.release() }
    }

    LaunchedEffect(Unit) { AudioBus.sessionId.collect { sid -> if (sid > 0) dsp.attachSession(sid) } }

    LaunchedEffect(isPlaying) {
        while (isPlaying) {
            controller?.let { positionMs = it.currentPosition; durationMs = it.duration.coerceAtLeast(1L) }
            delay(350)
        }
    }

    LaunchedEffect(sleepMinutes) {
        if (sleepMinutes > 0) {
            delay(sleepMinutes * 60_000L)
            val startVol = fineVolume
            for (step in 10 downTo 1) { controller?.volume = startVol * (step / 10f); delay(350) }
            controller?.pause(); controller?.volume = fineVolume; sleepMinutes = 0
        }
    }

    LaunchedEffect(Unit) {
        loadingSearch = true
        val res = YouTubeMusicRepo.searchSongs(searchQuery)
        queue.clear(); queue.addAll(res)
        loadingSearch = false
        localTracks = LocalAudioScanner.scanDevice(ctx)
    }

    val permLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (granted) scope.launch { localTracks = LocalAudioScanner.scanDevice(ctx) }
    }

    BackHandler(enabled = driveMode || showPlayer) {
        if (driveMode) driveMode = false else showPlayer = false
    }

    fun applyAutoEq(profile: String) {
        autoEqName = profile
        dsp.autoEqGains = when (profile) {
            "Pixel Buds" -> floatArrayOf(2f, 1.5f, 0f, -1f, 0f, 1f, 2f, 2.5f, 1.5f, 1f)
            "Sony XM5" -> floatArrayOf(-3f, -3.5f, -2f, -1f, 1f, 2f, 3f, 3f, 2.5f, 2f)
            "AirPods Pro" -> floatArrayOf(1.8f, 0.5f, -0.5f, 0f, 0.5f, 1f, 1.8f, 2.2f, 1.5f, 1f)
            "KZ ZS10" -> floatArrayOf(-1f, -1f, 0f, 1f, 1.5f, 0f, -2f, -3.5f, -2f, -1f)
            "HD600" -> floatArrayOf(4f, 3f, 1f, 0f, 0f, -0.5f, -1f, 0f, 1f, 1.5f)
            else -> FloatArray(10) { 0f }
        }
        dsp.applyAll()
    }

    val runShader = shaderEnabled && !showPlayer && !driveMode && Build.VERSION.SDK_INT >= 33

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(Color(0xFF05060B))
            .then(
                if (runShader) {
                    val inf = rememberInfiniteTransition(label = "bg")
                    val time by inf.animateFloat(0f, 100f, infiniteRepeatable(tween(40000, easing = LinearEasing), RepeatMode.Restart), label = "time")
                    Modifier.drawWithCache {
                        val shader = RuntimeShader(LIQUID_SHADER)
                        onDrawBehind {
                            shader.setFloatUniform("uRes", size.width, size.height)
                            shader.setFloatUniform("uTime", time)
                            shader.setFloatUniform("uC1", theme.c1.red, theme.c1.green, theme.c1.blue)
                            shader.setFloatUniform("uC2", theme.c2.red, theme.c2.green, theme.c2.blue)
                            shader.setFloatUniform("uC3", theme.c3.red, theme.c3.green, theme.c3.blue)
                            drawRect(ShaderBrush(shader))
                        }
                    }
                } else {
                    Modifier.background(Brush.verticalGradient(listOf(theme.c2.copy(0.28f), Color(0xFF05060B))))
                }
            )
    ) {
        Column(modifier = Modifier.fillMaxSize().statusBarsPadding()) {
            Row(
                modifier = Modifier.fillMaxWidth().padding(horizontal = 20.dp, vertical = 10.dp),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column {
                    Text(listOf("Escuchar ahora", "Biblioteca", "Laboratorio Audio", "Estilos Collab", "Aura IA")[activeTab], color = Color.White, fontSize = 21.sp, fontWeight = FontWeight.ExtraBold)
                    Text("AURA Nativo • $outputDev", color = theme.c1, fontSize = 11.sp, fontWeight = FontWeight.SemiBold)
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                    IconButton(onClick = { driveMode = true }, modifier = Modifier.size(34.dp).clip(CircleShape).background(Color.White.copy(0.1f))) {
                        Icon(Icons.Rounded.DirectionsCar, null, tint = Color.White, modifier = Modifier.size(18.dp))
                    }
                    GlassPillBadge(if (bypassOn) "BYPASS" else "32-BIT DSP", theme.c1)
                }
            }

            Box(modifier = Modifier.weight(1f).padding(horizontal = 16.dp)) {
                when (activeTab) {
                    0 -> HomeTab(
                        query = searchQuery, onQueryChange = { searchQuery = it },
                        onSearch = {
                            scope.launch {
                                loadingSearch = true
                                val res = YouTubeMusicRepo.searchSongs(searchQuery)
                                queue.clear(); queue.addAll(res); currentIdx = -1
                                loadingSearch = false
                            }
                        },
                        loading = loadingSearch, tracks = queue, current = currentTrack, accent = theme.c1, onSelectIdx = ::playAtIndex
                    )
                    1 -> LibraryTab(
                        localTracks = localTracks, outputDev = outputDev, accent = theme.c1,
                        onScan = {
                            val p = if (Build.VERSION.SDK_INT >= 33) Manifest.permission.READ_MEDIA_AUDIO else Manifest.permission.READ_EXTERNAL_STORAGE
                            permLauncher.launch(p)
                        },
                        onSelect = { tr -> queue.add(0, tr); playAtIndex(0) }
                    )
                    2 -> SoundLabTab(
                        eqLabels = eqLabels, eqSliders = eqSliders,
                        onEqChange = { idx, v -> eqSliders[idx] = v; dsp.eqGains[idx] = v; dsp.applyAll() },
                        autoEqName = autoEqName, onAutoEq = ::applyAutoEq,
                        bassPct = bassPct, onBass = { bassPct = it; dsp.bassStrength = (it * 1000).toInt(); dsp.applyAll() },
                        spatialPct = spatialPct, onSpatial = { spatialPct = it; dsp.spatialStrength = (it * 1000).toInt(); dsp.applyAll() },
                        dolbyRoom = dolbyRoom, onDolby = { dolbyRoom = it; dsp.roomPreset = if (it) PresetReverb.PRESET_LARGEHALL else PresetReverb.PRESET_NONE; dsp.applyAll() },
                        speedVal = speedVal, onSpeed = { s -> speedVal = s; controller?.setPlaybackParameters(PlaybackParameters(s, if (s == 1f) 1f else s)) },
                        rainPct = rainPct, onRain = { rainPct = it; dsp.rainPlayer.setLevel(it) },
                        bypassOn = bypassOn, onBypass = { bypassOn = !bypassOn; dsp.bypass = bypassOn; dsp.applyAll() },
                        accent = theme.c1
                    )
                    3 -> CollabTab(theme, { theme = it }, shaderEnabled, { shaderEnabled = it })
                    4 -> AiStudioTab(
                        apiKey = geminiKey, onKeyChange = { geminiKey = it },
                        input = aiInput, onInputChange = { aiInput = it },
                        messages = chatMessages, accent = theme.c1,
                        onSend = { prompt ->
                            if (prompt.isNotBlank()) {
                                chatMessages.add("Tú" to prompt); aiInput = ""
                                val low = prompt.lowercase()
                                if (low.contains("sony")) applyAutoEq("Sony XM5")
                                if (low.contains("pixel")) applyAutoEq("Pixel Buds")
                                if (low.contains("cyber")) theme = collabThemes[1]
                                if (low.contains("dolby") || low.contains("espacial")) { dolbyRoom = true; dsp.roomPreset = PresetReverb.PRESET_LARGEHALL; dsp.applyAll() }
                                scope.launch { chatMessages.add("Aura IA" to GeminiClient.ask(geminiKey, prompt)) }
                            }
                        }
                    )
                }
            }
        }

        Column(
            modifier = Modifier.align(Alignment.BottomCenter).fillMaxWidth().navigationBarsPadding().padding(horizontal = 14.dp, vertical = 10.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            currentTrack?.let { tr ->
                GlassCard(modifier = Modifier.fillMaxWidth().clickable { showPlayer = true }, corner = 22.dp, accent = theme.c1) {
                    Column {
                        Row(modifier = Modifier.padding(10.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                            AsyncImage(model = tr.artworkUrl.ifBlank { null }, contentDescription = null, modifier = Modifier.size(44.dp).clip(RoundedCornerShape(12.dp)).background(theme.c2.copy(0.4f)), contentScale = ContentScale.Crop)
                            Column(modifier = Modifier.weight(1f)) {
                                Text(tr.title, color = Color.White, fontWeight = FontWeight.Bold, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                Text(tr.artist, color = Color.White.copy(0.65f), fontSize = 11.sp, maxLines = 1)
                            }
                            IconButton(onClick = { if (isPlaying) controller?.pause() else controller?.play() }) {
                                Icon(if (isPlaying) Icons.Rounded.Pause else Icons.Rounded.PlayArrow, null, tint = Color.White)
                            }
                            IconButton(onClick = ::playNext) { Icon(Icons.Rounded.SkipNext, null, tint = Color.White) }
                        }
                        LinearProgressIndicator(progress = { (positionMs.toFloat() / durationMs.toFloat()).coerceIn(0f, 1f) }, modifier = Modifier.fillMaxWidth().height(2.dp), color = theme.c1, trackColor = Color.White.copy(0.12f))
                    }
                }
            }

            GlassCard(modifier = Modifier.fillMaxWidth(), corner = 99.dp, accent = theme.c1) {
                Row(modifier = Modifier.fillMaxWidth().padding(6.dp), horizontalArrangement = Arrangement.SpaceEvenly) {
                    val items = listOf(Icons.Rounded.Home to "Inicio", Icons.Rounded.LibraryMusic to "Librería", Icons.Rounded.GraphicEq to "Audio", Icons.Rounded.Palette to "Estilos", Icons.Rounded.AutoAwesome to "Aura IA")
                    items.forEachIndexed { idx, (icon, label) ->
                        val selected = activeTab == idx
                        val scale by animateFloatAsState(if (selected) 1.08f else 1f, label = "nav")
                        Column(
                            horizontalAlignment = Alignment.CenterHorizontally,
                            modifier = Modifier.scale(scale).clip(RoundedCornerShape(99.dp)).background(if (selected) Color.White.copy(0.16f) else Color.Transparent)
                                .clickable { activeTab = idx }.padding(horizontal = 12.dp, vertical = 6.dp)
                        ) {
                            Icon(icon, null, tint = if (selected) theme.c1 else Color.White.copy(0.6f), modifier = Modifier.size(20.dp))
                            Text(label, color = if (selected) Color.White else Color.White.copy(0.6f), fontSize = 9.5.sp, fontWeight = FontWeight.SemiBold)
                        }
                    }
                }
            }
        }

        AnimatedVisibility(visible = showPlayer && currentTrack != null, enter = slideInVertically { it }, exit = slideOutVertically { it }) {
            currentTrack?.let { tr ->
                NowPlayingOverlay(
                    track = tr, queue = queue, curIdx = currentIdx, theme = theme, isPlaying = isPlaying,
                    posMs = positionMs, durMs = durationMs, style = playerStyle, fineVol = fineVolume,
                    sleepMins = sleepMinutes, lyrics = lyrics,
                    onStyleChange = { playerStyle = it },
                    onTogglePlay = { if (isPlaying) controller?.pause() else controller?.play() },
                    onNext = ::playNext, onPrev = ::playPrev, onSeek = { controller?.seekTo(it) },
                    onVolume = { v -> fineVolume = v; controller?.volume = v },
                    onCycleSleep = { sleepMinutes = when (sleepMinutes) { 0 -> 15; 15 -> 30; 30 -> 60; else -> 0 } },
                    onSelectQueueIdx = ::playAtIndex,
                    onMoveQueue = { from, to ->
                        if (to in queue.indices) {
                            val item = queue.removeAt(from); queue.add(to, item)
                            if (currentIdx == from) currentIdx = to else if (currentIdx == to) currentIdx = from
                        }
                    },
                    onClose = { showPlayer = false }
                )
            }
        }

        if (driveMode) {
            DrivingModeOverlay(
                track = currentTrack, isPlaying = isPlaying, accent = theme.c1,
                onTogglePlay = { if (isPlaying) controller?.pause() else controller?.play() },
                onNext = ::playNext, onPrev = ::playPrev, onClose = { driveMode = false }
            )
        }
    }
}

@Composable
fun GlassCard(modifier: Modifier = Modifier, corner: androidx.compose.ui.unit.Dp = 22.dp, accent: Color = Color(0xFF38E8FF), content: @Composable BoxScope.() -> Unit) {
    Box(
        modifier = modifier.clip(RoundedCornerShape(corner))
            .background(Brush.linearGradient(listOf(Color.White.copy(0.14f), Color.White.copy(0.05f))))
            .border(1.dp, Brush.linearGradient(listOf(Color.White.copy(0.35f), accent.copy(0.18f))), RoundedCornerShape(corner)),
        content = content
    )
}

@Composable
fun GlassPillBadge(text: String, accent: Color) {
    Box(modifier = Modifier.clip(RoundedCornerShape(99.dp)).background(accent.copy(0.18f)).border(1.dp, accent.copy(0.55f), RoundedCornerShape(99.dp)).padding(horizontal = 10.dp, vertical = 5.dp)) {
        Text(text, color = accent, fontSize = 10.sp, fontWeight = FontWeight.ExtraBold)
    }
}

@Composable
fun HomeTab(query: String, onQueryChange: (String) -> Unit, onSearch: () -> Unit, loading: Boolean, tracks: List<AuraTrack>, current: AuraTrack?, accent: Color, onSelectIdx: (Int) -> Unit) {
    LazyColumn(contentPadding = PaddingValues(bottom = 180.dp), verticalArrangement = Arrangement.spacedBy(9.dp)) {
        item(key = "search") {
            GlassCard(corner = 18.dp, accent = accent) {
                Row(modifier = Modifier.padding(horizontal = 12.dp, vertical = 2.dp), verticalAlignment = Alignment.CenterVertically) {
                    TextField(
                        value = query, onValueChange = onQueryChange, singleLine = true,
                        placeholder = { Text("Buscar en YouTube Music...", color = Color.White.copy(0.5f), fontSize = 13.sp) },
                        colors = TextFieldDefaults.colors(focusedContainerColor = Color.Transparent, unfocusedContainerColor = Color.Transparent, focusedTextColor = Color.White, unfocusedTextColor = Color.White, focusedIndicatorColor = Color.Transparent, unfocusedIndicatorColor = Color.Transparent),
                        modifier = Modifier.weight(1f)
                    )
                    IconButton(onClick = onSearch) { Icon(Icons.Rounded.Search, null, tint = accent) }
                }
            }
        }
        item(key = "moods") {
            val moods = listOf("Night Drive", "Lo-Fi Chill", "Synthwave", "Focus Hi-Res", "Rock Español")
            LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                items(moods) { m ->
                    Box(modifier = Modifier.clip(RoundedCornerShape(99.dp)).background(Color.White.copy(0.08f)).border(1.dp, Color.White.copy(0.18f), RoundedCornerShape(99.dp)).clickable { onQueryChange(m); onSearch() }.padding(horizontal = 14.dp, vertical = 8.dp)) {
                        Text(m, color = Color.White, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
                    }
                }
            }
        }
        if (tracks.size >= 2) {
            item(key = "radios") {
                Text("Estaciones de Radio", color = Color.White, fontWeight = FontWeight.Bold, fontSize = 15.sp, modifier = Modifier.padding(top = 4.dp))
                Spacer(Modifier.height(6.dp))
                LazyRow(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    items(listOf(0 to "Radio Principal", 1 to "Mix Descubrimiento")) { (idx, name) ->
                        val t = tracks[idx]; val back = tracks[(idx + 1) % tracks.size]
                        GlassCard(modifier = Modifier.width(152.dp).clickable { onSelectIdx(idx) }, corner = 20.dp, accent = accent) {
                            Column(Modifier.padding(10.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                                Box(Modifier.height(96.dp).fillMaxWidth(), contentAlignment = Alignment.Center) {
                                    AsyncImage(model = back.artworkUrl, contentDescription = null, modifier = Modifier.size(76.dp).graphicsLayer { rotationZ = -10f; translationX = -26f }.clip(RoundedCornerShape(12.dp)), contentScale = ContentScale.Crop)
                                    AsyncImage(model = t.artworkUrl, contentDescription = null, modifier = Modifier.size(86.dp).clip(RoundedCornerShape(14.dp)).border(1.dp, Color.White.copy(0.3f), RoundedCornerShape(14.dp)), contentScale = ContentScale.Crop)
                                }
                                Text(name, color = Color.White, fontSize = 13.sp, fontWeight = FontWeight.Bold, maxLines = 1)
                                Text(t.artist, color = Color.White.copy(0.6f), fontSize = 10.5.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            }
                        }
                    }
                }
            }
        }
        if (loading) item(key = "loading") { LinearProgressIndicator(modifier = Modifier.fillMaxWidth(), color = accent) }
        itemsIndexed(tracks, key = { idx, t -> "${t.id}_$idx" }) { idx, t ->
            TrackRowItem(t, t.id == current?.id, accent) { onSelectIdx(idx) }
        }
        item(key = "wrapped") {
            GlassCard(modifier = Modifier.fillMaxWidth(), accent = accent) {
                Column(Modifier.padding(14.dp)) {
                    GlassPillBadge("ARQUETIPO: MELÓMANO NOCTURNO • RANGO IV", accent)
                    Spacer(Modifier.height(6.dp))
                    Text("Tu Perfil Sonoro Nativo", color = Color.White, fontWeight = FontWeight.Bold, fontSize = 14.sp)
                    Text("Audio 32-Bit Float • Motor HRTF + LrcLib Sync", color = Color.White.copy(0.6f), fontSize = 11.sp)
                }
            }
        }
    }
}

@Composable
fun LibraryTab(localTracks: List<AuraTrack>, outputDev: String, accent: Color, onScan: () -> Unit, onSelect: (AuraTrack) -> Unit) {
    LazyColumn(contentPadding = PaddingValues(bottom = 180.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        item(key = "hw") {
            GlassCard(modifier = Modifier.fillMaxWidth(), accent = accent) {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text("Salida de Hardware Detectada", color = Color.White, fontWeight = FontWeight.Bold, fontSize = 15.sp)
                    Text("Dispositivo activo: $outputDev", color = accent, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                    Button(onClick = onScan, colors = ButtonDefaults.buttonColors(containerColor = accent, contentColor = Color.Black)) {
                        Text("Escanear FLAC / MP3 del teléfono", fontWeight = FontWeight.Bold)
                    }
                }
            }
        }
        items(localTracks, key = { it.id }) { t -> TrackRowItem(t, false, accent) { onSelect(t) } }
    }
}

@Composable
fun TrackRowItem(track: AuraTrack, selected: Boolean, accent: Color, onClick: () -> Unit) {
    GlassCard(modifier = Modifier.fillMaxWidth().clickable(onClick = onClick), corner = 18.dp, accent = if (selected) accent else Color.White.copy(0.2f)) {
        Row(modifier = Modifier.padding(10.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            AsyncImage(model = track.artworkUrl.ifBlank { null }, contentDescription = null, modifier = Modifier.size(48.dp).clip(RoundedCornerShape(12.dp)).background(accent.copy(0.2f)), contentScale = ContentScale.Crop)
            Column(modifier = Modifier.weight(1f)) {
                Text(track.title, color = Color.White, fontWeight = FontWeight.Bold, fontSize = 13.5.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(track.artist, color = Color.White.copy(0.6f), fontSize = 11.sp, maxLines = 1)
            }
            GlassPillBadge(track.qualityLabel.substringBefore(" "), accent)
        }
    }
}

@Composable
fun SoundLabTab(
    eqLabels: List<String>, eqSliders: List<Float>, onEqChange: (Int, Float) -> Unit,
    autoEqName: String, onAutoEq: (String) -> Unit,
    bassPct: Float, onBass: (Float) -> Unit,
    spatialPct: Float, onSpatial: (Float) -> Unit,
    dolbyRoom: Boolean, onDolby: (Boolean) -> Unit,
    speedVal: Float, onSpeed: (Float) -> Unit,
    rainPct: Float, onRain: (Float) -> Unit,
    bypassOn: Boolean, onBypass: () -> Unit,
    accent: Color
) {
    var orbPos by remember { mutableStateOf(Offset(0f, -0.6f)) }
    val deg = remember(orbPos) { (atan2(orbPos.x.toDouble(), -orbPos.y.toDouble()) * 180.0 / Math.PI).roundToInt() }

    LazyColumn(contentPadding = PaddingValues(bottom = 180.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        item {
            GlassCard(modifier = Modifier.fillMaxWidth(), accent = accent) {
                Column(modifier = Modifier.padding(16.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                    Text("Escenario Espacial 3D Interactivo", color = Color.White, fontWeight = FontWeight.Bold, fontSize = 15.sp)
                    Text("Posición: ${deg}° • Fuerza ${(spatialPct * 100).toInt()}%", color = accent, fontSize = 11.5.sp)
                    Spacer(Modifier.height(10.dp))
                    Box(
                        modifier = Modifier.size(164.dp).clip(CircleShape).background(accent.copy(0.08f)).border(1.dp, accent.copy(0.45f), CircleShape)
                            .pointerInput(Unit) {
                                detectDragGestures { change, _ ->
                                    change.consume()
                                    val c = size.width / 2f
                                    var nx = (change.position.x - c) / (c - 18f)
                                    var ny = (change.position.y - c) / (c - 18f)
                                    val d = hypot(nx, ny)
                                    if (d > 1f) { nx /= d; ny /= d }
                                    orbPos = Offset(nx, ny)
                                    onSpatial(d.coerceIn(0.15f, 1f))
                                }
                            }
                    ) {
                        Canvas(Modifier.fillMaxSize()) {
                            drawCircle(Color.White.copy(0.16f), radius = size.minDimension * 0.3f, style = Stroke(2f))
                            drawCircle(Color.White.copy(0.35f), radius = 16.dp.toPx())
                            val cx = size.width / 2f + orbPos.x * (size.width / 2f - 22.dp.toPx())
                            val cy = size.height / 2f + orbPos.y * (size.height / 2f - 22.dp.toPx())
                            drawCircle(accent, radius = 12.dp.toPx(), center = Offset(cx, cy))
                        }
                    }
                }
            }
        }
        item {
            GlassCard(modifier = Modifier.fillMaxWidth(), accent = accent) {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                        Column {
                            Text("Ecualizador 10 Bandas + AutoEq", color = Color.White, fontWeight = FontWeight.Bold, fontSize = 15.sp)
                            Text("Curva en vivo • Limitador Activo", color = Color.White.copy(0.6f), fontSize = 11.sp)
                        }
                        Button(onClick = onBypass, colors = ButtonDefaults.buttonColors(containerColor = if (bypassOn) Color(0xFFFF5252) else accent, contentColor = Color.Black)) {
                            Text(if (bypassOn) "BYPASS" else "A/B: ON", fontWeight = FontWeight.ExtraBold, fontSize = 11.sp)
                        }
                    }
                    Canvas(modifier = Modifier.fillMaxWidth().height(54.dp).clip(RoundedCornerShape(12.dp)).background(Color.Black.copy(0.28f))) {
                        val path = Path()
                        eqSliders.forEachIndexed { i, v ->
                            val x = (i / 9f) * size.width
                            val y = size.height / 2f - (v / 10f) * (size.height * 0.42f)
                            if (i == 0) path.moveTo(x, y) else path.lineTo(x, y)
                        }
                        drawPath(path, color = accent, style = Stroke(width = 5f))
                    }
                    LazyRow(horizontalArrangement = Arrangement.spacedBy(7.dp)) {
                        items(listOf("Plano", "Pixel Buds", "Sony XM5", "AirPods Pro", "KZ ZS10", "HD600")) { p ->
                            Box(modifier = Modifier.clip(RoundedCornerShape(99.dp)).background(if (autoEqName == p) accent else Color.White.copy(0.08f)).clickable { onAutoEq(p) }.padding(horizontal = 12.dp, vertical = 6.dp)) {
                                Text(p, color = if (autoEqName == p) Color.Black else Color.White, fontSize = 11.sp, fontWeight = FontWeight.Bold)
                            }
                        }
                    }
                    eqLabels.forEachIndexed { idx, lbl ->
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text("${lbl}Hz", color = Color.White.copy(0.75f), fontSize = 11.sp, modifier = Modifier.width(46.dp))
                            Slider(value = eqSliders[idx], onValueChange = { onEqChange(idx, it) }, valueRange = -10f..10f, colors = SliderDefaults.colors(thumbColor = Color.White, activeTrackColor = accent), modifier = Modifier.weight(1f).height(26.dp))
                            Text("${eqSliders[idx].toInt()}dB", color = accent, fontSize = 10.sp, modifier = Modifier.width(34.dp))
                        }
                    }
                }
            }
        }
        item {
            GlassCard(modifier = Modifier.fillMaxWidth(), accent = accent) {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text("Efectos FX • Mochy & Voxtrona", color = Color.White, fontWeight = FontWeight.Bold, fontSize = 15.sp)
                    Text("Sub-Graves (BassBoost): ${(bassPct * 100).toInt()}%", color = Color.White.copy(0.8f), fontSize = 12.sp)
                    Slider(value = bassPct, onValueChange = onBass, colors = SliderDefaults.colors(thumbColor = Color.White, activeTrackColor = accent))
                    Text("Velocidad / Slowed: ${String.format(Locale.US, "%.2fx", speedVal)}", color = Color.White.copy(0.8f), fontSize = 12.sp)
                    Slider(value = speedVal, onValueChange = onSpeed, valueRange = 0.75f..1.30f, colors = SliderDefaults.colors(thumbColor = Color.White, activeTrackColor = accent))
                    Text("Lluvia Ambiental de Fondo: ${(rainPct * 100).toInt()}%", color = Color.White.copy(0.8f), fontSize = 12.sp)
                    Slider(value = rainPct, onValueChange = onRain, colors = SliderDefaults.colors(thumbColor = Color.White, activeTrackColor = accent))
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                        Text("Dolby Resonance (Sala 7.1.2)", color = Color.White, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                        Switch(checked = dolbyRoom, onCheckedChange = onDolby)
                    }
                }
            }
        }
    }
}

@Composable
fun CollabTab(current: CollabTheme, onSelectTheme: (CollabTheme) -> Unit, shaderEnabled: Boolean, onToggleShader: (Boolean) -> Unit) {
    LazyColumn(contentPadding = PaddingValues(bottom = 180.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        item {
            GlassCard(modifier = Modifier.fillMaxWidth(), accent = current.c1) {
                Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text("Estudio Collab • Packs Liquid Glass", color = Color.White, fontWeight = FontWeight.Bold, fontSize = 15.sp)
                    collabThemes.chunked(2).forEach { pair ->
                        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                            pair.forEach { t ->
                                GlassCard(modifier = Modifier.weight(1f).clickable { onSelectTheme(t) }, corner = 16.dp, accent = if (t.id == current.id) t.c1 else Color.White.copy(0.2f)) {
                                    Column(Modifier.padding(12.dp)) {
                                        Box(Modifier.size(26.dp).clip(CircleShape).background(Brush.linearGradient(listOf(t.c1, t.c2))))
                                        Spacer(Modifier.height(6.dp))
                                        Text(t.name, color = Color.White, fontWeight = FontWeight.Bold, fontSize = 12.5.sp)
                                    }
                                }
                            }
                        }
                    }
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                        Text("Shader Líquido AGSL (GPU)", color = Color.White, fontSize = 13.sp)
                        Switch(checked = shaderEnabled, onCheckedChange = onToggleShader)
                    }
                }
            }
        }
    }
}

@Composable
fun AiStudioTab(apiKey: String, onKeyChange: (String) -> Unit, input: String, onInputChange: (String) -> Unit, messages: List<Pair<String, String>>, accent: Color, onSend: (String) -> Unit) {
    Column(modifier = Modifier.fillMaxSize().padding(bottom = 180.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        GlassCard(modifier = Modifier.fillMaxWidth(), accent = accent) {
            TextField(
                value = apiKey, onValueChange = onKeyChange, singleLine = true,
                placeholder = { Text("Opcional: API Key de Gemini (AI Studio)", color = Color.White.copy(0.5f), fontSize = 12.sp) },
                colors = TextFieldDefaults.colors(focusedContainerColor = Color.Transparent, unfocusedContainerColor = Color.Transparent, focusedTextColor = Color.White, unfocusedTextColor = Color.White, focusedIndicatorColor = Color.Transparent, unfocusedIndicatorColor = Color.Transparent),
                modifier = Modifier.fillMaxWidth()
            )
        }
        LazyColumn(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            items(messages) { (who, msg) ->
                val isUser = who == "Tú"
                Box(modifier = Modifier.fillMaxWidth(), contentAlignment = if (isUser) Alignment.CenterEnd else Alignment.CenterStart) {
                    GlassCard(corner = 16.dp, accent = if (isUser) accent else Color.White.copy(0.25f)) {
                        Text(msg, color = Color.White, fontSize = 12.5.sp, modifier = Modifier.padding(12.dp))
                    }
                }
            }
        }
        GlassCard(corner = 18.dp, accent = accent) {
            Row(modifier = Modifier.padding(horizontal = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                TextField(
                    value = input, onValueChange = onInputChange, singleLine = true,
                    placeholder = { Text("Pide AutoEq Sony, tema Cyber, etc...", color = Color.White.copy(0.5f), fontSize = 12.sp) },
                    colors = TextFieldDefaults.colors(focusedContainerColor = Color.Transparent, unfocusedContainerColor = Color.Transparent, focusedTextColor = Color.White, unfocusedTextColor = Color.White, focusedIndicatorColor = Color.Transparent, unfocusedIndicatorColor = Color.Transparent),
                    modifier = Modifier.weight(1f)
                )
                IconButton(onClick = { onSend(input) }) { Icon(Icons.Rounded.Send, null, tint = accent) }
            }
        }
    }
}

@Composable
fun NowPlayingOverlay(
    track: AuraTrack, queue: List<AuraTrack>, curIdx: Int, theme: CollabTheme,
    isPlaying: Boolean, posMs: Long, durMs: Long, style: Int, fineVol: Float,
    sleepMins: Int, lyrics: List<LyricLine>,
    onStyleChange: (Int) -> Unit, onTogglePlay: () -> Unit, onNext: () -> Unit, onPrev: () -> Unit,
    onSeek: (Long) -> Unit, onVolume: (Float) -> Unit, onCycleSleep: () -> Unit,
    onSelectQueueIdx: (Int) -> Unit, onMoveQueue: (Int, Int) -> Unit, onClose: () -> Unit
) {
    val inf = rememberInfiniteTransition(label = "vinyl")
    val rot by inf.animateFloat(0f, 360f, infiniteRepeatable(tween(9000, easing = LinearEasing)), label = "rot")
    var dragX by remember { mutableFloatStateOf(0f) }

    Box(modifier = Modifier.fillMaxSize().background(Color(0xFF060810))) {
        if (track.artworkUrl.isNotBlank()) {
            AsyncImage(
                model = track.artworkUrl, contentDescription = null, contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize().alpha(0.35f).then(if (Build.VERSION.SDK_INT >= 31) Modifier.blur(55.dp) else Modifier)
            )
        }
        Box(modifier = Modifier.fillMaxSize().background(Brush.verticalGradient(listOf(theme.c2.copy(0.35f), Color(0xCC060810)))))

        Column(modifier = Modifier.fillMaxSize().systemBarsPadding().padding(18.dp), verticalArrangement = Arrangement.SpaceBetween) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                IconButton(onClick = onClose) { Icon(Icons.Rounded.KeyboardArrowDown, null, tint = Color.White, modifier = Modifier.size(30.dp)) }
                GlassPillBadge(track.qualityLabel, theme.c1)
                Box(modifier = Modifier.clip(RoundedCornerShape(99.dp)).background(Color.White.copy(0.12f)).clickable(onClick = onCycleSleep).padding(horizontal = 10.dp, vertical = 6.dp)) {
                    Text(if (sleepMins == 0) "Sueño: Off" else "${sleepMins}m", color = Color.White, fontSize = 11.sp, fontWeight = FontWeight.Bold)
                }
            }

            LazyRow(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp, Alignment.CenterHorizontally)) {
                itemsIndexed(listOf("Fluido", "Vinilo", "Póster", "Letras", "Noche", "Cola")) { i, lbl ->
                    Box(modifier = Modifier.clip(RoundedCornerShape(99.dp)).background(if (style == i) theme.c1 else Color.White.copy(0.1f)).clickable { onStyleChange(i) }.padding(horizontal = 12.dp, vertical = 6.dp)) {
                        Text(lbl, color = if (style == i) Color.Black else Color.White, fontSize = 11.sp, fontWeight = FontWeight.Bold)
                    }
                }
            }

            Box(
                modifier = Modifier.fillMaxWidth().height(255.dp).pointerInput(Unit) {
                    detectHorizontalDragGestures(onHorizontalDrag = { _, d -> dragX += d }, onDragEnd = { if (dragX < -120) onNext() else if (dragX > 120) onPrev(); dragX = 0f })
                },
                contentAlignment = Alignment.Center
            ) {
                when (style) {
                    3 -> {
                        if (lyrics.isEmpty()) {
                            Text("Buscando letras sincronizadas...", color = Color.White.copy(0.6f), fontSize = 14.sp)
                        } else {
                            val activeIdx = lyrics.indexOfLast { it.timeMs <= posMs }.coerceAtLeast(0)
                            val lyrState = rememberLazyListState()
                            LaunchedEffect(activeIdx) { lyrState.animateScrollToItem((activeIdx - 1).coerceAtLeast(0)) }
                            LazyColumn(state = lyrState, modifier = Modifier.fillMaxSize(), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(12.dp)) {
                                itemsIndexed(lyrics) { li, line ->
                                    val isAct = li == activeIdx
                                    Text(
                                        text = line.text, color = if (isAct) theme.c1 else Color.White.copy(0.45f),
                                        fontSize = if (isAct) 19.sp else 14.sp, fontWeight = if (isAct) FontWeight.ExtraBold else FontWeight.Medium,
                                        textAlign = TextAlign.Center, modifier = Modifier.clickable { onSeek(line.timeMs) }.padding(horizontal = 12.dp)
                                    )
                                }
                            }
                        }
                    }
                    4 -> {
                        var clock by remember { mutableStateOf("") }
                        LaunchedEffect(Unit) {
                            while (true) {
                                clock = SimpleDateFormat("HH:mm", Locale.getDefault()).format(Date())
                                delay(15_000)
                            }
                        }
                        Column(horizontalAlignment = Alignment.CenterHorizontally) {
                            Text(clock, color = theme.c1, fontSize = 62.sp, fontWeight = FontWeight.ExtraBold)
                            Text("Modo Mesita de Noche", color = Color.White.copy(0.6f), fontSize = 13.sp)
                        }
                    }
                    5 -> {
                        LazyColumn(modifier = Modifier.fillMaxSize(), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                            itemsIndexed(queue) { qi, item ->
                                Row(
                                    modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(if (qi == curIdx) theme.c1.copy(0.2f) else Color.White.copy(0.06f)).clickable { onSelectQueueIdx(qi) }.padding(8.dp),
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    Text(item.title, color = Color.White, fontSize = 12.5.sp, fontWeight = FontWeight.Bold, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
                                    IconButton(onClick = { onMoveQueue(qi, qi - 1) }, modifier = Modifier.size(28.dp)) { Icon(Icons.Rounded.KeyboardArrowUp, null, tint = Color.White) }
                                    IconButton(onClick = { onMoveQueue(qi, qi + 1) }, modifier = Modifier.size(28.dp)) { Icon(Icons.Rounded.KeyboardArrowDown, null, tint = Color.White) }
                                }
                            }
                        }
                    }
                    else -> {
                        val shape = if (style == 1) CircleShape else RoundedCornerShape(if (style == 2) 16.dp else 26.dp)
                        AsyncImage(
                            model = track.artworkUrl.ifBlank { null }, contentDescription = null, contentScale = ContentScale.Crop,
                            modifier = Modifier.size(if (style == 2) 300.dp else 230.dp, 230.dp)
                                .graphicsLayer { if (style == 1 && isPlaying) rotationZ = rot }
                                .clip(shape).background(theme.c1.copy(0.25f)).border(2.dp, Color.White.copy(0.25f), shape)
                        )
                    }
                }
            }

            Column {
                Text(track.title, color = Color.White, fontSize = 20.sp, fontWeight = FontWeight.ExtraBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(track.artist, color = Color.White.copy(0.68f), fontSize = 13.5.sp, maxLines = 1)
                Slider(value = (posMs.toFloat() / durMs.toFloat()).coerceIn(0f, 1f), onValueChange = { onSeek((it * durMs).toLong()) }, colors = SliderDefaults.colors(thumbColor = Color.White, activeTrackColor = theme.c1))
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceEvenly, verticalAlignment = Alignment.CenterVertically) {
                    IconButton(onClick = onPrev) { Icon(Icons.Rounded.SkipPrevious, null, tint = Color.White, modifier = Modifier.size(34.dp)) }
                    IconButton(onClick = onTogglePlay, modifier = Modifier.size(64.dp).clip(CircleShape).background(Color.White)) {
                        Icon(if (isPlaying) Icons.Rounded.Pause else Icons.Rounded.PlayArrow, null, tint = Color.Black, modifier = Modifier.size(34.dp))
                    }
                    IconButton(onClick = onNext) { Icon(Icons.Rounded.SkipNext, null, tint = Color.White, modifier = Modifier.size(34.dp)) }
                }
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Rounded.VolumeDown, null, tint = Color.White.copy(0.6f), modifier = Modifier.size(18.dp))
                    Slider(value = fineVol, onValueChange = onVolume, modifier = Modifier.weight(1f), colors = SliderDefaults.colors(thumbColor = Color.White, activeTrackColor = theme.c1))
                    Icon(Icons.Rounded.VolumeUp, null, tint = Color.White.copy(0.6f), modifier = Modifier.size(18.dp))
                }
            }
        }
    }
}

@Composable
fun DrivingModeOverlay(track: AuraTrack?, isPlaying: Boolean, accent: Color, onTogglePlay: () -> Unit, onNext: () -> Unit, onPrev: () -> Unit, onClose: () -> Unit) {
    Column(modifier = Modifier.fillMaxSize().background(Color(0xFF030408)).systemBarsPadding().padding(22.dp), verticalArrangement = Arrangement.SpaceBetween) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
            Text("MODO CONDUCCIÓN", color = accent, fontWeight = FontWeight.ExtraBold, fontSize = 13.sp)
            Button(onClick = onClose, colors = ButtonDefaults.buttonColors(containerColor = Color.White.copy(0.14f))) { Text("Salir", color = Color.White) }
        }
        Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.fillMaxWidth()) {
            Text(track?.title ?: "Sin canción", color = Color.White, fontSize = 26.sp, fontWeight = FontWeight.ExtraBold, textAlign = TextAlign.Center, maxLines = 2)
            Text(track?.artist ?: "", color = Color.White.copy(0.65f), fontSize = 15.sp, maxLines = 1)
        }
        Column(verticalArrangement = Arrangement.spacedBy(14.dp), modifier = Modifier.fillMaxWidth().height(300.dp)) {
            Button(onClick = onTogglePlay, modifier = Modifier.fillMaxWidth().weight(1f), shape = RoundedCornerShape(26.dp), colors = ButtonDefaults.buttonColors(containerColor = accent, contentColor = Color.Black)) {
                Text(if (isPlaying) "PAUSAR" else "REPRODUCIR", fontSize = 22.sp, fontWeight = FontWeight.ExtraBold)
            }
            Row(horizontalArrangement = Arrangement.spacedBy(14.dp), modifier = Modifier.fillMaxWidth().weight(1f)) {
                Button(onClick = onPrev, modifier = Modifier.fillMaxHeight().weight(1f), shape = RoundedCornerShape(26.dp), colors = ButtonDefaults.buttonColors(containerColor = Color.White.copy(0.12f))) {
                    Text("ANTERIOR", color = Color.White, fontSize = 17.sp, fontWeight = FontWeight.Bold)
                }
                Button(onClick = onNext, modifier = Modifier.fillMaxHeight().weight(1f), shape = RoundedCornerShape(26.dp), colors = ButtonDefaults.buttonColors(containerColor = Color.White.copy(0.12f))) {
                    Text("SIGUIENTE", color = Color.White, fontSize = 17.sp, fontWeight = FontWeight.Bold)
                }
            }
        }
    }
}
''',
}

for path, content in files.items():
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content.lstrip("\n"))

print("Proyecto Android AURA creado correctamente.")
