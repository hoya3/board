package dev.board.app.ui

import android.app.Application
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import dev.board.app.data.ApiException
import dev.board.app.data.BoardApi
import dev.board.app.data.PostDetail
import dev.board.app.data.PostInput
import dev.board.app.data.PostSummary
import dev.board.app.data.TokenStore
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch

/** 화면 이동은 이 스택으로만 한다(내비게이션 라이브러리 없음). */
sealed interface Screen {
    data object List : Screen
    data class Detail(val id: Long) : Screen
    /** editId가 null이면 새 글. */
    data class Form(val editId: Long?) : Screen
    data class Auth(val register: Boolean) : Screen
}

class ListState {
    var query by mutableStateOf("")
    val items = mutableStateListOf<PostSummary>()
    var page by mutableStateOf(0)
    var total by mutableStateOf(0)
    // 첫 목록을 불러오기 전에는 빈 목록 문구 대신 로딩 표시를 보여 준다.
    var loading by mutableStateOf(true)
    var refreshing by mutableStateOf(false)
    var error by mutableStateOf<String?>(null)
    /** 마지막으로 불러온 검색어(빈 목록 문구에 쓴다). */
    var loadedQuery by mutableStateOf("")
    val hasMore: Boolean get() = items.size < total
}

class DetailState {
    var post by mutableStateOf<PostDetail?>(null)
    var loading by mutableStateOf(false)
    var error by mutableStateOf<String?>(null)
    var commentText by mutableStateOf("")
    var commentError by mutableStateOf<String?>(null)
    var busy by mutableStateOf(false)
}

class FormState {
    var title by mutableStateOf("")
    var description by mutableStateOf("")
    var githubUrl by mutableStateOf("")
    var demoUrl by mutableStateOf("")
    var deployUrl by mutableStateOf("")
    /** API 필드 이름 → 오류 문장 */
    var fieldErrors by mutableStateOf<Map<String, String>>(emptyMap())
    var message by mutableStateOf<String?>(null)
    var submitting by mutableStateOf(false)
    var loading by mutableStateOf(false)

    fun input() = PostInput(title, description, githubUrl, demoUrl, deployUrl)
}

class AuthState {
    var username by mutableStateOf("")
    var password by mutableStateOf("")
    var usernameError by mutableStateOf<String?>(null)
    var passwordError by mutableStateOf<String?>(null)
    var message by mutableStateOf<String?>(null)
    var submitting by mutableStateOf(false)
}

class BoardViewModel(app: Application) : AndroidViewModel(app) {
    private val api = BoardApi()
    private val store = TokenStore(app)

    val stack = mutableStateListOf<Screen>(Screen.List)
    val current: Screen get() = stack.last()

    var username by mutableStateOf(store.username.takeIf { store.token != null })
        private set
    val loggedIn: Boolean get() = username != null

    /** 스낵바로 한 번 보여 줄 문장. */
    var snackbar by mutableStateOf<String?>(null)

    val list = ListState()
    val detail = DetailState()
    val form = FormState()
    val auth = AuthState()
    /** 로그인 화면 위에 보여 줄 안내(예: 다시 로그인하세요). */
    var authNotice by mutableStateOf<String?>(null)

    private var listJob: Job? = null
    private var listDirty = false
    private var started = false

    /**
     * 첫 목록을 불러온다. Android 17+에서는 로컬 네트워크 권한 요청이 끝난 뒤 부른다.
     * 권한을 거부하면 연결이 막히므로 바로 안내 문구를 보여 준다.
     */
    fun start(localNetworkDenied: Boolean = false) {
        if (started) return
        started = true
        if (localNetworkDenied) {
            list.loading = false
            list.error = "로컬 네트워크 권한이 없어 PC의 board-api에 연결할 수 없습니다. " +
                "설정 > 앱 > 권한에서 ‘근처 기기’(로컬 네트워크)를 허용한 뒤 다시 시도하세요."
        } else {
            refreshList()
        }
    }

    // --- 이동 ---

    fun back(): Boolean {
        if (stack.size <= 1) return false
        stack.removeAt(stack.lastIndex)
        onEnter(current)
        return true
    }

