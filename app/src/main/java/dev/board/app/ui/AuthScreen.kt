package dev.board.app.ui

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp

@Composable
fun AuthScreen(vm: BoardViewModel, register: Boolean, modifier: Modifier = Modifier) {
    val a = vm.auth
    Column(
        modifier
            .fillMaxSize()
            .imePadding()
            .verticalScroll(rememberScrollState())
            .padding(24.dp),
    ) {
        vm.authNotice?.let {
            Text(it, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodyMedium)
            Spacer(Modifier.height(12.dp))
        }
        Text(
            if (register) "아이디와 비밀번호를 정해 가입하세요." else "글과 댓글을 쓰려면 로그인하세요.",
            style = MaterialTheme.typography.bodyLarge,
        )
        Spacer(Modifier.height(16.dp))
        OutlinedTextField(
            value = a.username,
            onValueChange = { a.username = it.take(20); a.usernameError = null },
            label = { Text("아이디") },
            isError = a.usernameError != null,
            supportingText = { Text(a.usernameError ?: "1~20자, 한글·영문·숫자·_·-") },
            singleLine = true,
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Next),
            modifier = Modifier.fillMaxWidth(),
        )
        OutlinedTextField(
            value = a.password,
            onValueChange = { a.password = it.take(128); a.passwordError = null },
            label = { Text("비밀번호") },
            isError = a.passwordError != null,
            supportingText = { Text(a.passwordError ?: "8~128자") },
            singleLine = true,
            visualTransformation = PasswordVisualTransformation(),
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password, imeAction = ImeAction.Done),
            keyboardActions = KeyboardActions(onDone = { vm.submitAuth(register) }),
            modifier = Modifier.fillMaxWidth(),
        )
        a.message?.let {
            Text(it, color = MaterialTheme.colorScheme.error, modifier = Modifier.padding(vertical = 8.dp))
        }
        Spacer(Modifier.height(8.dp))
        Button(
            onClick = { vm.submitAuth(register) },
            enabled = !a.submitting,
            modifier = Modifier.fillMaxWidth(),
        ) { Text(if (register) "가입하기" else "로그인") }
        TextButton(
            onClick = { vm.openLogin(register = !register, notice = vm.authNotice) },
            modifier = Modifier.align(Alignment.CenterHorizontally),
        ) { Text(if (register) "이미 계정이 있나요? 로그인" else "계정이 없나요? 회원가입") }
    }
}
