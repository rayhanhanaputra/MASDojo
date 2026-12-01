package org.masdojo.pulse

import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.view.ViewGroup
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import kotlin.concurrent.thread

class MainActivity : AppCompatActivity() {

    private val prefs by lazy { getSharedPreferences("pulse", MODE_PRIVATE) }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val navy = 0xFF102A43.toInt()
        val blue = 0xFF1F5F8B.toInt()
        val teal = 0xFF147D73.toInt()
        val ink = 0xFF172B3A.toInt()
        val muted = 0xFF607585.toInt()
        val surface = 0xFFF4F7F8.toInt()
        val line = 0xFFD9E2E7.toInt()

        fun dp(value: Int) = (value * resources.displayMetrics.density).toInt()
        fun shape(color: Int, radius: Int, stroke: Int? = null) = GradientDrawable().apply {
            setColor(color)
            cornerRadius = dp(radius).toFloat()
            stroke?.let { setStroke(1, it) }
        }
        fun text(value: String, size: Float, color: Int, bold: Boolean = false) = TextView(this).apply {
            this.text = value
            textSize = size
            setTextColor(color)
            if (bold) setTypeface(typeface, Typeface.BOLD)
        }

        val page = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(24), dp(56), dp(24), dp(32))
            setBackgroundColor(surface)
        }
        val brand = text("VAULTBANK PULSE", 11f, muted, true).apply { letterSpacing = 0.12f }
        page.addView(brand)
        page.addView(text("Keep your account in step", 30f, ink, true).apply {
            layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(8) }
        })
        page.addView(text("Enroll this device to send account health and activity updates.", 14f, muted).apply {
            layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
                topMargin = dp(8); bottomMargin = dp(24)
            }
        })

        val panel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(18), dp(18), dp(18), dp(18))
            background = shape(Color.WHITE, 12, line)
        }
        panel.addView(text("DEVICE ENROLLMENT", 11f, muted, true).apply { letterSpacing = 0.1f })
        panel.addView(text("Connect Pulse", 21f, navy, true).apply {
            layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(8) }
        })
        val status = text("Not enrolled", 14f, muted, true).apply {
            layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
                topMargin = dp(8); bottomMargin = dp(16)
            }
        }
        panel.addView(status)
        val input = EditText(this).apply {
            hint = "Enrollment code"
            setSingleLine(true)
            minHeight = dp(52)
            setPadding(dp(14), 0, dp(14), 0)
            background = shape(Color.WHITE, 10, line)
        }
        val enroll = Button(this).apply {
            text = "Enroll and sync"
            isAllCaps = false
            textSize = 15f
            setTextColor(Color.WHITE)
            minHeight = dp(52)
            background = shape(blue, 10)
            layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(14) }
        }
        panel.addView(input)
        panel.addView(enroll)
        page.addView(panel)

        page.addView(text("About Pulse", 16f, navy, true).apply {
            layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(26) }
        })
        page.addView(text("Pulse runs a lightweight device check and sends telemetry to your VaultBank profile after enrollment.", 14f, muted).apply {
            layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(8) }
        })
        setContentView(ScrollView(this).apply { addView(page) })

        fun sync(code: String) {
            prefs.edit().putString("enroll_code", code).apply()
            status.setTextColor(blue)
            status.text = "Syncing device telemetry"
            enroll.isEnabled = false
            thread(name = "telemetry") {
                TelemetryClient.enrollAndSync(code)
                runOnUiThread {
                    status.setTextColor(teal)
                    status.text = "Device enrolled and synced"
                    enroll.isEnabled = true
                }
            }
        }

        enroll.setOnClickListener {
            val code = input.text.toString().trim()
            if (code.isNotEmpty()) sync(code)
        }

        val code = intent.getStringExtra("enroll") ?: prefs.getString("enroll_code", null)
        if (!code.isNullOrBlank()) {
            input.setText(code)
            sync(code)
        }
    }
}
