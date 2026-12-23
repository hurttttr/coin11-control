"""Git 操作共享层 — repo_manager 与 version_manager 复用的 git 子进程封装

统一负责：分支探测、fetch、rev-parse、rev-list --count、log --oneline、pull。
两个管理器不再各自维护一份几乎逐行相同的 git 调用代码。

所有函数均通过 asyncio.to_thread 执行子进程，避免阻塞事件循环
（Windows Python 3.14+ 兼容方案：create_subprocess_exec 可能触发 NotImplementedError）。
"""

import asyncio
import logging
import os
import subprocess

from app.services.network_settings import network_settings

logger = logging.getLogger(__name__)

# 分支探测失败时的回退分支（历史代码硬编码 "main"，此处保留为默认值）
DEFAULT_BRANCH = "main"


async def run_git(
    repo_path: str, *args: str, timeout: int = 30, env: dict[str, str] | None = None
) -> tuple[str, str, int]:
    """执行 git 命令，返回 (stdout, stderr, returncode)。

    - 超时返回 ("", "timeout", -1)
    - git 不在 PATH 返回 ("", "git 不可用", -1)
    - 其余 OSError 返回 ("", str(e), -1) 并记录 warning

    统一附加两个配置：

    - `core.fileMode=false`：Docker Desktop 的 Windows bind mount 会把所有文件
      暴露为 0777，仓库里记录的是 100644 —— 开启 fileMode 时每个被跟踪文件都会
      显示为 "mode change 100644 => 100755"，`git pull` 因此拒绝执行
      （"local changes would be overwritten"）。coin11-tb 的脚本都通过解释器
      执行，不依赖可执行位，忽略文件模式是安全的。
    - `core.quotepath=false`：更新日志里直接显示中文文件名，而不是
      "2026\\346\\267..." 这样的八进制转义。

    子进程环境默认叠加"网络设置"里的代理变量（HTTP_PROXY / HTTPS_PROXY /
    NO_PROXY）：git 底层的 libcurl 认小写键，所以 network_settings.proxy_env()
    同时给了大小写两份。调用方传 env 时以传入值为准（覆盖代理）。
    """
    cmd = [
        "git",
        "-c",
        "core.fileMode=false",
        "-c",
        "core.quotepath=false",
        *args,
    ]
    run_env = dict(env) if env is not None else {**os.environ, **network_settings.proxy_env()}
    # 禁止 git 在无 TTY 的后端进程里等待交互式凭据输入直到超时
    run_env.setdefault("GIT_TERMINAL_PROMPT", "0")

    def _run():
        try:
            result = subprocess.run(
                cmd,
                cwd=repo_path,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=timeout,
                env=run_env,
            )
            return (
                result.stdout.decode("utf-8", errors="replace").strip(),
                result.stderr.decode("utf-8", errors="replace").strip(),
                result.returncode,
            )
        except subprocess.TimeoutExpired:
            return "", "timeout", -1
        except FileNotFoundError:
            return "", "git 不可用", -1
        except OSError as e:
            logger.warning("git 命令执行失败: %s (%s)", cmd, e)
            return "", str(e), -1

    return await asyncio.to_thread(_run)


def is_git_repo(repo_path: str) -> bool:
    """目录是否为 git 仓库（存在 .git 目录即可，语义与原实现保持一致）"""
    return os.path.isdir(os.path.join(repo_path, ".git"))


async def resolve_branch(repo_path: str, override: str = "") -> str:
    """解析要跟踪的分支：用户显式指定优先，否则自动探测远端默认分支。"""
    specified = (override or "").strip()
    if specified:
        return specified
    return await detect_default_branch(repo_path)


async def detect_default_branch(repo_path: str) -> str:
    """探测远端默认分支，失败时回退 DEFAULT_BRANCH。

    上游仓库（coin11-tb）默认分支可能是 main 或 master，
    不再像旧实现那样硬编码 "main"：
    1. git symbolic-ref refs/remotes/origin/HEAD（最可靠，clone 后即存在）
    2. git rev-parse --abbrev-ref origin/HEAD
    3. 都失败 → DEFAULT_BRANCH
    """
    # 1. 符号引用，输出形如 refs/remotes/origin/main
    stdout, _, rc = await run_git(
        repo_path, "symbolic-ref", "refs/remotes/origin/HEAD", timeout=10
    )
    if rc == 0 and stdout:
        branch = stdout.removeprefix("refs/remotes/origin/").strip("/")
        if branch:
            return branch

    # 2. 短格式探测，输出形如 origin/main
    stdout, _, rc = await run_git(
        repo_path, "rev-parse", "--abbrev-ref", "origin/HEAD", timeout=10
    )
    if rc == 0 and stdout and stdout != "origin/HEAD":
        branch = stdout.rsplit("/", 1)[-1]
        if branch:
            return branch

    # 3. 回退
    return DEFAULT_BRANCH


