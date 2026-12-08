package org.masdojo.vaultbank

import android.os.Bundle
import android.widget.ScrollView
import androidx.appcompat.app.AppCompatActivity
import kotlin.concurrent.thread

/**
 * One order, in full, from the staging API (GET /orders/{id}).
 *
 * Opened from the list, or from an order number typed by hand. The typed path is
 * the IDOR surface for task 27: the app's own list never contains a foreign id.
 * The screen signs in itself, so it also opens straight from the launcher deep
 * link the lab uses.
 */
class OrderDetailActivity : AppCompatActivity() {
    companion object {
        const val ORDER_ID = "order_id"
    }

    private lateinit var body: android.widget.LinearLayout

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val root = BankUi.page(this)
        root.addView(BankUi.appBar(this, "VaultBank"))
        root.addView(BankUi.margin(BankUi.text(this, "Order details", 25f, BankUi.INK, true), 28))
        body = android.widget.LinearLayout(this).apply { orientation = android.widget.LinearLayout.VERTICAL }
        root.addView(BankUi.margin(body, 14))
        setContentView(ScrollView(this).apply { addView(root) })

        val id = intent.getIntExtra(ORDER_ID, -1)
        if (id <= 0) {
            body.addView(BankUi.text(this, "No order number was given.", 14f, BankUi.DANGER))
            return
        }
        val customer = StagingApi.customer(this)
        thread(name = "order") {
            try {
                val token = StagingApi.signIn(customer)
                val o = StagingApi.order(token, id)
                runOnUiThread { show(o) }
            } catch (e: StagingApi.ApiException) {
                runOnUiThread {
                    body.addView(BankUi.text(this, "Order $id could not be loaded. ${e.message}", 14f, BankUi.DANGER))
                }
            }
        }
    }

    private fun show(o: StagingApi.Order) {
        body.addView(BankUi.text(this, o.item, 18f, BankUi.INK, true))
        body.addView(BankUi.margin(BankUi.text(this, "\$${o.total}", 24f, BankUi.NAVY, true), 6))
        body.addView(BankUi.margin(BankUi.text(this, "Order ${o.id}", 13f, BankUi.MUTED), 4))
        if (o.note.isNotBlank()) {
            body.addView(BankUi.margin(BankUi.text(this, "Reference", 13f, BankUi.MUTED, true), 16))
            body.addView(BankUi.margin(BankUi.text(this, o.note, 14f, BankUi.INK), 4))
        }
    }
}