    private fun push(screen: Screen) {
        stack.add(screen)
        onEnter(screen)
    }

    private fun replaceTop(screen: Screen) {
        stack[stack.lastIndex] = screen
        onEnter(screen)
    }

    private fun onEnter(screen: Screen) {
        when (screen) {
            Screen.List -> if (listDirty) refreshList()
            is Screen.Detail -> if (detail.post?.id != screen.id) loadDetail(screen.id)
            else -> Unit
        }
    }

    fun openDetail(id: Long) {
        detail.post = null
        detail.commentText = ""
        detail.commentError = null
        push(Screen.Detail(id))
    }

    fun openLogin(register: Boolean = false, notice: String? = null) {
        auth.password = ""
        auth.usernameError = null
        auth.passwordError = null
        auth.message = null
        authNotice = notice
        if (current is Screen.Auth) replaceTop(Screen.Auth(register)) else push(Screen.Auth(register))
    }

    fun openNewPost() {
        form.title = ""; form.description = ""; form.githubUrl = ""; form.demoUrl = ""; form.deployUrl = ""
        form.fieldErrors = emptyMap(); form.message = null
        push(Screen.Form(null))
    }

    fun openEdit(post: PostDetail) {
        form.title = post.title; form.description = post.description
        form.githubUrl = post.githubUrl; form.demoUrl = post.demoUrl; form.deployUrl = post.deployUrl
        form.fieldErrors = emptyMap(); form.message = null
        push(Screen.Form(post.id))
    }

    // --- 인증 ---

    fun submitAuth(register: Boolean) {
        val name = auth.username.trim()
        val pw = auth.password
        auth.usernameError = when {
            name.isEmpty() -> "아이디를 입력하세요."
            name.length > 20 -> "아이디는 20자 이하입니다."
            !USERNAME_RE.matches(name) -> "아이디는 한글·영문·숫자·_·-만 쓸 수 있습니다."
            else -> null
        }
        auth.passwordError = when {
            pw.isEmpty() -> "비밀번호를 입력하세요."
            register && pw.length < 8 -> "비밀번호는 8자 이상입니다."
            pw.length > 128 -> "비밀번호는 128자 이하입니다."
            else -> null
        }
        auth.message = null
        if (auth.usernameError != null || auth.passwordError != null) return
        auth.submitting = true
        viewModelScope.launch {
            try {
                val session = if (register) api.register(name, pw) else api.login(name, pw)
                store.save(session)
                username = session.user.username
                auth.password = ""
                authNotice = null
                snackbar = "${session.user.username}님, 환영합니다."
                back()
            } catch (e: ApiException) {
                when (e.field) {
                    "username" -> auth.usernameError = e.message
                    "password" -> auth.passwordError = e.message
                    else -> auth.message = e.message
                }
            } finally {
                auth.submitting = false
            }
        }
    }

    fun logout() {
        val token = store.token
        store.clear()
        username = null
        snackbar = "로그아웃했습니다."
        if (token != null) {
            // 서버 토큰도 지운다. 실패해도 이 기기에서는 이미 로그아웃 상태다.
            viewModelScope.launch { runCatching { api.logout(token) } }
        }
    }

    /** 쓰기 요청에서 401을 받으면 토큰을 지우고 로그인 화면으로 보낸다. */
    private fun handleWriteError(e: ApiException, show: (String) -> Unit) {
        if (e.isUnauthorized) {
            store.clear()
            username = null
            openLogin(notice = e.message + " 다시 로그인하세요.")
        } else {
            show(e.message)
        }
    }

    private inline fun withToken(block: (String) -> Unit) {
        val token = store.token
        if (token == null) {
            username = null
            openLogin(notice = "로그인이 필요합니다.")
        } else {
            block(token)
        }
    }

    // --- 목록 ---

    fun refreshList(pull: Boolean = false) {
        listJob?.cancel()
        listDirty = false
        list.error = null
        if (pull) list.refreshing = true else list.loading = true
        val query = list.query.trim()
        listJob = viewModelScope.launch {
            try {
                val page = api.listPosts(query, 1)
                list.items.clear()
                list.items.addAll(page.items)
                list.page = 1
                list.total = page.total
                list.loadedQuery = query
            } catch (e: ApiException) {
                list.error = e.message
            } finally {
                list.loading = false
                list.refreshing = false
            }
        }
    }

