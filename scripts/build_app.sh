#!/usr/bin/env bash
# 构建 macOS .app:scripts/build_app.sh
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHON="${PYTHON:-python3}"
"$PYTHON" -m PyInstaller --noconfirm --clean --windowed \
  --name "M60 Studio" \
  --osx-bundle-identifier "com.m60studio.app" \
  --osx-entitlements-file "scripts/entitlements.plist" \
  --add-data "m60studio/layers.json:m60studio" \
  --collect-submodules mido \
  --collect-submodules rtmidi \
  --hidden-import PySide6.QtMultimedia \
  --hidden-import PySide6.QtNetwork \
  m60studio_launcher.py
PLIST="dist/M60 Studio.app/Contents/Info.plist"
if [ -f "$PLIST" ]; then
  /usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString 1.0.0" "$PLIST" 2>/dev/null || \
    /usr/libexec/PlistBuddy -c "Add :CFBundleShortVersionString string 1.0.0" "$PLIST"
  /usr/libexec/PlistBuddy -c "Set :CFBundleVersion 1" "$PLIST" 2>/dev/null || \
    /usr/libexec/PlistBuddy -c "Add :CFBundleVersion string 1" "$PLIST"
  /usr/libexec/PlistBuddy -c "Add :NSMicrophoneUsageDescription string 'M60 Studio 需要访问音频输入设备以实现音乐律动（可选择 BlackHole 等环回设备）'" "$PLIST" 2>/dev/null || true
  /usr/libexec/PlistBuddy -c "Add :NSAppleEventsUsageDescription string 'M60 Studio 使用系统通知提醒番茄钟结束'" "$PLIST" 2>/dev/null || true
fi
# 修改 Info.plist 后必须重新 ad-hoc 签名,否则 code signature 失效
codesign --force --deep --sign - "dist/M60 Studio.app"
echo "Built: dist/M60 Studio.app"
