"""domains/integrations/github_nexus.py — Git/GitHub operations.

Merges tektos/gitnexus.py and tektos/git_ops.py.
"""
from __future__ import annotations

import asyncio
import logging
import os
import shlex
from pathlib import Path

from rigpa.core.config import settings
from rigpa.domains.integrations.schemas import (
    GitCloneRequest,
    GitCloneResponse,
    GitCommitRequest,
    GitDiffResponse,
)

logger = logging.getLogger(__name__)


async def _git(*args: str, cwd: str | None = None) -> str:
    """Run a git sub-command and return stdout."""
    cmd = ["git", *args]
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=cwd,
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {stderr.decode().strip()}")
    return stdout.decode().strip()


async def clone_repo(req: GitCloneRequest) -> GitCloneResponse:
    repo_name = req.url.rstrip("/").split("/")[-1].removesuffix(".git")
    dest = Path(settings.workspace_dir) / repo_name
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

    # Parse stats line: "N files changed, X insertions(+), Y deletions(-)"
    import re
    files = int(m.group(1)) if (m := re.search(r"(\d+) file", stat)) else 0
    insertions = int(m.group(1)) if (m := re.search(r"(\d+) insertion", stat)) else 0
    deletions = int(m.group(1)) if (m := re.search(r"(\d+) deletion", stat)) else 0
    return GitDiffResponse(diff=diff_text, files_changed=files, insertions=insertions, deletions=deletions)


async def worktree_create(repo_path: str, worktree_path: str, branch: str) -> str:
    await _git("worktree", "add", worktree_path, branch, cwd=repo_path)
    return worktree_path
