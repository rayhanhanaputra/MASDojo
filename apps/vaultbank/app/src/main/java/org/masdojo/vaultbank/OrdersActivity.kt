package org.masdojo.vaultbank

import android.os.Bundle
import android.util.TypedValue
import android.widget.LinearLayout
import android.widget.ScrollView
import androidx.appcompat.app.AppCompatActivity
import kotlin.concurrent.thread

/**
 * Payment orders, loaded live from the staging API.
 *
 * On open it signs in as the customer, lists their orders (GET /orders) and
 * loads the first one in full (GET /orders/{id}). Those requests, with the
 * session token in the Authorization header, are what the learner captures in
 * the lab proxy and replays in Repeater (tasks 27, 28 and 30).
 */
class OrdersActivity : AppCompatActivity() {
    private var token: String? = null
    private lateinit var status: android.widget.TextView
    private lateinit var list: LinearLayout
    private lateinit var detail: LinearLayout

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val root = BankUi.page(this)
        root.addView(BankUi.appBar(this, "VaultBank"))
        root.addView(BankUi.margin(BankUi.text(this, "Payment orders", 25f, BankUi.INK, true), 28))
        root.addView(BankUi.margin(BankUi.text(this, "Standing and one-off payments from your everyday account.", 14f, BankUi.MUTED), 7, 18))

        status = BankUi.text(this, "Loading your orders", 13f, BankUi.BLUE, true)
        root.addView(status)
        list = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        root.addView(BankUi.margin(list, 6))
        detail = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        root.addView(BankUi.margin(detail, 18))
        root.addView(BankUi.margin(BankUi.navBar(this, "Accounts"), 22))
        setContentView(ScrollView(this).apply { addView(root) })

        load()
    }

    private fun load() {
        val customer = StagingApi.customer(this)
        thread(name = "orders") {
            try {
                val t = StagingApi.signIn(customer)
                val orders = StagingApi.orders(t)
                val first = orders.firstOrNull()?.let { StagingApi.order(t, it.id) }
                runOnUiThread {
                    token = t
                    showOrders(orders)
                    first?.let(::showDetail)
                }
            } catch (e: StagingApi.ApiException) {
                runOnUiThread {
                    status.setTextColor(BankUi.DANGER)
                    status.text = "Orders are unavailable right now. ${e.message}"
                }
            }
        }
    }

    private fun showOrders(orders: List<StagingApi.Order>) {
        status.text = if (orders.isEmpty()) "You have no payment orders." else ""
        list.removeAllViews()
        val ripple = TypedValue().also { theme.resolveAttribute(android.R.attr.selectableItemBackground, it, true) }
        orders.forEachIndexed { i, o ->
            if (i > 0) list.addView(BankUi.divider(this))
            val row = BankUi.transaction(this, o.item, "Order ${o.id}", "-\$${o.total}").apply {
                isClickable = true
                setBackgroundResource(ripple.resourceId)
                contentDescription = "${o.item}, ${o.total} dollars. Show details"
                setOnClickListener { open(o.id) }
            }
            list.addView(row)
        }
    }

    private fun open(id: Int) {
        val t = token ?: return
        thread(name = "order") {
            try {
                val o = StagingApi.order(t, id)
                runOnUiThread { showDetail(o) }
            } catch (e: StagingApi.ApiException) {
                runOnUiThread {
                    status.setTextColor(BankUi.DANGER)
                    status.text = "That order could not be loaded. ${e.message}"
                }
            }
        }
    }

    private fun showDetail(o: StagingApi.Order) {
        detail.removeAllViews()
        detail.addView(BankUi.sectionHeading(this, "Order details"))
        detail.addView(BankUi.margin(BankUi.text(this, o.item, 17f, BankUi.INK, true), 12))
        detail.addView(BankUi.margin(BankUi.text(this, "\$${o.total}", 22f, BankUi.NAVY, true), 4))
        detail.addView(BankUi.margin(BankUi.text(this, "Order ${o.id}", 13f, BankUi.MUTED), 4))
        if (o.note.isNotBlank()) {
            detail.addView(BankUi.margin(BankUi.text(this, "Reference", 13f, BankUi.MUTED, true), 14))
            detail.addView(BankUi.margin(BankUi.text(this, o.note, 14f, BankUi.INK), 4))
        }
    }
}
