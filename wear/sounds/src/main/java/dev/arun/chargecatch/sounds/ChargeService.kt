package dev.arun.chargecatch.sounds

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.ServiceInfo
import android.os.BatteryManager
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import androidx.core.content.ContextCompat
import androidx.work.ExistingWorkPolicy
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch

/**
 * Runs for one charging session while the full-time charging screen is on:
 * keeps the overlay up to date from live battery broadcasts, plays the sounds,
 * dims after 10 minutes, and tears everything down when the watch leaves the charger.
 *
 * Started by ChargeWorker right after it adds the overlay (a visible overlay is what lets a
 * background app start a foreground service on Android 15+).
 */
class ChargeService : Service() {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)
    private val main = Handler(Looper.getMainLooper())
    private lateinit var session: Session
    private var receiverOn = false
    private var hiddenByUser = false
    private var ended = false

    private val dimRunnable = Runnable { ChargeOverlay.setDimmed(true) }

    private val battery = object : BroadcastReceiver() {
        override fun onReceive(ctx: Context, i: Intent) = onBattery(i)
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        session = Session(this)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        startForegroundNow()

        if (intent?.getBooleanExtra(EXTRA_PLAY_CATCH, false) == true) {
            scope.launch { Sfx.playCatch(this@ChargeService) }
        }
        if (!receiverOn) {
            val sticky = ContextCompat.registerReceiver(
                this, battery, IntentFilter(Intent.ACTION_BATTERY_CHANGED), ContextCompat.RECEIVER_NOT_EXPORTED,
            )
            receiverOn = true
            sticky?.let { onBattery(it) }
        }
        scheduleDim()
        return START_NOT_STICKY
    }

    private fun onBattery(i: Intent) {
        val plugged = i.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0
        val level = i.getIntExtra(BatteryManager.EXTRA_LEVEL, -1)
        val scale = i.getIntExtra(BatteryManager.EXTRA_SCALE, 100)
        val pct = if (level >= 0 && scale > 0) level * 100 / scale else 0
        val status = i.getIntExtra(BatteryManager.EXTRA_STATUS, -1)

        if (ended) return
        if (!plugged) { endSession(); return }

        session.lastSeen = System.currentTimeMillis()
        if (!hiddenByUser && Prefs.screen(this)) {
            ChargeOverlay.show(this, pct, ::onTap)
            ChargeOverlay.update(pct)
        }
        if ((pct >= 100 || status == BatteryManager.BATTERY_STATUS_FULL) && !session.caughtPlayed) {
            session.caughtPlayed = true
            scope.launch {
                if (!ActiveFace.isAnother(this@ChargeService)) Sfx.playCaught(this@ChargeService)
            }
        }
    }

    private fun onTap() {
        if (ChargeOverlay.isDimmed) {
            ChargeOverlay.setDimmed(false)
            scheduleDim()
        } else {
            hiddenByUser = true                  // back to the watch face until the next charge
            ChargeOverlay.hide(this)
        }
    }

    private fun scheduleDim() {
        main.removeCallbacks(dimRunnable)
        if (Prefs.dim(this)) main.postDelayed(dimRunnable, DIM_AFTER_MS)
    }

    private fun endSession() {
        if (ended) return
        ended = true
        ChargeOverlay.hide(this)
        session.end()
        ChargeWorker.schedule(this, ExistingWorkPolicy.APPEND_OR_REPLACE)   // wait for the next plug-in
        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    override fun onDestroy() {
        main.removeCallbacks(dimRunnable)
        if (receiverOn) runCatching { unregisterReceiver(battery) }
        ChargeOverlay.hide(this)
        scope.cancel()
        super.onDestroy()
    }

    private fun startForegroundNow() {
        val nm = getSystemService(NotificationManager::class.java)
        if (nm.getNotificationChannel(CHANNEL) == null) {
            nm.createNotificationChannel(
                NotificationChannel(CHANNEL, getString(R.string.channel_name), NotificationManager.IMPORTANCE_MIN),
            )
        }
        val n: Notification = Notification.Builder(this, CHANNEL)
            .setSmallIcon(android.R.drawable.ic_lock_idle_charging)
            .setContentTitle(getString(R.string.app_name))
            .setContentText(getString(R.string.notif_text))
            .setOngoing(true)
            .build()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            startForeground(NOTIF_ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        } else {
            startForeground(NOTIF_ID, n)
        }
    }

    companion object {
        private const val CHANNEL = "charging"
        private const val NOTIF_ID = 1
        private const val DIM_AFTER_MS = 10 * 60_000L
        const val EXTRA_PLAY_CATCH = "play_catch"
    }
}
