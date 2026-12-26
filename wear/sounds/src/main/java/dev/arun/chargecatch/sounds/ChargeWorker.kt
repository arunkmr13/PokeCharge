package dev.arun.chargecatch.sounds

import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.BatteryManager
import androidx.core.content.ContextCompat
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext

/**
 * Wakes up when the watch goes on the charger (WorkManager "charging" constraint), with no
 * polling while unplugged.
 *
 * Full-time charging screen (overlay permission granted, enabled in the app):
 *   adds the overlay, then hands the session to ChargeService, which plays the sounds,
 *   keeps the screen updated and queues the next session when the watch is unplugged.
 *
 * Another watch face is active (personal build, see ActiveFace):
 *   shows and plays nothing, and checks every 30 s in case the face changes.
 *
 * Otherwise (sounds only):
 *   plays the catch sound once per session, checks the battery every 30 s for up to ~9 min,
 *   then hands over to a fresh copy of itself while still charging.
 */
class ChargeWorker(ctx: Context, params: WorkerParameters) : CoroutineWorker(ctx, params) {

    override suspend fun doWork(): Result {
        val ctx = applicationContext
        val state = Session(ctx)
        val now = System.currentTimeMillis()

        if (ActiveFace.isAnother(ctx)) {
            // Not a PokéCharge session: when its face takes over, it starts fresh, with its sounds.
            state.end()
            return standBy(ctx, now + RUN_MS)
        }

        // A gap means the watch was unplugged and plugged in again while this copy was waiting.
        val newSession = !state.active || now - state.lastSeen > GAP_MS
        if (newSession) state.start(now)

        if (Prefs.screen(ctx) && startScreen(ctx, playCatch = newSession)) return Result.success()

        if (newSession) Sfx.playCatch(ctx)
        val deadline = now + RUN_MS
        while (System.currentTimeMillis() < deadline) {
            val b = battery(ctx) ?: break
            state.lastSeen = System.currentTimeMillis()
            if (!b.charging) {
                state.end()
                schedule(ctx, ExistingWorkPolicy.APPEND_OR_REPLACE)
                return Result.success()
            }
            if (b.full && !state.caughtPlayed) {
                state.caughtPlayed = true
                Sfx.playCaught(ctx)
            }
            delay(CHECK_MS)
        }
        schedule(ctx, ExistingWorkPolicy.APPEND_OR_REPLACE)
        return Result.success()
    }

    /** Stay out of the way until the PokéCharge face is chosen or the watch is unplugged. */
    private suspend fun standBy(ctx: Context, deadline: Long): Result {
        while (System.currentTimeMillis() < deadline) {
            val b = battery(ctx) ?: break
            if (!b.charging) break
            delay(CHECK_MS)
            if (!ActiveFace.isAnother(ctx)) break
        }
        schedule(ctx, ExistingWorkPolicy.APPEND_OR_REPLACE)
        return Result.success()
    }

    /** Overlay first (that's what allows the foreground service start), then the service. */
    private suspend fun startScreen(ctx: Context, playCatch: Boolean): Boolean {
        val b = battery(ctx) ?: return false
        if (!b.charging) return false
        val shown = withContext(Dispatchers.Main) { ChargeOverlay.show(ctx, b.pct) {} }
        if (!shown) return false
        val started = runCatching {
            ContextCompat.startForegroundService(
                ctx,
                Intent(ctx, ChargeService::class.java).putExtra(ChargeService.EXTRA_PLAY_CATCH, playCatch),
            )
        }.isSuccess
        if (!started) withContext(Dispatchers.Main) { ChargeOverlay.hide(ctx) }
        return started
    }

    private data class Battery(val charging: Boolean, val full: Boolean, val pct: Int)

    private fun battery(ctx: Context): Battery? {
        val i: Intent = ctx.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED)) ?: return null
        val plugged = i.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0
        val status = i.getIntExtra(BatteryManager.EXTRA_STATUS, -1)
        val level = i.getIntExtra(BatteryManager.EXTRA_LEVEL, -1)
        val scale = i.getIntExtra(BatteryManager.EXTRA_SCALE, 100)
        val pct = if (level >= 0 && scale > 0) level * 100 / scale else 0
        return Battery(plugged, status == BatteryManager.BATTERY_STATUS_FULL || pct >= 100, pct)
    }

    companion object {
        private const val WORK = "pokecharge-charge-session"
        private const val CHECK_MS = 30_000L
        private const val RUN_MS = 9 * 60_000L
        private const val GAP_MS = 2 * 60_000L

        /** Queue the session worker; it waits until the watch is charging. */
        fun schedule(ctx: Context, policy: ExistingWorkPolicy = ExistingWorkPolicy.KEEP) {
            val req = OneTimeWorkRequestBuilder<ChargeWorker>()
                .setConstraints(Constraints.Builder().setRequiresCharging(true).build())
                .build()
            WorkManager.getInstance(ctx).enqueueUniqueWork(WORK, policy, req)
        }
    }
}
