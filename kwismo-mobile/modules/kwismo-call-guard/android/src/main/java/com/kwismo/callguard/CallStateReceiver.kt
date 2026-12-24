package com.kwismo.callguard

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.telephony.TelephonyManager

class CallStateReceiver : BroadcastReceiver() {
  override fun onReceive(context: Context, intent: Intent) {
    if (intent.action != TelephonyManager.ACTION_PHONE_STATE_CHANGED) return
    if (!GuardStore.isEnabled(context)) return
    val state = when (intent.getStringExtra(TelephonyManager.EXTRA_STATE)) {
      TelephonyManager.EXTRA_STATE_RINGING -> "RINGING"
      TelephonyManager.EXTRA_STATE_OFFHOOK -> "OFFHOOK"
      TelephonyManager.EXTRA_STATE_IDLE -> "IDLE"
      else -> return
    }
    @Suppress("DEPRECATION")
    val number = intent.getStringExtra(TelephonyManager.EXTRA_INCOMING_NUMBER)
    val app = context.applicationContext
    val pending = goAsync()
    Thread {
      try {
        CallFlow.handle(app, state, number)
      } catch (e: Exception) {
      } finally {
        pending.finish()
      }
    }.start()
  }
}
