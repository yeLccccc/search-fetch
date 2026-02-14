from baidusearch.baidusearch import search
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout
from markdownify import markdownify as md
from tqdm import tqdm
import os
import sys
import requests
import re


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
        self._open()

    def _open(self):
        if self._browser:
            return
        self._playwright = sync_playwright().start()
        self._browser = self._playwright.chromium.launch_persistent_context(
            user_data_dir=self.cache_dir,
            headless=True,
            args=['--disable-blink-features=AutomationControlled']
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

    def __del__(self):
        self.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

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

    def search(self, keyword, num_results=10):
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

        return results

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

    def _clean_markdown(self, text):
        if not text:
            return text

        text = re.sub(r'!\[.*?\]\(.*?\)', '[图片]', text)
        text = re.sub(r'<img[^>]*>', '[图片]', text, flags=re.IGNORECASE)
        text = re.sub(r'!\[data:image/[^]]+\]', '[图片]', text, flags=re.IGNORECASE)

        text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text)

        text = re.sub(r'\*\*([^*]+)\*\*', r'\1', text)
        text = re.sub(r'\*([^*]+)\*', r'\1', text)
        text = re.sub(r'__([^_]+)__', r'\1', text)

        text = re.sub(r'\n{3,}', '\n\n', text)

        lines = []
        for line in text.split('\n'):
            stripped = line.strip()
            if stripped in {'|', '---', '***'}:
                continue
            lines.append(line)

        return '\n'.join(lines)

    def format_for_llm(self, results, max_chars=6000):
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
                if len(content) > max_chars:
                    content = content[:max_chars] + f"\n...(已截断)"
                parts.append(f"内容:\n{content}")
            else:
                parts.append("状态: 抓取失败")

            if item.get('error'):
                parts.append(f"错误: {item['error']}")

            parts.append("")

        return '\n'.join(parts)


def main():
    sys.stdout.reconfigure(encoding='utf-8')

    try:
        with WebSearcher() as searcher:
            data = searcher.search("即梦 ai 绘图", num_results=3)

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
            print(searcher.format_for_llm(data))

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
