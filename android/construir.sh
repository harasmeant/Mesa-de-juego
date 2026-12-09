#!/usr/bin/env bash
# Construye el APK del jugador para Android (aarch64). Necesita, en $ANDROID_MESA (por defecto ~/android-mesa):
#   venv/ con Python 3.11 y PySide6 6.8.3 + buildozer 1.5.0, jdk/ (JDK 17), sdk/ (con ndk/26.1.10909125)
#   y wheels/ con los PySide6 y shiboken6 6.8.3 cp311 android_aarch64 de download.qt.io.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
BASE="${ANDROID_MESA:-$HOME/android-mesa}"
APP="$BASE/app"
rm -rf "$APP" && mkdir -p "$APP"
cp "$REPO"/android/main.py "$REPO"/{mesa,jugador,inicio,red,marco,ramas}.py "$APP"/
cp -r "$REPO"/recursos "$APP"/
rm -f "$APP"/recursos/fondo.png  # 2 MB que la app no usa (el fondo es fondo.jpg)
export JAVA_HOME="$BASE/jdk" PATH="$BASE/jdk/bin:$PATH"
cd "$APP"
"$BASE"/venv/bin/pyside6-android-deploy --name "Mesa de juego" \
  --wheel-pyside "$(ls "$BASE"/wheels/PySide6-*android_aarch64.whl)" \
  --wheel-shiboken "$(ls "$BASE"/wheels/shiboken6-*android_aarch64.whl)" \
  --ndk-path "$BASE/sdk/ndk/26.1.10909125" --sdk-path "$BASE/sdk" \
  --extra-modules Network,OpenGLWidgets,OpenGL -f "$@"
ls -1 "$APP"/*.apk
