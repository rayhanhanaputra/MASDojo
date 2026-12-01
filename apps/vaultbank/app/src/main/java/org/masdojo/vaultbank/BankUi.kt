package org.masdojo.vaultbank

import android.content.Context
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView

object BankUi {
    const val NAVY = 0xFF0B2942.toInt()
    const val BLUE = 0xFF165B85.toInt()
    const val GREEN = 0xFF16705A.toInt()
    const val INK = 0xFF152631.toInt()
    const val MUTED = 0xFF60727D.toInt()
    const val PAPER = 0xFFF7F8F6.toInt()
    const val LINE = 0xFFD9E0E2.toInt()
    const val WHITE = Color.WHITE
    const val DANGER = 0xFFA53F3F.toInt()

    fun dp(context: Context, value: Int): Int =
        (value * context.resources.displayMetrics.density).toInt()

    fun shape(color: Int, radius: Int = 0, stroke: Int? = null): GradientDrawable =
        GradientDrawable().apply {
            setColor(color)
            cornerRadius = radius.toFloat()
            stroke?.let { setStroke(1, it) }
        }

    fun page(context: Context, padding: Int = 24): LinearLayout = LinearLayout(context).apply {
        orientation = LinearLayout.VERTICAL
        setPadding(dp(context, padding), dp(context, 20), dp(context, padding), dp(context, 28))
        setBackgroundColor(PAPER)
    }

    fun text(context: Context, value: String, size: Float, color: Int = INK, bold: Boolean = false): TextView =
        TextView(context).apply {
            text = value
            textSize = size
            setTextColor(color)
            if (bold) setTypeface(typeface, Typeface.BOLD)
            setLineSpacing(0f, 1.15f)
        }

    fun appBar(context: Context, title: String, action: String? = null): LinearLayout = LinearLayout(context).apply {
        orientation = LinearLayout.HORIZONTAL
        gravity = Gravity.CENTER_VERTICAL
        minimumHeight = dp(context, 52)
        addView(brandMark(context))
        addView(text(context, title, 19f, NAVY, true), LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply {
            leftMargin = dp(context, 10)
        })
        if (action != null) addView(text(context, action, 14f, BLUE, true))
    }

    fun brandMark(context: Context): TextView = text(context, "V", 15f, WHITE, true).apply {
        gravity = Gravity.CENTER
        background = shape(NAVY, dp(context, 8))
        layoutParams = LinearLayout.LayoutParams(dp(context, 34), dp(context, 34))
    }

    fun field(context: Context, label: String, hint: String): Pair<LinearLayout, EditText> {
        val input = EditText(context).apply {
            this.hint = hint
            textSize = 16f
            setTextColor(INK)
            setHintTextColor(0xFF89979F.toInt())
            setSingleLine(true)
            setPadding(dp(context, 14), 0, dp(context, 14), 0)
            background = shape(WHITE, dp(context, 6), LINE)
            minHeight = dp(context, 52)
        }
        val group = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            addView(text(context, label, 13f, INK, true))
            addView(input, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
                topMargin = dp(context, 7)
            })
        }
        return group to input
    }

    fun primaryButton(context: Context, label: String): Button = Button(context).apply {
        text = label
        isAllCaps = false
        textSize = 15f
        setTypeface(typeface, Typeface.BOLD)
        setTextColor(WHITE)
        background = shape(BLUE, dp(context, 6))
        minHeight = dp(context, 52)
    }

    fun action(context: Context, label: String): Button = Button(context).apply {
        text = label
        isAllCaps = false
        textSize = 13f
        setTextColor(NAVY)
        background = shape(WHITE, dp(context, 6), LINE)
        minHeight = dp(context, 48)
    }

    fun divider(context: Context): View = View(context).apply {
        setBackgroundColor(LINE)
        layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(context, 1))
    }

    fun transaction(context: Context, title: String, detail: String, amount: String, positive: Boolean = false): LinearLayout =
        LinearLayout(context).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.TOP
            setPadding(0, dp(context, 15), 0, dp(context, 15))
            val copy = LinearLayout(context).apply {
                orientation = LinearLayout.VERTICAL
                addView(text(context, title, 15f, INK, true))
                addView(text(context, detail, 12f, MUTED))
            }
            addView(copy, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            addView(text(context, amount, 15f, if (positive) GREEN else INK, true))
        }

    fun statusRow(context: Context, label: String, ok: Boolean, value: String? = null): LinearLayout =
        LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(0, dp(context, 15), 0, dp(context, 15))
            val row = LinearLayout(context).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER_VERTICAL
                addView(text(context, label, 15f, INK, true), LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
                addView(text(context, if (ok) "Verified" else "Action needed", 13f, if (ok) GREEN else DANGER, true))
            }
            addView(row)
            if (value != null) addView(text(context, value, 12f, MUTED), LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
                topMargin = dp(context, 5)
            })
        }

    fun sectionHeading(context: Context, title: String, action: String? = null): LinearLayout = LinearLayout(context).apply {
        orientation = LinearLayout.HORIZONTAL
        gravity = Gravity.CENTER_VERTICAL
        addView(text(context, title, 18f, INK, true), LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        if (action != null) addView(text(context, action, 13f, BLUE, true))
    }

    fun navBar(context: Context, selected: String): LinearLayout = LinearLayout(context).apply {
        orientation = LinearLayout.HORIZONTAL
        gravity = Gravity.CENTER
        setPadding(0, dp(context, 14), 0, dp(context, 4))
        listOf("Home", "Accounts", "Security").forEach { item ->
            addView(text(context, item, 13f, if (item == selected) NAVY else MUTED, item == selected).apply {
                gravity = Gravity.CENTER
            }, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        }
    }

    fun margin(view: View, top: Int = 12, bottom: Int = 0): View = view.apply {
        layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
            topMargin = dp(view.context, top)
            bottomMargin = dp(view.context, bottom)
        }
    }
}
