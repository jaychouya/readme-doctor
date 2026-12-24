from __future__ import annotations

import io
import os
import re
import shutil
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

_IGNORE_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".tox"}
_MAX_ZIP_BYTES = 100 * 1024 * 1024  # 100 MB safety cap against OOM on huge repos
_GITHUB_RE = re.compile(
    r"^(?:https?://github\.com/)?([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?(?:/tree/([^/\s]+))?/?$"
)


def parse_github_target(target: str) -> tuple[str, str, str | None] | None:
    match = _GITHUB_RE.match(target.strip())
    if not match:
        return None
    owner, repo, branch = match.groups()
    return owner, repo, branch


def _safe_extract_zip(zf: zipfile.ZipFile, dest_dir: Path) -> None:
    dest_root = dest_dir.resolve()
    for info in zf.infolist():
        target_path = (dest_root / info.filename).resolve()
        if not target_path.is_relative_to(dest_root):
            raise ValueError(f"Unsafe zip entry path: {info.filename}")
    zf.extractall(dest_root)


def fetch_github_readme_raw(target: str) -> str | None:
    """Fast path for static mode: fetch only README.md without downloading the entire repo zipball."""
    parsed = parse_github_target(target)
    if not parsed:
        return None
    owner, repo, branch = parsed
    refs = [branch] if branch else ["HEAD", "main", "master"]
    headers = {"User-Agent": "readme-doctor/0.1.0"}
    for ref in refs:
        for name in ("README.md", "readme.md", "Readme.md"):
            url = f"https://raw.githubusercontent.com/{owner}/{repo}/{ref}/{name}"
            req = urllib.request.Request(url, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=20) as resp:
                    if resp.status == 200:
                        return resp.read(2 * 1024 * 1024).decode("utf-8", errors="replace")
            except (urllib.error.HTTPError, urllib.error.URLError):
                continue
    return None


def prepare_target_source(target: str) -> tuple[Path, Path]:
    """Return (repo_root_dir, temp_parent_dir_to_cleanup).

    Always copies local directories or downloads GitHub zipballs into a fresh
    temporary directory so the caller's original files are never modified.
    """
    temp_root = Path(tempfile.mkdtemp(prefix="readme-doctor-src-"))
    try:
        local_path = Path(target).expanduser()
        if local_path.exists():
            if not local_path.is_dir():
                raise ValueError(f"Local target must be a directory: {target}")
            dest = temp_root / "repo"
            shutil.copytree(
                local_path,
                dest,
                ignore=lambda _d, names: [n for n in names if n in _IGNORE_DIRS],
                dirs_exist_ok=False,
            )
            return dest, temp_root

        parsed = parse_github_target(target)
        if not parsed:
            raise ValueError(
                f"Target '{target}' is neither an existing local directory nor a valid GitHub repo (owner/repo or https://github.com/owner/repo)."
            )

        owner, repo, branch = parsed
        url = f"https://api.github.com/repos/{owner}/{repo}/zipball"
        if branch:
            url = f"{url}/{branch}"

        headers = {
            "User-Agent": "readme-doctor/0.1.0",
            "Accept": "application/vnd.github+json",
        }
        gh_token = os.environ.get("GITHUB_TOKEN")
        if gh_token:
            headers["Authorization"] = f"Bearer {gh_token}"

        req = urllib.request.Request(url, headers=headers)
        zip_path = temp_root / "repo.zip"
        try:
            with urllib.request.urlopen(req, timeout=60) as resp, zip_path.open("wb") as out_f:
                total = 0
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > _MAX_ZIP_BYTES:
                        raise RuntimeError(
                            f"Repository archive exceeds {_MAX_ZIP_BYTES // (1024 * 1024)} MB limit; "
                            "clone locally or use '--mode static'."
                        )
                    out_f.write(chunk)
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"Failed to download GitHub repo {owner}/{repo}: HTTP {exc.code}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Network error downloading {owner}/{repo}: {exc.reason}") from exc

        extract_dir = temp_root / "extracted"
        extract_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(zip_path) as zf:
            _safe_extract_zip(zf, extract_dir)
        zip_path.unlink(missing_ok=True)

        children = [p for p in extract_dir.iterdir() if p.is_dir()]
        if len(children) == 1:
            return children[0], temp_root
        return extract_dir, temp_root
    except Exception:
        shutil.rmtree(temp_root, ignore_errors=True)
        raise
