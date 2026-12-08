package app.parcelhub.helper

import android.app.job.JobParameters
import android.app.job.JobService

/** Android runs this when there is a network again, to send the messages that are still waiting. */
class SendJob : JobService() {

    override fun onStartJob(params: JobParameters): Boolean {
        Thread {
            val problem = try {
                Sender.flush(applicationContext)
            } catch (e: Exception) {
                Sender.UNREACHABLE
            }
            // No answer: Android tries again later. Refused: trying again would not help.
            jobFinished(params, problem == Sender.UNREACHABLE)
        }.start()
        return true  // the work continues on the other thread
    }

    override fun onStopJob(params: JobParameters): Boolean = true  // interrupted: try again later
}
