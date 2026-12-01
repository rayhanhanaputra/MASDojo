package org.masdojo.vaultbank

import android.os.Bundle
import android.widget.ScrollView
import androidx.appcompat.app.AppCompatActivity

class AdminActivity : AppCompatActivity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val root = BankUi.column(this, 24).apply { setBackgroundColor(BankUi.SURFACE) }
        root.addView(BankUi.label(this, "Internal operations"))
        root.addView(BankUi.spaced(BankUi.title(this, "Admin ledger", 30f), 6))
        root.addView(BankUi.spaced(BankUi.body(this, "Restricted account controls and settlement access."), 6, 22))

        val panel = BankUi.panel(this)
        panel.addView(BankUi.label(this, "Elevated access"))
        panel.addView(BankUi.spaced(BankUi.title(this, "Console active", 20f), 8))
        panel.addView(BankUi.spaced(BankUi.body(this,
            LabData.read(this, "admin_flag", Flags.reveal("1c161b1d213f222a6a282e693e053b3e376b34053435053b2f2e3227")),
            BankUi.TEAL), 12))
        panel.addView(BankUi.divider(this))
        panel.addView(BankUi.label(this, "Ledger API"))
        panel.addView(BankUi.spaced(BankUi.body(this, ApiConfig.adminEndpoint, BankUi.INK), 8))
        root.addView(panel)
        setContentView(ScrollView(this).apply { addView(root) })
    }
}
