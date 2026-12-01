package org.masdojo.vaultbank

import android.content.Intent
import android.os.Bundle
import android.text.InputType
import android.util.Log
import android.view.ViewGroup
import android.widget.LinearLayout
import android.widget.ScrollView
import androidx.appcompat.app.AppCompatActivity
import kotlin.concurrent.thread

class MainActivity : AppCompatActivity() {
    private val tag = "VaultBank"

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val root = BankUi.page(this)
        root.addView(BankUi.appBar(this, "VaultBank"))
        root.addView(BankUi.margin(BankUi.text(this, "Welcome back", 30f, BankUi.INK, true), 40))
        root.addView(BankUi.margin(BankUi.text(this, "Sign in to manage your accounts and payments.", 15f, BankUi.MUTED), 8, 30))

        val (userGroup, user) = BankUi.field(this, "Customer ID", "Enter your customer ID")
        val (passGroup, pass) = BankUi.field(this, "Password", "Enter your password")
        pass.inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
        root.addView(userGroup)
        root.addView(BankUi.margin(passGroup, 18))

        val signIn = BankUi.primaryButton(this, "Sign in")
        val status = BankUi.text(this, "", 13f, BankUi.MUTED, true)
        root.addView(BankUi.margin(signIn, 24))
        root.addView(BankUi.margin(status, 12))
        root.addView(LinearLayout(this), LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        root.addView(BankUi.divider(this))
        root.addView(BankUi.margin(BankUi.text(this, "Security notice", 14f, BankUi.INK, true), 18))
        root.addView(BankUi.margin(BankUi.text(this, "We will never ask you to share a password or verification code by phone.", 13f, BankUi.MUTED), 6))

        setContentView(ScrollView(this).apply { isFillViewport = true; addView(root) })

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
                    status.setTextColor(BankUi.GREEN)
                    status.text = "Signed in"
                    signIn.isEnabled = true
                    startActivity(Intent(this, DashboardActivity::class.java))
                }
            }
        }
    }
}
