package org.masdojo.pulse

import android.os.Bundle
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import kotlin.concurrent.thread

class MainActivity : AppCompatActivity() {

    private val prefs by lazy { getSharedPreferences("pulse", MODE_PRIVATE) }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(48, 96, 48, 48)
        }
        root.addView(TextView(this).apply {
            text = "Pulse"
            textSize = 24f
        })
        val status = TextView(this).apply { textSize = 14f }
        root.addView(status)
        val input = EditText(this).apply { hint = "Enrollment code (from your task brief)" }
        val enroll = Button(this).apply { text = "Enroll & sync" }
        root.addView(input)
        root.addView(enroll)
        setContentView(root)

        fun sync(code: String) {
            prefs.edit().putString("enroll_code", code).apply()
            status.text = "Syncing telemetry…"
            // Network must run off the main thread.
            thread(name = "telemetry") { TelemetryClient.enrollAndSync(code) }
        }

        enroll.setOnClickListener {
            val code = input.text.toString().trim()
            if (code.isNotEmpty()) sync(code)
        }

        // Launched with `--es enroll <code>` (or already enrolled): phone home on startup.
        val code = intent.getStringExtra("enroll") ?: prefs.getString("enroll_code", null)
        if (!code.isNullOrBlank()) {
            input.setText(code)
            sync(code)
        } else {
            status.text = "Not enrolled yet."
        }
    }
}
