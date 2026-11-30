package org.masdojo.vaultbank

import android.content.Context
import java.io.File

/**
 * Per-learner lab values.
 *
 * When MASDojo launches a lab it plants this learner's challenge values into
 * the app sandbox (files/lab/<name>). The app serves those instead of the
 * values compiled into the shared APK, so every learner pulls their own value
 * off the device, and the one in the public APK doesn't solve anyone's task.
 */
internal object LabData {
    fun read(context: Context, name: String, fallback: String): String =
        try {
            File(context.filesDir, "lab/$name").takeIf { it.isFile }?.readText()?.trim()
                ?.takeIf { it.isNotEmpty() } ?: fallback
        } catch (e: Exception) {
            fallback
        }
}
