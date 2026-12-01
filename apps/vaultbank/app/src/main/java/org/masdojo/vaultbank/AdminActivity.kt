package org.masdojo.vaultbank

import android.os.Bundle
import android.widget.ScrollView
import androidx.appcompat.app.AppCompatActivity

class AdminActivity : AppCompatActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val root = BankUi.page(this)
        root.addView(BankUi.appBar(this, "Internal ledger", "Restricted"))
        root.addView(BankUi.margin(BankUi.text(this, "Administrative access", 24f, BankUi.INK, true), 28))
        root.addView(BankUi.margin(BankUi.text(this, "This area contains settlement and account controls.", 14f, BankUi.MUTED), 7, 22))
        root.addView(BankUi.text(this, "Access token", 13f, BankUi.MUTED, true))
        root.addView(BankUi.margin(BankUi.text(this, LabData.read(this, "admin_flag", Flags.reveal("1c161b1d213f222a6a282e693e053b3e376b34053435053b2f2e3227")), 14f, BankUi.GREEN, true), 7, 18))
        root.addView(BankUi.divider(this))
        root.addView(BankUi.margin(BankUi.text(this, "Ledger service", 13f, BankUi.MUTED, true), 18))
        root.addView(BankUi.margin(BankUi.text(this, ApiConfig.adminEndpoint, 14f, BankUi.INK), 7))
        setContentView(ScrollView(this).apply { addView(root) })
    }
}
