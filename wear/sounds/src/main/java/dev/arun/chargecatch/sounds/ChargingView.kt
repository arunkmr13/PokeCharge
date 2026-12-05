package dev.arun.chargecatch.sounds

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import android.graphics.Typeface
import android.os.SystemClock
import android.text.format.DateFormat
import android.view.View
import java.util.Date
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.min
import kotlin.math.sin

/**
 * The PokéCharge charging screen, drawn the same way as the watch face's charging mode:
 * 60-dot ring in the current ball's colour, the ball wiggling every 3 s, time, % and ball name,
 * and the Master Ball "Caught!" at 100%.
 *
 * Layout is designed on a 450 × 450 canvas (same numbers as tools/build_face.py) and scaled.
 */
@SuppressLint("ViewConstructor")
class ChargingView(ctx: Context) : View(ctx) {

    private class Ball(val name: String, val color: Int, val bitmap: Bitmap)

    private val balls: List<Ball> = run {
        val res = ctx.resources
        val names = res.getStringArray(R.array.pc_ball_names)
        val colors = res.getStringArray(R.array.pc_ball_colors)
        val ta = res.obtainTypedArray(R.array.pc_ball_drawables)
        val list = names.indices.map { i ->
            Ball(names[i], Color.parseColor(colors[i]), BitmapFactory.decodeResource(res, ta.getResourceId(i, 0)))
        }
        ta.recycle()
        list
    }

    /** Battery level 0–100, set by ChargeService. */
    var level: Int = 0
        set(v) { field = v.coerceIn(0, 100); invalidate() }

    // Screen protection: the whole drawing moves a couple of pixels every minute.
    private var shiftX = 0f
    private var shiftY = 0f
    private var lastShift = SystemClock.elapsedRealtime()

    private val dot = Paint(Paint.ANTI_ALIAS_FLAG)
    private val img = Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG)
    private val star = Paint(Paint.ANTI_ALIAS_FLAG)
    private val timeP = text(22f, Typeface.create(Typeface.DEFAULT, 600, false), 0xFFCFD2DA.toInt())
    private val pctP = text(30f, Typeface.DEFAULT_BOLD, Color.WHITE)
    private val nameP = text(14f, Typeface.DEFAULT, 0xFF9AA0AE.toInt())
    private val ballRect = RectF()
    private val starPath = Path()

    private fun text(size: Float, tf: Typeface, color: Int) = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        textSize = size; typeface = tf; this.color = color; textAlign = Paint.Align.CENTER
    }

    override fun onDraw(c: Canvas) {
        val now = System.currentTimeMillis()
        c.drawColor(Color.BLACK)

        val scale = min(width, height) / CANVAS
        moveForScreenProtection()
        c.save()
        c.translate((width - CANVAS * scale) / 2f + shiftX * scale, (height - CANVAS * scale) / 2f + shiftY * scale)
        c.scale(scale, scale)

        val full = level >= 100
        val i = if (full) balls.lastIndex else min(balls.lastIndex - 1, level / BAND)
        val ball = balls[i]

        // Ring: lit dots in the ball's colour, the next one blinking.
        val lit = if (full) DOTS else level * DOTS / 100
        val blinkOn = (now % 1100) < 550
        for (k in 0 until DOTS) {
            val a = -PI / 2 + k * 2 * PI / DOTS
            val x = (CANVAS / 2 + RING_R * cos(a)).toFloat()
            val y = (CANVAS / 2 + RING_R * sin(a)).toFloat()
            dot.color = when {
                k < lit -> ball.color
                k == lit && !full -> if (blinkOn) ball.color else ball.color.withAlpha(40)
                else -> UNLIT
            }
            c.drawCircle(x, y, DOT_R, dot)
        }

        // Time, under Samsung's charging bolt.
        val time = DateFormat.getTimeFormat(context).format(Date(now))
        c.drawText(time, CANVAS / 2, 97f, timeP)

        // Ball: wiggle burst every 3 s, still once caught.
        val top = CANVAS * BALL_CY - BALL / 2
        ballRect.set((CANVAS - BALL) / 2, top, (CANVAS + BALL) / 2, top + BALL)
        c.save()
        if (!full) c.rotate(wiggle((now % 3000) / 1000f), CANVAS / 2, top + BALL * 0.88f)
        c.drawBitmap(ball.bitmap, null, ballRect, img)
        c.restore()

        if (full) drawSparkles(c, ball.color, now)

        pctP.color = ball.color
        c.drawText("$level%", CANVAS / 2, 335f, pctP)
        c.drawText(if (full) "Caught!" else ball.name, CANVAS / 2, 367f, nameP)
        c.restore()

        // Smooth during the wiggle, then only a few frames a second for the blink and clock.
        val t = (now % 3000) / 1000f
        if (!full && t < 0.95f) postInvalidateOnAnimation() else postInvalidateDelayed(250)
    }

    private fun moveForScreenProtection() {
        val now = SystemClock.elapsedRealtime()
        if (now - lastShift < 60_000) return
        lastShift = now
        shiftX = (-4..4).random().toFloat()
        shiftY = (-4..4).random().toFloat()
    }

    private fun drawSparkles(c: Canvas, color: Int, now: Long) {
        val spots = arrayOf(floatArrayOf(140f, 138f, 14f, 0f), floatArrayOf(313f, 125f, 11f, 0.66f), floatArrayOf(322f, 276f, 10f, 1.33f))
        for (s in spots) {
            val ph = ((now % 2000) / 1000f + s[3]) % 2f
            val a = if (ph < 1f) ph else 2f - ph
            star.color = color.withAlpha((30 + 225 * a).toInt())
            starPath.reset()
            for (k in 0 until 8) {
                val ang = -PI / 2 + k * PI / 4
                val r = if (k % 2 == 0) s[2] else s[2] * 0.28f
                val x = (s[0] + r * cos(ang)).toFloat()
                val y = (s[1] + r * sin(ang)).toFloat()
                if (k == 0) starPath.moveTo(x, y) else starPath.lineTo(x, y)
            }
            starPath.close()
            c.drawPath(starPath, star)
        }
    }

    private fun Int.withAlpha(a: Int) = Color.argb(a.coerceIn(0, 255), Color.red(this), Color.green(this), Color.blue(this))

    companion object {
        private const val CANVAS = 450f
        private const val DOTS = 60
        private const val RING_R = 205.0
        private const val DOT_R = 4.6f
        private const val BALL = 176f
        private const val BALL_CY = 0.465f
        private const val BAND = 5
        private const val UNLIT = 0xFF262626.toInt()

        /** −16° → +14° → −9° → +5° → 0 in the first 0.9 s of each 3 s cycle (same as the watch face). */
        fun wiggle(t: Float): Float {
            val keys = floatArrayOf(0f, 0.15f, 0.33f, 0.51f, 0.69f, 0.9f)
            val ang = floatArrayOf(0f, -16f, 14f, -9f, 5f, 0f)
            for (k in 1 until keys.size) {
                if (t < keys[k]) return ang[k - 1] + (ang[k] - ang[k - 1]) * (t - keys[k - 1]) / (keys[k] - keys[k - 1])
            }
            return 0f
        }
    }
}
