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

        val lines = BankUi.column(this, 24).apply { setBackgroundColor(BankUi.SURFACE) }
        lines.addView(BankUi.label(this, "Security center"))
        lines.addView(BankUi.spaced(BankUi.title(this, "Device trust", 30f), 6))
        lines.addView(BankUi.spaced(BankUi.body(this, "Review the controls VaultBank uses before allowing sensitive actions."), 6, 22))
        setContentView(ScrollView(this).apply { addView(lines) })

        gate(lines, "Root protection", !RootDetector.isCompromised(),
            "MASDOJO_DENIED: rooted or compromised device detected", "MASDOJO_UNLOCK", Flags.reveal(BuildConfig.VAULT_FLAG))
        gate(lines, "Instrumentation protection", !AntiTamper.isInstrumented(),
            "MASDOJO_DENIED_TAMPER: instrumentation toolkit detected", "MASDOJO_UNLOCK_TAMPER", Flags.reveal(BuildConfig.TAMPER_FLAG))
        gate(lines, "Emulator protection", !EmulatorDetector.isEmulator(),
            "MASDOJO_DENIED_EMU: emulator/sandbox detected", "MASDOJO_UNLOCK_EMU", Flags.reveal(BuildConfig.EMU_FLAG))
        gate(lines, "Debugger protection", !DebugDetector.isBeingTraced(),
            "MASDOJO_DENIED_DBG: tracer attached (TracerPid != 0)", "MASDOJO_UNLOCK_DBG", Flags.reveal(BuildConfig.DEBUG_FLAG))
        gate(lines, "Device attestation", PlayIntegrityStub.attestationPassed(),
            "MASDOJO_DENIED_ATT: attestation verdict failed", "MASDOJO_UNLOCK_ATT", Flags.reveal(BuildConfig.ATTEST_FLAG))
        gate(lines, "Premium entitlement", FeatureGate.isUnlocked(),
            "MASDOJO_DENIED_FEATURE: premium feature locked (client-side gate)", "MASDOJO_UNLOCK_FEATURE", Flags.reveal(BuildConfig.FEATURE_FLAG))
        gate(lines, "Certificate trust", ApiConfig.pinnedConnectionTrusted(this),
            "MASDOJO_DENIED_PIN: certificate pin rejected the connection", "MASDOJO_UNLOCK_PIN", Flags.reveal(BuildConfig.PIN_FLAG))
        gate(lines, "App integrity", IntegrityChecker.isValidSignature(this),
            "MASDOJO_DENIED_INTEGRITY: signature mismatch (tampered/unsigned build)", "MASDOJO_UNLOCK_INTEGRITY", Flags.reveal(BuildConfig.INTEGRITY_FLAG))

        val vault = BankUi.body(this, "Connecting to the protected vault service", BankUi.BLUE)
        lines.addView(BankUi.spaced(vault, 18, 16))
        Thread {
            val result = ApiConfig.pinnedVaultCall()
            runOnUiThread { vault.text = "Vault service: $result" }
        }.start()
    }

    private fun gate(root: LinearLayout, title: String, clean: Boolean, reason: String, unlock: String, flag: String) {
        val panel = BankUi.panel(this)
        panel.addView(BankUi.title(this, title, 17f))
        if (clean) {
            Log.i(tag, "$unlock:$flag")
            panel.addView(BankUi.spaced(BankUi.body(this, "Verified", BankUi.TEAL), 6))
            panel.addView(BankUi.spaced(BankUi.body(this, flag, BankUi.INK), 8))
        } else {
            Log.w(tag, reason)
            panel.addView(BankUi.spaced(BankUi.body(this, "Action required", BankUi.DANGER), 6))
        }
        root.addView(BankUi.spaced(panel, 10))
    }
}
