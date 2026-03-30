"""
Code Executor Skill - 代码执行技能（增强版）

支持：
- Python / JavaScript 代码执行
- 目录结构分析（递归树、文件类型统计）
- Git 操作（status/log/diff/branch/add/commit）
- 代码搜索（grep + 文件类型过滤）

Phase 1: Python subprocess 执行
Phase 2: Pyodide WASM 沙箱或 Docker
"""

import os
import sys
import io
import subprocess
import tempfile
import traceback
import time
import fnmatch
from typing import Optional, List, Dict, Any
from pathlib import Path
from dataclasses import dataclass


# ============================================================
# 数据结构
# ============================================================

@dataclass
class DirectoryStats:
    """目录统计信息"""
    total_files: int
    total_dirs: int
    total_size_bytes: int
    file_types: Dict[str, int]  # ext -> count
    languages: Dict[str, int]    # programming language -> count


@dataclass
class GitStatus:
    """Git 状态"""
    branch: str
    is_dirty: bool
    staged: List[str]
    unstaged: List[str]
    untracked: List[str]
    ahead: int
    behind: int


# ============================================================
# 代码执行技能
# ============================================================

class CodeExecutorSkill:
    """代码执行技能"""

    name = "code_executor"
    description = "执行代码、分析目录结构、Git操作、代码搜索"
    category = "code"

    def __init__(self):
        self.python_path = sys.executable
        self.timeout = 30
        self._git_available: Optional[bool] = None

    def execute(self, params: dict) -> dict:
        """
        执行操作

        Args:
            params: {
                "operation": str,     # "code" | "analyze_directory" | "git" | "search_code"
                # code 执行
                "language": str,      # "python" | "javascript"
                "code": str,
                "timeout": int,
                # 目录分析
                "path": str,
                "max_depth": int,
                # Git 操作
                "git_command": str,   # "status" | "log" | "diff" | "branch" | "add" | "commit" | "push"
                "git_args": dict,
                # 代码搜索
                "pattern": str,
                "file_pattern": str,  # e.g. "*.py"
                "search_path": str,
            }
        """
        operation = params.get("operation", "code")

        if operation == "code":
            language = params.get("language", "python").lower()
            code = params.get("code", "")
            timeout = params.get("timeout", self.timeout)
            if not code:
                return {"success": False, "error": "code is required"}
            if language == "python":
                return self._execute_python(code, timeout)
            elif language == "javascript":
                return self._execute_javascript(code, timeout)
            else:
                return {"success": False, "error": f"Unsupported language: {language}"}

        elif operation == "analyze_directory":
            path = params.get("path", "")
            max_depth = params.get("max_depth", 3)
            if not path:
                return {"success": False, "error": "path is required"}
            return self._analyze_directory(path, max_depth)

        elif operation == "git":
            git_command = params.get("git_command", "status")
            path = params.get("path", os.getcwd())
            git_args = params.get("git_args", {})
            return self._git_operation(git_command, path, git_args)

        elif operation == "search_code":
            pattern = params.get("pattern", "")
            search_path = params.get("search_path", "")
            file_pattern = params.get("file_pattern", "*")
            if not pattern:
                return {"success": False, "error": "pattern is required"}
            if not search_path:
                return {"success": False, "error": "search_path is required"}
            return self._search_code(pattern, search_path, file_pattern)

        else:
            return {"success": False, "error": f"Unknown operation: {operation}"}

    # ============================================================
    # 代码执行
    # ============================================================

    def _execute_python(self, code: str, timeout: int) -> dict:
        """执行 Python 代码"""
        start = time.time()

        with tempfile.NamedTemporaryFile(
            mode='w', suffix='.py', encoding='utf-8', delete=False
        ) as f:
            f.write(code)
            temp_file = f.name

        try:
            old_stdout = sys.stdout
            old_stderr = sys.stderr
            sys.stdout = io.StringIO()
            sys.stderr = io.StringIO()

            try:
                result = subprocess.run(
                    [self.python_path, temp_file],
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    encoding='utf-8',
                    errors='replace'
                )
                stdout = sys.stdout.getvalue()
                stderr = sys.stderr.getvalue()
                execution_time = time.time() - start

                if result.returncode == 0:
                    return {
                        "success": True,
                        "output": stdout if stdout else result.stdout,
                        "error": "",
                        "execution_time_ms": round(execution_time * 1000, 2)
                    }
                else:
                    return {
                        "success": False,
                        "output": stdout if stdout else result.stdout,
                        "error": stderr if stderr else result.stderr,
                        "execution_time_ms": round(execution_time * 1000, 2),
                        "return_code": result.returncode
                    }
            finally:
                sys.stdout = old_stdout
                sys.stderr = old_stderr

        except subprocess.TimeoutExpired:
            return {
                "success": False,
                "error": f"Execution timeout after {timeout} seconds",
                "execution_time_ms": round(timeout * 1000, 2)
            }
        except Exception as e:
            return {
                "success": False,
                "error": f"Execution error: {str(e)}\n{traceback.format_exc()}",
                "execution_time_ms": round((time.time() - start) * 1000, 2)
            }
        finally:
            try:
                os.unlink(temp_file)
            except:
                pass

    def _execute_javascript(self, code: str, timeout: int) -> dict:
        """执行 JavaScript 代码"""
        start = time.time()
        node_path = self._find_node()
        if not node_path:
            return {
                "success": False,
                "error": "Node.js not found. Install from https://nodejs.org"
            }

        with tempfile.NamedTemporaryFile(
            mode='w', suffix='.js', encoding='utf-8', delete=False
        ) as f:
            f.write(code)
            temp_file = f.name

        try:
            result = subprocess.run(
                [node_path, temp_file],
                capture_output=True,
                text=True,
                timeout=timeout,
                encoding='utf-8',
                errors='replace'
            )
            execution_time = time.time() - start

            if result.returncode == 0:
                return {
                    "success": True,
                    "output": result.stdout,
                    "error": "",
                    "execution_time_ms": round(execution_time * 1000, 2)
                }
            else:
                return {
                    "success": False,
                    "output": result.stdout,
                    "error": result.stderr,
                    "execution_time_ms": round(execution_time * 1000, 2),
                    "return_code": result.returncode
                }

        except subprocess.TimeoutExpired:
            return {
                "success": False,
                "error": f"Execution timeout after {timeout} seconds",
                "execution_time_ms": round(timeout * 1000, 2)
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "execution_time_ms": round((time.time() - start) * 1000, 2)
            }
        finally:
            try:
                os.unlink(temp_file)
            except:
                pass

    def _find_node(self) -> Optional[str]:
        """查找 Node.js 路径"""
        import shutil
        if shutil.which("node"):
            return "node"
        windows_paths = [
            "C:\\Program Files\\nodejs\\node.exe",
            "C:\\Program Files (x86)\\nodejs\\node.exe",
        ]
        for path in windows_paths:
            if os.path.exists(path):
                return path
        return None

    # ============================================================
    # 目录结构分析
    # ============================================================

    def _analyze_directory(self, path: str, max_depth: int = 3) -> dict:
        """
        递归分析目录结构

        Returns:
            - tree: ASCII 树形结构
            - stats: DirectoryStats
            - summary: 摘要行
        """
        path = os.path.abspath(path)

        if not os.path.exists(path):
            return {"success": False, "error": f"Path does not exist: {path}"}
        if not os.path.isdir(path):
            return {"success": False, "error": f"Not a directory: {path}"}

        stats = DirectoryStats(
            total_files=0, total_dirs=0, total_size_bytes=0,
            file_types={}, languages={}
        )

        # 语言分类
        lang_extensions = {
            "Python": ["py", "pyx", "pxd"],
            "JavaScript": ["js", "jsx", "mjs"],
            "TypeScript": ["ts", "tsx"],
            "Java": ["java"],
            "C/C++": ["c", "cpp", "cc", "cxx", "h", "hpp"],
            "C#": ["cs"],
            "Rust": ["rs"],
            "Go": ["go"],
            "HTML": ["html", "htm"],
            "CSS": ["css", "scss", "sass", "less"],
            "Markdown": ["md", "markdown"],
            "JSON": ["json"],
            "YAML": ["yaml", "yml"],
            "XML": ["xml"],
            "Config": ["ini", "toml", "cfg", "conf"],
            "Shell": ["sh", "bash", "zsh", "ps1"],
            "SQL": ["sql"],
        }
        ext_to_lang = {}
        for lang, exts in lang_extensions.items():
            for ext in exts:
                ext_to_lang[ext] = lang

        lines = []
        size_unit = ["B", "KB", "MB", "GB"]

        def format_size(size: int) -> str:
            for i, unit in enumerate(size_unit):
                if size < 1024 or i == len(size_unit) - 1:
                    return f"{size:.1f}{unit}"
                size /= 1024
            return f"{size:.1f}GB"

        def walk_dir(dir_path: str, prefix: str = "", depth: int = 0):
            """递归遍历目录"""
            stats.total_dirs += 1

            try:
                entries = sorted(os.scandir(dir_path), key=lambda e: (not e.is_dir(), e.name))
            except PermissionError:
                lines.append(f"{prefix}└── [Permission Denied]")
                return

            dirs = []
            files = []

            for entry in entries:
                if entry.name.startswith('.') or entry.name == '__pycache__':
                    continue
                if entry.is_dir():
                    dirs.append(entry)
                else:
                    files.append(entry)

            # 先文件后目录
            for i, f in enumerate(files):
                is_last = (i == len(files) - 1 and len(dirs) == 0)
                connector = "└── " if is_last else "├── "
                try:
                    size = f.stat().st_size
                    stats.total_size_bytes += size
                    stats.total_files += 1
                    ext = os.path.splitext(f.name)[1].lstrip('.').lower()
                    stats.file_types[ext] = stats.file_types.get(ext, 0) + 1
                    lang = ext_to_lang.get(ext, None)
                    if lang:
                        stats.languages[lang] = stats.languages.get(lang, 0) + 1
                    size_str = format_size(size)
                except OSError:
                    size_str = "?"
                    ext = os.path.splitext(f.name)[1].lstrip('.').lower()
                    stats.file_types[ext] = stats.file_types.get(ext, 0) + 1
                    lang = ext_to_lang.get(ext, None)
                    if lang:
                        stats.languages[lang] = stats.languages.get(lang, 0) + 1

                lines.append(f"{prefix}{connector}{f.name}  {size_str}")

            for i, d in enumerate(dirs):
                is_last = (i == len(dirs) - 1)
                connector = "└── " if is_last else "├── "
                tree_char = "📁 "
                if depth < max_depth:
                    lines.append(f"{prefix}{connector}{tree_char}{d.name}/")
                    new_prefix = prefix + ("    " if is_last else "│   ")
                    walk_dir(d.path, new_prefix, depth + 1)
                else:
                    # 达到最大深度，只统计
                    try:
                        sub_count = sum(1 for _ in os.walk(d.path))
                        lines.append(f"{prefix}{connector}{tree_char}{d.name}/  ({sub_count} sub-items)")
                    except:
                        lines.append(f"{prefix}{connector}{tree_char}{d.name}/")

        # 计算 .git 等隐藏目录的文件数
        try:
            total_hidden = sum(1 for e in os.scandir(path) if e.name.startswith('.'))
        except:
            total_hidden = 0

        lines.insert(0, f"📂 {os.path.basename(path)}/  ({format_size(stats.total_size_bytes)})")
        walk_dir(path)

        # 文件类型排序
        top_types = sorted(stats.file_types.items(), key=lambda x: x[1], reverse=True)[:10]
        top_langs = sorted(stats.languages.items(), key=lambda x: x[1], reverse=True)

        summary = (
            f"总计 {stats.total_files} 个文件, {stats.total_dirs} 个目录, "
            f"{format_size(stats.total_size_bytes)}"
        )

        return {
            "success": True,
            "tree": "\n".join(lines),
            "stats": {
                "total_files": stats.total_files,
                "total_dirs": stats.total_dirs,
                "total_size": format_size(stats.total_size_bytes),
                "total_size_bytes": stats.total_size_bytes,
                "top_file_types": dict(top_types),
                "languages": dict(top_langs),
            },
            "summary": summary,
        }

    # ============================================================
    # Git 操作
    # ============================================================

    def _git_operation(self, command: str, path: str, args: dict) -> dict:
        """执行 Git 操作"""
        if self._git_available is None:
            self._git_available = self._check_git_available()

        if not self._git_available:
            return {
                "success": False,
                "error": "Git is not available. Install Git from https://git-scm.com and ensure it's in PATH."
            }

        # 确保是 git 仓库
        git_dir = self._find_git_dir(path)
        if not git_dir and command not in ["init", "clone"]:
            return {
                "success": False,
                "error": f"Not a Git repository: {path}"
            }

        git_commands = {
            "status": self._git_status,
            "log": self._git_log,
            "diff": self._git_diff,
            "branch": self._git_branch,
            "add": self._git_add,
            "commit": self._git_commit,
            "push": self._git_push,
            "pull": self._git_pull,
            "remote": self._git_remote,
            "stash": self._git_stash,
            "current_branch": self._git_current_branch,
        }

        if command not in git_commands:
            return {
                "success": False,
                "error": f"Unknown git command: {command}. Supported: {list(git_commands.keys())}"
            }

        return git_commands[command](path, args)

    def _check_git_available(self) -> bool:
        """检查 git 是否可用"""
        import shutil
        if shutil.which("git"):
            return True
        # Windows 常见路径
        for p in [
            "C:\\Program Files\\Git\\cmd\\git.exe",
            "C:\\Program Files (x86)\\Git\\cmd\\git.exe",
        ]:
            if os.path.exists(p):
                return True
        return False

    def _find_git_dir(self, path: str) -> Optional[str]:
        """查找最近的 .git 目录"""
        current = os.path.abspath(path)
        while True:
            if os.path.isdir(os.path.join(current, ".git")):
                return current
            parent = os.path.dirname(current)
            if parent == current:
                break
            current = parent
        return None

    def _run_git(self, args: List[str], cwd: str) -> tuple:
        """运行 git 命令"""
        import shutil
        git_path = shutil.which("git") or "git"
        result = subprocess.run(
            [git_path] + args,
            capture_output=True,
            text=True,
            cwd=cwd,
            encoding='utf-8',
            errors='replace',
            timeout=30
        )
        return result.returncode, result.stdout, result.stderr

    def _git_status(self, path: str, args: dict) -> dict:
        """git status"""
        short = args.get("short", False)
        porcelain = args.get("porcelain", True)

        cmd = ["status"]
        if short:
            cmd.append("--short")
        if porcelain:
            cmd.append("--porcelain")

        rc, stdout, stderr = self._run_git(cmd, path)
        if rc != 0:
            return {"success": False, "error": stderr}

        staged = []
        unstaged = []
        untracked = []

        for line in stdout.splitlines():
            if not line.strip():
                continue
            if len(line) < 2:
                continue
            index_status = line[0]
            worktree_status = line[1]
            filepath = line[3:].strip()

            if index_status == "?" and worktree_status == "?":
                untracked.append(filepath)
            elif index_status == "A":
                staged.append(f"+ {filepath}")
            elif worktree_status == "M":
                unstaged.append(f"~ {filepath}")
            elif index_status == "D":
                staged.append(f"- {filepath}")

        # 获取当前分支
        rc2, branch_out, _ = self._run_git(["branch", "--show-current"], path)
        branch = branch_out.strip() if rc2 == 0 else "unknown"

        # 获取 ahead/behind
        rc3, tracking, _ = self._run_git(
            ["revlist", "--left-right", "--count", f"{branch}...origin/{branch}"],
            path
        )
        ahead = behind = 0
        if rc3 == 0 and tracking.strip():
            parts = tracking.strip().split()
            if len(parts) == 2:
                ahead, behind = int(parts[0]), int(parts[1])

        return {
            "success": True,
            "branch": branch,
            "is_dirty": bool(staged or unstaged or untracked),
            "staged": staged[:50],
            "unstaged": unstaged[:50],
            "untracked": untracked[:50],
            "ahead": ahead,
            "behind": behind,
            "summary": f"{branch} | {'clean' if not (staged or unstaged or untracked) else f'{len(staged)+len(unstaged)+len(untracked)} changes'}",
        }

    def _git_log(self, path: str, args: dict) -> dict:
        """git log"""
        n = args.get("n", 10)
        oneline = args.get("oneline", True)
        stat = args.get("stat", False)

        cmd = ["log", f"-{n}"]
        if oneline:
            cmd.append("--oneline")
        if stat:
            cmd.append("--stat")

        rc, stdout, stderr = self._run_git(cmd, path)
        if rc != 0:
            return {"success": False, "error": stderr}

        lines = stdout.splitlines()
        commits = []
        for line in lines[:n * 3]:
            if not line.strip():
                continue
            if args.get("oneline") and " " in line:
                hash_part, rest = line.split(" ", 1)
                commits.append({
                    "hash": hash_part[:7],
                    "message": rest[:80] if len(rest) > 80 else rest,
                })

        return {
            "success": True,
            "commits": commits,
            "raw": stdout[:2000],
        }

    def _git_diff(self, path: str, args: dict) -> dict:
        """git diff"""
        staged = args.get("staged", False)
        cached = args.get("cached", False)
        file = args.get("file", "")

        cmd = ["diff"]
        if staged or cached:
            cmd.append("--cached")
        if file:
            cmd.append("--")
            cmd.append(file)

        rc, stdout, stderr = self._run_git(cmd, path)
        if rc != 0:
            return {"success": False, "error": stderr}

        return {
            "success": True,
            "diff": stdout[:5000] if stdout else "(no changes)",
        }

    def _git_branch(self, path: str, args: dict) -> dict:
        """git branch"""
        all_branches = args.get("all", False)
        cmd = ["branch"]
        if all_branches:
            cmd.append("-a")

        rc, stdout, stderr = self._run_git(cmd, path)
        if rc != 0:
            return {"success": False, "error": stderr}

        current_rc, current_out, _ = self._run_git(["branch", "--show-current"], path)
        current = current_out.strip() if current_rc == 0 else ""

        branches = [b.strip().replace("* ", "") for b in stdout.splitlines() if b.strip()]
        return {
            "success": True,
            "current_branch": current,
            "branches": branches,
        }

    def _git_add(self, path: str, args: dict) -> dict:
        """git add"""
        files = args.get("files", ["."])
        cmd = ["add"] + files
        rc, stdout, stderr = self._run_git(cmd, path)
        if rc != 0:
            return {"success": False, "error": stderr}
        return {"success": True, "message": f"Added {len(files)} file(s)"}

    def _git_commit(self, path: str, args: dict) -> dict:
        """git commit"""
        message = args.get("message", "")
        amend = args.get("amend", False)
        if not message:
            return {"success": False, "error": "commit message is required"}
        cmd = ["commit", "-m", message]
        if amend:
            cmd.insert(2, "--amend")
        rc, stdout, stderr = self._run_git(cmd, path)
        if rc != 0:
            return {"success": False, "error": stderr}
        return {"success": True, "message": stdout[:500] if stdout else "Committed successfully"}

    def _git_push(self, path: str, args: dict) -> dict:
        """git push"""
        upstream = args.get("set_upstream", False)
        force = args.get("force", False)

        cmd = ["push"]
        if force:
            cmd.append("--force")
        if upstream:
            # 获取当前分支
            rc, branch_out, _ = self._run_git(["branch", "--show-current"], path)
            branch = branch_out.strip()
            if branch:
                cmd.extend(["-u", "origin", branch])
        else:
            cmd.append("origin")

        rc, stdout, stderr = self._run_git(cmd, path)
        if rc != 0:
            return {"success": False, "error": stderr}
        return {"success": True, "message": stdout[:500] if stdout else "Pushed successfully"}

    def _git_pull(self, path: str, args: dict) -> dict:
        """git pull"""
        cmd = ["pull"]
        rc, stdout, stderr = self._run_git(cmd, path)
        if rc != 0:
            return {"success": False, "error": stderr}
        return {"success": True, "message": stdout[:500] if stdout else "Pulled successfully"}

    def _git_remote(self, path: str, args: dict) -> dict:
        """git remote"""
        cmd = ["remote", "-v"]
        rc, stdout, stderr = self._run_git(cmd, path)
        if rc != 0:
            return {"success": False, "error": stderr}
        lines = stdout.strip().splitlines() if stdout.strip() else []
        remotes = {}
        for line in lines:
            parts = line.split()
            if len(parts) >= 2:
                name = parts[0]
                url = parts[1]
                remotes[name] = url
        return {"success": True, "remotes": remotes}

    def _git_stash(self, path: str, args: dict) -> dict:
        """git stash"""
        action = args.get("action", "list")  # list | push | pop | drop
        cmd = ["stash"]
        if action == "list":
            cmd.append("list")
        elif action == "push":
            include_untracked = args.get("include_untracked", False)
            if include_untracked:
                cmd.append("-u")
            message = args.get("message", "")
            if message:
                cmd.extend(["-m", message])
        elif action == "pop":
            pass
        elif action == "drop":
            cmd.append("drop")

        rc, stdout, stderr = self._run_git(cmd, path)
        if rc != 0:
            return {"success": False, "error": stderr}
        return {"success": True, "message": stdout[:500] if stdout else f"Stash {action} done"}

    def _git_current_branch(self, path: str, args: dict) -> dict:
        """获取当前分支"""
        rc, stdout, stderr = self._run_git(["branch", "--show-current"], path)
        if rc != 0:
            return {"success": False, "error": stderr}
        return {"success": True, "branch": stdout.strip()}

    # ============================================================
    # 代码搜索
    # ============================================================

    def _search_code(
        self,
        pattern: str,
        search_path: str,
        file_pattern: str = "*",
        max_results: int = 100
    ) -> dict:
        """
        在代码文件中搜索模式

        支持：
        - 普通字符串搜索
        - 文件类型过滤（*.py, *.js 等）
        - 排除目录（.git, __pycache__, node_modules）
        """
        if not os.path.exists(search_path):
            return {"success": False, "error": f"Path does not exist: {search_path}"}

        exclude_dirs = {".git", "__pycache__", "node_modules", ".venv", "venv",
                        "dist", "build", ".idea", ".vscode", "data", "test_data"}
        exclude_files = {".pyc", ".pyo", ".so", ".dll", ".exe", ".png", ".jpg",
                         ".jpeg", ".gif", ".ico", ".svg", ".woff", ".woff2"}

        matches = []
        total_lines = 0
        files_scanned = 0

        try:
            for dirpath, dirnames, filenames in os.walk(search_path):
                # 剪枝：排除目录
                dirnames[:] = [d for d in dirnames if d not in exclude_dirs]

                for filename in filenames:
                    # 文件类型过滤
                    if file_pattern != "*":
                        if not fnmatch.fnmatch(filename, file_pattern):
                            continue
                    # 排除文件
                    ext = os.path.splitext(filename)[1].lstrip('.')
                    if ext in exclude_files:
                        continue

                    filepath = os.path.join(dirpath, filename)
                    try:
                        files_scanned += 1
                        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
                            for line_no, line in enumerate(f, 1):
                                total_lines += 1
                                if pattern.lower() in line.lower():
                                    rel_path = os.path.relpath(filepath, search_path)
                                    matches.append({
                                        "file": rel_path,
                                        "line": line_no,
                                        "content": line.rstrip()[:200],
                                    })
                                    if len(matches) >= max_results:
                                        break
                    except (OSError, UnicodeDecodeError):
                        continue

                    if len(matches) >= max_results:
                        break
                if len(matches) >= max_results:
                    break
        except Exception as e:
            return {"success": False, "error": str(e)}

        # 按文件分组
        by_file = {}
        for m in matches:
            f = m["file"]
            if f not in by_file:
                by_file[f] = []
            by_file[f].append({"line": m["line"], "content": m["content"][:150]})

        return {
            "success": True,
            "pattern": pattern,
            "total_matches": len(matches),
            "files_scanned": files_scanned,
            "lines_scanned": total_lines,
            "matches_by_file": by_file,
            "summary": f"Found {len(matches)} matches in {files_scanned} files ({total_lines} lines scanned)",
        }

    def get_capabilities(self) -> list:
        return [
            "code", "execute", "python", "javascript",
            "analyze_directory", "directory", "structure",
            "git", "status", "log", "diff", "branch",
            "search", "grep", "find",
        ]
