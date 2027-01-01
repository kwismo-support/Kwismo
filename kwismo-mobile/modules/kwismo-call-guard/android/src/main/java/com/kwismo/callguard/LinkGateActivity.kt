package com.kwismo.callguard

import android.app.Activity
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Bundle
import android.util.TypedValue
import android.view.Gravity
import android.view.ViewGroup
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

/** Transparent gate for web links. Shows the Kwismo warning page only for suspicious/dangerous links. */
class LinkGateActivity : Activity() {
  private var target: Uri? = null

  override fun onCreate(savedInstanceState: Bundle?) {
    super.onCreate(savedInstanceState)
    val uri = intent?.data
    target = uri
    if (uri == null) { finish(); return }
    val preview = intent.getBooleanExtra("preview", false)
    try {
      val scheme = uri.scheme?.lowercase()
      val host = (uri.host ?: "").lowercase()
      if (!preview && (scheme != "http" && scheme != "https" || host.isEmpty() || !LinkGate.isEnabled(this) ||
          LinkGate.isAllowed(this, host) || GuardStore.get(this, "accessToken").isEmpty())) {
        passThrough(uri); return
      }
      val app = applicationContext
      Thread {
        val verdict = if (preview) LinkVerdict(true, intent.getStringExtra("level") ?: "dangerous", "exemple-arnaque.top")
        else try { LinkGate.check(app, uri) } catch (e: Exception) { LinkVerdict(false, "safe", host) }
        runOnUiThread {
          if (isFinishing || isDestroyed) return@runOnUiThread
          if (!verdict.reached || verdict.level == "safe") passThrough(uri) else showWarning(uri, verdict)
        }
      }.start()
    } catch (e: Exception) {
      passThrough(uri)
    }
  }

  private fun passThrough(uri: Uri) {
    LinkGate.forward(this, uri)
    finish()
  }

  private fun dp(v: Int): Int = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v.toFloat(), resources.displayMetrics).toInt()

  private fun showWarning(uri: Uri, verdict: LinkVerdict) {
    val t = GuardText(this)
    val danger = verdict.level == "dangerous"
    val accent = if (danger) Color.parseColor("#DC2626") else Color.parseColor("#F59E0B")
    val title = if (danger) t.linkDangerTitle else t.linkSensitiveTitle
    val body = if (danger) t.linkDangerBody else t.linkSensitiveBody
    if (danger) Notifier.notifyLink(applicationContext, (verdict.domain.hashCode() and 0x7fffffff) % 100000, t.linkBlockedNotif, verdict.domain)

    fun text(s: String, sp: Float, color: Int, bold: Boolean = false) = TextView(this).apply {
      this.text = s; setTextSize(TypedValue.COMPLEX_UNIT_SP, sp); setTextColor(color); gravity = Gravity.CENTER
      if (bold) setTypeface(typeface, Typeface.BOLD)
    }
    fun button(label: String, bg: Int, fg: Int, stroke: Boolean, onClick: () -> Unit) = TextView(this).apply {
      text = label; gravity = Gravity.CENTER; setTextColor(fg); setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f)
      setTypeface(typeface, Typeface.BOLD)
      background = GradientDrawable().apply {
        cornerRadius = dp(14).toFloat(); setColor(bg); if (stroke) setStroke(dp(1), Color.parseColor("#94A3B8"))
      }
      layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(52)).apply { topMargin = dp(12) }
      setOnClickListener { onClick() }
    }

    val card = LinearLayout(this).apply {
      orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER_HORIZONTAL
      setPadding(dp(24), dp(28), dp(24), dp(24))
      background = GradientDrawable().apply { cornerRadius = dp(24).toFloat(); setColor(Color.WHITE) }
    }
    card.addView(text("\u26A0", 44f, accent))
    card.addView(text(title, 20f, Color.parseColor("#0F172A"), true).apply { setPadding(0, dp(8), 0, dp(8)) })
    card.addView(text(body, 14f, Color.parseColor("#334155")))
    card.addView(text(t.linkSite, 11f, Color.parseColor("#64748B")).apply { setPadding(0, dp(16), 0, dp(2)) })
    card.addView(text(verdict.domain, 15f, accent, true).apply { typeface = Typeface.MONOSPACE })
    card.addView(button(t.linkBack, Color.parseColor("#16A34A"), Color.WHITE, false) { LinkGate.openBrowserHome(this); finish() })
    card.addView(button(t.linkContinue, Color.TRANSPARENT, Color.parseColor("#334155"), true) {
      LinkGate.allow(this, (uri.host ?: "").lowercase())
      if (intent.getBooleanExtra("preview", false)) finish() else passThrough(uri)
    })
    card.addView(text(t.linkNote, 11f, Color.parseColor("#64748B")).apply { setPadding(0, dp(14), 0, 0) })

    val root = ScrollView(this).apply {
      setBackgroundColor(Color.parseColor("#E6111827")); isFillViewport = true
      addView(LinearLayout(this@LinkGateActivity).apply {
        gravity = Gravity.CENTER; setPadding(dp(20), dp(20), dp(20), dp(20))
        addView(card, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
      }, ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
    }
    setContentView(root)
  }

  @Deprecated("Back = back to safety, never to the dangerous page")
  override fun onBackPressed() {
    LinkGate.openBrowserHome(this)
    finish()
  }
}
