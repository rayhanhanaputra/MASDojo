package org.masdojo.pulse

import android.util.Log
import org.json.JSONObject
import java.io.OutputStream
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

/**
 * Enrolls the device, then sends a startup "heartbeat" to the telemetry endpoint.
 *
 * VULNERABILITY (MASVS-NETWORK-1): both requests go over plain HTTP with no
 * certificate pinning, and the heartbeat carries the long-lived device token the
 * server issued at enrollment. Anyone intercepting the traffic recovers it.
 *
 * The token is issued by the server per enrollment code (one per learner), so it
 * is in no file and not in this APK: you have to observe it on the wire.
 */
object TelemetryClient {

    private const val TAG = "Pulse"

    private fun post(path: String, form: String): Pair<Int, String> {
        val conn = (URL(BuildConfig.API_BASE + path).openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            doOutput = true
            connectTimeout = 5000
            readTimeout = 5000
            setRequestProperty("Content-Type", "application/x-www-form-urlencoded")
        }
        try {
            conn.outputStream.use { os: OutputStream -> os.write(form.toByteArray()) }
            val code = conn.responseCode
            val text = (if (code < 400) conn.inputStream else conn.errorStream)
                ?.bufferedReader()?.use { it.readText() } ?: ""
            return code to text
        } finally {
            conn.disconnect()
        }
    }

    private fun enc(v: String) = URLEncoder.encode(v, "UTF-8")

    fun enrollAndSync(enrollCode: String) {
        try {
            val (code, text) = post("/api/v1/enroll", "code=" + enc(enrollCode))
            if (code != 200) {
                Log.w(TAG, "enrollment rejected ($code)")
                return
            }
            val token = JSONObject(text).getString("device_token")
            val body = "device_id=" + enc("pulse-emulator") + "&device_token=" + enc(token)
            val (hb, _) = post("/api/v1/telemetry", body)
            Log.i(TAG, "telemetry sent, server responded $hb")
        } catch (e: Exception) {
            Log.w(TAG, "telemetry send failed: ${e.message}")
        }
    }
}
