package org.masdojo.vaultbank

import android.os.Bundle
import android.util.Log
import android.widget.LinearLayout
import android.widget.ScrollView
import androidx.appcompat.app.AppCompatActivity

class RaspLabActivity : AppCompatActivity() {
    private val tag = "VaultBank"

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val root = BankUi.page(this)
        root.addView(BankUi.appBar(this, "Device security", "Help"))
        root.addView(BankUi.margin(BankUi.text(this, "Security checks", 24f, BankUi.INK, true), 28))
        root.addView(BankUi.margin(BankUi.text(this, "VaultBank reviews these signals before allowing sensitive actions.", 14f, BankUi.MUTED), 7, 14))

        gate(root, "Root access", !RootDetector.isCompromised(), "MASDOJO_DENIED: rooted or compromised device detected", "MASDOJO_UNLOCK", Flags.reveal(BuildConfig.VAULT_FLAG))
        gate(root, "Instrumentation", !AntiTamper.isInstrumented(), "MASDOJO_DENIED_TAMPER: instrumentation toolkit detected", "MASDOJO_UNLOCK_TAMPER", Flags.reveal(BuildConfig.TAMPER_FLAG))
        gate(root, "Emulator environment", !EmulatorDetector.isEmulator(), "MASDOJO_DENIED_EMU: emulator/sandbox detected", "MASDOJO_UNLOCK_EMU", Flags.reveal(BuildConfig.EMU_FLAG))
        gate(root, "Debugger attachment", !DebugDetector.isBeingTraced(), "MASDOJO_DENIED_DBG: tracer attached (TracerPid != 0)", "MASDOJO_UNLOCK_DBG", Flags.reveal(BuildConfig.DEBUG_FLAG))
        gate(root, "Device attestation", PlayIntegrityStub.attestationPassed(), "MASDOJO_DENIED_ATT: attestation verdict failed", "MASDOJO_UNLOCK_ATT", Flags.reveal(BuildConfig.ATTEST_FLAG))
        gate(root, "Premium entitlement", FeatureGate.isUnlocked(), "MASDOJO_DENIED_FEATURE: premium feature locked (client-side gate)", "MASDOJO_UNLOCK_FEATURE", Flags.reveal(BuildConfig.FEATURE_FLAG))
        gate(root, "Certificate trust", ApiConfig.pinnedConnectionTrusted(this), "MASDOJO_DENIED_PIN: certificate pin rejected the connection", "MASDOJO_UNLOCK_PIN", Flags.reveal(BuildConfig.PIN_FLAG))
        gate(root, "Application integrity", IntegrityChecker.isValidSignature(this), "MASDOJO_DENIED_INTEGRITY: signature mismatch (tampered/unsigned build)", "MASDOJO_UNLOCK_INTEGRITY", Flags.reveal(BuildConfig.INTEGRITY_FLAG))

        val vault = BankUi.text(this, "Connecting to vault service", 13f, BankUi.BLUE, true)
        root.addView(BankUi.margin(vault, 18))
        root.addView(BankUi.margin(BankUi.navBar(this, "Security"), 18))
        setContentView(ScrollView(this).apply { addView(root) })
        Thread {
            val result = ApiConfig.pinnedVaultCall()
            runOnUiThread { vault.text = "Vault service: $result" }
        }.start()
    }

    private fun gate(root: LinearLayout, title: String, clean: Boolean, reason: String, unlock: String, flag: String) {
        if (clean) Log.i(tag, "$unlock:$flag") else Log.w(tag, reason)
        root.addView(BankUi.statusRow(this, title, clean, if (clean) flag else null))
        root.addView(BankUi.divider(this))
    }
}
