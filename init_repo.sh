#!/bin/bash
# ============================================================
# astrbot_plugin_html2img - GitHub 仓库初始化 + 提交脚本
# 用法:
#   bash init_repo.sh
#   bash init_repo.sh <github用户名> <仓库名> [push]
# 示例:
#   bash init_repo.sh                                    # 默认 yangbo1/astrbot_plugin_html2img
#   bash init_repo.sh yangbo1 astrbot_plugin_html2img     # 同上
#   bash init_repo.sh yangbo1 astrbot_plugin_html2img push  # 自动 push (需要 gh CLI 或 SSH key)
# ============================================================
set -e

GITHUB_USER="${1:-yangbo1}"
REPO_NAME="${2:-astrbot_plugin_html2img}"
PUSH_NOW="${3:-}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# 读取版本
VERSION="$(cat "${SCRIPT_DIR}/version.txt" 2>/dev/null || echo '1.4.0')"

echo "============================================================"
echo "  ${REPO_NAME} 仓库初始化"
echo "============================================================"
echo "  GitHub 用户: ${GITHUB_USER}"
echo "  仓库名:     ${REPO_NAME}"
echo "  版本:       v${VERSION}"
echo "  远程 URL:   https://github.com/${GITHUB_USER}/${REPO_NAME}.git"
echo "  自动 push:  ${PUSH_NOW:-否（手动 git push）}"
echo "============================================================"
echo ""

# [1/5] 检查 git
echo "[1/5] 检查 git ..."
if ! command -v git >/dev/null 2>&1; then
  echo "  ❌ git 未安装"
  echo "  安装: apt-get install -y git (Debian/Ubuntu) 或 yum install -y git (CentOS)"
  exit 1
fi
GIT_VERSION=$(git --version | awk '{print $3}')
echo "  ✅ git ${GIT_VERSION}"

# [2/5] 配置 git
echo ""
echo "[2/5] 配置 git ..."
git config user.name "${GITHUB_USER}" 2>/dev/null || \
  git config --global user.name "${GITHUB_USER}"
git config user.email "${GITHUB_USER}@users.noreply.github.com" 2>/dev/null || \
  git config --global user.email "${GITHUB_USER}@users.noreply.github.com"
echo "  ✅ user.name  = ${GITHUB_USER}"
echo "  ✅ user.email = ${GITHUB_USER}@users.noreply.github.com"

# [3/5] git init + 远程仓库
echo ""
echo "[3/5] git init + 远程仓库 ..."
if [ -d "${SCRIPT_DIR}/.git" ]; then
  echo "  ⚠️  .git 已存在, 复用"
else
  git init
  git branch -M main
  echo "  ✅ git init 完成 (branch: main)"
fi

# 设置远程仓库
git remote remove origin 2>/dev/null || true
git remote add origin "https://github.com/${GITHUB_USER}/${REPO_NAME}.git"
echo "  ✅ 添加远程: origin -> https://github.com/${GITHUB_USER}/${REPO_NAME}.git"

# [4/5] add + commit + tag
echo ""
echo "[4/5] add + commit + tag ..."
git add -A

# 显示待提交文件
echo ""
echo "  待提交文件:"
git status --short | sed 's/^/    /'

# 检查是否有变更
if git diff --cached --quiet; then
  echo ""
  echo "  ⚠️  没有需要提交的内容（可能已经提交过了）"
else
  git commit -m "v${VERSION} - html2img 强制 1280px 宽 + 高度自适应 + 过滤整页背景色

核心改进:
  - 强制 HTML body 宽度 1280px (LLM 不用关心宽度)
  - 高度按内容自然撑开 (PyMuPDF 找内容边界)
  - 过滤整页背景色干扰 (fix15 关键修复)
  - numpy 兜底裁剪 (对接近白也能找到)
  - 四种渲染策略: A)精确裁剪 B/C)文本最大y D)numpy 兜底
  - weasyprint + pymupdf + pillow + numpy
  - 部署脚本自包含 (apt 源/字体/依赖/重启/验证)
  - LLM 工具 + 命令双形态" || {
    echo "  ⚠️  commit 失败"
    exit 1
  }
  echo "  ✅ commit 完成"
fi

# 创建 tag
if git rev-parse "v${VERSION}" >/dev/null 2>&1; then
  echo "  ⚠️  tag v${VERSION} 已存在, 跳过"
else
  git tag -a "v${VERSION}" -m "v${VERSION} - 强制 1280px 宽 + 高度自适应"
  echo "  ✅ tag v${VERSION} 创建完成"
fi

# [5/5] 推送（可选）
echo ""
echo "[5/5] 推送阶段 ..."
echo "============================================================"
echo "  ✅ 本地初始化完成!"
echo "============================================================"
echo ""
echo "  接下来的步骤:"
echo ""
echo "  1️⃣  在 GitHub 创建空仓库 (不要勾选任何初始化文件):"
echo "     👉 https://github.com/new"
echo "     - Owner: ${GITHUB_USER}"
echo "     - Repository name: ${REPO_NAME}"
echo "     - Public"
echo "     - ⚠️  不要勾选 'Add a README file' / 'Add .gitignore' / 'Choose a license'"
echo ""

# 判断是否自动 push
if [ "$PUSH_NOW" = "push" ]; then
  echo "  2️⃣  自动 push (你选择了 push 模式) ..."
  echo ""

  # 检查 gh CLI
  if command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
    echo "  检测到 gh CLI, 创建仓库并推送..."
    if gh repo create "${GITHUB_USER}/${REPO_NAME}" --public --source=. --remote=origin --push; then
      echo "  ✅ gh repo create + push 完成"
    else
      echo "  ⚠️  gh repo create 失败, 尝试 git push"
      git push -u origin main || {
        echo "  ❌ git push 失败, 请手动推送"
        echo "  命令: git push -u origin main && git push --tags"
      }
    fi
  else
    echo "  未检测到 gh CLI 或未登录, 用 git push..."
    if git push -u origin main 2>&1; then
      echo "  ✅ git push 完成"
      git push --tags
    else
      echo ""
      echo "  ⚠️  git push 失败 (可能是认证问题)"
      echo "  解决方案: 用 SSH key (见 PUSH.md 方法 C) 或 PAT (方法 A)"
      echo ""
      echo "  SSH 切换: git remote set-url origin git@github.com:${GITHUB_USER}/${REPO_NAME}.git"
      echo "  PAT 推送: 输入 username=yangbo1, password=<Personal Access Token>"
    fi
  fi
else
  echo "  2️⃣  手动推送:"
  echo ""
  echo "     HTTPS (需要 Personal Access Token):"
  echo "       git push -u origin main"
  echo "       git push --tags"
  echo ""
  echo "     SSH (更安全, 见 PUSH.md 方法 C):"
  echo "       git remote set-url origin git@github.com:${GITHUB_USER}/${REPO_NAME}.git"
  echo "       git push -u origin main"
  echo "       git push --tags"
  echo ""
  echo "     gh CLI (最全自动, 见 PUSH.md 方法 D):"
  echo "       apt-get install -y gh && gh auth login"
  echo "       bash init_repo.sh ${GITHUB_USER} ${REPO_NAME} push"
fi

echo ""
echo "  3️⃣  发布 Release (可选, 见 PUSH.md):"
echo "     https://github.com/${GITHUB_USER}/${REPO_NAME}/releases/new"
echo "     Tag: v${VERSION}, 上传 html2img_v140_v15_selfcontained.sh"
echo ""
echo "============================================================"
echo "  完成!"
echo "============================================================"
