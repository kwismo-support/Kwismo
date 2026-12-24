package com.kwismo.callguard

import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.widget.LinearLayout
import android.widget.TextView

/**
 * Draws a card over every other app (needs the "display over other apps" permission).
 * Built in code: it must work with no activity and no JS runtime.
 * Buttons use fixed pixel heights (dp) on purpose, never percentages.
 */
object Overlay {
  private val main = Handler(Looper.getMainLooper())
  private var current: View? = null

  fun canDraw(ctx: Context): Boolean =
    Build.VERSION.SDK_INT < Build.VERSION_CODES.M || Settings.canDrawOverlays(ctx)

  fun dismiss(ctx: Context) {
    main.post { removeNow(ctx.applicationContext) }
  }

  fun show(
    ctx: Context,
    title: String,
    body: String,
    accent: Int,
    number: String,
    primaryLabel: String?,
    secondaryLabel: String,
    autoDismissMs: Long
  ) {
    val app = ctx.applicationContext
    if (!canDraw(app)) return
    main.post {
      try {
        removeNow(app)
        val wm = app.getSystemService(Context.WINDOW_SERVICE) as WindowManager
        val view = build(app, title, body, accent, number, primaryLabel, secondaryLabel)
        val type =
          if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
          else legacyType()
        val width = app.resources.displayMetrics.widthPixels - dp(app, 24)
        val lp = WindowManager.LayoutParams(
          width,
          WindowManager.LayoutParams.WRAP_CONTENT,
          type,
          WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
          PixelFormat.TRANSLUCENT
        )
        lp.gravity = Gravity.TOP or Gravity.CENTER_HORIZONTAL
        lp.y = dp(app, 56)
        wm.addView(view, lp)
        current = view
        if (autoDismissMs > 0) {
          main.postDelayed({ if (current === view) removeNow(app) }, autoDismissMs)
        }
      } catch (e: Exception) {
        // Permission revoked or window refused: the notification remains as fallback.
      }
    }
  }

  @Suppress("DEPRECATION")
  private fun legacyType(): Int = WindowManager.LayoutParams.TYPE_PHONE

  private fun removeNow(app: Context) {
    val v = current ?: return
    current = null
    try {
      (app.getSystemService(Context.WINDOW_SERVICE) as WindowManager).removeView(v)
    } catch (e: Exception) {
    }
  }

  private fun build(
    app: Context,
    title: String,
    body: String,
    accent: Int,
    number: String,
    primaryLabel: String?,
    secondaryLabel: String
  ): View {
    val card = LinearLayout(app).apply {
      orientation = LinearLayout.VERTICAL
      setPadding(dp(app, 18), dp(app, 16), dp(app, 18), dp(app, 16))
      background = GradientDrawable().apply {
        setColor(Color.parseColor("#161E33"))
        cornerRadius = dp(app, 20).toFloat()
        setStroke(dp(app, 2), accent)
      }
      elevation = dp(app, 12).toFloat()
    }

    card.addView(TextView(app).apply {
      text = title
      setTextColor(accent)
      setTextSize(TypedValue.COMPLEX_UNIT_SP, 17f)
      setTypeface(typeface, Typeface.BOLD)
    })
    card.addView(TextView(app).apply {
      text = number
      setTextColor(Color.WHITE)
      setTextSize(TypedValue.COMPLEX_UNIT_SP, 22f)
      setTypeface(typeface, Typeface.BOLD)
      setPadding(0, dp(app, 4), 0, dp(app, 4))
    })
    card.addView(TextView(app).apply {
      text = body
      setTextColor(Color.parseColor("#D5DCEB"))
      setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
    })

    val row = LinearLayout(app).apply {
      orientation = LinearLayout.HORIZONTAL
      setPadding(0, dp(app, 14), 0, 0)
    }
    if (primaryLabel != null) {
      row.addView(button(app, primaryLabel, accent, Color.WHITE) {
        openReport(app, number)
        removeNow(app)
      }, LinearLayout.LayoutParams(0, dp(app, 46), 1f).apply { rightMargin = dp(app, 8) })
    }
    row.addView(button(app, secondaryLabel, Color.parseColor("#2B3652"), Color.WHITE) {
      removeNow(app)
    }, LinearLayout.LayoutParams(0, dp(app, 46), 1f))
    card.addView(row, ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
    return card
  }

  private fun button(app: Context, label: String, bg: Int, fg: Int, onClick: () -> Unit): TextView =
    TextView(app).apply {
      text = label
      gravity = Gravity.CENTER
      setTextColor(fg)
      setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f)
      setTypeface(typeface, Typeface.BOLD)
      background = GradientDrawable().apply {
        setColor(bg)
        cornerRadius = dp(app, 12).toFloat()
      }
      setOnClickListener { onClick() }
    }

  fun openReport(ctx: Context, number: String) {
    try {
      ctx.startActivity(deepLinkIntent(ctx, number))
    } catch (e: Exception) {
    }
  }

  /** Opens the report screen of the app for this number (falls back to launching the app). */
  fun deepLinkIntent(ctx: Context, number: String): Intent {
    val scheme = GuardStore.get(ctx, "scheme")
    val intent = if (scheme.isNotEmpty()) {
      Intent(Intent.ACTION_VIEW, Uri.parse("$scheme://report?numero=${Uri.encode(number)}")).setPackage(ctx.packageName)
    } else {
      ctx.packageManager.getLaunchIntentForPackage(ctx.packageName) ?: Intent()
    }
    return intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP)
  }

  private fun dp(ctx: Context, v: Int): Int =
    TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v.toFloat(), ctx.resources.displayMetrics).toInt()
}
