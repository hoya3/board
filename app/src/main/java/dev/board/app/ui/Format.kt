package dev.board.app.ui

import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter

private val DATE_TIME = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm")

/** 서버의 UTC ISO 8601 시간을 기기 시간대의 "yyyy-MM-dd HH:mm"으로 바꾼다. */
fun formatTime(iso: String): String = try {
    OffsetDateTime.parse(iso).atZoneSameInstant(ZoneId.systemDefault()).format(DATE_TIME)
} catch (e: Exception) {
    iso
}
