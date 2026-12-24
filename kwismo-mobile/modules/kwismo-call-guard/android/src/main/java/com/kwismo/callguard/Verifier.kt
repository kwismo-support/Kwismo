package com.kwismo.callguard

import android.content.Context
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

data class Verdict(
  val reached: Boolean,
  val threat: Boolean,
  val score: Int,
  val statut: String,
  val reports: Int
)

/** Checks a number against the Kwismo API from the native side (no JS needed). */
object Verifier {
  private const val DEADLINE_MS = 8000L

  fun verify(ctx: Context, number: String): Verdict {
    val start = System.currentTimeMillis()
    val base = GuardStore.get(ctx, "apiBase").trimEnd('/')
    var token = GuardStore.get(ctx, "accessToken")
    if (base.isEmpty() || token.isEmpty()) return Verdict(false, false, 0, "unknown", 0)

    var res = post(base + "/numbers/verify", token, JSONObject().put("valeur", number).toString(), remaining(start))
    if (res.first == 401) {
      val fresh = refresh(ctx, base, remaining(start))
      if (fresh != null) {
        token = fresh
        res = post(base + "/numbers/verify", token, JSONObject().put("valeur", number).toString(), remaining(start))
      }
    }
    if (res.first !in 200..299 || res.second == null) return Verdict(false, false, 0, "unknown", 0)

    return try {
      val root = JSONObject(res.second!!)
      val d = root.optJSONObject("data") ?: root
      var score = d.optDouble("score_risque", 0.0)
      if (score > 1.0) score /= 100.0
      val statut = d.optString("statut", "unknown")
      val reports = d.optInt("nombre_signalements", 0)
      val threat = statut == "frauduleux" || statut == "suspect" || statut == "a_signaler" || score >= 0.5
      Verdict(true, threat, Math.round(score * 100).toInt(), statut, reports)
    } catch (e: Exception) {
      Verdict(false, false, 0, "unknown", 0)
    }
  }

  private fun remaining(start: Long): Int =
    maxOf(1500L, minOf(4000L, DEADLINE_MS - (System.currentTimeMillis() - start))).toInt()

  private fun refresh(ctx: Context, base: String, timeout: Int): String? {
    val rt = GuardStore.get(ctx, "refreshToken")
    if (rt.isEmpty()) return null
    val res = post("$base/auth/refresh", null, JSONObject().put("refresh_token", rt).toString(), timeout)
    if (res.first !in 200..299 || res.second == null) return null
    return try {
      val root = JSONObject(res.second!!)
      val d = root.optJSONObject("data") ?: root
      val access = d.optString("access_token", "")
      val newRefresh = d.optString("refresh_token", "")
      if (access.isEmpty()) return null
      val e = GuardStore.sp(ctx).edit().putString("accessToken", access).putBoolean("authDirty", true)
      if (newRefresh.isNotEmpty()) e.putString("refreshToken", newRefresh)
      e.apply()
      access
    } catch (ex: Exception) {
      null
    }
  }

  private fun post(url: String, bearer: String?, body: String, timeout: Int): Pair<Int, String?> {
    var conn: HttpURLConnection? = null
    return try {
      conn = (URL(url).openConnection() as HttpURLConnection).apply {
        requestMethod = "POST"
        connectTimeout = timeout
        readTimeout = timeout
        doOutput = true
        setRequestProperty("Content-Type", "application/json")
        setRequestProperty("Accept", "application/json")
        if (bearer != null) setRequestProperty("Authorization", "Bearer $bearer")
      }
      conn.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
      val code = conn.responseCode
      val stream = if (code in 200..299) conn.inputStream else conn.errorStream
      val text = stream?.bufferedReader()?.use { it.readText() }
      Pair(code, text)
    } catch (e: Exception) {
      Pair(-1, null)
    } finally {
      conn?.disconnect()
    }
  }
}
