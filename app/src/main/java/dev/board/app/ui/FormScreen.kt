package dev.board.app.ui

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp

@Composable
fun FormScreen(vm: BoardViewModel, editId: Long?, modifier: Modifier = Modifier) {
    val f = vm.form
    val errors = f.fieldErrors

    fun clear(field: String) {
        if (field in errors) f.fieldErrors = errors - field
    }

    Column(
        modifier
            .fillMaxSize()
            .imePadding()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
    ) {
        Text(
            "모든 항목이 필요합니다.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Spacer(Modifier.height(8.dp))
        FormField("서비스 이름", f.title, 100, errors["title"]) { f.title = it; clear("title") }
        FormField("설명", f.description, 10000, errors["description"], multiline = true) {
            f.description = it; clear("description")
        }
        FormField("GitHub 주소", f.githubUrl, 500, errors["github_url"], url = true, placeholder = "https://github.com/소유자/저장소") {
            f.githubUrl = it; clear("github_url")
        }
        FormField("데모 영상 주소", f.demoUrl, 500, errors["demo_url"], url = true, placeholder = "https://") {
            f.demoUrl = it; clear("demo_url")
        }
        FormField("배포 사이트 주소", f.deployUrl, 500, errors["deploy_url"], url = true, placeholder = "https://") {
            f.deployUrl = it; clear("deploy_url")
        }

        f.message?.let {
            Text(it, color = MaterialTheme.colorScheme.error, modifier = Modifier.padding(vertical = 8.dp))
        }
        Spacer(Modifier.height(8.dp))
        Button(
            onClick = { vm.submitForm(editId) },
            enabled = !f.submitting,
            modifier = Modifier.fillMaxWidth(),
        ) { Text(if (f.submitting) "보내는 중…" else if (editId == null) "올리기" else "저장") }
    }
}

@Composable
private fun FormField(
    label: String,
    value: String,
    maxLength: Int,
    error: String?,
    multiline: Boolean = false,
    url: Boolean = false,
    placeholder: String? = null,
    onChange: (String) -> Unit,
) {
    OutlinedTextField(
        value = value,
        onValueChange = { onChange(it.take(maxLength)) },
        label = { Text("$label *") },
        placeholder = placeholder?.let { { Text(it) } },
        isError = error != null,
        supportingText = {
            if (error != null) Text(error) else Text("${value.length}/$maxLength")
        },
        singleLine = !multiline,
        minLines = if (multiline) 5 else 1,
        keyboardOptions = KeyboardOptions(
            keyboardType = if (url) KeyboardType.Uri else KeyboardType.Text,
            imeAction = if (multiline) ImeAction.Default else ImeAction.Next,
        ),
        modifier = Modifier.fillMaxWidth(),
    )
}
