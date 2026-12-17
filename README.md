# LearnOpenGL 本地双语镜像

[learnopengl.com](https://learnopengl.com/) 的完整离线镜像 + 中英双语交互层。

## 使用

双击 `启动本地服务.bat`（或手动执行）：

```
cd site
python -m http.server 8001 --bind 127.0.0.1
```

浏览器打开 <http://127.0.0.1:8001>。端口可以随意换（本机 8000 已被占用，所以默认用 8001）；不加 `--bind` 的话服务会对局域网开放。

> 需要通过 HTTP 访问；直接双击 HTML 文件（file://）时翻译加载不出来。

## 功能

- **原版布局**：页面结构、CSS、JS、图片、MathJax 公式全部本地化，与原站一致（已剥离广告 / Disqus / 统计脚本）。
- **语言切换**：右上角胶囊按钮 `EN / 中文 / 双语`（手机上在顶部栏右侧），选择持久保存（localStorage），左侧导航在中文/双语模式下同步翻译。
- **点击段落切换**：鼠标悬停出现虚线框的段落都可点击，单独把该段在 中/英 之间翻转；双语模式下点击可隐藏/显示该段的中文对照。
- **划词操作**：在正文中选中一段文字，弹出浮层：
  - `朗读`：浏览器语音合成（Web Speech API，英文 en-US / 中文 zh-CN 自动判别）
  - `翻译`：显示该段落另一种语言的完整内容
- **公式**：切换段落后自动重新渲染 MathJax。
- **手机适配**：窗口窄于 1180px 时切换单列布局：顶部栏左侧的 `☰ 目录` 按钮打开章节抽屉（首次打开自动展开当前章节），正文、图片、视频、表格自适应宽度，超长的代码和公式在各自的框内横向滑动。桌面宽度下布局与原来一致。

## 在线访问（GitHub Pages）

站点发布在 <https://forest-clound.github.io/LearningOpenGL/>。推送 `main` 后，`.github/workflows/pages.yml` 会自动构建并发布。

仓库里的 `site/` 使用根相对路径（`/img/...`），只有在域名根路径下才能工作；而 GitHub Pages 的项目站点位于子路径 `/LearningOpenGL/` 下。所以发布前由 `tools/build_pages.py` 把 `site/` 生成为 `dist/`：给所有链接加上该前缀，并补上 `.nojekyll`、`404.html`、`robots.txt`。`dist/` 是构建产物，不进仓库。

需要手动重新部署时（例如修改了 Pages 设置之后）：Actions → Deploy GitHub Pages → Run workflow。

## 目录结构

```
site/                 站点源文件（本地预览时直接 HTTP 服务的目录）
  lang/               自建双语层：lang.js / lang.css / responsive.css（窄屏布局）/ nav-cn.json
    translations/     每页的段落级中文翻译 JSON（按 data-blk 编号对齐）
  js/mathjax/         MathJax 2.7 本地发行版（离线公式渲染）
dist/                 发布产物（build_pages.py 生成，不进仓库）
crawl_en/ crawl_cn/   爬取的原始页面（EN 原站 / LearnOpenGL-CN）
manifests/            段落清单、对齐映射、翻译覆盖率
tools/                全部构建脚本（Python）
  crawl_en.py         爬取并镜像 EN 站（剥离广告、注入双语层）
  crawl_cn.py         爬取 CN 翻译源
  align.py            段落级对齐（Needleman-Wunsch，代码块/图片做锚点）
  build_pages.py      生成 dist/（加子路径前缀，供 GitHub Pages 发布）
.github/workflows/    GitHub Pages 发布工作流
```

重新构建流程：`python -I tools/crawl_en.py && python -I tools/crawl_cn.py && python -I tools/align.py`

## 翻译来源与版权

- 英文原作：[LearnOpenGL](https://learnopengl.com/) by Joey de Vries，[CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)。
- 中文翻译主体：[LearnOpenGL-CN](https://learnopengl-cn.github.io/) 社区项目（同一协议），按段落对齐方式复用其译文。
- 社区翻译未覆盖的部分（Guest Articles 大部分章节、原站更新新增段落等，约 720 段）为本镜像逐段人工补译，补丁保存在 `manifests/patches/`。
- **覆盖率：4104/4140 可翻译段（99.1%）**，全部 78 个内容页面均支持双语。剩余未译段落均为纯术语标题（PCF、BRDF、gl_VertexID、GLFW 等专有名词，按惯例保留英文）。
- 仅作个人学习用途，请勿用于商业分发。
- `site/book/book_pdf.pdf` 是作者的印刷版（ALL RIGHTS RESERVED，不在上述协议内）：只保留在本地，不提交到仓库，发布时该链接指向原站。

## 已知限制

- `<table>` 表格与代码块不参与翻译（保持英文原样）。
- 划词“翻译”显示的是所选段落整体的对照文本（非逐句机器翻译），保证离线可用、无 API 依赖。
- 补译部分（Guest Articles 等）为追求术语风格一致尽力校对，如发现个别不通顺处可对照英文原文。
- 窄屏下的章节抽屉和超宽公式的滚动框依赖 JavaScript；禁用 JS 时章节目录直接显示在正文上方。
