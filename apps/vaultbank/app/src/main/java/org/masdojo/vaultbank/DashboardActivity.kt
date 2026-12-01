package org.masdojo.vaultbank

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.util.Log
import android.view.ViewGroup
import android.widget.LinearLayout
import android.widget.ScrollView
import androidx.appcompat.app.AppCompatActivity

class DashboardActivity : AppCompatActivity() {

    private val tag = "VaultBank"

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val root = BankUi.column(this, 24).apply { setBackgroundColor(BankUi.SURFACE) }
        root.addView(BankUi.label(this, "Your accounts"))
        root.addView(BankUi.spaced(BankUi.title(this, "Good morning", 30f), 6))
        root.addView(BankUi.spaced(BankUi.body(this, "Your everyday account is ready."), 4, 22))

        val balance = BankUi.panel(this)
        balance.addView(BankUi.label(this, "Available balance"))
        balance.addView(BankUi.spaced(BankUi.title(this, "\$4,921.00", 36f), 8))
        balance.addView(BankUi.body(this, "Everyday account  •  1842"))
        root.addView(balance)

        root.addView(BankUi.spaced(BankUi.label(this, "Quick actions"), 24, 10))
        val actions = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
        }
        val transferBtn = BankUi.primaryButton(this, "Transfer funds")
        val premiumBtn = BankUi.secondaryButton(this, "Open premium ledger")
        val webBtn = BankUi.secondaryButton(this, "Contact support")
        val trustBtn = BankUi.secondaryButton(this, "Review device trust")
        actions.addView(transferBtn)
        actions.addView(BankUi.spaced(premiumBtn, 10))
        actions.addView(BankUi.spaced(webBtn, 10))
        actions.addView(BankUi.spaced(trustBtn, 10))
        root.addView(actions)

        root.addView(BankUi.spaced(BankUi.label(this, "Latest activity"), 28, 10))
        val activity = BankUi.panel(this)
        activity.addView(BankUi.title(this, "Coffee House                         -\$8.50", 15f))
        activity.addView(BankUi.body(this, "Today, card purchase"))
        activity.addView(BankUi.divider(this))
        activity.addView(BankUi.title(this, "Salary                              +\$2,800.00", 15f))
        activity.addView(BankUi.body(this, "Yesterday, incoming payment"))
        root.addView(activity)

        val status = BankUi.body(this, "", BankUi.NAVY)
        root.addView(BankUi.spaced(status, 18, 12))
        setContentView(ScrollView(this).apply { addView(root) })

        Log.d(tag, "reward token issued (length=${computeReward().length})")
        if (isPremiumUser()) {
            Log.i(tag, "MASDOJO_PREMIUM:${Flags.reveal(BuildConfig.PREMIUM_FLAG)}")
        }

        premiumBtn.setOnClickListener {
            if (isPremiumUser()) {
                status.setTextColor(BankUi.TEAL)
                status.text = "Premium ledger unlocked\n${Flags.reveal(BuildConfig.PREMIUM_FLAG)}"
                Log.i(tag, "MASDOJO_PREMIUM:${Flags.reveal(BuildConfig.PREMIUM_FLAG)}")
            } else {
                status.setTextColor(BankUi.DANGER)
                status.text = "Premium membership is required for this ledger."
            }
        }

        transferBtn.setOnClickListener {
            if (RootDetector.isCompromised()) {
                status.setTextColor(BankUi.DANGER)
                status.text = "Transfers are unavailable because this device did not pass the trust check."
                Log.w(tag, "MASDOJO_DENIED: compromised device")
            } else {
                status.setTextColor(BankUi.TEAL)
                status.text = "Transfer authorized\n${Flags.reveal(BuildConfig.VAULT_FLAG)}"
                Log.i(tag, "MASDOJO_UNLOCK:${Flags.reveal(BuildConfig.VAULT_FLAG)}")
            }
        }

        webBtn.setOnClickListener { startActivity(Intent(this, WebViewActivity::class.java)) }
        trustBtn.setOnClickListener {
            startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("vaultbank://rasplab")))
        }
    }

    private fun isPremiumUser(): Boolean = false

    private fun computeReward(): String = Flags.reveal(BuildConfig.REWARD_FLAG)

    @Suppress("unused")
    fun openAdminViaDeepLink() {
        startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("vaultbank://admin")))
    }
}
