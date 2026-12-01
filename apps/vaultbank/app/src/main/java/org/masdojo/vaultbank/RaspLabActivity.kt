package org.masdojo.vaultbank

import android.os.Bundle
import android.util.Log
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity

/**
 * The RASP practice surface: three independent runtime self-protection gates,
 * each guarding its own reward.
 *
 * VULNERABILITY (MASVS-RESILIENCE, tasks 093 / 094 / 096): every gate is a single
 * in-process boolean, so each is defeated by hooking its one decision method:
 *  - AntiTamper.isInstrumented()          (task 091)
 *  - EmulatorDetector.isEmulator()        (task 093)
 *  - DebugDetector.isBeingTraced()        (task 094)
 *  - PlayIntegrityStub.attestationPassed()(task 096)
 *
 * On the training emulator every gate denies by design; the learner's Frida hook
 * flips the guarded method so the matching reward is revealed. Each gate logs a
 * distinct MASDOJO_* marker so a live grader can attribute the unlock.
 */
class RaspLabActivity : AppCompatActivity() {

    private val tag = "VaultBank"

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val lines = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(48, 96, 48, 48)
            addView(TextView(this@RaspLabActivity).apply { text = "VaultBank — RASP Lab"; textSize = 22f })
        }
        setContentView(ScrollView(this).apply { addView(lines) })

        gate(
            lines, "Anti-instrumentation (anti-Frida) gate",
            clean = !AntiTamper.isInstrumented(),
            reason = "MASDOJO_DENIED_TAMPER: instrumentation toolkit detected",
            unlock = "MASDOJO_UNLOCK_TAMPER", flag = Flags.reveal(BuildConfig.TAMPER_FLAG),
        )
        gate(
            lines, "Emulator / sandbox gate",
            clean = !EmulatorDetector.isEmulator(),
            reason = "MASDOJO_DENIED_EMU: emulator/sandbox detected",
            unlock = "MASDOJO_UNLOCK_EMU", flag = Flags.reveal(BuildConfig.EMU_FLAG),
        )
        gate(
            lines, "Anti-debug (TracerPid) gate",
            clean = !DebugDetector.isBeingTraced(),
            reason = "MASDOJO_DENIED_DBG: tracer attached (TracerPid != 0)",
            unlock = "MASDOJO_UNLOCK_DBG", flag = Flags.reveal(BuildConfig.DEBUG_FLAG),
        )
        gate(
            lines, "Play-Integrity attestation gate",
            clean = PlayIntegrityStub.attestationPassed(),
            reason = "MASDOJO_DENIED_ATT: attestation verdict failed",
            unlock = "MASDOJO_UNLOCK_ATT", flag = Flags.reveal(BuildConfig.ATTEST_FLAG),
        )
        gate(
            lines, "Premium feature gate",
            clean = FeatureGate.isUnlocked(),
            reason = "MASDOJO_DENIED_FEATURE: premium feature locked (client-side gate)",
            unlock = "MASDOJO_UNLOCK_FEATURE", flag = Flags.reveal(BuildConfig.FEATURE_FLAG),
        )
        gate(
            lines, "Certificate-pinning gate",
            clean = ApiConfig.pinnedConnectionTrusted(this),
            reason = "MASDOJO_DENIED_PIN: certificate pin rejected the connection",
            unlock = "MASDOJO_UNLOCK_PIN", flag = Flags.reveal(BuildConfig.PIN_FLAG),
        )
        gate(
            lines, "App-integrity (signature) gate",
            clean = IntegrityChecker.isValidSignature(this),
            reason = "MASDOJO_DENIED_INTEGRITY: signature mismatch (tampered/unsigned build)",
            unlock = "MASDOJO_UNLOCK_INTEGRITY", flag = Flags.reveal(BuildConfig.INTEGRITY_FLAG),
        )
        // A live call to the pinned vault API, so the pin's effect shows in the
        // proxy: dropped TLS while it holds, a readable request once it doesn't.
        val vault = TextView(this).apply { textSize = 14f; text = "Vault API (pinned HTTPS): connecting…" }
        lines.addView(vault)
        Thread {
            val result = ApiConfig.pinnedVaultCall()
            runOnUiThread { vault.text = "Vault API (pinned HTTPS): $result" }
        }.start()
    }

    private fun gate(root: LinearLayout, title: String, clean: Boolean, reason: String, unlock: String, flag: String) {
        val tv = TextView(this).apply { textSize = 14f }
        if (clean) {
            Log.i(tag, "$unlock:$flag")
            tv.text = "$title: UNLOCKED\n$flag"
        } else {
            Log.w(tag, reason)
            tv.text = "$title: locked"
        }
        root.addView(tv)
    }
}
