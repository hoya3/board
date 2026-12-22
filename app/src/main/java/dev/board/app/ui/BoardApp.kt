package dev.board.app.ui

import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewmodel.compose.viewModel

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun BoardApp(vm: BoardViewModel = viewModel()) {
    val screen = vm.current
    val snackbarHost = remember { SnackbarHostState() }
    var askLogin by remember { mutableStateOf(false) }

    BackHandler(enabled = vm.stack.size > 1) { vm.back() }

    // Android 17(API 37)+는 10.0.2.2 같은 사설망 주소에 연결하려면 로컬 네트워크 권한이 필요하다.
    val context = LocalContext.current
    val permissionLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        vm.start(localNetworkDenied = !granted)
    }
    LaunchedEffect(Unit) {
        if (needsLocalNetworkPermission(context)) permissionLauncher.launch(LOCAL_NETWORK) else vm.start()
    }

    LaunchedEffect(vm.snackbar) {
        vm.snackbar?.let {
            vm.snackbar = null
            snackbarHost.showSnackbar(it)
        }
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    Text(
                        text = when (screen) {
                            Screen.List -> "서비스 소개 게시판"
                            is Screen.Detail -> "소개 글"
                            is Screen.Form -> if (screen.editId == null) "서비스 소개하기" else "글 고치기"
                            is Screen.Auth -> if (screen.register) "회원가입" else "로그인"
                        },
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                },
                navigationIcon = {
                    if (vm.stack.size > 1) {
                        IconButton(onClick = { vm.back() }) {
                            Icon(AppIcons.Back, contentDescription = "뒤로")
                        }
                    }
                },
                actions = {
                    if (screen == Screen.List) {
                        IconButton(onClick = { vm.refreshList() }) {
                            Icon(AppIcons.Refresh, contentDescription = "새로고침")
                        }
                    }
                    if (screen !is Screen.Auth) AccountActions(vm)
                },
            )
        },
        floatingActionButton = {
            if (screen == Screen.List) {
                ExtendedFloatingActionButton(
                    onClick = { if (vm.loggedIn) vm.openNewPost() else askLogin = true },
                    icon = { Icon(AppIcons.Add, contentDescription = null) },
                    text = { Text("서비스 소개하기") },
                )
            }
        },
        snackbarHost = { SnackbarHost(snackbarHost) },
    ) { padding ->
        val modifier = Modifier.padding(padding)
        when (screen) {
            Screen.List -> ListScreen(vm, modifier)
            is Screen.Detail -> DetailScreen(vm, screen.id, modifier)
            is Screen.Form -> FormScreen(vm, screen.editId, modifier)
            is Screen.Auth -> AuthScreen(vm, screen.register, modifier)
        }
    }

    if (askLogin) {
        AlertDialog(
            onDismissRequest = { askLogin = false },
            title = { Text("로그인이 필요합니다") },
            text = { Text("서비스를 소개하려면 먼저 로그인하세요.") },
            confirmButton = {
                TextButton(onClick = { askLogin = false; vm.openLogin() }) { Text("로그인") }
            },
            dismissButton = {
                TextButton(onClick = { askLogin = false }) { Text("취소") }
            },
        )
    }
}

private const val LOCAL_NETWORK = "android.permission.ACCESS_LOCAL_NETWORK"

private fun needsLocalNetworkPermission(context: Context): Boolean =
    Build.VERSION.SDK_INT >= 37 &&
        context.checkSelfPermission(LOCAL_NETWORK) != PackageManager.PERMISSION_GRANTED

/** 상단 바 오른쪽: 로그인 상태와 로그인·로그아웃 버튼. */
@Composable
private fun AccountActions(vm: BoardViewModel) {
    val name = vm.username
    if (name == null) {
        TextButton(onClick = { vm.openLogin() }) { Text("로그인") }
    } else {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                text = "${name}님",
                style = MaterialTheme.typography.labelLarge,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.widthIn(max = 96.dp),
            )
            TextButton(onClick = { vm.logout() }) { Text("로그아웃") }
        }
    }
}
