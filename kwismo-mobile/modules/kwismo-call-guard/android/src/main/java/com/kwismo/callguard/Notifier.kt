package com.kwismo.callguard

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat

/** System notifications: the fallback when the overlay permission is missing, and the persistent trace. */
object Notifier {
  private const val CHANNEL = "kwismo_call_guard"

  fun ensureChannel(ctx: Context) {
    if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
    val nm = ctx.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
    if (nm.getNotificationChannel(CHANNEL) == null) {
      val ch = NotificationChannel(CHANNEL, GuardText(ctx).channelName, NotificationManager.IMPORTANCE_HIGH)
      ch.enableVibration(true)
      nm.createNotificationChannel(ch)
    }
  }

  fun notify(ctx: Context, id: Int, title: String, body: String, number: String) {
    try {
      if (Build.VERSION.SDK_INT >= 33 &&
        ctx.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
      ) return
      ensureChannel(ctx)
      val pi = PendingIntent.getActivity(
        ctx, id, Overlay.deepLinkIntent(ctx, number),
        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
      )
      val n = NotificationCompat.Builder(ctx, CHANNEL)
        .setSmallIcon(ctx.applicationInfo.icon)
        .setContentTitle(title)
        .setContentText(body)
        .setStyle(NotificationCompat.BigTextStyle().bigText(body))
        .setPriority(NotificationCompat.PRIORITY_HIGH)
        .setCategory(NotificationCompat.CATEGORY_ALARM)
        .setAutoCancel(true)
        .setContentIntent(pi)
        .build()
      (ctx.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager).notify(id, n)
    } catch (e: Exception) {
    }
  }

  private const val NEWS_CHANNEL = "kwismo_news"

  /** A Kwismo "journal" notification shown by the polling fallback; tapping opens its detail page. */
  fun notifyNews(ctx: Context, notifId: String, title: String, body: String) {
    try {
      if (Build.VERSION.SDK_INT >= 33 &&
        ctx.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
      ) return
      val nm = ctx.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
      if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && nm.getNotificationChannel(NEWS_CHANNEL) == null) {
        val ch = NotificationChannel(NEWS_CHANNEL, if (GuardStore.lang(ctx) == "en") "Kwismo news" else "Actualités Kwismo", NotificationManager.IMPORTANCE_HIGH)
        nm.createNotificationChannel(ch)
      }
      val scheme = GuardStore.get(ctx, "scheme")
      val intent = if (scheme.isNotEmpty()) {
        android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse("$scheme://notification-detail?id=${android.net.Uri.encode(notifId)}")).setPackage(ctx.packageName)
      } else {
        ctx.packageManager.getLaunchIntentForPackage(ctx.packageName) ?: android.content.Intent()
      }
      intent.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK or android.content.Intent.FLAG_ACTIVITY_CLEAR_TOP)
      val id = notifId.hashCode()
      val pi = PendingIntent.getActivity(ctx, id, intent, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
      val n = NotificationCompat.Builder(ctx, NEWS_CHANNEL)
        .setSmallIcon(ctx.applicationInfo.icon)
        .setContentTitle(title)
        .setContentText(body)
        .setStyle(NotificationCompat.BigTextStyle().bigText(body))
        .setPriority(NotificationCompat.PRIORITY_HIGH)
        .setAutoCancel(true)
        .setContentIntent(pi)
        .build()
      nm.notify(id, n)
    } catch (e: Exception) {
    }
  }

  private const val LINK_CHANNEL = "kwismo_links"

  fun notifyLink(ctx: Context, id: Int, title: String, body: String) {
    try {
      if (Build.VERSION.SDK_INT >= 33 &&
        ctx.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
      ) return
      val nm = ctx.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
      if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && nm.getNotificationChannel(LINK_CHANNEL) == null) {
        nm.createNotificationChannel(NotificationChannel(LINK_CHANNEL, GuardText(ctx).linkChannel, NotificationManager.IMPORTANCE_HIGH))
      }
      val launch = ctx.packageManager.getLaunchIntentForPackage(ctx.packageName)
      val pi = launch?.let { PendingIntent.getActivity(ctx, id, it, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE) }
      val n = NotificationCompat.Builder(ctx, LINK_CHANNEL)
        .setSmallIcon(ctx.applicationInfo.icon)
        .setContentTitle(title)
        .setContentText(body)
        .setStyle(NotificationCompat.BigTextStyle().bigText(body))
        .setPriority(NotificationCompat.PRIORITY_HIGH)
        .setAutoCancel(true)
        .apply { if (pi != null) setContentIntent(pi) }
        .build()
      nm.notify(id, n)
    } catch (e: Exception) {
    }
  }
}
