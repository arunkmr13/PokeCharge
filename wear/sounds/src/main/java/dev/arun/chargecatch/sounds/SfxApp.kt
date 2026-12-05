package dev.arun.chargecatch.sounds

import android.app.Application

class SfxApp : Application() {
    override fun onCreate() {
        super.onCreate()
        // Idempotent: keeps the existing session worker if one is already queued or running.
        ChargeWorker.schedule(this)
    }
}
