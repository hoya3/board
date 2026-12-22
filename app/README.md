# board Android 앱

웹 서비스 소개 게시판의 Android 앱입니다(Kotlin + Jetpack Compose, Material 3). 서버는 `backend/`의 `board-api`이고, API 계약은 [docs/api.md](../docs/api.md)에 있습니다.

## 준비물

- Android SDK (platform `android-37.0`, build-tools, platform-tools, emulator)
- JDK 17 이상 (Android Studio에 들어 있는 `jbr`를 써도 됩니다)
- AVD 하나 (예: `Medium_Phone_API_37.0`)
- `app/local.properties`에 SDK 경로 (git에 올리지 않습니다)

  ```properties
  sdk.dir=C\:\\Users\\<사용자>\\AppData\\Local\\Android\\Sdk
  ```

## 빌드

PowerShell:

```powershell
cd app
$env:JAVA_HOME = "C:\Program Files\Android\Android Studio\jbr"
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
.\gradlew.bat assembleDebug
```

Git Bash / WSL(bash, Windows 쪽 SDK를 쓸 때):

```bash
cd app
export JAVA_HOME="/c/Program Files/Android/Android Studio/jbr"
export ANDROID_HOME="/c/Users/<사용자>/AppData/Local/Android/Sdk"
./gradlew assembleDebug
```

APK는 `app/build/outputs/apk/debug/board-app-debug.apk`에 생깁니다.

## 서버 켜기

```powershell
cd backend
uv run board-api        # http://127.0.0.1:8000
```

## 에뮬레이터에 설치·실행

```powershell
$adb = "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"
& $adb install -r app\build\outputs\apk\debug\board-app-debug.apk
& $adb shell am start -n dev.board.app/.MainActivity
```

Orca를 쓰면 `orca emulator install <apk> --reinstall`, `orca emulator launch dev.board.app --activity .MainActivity`로도 됩니다.

## 서버 주소 (10.0.2.2)

- 에뮬레이터에서 PC의 `127.0.0.1`은 `10.0.2.2`로 보입니다. 앱은 `http://10.0.2.2:8000`을 씁니다.
- 주소는 `build.gradle.kts`의 `buildConfigField("String", "API_BASE_URL", ...)` 한 곳에서 바꿉니다.
- 평문 HTTP는 `res/xml/network_security_config.xml`에서 `10.0.2.2`, `localhost`, `127.0.0.1`에만 허용합니다.
- **Android 17(API 37)부터** 사설망 주소에 연결하려면 로컬 네트워크 권한(`ACCESS_LOCAL_NETWORK`, '근처 기기')이 필요합니다. 앱을 처음 켜면 권한을 묻고, 거부하면 서버에 연결할 수 없다는 안내가 나옵니다. 나중에 허용하려면 설정 > 앱 > 권한에서 바꿉니다.

## 구조

| 파일 | 내용 |
|---|---|
| `data/Api.kt` | `HttpURLConnection` + `org.json`으로 API 호출, 오류는 `error.message`만 보여 줌 |
| `data/TokenStore.kt` | 토큰을 앱 전용 SharedPreferences에 보관 |
| `ui/BoardViewModel.kt` | 화면 스택과 상태, 쓰기에서 401이면 토큰을 지우고 로그인 화면으로 |
| `ui/*Screen.kt` | 목록, 상세, 작성·수정, 로그인·가입 화면 |
