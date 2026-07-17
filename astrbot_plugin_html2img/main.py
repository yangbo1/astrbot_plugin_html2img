"""
AstrBot 插件: html2img - HTML 渲染成图片 (v1.4.0 修复版12 - 强制 1280 宽 + 不裁剪)

核心思路 (fix12):
  1. ★ 强制 HTML body 宽度为 1280px (正则替换 LLM 写的宽度, 没有则注入)
  2. @page { size: 1280px 10000px } 大页面 (避免 A4 截断)
  3. PyMuPDF 多方法找内容边界
  4. page.set_mediabox() + doc.save(garbage=4) 完整保存 (fix8 的 saveIncr bug 修复)
  5. ★ 不裁剪! 高度由内容自然撑开
"""
import asyncio
import base64
import io
import re
import time
from pathlib import Path
from astrbot.api.event import filter
from astrbot.api.star import Context, Star, register
from astrbot.api.message_components import Image
from astrbot.api import logger

TMP_DIR = Path("/AstrBot/data/temp/html2img")
RENDER_TIMEOUT = 90
FORCE_WIDTH = 1280  # ★ 固定 1280px 宽, LLM 不用关心宽度


@register("html2img", "Mavis", "HTML 渲染成图片 (LLM 工具, weasyprint + PyMuPDF, 强制 1280px 宽)", "1.4.0")
class Html2ImgPlugin(Star):
    def __init__(self, context: Context, config: dict = None):
        super().__init__(context)
        self.config = config or {}
        self.config.setdefault("dpi", 96)
        self.config.setdefault("quality", 90)
        self.config.setdefault("max_width", 0)  # 0=不缩放
        self._bg_tasks: set = set()
        self.weasyprint_ok = self._check_weasyprint()
        if not self.weasyprint_ok:
            logger.error("[html2img] weasyprint 未安装! pip install weasyprint")
        else:
            try:
                import fitz
                logger.info(f"[html2img] v1.4.0 weasyprint+fitz {fitz.__version__}, force_width={FORCE_WIDTH}px")
            except Exception:
                logger.error("[html2img] pymupdf 未安装! pip install pymupdf")
        try:
            TMP_DIR.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            logger.warning(f"[html2img] cannot create tmp dir: {e}")

    def _check_weasyprint(self) -> bool:
        try:
            import weasyprint
            return True
        except Exception as e:
            logger.debug(f"[html2img] weasyprint import failed: {e}")
            return False

    @staticmethod
    def _force_width(html: str, width: int = FORCE_WIDTH) -> str:
        """★ 强制 HTML body 宽度为 1280px
        - 已存在 body { width: X } -> 替换为 1280px
        - 没有则注入
        """
        original = html
        # 1. 替换 body {...} 里的 width (支持任意单位 px/em/%/rem/vw)
        html = re.sub(
            r'(body\s*\{[^}]*?)\bwidth\s*:\s*[^;}\n]+',
            rf'\1width: {width}px',
            html,
            flags=re.IGNORECASE | re.DOTALL,
        )
        # 2. 替换 html {...} 里的 width (有时 LLM 会写 html 而不是 body)
        html = re.sub(
            r'(html\s*\{[^}]*?)\bwidth\s*:\s*[^;}\n]+',
            rf'\1width: {width}px',
            html,
            flags=re.IGNORECASE | re.DOTALL,
        )
        # 3. 检查是否已经有 width: 1280px (在 body/html 块里)
        has_body_w = re.search(
            r'(?:body|html)\s*\{[^}]*width\s*:\s*' + str(width) + r'px',
            html, re.IGNORECASE | re.DOTALL,
        )
        if not has_body_w:
            # 4. 注入到 <style> 第一个
            injection = f'body {{ width: {width}px; margin: 0 auto; box-sizing: border-box; }}'
            if re.search(r'<style[^>]*>', html, re.IGNORECASE):
                html = re.sub(
                    r'(<style[^>]*>)',
                    rf'\1{injection}',
                    html, count=1, flags=re.IGNORECASE,
                )
            elif re.search(r'<head[^>]*>', html, re.IGNORECASE):
                html = re.sub(
                    r'(<head[^>]*>)',
                    rf'\1<style>{injection}</style>',
                    html, count=1, flags=re.IGNORECASE,
                )
            else:
                # 没 head/style, 在 <html> 后插
                html = re.sub(
                    r'(<html[^>]*>)',
                    rf'\1<head><style>{injection}</style></head>',
                    html, count=1, flags=re.IGNORECASE,
                )
        if html != original:
            logger.debug(f"[html2img] forced body width to {width}px")
        return html

    def _find_content_rect(self, page) -> "fitz.Rect | None":
        """多方法合并找内容边界 (blocks + drawings + images + words)
        ★ fix15: 过滤掉"整页大小"的 drawings (背景色干扰)"""
        rects = []
        try:
            for b in page.get_text("blocks"):
                if b[2] > b[0] and b[3] > b[1]:
                    rects.append(fitz.Rect(b[0], b[1], b[2], b[3]))
        except Exception as e:
            logger.debug(f"get_text blocks failed: {e}")
        try:
            for w in page.get_text("words"):
                if w[2] > w[0] and w[3] > w[1]:
                    rects.append(fitz.Rect(w[0], w[1], w[2], w[3]))
        except Exception as e:
            logger.debug(f"get_text words failed: {e}")
        try:
            for d in page.get_drawings():
                r = d.get("rect")
                if r and r.width > 0 and r.height > 0:
                    # ★ 过滤掉"整页大小"的背景 rect (body bg-color 这种)
                    if r.width >= page.rect.width * 0.95 and r.height >= page.rect.height * 0.95:
                        logger.debug(f"filter out full-page background rect: {r.width:.0f}x{r.height:.0f}")
                        continue
                    rects.append(r)
        except Exception as e:
            logger.debug(f"get_drawings failed: {e}")
        try:
            for img_info in page.get_images():
                bbox = page.get_image_bbox(img_info)
                if bbox and bbox.width > 0 and bbox.height > 0:
                    rects.append(bbox)
        except Exception as e:
            logger.debug(f"get_images failed: {e}")
        if not rects:
            return None
        content_rect = rects[0]
        for r in rects[1:]:
            content_rect = content_rect | r
        return content_rect

    def _find_text_max_y(self, page) -> float:
        """★ fix15: 找文本块的最大 y 坐标 (不受背景色干扰, 真正的内容高度)"""
        max_y = 0
        try:
            for b in page.get_text("blocks"):
                if b[3] > max_y:  # b[3] 是 y1
                    max_y = b[3]
        except Exception as e:
            logger.debug(f"find_text_max_y failed: {e}")
        return max_y

    def _is_full_page(self, rect, page) -> bool:
        """★ 判断 fitz 找到的是否是整页 (说明找的不准确, 实际是空白)"""
        if rect is None:
            return True
        return (
            rect.width >= page.rect.width * 0.95
            and rect.height >= page.rect.height * 0.95
        )

    def _numpy_crop_to_content(self, data: bytes, threshold: int = 250) -> bytes:
        """★ numpy 找非白边界裁剪 (比 ImageChops.difference 更稳, 接近白也能找到)
        threshold: 像素 RGB 任一通道 < threshold 算 "非白"
        """
        try:
            from PIL import Image
            import numpy as np
            img = Image.open(io.BytesIO(data)).convert("RGB")
            arr = np.array(img)
            mask = np.any(arr < threshold, axis=2)
            rows = np.any(mask, axis=1)
            cols = np.any(mask, axis=0)
            if rows.any() and cols.any():
                rmin, rmax = np.where(rows)[0][[0, -1]]
                cmin, cmax = np.where(cols)[0][[0, -1]]
                cropped = img.crop((cmin, rmin, cmax+1, rmax+1))
                logger.info(
                    f"[html2img] numpy cropped {img.width}x{img.height} -> {cropped.width}x{cropped.height}"
                )
                buf = io.BytesIO()
                cropped.save(buf, format="PNG", optimize=True)
                return buf.getvalue()
            logger.warning(f"[html2img] numpy: no non-white pixel found (all > {threshold})")
        except Exception as e:
            logger.warning(f"[html2img] numpy crop failed: {e}")
        return data

    def _render_sync(self, html_or_url: str) -> bytes:
        """v1.4.0 fix15: 强制 1280px + 过滤背景色 + 文本最大 y 兜底"""
        if not self.weasyprint_ok:
            raise RuntimeError("weasyprint 未安装! pip install weasyprint")
        try:
            from weasyprint import HTML, CSS
        except Exception as e:
            raise RuntimeError(f"weasyprint 导入失败: {e}")
        try:
            import fitz
        except Exception as e:
            raise RuntimeError(f"pymupdf 未安装! pip install pymupdf")

        is_url = html_or_url.startswith(("http://", "https://"))

        if not is_url:
            html_or_url = self._force_width(html_or_url, FORCE_WIDTH)

        override_css = CSS(string=f'@page {{ size: {FORCE_WIDTH}px 10000px; margin: 0; }}')

        ts = int(time.time() * 1000)
        pdf_path = TMP_DIR / f"out_{ts}.pdf"
        try:
            if is_url:
                HTML(url=html_or_url).write_pdf(str(pdf_path), stylesheets=[override_css])
            else:
                HTML(string=html_or_url).write_pdf(str(pdf_path), stylesheets=[override_css])
            if not pdf_path.exists() or pdf_path.stat().st_size < 100:
                raise RuntimeError(
                    f"PDF 渲染异常: exists={pdf_path.exists()}, "
                    f"size={pdf_path.stat().st_size if pdf_path.exists() else 0}"
                )

            doc = fitz.open(str(pdf_path))
            page = doc[0]
            dpi = int(self.config.get("dpi", 96))
            zoom = dpi / 72.0
            matrix = fitz.Matrix(zoom, zoom)
            page_w_pt = page.rect.width
            page_h_pt = page.rect.height

            # ★ 找内容边界 (fix15: 过滤掉整页背景色)
            content_rect = self._find_content_rect(page)
            content_rect = (content_rect & page.rect) if content_rect else None

            # 情况 A: fitz 找到了, 且不是整页 -> get_pixmap(clip=) 精确渲染
            if content_rect and not self._is_full_page(content_rect, page):
                pad = 5
                clip_rect = fitz.Rect(
                    max(0, content_rect.x0 - pad),
                    max(0, content_rect.y0 - pad),
                    min(page.rect.width, content_rect.x1 + pad),
                    min(page.rect.height, content_rect.y1 + pad),
                )
                if clip_rect.width > 5 and clip_rect.height > 5:
                    logger.info(
                        f"[html2img] A) fitz clip {clip_rect.width:.0f}x{clip_rect.height:.0f}pt "
                        f"from page {page_w_pt:.0f}x{page_h_pt:.0f}pt"
                    )
                    pix = page.get_pixmap(matrix=matrix, clip=clip_rect)
                    data = pix.tobytes("png")
                    doc.close()
                    return self._maybe_resize(data)
                logger.warning("[html2img] A) clip too small, fallback to text max y")
            elif content_rect:
                logger.warning(
                    f"[html2img] B) fitz found full page rect "
                    f"({content_rect.width:.0f}x{content_rect.height:.0f}pt), "
                    f"try text max y"
                )
            else:
                logger.warning("[html2img] C) fitz found nothing, try text max y")

            # ★ 情况 B/C: 用文本最大 y 兜底 (不受背景色干扰)
            text_max_y = self._find_text_max_y(page)
            if text_max_y > 100:  # 有真实文本内容
                actual_height = int(text_max_y) + 20  # 加 20pt padding
                actual_height = min(actual_height, 10000)
                logger.info(
                    f"[html2img] B/C) text max y {text_max_y:.0f}pt, "
                    f"render {FORCE_WIDTH}x{actual_height}pt"
                )
                clip = fitz.Rect(0, 0, FORCE_WIDTH, actual_height)
                pix = page.get_pixmap(matrix=matrix, clip=clip)
                data = pix.tobytes("png")
                doc.close()
                return self._maybe_resize(data)
            logger.warning("[html2img] B/C) no text found, fallback numpy")

            # 情况 D: 没找到内容, 渲染整页 + numpy 兜底
            pix = page.get_pixmap(matrix=matrix)
            data = pix.tobytes("png")
            doc.close()
            data = self._numpy_crop_to_content(data)
            return self._maybe_resize(data)
        finally:
            try:
                pdf_path.unlink(missing_ok=True)
            except Exception:
                pass

    def _maybe_resize(self, data: bytes) -> bytes:
        """可选: max_width 缩放 (默认 0=不缩放)"""
        try:
            from PIL import Image
            max_w = int(self.config.get("max_width", 0))
            if max_w <= 0:
                return data
            img = Image.open(io.BytesIO(data))
            if img.width <= max_w:
                return data
            ratio = max_w / img.width
            img = img.resize((max_w, int(img.height * ratio)), Image.LANCZOS)
            logger.info(f"[html2img] resized to {img.width}x{img.height}")
            buf = io.BytesIO()
            img.save(buf, format="PNG", optimize=True)
            return buf.getvalue()
        except Exception as e:
            logger.warning(f"[html2img] resize failed: {e}")
            return data

    async def _render(self, html_or_url: str) -> bytes:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._render_sync, html_or_url)

    async def _send_image_async(self, event, data: bytes):
        try:
            from astrbot.core.platform.sources.aiocqhttp.aiocqhttp_message_event import AiocqhttpMessageEvent
            bot = event.bot
            b64 = base64.b64encode(data).decode()
            img_seg = {"type": "image", "data": {"file": f"base64://{b64}"}}
            if isinstance(event, AiocqhttpMessageEvent):
                group_id = event.get_group_id()
                user_id = event.get_sender_id()
                if group_id:
                    await bot.call_action("send_group_msg", group_id=int(group_id), message=[img_seg])
                    return
                elif user_id:
                    await bot.call_action("send_private_msg", user_id=int(user_id), message=[img_seg])
                    return
            await event.send(event.chain_result([Image.fromBytes(data)]))
        except Exception as e:
            logger.error(f"[html2img] _send_image_async failed: {e}")
            try:
                await event.send(event.chain_result([Image.fromBytes(data)]))
            except Exception:
                pass

    @filter.command("html2img")
    async def html2img_cmd(self, event, url: str = ""):
        if not url or not url.strip():
            yield event.plain_result(
                f"🎨 HTML 转图片 (v1.4.0 fix12, 强制 {FORCE_WIDTH}px 宽, 不裁剪)\n\n"
                "用法:\n"
                "  /html2img <url>          截图 HTTP(S) URL\n"
                "  /html2img <HTML 源码>    渲染 HTML 字符串 (强制 1280px 宽)\n\n"
                "依赖: weasyprint + pymupdf (pip)\n"
                "注意: HTML body 宽度会被强制改为 1280px"
            )
            self._stop(event)
            return
        try:
            yield event.plain_result("🎨 渲染中 (通常 2-10 秒)...")
            data = await self._render(url.strip())
            logger.info(f"[html2img] cmd ok, size={len(data)//1024}KB")
            await event.send(event.chain_result([Image.fromBytes(data)]))
        except Exception as e:
            logger.error(f"[html2img] cmd failed: {e}")
            yield event.plain_result(f"❌ 渲染失败: {e}")
        self._stop(event)

    @filter.llm_tool(name="render_html")
    async def render_html_tool(self, event, html_or_url: str) -> str:
        """【html2img】把 HTML 渲染成图片发给用户

        适用场景: 赛况报告/数据卡片/排行榜/HTML 截图 等。

        ★ 强制 1280px 宽: 工具会自动把 HTML body 宽度改成 1280px, 你不用关心宽度,
          高度由内容自然撑开。

        ★ HTML 写法建议:
          <style>
            body { font-family: -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif; }
            .card { background: #fff; padding: 30px; }
            /* 不要写 body width, 工具会强制 1280px */
          </style>
          <div class="card">
            <h1>标题</h1>
            <p>内容</p>
          </div>

        Args:
            html_or_url(string): HTML 完整源码 (推荐) 或 http(s):// 开头的 URL
        """
        try:
            import fitz
        except Exception:
            return "❌ 依赖未装! pip install weasyprint pymupdf"
        if not self.weasyprint_ok:
            return "❌ weasyprint 未装! pip install weasyprint"
        try:
            data = await asyncio.wait_for(
                self._render(html_or_url), timeout=RENDER_TIMEOUT
            )
            await event.send(event.chain_result([Image.fromBytes(data)]))
            logger.info(f"[html2img] sync ok, size={len(data)//1024}KB")
            return "✅ 渲染完成, 图片已发送给用户"
        except asyncio.TimeoutError:
            logger.info("[html2img] render > 90s, switching to async")
            task = asyncio.create_task(self._bg_render(event, html_or_url))
            self._bg_tasks.add(task)
            task.add_done_callback(self._bg_tasks.discard)
            return "⏳ 渲染较慢, 完成后会自动发送图片"
        except Exception as e:
            logger.error(f"[html2img] llm_tool submit failed: {e}")
            return f"❌ 启动失败: {e}"

    async def _bg_render(self, event, html_or_url: str):
        try:
            logger.info(f"[html2img] bg_render start, len={len(html_or_url)}")
            data = await self._render(html_or_url)
            logger.info(f"[html2img] bg_render done, size={len(data)//1024}KB")
            await self._send_image_async(event, data)
        except Exception as e:
            logger.error(f"[html2img] bg_render failed: {e}")
            try:
                await event.send(event.plain_result(f"❌ HTML 渲染失败: {e}"))
            except Exception:
                pass
