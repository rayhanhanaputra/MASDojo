package org.masdojo.vaultbank

import android.content.Intent
import android.graphics.Typeface
import android.os.Bundle
import android.text.InputType
import android.util.Log
import android.view.Gravity
import android.view.ViewGroup
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import androidx.appcompat.app.AppCompatActivity
import kotlin.concurrent.thread

class MainActivity : AppCompatActivity() {

    private val tag = "VaultBank"

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val page = BankUi.column(this, 24).apply {
            setBackgroundColor(BankUi.SURFACE)
            gravity = Gravity.CENTER_HORIZONTAL
        }
        val content = BankUi.column(this, 0).apply {
            layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
                topMargin = BankUi.dp(this@MainActivity, 48)
            }
        }

        content.addView(BankUi.label(this, "Private banking"))
        content.addView(BankUi.spaced(BankUi.title(this, "VaultBank", 34f), 6))
        content.addView(BankUi.spaced(BankUi.body(this, "A clear view of your money, with every essential action close at hand."), 8, 28))

        val form = BankUi.panel(this)
        form.addView(BankUi.title(this, "Sign in", 22f))
        form.addView(BankUi.spaced(BankUi.body(this, "Use your VaultBank credentials to continue."), 6, 16))

        val user = EditText(this).apply {
            hint = "Username"
            textSize = 15f
            setSingleLine(true)
            setPadding(BankUi.dp(this@MainActivity, 14), 0, BankUi.dp(this@MainActivity, 14), 0)
            background = BankUi.background(BankUi.WHITE, BankUi.dp(this@MainActivity, 10), BankUi.LINE)
            minHeight = BankUi.dp(this@MainActivity, 52)
        }
        val pass = EditText(this).apply {
            hint = "Password"
            textSize = 15f
            setSingleLine(true)
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
            setPadding(BankUi.dp(this@MainActivity, 14), 0, BankUi.dp(this@MainActivity, 14), 0)
            background = BankUi.background(BankUi.WHITE, BankUi.dp(this@MainActivity, 10), BankUi.LINE)
            minHeight = BankUi.dp(this@MainActivity, 52)
        }
        val status = BankUi.body(this, "", BankUi.MUTED).apply { setTypeface(typeface, Typeface.BOLD) }
        val signIn = BankUi.primaryButton(this, "Continue to accounts")

        form.addView(BankUi.spaced(user, 0, 10))
        form.addView(BankUi.spaced(pass, 0, 16))
        form.addView(signIn)
        form.addView(BankUi.spaced(status, 12))
        content.addView(form)

        content.addView(BankUi.spaced(BankUi.body(this, "VaultBank will never ask for your password outside this app."), 18))
        page.addView(content)
        setContentView(ScrollView(this).apply {
            isFillViewport = true
            addView(page)
        })

        signIn.setOnClickListener {
            val u = user.text.toString().ifBlank { "demo" }
            val p = pass.text.toString().ifBlank { "demo" }
            Log.d(tag, "login attempt username=$u password=$p")

            signIn.isEnabled = false
            status.setTextColor(BankUi.BLUE)
            status.text = "Signing in"
            thread(name = "login") {
                val token = ApiConfig.loginCleartext(u, p)
                SecretsManager.saveSession(this, u, token)
                runOnUiThread {
                    status.setTextColor(BankUi.TEAL)
                    status.text = "Signed in. Opening your accounts."
                    signIn.isEnabled = true
                    startActivity(Intent(this, DashboardActivity::class.java))
                }
            }
        }
    }
}
