# astrbot_plugin_github

AstrBot GitHub 仓库订阅与监控插件。支持实时轮询仓库更新通知、指令查询 commits、搜索仓库等功能。

## 功能

- **仓库订阅**：订阅感兴趣的 GitHub 仓库，有新提交时自动推送通知
- **提交查询**：随时查看指定仓库的最近提交记录
- **仓库信息**：查看仓库的基本信息（Stars、Forks、Issues 等）
- **仓库搜索**：在 GitHub 上搜索仓库
- **实时通知**：后台定时轮询，发现新提交立即通知订阅者

## 安装

将插件克隆到 AstrBot 的 `data/plugins` 目录下：

```bash
cd AstrBot/data/plugins
git clone https://github.com/iDecisionTree/astrbot_plugin_github.git
```

安装依赖：

```bash
pip install -r requirements.txt
```

在 AstrBot WebUI 的插件管理中重载插件即可。

## 配置

在 WebUI 插件配置页面可设置以下项：

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `github_token` | GitHub Personal Access Token（可选），设置后可提升 API 频率限制 | 空 |
| `poll_interval` | 轮询间隔，单位秒 | 600（10分钟） |
| `commits_count` | 默认查询提交数量 | 5 |

> **注意**：GitHub API 对未认证请求有 60次/小时 的限制。建议设置 `github_token`（提升至 5000次/小时）或增大 `poll_interval`。Token 在 [GitHub Settings > Developer settings > Personal access tokens](https://github.com/settings/tokens) 创建，无需勾选任何权限。

## 指令

所有指令以 `/g` 开头。

### `/g add {作者}/{仓库名}`

订阅一个 GitHub 仓库。

```
/g add Soulter/astrbot
```

### `/g remove {作者}/{仓库名}`

取消订阅一个仓库。

```
/g remove Soulter/astrbot
```

### `/g list`

查看当前已订阅的仓库列表。

```
/g list
```

### `/g commits {作者}/{仓库名} [数量]`

查看仓库的最近提交记录，数量可选，默认 5 条，最大 20 条。

```
/g commits Soulter/astrbot
/g commits torvalds/linux 10
```

### `/g info {作者}/{仓库名}`

查看仓库的详细信息，包括 Stars、Forks、Issues、主要语言、许可证等。

```
/g info Soulter/astrbot
```

### `/g search {关键词} [页码]`

搜索 GitHub 仓库。

```
/g search chatbot
/g search machine learning 2
```

## 工作流程

1. 使用 `/g add` 订阅感兴趣的仓库
2. 插件后台定时轮询已订阅的仓库
3. 发现新提交时，自动推送到订阅者的会话
4. 随时使用 `/g commits` 查看最近的提交历史
5. 使用 `/g info` 了解仓库概况
6. 使用 `/g remove` 取消不再关注的仓库

## 依赖

- `aiohttp >= 3.8.0`

## 开发

AstrBot 插件开发文档：https://docs.astrbot.app/dev/star/plugin-new.html

## 许可证

MIT

