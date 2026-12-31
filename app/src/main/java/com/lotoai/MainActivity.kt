package com.lotoai

import android.app.Activity
import android.content.Intent
import android.os.Bundle
import android.webkit.*
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import org.json.JSONObject
import java.util.concurrent.Executors

class MainActivity : Activity() {
    private lateinit var web: WebView
    private val io = Executors.newSingleThreadExecutor()
    private var csv = ""
    private val api by lazy {
        Python.getInstance().getModule("api").also {
            it.callAttr("init", filesDir.path, assets.open("seed.csv").bufferedReader().readText())
        }
    }

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        if (!Python.isStarted()) Python.start(AndroidPlatform(this))
        web = WebView(this)
        web.settings.javaScriptEnabled = true
        web.webChromeClient = WebChromeClient()
        web.addJavascriptInterface(Bridge(), "A")
        web.loadUrl("file:///android_asset/index.html")
        setContentView(web)
    }

    private fun js(code: String) = runOnUiThread { web.evaluateJavascript(code, null) }

    inner class Progress { fun on(p: Int) = js("pr.value=$p") }

    inner class Bridge {
        @JavascriptInterface fun call(id: Int, fn: String, args: String) {
            io.execute {
                val out = try { api.callAttr("call", fn, args, Progress()).toString() }
                          catch (e: Exception) { JSONObject().put("err", e.message).toString() }
                js("done($id,${JSONObject.quote(out)})")
            }
        }
        @JavascriptInterface fun pick() = startActivityForResult(
            Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*"), 1)
        @JavascriptInterface fun save(text: String) {
            csv = text
            startActivityForResult(Intent(Intent.ACTION_CREATE_DOCUMENT)
                .addCategory(Intent.CATEGORY_OPENABLE).setType("text/csv")
                .putExtra(Intent.EXTRA_TITLE, "kolonlarim.csv"), 2)
        }
    }

    override fun onActivityResult(req: Int, res: Int, data: Intent?) {
        val uri = data?.data ?: return
        if (res != RESULT_OK) return
        if (req == 1) contentResolver.openInputStream(uri)?.bufferedReader()?.use {
            js("imported(${JSONObject.quote(it.readText())})")
        } else contentResolver.openOutputStream(uri)?.use { it.write(csv.toByteArray()) }
    }
}
