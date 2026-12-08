package org.masdojo.vaultbank

import android.content.Context
import android.util.Log
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

/**
 * Client for VaultBank's staging API (the bundled vulnapi), tasks 27, 28 and 30.
 *
 * The staging host is a name, not an address: the lab proxy forwards it to the
 * service the learner's terminal sees at localhost:8091, and every call crosses
 * that proxy so it shows up in HTTP history.
 *
 * The customer is the learner's lab handle, planted in the sandbox when the lab
 * launches (files/lab/api_handle), so the app signs in as that learner.
 *
 * VULNERABILITIES live on the server: GET /orders/{id} never checks ownership
 * (IDOR, task 27), and the session token's `alg` header is trusted (task 28).
 */
internal object StagingApi {
    private const val TAG = "VaultBank-API"
    private const val BASE = "http://api-staging.vaultbank.example"
    private const val DEMO_HANDLE = "agent-0000000000"

    data class Order(val id: Int, val item: String, val total: String, val note: String = "")

    class ApiException(message: String) : Exception(message)

    fun customer(context: Context): String = LabData.read(context, "api_handle", DEMO_HANDLE)

    /** POST /login: a normal customer session token (role=user). */
    fun signIn(customer: String): String {
        val body = JSONObject().put("username", customer).put("password", "vaultbank-mobile").toString()
        val resp = call("POST", "/login", null, body)
        return JSONObject(resp).getString("access_token")
    }

    /** GET /orders: the customer's own payment orders. */
    fun orders(token: String): List<Order> {
        val arr = JSONArray(call("GET", "/orders", token))
        return (0 until arr.length()).map { i ->
            val o = arr.getJSONObject(i)
            Order(o.getInt("id"), o.optString("item"), o.optString("total"))
        }
    }

    /** GET /orders/{id}: one order in full. */
    fun order(token: String, id: Int): Order {
        val o = JSONObject(call("GET", "/orders/$id", token))
        return Order(o.getInt("id"), o.optString("item"), o.optString("total"), o.optString("note"))
    }

    private fun call(method: String, path: String, token: String?, body: String? = null): String {
        val conn = (URL(BASE + path).openConnection() as HttpURLConnection).apply {
            requestMethod = method
            connectTimeout = 5000
            readTimeout = 5000
            setRequestProperty("Accept", "application/json")
            setRequestProperty("X-Client", "vaultbank-android")
            if (token != null) setRequestProperty("Authorization", "Bearer $token")
            if (body != null) {
                doOutput = true
                setRequestProperty("Content-Type", "application/json")
            }
        }
        try {
            if (body != null) conn.outputStream.use { it.write(body.toByteArray()) }
            val code = conn.responseCode
            val text = (if (code in 200..299) conn.inputStream else conn.errorStream)
                ?.bufferedReader()?.use { it.readText() }.orEmpty()
            Log.i(TAG, "$method $path -> $code")
            if (code !in 200..299) throw ApiException("The service answered $code.")
            return text
        } catch (e: ApiException) {
            throw e
        } catch (e: Exception) {
            Log.w(TAG, "$method $path failed: ${e.javaClass.simpleName}")
            throw ApiException("The service could not be reached.")
        } finally {
            conn.disconnect()
        }
    }
}
