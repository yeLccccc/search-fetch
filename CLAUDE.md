# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a simple Baidu search engine wrapper that uses the `baidusearch` package to scrape search results from Baidu.com. The project provides a simple Python API to search Baidu and retrieve structured results including title, URL, and abstract.

## Architecture

### Main Component

**baidu.py**: The only source file in the root directory. It provides:
- `get_search_results(keyword, num_results=10)`: Main function to search Baidu
  - Returns a list of dictionaries with keys: `title`, `url`, `abstract`, `rank`

### Dependency: baidusearch Package

The core functionality is provided by the `baidusearch` package (installed in `.venv`), which:

1. **Makes HTTP requests to Baidu** using:
   - `requests.Session()` with custom headers to mimic browser behavior
   - Multiple user agents for rotation to avoid blocking
   - URL pattern: `https://www.baidu.com/s?ie=utf-8&tn=baidu&wd={keyword}`

2. **Parses HTML responses** using:
   - `BeautifulSoup` with `lxml` parser
   - Searches for `div.c-container` elements in `#content_left`
   - Extracts title, URL, and abstract based on different result templates (`xpath-log`, `result-op`, `se_com_default`, `se_st_com_abstract`)

3. **Handles pagination**:
   - Finds next page link via `a.n` elements
   - Continues fetching until `num_results` is reached or no more pages

### HTML Parsing Strategy

The parser handles multiple Baidu result layouts:
- **xpath-log results**: Uses `h3 > a` for title/url, `div.c-abstract` for description
- **result-op results**: Special layout, similar extraction pattern
- **Default results**: Falls back to extracting text directly from div contents

## Development

### Python Environment

The project uses `uv` for virtual environment management with Python 3.12:

```bash
# Create/activate venv (already created)
uv venv .venv --python 3.12

# Install dependencies
uv pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

### Running Scripts

Always use the virtual environment Python:

```bash
# Run the main script
.venv/Scripts/python.exe baidu.py
```

### Dependencies

Key packages (installed in `.venv`):
- `baidusearch` (1.0.3): Baidu search scraping library
- `requests` (2.32.5): HTTP client
- `beautifulsoup4` (4.14.3): HTML parsing
- `lxml` (6.0.2): XML/HTML parser

## Coding Style

**Follow these principles strictly:**

1. **简单简洁直接** - Write straightforward code, avoid over-engineering
2. **不创建多余文件** - Only create files that are absolutely necessary
3. **文件命名优雅** - Use clear, concise, English lowercase names (e.g., `baidu.py`, not `baidu_search_engine.py`)
4. **文件放置规整** - Keep project root clean, organize files by purpose

**Examples:**
- ❌ Don't: Create separate `config.py`, `utils.py`, `constants.py` for a 10-line script
- ✅ Do: Put everything in one file if it's simple and cohesive
- ❌ Don't: `search_baidu_results.py`, `SearchBaidu.py`, `search-baidu.py`
- ✅ Do: `baidu.py` or `search.py`

## Usage Notes

- The baidusearch package is pre-installed in `.venv` but not in `requirements.txt`
- Search results are limited by Baidu's anti-scraping measures
- The package returns abstract text truncated to 300 characters (`ABSTRACT_MAX_LENGTH`)
- If results are incomplete, Baidu may have blocked the requests (check headers/user-agent)
