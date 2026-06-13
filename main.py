import asyncio
import aiohttp
from datetime import datetime, timezone

from astrbot.api.event import filter, AstrMessageEvent, MessageChain
from astrbot.api.star import Context, Star, register
from astrbot.api import logger, AstrBotConfig


@register("astrbot_plugin_github", "DecisionTree", "GitHub 仓库订阅与监控插件", "1.0.0")
class GitHubPlugin(Star):
    def __init__(self, context: Context, config: AstrBotConfig = None):
        super().__init__(context)
        self.config = config or AstrBotConfig()
        self.poll_task = None
        self._running = False

    async def initialize(self):
        self._running = True
        self.poll_task = asyncio.create_task(self._poll_loop())
        logger.info("GitHub 插件已启动，开始轮询仓库更新")

    async def terminate(self):
        self._running = False
        if self.poll_task:
            self.poll_task.cancel()
            try:
                await self.poll_task
            except asyncio.CancelledError:
                pass
        logger.info("GitHub 插件已停止")

    async def _fetch_github(self, url: str):
        token = self.config.get("github_token", "")
        headers = {"Accept": "application/vnd.github+json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                    if resp.status == 200:
                        return await resp.json()
                    elif resp.status == 404:
                        return None
                    elif resp.status == 403:
                        logger.warning("GitHub API 频率限制，请设置 GitHub Token 或增加轮询间隔")
                        return None
                    else:
                        logger.error(f"GitHub API 错误: {resp.status} for {url}")
                        return None
        except asyncio.TimeoutError:
            logger.error(f"GitHub API 请求超时: {url}")
            return None
        except Exception as e:
            logger.error(f"GitHub API 请求异常: {e}")
            return None

    async def _get_subscriptions(self):
        return await self.get_kv_data("subscriptions", {})

    async def _save_subscriptions(self, subs):
        await self.put_kv_data("subscriptions", subs)

    @filter.command_group("g")
    def g(self):
        pass

    @g.command("add")
    async def add_subscription(self, event: AstrMessageEvent, repo_full: str):
        parts = repo_full.strip().split("/")
        if len(parts) != 2 or not parts[0] or not parts[1]:
            yield event.plain_result("格式错误，请使用 /g add 作者/仓库名\n例如: /g add Soulter/astrbot")
            return

        owner, repo = parts[0].strip(), parts[1].strip()
        repo_info = await self._fetch_github(f"https://api.github.com/repos/{owner}/{repo}")
        if repo_info is None:
            yield event.plain_result(f"仓库 {owner}/{repo} 不存在或无法访问")
            return

        subs = await self._get_subscriptions()
        key = f"{owner}/{repo}"

        if key not in subs:
            commits_url = f"https://api.github.com/repos/{owner}/{repo}/commits?per_page=1"
            commits = await self._fetch_github(commits_url)
            last_sha = commits[0]["sha"] if commits else ""
            subs[key] = {
                "last_commit_sha": last_sha,
                "repo_name": repo_info.get("full_name", key),
                "description": repo_info.get("description", ""),
                "subscribers": [],
            }

        umo = event.unified_msg_origin
        if umo and umo not in subs[key]["subscribers"]:
            subs[key]["subscribers"].append(umo)
            await self._save_subscriptions(subs)
            yield event.plain_result(
                f"✅ 已订阅 {owner}/{repo}\n"
                f"📝 {repo_info.get('description', '暂无描述')}\n"
                f"⭐ Stars: {repo_info.get('stargazers_count', 0)} | "
                f"🍴 Forks: {repo_info.get('forks_count', 0)}"
            )
        elif umo and umo in subs[key]["subscribers"]:
            yield event.plain_result(f"你已经订阅了 {owner}/{repo}，无需重复订阅")
        else:
            yield event.plain_result(f"订阅 {owner}/{repo} 失败，无法获取会话信息")

    @g.command("remove")
    async def remove_subscription(self, event: AstrMessageEvent, repo_full: str):
        parts = repo_full.strip().split("/")
        if len(parts) != 2 or not parts[0] or not parts[1]:
            yield event.plain_result("格式错误，请使用 /g remove 作者/仓库名")
            return

        owner, repo = parts[0].strip(), parts[1].strip()
        key = f"{owner}/{repo}"
        subs = await self._get_subscriptions()

        if key not in subs:
            yield event.plain_result(f"你未订阅 {owner}/{repo}")
            return

        umo = event.unified_msg_origin
        if umo in subs[key].get("subscribers", []):
            subs[key]["subscribers"].remove(umo)

        if not subs[key]["subscribers"]:
            del subs[key]

        await self._save_subscriptions(subs)
        yield event.plain_result(f"已取消订阅 {owner}/{repo}")

    @g.command("list")
    async def list_subscriptions(self, event: AstrMessageEvent):
        subs = await self._get_subscriptions()
        umo = event.unified_msg_origin
        my_repos = []
        for key, data in subs.items():
            if umo in data.get("subscribers", []):
                my_repos.append(key)

        if not my_repos:
            yield event.plain_result("你还没有订阅任何仓库\n使用 /g add 作者/仓库名 来订阅")
            return

        total = sum(
            1 for data in subs.values() if umo in data.get("subscribers", [])
        )
        msg = f"📋 你订阅了 {total} 个仓库：\n\n" + "\n".join(f"• {r}" for r in my_repos)
        msg += "\n\n使用 /g commits 仓库名 查看提交记录"
        yield event.plain_result(msg)

    @g.command("commits")
    async def get_commits(self, event: AstrMessageEvent, repo_full: str, count: int = None):
        if count is None:
            count = self.config.get("commits_count", 5)

        parts = repo_full.strip().split("/")
        if len(parts) != 2 or not parts[0] or not parts[1]:
            yield event.plain_result("格式错误，请使用 /g commits 作者/仓库名 [数量]")
            return

        owner, repo = parts[0].strip(), parts[1].strip()
        count = max(1, min(count, 20))

        url = f"https://api.github.com/repos/{owner}/{repo}/commits?per_page={count}"
        commits = await self._fetch_github(url)

        if commits is None:
            yield event.plain_result(f"仓库 {owner}/{repo} 不存在或无法访问")
            return

        if not commits:
            yield event.plain_result(f"仓库 {owner}/{repo} 暂无提交记录")
            return

        lines = [f"📦 {owner}/{repo} 最近 {len(commits)} 次提交：\n"]
        for i, c in enumerate(commits, 1):
            sha_short = c["sha"][:7]
            msg = c["commit"]["message"].split("\n")[0]
            if len(msg) > 70:
                msg = msg[:67] + "..."
            author = c["commit"]["author"]["name"]
            date_str = c["commit"]["author"]["date"]
            try:
                dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
                date_display = dt.strftime("%m-%d %H:%M")
            except Exception:
                date_display = date_str[:16]
            author_login = ""
            if c.get("author") and c["author"]:
                author_login = c["author"].get("login", "")
            author_display = author_login or author
            lines.append(f"  {i}. [{sha_short}] {msg}")
            lines.append(f"     {author_display} · {date_display}")

        yield event.plain_result("\n".join(lines))

    @g.command("info")
    async def repo_info(self, event: AstrMessageEvent, repo_full: str):
        parts = repo_full.strip().split("/")
        if len(parts) != 2 or not parts[0] or not parts[1]:
            yield event.plain_result("格式错误，请使用 /g info 作者/仓库名")
            return

        owner, repo = parts[0].strip(), parts[1].strip()
        info = await self._fetch_github(f"https://api.github.com/repos/{owner}/{repo}")

        if info is None:
            yield event.plain_result(f"仓库 {owner}/{repo} 不存在或无法访问")
            return

        msg = (
            f"📦 {info.get('full_name')}\n"
            f"📝 {info.get('description', '暂无描述')}\n"
            f"⭐ Stars: {info.get('stargazers_count', 0)}\n"
            f"🍴 Forks: {info.get('forks_count', 0)}\n"
            f"🐛 Issues: {info.get('open_issues_count', 0)}\n"
            f"👀 Watchers: {info.get('subscribers_count', 0)}\n"
            f"📅 创建于: {info.get('created_at', '未知')[:10]}\n"
            f"🔄 更新于: {info.get('updated_at', '未知')[:10]}\n"
            f"🌐 {info.get('html_url', '')}"
        )
        lang = info.get("language", "")
        if lang:
            msg += f"\n💻 主要语言: {lang}"
        license_info = info.get("license")
        if license_info:
            msg += f"\n📜 许可证: {license_info.get('spdx_id', license_info.get('name', ''))}"

        yield event.plain_result(msg)

    @g.command("search")
    async def search_repos(self, event: AstrMessageEvent, keyword: str, page: int = 1):
        page = max(1, min(page, 5))
        url = f"https://api.github.com/search/repositories?q={keyword}&per_page=5&page={page}&sort=stars&order=desc"
        result = await self._fetch_github(url)

        if result is None:
            yield event.plain_result("搜索失败，请稍后再试")
            return

        items = result.get("items", [])
        if not items:
            yield event.plain_result(f"未找到与 '{keyword}' 相关的仓库")
            return

        total = result.get("total_count", 0)
        lines = [f"🔍 搜索 '{keyword}' 结果 (共 {total} 个仓库，第 {page} 页)：\n"]
        for i, item in enumerate(items, 1):
            full_name = item.get("full_name", "")
            desc = item.get("description", "暂无描述")
            if len(desc) > 50:
                desc = desc[:47] + "..."
            stars = item.get("stargazers_count", 0)
            lines.append(f"  {i}. {full_name} ⭐{stars}")
            lines.append(f"     {desc}")

        lines.append(f"\n使用 /g add 作者/仓库名 来订阅感兴趣的仓库")
        yield event.plain_result("\n".join(lines))

    async def _poll_loop(self):
        interval = self.config.get("poll_interval", 600)
        await asyncio.sleep(15)
        while self._running:
            try:
                await self._check_updates()
            except Exception as e:
                logger.error(f"GitHub 轮询异常: {e}")
            await asyncio.sleep(interval)

    async def _check_updates(self):
        subs = await self._get_subscriptions()
        if not subs:
            return

        for key, data in list(subs.items()):
            try:
                owner, repo = key.split("/")
            except ValueError:
                continue

            url = f"https://api.github.com/repos/{owner}/{repo}/commits?per_page=1"
            commits = await self._fetch_github(url)

            if not commits:
                continue

            latest_sha = commits[0]["sha"]
            last_sha = data.get("last_commit_sha", "")

            if last_sha and latest_sha != last_sha:
                c = commits[0]
                sha_short = latest_sha[:7]
                msg = c["commit"]["message"].split("\n")[0]
                if len(msg) > 80:
                    msg = msg[:77] + "..."
                author = c["commit"]["author"]["name"]

                compare_url = f"https://api.github.com/repos/{owner}/{repo}/compare/{last_sha}...{latest_sha}"
                compare = await self._fetch_github(compare_url)
                commit_count = compare.get("total_commits", 1) if compare else 1

                text = (
                    f"🔔 [{key}] {commit_count} 个新提交\n"
                    f"[{sha_short}] {msg}\n"
                    f"作者: {author}\n"
                    f"🔗 https://github.com/{key}/commit/{latest_sha}"
                )

                for umo in data.get("subscribers", []):
                    try:
                        chain = MessageChain().message(text)
                        await self.context.send_message(umo, chain)
                    except Exception as e:
                        logger.error(f"发送通知到 {umo[:30]}... 失败: {e}")

            data["last_commit_sha"] = latest_sha
            await self._save_subscriptions(subs)
            await asyncio.sleep(1)

