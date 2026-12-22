package dev.board.app.ui

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.widget.Toast
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import dev.board.app.data.Comment
import dev.board.app.data.PostDetail

private sealed interface Confirm {
    data object DeletePost : Confirm
    data class DeleteComment(val id: Long) : Confirm
}

@Composable
fun DetailScreen(vm: BoardViewModel, id: Long, modifier: Modifier = Modifier) {
    val state = vm.detail
    val post = state.post?.takeIf { it.id == id }
    var confirm by remember { mutableStateOf<Confirm?>(null) }

    when {
        post == null && state.error != null -> Box(modifier.fillMaxSize().padding(24.dp), contentAlignment = Alignment.Center) {
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                Text(state.error!!, textAlign = TextAlign.Center)
                Spacer(Modifier.height(12.dp))
                OutlinedButton(onClick = { vm.loadDetail(id) }) { Text("다시 시도") }
            }
        }
        post == null -> Box(modifier.fillMaxSize(), contentAlignment = Alignment.Center) { CircularProgressIndicator() }
        else -> PostBody(vm, post, modifier, onConfirm = { confirm = it })
    }

    when (val c = confirm) {
        null -> Unit
        else -> AlertDialog(
            onDismissRequest = { confirm = null },
            title = { Text(if (c is Confirm.DeletePost) "글을 삭제할까요?" else "댓글을 삭제할까요?") },
            text = {
                Text(
                    if (c is Confirm.DeletePost) "삭제한 글과 그 글의 댓글은 다시 볼 수 없습니다."
                    else "삭제한 댓글은 다시 볼 수 없습니다.",
                )
            },
            confirmButton = {
                TextButton(onClick = {
                    confirm = null
                    when (c) {
                        Confirm.DeletePost -> vm.deletePost()
                        is Confirm.DeleteComment -> vm.deleteComment(c.id)
                    }
                }) { Text("삭제", color = MaterialTheme.colorScheme.error) }
            },
            dismissButton = { TextButton(onClick = { confirm = null }) { Text("취소") } },
        )
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun PostBody(vm: BoardViewModel, post: PostDetail, modifier: Modifier, onConfirm: (Confirm) -> Unit) {
    val context = LocalContext.current
    val state = vm.detail
    val isAuthor = vm.username != null && vm.username.equals(post.author, ignoreCase = true)

    Column(
        modifier
            .fillMaxSize()
            .imePadding()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
    ) {
        Text(post.title, style = MaterialTheme.typography.headlineSmall)
        Spacer(Modifier.height(6.dp))
        Text(
            text = buildString {
                append(post.author).append(" · ").append(formatTime(post.createdAt))
                post.updatedAt?.let { append(" (수정됨 ").append(formatTime(it)).append(")") }
            },
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )

        if (isAuthor) {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(top = 8.dp)) {
                OutlinedButton(onClick = { vm.openEdit(post) }, enabled = !state.busy) { Text("수정") }
                OutlinedButton(onClick = { onConfirm(Confirm.DeletePost) }, enabled = !state.busy) {
                    Text("삭제", color = MaterialTheme.colorScheme.error)
                }
            }
        }

        Spacer(Modifier.height(12.dp))
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            FilledTonalButton(onClick = { openLink(context, post.githubUrl) }) { Text("GitHub") }
            FilledTonalButton(onClick = { openLink(context, post.demoUrl) }) { Text("데모 영상") }
            FilledTonalButton(onClick = { openLink(context, post.deployUrl) }) { Text("배포 사이트") }
        }

        Spacer(Modifier.height(16.dp))
        // 사용자가 쓴 글은 서식 없이 일반 텍스트로만 보여 준다.
        SelectionContainer {
            Text(post.description, style = MaterialTheme.typography.bodyLarge)
        }

        Spacer(Modifier.height(24.dp))
        HorizontalDivider()
        Spacer(Modifier.height(12.dp))
        Text("댓글 ${post.commentCount}", style = MaterialTheme.typography.titleMedium)
        Spacer(Modifier.height(8.dp))

        if (post.comments.isEmpty()) {
            Text(
                "아직 댓글이 없습니다.",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        post.comments.forEach { c ->
            CommentRow(
                comment = c,
                canDelete = vm.username != null && vm.username.equals(c.author, ignoreCase = true),
                enabled = !state.busy,
                onDelete = { onConfirm(Confirm.DeleteComment(c.id)) },
            )
        }

        Spacer(Modifier.height(16.dp))
        if (vm.loggedIn) {
            OutlinedTextField(
                value = state.commentText,
                onValueChange = { state.commentText = it.take(1000); state.commentError = null },
                label = { Text("댓글 쓰기") },
                isError = state.commentError != null,
                supportingText = {
                    Text(state.commentError ?: "${state.commentText.length}/1000")
                },
                minLines = 2,
                modifier = Modifier.fillMaxWidth(),
            )
            Button(
                onClick = { vm.addComment() },
                enabled = !state.busy,
                modifier = Modifier.align(Alignment.End),
            ) { Text("댓글 등록") }
        } else {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    "댓글을 쓰려면 로그인하세요.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.weight(1f),
                )
                TextButton(onClick = { vm.openLogin() }) { Text("로그인") }
            }
        }
    }
}

@Composable
private fun CommentRow(comment: Comment, canDelete: Boolean, enabled: Boolean, onDelete: () -> Unit) {
    Column(Modifier.fillMaxWidth().padding(vertical = 6.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                text = "${comment.author} · ${formatTime(comment.createdAt)}",
                style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.weight(1f),
            )
            if (canDelete) {
                TextButton(onClick = onDelete, enabled = enabled) {
                    Text("삭제", color = MaterialTheme.colorScheme.error)
                }
            }
        }
        Text(comment.body, style = MaterialTheme.typography.bodyMedium)
        Spacer(Modifier.height(6.dp))
        HorizontalDivider()
    }
}

/** http/https 주소만 브라우저로 연다. */
private fun openLink(context: Context, url: String) {
    val uri = Uri.parse(url.trim())
    if (uri.scheme?.lowercase() !in setOf("http", "https") || uri.host.isNullOrEmpty()) {
        Toast.makeText(context, "열 수 없는 주소입니다.", Toast.LENGTH_SHORT).show()
        return
    }
    try {
        context.startActivity(Intent(Intent.ACTION_VIEW, uri).addCategory(Intent.CATEGORY_BROWSABLE))
    } catch (e: ActivityNotFoundException) {
        Toast.makeText(context, "주소를 열 앱이 없습니다.", Toast.LENGTH_SHORT).show()
    }
}
