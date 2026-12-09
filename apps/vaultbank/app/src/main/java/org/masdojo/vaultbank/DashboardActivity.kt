package org.masdojo.vaultbank

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.util.Log
import android.widget.LinearLayout
import android.widget.ScrollView
import androidx.appcompat.app.AppCompatActivity

class DashboardActivity : AppCompatActivity() {
    private val tag = "VaultBank"

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val root = BankUi.page(this)
        root.addView(BankUi.appBar(this, "VaultBank", "AR"))
        root.addView(BankUi.margin(BankUi.text(this, "Good morning, Alex", 25f, BankUi.INK, true), 28))

        val accountHeader = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(BankUi.dp(this@DashboardActivity, 18), BankUi.dp(this@DashboardActivity, 18), BankUi.dp(this@DashboardActivity, 18), BankUi.dp(this@DashboardActivity, 18))
            background = BankUi.shape(BankUi.NAVY, BankUi.dp(this@DashboardActivity, 8))
            addView(BankUi.text(this@DashboardActivity, "Everyday account  ••1842", 14f, 0xFFDCE7ED.toInt(), true))
            addView(BankUi.margin(BankUi.text(this@DashboardActivity, "\$4,921.00", 34f, BankUi.WHITE, true), 16))
            addView(BankUi.text(this@DashboardActivity, "Available balance", 12f, 0xFFB7CBD6.toInt()))
        }
        root.addView(BankUi.margin(accountHeader, 18))

        val actions = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        val transfer = BankUi.action(this, "Transfer")
        val premium = BankUi.action(this, "Ledger")
        val support = BankUi.action(this, "Support")
        listOf(transfer, premium, support).forEachIndexed { index, button ->
            actions.addView(button, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f).apply {
                if (index > 0) leftMargin = BankUi.dp(this@DashboardActivity, 8)
            })
        }
        root.addView(BankUi.margin(actions, 14))
        root.addView(BankUi.margin(BankUi.sectionHeading(this, "Recent activity", "See all"), 30, 4))
        root.addView(BankUi.transaction(this, "Coffee House", "Today  |  Card purchase", "-\$8.50"))
        root.addView(BankUi.divider(this))
        root.addView(BankUi.transaction(this, "Salary", "Yesterday  |  Incoming payment", "+\$2,800.00", true))
        root.addView(BankUi.divider(this))
        root.addView(BankUi.transaction(this, "City Transport", "Friday  |  Card purchase", "-\$24.00"))

        val status = BankUi.text(this, "", 13f, BankUi.NAVY, true)
        root.addView(BankUi.margin(status, 16))
        val orders = BankUi.action(this, "Payment orders")
        root.addView(BankUi.margin(orders, 12))
        val security = BankUi.action(this, "Review device security")
        root.addView(BankUi.margin(security, 10))
        val offline = BankUi.action(this, "Install for offline work")
        root.addView(BankUi.margin(offline, 10))
        root.addView(BankUi.margin(BankUi.navBar(this, "Home"), 22))
        setContentView(ScrollView(this).apply { addView(root) })

        Log.d(tag, "reward token issued (length=${computeReward().length})")
        if (isPremiumUser()) Log.i(tag, "MASDOJO_PREMIUM:${Flags.reveal(BuildConfig.PREMIUM_FLAG)}")

        premium.setOnClickListener {
            if (isPremiumUser()) {
                status.setTextColor(BankUi.GREEN)
                status.text = "Premium ledger unlocked\n${Flags.reveal(BuildConfig.PREMIUM_FLAG)}"
                Log.i(tag, "MASDOJO_PREMIUM:${Flags.reveal(BuildConfig.PREMIUM_FLAG)}")
            } else {
                status.setTextColor(BankUi.DANGER)
                status.text = "Premium membership is required."
            }
        }
        transfer.setOnClickListener {
            if (RootDetector.isCompromised()) {
                status.setTextColor(BankUi.DANGER)
                status.text = "Transfer unavailable. Review device security."
                Log.w(tag, "MASDOJO_DENIED: compromised device")
            } else {
                status.setTextColor(BankUi.GREEN)
                status.text = "Transfer authorized\n${Flags.reveal(BuildConfig.VAULT_FLAG)}"
                Log.i(tag, "MASDOJO_UNLOCK:${Flags.reveal(BuildConfig.VAULT_FLAG)}")
            }
        }
        support.setOnClickListener { startActivity(Intent(this, WebViewActivity::class.java)) }
        orders.setOnClickListener { startActivity(Intent(this, OrdersActivity::class.java)) }
        offline.setOnClickListener { startActivity(Intent(this, DownloadsActivity::class.java)) }
        security.setOnClickListener { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("vaultbank://rasplab"))) }
    }

    private fun isPremiumUser(): Boolean = false
    private fun computeReward(): String = Flags.reveal(BuildConfig.REWARD_FLAG)

    @Suppress("unused")
    fun openAdminViaDeepLink() {
        startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("vaultbank://admin")))
    }
}
