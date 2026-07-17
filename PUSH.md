# 推送指南

把这个仓库推到 GitHub（用户名 `yangbo1`），然后发布 v1.4.0 Release。

## 方法 A：一键脚本（推荐）

```bash
# 1. 解压包
tar -xzf astrbot_plugin_html2img.tar.gz
cd astrbot_plugin_html2img

# 2. 跑 init_repo.sh（自动 git init + add remote + commit + tag）
bash init_repo.sh

# 3. 去 GitHub 创建空仓库（不要勾选任何初始化文件）
#    https://github.com/new
#    名称: astrbot_plugin_html2img
#    Owner: yangbo1
#    Public
#    ⚠️ 不要勾选 "Add a README file" / "Add .gitignore" / "Choose a license"

# 4. 推送
git push -u origin main
git push --tags
```

## 方法 B：手动 git 命令

```bash
cd astrbot_plugin_html2img

# 1. 初始化
git init
git branch -M main
git config user.name "yangbo1"
git config user.email "yangbo1@users.noreply.github.com"

# 2. 添加远程
git remote add origin https://github.com/yangbo1/astrbot_plugin_html2img.git

# 3. 提交
git add -A
git commit -m "v1.4.0 - html2img 强制 1280px 宽 + 高度自适应 + 过滤整页背景色"
git tag -a v1.4.0 -m "v1.4.0 - 强制 1280px 宽 + 高度自适应 + 过滤整页背景色"

# 4. 去 GitHub 创建空仓库（不要勾选 README/.gitignore/license）
#    https://github.com/new

# 5. 推送
git push -u origin main
git push --tags
```

## 方法 C：用 SSH key（更安全）

```bash
# 1. 生成 SSH key（如果还没有）
ssh-keygen -t ed25519 -C "yangbo1@users.noreply.github.com" -f ~/.ssh/id_ed25519

# 2. 把公钥加到 GitHub
#    https://github.com/settings/keys
cat ~/.ssh/id_ed25519.pub
# 复制输出的内容，粘贴到 GitHub SSH keys 页面

# 3. 改用 SSH URL
cd astrbot_plugin_html2img
git remote set-url origin git@github.com:yangbo1/astrbot_plugin_html2img.git
git push -u origin main
git push --tags
```

## 方法 D：用 gh CLI（最全自动）

```bash
# 安装 gh（如果还没有）
apt-get install -y gh
# 或: https://cli.github.com/manual/installation

# 登录
gh auth login

# 跑 init_repo.sh，第 3 个参数加 "push"
bash init_repo.sh yangbo1 astrbot_plugin_html2img push
```

## 发布 Release（v1.4.0）

推到 GitHub 后，去创建 Release：

```bash
# 用 gh CLI（自动）
gh release create v1.4.0 \
    --title "v1.4.0 - 强制 1280px 宽 + 高度自适应" \
    --notes "## 重大改进
- 强制 HTML body 宽度 1280px
- 高度按内容自适应（不再有整页空白）
- 过滤整页背景色干扰
- numpy 兜底裁剪（对接近白也能找到）" \
    html2img_v140_v15_selfcontained.sh
```

或手动：
1. 打开 <https://github.com/yangbo1/astrbot_plugin_html2img/releases/new>
2. Tag: `v1.4.0`
3. Title: `v1.4.0 - 强制 1280px 宽 + 高度自适应`
4. 上传 `html2img_v140_v15_selfcontained.sh` 作为 binary asset
5. Publish release

## 常见问题

### Q: 推送时报 "Authentication failed"

GitHub 2021 年 8 月起不再支持密码认证，必须用：
- Personal Access Token (PAT) — <https://github.com/settings/tokens>
- SSH key（见方法 C）
- GitHub CLI（见方法 D）

### Q: 推送时报 "remote: Repository not found"

检查：
1. 仓库是否已在 GitHub 创建
2. 用户名是否正确（`yangbo1`）
3. 仓库名拼写是否正确

### Q: 想修改用户名/仓库名

```bash
bash init_repo.sh <github用户名> <仓库名>
```

例如：
```bash
bash init_repo.sh myname my-html2img-plugin
```

### Q: 已经推送过，想更新版本

```bash
# 修改代码
vim astrbot_plugin_html2img/main.py

# 提交
git add -A
git commit -m "fix: xxx"
git push

# 打 tag
git tag -a v1.4.1 -m "v1.4.1 - xxx"
git push --tags
```
