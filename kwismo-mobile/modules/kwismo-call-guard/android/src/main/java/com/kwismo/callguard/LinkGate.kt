package com.kwismo.callguard

import android.app.Activity
import android.app.role.RoleManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.provider.Settings
import org.json.JSONObject

data class LinkVerdict(val reached: Boolean, val level: String, val domain: String)

/**
 * Link protection. Kwismo registers as a web-link handler: when it is the default browser, every link tapped in
 * WhatsApp, SMS, e-mail... comes here first. Safe (or unknown, or offline) links are forwarded at once to the
 * user's real browser; dangerous ones show a Kwismo warning page. It always fails open: a problem here must
 * never prevent the user from opening a link.
 */
object LinkGate {
  private const val ALLOW_PREFIX = "linkAllow."
  private const val ALLOW_MS = 30L * 60 * 1000
  private const val SAFE_TTL_MS = 10L * 60 * 1000
  private val safeCache = HashMap<String, Long>()

  fun isEnabled(ctx: Context): Boolean = GuardStore.sp(ctx).getBoolean("linkGuard", true)

  fun setEnabled(ctx: Context, enabled: Boolean) {
    GuardStore.sp(ctx).edit().putBoolean("linkGuard", enabled).apply()
  }

  fun isAllowed(ctx: Context, host: String): Boolean =
    GuardStore.sp(ctx).getLong(ALLOW_PREFIX + host, 0L) > System.currentTimeMillis()

  fun allow(ctx: Context, host: String) {
    GuardStore.sp(ctx).edit().putLong(ALLOW_PREFIX + host, System.currentTimeMillis() + ALLOW_MS).apply()
  }

  /** scheme://host/path: the query and fragment can hold personal tokens and are never sent. */
  fun stripped(uri: Uri): String {
    val scheme = uri.scheme ?: return ""
    val auth = uri.encodedAuthority ?: return ""
    return "$scheme://$auth${uri.encodedPath ?: ""}"
  }

  fun check(ctx: Context, uri: Uri): LinkVerdict {
    val host = (uri.host ?: "").lowercase()
    val now = System.currentTimeMillis()
    synchronized(safeCache) {
      val t = safeCache[host]
      if (t != null && now - t < SAFE_TTL_MS) return LinkVerdict(true, "safe", host)
    }
    val body = JSONObject().put("url", stripped(uri)).toString()
    val res = Verifier.postAuthed(ctx, "/links/check", body, 2500)
    if (res.first !in 200..299 || res.second == null) return LinkVerdict(false, "safe", host)
    return try {
      val root = JSONObject(res.second!!)
      val d = root.optJSONObject("data") ?: root
      val level = d.optString("level", "safe")
      if (level == "safe") synchronized(safeCache) { safeCache[host] = now }
      LinkVerdict(true, level, d.optString("domain", host).ifEmpty { host })
    } catch (e: Exception) {
      LinkVerdict(false, "safe", host)
    }
  }

  // --- Real browser -------------------------------------------------------------------------------------

  private val preferred = listOf(
    "com.android.chrome", "org.mozilla.firefox", "com.sec.android.app.sbrowser",
    "com.microsoft.emmx", "com.brave.browser", "com.opera.browser", "com.UCMobile.intl"
  )

  private fun probe() = Intent(Intent.ACTION_VIEW, Uri.parse("https://example.com")).addCategory(Intent.CATEGORY_BROWSABLE)

  private fun installed(ctx: Context, pkg: String): Boolean = try {
    ctx.packageManager.getPackageInfo(pkg, 0); true
  } catch (e: Exception) { false }

  /** Remembers which browser was the default BEFORE Kwismo took the role. */
  fun rememberCurrentBrowser(ctx: Context) {
    try {
      val current = ctx.packageManager.resolveActivity(probe(), PackageManager.MATCH_DEFAULT_ONLY)?.activityInfo?.packageName
      if (current != null && current != ctx.packageName && current != "android") {
        GuardStore.sp(ctx).edit().putString("realBrowser", current).apply()
      }
    } catch (e: Exception) {
    }
  }

  fun realBrowser(ctx: Context): String? {
    val stored = GuardStore.get(ctx, "realBrowser")
    if (stored.isNotEmpty() && installed(ctx, stored)) return stored
    return try {
      val pkgs = ctx.packageManager.queryIntentActivities(probe(), PackageManager.MATCH_ALL)
        .map { it.activityInfo.packageName }.filter { it != ctx.packageName }.distinct()
      val pick = preferred.firstOrNull { it in pkgs } ?: pkgs.firstOrNull()
      if (pick != null) GuardStore.sp(ctx).edit().putString("realBrowser", pick).apply()
      pick
    } catch (e: Exception) {
      null
    }
  }

  fun forward(ctx: Context, uri: Uri): Boolean {
    val pkg = realBrowser(ctx) ?: return false
    return try {
      ctx.startActivity(
        Intent(Intent.ACTION_VIEW, uri).addCategory(Intent.CATEGORY_BROWSABLE).setPackage(pkg)
          .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
      )
      true
    } catch (e: Exception) {
      false
    }
  }

  /** "Back to safety": opens the real browser's home, never the link. */
  fun openBrowserHome(ctx: Context) {
    try {
      val pkg = realBrowser(ctx) ?: return
      ctx.packageManager.getLaunchIntentForPackage(pkg)?.let {
        ctx.startActivity(it.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
      }
    } catch (e: Exception) {
    }
  }

  // --- Default browser role -----------------------------------------------------------------------------

  fun isDefaultBrowser(ctx: Context): Boolean = try {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
      ctx.getSystemService(RoleManager::class.java)?.isRoleHeld(RoleManager.ROLE_BROWSER) == true
    } else {
      ctx.packageManager.resolveActivity(probe(), PackageManager.MATCH_DEFAULT_ONLY)?.activityInfo?.packageName == ctx.packageName
    }
  } catch (e: Exception) { false }

  fun requestDefaultBrowser(ctx: Context, activity: Activity?) {
    rememberCurrentBrowser(ctx)
    try {
      if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q && activity != null) {
        val rm = ctx.getSystemService(RoleManager::class.java)
        if (rm != null && rm.isRoleAvailable(RoleManager.ROLE_BROWSER)) {
          activity.startActivityForResult(rm.createRequestRoleIntent(RoleManager.ROLE_BROWSER), 7411)
          return
        }
      }
    } catch (e: Exception) {
    }
    try {
      ctx.startActivity(Intent(Settings.ACTION_MANAGE_DEFAULT_APPS_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    } catch (e: Exception) {
    }
  }
}
