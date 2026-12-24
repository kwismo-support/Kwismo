package com.kwismo.callguard

import android.content.Context
import android.graphics.Color
import android.provider.ContactsContract
import android.net.Uri
import org.json.JSONObject

/**
 * Whole incoming-call logic, driven by the PHONE_STATE broadcasts.
 * State lives in SharedPreferences because Android creates a new receiver instance per broadcast.
 */
object CallFlow {
  private const val RED = "#FF4D4F"
  private const val ORANGE = "#FF9900"
  private const val NOTIF_THREAT = 4101
  private const val NOTIF_ENDED = 4102

  @Synchronized
  fun handle(ctx: Context, state: String, number: String?) {
    val sp = GuardStore.sp(ctx)
    val prev = sp.getString("callState", "IDLE") ?: "IDLE"

    when (state) {
      "RINGING" -> {
        sp.edit().putString("callState", "RINGING").apply()
        if (number.isNullOrBlank()) return
        val sameRing = sp.getString("ringNumber", "") == number && sp.getBoolean("ringChecked", false)
        if (sameRing) return
        sp.edit()
          .putString("ringNumber", number)
          .putBoolean("ringChecked", true)
          .putBoolean("answered", false)
          .putBoolean("ringThreat", false)
          .putInt("ringScore", 0)
          .putInt("ringReports", 0)
          .apply()

        if (isContact(ctx, number)) {
          sp.edit().putBoolean("ringKnown", true).apply()
          return
        }
        sp.edit().putBoolean("ringKnown", false).apply()

        val v = Verifier.verify(ctx, number)
        sp.edit()
          .putBoolean("ringThreat", v.threat)
          .putInt("ringScore", v.score)
          .putInt("ringReports", v.reports)
          .apply()
        GuardStore.addEvent(
          ctx,
          JSONObject()
            .put("kind", if (v.threat) "threat" else "incoming")
            .put("phone", number).put("score", v.score).put("statut", v.statut)
            .put("reached", v.reached).put("ts", System.currentTimeMillis())
        )
        if (v.threat) {
          val t = GuardText(ctx)
          Overlay.show(ctx, t.suspectTitle, t.suspectBody(number, v.reports), Color.parseColor(RED), number, null, t.close, 0)
          Notifier.notify(ctx, NOTIF_THREAT, t.suspectTitle + " : " + number, t.suspectBody(number, v.reports), number)
        }
      }

      "OFFHOOK" -> {
        sp.edit().putString("callState", "OFFHOOK").apply()
        if (prev == "RINGING") sp.edit().putBoolean("answered", true).apply()
      }

      "IDLE" -> {
        if (prev == "IDLE") return
        val num = sp.getString("ringNumber", "") ?: ""
        val known = sp.getBoolean("ringKnown", false)
        val threat = sp.getBoolean("ringThreat", false)
        val reports = sp.getInt("ringReports", 0)
        sp.edit()
          .putString("callState", "IDLE")
          .remove("ringNumber").remove("ringChecked").remove("ringKnown")
          .remove("ringThreat").remove("ringScore").remove("ringReports").remove("answered")
          .apply()
        Overlay.dismiss(ctx)
        if (num.isBlank() || known) return

        GuardStore.addEvent(
          ctx,
          JSONObject().put("kind", "ended").put("phone", num).put("threat", threat).put("ts", System.currentTimeMillis())
        )
        showPostCall(ctx, num, threat, reports)
      }
    }
  }

  fun showPostCall(ctx: Context, num: String, threat: Boolean, reports: Int) {
    val t = GuardText(ctx)
    val body = if (threat) t.endedSuspectBody(num) else t.endedBody(num)
    val accent = Color.parseColor(if (threat) RED else ORANGE)
    Overlay.show(ctx, t.endedTitle, body, accent, num, t.report, t.allGood, 90_000)
    Notifier.notify(ctx, NOTIF_ENDED, t.endedTitle + " : " + num, body, num)
  }

  fun isContact(ctx: Context, number: String): Boolean {
    return try {
      if (ctx.checkSelfPermission(android.Manifest.permission.READ_CONTACTS) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
        false
      } else {
        val uri = Uri.withAppendedPath(ContactsContract.PhoneLookup.CONTENT_FILTER_URI, Uri.encode(number))
        ctx.contentResolver.query(uri, arrayOf(ContactsContract.PhoneLookup._ID), null, null, null)?.use { it.count > 0 } ?: false
      }
    } catch (e: Exception) {
      false
    }
  }
}
