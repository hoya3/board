package dev.board.app.ui

import android.os.Build
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.dynamicDarkColorScheme
import androidx.compose.material3.dynamicLightColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext

private val Light = lightColorScheme(
    primary = Color(0xFF2F5DA8),
    secondary = Color(0xFF565F71),
    tertiary = Color(0xFF6F5675),
)

private val Dark = darkColorScheme(
    primary = Color(0xFFAAC7FF),
    secondary = Color(0xFFBEC6DC),
    tertiary = Color(0xFFDCBCE1),
)

/** 시스템 라이트·다크 설정을 따른다. Android 12+는 배경화면 색(dynamic color)을 쓴다. */
@Composable
fun BoardTheme(content: @Composable () -> Unit) {
    val dark = isSystemInDarkTheme()
    val context = LocalContext.current
    val scheme = when {
        Build.VERSION.SDK_INT >= Build.VERSION_CODES.S ->
            if (dark) dynamicDarkColorScheme(context) else dynamicLightColorScheme(context)
        dark -> Dark
        else -> Light
    }
    MaterialTheme(colorScheme = scheme, content = content)
}
