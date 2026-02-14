from baidusearch.baidusearch import search
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout, Error as PlaywrightError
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
    # 类常量
    MAX_ERROR_LENGTH = 500
    MAX_ABSTRACT_LENGTH = 500
    FILE_CACHE_DIR = "./_cache/files"

    # 预编译正则表达式（性能优化）
    _RE_EMPTY_IMG_LINK = re.compile(r'!\[\]\((https?://|data:)')
    _RE_NAV_LINK = re.compile(r'\[\[.+?\]\(.+?\)')
    _RE_IMAGE_LINK = re.compile(r'!\[.+?\]\(.+?\)')
    _RE_EMPTY_IMG = re.compile(r'!\[\]\([^)]*\)')
    _RE_HTML_IMG = re.compile(r'<img[^>]*>', re.IGNORECASE)
    _RE_MD_LINK = re.compile(r'\[([^\]]+)\]\([^)]+\)')
    _RE_BOLD = re.compile(r'\*\*([^*]+)\*\*')
    _RE_ITALIC = re.compile(r'\*([^*]+)\*')
    _RE_BOLD2 = re.compile(r'__([^_]+)__')
    _RE_DOUBLE_BRACKET = re.compile(r'\[\[[^\]]+\]\]')
    _RE_DOUBLE_BRACKET_CONTENT = re.compile(r'\[\[([^\]]+)\]')
    _RE_MULTI_NEWLINE = re.compile(r'\n{3,}')
    _RE_TABLE_SEPARATOR = re.compile(r'^[\s|*-]+$')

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
            self.open()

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
                item["error"] = f"{type(e).__name__}: {str(e)[:self.MAX_ERROR_LENGTH]}"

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
        except PlaywrightError as e:
            # 如果触发了下载，等待并保存
            if "download" in str(e).lower():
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

    def clean_cache(self, days):
        """删除 _cache 目录中最近 N 天外的缓存文件

        Args:
            days: 保留最近天数，例如 7 表示保留最近 7 天的文件

        Returns:
            int: 删除的文件数量
        """
        cache_dir = self.FILE_CACHE_DIR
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
        except Exception as e:
            raise PageFetchError(f"页面访问失败: {e}")

        try:
            content = page.content()
            if not content or len(content) < 100:
                raise PageFetchError("页面内容为空")
            return md(content)
        except Exception as e:
            raise PageFetchError(f"Markdown转换失败: {e}")
        finally:
            page.close()

    def _get_cache_path(self, filename):
        """生成缓存文件的绝对路径"""
        cache_dir = self.FILE_CACHE_DIR
        os.makedirs(cache_dir, exist_ok=True)
        timestamp = time.strftime("%Y%m%d%H%M%S")
        safe_filename = f"{timestamp}_{filename}"
        return os.path.abspath(os.path.join(cache_dir, safe_filename))

    def _save_file(self, url, content_type, file_bytes):
        """保存文件到缓存目录，返回带前缀的绝对路径"""
        # 提取文件名：优先从 URL，否则用时间戳
        parsed = urllib.parse.urlparse(url)
        filename = os.path.basename(parsed.path)

        if not filename or '.' not in filename:
            # 从 content-type 推断扩展名
            ext_map = {
                'image/jpeg': '.jpg', 'image/png': '.png', 'image/gif': '.gif',
                'image/webp': '.webp', 'image/svg+xml': '.svg',
                'application/pdf': '.pdf', 'application/zip': '.zip',
                'application/x-zip-compressed': '.zip'
            }
            mime = content_type.split(';')[0].strip()
            ext = ext_map.get(mime, '.bin')
            filename = f"file{ext}"

        cached_path = self._get_cache_path(filename)
        with open(cached_path, 'wb') as f:
            f.write(file_bytes)
        return f"文件: {cached_path}"

    def _save_download(self, download, url):
        """保存 Playwright Download 对象到缓存目录，返回带前缀的绝对路径"""
        cached_path = self._get_cache_path(download.suggested_filename)
        download.save_as(cached_path)
        return f"文件: {cached_path}"

    def _clean_markdown(self, text):
        if not text:
            return text

        # 步骤1: 删除无效的导航/推荐行（整行删除）
        lines = text.split('\n')
        filtered_lines = []
        for line in lines:
            stripped = line.strip()
            # 删除空图片链接行: ![](http://...) 或 ![](data:...)
            if self._RE_EMPTY_IMG_LINK.match(stripped):
                continue
            # 删除 [[标题]](URL) 格式的行（导航链接）
            if self._RE_NAV_LINK.match(stripped):
                continue
            # 删除图片搜索链接行: 包含 (http://image.baidu.com/search/...)
            if 'image.baidu.com/search/' in line:
                continue
            filtered_lines.append(line)
        text = '\n'.join(filtered_lines)

        # 步骤2: 处理特殊中文方括号 [[标题]](url) -> 标题
        # 先移除URL，再移除[[ ]]符号
        text = self._RE_NAV_LINK.sub('', text)                    # [[title]](url) -> (删除整行)
        text = self._RE_DOUBLE_BRACKET_CONTENT.sub(r'\1', text)   # [[title]] -> title

        # 步骤3: 标准Markdown图片 -> [图片]
        text = self._RE_IMAGE_LINK.sub('[图片]', text)

        # 步骤3.5: 删除所有剩余的 ![]() 空图片链接
        text = self._RE_EMPTY_IMG.sub('', text)

        # 步骤4: HTML img标签 -> [图片]
        text = self._RE_HTML_IMG.sub('[图片]', text)

        # 步骤5: 提取链接文本，保留 [text](url) -> text
        # 注意: 不会匹配 [[ ]] 因为上面已经处理
        text = self._RE_MD_LINK.sub(r'\1', text)

        # 步骤6: 移除行内格式标记，保留文本内容
        text = self._RE_BOLD.sub(r'\1', text)   # **bold** -> bold
        text = self._RE_ITALIC.sub(r'\1', text)  # *italic* -> italic
        text = self._RE_BOLD2.sub(r'\1', text)  # __bold__ -> bold

        # 步骤6.5: 删除所有剩余的 [[...]] 和 [[...]] 格式
        text = self._RE_DOUBLE_BRACKET.sub(r'', text)              # [[...]] -> delete
        text = self._RE_DOUBLE_BRACKET_CONTENT.sub(r'\1', text)    # [[...]] -> ...

        # 步骤7: 规范化换行（3个及以上连续换行 -> 2个换行）
        text = self._RE_MULTI_NEWLINE.sub('\n\n', text)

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
                parts.append(f"摘要: {abstract[:self.MAX_ABSTRACT_LENGTH]}")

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
