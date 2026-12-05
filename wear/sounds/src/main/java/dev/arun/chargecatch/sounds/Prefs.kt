package dev.arun.chargecatch.sounds

import android.content.Context

/** User settings for the companion app, edited in MainActivity. */
object Prefs {
    private const val FILE = "sfx"            // same file the first version used, so "sounds on/off" carries over
    private const val SOUNDS = "enabled"
    private const val SCREEN = "screen"
    private const val DIM = "dim"

    private fun p(ctx: Context) = ctx.getSharedPreferences(FILE, Context.MODE_PRIVATE)

    fun sounds(ctx: Context) = p(ctx).getBoolean(SOUNDS, true)
    fun setSounds(ctx: Context, on: Boolean) = p(ctx).edit().putBoolean(SOUNDS, on).apply()

    /** Show the full-time charging screen while on the charger. */
    fun screen(ctx: Context) = p(ctx).getBoolean(SCREEN, true)
    fun setScreen(ctx: Context, on: Boolean) = p(ctx).edit().putBoolean(SCREEN, on).apply()

    /** Dim the charging screen after 10 minutes (screen protection). */
    fun dim(ctx: Context) = p(ctx).getBoolean(DIM, true)
    fun setDim(ctx: Context, on: Boolean) = p(ctx).edit().putBoolean(DIM, on).apply()
}

/** One charging session, persisted so it survives worker hand-overs and service restarts. */
class Session(ctx: Context) {
    private val p = ctx.getSharedPreferences("session", Context.MODE_PRIVATE)

    val active: Boolean get() = p.getBoolean("active", false)

    var lastSeen: Long
        get() = p.getLong("lastSeen", 0)
        set(v) = p.edit().putLong("lastSeen", v).apply()

    var caughtPlayed: Boolean
        get() = p.getBoolean("caught", false)
        set(v) = p.edit().putBoolean("caught", v).apply()

    fun start(now: Long) =
        p.edit().putBoolean("active", true).putBoolean("caught", false).putLong("lastSeen", now).apply()

    fun end() = p.edit().putBoolean("active", false).apply()
}
