package dev.arun.chargecatch.sounds

import android.app.Activity
import android.content.Intent
import android.content.IntentFilter
import android.os.BatteryManager
import android.os.Bundle
import android.widget.Button
import android.widget.Switch
import android.widget.TextView
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch

/** Settings and tests for PokéCharge Companion. */
class MainActivity : Activity() {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        bind(R.id.screen, Prefs.screen(this)) { Prefs.setScreen(this, it) }
        bind(R.id.dim, Prefs.dim(this)) { Prefs.setDim(this, it) }
        bind(R.id.sounds, Prefs.sounds(this)) { Prefs.setSounds(this, it) }

        // Test buttons ignore the mute rules so you can hear the clips any time.
        findViewById<Button>(R.id.testCatch).setOnClickListener { scope.launch { Sfx.playCatch(this@MainActivity, force = true) } }
        findViewById<Button>(R.id.testCaught).setOnClickListener { scope.launch { Sfx.playCaught(this@MainActivity, force = true) } }
        findViewById<Button>(R.id.preview).setOnClickListener {
            ChargeOverlay.show(this, batteryPct()) { ChargeOverlay.hide(this) }
        }

        ChargeWorker.schedule(this)
    }

    private fun bind(id: Int, value: Boolean, save: (Boolean) -> Unit) {
        findViewById<Switch>(id).apply {
            isChecked = value
            setOnCheckedChangeListener { _, on -> save(on); refresh() }
        }
    }

    override fun onResume() {
        super.onResume()
        refresh()
    }

    private fun refresh() {
        val lines = mutableListOf<String>()
        if (!ChargeOverlay.allowed(this)) lines += getString(R.string.need_permission)
        if (ActiveFace.allowed(this)) lines += getString(R.string.face_only)
        lines += Sfx.mutedReason(this) ?: "Sounds ready"
        findViewById<TextView>(R.id.status).text = lines.joinToString("\n\n")
        findViewById<Button>(R.id.preview).isEnabled = ChargeOverlay.allowed(this)
    }

    private fun batteryPct(): Int {
        val i = registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED)) ?: return 0
        val level = i.getIntExtra(BatteryManager.EXTRA_LEVEL, 0)
        val scale = i.getIntExtra(BatteryManager.EXTRA_SCALE, 100).coerceAtLeast(1)
        return level * 100 / scale
    }

    override fun onDestroy() {
        scope.cancel()
        super.onDestroy()
    }
}
