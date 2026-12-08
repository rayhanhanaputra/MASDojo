package org.masdojo.vaultbank

import android.os.Bundle
import android.util.TypedValue
import android.widget.LinearLayout
import android.widget.EditText
import android.widget.ScrollView
import android.content.Intent
import android.text.InputType
import android.view.ViewGroup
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
    private lateinit var ref: EditText

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val root = BankUi.page(this)
        root.addView(BankUi.appBar(this, "VaultBank"))
        root.addView(BankUi.margin(BankUi.text(this, "Payment orders", 25f, BankUi.INK, true), 28))
        root.addView(BankUi.margin(BankUi.text(this, "Standing and one-off payments from your everyday account.", 14f, BankUi.MUTED), 7, 6))

        // The app only ever loads orders from the list, so a reference typed by
        // hand is the only way to reach one that is not yours (the IDOR).
        val lookup = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        ref = EditText(this).apply {
            hint = "Order number"
            inputType = InputType.TYPE_CLASS_NUMBER
            setSingleLine(true)
            textSize = 15f
            minHeight = BankUi.dp(this@OrdersActivity, 46)
            setPadding(BankUi.dp(this@OrdersActivity, 12), 0, BankUi.dp(this@OrdersActivity, 12), 0)
            background = BankUi.shape(BankUi.WHITE, BankUi.dp(this@OrdersActivity, 6), BankUi.LINE)
        }
        val openRef = BankUi.action(this, "Open")
        lookup.addView(ref, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        lookup.addView(openRef, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
            leftMargin = BankUi.dp(this@OrdersActivity, 8)
        })
        root.addView(BankUi.margin(lookup, 12, 18))

        status = BankUi.text(this, "Loading your orders", 13f, BankUi.BLUE, true)
        root.addView(status)
        list = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        root.addView(BankUi.margin(list, 6))
        root.addView(BankUi.margin(BankUi.navBar(this, "Accounts"), 22))
        setContentView(ScrollView(this).apply { addView(root) })

        openRef.setOnClickListener { openTyped() }
        ref.setOnEditorActionListener { _, _, _ -> openTyped(); true }
        load()
    }

    private fun load() {
        val customer = StagingApi.customer(this)
        thread(name = "orders") {
            try {
                val t = StagingApi.signIn(customer)
                val orders = StagingApi.orders(t)
                runOnUiThread {
                    token = t
                    showOrders(orders)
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
        if (token == null) return
        startActivity(Intent(this, OrderDetailActivity::class.java).putExtra(OrderDetailActivity.ORDER_ID, id))
    }

    private fun openTyped() {
        val id = ref.text.toString().trim().toIntOrNull()
        if (id == null) {
            status.setTextColor(BankUi.DANGER)
            status.text = "Enter an order number."
            return
        }
        open(id)
    }

}
