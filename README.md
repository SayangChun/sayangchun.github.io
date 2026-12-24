# sayangchun.github.io

个人静态展示站：简历、成果、动态、评测与工作流。无构建工具，纯 HTML / CSS / JS，由 GitHub Pages 直接托管。

## 怎么更新

本站不做后台或 CMS。日常维护方式是：

1. 把要发布的内容发给 AI（正文、标题、日期、摘要、放在哪个栏目等）
2. 由 AI 直接改仓库里的 HTML / CSS / JS 并提交
3. 推送到 GitHub 后，Pages 自动上线

也可以使用仓库自带的本地编辑器 `blog_editor.pyw`（双击 `启动编辑器.bat` 启动）。

**发给 AI 时尽量说清：**

| 信息 | 示例 |
|------|------|
| 栏目 | 成果 / 动态 / 评测 / 工作流 / 简历 |
| 标题 | 《某某》或作品名 |
| 日期 | 2026年12月24日 |
| 摘要 | 列表页一句话 |
| 正文 | 全文（Markdown 或纯文本均可） |
| 其它 | 外链、是否新建详情页、是否改导航或样式 |

简历中英文分开维护：`index.html`（中文，主页默认）、`en.html`（英文）。其余栏目界面均为中文。

## 目录结构

```
.
├── index.html              # 简历（中文）
├── en.html                 # 简历（英文）
├── achievements.html       # 成果列表
├── updates.html            # 动态列表
├── reviews.html            # 评测列表
├── workflow.html           # 工作流
├── avatar.png              # 头像 / favicon
├── assets/
│   ├── style.css           # 全站样式（含暗色模式）
│   ├── nav.js              # 侧栏导航注入与当前页高亮
│   ├── reviews.js          # 评测类型 / 结论筛选与统计条
│   └── covers/             # 评测封面（3:4）
└── posts/
    ├── achievements/       # 成果详情页
    └── reviews/            # 评测详情页
```

- **列表页**：根目录对应栏目的 `*.html`，每条记录是一个 `.entry` 块（评测卡片为 `.review-card`）。
- **详情页**：放在 `posts/<栏目>/` 下，从列表标题链过去；页首带返回对应列表的链接，资源路径统一用 `../../`。
- **导航**：各页引入 `assets/nav.js` 即可；脚本按站点根路径解析链接，详情页也能点回顶层栏目。

## 本地预览

任意静态服务器指向仓库根目录即可，例如：

```bash
npx serve .
```

直接双击打开 `index.html` 大部分功能也可用，但 `file://` 下部分路径行为不同，优先用本地服务。

## 部署

仓库推送到 GitHub 后，在仓库 **Settings → Pages → Build and deployment** 中选择 **Source: Deploy from a branch**，分支选 `main`、目录选 `/ (root)`，保存后自动部署。站点地址为 `https://sayangchun.github.io`。

## License

MIT · Copyright (c) 2026 SayangChun