async def fetch(
    repo_path: str,
    branch: str | None = None,
    timeout: int = 30,
    *,
    no_tags: bool = False,
) -> tuple[str, str, int]:
    """git fetch origin [branch] —— 失败不抛异常，由调用方自行判断。

    no_tags=True 时跳过 tag 自动跟随，适合更新检查等只关心目标分支的场景。
    """
    args = ["fetch"]
    if no_tags:
        args.append("--no-tags")
    args.append("origin")
    if branch:
        args.append(branch)
    return await run_git(repo_path, *args, timeout=timeout)


async def get_head_commit(repo_path: str) -> str:
    """获取本地 HEAD commit；失败返回空串"""
    stdout, _, rc = await run_git(repo_path, "rev-parse", "HEAD")
    return stdout if rc == 0 else ""


async def get_remote_commit(repo_path: str, branch: str) -> str:
    """获取远端分支最新 commit；失败返回空串"""
    stdout, _, rc = await run_git(repo_path, "rev-parse", f"origin/{branch}")
    return stdout if rc == 0 else ""


async def count_commits_behind(repo_path: str, current: str, branch: str) -> int:
    """计算本地 HEAD 落后远端分支的 commit 数；失败返回 0"""
    stdout, _, rc = await run_git(
        repo_path, "rev-list", "--count", f"{current}..origin/{branch}"
    )
    if rc == 0 and stdout.isdigit():
        return int(stdout)
    return 0


async def list_commit_messages(repo_path: str, current: str, branch: str) -> list[str]:
    """列出本地 HEAD 与远端分支之间的 oneline 提交信息；失败返回空列表"""
    stdout, _, rc = await run_git(
        repo_path, "log", "--oneline", f"{current}..origin/{branch}"
    )
    if rc == 0 and stdout:
        return stdout.splitlines()
    return []


async def pull(
    repo_path: str, branch: str, timeout: int = 60, ff_only: bool = False
) -> tuple[str, str, int]:
    """git pull origin <branch>；ff_only=True 时只允许快进合并。"""
    args = ["pull"]
    if ff_only:
        args.append("--ff-only")
    args.extend(["origin", branch])
    return await run_git(repo_path, *args, timeout=timeout)


async def clone(repo_url: str, repo_path: str, timeout: int = 300) -> tuple[str, str, int]:
    """git clone <url> <path>（在父目录执行，目标目录可以尚不存在）

    仓库地址会按"GitHub 加速"设置改写成镜像前缀形式（幂等）：clone 后 origin
    就是镜像地址，后续 fetch/pull 也自动走加速，无需每次额外处理。
    """
    parent = os.path.dirname(os.path.abspath(repo_path)) or "."
    url = network_settings.rewrite_github(repo_url)
    return await run_git(parent, "clone", "--progress", url, repo_path, timeout=timeout)


async def get_remote_url(repo_path: str, remote: str = "origin") -> str:
    """读取远端地址；失败返回空串"""
    stdout, _, rc = await run_git(repo_path, "remote", "get-url", remote, timeout=10)
    return stdout if rc == 0 else ""


async def set_remote_url(
    repo_path: str, url: str, remote: str = "origin"
) -> tuple[str, str, int]:
    """改写远端地址（只改仓库配置，不触发网络请求）

    与 clone 一致：github.com 地址会按 GitHub 加速设置改写，保证 origin
    始终等于"当前设置下的生效地址"（开关加速后 pull 立即走镜像）。
    """
    url = network_settings.rewrite_github(url)
    return await run_git(repo_path, "remote", "set-url", remote, url, timeout=15)


async def status_porcelain(repo_path: str) -> str:
    """git status --porcelain（空串表示工作区干净）；失败返回空串"""
    stdout, _, rc = await run_git(repo_path, "status", "--porcelain", timeout=30)
    return stdout if rc == 0 else ""


async def disable_file_mode(repo_path: str) -> None:
    """把 core.fileMode=false 写入仓库配置（clone 后调用，便于用户在容器内手动 git 操作）"""
    await run_git(repo_path, "config", "core.fileMode", "false", timeout=10)


def parse_pulled_commits(stdout: str) -> list[str]:
    """从 git pull 输出中提取提交描述行（commit xxx / Updating xxx）"""
    pulled = []
    for line in stdout.splitlines():
        line = line.strip()
        if line.startswith("commit ") or line.startswith("Updating "):
            pulled.append(line)
    return pulled