    fun loadMore() {
        if (list.loading || !list.hasMore) return
        list.loading = true
        val next = list.page + 1
        listJob = viewModelScope.launch {
            try {
                val page = api.listPosts(list.loadedQuery, next)
                val known = list.items.map { it.id }.toSet()
                list.items.addAll(page.items.filter { it.id !in known })
                list.page = next
                list.total = page.total
            } catch (e: ApiException) {
                snackbar = e.message
            } finally {
                list.loading = false
            }
        }
    }

    // --- 상세 ---

    fun loadDetail(id: Long) {
        detail.loading = true
        detail.error = null
        viewModelScope.launch {
            try {
                detail.post = api.getPost(id)
            } catch (e: ApiException) {
                detail.error = e.message
            } finally {
                detail.loading = false
            }
        }
    }

    fun addComment() {
        val post = detail.post ?: return
        val body = detail.commentText.trim()
        if (body.isEmpty()) {
            detail.commentError = "댓글 내용을 입력하세요."
            return
        }
        detail.commentError = null
        withToken { token ->
            detail.busy = true
            viewModelScope.launch {
                try {
                    api.addComment(token, post.id, body)
                    detail.commentText = ""
                    detail.post = api.getPost(post.id)
                    listDirty = true
                } catch (e: ApiException) {
                    handleWriteError(e) { detail.commentError = it }
                } finally {
                    detail.busy = false
                }
            }
        }
    }

    fun deleteComment(commentId: Long) {
        val post = detail.post ?: return
        withToken { token ->
            detail.busy = true
            viewModelScope.launch {
                try {
                    api.deleteComment(token, commentId)
                    detail.post = api.getPost(post.id)
                    listDirty = true
                    snackbar = "댓글을 삭제했습니다."
                } catch (e: ApiException) {
                    handleWriteError(e) { snackbar = it }
                } finally {
                    detail.busy = false
                }
            }
        }
    }

    fun deletePost() {
        val post = detail.post ?: return
        withToken { token ->
            detail.busy = true
            viewModelScope.launch {
                try {
                    api.deletePost(token, post.id)
                    detail.post = null
                    listDirty = true
                    snackbar = "글을 삭제했습니다."
                    stack.removeAll { it is Screen.Detail && it.id == post.id }
                    if (stack.isEmpty()) stack.add(Screen.List)
                    onEnter(current)
                } catch (e: ApiException) {
                    handleWriteError(e) { snackbar = it }
                } finally {
                    detail.busy = false
                }
            }
        }
    }

    // --- 작성·수정 ---

    fun submitForm(editId: Long?) {
        val required = mapOf(
            "title" to form.title, "description" to form.description, "github_url" to form.githubUrl,
            "demo_url" to form.demoUrl, "deploy_url" to form.deployUrl,
        )
        val missing = required.filterValues { it.isBlank() }.mapValues { "필수 항목입니다." }
        form.fieldErrors = missing
        form.message = null
        if (missing.isNotEmpty()) return
        withToken { token ->
            form.submitting = true
            viewModelScope.launch {
                try {
                    val input = form.input()
                    val id = if (editId == null) api.createPost(token, input) else api.updatePost(token, editId, input)
                    listDirty = true
                    snackbar = if (editId == null) "글을 올렸습니다." else "글을 고쳤습니다."
                    detail.post = null
                    if (editId == null) {
                        replaceTop(Screen.Detail(id))
                    } else {
                        back()
                        if (current !is Screen.Detail) push(Screen.Detail(id))
                    }
                } catch (e: ApiException) {
                    handleWriteError(e) { msg ->
                        val field = e.field
                        if (field != null && field in required.keys) {
                            form.fieldErrors = mapOf(field to msg)
                        } else {
                            form.message = msg
                        }
                    }
                } finally {
                    form.submitting = false
                }
            }
        }
    }

    private companion object {
        val USERNAME_RE = Regex("^[0-9A-Za-z가-힣_-]+$")
    }
}
