package io.lifecanvas.wearables
import java.net.URL
import javax.net.ssl.HttpsURLConnection
import org.json.JSONObject
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

class CanvasApi(private val base: String, private val token: String) {
    private fun connection(path: String): HttpsURLConnection {
        require(token.length >= 32)
        val url = URL(base.trimEnd('/') + path)
        require(url.protocol == "https" && url.userInfo == null && url.host.isNotBlank())
        return (url.openConnection() as HttpsURLConnection).apply {
            instanceFollowRedirects = false
            connectTimeout = 10000; readTimeout = 45000
            requestMethod = "POST"; doOutput = true
            setRequestProperty("Authorization", "Bearer $token")
            setRequestProperty("Accept", "application/json")
        }
    }
    private fun post(path: String, bytes: ByteArray, type: String, media: Boolean): JSONObject {
        val c = connection(path)
        try {
            c.setRequestProperty("Content-Type", type)
            if (media) c.setRequestProperty("X-Media-Consent", "yes")
            c.setFixedLengthStreamingMode(bytes.size)
            c.outputStream.use { it.write(bytes) }
            if (c.responseCode !in 200..299) error("Server rejected request: HTTP " + c.responseCode)
            val result = c.inputStream.use { input ->
                val buffer = java.io.ByteArrayOutputStream()
                val chunk = ByteArray(8192)
                while (true) {
                    val n = input.read(chunk); if (n == -1) break
                    if (buffer.size() + n > 1024 * 1024) error("Response too large")
                    buffer.write(chunk, 0, n)
                }
                buffer.toString("UTF-8")
            }
            return JSONObject(result)
        } finally { c.disconnect() }
    }
    suspend fun upload(jpeg: ByteArray): String = withContext(Dispatchers.IO) {
        require(jpeg.size in 1..10*1024*1024)
        post("/v1/wearables/photos",jpeg,"image/jpeg",true).getString("id")
    }
    suspend fun describe(id: String, prompt: String): String = withContext(Dispatchers.IO) {
        require(id.matches(Regex("[0-9a-f-]{36}")))
        val body = JSONObject().put("prompt",prompt).put("consent",true)
        post("/v1/muse/images/$id/describe",body.toString().toByteArray(),"application/json",false).getString("description")
    }
    suspend fun remember(id: String, title: String, note: String): String = withContext(Dispatchers.IO) {
        require(id.matches(Regex("[0-9a-f-]{36}")))
        val body=JSONObject().put("title",title).put("note",note).put("consent",true)
        post("/v1/wearables/photos/$id/remember",body.toString().toByteArray(),"application/json",false).getString("id")
    }
}
