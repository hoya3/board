package dev.board.app.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import dev.board.app.data.PostSummary

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ListScreen(vm: BoardViewModel, modifier: Modifier = Modifier) {
    val state = vm.list
    val focus = LocalFocusManager.current
    Column(modifier.fillMaxSize()) {
        OutlinedTextField(
            value = state.query,
            onValueChange = { state.query = it.take(100) },
            label = { Text("서비스 이름·설명 검색") },
            singleLine = true,
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
            keyboardActions = KeyboardActions(onSearch = { focus.clearFocus(); vm.refreshList() }),
            trailingIcon = {
                Row {
                    if (state.query.isNotEmpty()) {
                        TextButton(onClick = { state.query = ""; vm.refreshList() }) { Text("지우기") }
                    }
                    TextButton(onClick = { focus.clearFocus(); vm.refreshList() }) { Text("검색") }
                }
            },
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 8.dp),
        )
        PullToRefreshBox(
            isRefreshing = state.refreshing,
            onRefresh = { vm.refreshList(pull = true) },
            modifier = Modifier.fillMaxSize(),
        ) {
            when {
                state.items.isEmpty() && state.loading -> Centered { CircularProgressIndicator() }
                state.items.isEmpty() && state.error != null -> Centered {
                    Text(state.error!!, textAlign = TextAlign.Center)
                    Spacer(Modifier.height(12.dp))
                    OutlinedButton(onClick = { vm.refreshList() }) { Text("다시 시도") }
                }
                state.items.isEmpty() -> Centered {
                    Text(
                        if (state.loadedQuery.isEmpty()) "아직 소개된 서비스가 없습니다.\n첫 번째로 소개해 보세요."
                        else "‘${state.loadedQuery}’에 맞는 글이 없습니다.",
                        textAlign = TextAlign.Center,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
                else -> LazyColumn(
                    modifier = Modifier.fillMaxSize(),
                    // FAB에 가리지 않게 아래 여백을 둔다.
                    contentPadding = PaddingValues(bottom = 96.dp),
                ) {
                    item {
                        Text(
                            text = if (state.loadedQuery.isEmpty()) "전체 ${state.total}개" else "검색 결과 ${state.total}개",
                            style = MaterialTheme.typography.labelMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.padding(horizontal = 16.dp, vertical = 4.dp),
                        )
                    }
                    items(state.items, key = { it.id }) { post ->
                        PostRow(post) { vm.openDetail(post.id) }
                        HorizontalDivider()
                    }
                    if (state.hasMore) {
                        item {
                            Box(Modifier.fillMaxWidth().padding(16.dp), contentAlignment = Alignment.Center) {
                                if (state.loading) CircularProgressIndicator()
                                else OutlinedButton(onClick = { vm.loadMore() }) { Text("더 보기") }
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun PostRow(post: PostSummary, onClick: () -> Unit) {
    Column(
        Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick)
            .padding(horizontal = 16.dp, vertical = 12.dp),
    ) {
        Text(
            text = post.title,
            style = MaterialTheme.typography.titleMedium,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
        )
        Spacer(Modifier.height(4.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Text(
                text = post.author,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.primary,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.weight(1f, fill = false),
            )
            Text(
                text = formatTime(post.createdAt),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Text(
                text = "댓글 ${post.commentCount}",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

@Composable
private fun Centered(content: @Composable () -> Unit) {
    // PullToRefreshBox가 당김을 감지하려면 스크롤 가능한 자식이 있어야 해서 LazyColumn으로 감싼다.
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        horizontalAlignment = Alignment.CenterHorizontally,
        contentPadding = PaddingValues(top = 96.dp, start = 24.dp, end = 24.dp),
    ) {
        item {
            Column(horizontalAlignment = Alignment.CenterHorizontally) { content() }
        }
    }
}
