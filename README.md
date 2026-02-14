# Web Search Engine Wrapper

基于 Baidu 搜索 + Playwright 的网页内容抓取工具，为 LLM RAG 应用提供结构化的搜索结果。

## 特性

- 🔍 **百度搜索集成** - 使用 `baidusearch` 获取搜索结果
- 🌐 **完整页面抓取** - Playwright 浏览器自动化获取完整页面内容
- 📄 **Markdown 转换** - 自动将 HTML 转换为 Markdown 格式
- 📁 **智能文件下载** - 自动识别并下载图片、PDF、压缩包等文件
- 💾 **持久化会话** - 支持登录状态的保持（如付费墙网站）
- 🧹 **内容清洗** - 自动清理图片、导航等无关内容
- 📊 **进度显示** - 使用 `tqdm` 显示抓取进度

## 适用场景

- LLM RAG 应用数据源
- 网站内容批量抓取
- 自动化数据采集
- 文献/资料收集

## 环境要求

- Python 3.12+
- Windows/Linux/macOS

## 快速开始

### 1. 安装依赖

```bash
# 创建虚拟环境（推荐）
uv venv .venv --python 3.12

# 安装依赖
uv pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 安装 Playwright 浏览器（首次运行必须）
.venv/Scripts/python.exe -m playwright install chromium
```

### 2. 基本使用

```python
from web_search import WebSearcher

# 搜索并抓取网页
with WebSearcher() as searcher:
    result = searcher.search("AI agent memory", num_results=5, max_chars=6000)

    # 获取结果
    results = result["results"]      # 原始结果列表
    formatted = result["formatted"]  # LLM 格式化的 Markdown

    # 遍历结果
    for item in results:
        print(item['title'])
        if item.get('markdown'):
            print(item['markdown'])
        if item.get('error'):
            print(f"Error: {item['error']}")
```

### 3. 单个 URL 抓取/下载

```python
from web_search import WebSearcher

with WebSearcher() as searcher:
    # 网页：返回 Markdown
    markdown = searcher.fetch("https://example.com")

    # 带字符限制
    markdown = searcher.fetch("https://example.com", max_chars=5000)

    # 文件：自动下载并返回路径
    file_path = searcher.fetch("https://example.com/photo.jpg")
    # 结果：文件: C:\path\to\20260214123456_photo.jpg
```

### 4. 手动登录（用于付费墙网站）

```python
from web_search import WebSearcher

with WebSearcher() as searcher:
    # 打开有头浏览器，手动登录
    searcher.login("https://paywalled-site.com")

    # 登录后可正常抓取付费内容
    content = searcher.fetch("https://paywalled-site.com/premium-article")
```

## 项目结构

```
search_fetch/
├── web_search.py       # 核心代码
├── requirements.txt    # 依赖列表
├── README.md          # 项目说明
├── .browser/          # Playwright 持久化数据（自动生成）
└── _cache/            # 下载文件缓存（自动生成）
    └── files/         # 图片/PDF/压缩包等
```

## API 参考

### WebSearcher 类

#### `__init__(cache_dir="./.browser")`
初始化搜索器，指定浏览器数据目录。

#### `search(keyword, num_results=10, max_chars=-1)`
搜索并抓取网页内容。

- **参数**：
  - `keyword` (str): 搜索关键词
  - `num_results` (int): 返回结果数量，默认 10
  - `max_chars` (int): 每个结果的字符限制，-1 表示不限制
- **返回**：
  ```python
  {
      "results": [  # 结果列表
          {
              "title": "标题",
              "url": "URL",
              "abstract": "摘要",
              "markdown": "Markdown 内容",
              "error": "错误信息（如有）"
          }
      ],
      "formatted": "LLM 格式化的 Markdown 字符串"
  }
  ```

#### `fetch(url, max_chars=-1)`
获取单个 URL 内容或下载文件。

- **参数**：
  - `url` (str): 目标 URL
  - `max_chars` (int): 字符限制，-1 表示不限制
- **返回**：
  - 网页：Markdown 字符串
  - 文件：`"文件: 绝对路径"`

#### `login(url)`
打开有头浏览器进行手动登录。

- **参数**：
  - `url` (str): 需要登录的网站 URL

#### `clean_cache(days)`
清理 N 天前的缓存文件。

- **参数**：
  - `days` (int): 保留最近天数
- **返回**：删除的文件数量

## 配置说明

### 浏览器参数

默认使用以下 Chromium 启动参数（可在 `open()` 方法中修改）：

```python
args=[
    '--disable-blink-features=AutomationControlled',  # 避免被检测为机器人
    '--disable-web-security',
    '--no-first-run',
    '--disable-dev-shm-usage',
]
```

### 缓存目录配置

修改类属性可调整缓存位置：

```python
class WebSearcher:
    FILE_CACHE_DIR = "./_cache/files"  # 文件缓存目录
    MAX_ERROR_LENGTH = 500             # 错误信息最大长度
    MAX_ABSTRACT_LENGTH = 500           # 摘要最大长度
```

## 常见问题

### 1. 搜索失败

百度可能限制爬虫，尝试：
- 减少单次搜索数量
- 增加请求间隔

### 2. 页面抓取超时

默认 30 秒超时，可在 `fetch()` 和 `_fetch_page()` 中调整：
```python
page.goto(url, timeout=60000)  # 改为 60 秒
```

### 3. 浏览器无法启动

确保已安装 Playwright 浏览器：
```bash
.venv/Scripts/python.exe -m playwright install chromium
```

### 4. 中文乱码

确保使用 UTF-8 编码：
```python
sys.stdout.reconfigure(encoding='utf-8')
```

## 依赖说明

```
baidusearch       # 百度搜索
playwright        # 浏览器自动化
markdownify       # HTML → Markdown
tqdm              # 进度条
requests          # HTTP 请求
beautifulsoup4    # HTML 解析（baidusearch 依赖）
lxml              # HTML 解析器（baidusearch 依赖）
```

## 许可证

MIT License