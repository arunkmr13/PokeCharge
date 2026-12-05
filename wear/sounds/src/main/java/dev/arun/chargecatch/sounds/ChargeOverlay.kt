package dev.arun.chargecatch.sounds

import android.content.Context
import android.graphics.PixelFormat
import android.os.PowerManager
import android.provider.Settings
import android.view.WindowManager
import androidx.annotation.MainThread

/**
 * Shows the PokéCharge charging screen as a full-screen overlay that keeps the display on.
 *
 * An overlay is used instead of an Activity because Android 15+ won't let a background app
 * open an Activity, but it does let an app with "display over other apps" add a window.
 * That permission has no settings screen on Wear OS; grant it once with:
 *   adb shell appops set dev.arun.chargecatch.sounds SYSTEM_ALERT_WINDOW allow
 *
 * Tap: while dimmed it wakes back to full brightness; otherwise it hides until the next charge.
 */
object ChargeOverlay {

    private var view: ChargingView? = null
    private var onTap: (() -> Unit)? = null

    val isShowing get() = view != null

    fun allowed(ctx: Context) = Settings.canDrawOverlays(ctx)

    @MainThread
    fun show(ctx: Context, level: Int, onTap: () -> Unit): Boolean {
        view?.let { it.level = level; this.onTap = onTap; return true }
        if (!allowed(ctx)) return false
        val app = ctx.applicationContext
        val v = ChargingView(app).apply { this.level = level }
        v.setOnClickListener { this.onTap?.invoke() }
        val lp = WindowManager.LayoutParams(
            WindowManager.LayoutParams.MATCH_PARENT,
            WindowManager.LayoutParams.MATCH_PARENT,
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON or
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
            PixelFormat.OPAQUE,
        )
        val added = runCatching { app.getSystemService(WindowManager::class.java).addView(v, lp) }.isSuccess
        if (!added) return false
        view = v
        this.onTap = onTap
        wakeScreen(app)
        return true
    }

    fun update(level: Int) {
        view?.level = level
    }

    /** Lower brightness for screen protection; tapping restores it. */
    fun setDimmed(dimmed: Boolean) {
        view?.alpha = if (dimmed) 0.35f else 1f
    }

    val isDimmed get() = (view?.alpha ?: 1f) < 1f

    @MainThread
    fun hide(ctx: Context) {
        val v = view ?: return
        runCatching { ctx.applicationContext.getSystemService(WindowManager::class.java).removeView(v) }
        view = null
        onTap = null
    }

    /** Turn the display on if Samsung already switched it off after its charging animation. */
    @Suppress("DEPRECATION")
    private fun wakeScreen(ctx: Context) {
        val pm = ctx.getSystemService(PowerManager::class.java)
        if (pm.isInteractive) return
        runCatching {
            pm.newWakeLock(
                PowerManager.SCREEN_BRIGHT_WAKE_LOCK or PowerManager.ACQUIRE_CAUSES_WAKEUP,
                "pokecharge:wake",
            ).acquire(3_000)
        }
    }
}
