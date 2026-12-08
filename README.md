# Xinlin Ge · 个人主页

[打开主页](https://ceiling-dsk.github.io/EDPS_XinlinGe/) · [论文阅读博客](https://ceiling-dsk.github.io/EDPS_XinlinGe/blog/)

## 在网页上写一篇笔记

在博客首页点击 **Writing desk**，用自己的账号登录后可以边读 PDF 边写笔记。也可以直接在 GitHub 添加 Markdown 文件。[打开私有写作台](https://xinlin-private-worklog.trail-lab-5383.chatgpt.site/writing/)

在正文中可以用 `\(L_{D_c}\)` 或 `$L_{D_c}$` 写行内公式，用 `\[...\]` 或 `$$...$$` 写独立一行的公式。反引号里的公式示例会保留为代码。

要让读者直接看论文，在发布前预览里选择公开已上传的 PDF，或填写已有的公开 PDF 直链。发布后，文章会自动显示论文第一页。访客可以点预览放大、翻页，也可以用 **Open PDF** 打开原文件。外部网站限制预览时，文章仍会保留原文件链接。仅上传到草稿时，附件保存在私有写作台。手动编辑 Markdown 时，`paper_url` 可保留 DOI，`pdf_url` 单独填写 HTTPS 的 PDF 直链。

1. 打开仓库的 `_notes` 文件夹，复制一篇示例的内容。点击 **Add file → Create new file**，输入简短、固定的文件名，例如 `lak-learning-feedback.md`。它的公开链接会以 `/blog/lak-learning-feedback/` 结尾。[查看 Markdown 示例](_notes/codeaid.md)
2. 在开头的两行 `---` 之间填写笔记标题、摘要、笔记发表日期（`YYYY-MM-DD`）、发表来源（`venue`）、来源类型（`venue_type`）、论文年份、论文原题、作者及原文链接。来源名称可以填写会议、期刊、预印本平台或其他出处，类型分别写 `conference`、`journal`、`preprint` 或 `other`。主题标签可写作 `tags: ["AI tutors", "自我调节学习"]`，还没决定标签时可留作 `tags: []`。早期阅读笔记可以先留空发表来源、年份或论文链接。自己的笔记填写 `sample: false`，中文笔记保留 `language: "zh-CN"`。在第二行 `---` 下写正文，用 `##` 开始一个小节。
3. 选择 **Commit changes**，提交或合并到 `main`。GitHub Pages 会更新文章独立页面、来源与主题标签筛选，以及首页最近两篇笔记。可以在仓库的 **Actions → Research Radar and GitHub Pages** 查看发布进度。

修改已发表的笔记时，打开对应的 Markdown 文件，点击铅笔图标。保留原文件名，已分享的文章链接就可以继续使用。旧笔记的 `conference` 字段会继续作为发表来源显示。

## 工作记录与首页日历

平时在私有工作记录网站登录后填写或修改日志。手机和电脑使用同一个账户即可继续记录。首页的 **Open my work log** 也通向这个入口。[打开私有工作记录](https://xinlin-private-worklog.trail-lab-5383.chatgpt.site/)

线上工作记录会把每天的条数同步到公开日历。访问或刷新主页即可查看，切回已打开的主页也会重新读取。公开数据包括统计截止日期和每日条数，日志正文和项目名称保存在私有工作记录中。[查看首页日历](https://ceiling-dsk.github.io/EDPS_XinlinGe/#work-log) · [查看公开统计](https://xinlin-worklog-calendar.vercel.app/api/activity)

如果暂时无法获取在线统计，日历会说明连接状态，并标出备用数据的截止日期。本机旧版 Work_log 作为独立备份保留，后续在本机的修改只保存在本机。需要用旧版数据更新随站备用快照时，可在装有 Work_log 的电脑上，从本仓库根目录运行以下命令。

```sh
python3 _tools/export_activity.py
```

将生成的 `assets/activity-data.js` 提交到 `main`，即可更新备用快照。自定义数据库路径可通过 `--database "/path/to/okr.db"` 指定。[导出脚本](_tools/export_activity.py)

## 首页访客地图

地图展示本站公开页面按国家或地区汇总的浏览次数。同一位读者打开多篇文章，会产生多次浏览。首页、关于页、博客和旧版公开页面共用同一份统计。在浏览器启用 Do Not Track 或 Global Privacy Control 时，首页仍可查看已有统计。

计数请求不附带页面网址、访客标识或正文。世界轮廓随网站加载，更小的国家和地区也可在统计列表中查看。[Natural Earth 地图数据](https://www.naturalearthdata.com/downloads/50m-cultural-vectors/)

## Daily AI × Education Papers / Research Radar

[Research Radar](https://ceiling-dsk.github.io/EDPS_XinlinGe/radar/) 每期展示 5 篇论文：3 篇直接教育相关、2 篇可迁移到教育的跨领域论文，按 Denver 日期保留历史。数据保存在 `data/radar/index.json` 和 `data/radar/YYYY-MM-DD.json`。首页和归档页读取同一份数据。

### 每日更新与发布

每天早上 **08:17（America/Denver）**，GitHub Actions 会抓取论文、筛选本期推荐、写入归档并发布网站，自动适应夏令时。实际发布时间取决于任务排队和运行时长。推送到 `main` 的博客或网站改动也会自动发布。运行记录和手动重试入口在 [Research Radar and GitHub Pages](https://github.com/Ceiling-dsk/EDPS_XinlinGe/actions/workflows/research-radar.yml)。

每次构建先恢复上一版公开网站里的论文归档，再生成新一期。日期列表、各期论文和历史备份一起发布。任务只读取网站仓库，只有独立的发布步骤有权更新 GitHub Pages。

### 抓取、摘要与去重

脚本只使用 Python 标准库。默认通过 OpenAlex 的公开 API 抓取多个关键词和近期／历史窗口，以发表来源字段核实来源，再结合实际教育场景区分直接教育相关和可迁移论文；来源包括 AIED、L@S、EDM、LAK、ICLS、CSCL 及 CHI、CSCW、ACL/EMNLP/NAACL、NeurIPS/ICLR、AAAI/IJCAI、KDD 等来源；不是在论文标题里看到会议缩写就当作该会议。只有日期不在未来、年份一致、有可还原摘要、原文链接、AI 与相应主题证据的记录才进入候选池。来源索引可能不完整，因此这是每日精选，并不宣称覆盖所有会议或当天全部新论文。旧论文也可入选。

默认的摘要是**英文原摘要的两句摘录**，页面明确标记摘录。教育相关说明是阅读提示或迁移假设，不宣称跨领域论文已经验证课堂效果。首期英文导读以 `summary_method: editorial` 标记。每日检索使用 OpenAlex 的英文元数据筛选。若希望自动改写英文摘要及教育启发，可按需启用模型。在仓库 Secrets 添加 `RADAR_LLM_API_KEY`，在 Variables 设置 `RADAR_LLM_MODEL`；可选设置 `RADAR_LLM_ENDPOINT` 为兼容 OpenAI Chat Completions 的 HTTPS 完整地址（默认 `https://api.openai.com/v1/chat/completions`）。仅配置这两项才会调用付费摘要服务；其费用依所选服务计收。服务不可用或输出不合格时，自动回退到明确标记的原摘要摘录。密钥只用于后台，不写入公开 JSON。

`OPENALEX_API_KEY` 是可选 Secret；每次按所需类别分批查询。遇到 HTTP 429 时，本次运行停止请求 OpenAlex，并保留已核实的记录。若仍缺少当天的 3+2 配额，脚本向 Crossref 检索带有英文摘要的论文，合并后按 DOI、标题和链接去重。页面标明每篇导读所用的摘要来源。需要更多教育论文时，程序会轮流检索 IJAIED、JEDM、Journal of Learning Analytics、ijCSCL、Computers & Education、Computers & Education: AI 和 IEEE TLT，先核实期刊名称与来源 ID，再按需翻页。教育期刊标签按真实来源显示，不冒充同名会议。脚本缓存已发布历史，通过 OpenAlex ID、DOI、规范化原文 URL、规范化标题共同去重。同一天重试不覆盖已发布内容。只有完整的 3+2 配额通过验证后才原子写入新一期和索引；抓取失败、摘要缺失或候选不足时任务报错，读者仍看到上一期，不会发布空日期或编造论文。可在 Actions 的失败日志中检查原因后手动重试。

```sh
python3 -m unittest discover -s _tools -p 'test_*radar*.py' -v
python3 _tools/update_radar.py
```

本机 Python 若缺少系统 CA 证书，请配置可信证书，例如 Homebrew 环境的 `SSL_CERT_FILE=/opt/homebrew/etc/openssl@3/cert.pem`；不要关闭 HTTPS 证书校验。需要隔离验证时使用 `--data-dir /tmp/radar-check`；`--date YYYY-MM-DD` 可指定非未来归档日期。运行前请注意这会真实访问论文 API，并在提供可选模型配置时调用摘要服务。

官方说明：[OpenAlex 身份验证与配额](https://help.openalex.org/api/authentication/)、[摘要倒排索引](https://help.openalex.org/data/works/attributes/)、[来源元数据](https://help.openalex.org/data/locations/)、[GitHub 定时任务与时区](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)、[GitHub Pages 发布方式](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)。
