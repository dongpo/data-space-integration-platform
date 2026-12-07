#!/bin/sh
# Finder does not inherit exports from an existing Terminal window.
cd "$(dirname "$0")" || exit 1
fail() {
    printf '\n啟動失敗：%s\n' "$1"
    printf '按 Enter 關閉視窗。'
    read -r reply
    exit 1
}
# Include Homebrew locations when launched by Finder.
PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
export PATH
if ! command -v python3 >/dev/null 2>&1; then
    fail '找不到 Python 3，請依 README 安裝 Python 3.10 或以上。'
fi
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)' || fail '需要 Python 3.10 或以上。'
if [ -x /usr/libexec/java_home ]; then
    detected_java=$(/usr/libexec/java_home -v '17+' 2>/dev/null) || detected_java=
    if [ -n "$detected_java" ]; then
        JAVA_HOME="$detected_java"
        PATH="$JAVA_HOME/bin:$PATH"
        export JAVA_HOME PATH
    fi
fi
# Homebrew JDKs may not be registered with java_home.
if ! java -version >/dev/null 2>&1; then
    for jdk in /opt/homebrew/opt/openjdk@17 /usr/local/opt/openjdk@17 /opt/homebrew/opt/openjdk /usr/local/opt/openjdk; do
        if [ -x "$jdk/libexec/openjdk.jdk/Contents/Home/bin/java" ]; then
            JAVA_HOME="$jdk/libexec/openjdk.jdk/Contents/Home"
            PATH="$JAVA_HOME/bin:$PATH"
            export JAVA_HOME PATH
            break
        fi
    done
fi
java -version >/dev/null 2>&1 || fail '找不到可用的 Java。請依 README 安裝 Temurin JDK 17 的 macOS .pkg，完成後再雙擊此檔案。'
command -v openssl >/dev/null 2>&1 || fail '找不到 OpenSSL，請依 README 安裝。'
[ -f config.json ] || fail '缺少 config.json。請先由中介平台管理者核准並註冊機器，取得設定檔後放在此資料夾。'
[ -f state/identity.pem ] || fail '缺少本機私鑰。新安裝請依 README 執行 init 並完成註冊；已註冊的機器請使用原本的安裝資料夾。'
if [ -f cacert.pem ]; then
    SSL_CERT_FILE="$PWD/cacert.pem"
    export SSL_CERT_FILE
fi
[ -f source.json ] || fail '缺少 source.json，請依 README 設定本機資料來源。'
printf '正在啟動 Provider，請保持此視窗開啟。停止請按 Ctrl+C。\n'
python3 provider.py start
result=$?
if [ "$result" -ne 0 ]; then
    printf '\nProvider 啟動或執行失敗（代碼 %s）。\n' "$result"
    printf '若顯示 EDC failed to start，請查看此資料夾的 state/control.log 與 state/data.log。\n'
    printf '若顯示 CERTIFICATE_VERIFY_FAILED，請依 README 下載 cacert.pem 後重試。\n'
    printf '按 Enter 關閉視窗。'
    read -r reply
fi
exit "$result"
