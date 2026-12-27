#!/usr/bin/env bash
# 检查并安装这个 Skill 要用的工具：Blender（必需）、Python 的 numpy / trimesh（检查用）、Node + Playwright（截图验收用）。
# 用法：bash scripts/setup_env.sh            只检查，缺什么就装什么
#       bash scripts/setup_env.sh --check    只检查，不装
# 找到的 Blender 路径写进 ~/.config/blender-exploded-view/blender_path，其他脚本从这里读。
set -u
CHECK_ONLY=0
[ "${1:-}" = "--check" ] && CHECK_ONLY=1
CONF="$HOME/.config/blender-exploded-view"
mkdir -p "$CONF"
OS="$(uname -s)"
ok()   { printf '  \033[32m✓\033[0m %s\n' "$1"; }
bad()  { printf '  \033[31m✗\033[0m %s\n' "$1"; }
step() { printf '\n\033[1m%s\033[0m\n' "$1"; }

find_blender() {
  if [ -n "${BLENDER:-}" ] && [ -x "$BLENDER" ]; then echo "$BLENDER"; return; fi
  if command -v blender >/dev/null 2>&1; then command -v blender; return; fi
  for p in "/Applications/Blender.app/Contents/MacOS/Blender" "$HOME/Applications/Blender.app/Contents/MacOS/Blender" \
           "/opt/homebrew/bin/blender" "/usr/local/bin/blender" "/snap/bin/blender" "$HOME/.local/blender/blender" \
           "/c/Program Files/Blender Foundation/Blender 4.5/blender.exe" "/c/Program Files/Blender Foundation/Blender 5.0/blender.exe"; do
    [ -x "$p" ] && { echo "$p"; return; }
  done
  ls -d "/c/Program Files/Blender Foundation"/Blender*/blender.exe 2>/dev/null | sort -V | tail -1
}

install_blender() {
  case "$OS" in
    Darwin)
      if command -v brew >/dev/null 2>&1; then brew install --cask blender
      else echo "没有 Homebrew：先装 Homebrew（https://brew.sh），或者到 https://www.blender.org/download/ 下载 dmg 拖进「应用程序」"; return 1; fi ;;
    Linux)
      if command -v snap >/dev/null 2>&1; then sudo snap install blender --classic
      elif command -v flatpak >/dev/null 2>&1; then flatpak install -y flathub org.blender.Blender && \
        printf '#!/bin/sh\nexec flatpak run org.blender.Blender "$@"\n' > "$HOME/.local/bin/blender" && chmod +x "$HOME/.local/bin/blender"
      else
        V=4.5.3; mkdir -p "$HOME/.local"
        curl -L "https://download.blender.org/release/Blender4.5/blender-$V-linux-x64.tar.xz" -o /tmp/blender.tar.xz && \
          tar -xf /tmp/blender.tar.xz -C "$HOME/.local" && rm -rf "$HOME/.local/blender" && mv "$HOME/.local/blender-$V-linux-x64" "$HOME/.local/blender"
      fi ;;
    MINGW*|MSYS*|CYGWIN*)
      winget install -e --id BlenderFoundation.Blender --accept-source-agreements --accept-package-agreements ;;
    *) echo "不认识的系统 ${OS}：到 https://www.blender.org/download/ 手动下载"; return 1 ;;
  esac
}

step "1. Blender（建模、渲染、导出 glb，必需，建议 4.2 以上）"
B="$(find_blender)"
if [ -z "$B" ]; then
  bad "没找到 Blender"
  if [ $CHECK_ONLY = 0 ]; then echo "  正在安装……"; install_blender; B="$(find_blender)"; fi
fi
if [ -n "$B" ]; then
  V="$("$B" --version 2>/dev/null | head -1)"
  ok "$V  ($B)"
  echo "$B" > "$CONF/blender_path"
  MAJ="$(echo "$V" | sed -E 's/^Blender ([0-9]+)\.([0-9]+).*/\1\2/')"
  [ -n "$MAJ" ] && [ "$MAJ" -lt 42 ] 2>/dev/null && bad "版本低于 4.2：glTF 导出和 Principled BSDF 的参数名不一样，建议升级"
else
  bad "Blender 还是没装上，请手动安装后重跑本脚本（或设置环境变量 BLENDER=可执行文件路径）"
fi

step "2. Python：numpy、trimesh（尺寸和穿模检查）"
PY="$(command -v python3 || command -v python)"
if [ -z "$PY" ]; then bad "没有 python3"; else
  if "$PY" -c "import numpy, trimesh" 2>/dev/null; then ok "numpy、trimesh 已装（${PY}）"
  elif [ $CHECK_ONLY = 0 ]; then
    "$PY" -m pip install --user -q numpy trimesh scipy rtree 2>/dev/null || "$PY" -m pip install -q numpy trimesh scipy rtree
    "$PY" -c "import numpy, trimesh" 2>/dev/null && ok "numpy、trimesh 已装" || bad "装不上 trimesh：检查 pip"
  else bad "缺 numpy / trimesh"; fi
  "$PY" -c "import cascadio" 2>/dev/null && ok "cascadio 已装（可以读 STEP）" || echo "  · cascadio 没装：只有拿到 STEP 文件时才需要（pip install cascadio）"
fi

step "3. Node + Playwright（给展示页截图验收）"
if command -v node >/dev/null 2>&1; then
  ok "node $(node --version)"
  TOOLS="$CONF/node"
  if [ -d "$TOOLS/node_modules/playwright" ]; then ok "playwright 已装（${TOOLS}）"
  elif [ $CHECK_ONLY = 0 ]; then
    mkdir -p "$TOOLS" && (cd "$TOOLS" && npm init -y >/dev/null && npm i -s playwright@1.49.1 >/dev/null && npx playwright install chromium >/dev/null) && ok "playwright 已装（${TOOLS}）" || bad "playwright 安装失败"
  else bad "缺 playwright"; fi
else
  bad "没有 node：截图验收要用（https://nodejs.org 装 LTS 版）"
fi
echo
