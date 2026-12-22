package dev.board.app.data

import android.util.Log
import dev.board.app.BuildConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONException
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

data class User(val username: String)

data class Session(val user: User, val token: String)

data class PostSummary(
    val id: Long,
    val title: String,
    val author: String,
    val createdAt: String,
    val commentCount: Int,
)

data class PostPage(val items: List<PostSummary>, val page: Int, val size: Int, val total: Int)

data class Comment(
    val id: Long,
    val postId: Long,
    val body: String,
    val author: String,
    val createdAt: String,
)

data class PostDetail(
    val id: Long,
    val title: String,
    val description: String,
    val githubUrl: String,
    val demoUrl: String,
    val deployUrl: String,
    val author: String,
    val createdAt: String,
    val updatedAt: String?,
    val comments: List<Comment>,
    val commentCount: Int,
)

/** 글 작성·수정 폼 값. 키는 API 필드 이름과 같다. */
data class PostInput(
    val title: String,
    val description: String,
    val githubUrl: String,
    val demoUrl: String,
    val deployUrl: String,
) {
    fun toJson(): JSONObject = JSONObject()
        .put("title", title)
        .put("description", description)
        .put("github_url", githubUrl)
        .put("demo_url", demoUrl)
        .put("deploy_url", deployUrl)
}

/**
 * API 오류. [message]는 서버가 준 한국어 문장(error.message)이라 그대로 보여 준다.
 * hint는 개발자용이라 받지 않는다.
 */
class ApiException(
    val status: Int,
    val code: String,
    override val message: String,
    val field: String? = null,
) : Exception(message) {
    val isUnauthorized: Boolean get() = status == 401
}

/** HttpURLConnection + org.json으로 board-api를 부른다. 모든 호출은 IO 디스패처에서 돈다. */
class BoardApi(private val baseUrl: String = BuildConfig.API_BASE_URL) {

    suspend fun register(username: String, password: String): Session =
        session(request("POST", "/api/auth/register", body = credentials(username, password)))

    suspend fun login(username: String, password: String): Session =
        session(request("POST", "/api/auth/login", body = credentials(username, password)))

    suspend fun logout(token: String) {
        request("POST", "/api/auth/logout", token = token)
    }

    suspend fun listPosts(query: String, page: Int, size: Int = PAGE_SIZE): PostPage {
        val q = URLEncoder.encode(query, "UTF-8")
        val json = request("GET", "/api/posts?q=$q&page=$page&size=$size")!!
        val items = json.getJSONArray("items").map { o ->
            PostSummary(
                id = o.getLong("id"),
                title = o.getString("title"),
                author = o.getString("author"),
                createdAt = o.getString("created_at"),
                commentCount = o.optInt("comment_count", 0),
            )
        }
        return PostPage(items, json.getInt("page"), json.getInt("size"), json.getInt("total"))
    }

    suspend fun getPost(id: Long): PostDetail = postDetail(request("GET", "/api/posts/$id")!!)

    suspend fun createPost(token: String, input: PostInput): Long =
        request("POST", "/api/posts", token = token, body = input.toJson())!!.getLong("id")

    suspend fun updatePost(token: String, id: Long, input: PostInput): Long =
        request("PATCH", "/api/posts/$id", token = token, body = input.toJson())!!.getLong("id")

    suspend fun deletePost(token: String, id: Long) {
        request("DELETE", "/api/posts/$id", token = token)
    }

    suspend fun addComment(token: String, postId: Long, body: String) {
        request("POST", "/api/posts/$postId/comments", token = token, body = JSONObject().put("body", body))
    }

    suspend fun deleteComment(token: String, id: Long) {
        request("DELETE", "/api/comments/$id", token = token)
    }

    private fun credentials(username: String, password: String) =
        JSONObject().put("username", username).put("password", password)

    private fun session(json: JSONObject?): Session {
        val o = json!!
        return Session(User(o.getJSONObject("user").getString("username")), o.getString("token"))
    }

    private fun postDetail(o: JSONObject) = PostDetail(
        id = o.getLong("id"),
        title = o.getString("title"),
        description = o.getString("description"),
        githubUrl = o.getString("github_url"),
        demoUrl = o.getString("demo_url"),
        deployUrl = o.getString("deploy_url"),
        author = o.getString("author"),
        createdAt = o.getString("created_at"),
        updatedAt = if (o.isNull("updated_at")) null else o.getString("updated_at"),
        comments = o.optJSONArray("comments")?.map { c ->
            Comment(
                id = c.getLong("id"),
                postId = c.getLong("post_id"),
                body = c.getString("body"),
                author = c.getString("author"),
                createdAt = c.getString("created_at"),
            )
        } ?: emptyList(),
        commentCount = o.optInt("comment_count", 0),
    )

    /** 요청을 보내고 JSON 본문(없으면 null)을 돌려준다. 2xx가 아니면 [ApiException]. */
    private suspend fun request(
        method: String,
        path: String,
        token: String? = null,
        body: JSONObject? = null,
    ): JSONObject? = withContext(Dispatchers.IO) {
        val conn = try {
            (URL(baseUrl + path).openConnection() as HttpURLConnection)
        } catch (e: IOException) {
            throw networkError(e)
        }
        try {
            // Android의 HttpURLConnection(OkHttp 기반)은 PATCH를 지원한다.
            conn.requestMethod = method
            conn.connectTimeout = 10_000
            conn.readTimeout = 15_000
            conn.setRequestProperty("Accept", "application/json")
            if (token != null) conn.setRequestProperty("Authorization", "Bearer $token")
            if (body != null) {
                conn.doOutput = true
                conn.setRequestProperty("Content-Type", "application/json; charset=utf-8")
                conn.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
            }
            val status = conn.responseCode
            val stream = if (status in 200..299) conn.inputStream else conn.errorStream
            val text = stream?.use { it.readBytes().toString(Charsets.UTF_8) }.orEmpty()
            if (status in 200..299) {
                if (text.isBlank()) null else JSONObject(text)
            } else {
                throw parseError(status, text)
            }
        } catch (e: ApiException) {
            throw e
        } catch (e: IOException) {
            throw networkError(e)
        } catch (e: JSONException) {
            throw ApiException(0, "bad_response", "서버 응답을 읽지 못했습니다.")
        } finally {
            conn.disconnect()
        }
    }

    private fun parseError(status: Int, text: String): ApiException {
        val err = try {
            JSONObject(text).optJSONObject("error")
        } catch (e: JSONException) {
            null
        }
        if (err == null) return ApiException(status, "http_$status", "요청을 처리하지 못했습니다. (HTTP $status)")
        return ApiException(
            status = status,
            code = err.optString("code", "error"),
            message = err.optString("message", "요청을 처리하지 못했습니다."),
            field = if (err.isNull("field")) null else err.optString("field"),
        )
    }

    private fun networkError(cause: IOException): ApiException {
        Log.w(TAG, "network error", cause)
        return ApiException(0, "network", "서버에 연결할 수 없습니다. board-api가 켜져 있는지 확인하세요.")
    }

    companion object {
        const val PAGE_SIZE = 20
        private const val TAG = "BoardApi"
    }
}

private inline fun <T> JSONArray.map(transform: (JSONObject) -> T): List<T> =
    (0 until length()).map { transform(getJSONObject(it)) }
