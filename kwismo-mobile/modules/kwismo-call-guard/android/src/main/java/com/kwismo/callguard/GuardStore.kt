package com.kwismo.callguard

import android.content.Context
import android.content.SharedPreferences
import org.json.JSONArray
import org.json.JSONObject
import java.util.Locale

/** Small persistent store shared between the JS app and the native receivers. */
object GuardStore {
  private const val FILE = "kwismo_callguard"
  private const val EVENTS = "pendingEvents"
  private const val MAX_EVENTS = 100

  fun sp(ctx: Context): SharedPreferences =
    ctx.applicationContext.getSharedPreferences(FILE, Context.MODE_PRIVATE)

  fun get(ctx: Context, key: String, default: String = ""): String =
    sp(ctx).getString(key, default) ?: default

  fun isEnabled(ctx: Context): Boolean = sp(ctx).getBoolean("enabled", true)

  fun lang(ctx: Context): String {
    val stored = get(ctx, "lang")
    if (stored == "fr" || stored == "en") return stored
    return if (Locale.getDefault().language == "en") "en" else "fr"
  }

  @Synchronized
  fun addEvent(ctx: Context, event: JSONObject) {
    val sp = sp(ctx)
    val arr = try { JSONArray(sp.getString(EVENTS, "[]")) } catch (e: Exception) { JSONArray() }
    arr.put(event)
    val trimmed = JSONArray()
    val start = maxOf(0, arr.length() - MAX_EVENTS)
    for (i in start until arr.length()) trimmed.put(arr.get(i))
    sp.edit().putString(EVENTS, trimmed.toString()).apply()
  }

  @Synchronized
  fun drainEvents(ctx: Context): String {
    val sp = sp(ctx)
    val value = sp.getString(EVENTS, "[]") ?: "[]"
    sp.edit().putString(EVENTS, "[]").apply()
    return value
  }
}
