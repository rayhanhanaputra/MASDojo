package org.masdojo.vaultbank

import android.content.Context
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.view.View
import android.view.ViewGroup
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView

object BankUi {
    const val NAVY = 0xFF102A43.toInt()
    const val BLUE = 0xFF1F5F8B.toInt()
    const val TEAL = 0xFF147D73.toInt()
    const val INK = 0xFF172B3A.toInt()
    const val MUTED = 0xFF607585.toInt()
    const val SURFACE = 0xFFF4F7F8.toInt()
    const val LINE = 0xFFD9E2E7.toInt()
    const val WHITE = Color.WHITE
    const val DANGER = 0xFFB54747.toInt()

    fun dp(context: Context, value: Int): Int =
        (value * context.resources.displayMetrics.density).toInt()

    fun background(color: Int, radius: Int = 0, stroke: Int? = null): GradientDrawable =
        GradientDrawable().apply {
            setColor(color)
            cornerRadius = radius.toFloat()
            stroke?.let { setStroke(1, it) }
        }

    fun column(context: Context, padding: Int = 24): LinearLayout = LinearLayout(context).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(dp(context, padding), dp(context, padding), dp(context, padding), dp(context, padding))
    }

    fun label(context: Context, textValue: String): TextView = TextView(context).apply {
        text = textValue.uppercase()
        textSize = 11f
        setTextColor(MUTED)
        setTypeface(typeface, Typeface.BOLD)
        letterSpacing = 0.12f
    }

    fun title(context: Context, textValue: String, size: Float = 28f): TextView = TextView(context).apply {
        text = textValue
        textSize = size
        setTextColor(INK)
        setTypeface(typeface, Typeface.BOLD)
    }

    fun body(context: Context, textValue: String, color: Int = MUTED): TextView = TextView(context).apply {
        text = textValue
        textSize = 14f
        setTextColor(color)
        setLineSpacing(0f, 1.2f)
    }

    fun primaryButton(context: Context, textValue: String): Button = Button(context).apply {
        text = textValue
        isAllCaps = false
        textSize = 15f
        setTextColor(WHITE)
        background = background(BLUE, dp(context, 10))
        minimumHeight = dp(context, 52)
    }

    fun secondaryButton(context: Context, textValue: String): Button = Button(context).apply {
        text = textValue
        isAllCaps = false
        textSize = 14f
        setTextColor(NAVY)
        background = background(WHITE, dp(context, 10), LINE)
        minimumHeight = dp(context, 50)
    }

    fun panel(context: Context): LinearLayout = column(context, 18).apply {
        background = background(WHITE, dp(context, 12), LINE)
    }

    fun divider(context: Context): View = View(context).apply {
        setBackgroundColor(LINE)
        layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(context, 1)).apply {
            topMargin = dp(context, 16)
            bottomMargin = dp(context, 16)
        }
    }

    fun spaced(view: View, top: Int = 12, bottom: Int = 0): View = view.apply {
        layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
            topMargin = dp(view.context, top)
            bottomMargin = dp(view.context, bottom)
        }
    }
}
