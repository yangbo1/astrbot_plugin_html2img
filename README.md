# astrbot_plugin_html2img

AstrBot 插件：HTML 渲染成图片。**LLM 工具 + 命令双形态**，专为 LLM 生成赛况报告/数据卡片/排行榜而设计。

## ✨ 核心特性

- **强制 1280px 宽**：HTML body 宽度自动强制为 1280px，LLM 不用关心宽度
- **高度自适应**：用 PyMuPDF 找内容边界 + numpy 兜底，按内容自然撑开不留空白
- **过滤整页背景色**：自动识别并过滤 `body { background: #f0f0f0 }` 这类全页背景，不再被背景误判为整页
- **超轻量**：~30MB 内存（比 Playwright 轻 10 倍）
- **无头浏览器**：基于 weasyprint + pango + harfbuzz，无需 Chromium

## 🚀 快速开始

### 命令用法
```
/html2img <HTML 源码 或 http(s) URL>
```

### LLM 工具调用（自动）
LLM 看到 `render_html` 工具时，会在合适场景自动调用，比如：
- "做一份比赛赛况报告的 HTML 卡片"
- "生成一张数据可视化的图"
- "把这个网页截图"

## 📦 安装

### 方式 A：一键部署脚本（推荐）

```bash
# 下载自包含部署脚本
wget https://github.com/yangbo1/astrbot_plugin_html2img/releases/download/v1.4.0/html2img_v140_v15_selfcontained.sh

# 一键部署到 AstrBot 容器
bash html2img_v140_v15_selfcontained.sh [容器名，默认 astrbot]
```

脚本会自动：换 apt 源 → 装字体/系统依赖 → 装 Python 依赖 → 部署插件 → 重启 → 验证。

### 方式 B：手动安装

```bash
# 1. 系统依赖
apt-get install -y --no-install-recommends \
    fonts-noto-cjk fonts-wqy-microhei \
    libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz0b libfontconfig1

# 2. Python 依赖
pip install weasyprint pymupdf pillow numpy

# 3. 解压插件到 AstrBot
tar -xzf astrbot_plugin_html2img.tar.gz -C /AstrBot/data/plugins/

# 4. 重启 AstrBot
docker restart astrbot
```

## 🔧 依赖

### 系统（apt）
| 包名 | 用途 |
|------|------|
| `fonts-noto-cjk` | 中文字体 |
| `fonts-wqy-microhei` | 备用中文字体 |
| `libpango-1.0-0` | weasyprint 文字渲染 |
| `libpangoft2-1.0-0` | weasyprint 字体支持 |
| `libharfbuzz0b` | 文字 shaping |
| `libfontconfig1` | 字体配置 |

### Python（pip）
- `weasyprint>=60.0` — HTML → PDF
- `pymupdf>=1.20.0` — PDF → PNG（PyMuPDF）
- `pillow>=9.0` — 图像后处理
- `numpy>=1.20.0` — 找非白边界

## ⚙️ 配置（Web UI）

| 配置项 | 默认值 | 说明 |
|--------|-------|------|
| `dpi` | 96 | 渲染 DPI（96=标准，144=高清，192=超清） |
| `quality` | 90 | 图片质量（占位） |
| `max_width` | 0 | 最大宽度限制（0=不限制，按 1280px 输出） |

## 🎯 LLM 工具使用示例

LLM 收到用户的请求时，会这样调用：

```python
await render_html(
    html_or_url="""<!DOCTYPE html>
<html>
<head>
<style>
  body { font-family: -apple-system, "PingFang SC", sans-serif; }
  .card { background: #fff; padding: 30px; }
  .score { font-size: 48px; color: #1890ff; }
</style>
</head>
<body>
  <div class="card">
    <h1>比赛报告</h1>
    <div class="score">主队 3 : 1 客队</div>
    <p>关键事件：...</p>
  </div>
</body>
</html>"""
)
```

**注意**：
- 不需要写 `body { width: ... }`，工具会强制 1280px
- 高度由内容自然撑开，无需指定
- 异步调用：渲染超过 90 秒会自动切换后台任务，渲染完成后自动发图

## 🏗️ 技术实现（v1.4.0 fix15）

```
HTML 字符串
  ↓
① _force_width()  → body 宽度强制 1280px
  ↓
② weasyprint → PDF（@page 1280×10000 大页面）
  ↓
③ PyMuPDF 解析 PDF
  ↓
④ _find_content_rect() 找内容边界
   - get_text("blocks") + get_text("words")  → 文本块
   - get_drawings()  → 绘图（**过滤整页背景色**）
   - get_images()  → 图片
   - 合并所有 rect
  ↓
⑤ 四种渲染策略：
   A) 找到非整页内容  →  get_pixmap(clip=) 精确渲染
   B) 找到整页（背景色干扰）  →  _find_text_max_y() 找真实文本最大 y
   C) 找不到  →  _find_text_max_y() 找真实文本最大 y
   D) 都没有  →  渲染整页 + numpy 找非白边界裁剪
  ↓
⑥ 输出 PNG (1280px 宽 × 实际内容高度)
```

## 📜 版本历史

### v1.4.0 (2026-07-17) — 当前版本

- **fix15**: 过滤整页背景色干扰 + 文本最大 y 兜底（**高度自适应**）
- **fix14**: numpy 兜底裁剪（对接近白也能找到）
- **fix13**: 移除 `doc.save` 改用 `get_pixmap(clip=)`，降低 clip 阈值到 5pt
- **fix12**: 强制 body 宽度 1280px（正则替换 LLM 写的宽度）
- **fix11**: 多方法合并找内容边界（blocks + drawings + images + words）
- **fix10**: 不设 `@page size`（错误：默认 A4）
- **fix9**: 改用 weasyprint（wkhtmltoimage 在 Debian 13 ABI 不兼容 libjpeg.so.8）
- **v1.0.0**: 初版（wkhtmltoimage + imgkit）

### v1.1.0 (2026-07-16)
- 从 wkhtmltoimage 迁移到 weasyprint
- 解决 Debian 13 缺 `libjpeg.so.8` 问题

### v1.0.0 (2026-07-16)
- 初版：基于 wkhtmltoimage + imgkit

## 🐛 故障排查

### 启动时报 "weasyprint 未安装"
```bash
docker exec astrbot pip install weasyprint pymupdf pillow numpy
docker restart astrbot
```

### 启动时报 "apt 锁"
部署脚本已重试 5 次，如仍失败：
```bash
docker exec -u root astrbot bash -c 'pkill -9 apt-get; rm -f /var/lib/dpkg/lock-frontend; dpkg --configure -a'
```

### 字体显示为方块
```bash
docker exec -u root astrbot apt-get install -y fonts-noto-cjk fonts-wqy-microhei
docker restart astrbot
```

### 高度仍然不对
查看日志看走的是哪种策略：
```bash
docker logs --tail 50 astrbot 2>&1 | grep -i html2img
```
- `A) fitz clip` — 正常，精确裁剪
- `B/C) text max y` — 用了文本最大 y（背景色干扰时）
- `numpy cropped` — numpy 兜底

## 📄 授权

MIT License — 详见 [LICENSE](./LICENSE)

## 🙋 反馈

- GitHub: <https://github.com/yangbo1/astrbot_plugin_html2img>
- Author: Mavis (powered by yangbo1)
