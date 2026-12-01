package org.masdojo.pulse

import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.view.Gravity
import android.view.View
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
        val navy = 0xFF0B2942.toInt(); val blue = 0xFF165B85.toInt(); val green = 0xFF16705A.toInt()
        val ink = 0xFF152631.toInt(); val muted = 0xFF60727D.toInt(); val paper = 0xFFF7F8F6.toInt(); val line = 0xFFD9E0E2.toInt()
        fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()
        fun shape(color: Int, radius: Int = 0, stroke: Int? = null) = GradientDrawable().apply { setColor(color); cornerRadius = dp(radius).toFloat(); stroke?.let { setStroke(1, it) } }
        fun text(value: String, size: Float, color: Int = ink, bold: Boolean = false) = TextView(this).apply { text = value; textSize = size; setTextColor(color); if (bold) setTypeface(typeface, Typeface.BOLD) }

        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(24), dp(20), dp(24), dp(28)); setBackgroundColor(paper) }
        val bar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; minimumHeight = dp(52)
            addView(text("P", 15f, Color.WHITE, true).apply { gravity = Gravity.CENTER; background = shape(navy, 8) }, LinearLayout.LayoutParams(dp(34), dp(34)))
            addView(text("VaultBank Pulse", 19f, navy, true), LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply { leftMargin = dp(10) })
        }
        root.addView(bar)
        root.addView(text("Connect this device", 28f, ink, true).apply { layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(34) } })
        root.addView(text("Enter the enrollment code from your VaultBank profile.", 15f, muted).apply { layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(8); bottomMargin = dp(26) } })
        root.addView(text("Enrollment code", 13f, ink, true))
        val input = EditText(this).apply { hint = "Enter code"; setSingleLine(true); textSize = 16f; minHeight = dp(52); setPadding(dp(14), 0, dp(14), 0); background = shape(Color.WHITE, 6, line) }
        root.addView(input, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(7) })
        val enroll = Button(this).apply { text = "Connect device"; isAllCaps = false; textSize = 15f; setTextColor(Color.WHITE); setTypeface(typeface, Typeface.BOLD); minHeight = dp(52); background = shape(blue, 6) }
        root.addView(enroll, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(20) })
        root.addView(View(this).apply { setBackgroundColor(line) }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(1)).apply { topMargin = dp(34); bottomMargin = dp(20) })
        root.addView(text("Device status", 18f, ink, true))
        val status = text("Not connected", 14f, muted, true).apply { layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(10) } }
        root.addView(status)
        root.addView(text("Pulse sends device activity to your VaultBank profile after enrollment.", 13f, muted).apply { layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(7) } })
        setContentView(ScrollView(this).apply { addView(root) })

        fun sync(code: String) {
            prefs.edit().putString("enroll_code", code).apply(); status.setTextColor(blue); status.text = "Connecting"; enroll.isEnabled = false
            thread(name = "telemetry") { TelemetryClient.enrollAndSync(code); runOnUiThread { status.setTextColor(green); status.text = "Connected and synced"; enroll.isEnabled = true } }
        }
        enroll.setOnClickListener { input.text.toString().trim().takeIf { it.isNotEmpty() }?.let(::sync) }
        val code = intent.getStringExtra("enroll") ?: prefs.getString("enroll_code", null)
        if (!code.isNullOrBlank()) { input.setText(code); sync(code) }
    }
}
