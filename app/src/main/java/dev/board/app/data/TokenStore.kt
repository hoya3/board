package dev.board.app.data

import android.content.Context

/** 로그인 토큰과 아이디를 앱 전용 SharedPreferences에 보관한다. */
class TokenStore(context: Context) {
    private val prefs = context.getSharedPreferences("board_session", Context.MODE_PRIVATE)

    val token: String? get() = prefs.getString(KEY_TOKEN, null)
    val username: String? get() = prefs.getString(KEY_USERNAME, null)

    fun save(session: Session) {
        prefs.edit()
            .putString(KEY_TOKEN, session.token)
            .putString(KEY_USERNAME, session.user.username)
            .apply()
    }

    fun clear() {
        prefs.edit().clear().apply()
    }

    private companion object {
        const val KEY_TOKEN = "token"
        const val KEY_USERNAME = "username"
    }
}
