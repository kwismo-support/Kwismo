package com.kwismo.callguard

import android.app.job.JobInfo
import android.app.job.JobParameters
import android.app.job.JobScheduler
import android.app.job.JobService
import android.content.ComponentName
import android.content.Context
import org.json.JSONArray

/**
 * Works WITHOUT Firebase: Android runs this job about every 15 minutes (even when the app is closed,
 * and again after a reboot because the job is persisted). It asks the Kwismo API for unread notifications
 * and shows those that were not already delivered by push.
 */
class NotifPoller : JobService() {
  @Volatile private var running = false

  override fun onStartJob(params: JobParameters): Boolean {
    running = true
    Thread {
      try {
        poll(applicationContext)
      } catch (e: Exception) {
      } finally {
        running = false
        jobFinished(params, false)
      }
    }.start()
    return true
  }

  override fun onStopJob(params: JobParameters): Boolean = running

  companion object {
    private const val JOB_ID = 4711
    private const val SHOWN = "shownNewsIds"
    private const val MAX_SHOWN = 200

    fun schedule(ctx: Context) {
      try {
        val js = ctx.getSystemService(Context.JOB_SCHEDULER_SERVICE) as JobScheduler
        if (js.allPendingJobs.any { it.id == JOB_ID }) return
        val info = JobInfo.Builder(JOB_ID, ComponentName(ctx, NotifPoller::class.java))
          .setPeriodic(15 * 60 * 1000L)
          .setPersisted(true)
          .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
          .build()
        js.schedule(info)
      } catch (e: Exception) {
      }
    }

    fun cancel(ctx: Context) {
      try {
        (ctx.getSystemService(Context.JOB_SCHEDULER_SERVICE) as JobScheduler).cancel(JOB_ID)
      } catch (e: Exception) {
      }
    }

    fun poll(ctx: Context) {
      val res = Verifier.getAuthed(ctx, "/notifications/pending-local")
      if (res.first !in 200..299 || res.second == null) return
      val arr = JSONArray(res.second!!)
      val sp = GuardStore.sp(ctx)
      val shown = try { JSONArray(sp.getString(SHOWN, "[]")) } catch (e: Exception) { JSONArray() }
      val seen = HashSet<String>()
      for (i in 0 until shown.length()) seen.add(shown.getString(i))
      var changed = false
      for (i in 0 until arr.length()) {
        val o = arr.getJSONObject(i)
        val id = o.optString("id")
        if (id.isEmpty() || seen.contains(id)) continue
        // A push was already sent for it: do not show it twice.
        if (o.optBoolean("push_delivered", false)) {
          seen.add(id); shown.put(id); changed = true
          continue
        }
        val title = o.optString("titre", "").ifEmpty { "Kwismo" }
        Notifier.notifyNews(ctx, id, title, o.optString("texte", ""))
        seen.add(id); shown.put(id); changed = true
      }
      if (changed) {
        val trimmed = JSONArray()
        val start = maxOf(0, shown.length() - MAX_SHOWN)
        for (i in start until shown.length()) trimmed.put(shown.get(i))
        sp.edit().putString(SHOWN, trimmed.toString()).apply()
      }
    }
  }
}
