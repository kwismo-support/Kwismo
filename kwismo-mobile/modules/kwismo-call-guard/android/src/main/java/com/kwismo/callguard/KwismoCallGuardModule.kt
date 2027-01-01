package com.kwismo.callguard

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.Settings
import expo.modules.kotlin.exception.Exceptions
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition

class KwismoCallGuardModule : Module() {
  private val ctx: Context
    get() = appContext.reactContext ?: throw Exceptions.ReactContextLost()

  override fun definition() = ModuleDefinition {
    Name("KwismoCallGuard")

    // Pushes what the native side needs to work alone: API url, tokens, language, deep-link scheme.
    Function("configure") { options: Map<String, Any?> ->
      val e = GuardStore.sp(ctx).edit()
      for ((key, value) in options) {
        when (key) {
          "apiBase", "accessToken", "refreshToken", "lang", "scheme" -> e.putString(key, (value as? String) ?: "")
          "enabled" -> e.putBoolean("enabled", value as? Boolean ?: true)
        }
      }
      if (options.containsKey("accessToken") || options.containsKey("refreshToken")) e.putBoolean("authDirty", false)
      e.apply()
      Notifier.ensureChannel(ctx)
      NotifPoller.schedule(ctx)
      if (!LinkGate.isDefaultBrowser(ctx)) LinkGate.rememberCurrentBrowser(ctx)
    }

    // Tokens refreshed by the native side while the app was closed; JS adopts them on next start.
    Function("getNativeAuth") {
      val sp = GuardStore.sp(ctx)
      mapOf(
        "dirty" to sp.getBoolean("authDirty", false),
        "accessToken" to (sp.getString("accessToken", "") ?: ""),
        "refreshToken" to (sp.getString("refreshToken", "") ?: "")
      )
    }

    Function("ackNativeAuth") { GuardStore.sp(ctx).edit().putBoolean("authDirty", false).apply() }

    Function("drainEvents") { GuardStore.drainEvents(ctx) }

    Function("setEnabled") { enabled: Boolean -> GuardStore.sp(ctx).edit().putBoolean("enabled", enabled).apply() }

    Function("isEnabled") { GuardStore.isEnabled(ctx) }

    Function("canDrawOverlays") { Overlay.canDraw(ctx) }

    Function("openOverlaySettings") {
      val intent = Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:" + ctx.packageName))
        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
      ctx.startActivity(intent)
    }

    // Lets testers (and the settings screen) preview exactly what a real call would show.
    // --- Link protection -------------------------------------------------------------------------------
    Function("isDefaultBrowser") { LinkGate.isDefaultBrowser(ctx) }
    Function("requestDefaultBrowser") { LinkGate.requestDefaultBrowser(ctx, appContext.currentActivity) }
    Function("setLinkGuardEnabled") { enabled: Boolean -> LinkGate.setEnabled(ctx, enabled) }
    Function("isLinkGuardEnabled") { LinkGate.isEnabled(ctx) }
    Function("previewLinkWarning") { level: String ->
      ctx.startActivity(
        android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse("https://exemple-arnaque.top/verifier"))
          .setClass(ctx, LinkGateActivity::class.java)
          .putExtra("preview", true).putExtra("level", level)
          .addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK)
      )
    }

    Function("simulate") { kind: String, number: String ->
      val t = GuardText(ctx)
      if (kind == "threat") {
        Overlay.show(ctx, t.suspectTitle, t.suspectBody(number, 3), android.graphics.Color.parseColor("#FF4D4F"), number, null, t.close, 0)
        Notifier.notify(ctx, 4101, t.suspectTitle + " : " + number, t.suspectBody(number, 3), number)
      } else {
        CallFlow.showPostCall(ctx, number, kind == "ended-threat", 0)
      }
    }
  }
}
