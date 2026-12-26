package dev.arun.chargecatch.sounds

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.util.Log
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/**
 * Tells whether a watch face other than PokéCharge is active.
 *
 * Wear OS has no public API for this, so it reads one line of the watch's own diagnostics.
 * That needs a permission only the personal build declares, granted once with:
 *   adb shell pm grant dev.arun.chargecatch.sounds android.permission.DUMP
 *
 * If the face can't be read, the answer is "no", so the app works as it did before.
 */
object ActiveFace {
    private const val TAG = "PokeChargeFace"
    private const val POKECHARGE_FACE = "dev.arun.chargecatch.watchface"
    private val ACTIVE = Regex("""activeWatchFaceComponent=WatchFaceId\[([^,\]]+)""")

    fun allowed(ctx: Context) =
        ctx.checkSelfPermission(Manifest.permission.DUMP) == PackageManager.PERMISSION_GRANTED

    suspend fun isAnother(ctx: Context): Boolean {
        if (!allowed(ctx)) return false
        val face = withContext(Dispatchers.IO) { read() }
        Log.i(TAG, "active face: ${face ?: "unknown"}")
        return face != null && face != POKECHARGE_FACE
    }

    private fun read(): String? = runCatching {
        val process = ProcessBuilder("/system/bin/dumpsys", "-t", "3", "wear_service")
            .redirectErrorStream(true)
            .start()
        try {
            process.inputStream.bufferedReader().useLines { lines ->
                lines.firstNotNullOfOrNull { ACTIVE.find(it)?.groupValues?.get(1) }
            }
        } finally {
            process.destroy()
        }
    }.onFailure { Log.w(TAG, "couldn't read the active face", it) }.getOrNull()
}
