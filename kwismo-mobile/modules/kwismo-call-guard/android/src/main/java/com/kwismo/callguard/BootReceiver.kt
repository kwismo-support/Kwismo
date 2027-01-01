package com.kwismo.callguard

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/** After a reboot or an app update, reset the call state; the PHONE_STATE receiver itself needs no start-up. */
class BootReceiver : BroadcastReceiver() {
  override fun onReceive(context: Context, intent: Intent) {
    GuardStore.sp(context).edit().putString("callState", "IDLE").remove("ringNumber").remove("ringChecked").apply()
    Notifier.ensureChannel(context)
    NotifPoller.schedule(context)
  }
}
