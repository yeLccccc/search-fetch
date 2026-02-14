# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

A web search engine wrapper that combines Baidu search with full-page content fetching. Searches Baidu for results, then fetches each page's complete content using Playwright browser automation and converts to Markdown. Designed for LLM RAG applications with formatted output.

**Note**: This is a Chinese-language project (comments and error messages in Chinese).

## Architecture

### Main Component

**web_search.py**: Single source file providing `WebSearcher` class

**Core workflow**:
1. `search()` - Calls `baidusearch` to get Baidu results (title, URL, abstract), returns `{"results": [...], "formatted": "..."}`
2. `_resolve_url()` - Resolves Baidu redirect URLs (`baidu.com/link?url=`) to real URLs
3. `_fetch_page()` - Fetches full page using Playwright persistent browser, converts to Markdown via `markdownify`
4. `_format_search()` - Internal method that formats results with cleaned Markdown for LLM input
5. `fetch(url, max_chars=-1)` - Universal fetcher using playwright for content-type detection:
   - Baidu image detail pages: extracts real image URL from `objurl`, downloads file
   - Other URLs: uses playwright to detect content-type (HTML vs file)
   - Files: downloads to `_cache/{category}/` (images/documents/archives), returns absolute path
   - Web pages: returns cleaned Markdown, truncates if `max_chars > 0`

**Key features**:
- **Persistent browser context**: Stored in `.browser/` directory, supports authenticated sites
- **Interactive login**: `login()` opens headed browser for manual login (e.g., login to paywalled sites)
- **Progress tracking**: Uses `tqdm` to show fetch progress
- **Error handling**: Custom exceptions (`SearchError`, `URLResolveError`, `PageFetchError`), errors stored per-result
- **Markdown cleaning**: `_clean_markdown()` removes images, normalizes formatting, truncates tables
- **Universal content fetching**: `fetch()` uses playwright to detect content-type, auto-categorizes downloads into `_cache/{images|documents|archives}/`

## Development

### Python Environment

Uses `uv` with Python 3.12:

```bash
# Create venv (already created)
uv venv .venv --python 3.12

# Install dependencies
uv pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# Install Playwright browser (required on first run)
.venv/Scripts/python.exe -m playwright install chromium
```

### Running Scripts

Always use virtual environment Python:

```bash
# Run main script (outputs to result.md)
.venv/Scripts/python.exe web_search.py
```

**Important**: Always use `WebSearcher` as a context manager (`with WebSearcher() as searcher:`) to ensure proper browser cleanup.

### Usage Example

```python
from web_search import WebSearcher

# Context manager ensures browser cleanup
with WebSearcher() as searcher:
    # Search returns dict with raw results and formatted output
    result = searcher.search("关键词", num_results=10)
    results = result["results"]      # List of result dicts
    formatted = result["formatted"]  # LLM-formatted Markdown string

    # Access individual result fields: title, url, abstract, markdown, error
    for item in results:
        print(item['title'])
        if item.get('error'):
            print(f"Error: {item['error']}")

# Fetch a single URL directly
with WebSearcher() as searcher:
    # Web page: returns Markdown
    markdown = searcher.fetch("https://example.com")
    # With character limit
    markdown = searcher.fetch("https://example.com", max_chars=5000)
    # Image/PDF/Archive: downloads to _cache/{category}/ and returns absolute path
    file_path = searcher.fetch("https://example.com/photo.jpg")
    # Result: _cache/images/TIMESTAMP_photo.jpg
```

### Dependencies

Key packages in `requirements.txt`:
- `baidusearch` - Baidu search scraping
- `playwright` - Browser automation for page fetching
- `markdownify` - HTML to Markdown conversion
- `tqdm` - Progress bars

Transitive dependencies (installed by above):
- `requests` - HTTP client for URL resolution
- `beautifulsoup4` + `lxml` - HTML parsing (via baidusearch/markdownify)

### Browser Data

- `.browser/` - Playwright persistent context (cookies, localStorage, session data)
- `_cache/files/` - Downloaded files cache (images, PDFs, archives, etc.), with timestamp-prefixed filenames
- Both directories should be gitignored and are safe to delete if reset needed

## Coding Style

**Follow these principles strictly:**

1. **简单简洁直接** - Write straightforward code, avoid over-engineering
2. **不创建多余文件** - Only create files that are absolutely necessary
3. **文件命名优雅** - Use clear, concise, English lowercase names (e.g., `web_search.py`, not `baidu_search_engine_wrapper.py`)
4. **文件放置规整** - Keep project root clean, organize files by purpose

**Examples:**
- ❌ Don't: Create separate `config.py`, `utils.py`, `constants.py` for a 10-line script
- ✅ Do: Put everything in one file if it's simple and cohesive
- ❌ Don't: `search_baidu_results.py`, `SearchBaidu.py`, `search-baidu.py`
- ✅ Do: `search.py` or `web_search.py`

## Usage Notes

- `main()` outputs search results table to **stdout** and LLM-formatted content to `result.md` file
- `login(url)` opens a headed browser for manual authentication (useful for paywalled sites), press Enter after completing login
- `fetch(url)` behavior:
  - Uses playwright to detect content-type (HTML vs file)
  - Files are downloaded to `_cache/files/` with timestamp prefix
  - Baidu image detail pages: extracts real URL from `objurl`, downloads file
  - Returns `"文件: 绝对路径"` for files, cleaned Markdown for web pages
- Baidu may block scraping requests; if `baidusearch` fails, the search will fail
- Playwright fetch has 30s timeout per page; slow sites may timeout
- Markdown conversion preserves text content but strips images (replaced with `[图片]`)
- `search()` truncates content to 6000 chars per result by default (configurable via `max_chars`)
- `fetch()` returns full content by default, set `max_chars > 0` to truncate
- `.browser/` and `_cache/` directories should be gitignored (contain session data and cached files)
- Error messages in code are in Chinese (e.g., `URLResolveError`, `PageFetchError`)
