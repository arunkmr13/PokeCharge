package dev.arun.chargecatch.sounds

import android.app.NotificationManager
import android.content.Context
import android.media.AudioAttributes
import android.media.AudioManager
import android.media.MediaPlayer
import androidx.annotation.RawRes
import kotlinx.coroutines.delay
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlin.coroutines.resume

/** Plays the three PokéCharge sound effects, staying silent whenever the user wouldn't want noise. */
object Sfx {

    /** Null when sound is allowed, otherwise the reason it is muted. */
    fun mutedReason(ctx: Context): String? {
        if (!Prefs.sounds(ctx)) return "Sounds are off"
        val nm = ctx.getSystemService(NotificationManager::class.java)
        if (nm.currentInterruptionFilter != NotificationManager.INTERRUPTION_FILTER_ALL)
            return "Do Not Disturb / Bedtime is on"
        val am = ctx.getSystemService(AudioManager::class.java)
        if (am.ringerMode != AudioManager.RINGER_MODE_NORMAL) return "Watch is on vibrate or mute"
        return null
    }

    /** Watch placed on the charger: ball thrown, then three wobbles. */
    suspend fun playCatch(ctx: Context, force: Boolean = false) {
        if (!force && mutedReason(ctx) != null) return
        play(ctx, R.raw.sfx_catch)
        delay(350)
        repeat(3) {
            play(ctx, R.raw.sfx_wobble)
            delay(450)
        }
    }

    /** Battery reached 100%: the Pokémon is in. */
    suspend fun playCaught(ctx: Context, force: Boolean = false) {
        if (!force && mutedReason(ctx) != null) return
        play(ctx, R.raw.sfx_caught)
    }

    private suspend fun play(ctx: Context, @RawRes res: Int) = suspendCancellableCoroutine { cont ->
        val attrs = AudioAttributes.Builder()
            .setUsage(AudioAttributes.USAGE_ASSISTANCE_SONIFICATION)
            .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
            .build()
        val mp = MediaPlayer.create(ctx, res, attrs, AudioManager.AUDIO_SESSION_ID_GENERATE)
        if (mp == null) {
            cont.resume(Unit); return@suspendCancellableCoroutine
        }
        mp.setOnCompletionListener {
            it.release()
            if (cont.isActive) cont.resume(Unit)
        }
        mp.setOnErrorListener { p, _, _ ->
            p.release()
            if (cont.isActive) cont.resume(Unit)
            true
        }
        cont.invokeOnCancellation { runCatching { mp.release() } }
        mp.start()
    }
}
