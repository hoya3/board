"""회원가입, 로그인, 토큰 확인. 게시판 규칙과 같이 MCP·HTTP에 의존하지 않는다.

- 비밀번호는 표준 라이브러리 scrypt로 해시해 저장한다(원문은 저장하지 않음).
- 토큰은 무작위 문자열이고, DB에는 SHA-256 해시만 저장한다. DB가 새도 토큰을 바로 쓸 수 없다.
"""

import hashlib
import hmac
import re
import secrets

from board.core.errors import Conflict, Invalid, Unauthorized
from board.core.models import Session, User
from board.core.repository import Repository
from board.core.service import AUTHOR_MAX

USERNAME_RE = re.compile(r"[0-9A-Za-z가-힣_-]+")
PASSWORD_MIN = 8
PASSWORD_MAX = 128

# scrypt 설정: 메모리 약 16MiB. 로그인 한 번에 수십 ms.
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**14, 8, 1


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, digest = stored.split("$")
        actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p))
    except ValueError:
        return False
    return hmac.compare_digest(actual.hex(), digest)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# 아이디가 없을 때도 같은 시간이 걸리게 비교할 가짜 해시.
_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


class AuthService:
    def __init__(self, repo: Repository) -> None:
        self.repo = repo

    @staticmethod
    def _clean_username(username: str) -> str:
        name = (username or "").strip()
        if not 1 <= len(name) <= AUTHOR_MAX:
            raise Invalid("username", f"아이디는 1~{AUTHOR_MAX}자여야 합니다(현재 {len(name)}자).")
        if not USERNAME_RE.fullmatch(name):
            raise Invalid("username", "아이디에는 한글, 영문, 숫자, _, -만 쓸 수 있습니다.")
        return name

    @staticmethod
    def _check_password(password: str) -> None:
        if not PASSWORD_MIN <= len(password or "") <= PASSWORD_MAX:
            raise Invalid(
                "password",
                f"비밀번호는 {PASSWORD_MIN}~{PASSWORD_MAX}자여야 합니다(현재 {len(password or '')}자).",
            )

    def _issue(self, user: User) -> Session:
        token = secrets.token_urlsafe(32)
        self.repo.insert_token(hash_token(token), user.username)
        return Session(user=user, token=token)

    def register(self, username: str, password: str) -> Session:
        name = self._clean_username(username)
        self._check_password(password)
        user = self.repo.insert_user(name, hash_password(password))
        if user is None:
            raise Conflict("username", f"'{name}'은(는) 이미 쓰는 아이디입니다.")
        return self._issue(user)

    def login(self, username: str, password: str) -> Session:
        found = self.repo.get_user((username or "").strip())
        stored = found[1] if found else _DUMMY_HASH
        ok = verify_password(password or "", stored)
        if found is None or not ok:
            # 아이디가 없는지 비밀번호가 틀렸는지 알려 주지 않는다.
            raise Unauthorized("bad_credentials", "아이디 또는 비밀번호가 맞지 않습니다.")
        return self._issue(found[0])

    def user_for_token(self, token: str | None) -> User:
        if not token:
            raise Unauthorized("no_token", "로그인이 필요합니다.")
        user = self.repo.get_token_user(hash_token(token))
        if user is None:
            raise Unauthorized("bad_token", "로그인이 만료됐거나 토큰이 맞지 않습니다.")
        return user

    def logout(self, token: str) -> None:
        self.repo.delete_token(hash_token(token))
