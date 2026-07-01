"""domains/integrations/github_nexus.py — Git/GitHub operations.

Merges the legacy gitnexus.py and git_ops.py from the Forge-precursor source tree.
"""
from __future__ import annotations

import asyncio
import re
from pathlib import Path
import logging

from rigpa.core.config import settings
from rigpa.domains.integrations.schemas import (
    GitCloneRequest,
    GitCloneResponse,
    GitCommitRequest,
    GitDiffResponse,
)

logger = logging.getLogger(__name__)

# Default workspace directory — falls back gracefully when not in settings.
_DEFAULT_WORKSPACE = Path.home() / "rigpa-workspaces"


def _workspace_dir() -> Path:
    raw: str = getattr(settings, "workspace_dir", str(_DEFAULT_WORKSPACE))
    path = Path(raw).expanduser()
    path.mkdir(parents=True, exist_ok=True)
    return path


async def _git(*args: str, cwd: str | None = None) -> str:
    """Run a git sub-command and return stdout."""
    proc = await asyncio.create_subprocess_exec(
        "git", *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=cwd,
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {stderr.decode().strip()}")
    return stdout.decode().strip()


class GitHubNexus:
    """Class interface for git/GitHub operations."""

    async def clone_repo(
        self,
        url: str,
        dest: str | None = None,
        branch: str = "main",
        depth: int = 1,
    ) -> str:
        req = GitCloneRequest(url=url, branch=branch, depth=depth)
        result = await clone_repo(req)
        return result.path

    async def commit_and_push(
        self,
        repo_path: str,
        message: str,
        files: list[str] | None = None,
        branch: str | None = None,
        push: bool = True,
        remote: str = "origin",
    ) -> str:
        req = GitCommitRequest(
            repo_path=repo_path,
            message=message,
            files=files or [],
            branch=branch,
            push=push,
            remote=remote,
        )
        return await commit_and_push(req)

    async def create_branch(self, repo_path: str, branch_name: str, base: str = "HEAD") -> str:
        return await create_branch(repo_path, branch_name, base)

    async def diff(self, repo_path: str, base: str = "HEAD", head: str = "") -> GitDiffResponse:
        return await diff(repo_path, base, head)

    async def worktree_create(self, repo_path: str, worktree_path: str, branch: str) -> str:
        return await worktree_create(repo_path, worktree_path, branch)


# ---------------------------------------------------------------------------
# Module-level function implementations (used by the class above)
# ---------------------------------------------------------------------------

async def clone_repo(req: GitCloneRequest) -> GitCloneResponse:
    repo_name = req.url.rstrip("/").split("/")[-1].removesuffix(".git")
    dest = _workspace_dir() / repo_name
    if not dest.exists():
        await _git("clone", "--depth", str(req.depth), "-b", req.branch, req.url, str(dest))
    sha = await _git("rev-parse", "HEAD", cwd=str(dest))
    return GitCloneResponse(path=str(dest), branch=req.branch, commit_sha=sha)


async def commit_and_push(req: GitCommitRequest) -> str:
    cwd = req.repo_path
    if req.files:
        await _git("add", *req.files, cwd=cwd)
    else:
        await _git("add", "-A", cwd=cwd)
    await _git("commit", "-m", req.message, cwd=cwd)
    if req.push:
        branch = req.branch or (await _git("rev-parse", "--abbrev-ref", "HEAD", cwd=cwd))
        await _git("push", req.remote, branch, cwd=cwd)
    return await _git("rev-parse", "HEAD", cwd=cwd)


async def create_branch(repo_path: str, branch_name: str, base: str = "HEAD") -> str:
    await _git("checkout", "-b", branch_name, base, cwd=repo_path)
    return branch_name


async def diff(repo_path: str, base: str = "HEAD", head: str = "") -> GitDiffResponse:
    stat_args = ["diff", "--stat", base]
    if head:
        stat_args.append(head)
    stat = await _git(*stat_args, cwd=repo_path)

    diff_args = ["diff", base]
    if head:
        diff_args.append(head)
    diff_text = await _git(*diff_args, cwd=repo_path)

    files = int(m.group(1)) if (m := re.search(r"(\d+) file", stat)) else 0
    insertions = int(m.group(1)) if (m := re.search(r"(\d+) insertion", stat)) else 0
    deletions = int(m.group(1)) if (m := re.search(r"(\d+) deletion", stat)) else 0
    return GitDiffResponse(diff=diff_text, files_changed=files, insertions=insertions, deletions=deletions)


async def worktree_create(repo_path: str, worktree_path: str, branch: str) -> str:
    await _git("worktree", "add", worktree_path, branch, cwd=repo_path)
    return worktree_path
