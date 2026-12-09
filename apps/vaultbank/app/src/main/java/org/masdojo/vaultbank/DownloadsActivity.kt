package org.masdojo.vaultbank

import android.content.Context
import android.os.Bundle
import android.os.Environment
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import java.io.File
import kotlin.concurrent.thread

/**
 * The build a learner runs at home, reached from inside the app.
 *
 * The lab device already has VaultBank installed, so this screen exists for the
 * second install: a personal copy exported to Download, which the learner pulls
 * with adb and analyses on their own machine. The challenge files the lab
 * planted in the app's private storage are copied alongside it, so a copy taken
 * this way is the same target as the device one and not a sample from the repo.
 */
class DownloadsActivity : AppCompatActivity() {

    private lateinit var status: android.widget.TextView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val root = BankUi.page(this)
        root.addView(BankUi.appBar(this, "VaultBank"))
        root.addView(BankUi.margin(BankUi.text(this, "Install for offline work", 25f, BankUi.INK, true), 28))
        root.addView(BankUi.margin(BankUi.text(this,
            "The lab phone already runs VaultBank. This exports the same build and its challenge files, so you can analyse it on your own machine.", 14f, BankUi.MUTED), 7, 22))

        val card = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(BankUi.dp(this@DownloadsActivity, 18), BankUi.dp(this@DownloadsActivity, 16), BankUi.dp(this@DownloadsActivity, 18), BankUi.dp(this@DownloadsActivity, 16))
            background = BankUi.shape(BankUi.WHITE, BankUi.dp(this@DownloadsActivity, 6), BankUi.LINE)
        }
        card.addView(BankUi.sectionHeading(this, "Personal copy"))
        card.addView(BankUi.margin(BankUi.text(this,
            "Two files are written to this phone's Download folder: the app (vaultbank-debug.apk) and a zip of the files labs generated for you (lab-files.zip).", 13f, BankUi.INK), 10))
        val export = BankUi.primaryButton(this, "Export the files")
        card.addView(BankUi.margin(export, 14))
        status = BankUi.text(this, "", 13f, BankUi.MUTED, true)
        card.addView(BankUi.margin(status, 12))
        root.addView(card)

        root.addView(BankUi.margin(BankUi.text(this, "Move them to your machine", 17f, BankUi.INK, true), 26))
        root.addView(BankUi.margin(BankUi.text(this,
            "In the lab terminal, run the line below. With adb and jadx on your own machine the same two commands then pull and decompile it, ready for the static tasks.", 13f, BankUi.MUTED), 7, 8))
        root.addView(BankUi.margin(BankUi.text(this, "adb pull /sdcard/Download/vaultbank-debug.apk\nadb pull /sdcard/Download/lab-files.zip", 12f, BankUi.NAVY, true), 8))
        root.addView(BankUi.margin(BankUi.text(this,
            "A build you patch yourself, re-signed and installed, works the same as in the lab.", 13f, BankUi.MUTED), 12))
        setContentView(ScrollView(this).apply { addView(root) })

        export.setOnClickListener {
            export.isEnabled = false
            status.setTextColor(BankUi.BLUE)
            status.text = "Exporting"
            thread(name = "export") {
                val msg = exportFiles(this)
                runOnUiThread {
                    status.setTextColor(if (msg.startsWith("Exported")) BankUi.GREEN else BankUi.DANGER)
                    status.text = msg
                    export.isEnabled = true
                    Toast.makeText(this, msg, Toast.LENGTH_LONG).show()
                }
            }
        }
    }

    private fun exportFiles(context: Context): String {
      try {
        val source = File(applicationInfo.sourceDir) // the installed base.apk
        if (!source.isFile) return "The app file was not found."
        @Suppress("DEPRECATION")
        val download = File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS), "")
        if (!download.isDirectory) download.mkdirs()

        val apk = File(download, "vaultbank-debug.apk")
        source.copyTo(apk, overwrite = true)

        // Challenge files the lab planted (files/lab/...) travel with the copy.
        val lab = File(context.filesDir, "lab")
        val zip = File(download, "lab-files.zip")
        if (lab.isDirectory && lab.listFiles()?.isNotEmpty() == true) {
            java.util.zip.ZipOutputStream(zip.outputStream()).use { out ->
                lab.walkTopDown().filter { it.isFile }.forEach { f ->
                    out.putNextEntry(java.util.zip.ZipEntry(f.relativeTo(lab).path))
                    f.inputStream().use { it.copyTo(out) }
                    out.closeEntry()
                }
            }
        } else if (zip.exists()) {
            zip.delete()
        }
        return "Exported to Download. The adb pull lines above move them to your machine."
    } catch (e: Exception) {
        return "Export failed: ${e.javaClass.simpleName}"
    }
    }
}
