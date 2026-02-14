from baidusearch.baidusearch import search
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout
from markdownify import markdownify as md
from tqdm import tqdm
import os
import sys
import requests
import re
import time
import urllib.parse


class SearchError(Exception):
    pass


class URLResolveError(SearchError):
    pass


class PageFetchError(SearchError):
    pass


class WebSearcher:
    def __init__(self, cache_dir="./.browser"):
        self.cache_dir = cache_dir
        os.makedirs(self.cache_dir, exist_ok=True)
        self._browser = None
        self._playwright = None
        self.open()

    def login(self, url):
        if not url:
            raise ValueError("URL不能为空")
        self.close()
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch_persistent_context(
                    user_data_dir=self.cache_dir,
                    headless=False
                )
                page = browser.new_page()
                page.goto(url, timeout=60000)
                input("登录完成后按回车继续...")
                browser.close()
        finally:
            self._open()

    def search(self, keyword, num_results=10, max_chars=-1):
        if not keyword:
            raise ValueError("关键词不能为空")
        if num_results <= 0:
            raise ValueError("结果数量必须大于0")

        try:
            results = search(keyword, num_results=num_results)
        except Exception as e:
            raise SearchError(f"搜索失败: {e}")

        for item in tqdm(results, desc="抓取网页"):
            try:
                real_url = self._resolve_url(item["url"])
                item["markdown"] = self._fetch_page(real_url)
                item["error"] = None
            except Exception as e:
                item["markdown"] = None
                item["error"] = f"{type(e).__name__}: {str(e)[:50]}"

        formatted = self._format_search(results, max_chars=max_chars)
        return {"results": results, "formatted": formatted}

    def fetch(self, url, max_chars=-1):
        """统一使用 Playwright 获取网页内容或下载文件

        Returns:
            str: 网页返回 Markdown 文本，文件返回绝对路径
        """
        page = self._browser.new_page()

        try:
            response = page.goto(url, timeout=30000, wait_until="domcontentloaded")
        except Exception as e:
            # 如果触发了下载，等待并保存
            if "Download is starting" in str(e):
                with page.expect_download(timeout=30000) as download_info:
                    pass
                download = download_info.value
                return self._save_download(download, url)
            raise

        try:
            if not response:
                raise PageFetchError("无法访问URL")

            content_type = response.headers.get('content-type', '').lower()

            # HTML 页面：转换为 Markdown
            if 'text/html' in content_type:
                content = page.content()
                if not content or len(content) < 100:
                    raise PageFetchError("页面内容为空")
                markdown = md(content)
                cleaned = self._clean_markdown(markdown)
                if max_chars > 0 and len(cleaned) > max_chars:
                    cleaned = cleaned[:max_chars] + f"\n...(已截断)"
                return cleaned

            # 文件：下载到本地并返回路径
            file_bytes = response.body()
            return self._save_file(url, content_type, file_bytes)
        finally:
            if not page.is_closed():
                page.close()

    def open(self):
        if self._browser:
            return
        self._playwright = sync_playwright().start()
        self._browser = self._playwright.chromium.launch_persistent_context(
            user_data_dir=self.cache_dir,
            headless=True,
            viewport={'width': 1920, 'height': 1080},
            args=[
                '--disable-blink-features=AutomationControlled',
                '--disable-web-security',
                '--no-first-run',
                '--disable-dev-shm-usage',
                '--disable-background-timer-throttling',
                '--disable-backgrounding-occlusion',
                '--disable-features=VizDisplayCompositor',
                '--disable-features=IsolateOrigins',
            ],
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
        )

    def close(self):
        if self._browser:
            try:
                self._browser.close()
            except:
                pass
            self._browser = None
        if self._playwright:
            try:
                self._playwright.stop()
            except:
                pass
            self._playwright = None

    def _resolve_url(self, url):
        if not url:
            raise URLResolveError("URL为空")
        if "baidu.com/link?url=" in url:
            try:
                resp = requests.head(url, allow_redirects=True, timeout=10)
                return resp.url
            except requests.RequestException as e:
                raise URLResolveError(f"URL解析失败: {e}")
        return url

    def _fetch_page(self, url):
        page = self._browser.new_page()
        try:
            page.goto(url, timeout=30000, wait_until="domcontentloaded")
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        except PlaywrightTimeout:
            raise PageFetchError("加载超时")
        except Exception:
            raise PageFetchError("页面访问失败")

        try:
            content = page.content()
            if not content or len(content) < 100:
                raise PageFetchError("页面内容为空")
            return md(content)
        except Exception:
            raise PageFetchError("Markdown转换失败")
        finally:
            page.close()

    def _save_file(self, url, content_type, file_bytes):
        """保存文件到缓存目录，返回带前缀的绝对路径"""
        # 统一缓存目录
        cache_dir = "./_cache/files"
        os.makedirs(cache_dir, exist_ok=True)

        # 时间戳：年月日时分秒
        timestamp = time.strftime("%Y%m%d%H%M%S")

        # 提取文件名：优先从 URL，否则用时间戳
        parsed = urllib.parse.urlparse(url)
        filename = os.path.basename(parsed.path)

        if filename and '.' in filename:
            # URL 中有文件名，直接使用
            safe_filename = f"{timestamp}_{filename}"
        else:
            # 从 content-type 推断扩展名
            ext_map = {
                'image/jpeg': '.jpg', 'image/png': '.png', 'image/gif': '.gif',
                'image/webp': '.webp', 'image/svg+xml': '.svg',
                'application/pdf': '.pdf', 'application/zip': '.zip',
                'application/x-zip-compressed': '.zip'
            }
            mime = content_type.split(';')[0].strip()
            ext = ext_map.get(mime, '.bin')
            safe_filename = f"{timestamp}_file{ext}"

        # 保存文件
        cached_path = os.path.abspath(os.path.join(cache_dir, safe_filename))
        with open(cached_path, 'wb') as f:
            f.write(file_bytes)

        return f"文件: {cached_path}"

    def _save_download(self, download, url):
        """保存 Playwright Download 对象到缓存目录，返回带前缀的绝对路径"""
        # 统一缓存目录
        cache_dir = "./_cache/files"
        os.makedirs(cache_dir, exist_ok=True)

        # 时间戳：年月日时分秒
        timestamp = time.strftime("%Y%m%d%H%M%S")

        # 优先使用浏览器建议的文件名（包含正确的扩展名）
        suggested = download.suggested_filename
        safe_filename = f"{timestamp}_{suggested}"

        # 保存下载的文件
        cached_path = os.path.abspath(os.path.join(cache_dir, safe_filename))
        download.save_as(cached_path)

        return f"文件: {cached_path}"

    def clean_cache(self, days):
        """删除 _cache 目录中最近 N 天外的缓存文件

        Args:
            days: 保留最近天数，例如 7 表示保留最近 7 天的文件

        Returns:
            int: 删除的文件数量
        """
        cache_dir = "./_cache/files"
        if not os.path.exists(cache_dir):
            return 0

        now = time.time()
        cutoff_time = now - (days * 86400)  # 86400 秒 = 1 天
        deleted_count = 0

        for filename in os.listdir(cache_dir):
            filepath = os.path.join(cache_dir, filename)
            if os.path.isfile(filepath):
                file_mtime = os.path.getmtime(filepath)
                if file_mtime < cutoff_time:
                    try:
                        os.remove(filepath)
                        deleted_count += 1
                    except OSError:
                        pass

        return deleted_count

    def _clean_markdown(self, text):
        if not text:
            return text

        # 步骤1: 删除无效的导航/推荐行（整行删除）
        lines = text.split('\n')
        filtered_lines = []
        for line in lines:
            stripped = line.strip()
            # 删除空图片链接行: ![](http://...) 或 ![](data:...)
            if re.match(r'!\[\]\((https?://|data:)', stripped):
                continue
            # 删除 [[标题]](URL) 格式的行（导航链接）
            if re.match(r'\[\[.+?\]\(.+?\)', stripped):
                continue
            # 删除图片搜索链接行: 包含 (http://image.baidu.com/search/...)
            if 'image.baidu.com/search/' in line:
                continue
            filtered_lines.append(line)
        text = '\n'.join(filtered_lines)

        # 步骤2: 处理特殊中文方括号 [[标题]](url) -> 标题
        # 先移除URL，再移除[[ ]]符号
        text = re.sub(r'\[\[.+?\]\(.+?\)', '', text)     # [[title]](url) -> (删除整行)
        text = re.sub(r'\[\[([^\]]+)\]\]', r'\1', text)   # [[title]] -> title

        # 步骤3: 标准Markdown图片 -> [图片]
        text = re.sub(r'!\[.+?\]\(.+?\)', '[图片]', text)

        # 步骤3.5: 删除所有剩余的 ![]() 空图片链接
        text = re.sub(r'!\[\]\([^)]*\)', '', text)

        # 步骤4: HTML img标签 -> [图片]
        text = re.sub(r'<img[^>]*>', '[图片]', text, flags=re.IGNORECASE)

        # 步骤5: 提取链接文本，保留 [text](url) -> text
        # 注意: 不会匹配 [[ ]] 因为上面已经处理
        text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text)

        # 步骤6: 移除行内格式标记，保留文本内容
        text = re.sub(r'\*\*([^*]+)\*\*', r'\1', text)  # **bold** -> bold
        text = re.sub(r'\*([^*]+)\*', r'\1', text)      # *italic* -> italic
        text = re.sub(r'__([^_]+)__', r'\1', text)       # __bold__ -> bold

        # 步骤6.5: 删除所有剩余的 [[...]] 和 [[...]] 格式
        text = re.sub(r'\[\[[^\]]+\]\]', r'', text)   # [[...]] -> delete
        text = re.sub(r'\[\[([^\]]+)\]', r'\1', text)   # [[...]] -> ...

        # 步骤7: 规范化换行（3个及以上连续换行 -> 2个换行）
        text = re.sub('\n{3,}', '\n\n', text)

        # 步骤8: 移除无意义的表格/分隔符行
        lines = []
        for line in text.split('\n'):
            stripped = line.strip()
            # 跳过纯分隔符行（只由 |、-、*、空格组成）
            if stripped and all(c in '|-* ' for c in stripped):
                continue
            lines.append(line)

        return '\n'.join(lines)

    def _format_search(self, results, max_chars=-1):
        if not results:
            return "搜索结果为空"

        parts = [f"## 搜索结果 ({len(results)}条)\n"]

        for i, item in enumerate(results, 1):
            parts.append(f"### [{i}] {item.get('title', 'N/A')}")
            parts.append(f"来源: {item.get('url', 'N/A')}")

            abstract = item.get('abstract', '').strip()
            if abstract:
                abstract = ' '.join(abstract.split())
                parts.append(f"摘要: {abstract[:150]}")

            markdown = item.get('markdown')
            if markdown:
                cleaned = self._clean_markdown(markdown)
                lines = [ln for ln in cleaned.split('\n') if ln.strip()]
                content = '\n'.join(lines)
                if max_chars > 0 and len(content) > max_chars:
                    content = content[:max_chars] + f"\n...(已截断)"
                parts.append(f"内容:\n{content}")
            else:
                parts.append("状态: 抓取失败")

            if item.get('error'):
                parts.append(f"错误: {item['error']}")

            parts.append("")

        return '\n'.join(parts)

    def __del__(self):
        self.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

def main():
    sys.stdout.reconfigure(encoding='utf-8')

    try:
        with WebSearcher() as searcher:
            result = searcher.search("ai agent 人类记忆机制 论文综述", num_results=3, max_chars=20000)
            data = result["results"]
            formatted = result["formatted"]

            print("\n" + "=" * 60)
            print(f"{'序号':<4} {'状态':<6} {'标题'}")
            print("=" * 60)

            for i, item in enumerate(data, 1):
                status = "OK" if item["markdown"] else "FAIL"
                title = item['title'][:40]
                print(f"{i:<4} {status:<6} {title}")

                if item.get("error"):
                    print(f"     错误: {item['error']}")

            print("=" * 60)
            success_count = sum(1 for i in data if i['markdown'])
            print(f"\n成功: {success_count}/{len(data)}")

            print("\n" + "=" * 60)
            print("LLM输入格式:")
            print("=" * 60)
            with open("result.md","w+",encoding="utf8") as f:
                f.write(formatted)
            print(formatted)

    except ValueError as e:
        print(f"参数错误: {e}", file=sys.stderr)
        sys.exit(1)
    except SearchError as e:
        print(f"搜索错误: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"未知错误: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
