#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DayDesk 今日桌面

给普通 Windows 用户的每日电脑助手：文件整理、待办专注、剪贴板文本、
电脑维护、快捷启动和简单备份放在一个窗口里。

设计原则：不用账号、不上传数据、不自动删除文件、不擅自修改系统设置。
零第三方依赖，只用 Python 标准库。数据保存在同目录 data.json。
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import html
import json
import os
import platform
import random
import re
import secrets
import string
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path


VERSION = "1.2.2"
APP_DIR = Path(__file__).resolve().parent
DATA_FILE = APP_DIR / "data.json"
UNDO_FILE = APP_DIR / "undo_log.json"
REPORT_FILE = APP_DIR / "daily_report.html"
PARTIAL_EXTS = {".part", ".crdownload", ".download", ".tmp"}
APP_DATA_NAMES = {"data.json", "undo_log.json", "daily_report.html"}

CATEGORIES = {
    "视频": {".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v"},
    "图片": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".psd"},
    "文档": {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".md"},
    "音频": {".mp3", ".wav", ".flac", ".m4a", ".ogg"},
    "压缩包": {".zip", ".rar", ".7z", ".tar", ".gz"},
    "安装包": {".exe", ".msi", ".apk"},
    "代码": {".py", ".js", ".html", ".css", ".json", ".java", ".c", ".cpp"},
}
EXT_TO_CATEGORY = {ext: cat for cat, exts in CATEGORIES.items() for ext in exts}


def default_data() -> dict:
    home = Path.home()
    return {
        "config": {
            "downloads": str(home / "Downloads"),
            "desktop": str(home / "Desktop"),
            "timer_minutes": 25,
            "backup_source": str(home / "Documents"),
            "backup_dest": "",
            "font_size": 11,
            "language": "",
            "clipboard_history_enabled": False,
            "window_geometry": "1080x780",
            "last_backup_at": "",
        },
        "last_task_date": datetime.now().strftime("%Y-%m-%d"),
        "tasks": [],
        "notes": "",
        "reminders": [],
        "shortcuts": [
            {"name": "下载文件夹", "target": str(home / "Downloads")},
            {"name": "桌面", "target": str(home / "Desktop")},
            {"name": "文档", "target": str(home / "Documents")},
            {"name": "图片", "target": str(home / "Pictures")},
        ],
        "focus_logs": [],
        "clipboard_history": [],
        "ritual_logs": [],
    }

def ensure_daily_tasks(data: dict, today: str | None = None) -> bool:
    """跨天后把任务恢复为未完成；旧数据第一次升级时只补日期，不擅自重置。"""
    today = today or datetime.now().strftime("%Y-%m-%d")
    last = data.get("last_task_date")
    if not last:
        data["last_task_date"] = today
        return False
    if last != today:
        for task in data.get("tasks", []):
            if isinstance(task, dict):
                task["done"] = False
        data["last_task_date"] = today
        return True
    return False


def reset_tasks(data: dict) -> None:
    for task in data.get("tasks", []):
        if isinstance(task, dict):
            task["done"] = False
    data["last_task_date"] = datetime.now().strftime("%Y-%m-%d")


def load_data() -> dict:
    if DATA_FILE.exists():
        try:
            data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("data.json 根节点不是对象")
            base = default_data()
            for key, value in base.items():
                data.setdefault(key, value)
            if not isinstance(data.get("config"), dict):
                data["config"] = base["config"]
            for key, value in base["config"].items():
                data["config"].setdefault(key, value)
            for key in ["tasks", "reminders", "shortcuts", "focus_logs", "ritual_logs", "clipboard_history"]:
                if not isinstance(data.get(key), list):
                    data[key] = base[key]
            if ensure_daily_tasks(data):
                save_data(data)
            return data
        except Exception:
            # 数据损坏时先备份原文件，绝不直接覆盖掉用户记录
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            backup = DATA_FILE.with_name(f"data.corrupt-{stamp}.json")
            try:
                shutil.copy2(DATA_FILE, backup)
            except OSError:
                pass
    data = default_data()
    save_data(data)
    return data


def save_data(data: dict) -> None:
    """先写临时文件再替换，避免程序中断时把 data.json 写坏。"""
    temp = DATA_FILE.with_suffix(".json.tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(DATA_FILE)



def format_size(num: float) -> str:
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if num < 1024 or unit == "TB":
            return f"{num:.1f}{unit}"
        num /= 1024
    return f"{num:.1f}TB"


def classify_file(path: Path) -> str:
    return EXT_TO_CATEGORY.get(path.suffix.lower(), "其他")


def iter_files(folder: Path, recursive: bool = False):
    if not folder.exists():
        return
    if not recursive:
        try:
            entries = list(folder.iterdir())
        except OSError:
            return
        for path in entries:
            try:
                if path.is_file() and not path.name.startswith("."):
                    yield path
            except OSError:
                continue
        return
    # 不跟随符号链接目录，避免链接成环时无限扫描
    for root, dirs, files in os.walk(folder, followlinks=False):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for name in files:
            if not name.startswith("."):
                yield Path(root) / name


def scan_folder(folder: str | Path, recursive: bool = False) -> dict:
    folder = Path(folder).expanduser()
    files = []
    category_count = Counter()
    category_size = Counter()
    for path in iter_files(folder, recursive=recursive):
        try:
            stat = path.stat()
        except OSError:
            continue
        cat = classify_file(path)
        category_count[cat] += 1
        category_size[cat] += stat.st_size
        files.append(
            {
                "path": str(path),
                "name": path.name,
                "category": cat,
                "size": stat.st_size,
                "modified": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M"),
            }
        )
    files.sort(key=lambda x: x["size"], reverse=True)
    return {
        "folder": str(folder),
        "exists": folder.exists(),
        "total_files": len(files),
        "total_size": sum(f["size"] for f in files),
        "category_count": dict(category_count),
        "category_size": dict(category_size),
        "largest": files[:15],
        "files": files,
    }


def file_hash(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def find_duplicates(
    folder: str | Path,
    recursive: bool = False,
    progress=None,
    cancel_event: threading.Event | None = None,
) -> list[dict]:
    folder = Path(folder).expanduser()
    by_size: dict[int, list[Path]] = defaultdict(list)
    for path in iter_files(folder, recursive=recursive):
        if cancel_event and cancel_event.is_set():
            return []
        try:
            size = path.stat().st_size
        except OSError:
            continue
        if size > 0:
            by_size[size].append(path)

    candidates = [path for paths in by_size.values() if len(paths) > 1 for path in paths]
    total = len(candidates)
    done = 0
    groups = []
    for size, paths in by_size.items():
        if len(paths) < 2:
            continue
        by_hash: dict[str, list[Path]] = defaultdict(list)
        for path in paths:
            if cancel_event and cancel_event.is_set():
                return []
            try:
                by_hash[file_hash(path)].append(path)
            except OSError:
                continue
            finally:
                done += 1
                if progress:
                    progress(done, total, str(path))
        for digest, same in by_hash.items():
            if len(same) > 1:
                groups.append(
                    {
                        "size": size,
                        "hash": digest,
                        "files": [str(p) for p in same],
                        "wasted": size * (len(same) - 1),
                    }
                )
    groups.sort(key=lambda x: x["wasted"], reverse=True)
    return groups


def organize_plan(folder: str | Path, mode: str = "category") -> list[dict]:
    folder = Path(folder).expanduser()
    target_root = folder / "_DayDesk整理"
    plan = []
    for path in iter_files(folder, recursive=False):
        if path.parent == target_root:
            continue
        # 正在下载的半成品不移动，避免把下载任务弄坏
        if path.suffix.lower() in PARTIAL_EXTS:
            continue
        # 如果用户误选项目文件夹，不移动程序自己的数据文件
        if folder.resolve() == APP_DIR and path.name in APP_DATA_NAMES:
            continue
        cat = classify_file(path)
        dest = target_root / cat / path.name
        plan.append({"src": str(path), "dest": str(dest), "category": cat})
    return plan


def unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    i = 2
    while True:
        candidate = path.with_name(f"{path.stem} ({i}){path.suffix}")
        if not candidate.exists():
            return candidate
        i += 1


def load_undo_batches() -> list[list[dict]]:
    if not UNDO_FILE.exists():
        return []
    try:
        raw = json.loads(UNDO_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []
    if not isinstance(raw, list) or not raw:
        return []
    # 兼容 v0.1：一批移动记录直接存成列表；v0.2 存成“批次列表”，可连续撤销多次
    if isinstance(raw[0], dict):
        return [raw]
    return [batch for batch in raw if isinstance(batch, list)]


def save_undo_batches(batches: list[list[dict]]) -> None:
    if not batches:
        UNDO_FILE.unlink(missing_ok=True)
        return
    temp = UNDO_FILE.with_suffix(".json.tmp")
    temp.write_text(json.dumps(batches, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(UNDO_FILE)


def apply_organize(plan: list[dict]) -> list[dict]:
    moves = []
    for item in plan:
        src = Path(item["src"])
        dest = unique_path(Path(item["dest"]))
        if not src.exists():
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dest))
        moves.append({"src": str(src), "dest": str(dest), "time": datetime.now().isoformat(timespec="seconds")})
    if moves:
        batches = load_undo_batches()
        batches.append(moves)
        save_undo_batches(batches[-20:])  # 最多保留最近 20 次整理
    return moves


def undo_last_organize() -> int:
    batches = load_undo_batches()
    if not batches:
        return 0
    moves = batches.pop()
    count = 0
    for item in reversed(moves):
        dest = Path(item["dest"])
        src = unique_path(Path(item["src"]))
        if dest.exists():
            src.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(dest), str(src))
            count += 1
    save_undo_batches(batches)
    return count


def windows_memory() -> dict | None:
    if os.name != "nt":
        return None

    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    stat = MEMORYSTATUSEX()
    stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
        return {
            "total": stat.ullTotalPhys,
            "available": stat.ullAvailPhys,
            "used_percent": stat.dwMemoryLoad,
        }
    return None


def gpu_info() -> str:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return "未检测到 nvidia-smi（不代表没显卡）"
    try:
        out = subprocess.check_output(
            [exe, "--query-gpu=name,memory.used,memory.total,temperature.gpu", "--format=csv,noheader"],
            text=True,
            timeout=5,
            stderr=subprocess.STDOUT,
        ).strip()
        return out or "nvidia-smi 无输出"
    except Exception as e:
        return f"显卡信息读取失败：{e}"


def system_snapshot() -> dict:
    home = Path.home()
    disk = shutil.disk_usage(home.anchor or "/")
    memory = windows_memory()
    return {
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "system": f"{platform.system()} {platform.release()}",
        "computer": platform.node(),
        "cpu": platform.processor() or "未知",
        "cpu_threads": os.cpu_count(),
        "memory": memory,
        "disk_total": disk.total,
        "disk_free": disk.free,
        "disk_used_percent": round((disk.total - disk.free) * 100 / disk.total, 1) if disk.total else None,
        "gpu": gpu_info(),
        "python": platform.python_version(),
    }


def snapshot_text(snap: dict | None = None) -> str:
    snap = snap or system_snapshot()
    lines = [
        f"时间：{snap['time']}",
        f"系统：{snap['system']}｜电脑名：{snap['computer']}",
        f"CPU：{snap['cpu']}｜线程：{snap['cpu_threads']}",
    ]
    if snap["memory"]:
        m = snap["memory"]
        lines.append(
            f"内存：共 {format_size(m['total'])}，可用 {format_size(m['available'])}，占用 {m['used_percent']}%"
        )
    lines.append(
        f"系统盘：共 {format_size(snap['disk_total'])}，剩余 {format_size(snap['disk_free'])}，已用 {snap['disk_used_percent']}%"
    )
    lines.append(f"显卡：{snap['gpu']}")
    if snap["disk_free"] < 20 * 1024**3:
        lines.append("提醒：系统盘剩余不到 20GB，先清大文件。")
    return "\n".join(lines)


def scan_text(result: dict) -> str:
    if not result["exists"]:
        return f"文件夹不存在：{result['folder']}"
    lines = [
        f"文件夹：{result['folder']}",
        f"文件：{result['total_files']} 个｜总大小：{format_size(result['total_size'])}",
        "",
        "分类：",
    ]
    for cat, count in sorted(result["category_count"].items(), key=lambda x: x[1], reverse=True):
        lines.append(f"- {cat}：{count} 个，{format_size(result['category_size'].get(cat, 0))}")
    lines.append("\n最大的文件：")
    for item in result["largest"][:10]:
        lines.append(f"- {item['name']}｜{format_size(item['size'])}｜{item['modified']}")
    return "\n".join(lines)

def batch_rename_plan(folder: str | Path, prefix: str = "", add_date: bool = False) -> list[dict]:
    """生成批量重命名计划：前缀_001.ext，可选在最前面加日期。只预览不改名。"""
    folder = Path(folder).expanduser()
    prefix = re.sub(r'[\\/:*?"<>|]+', "_", prefix.strip()) or "文件"
    date_part = datetime.now().strftime("%Y%m%d_") if add_date else ""
    files = sorted(iter_files(folder, recursive=False), key=lambda p: p.name.lower())
    plan = []
    for index, path in enumerate(files, 1):
        if path.suffix.lower() in PARTIAL_EXTS:
            continue
        new_name = f"{date_part}{prefix}_{index:03d}{path.suffix.lower()}"
        dest = path.with_name(new_name)
        if dest != path:
            plan.append({"src": str(path), "dest": str(dest), "category": "批量重命名"})
    return plan


def clean_text(text: str, mode: str) -> str:
    if mode == "trim":
        return "\n".join(line.strip() for line in text.splitlines() if line.strip())
    if mode == "dedupe_lines":
        seen = set()
        out = []
        for line in text.splitlines():
            key = line.strip()
            if key and key not in seen:
                seen.add(key)
                out.append(line)
        return "\n".join(out)
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "one_line":
        return re.sub(r"\s+", " ", text).strip()
    if mode == "json":
        return json.dumps(json.loads(text), ensure_ascii=False, indent=2)
    if mode == "extract_links":
        return "\n".join(dict.fromkeys(re.findall(r"https?://[^\s<>\"']+", text)))
    if mode == "clean_links":
        def clean_url(match):
            url = match.group(0)
            try:
                from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
                parsed = urlparse(url)
                keep = [(k, v) for k, v in parse_qsl(parsed.query) if not k.lower().startswith(("utm_", "spm", "from", "share", "track"))]
                return urlunparse(parsed._replace(query=urlencode(keep)))
            except Exception:
                return url
        return re.sub(r"https?://[^\s<>\"']+", clean_url, text)
    if mode == "extract_contacts":
        emails = re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text)
        phones = re.findall(r"(?<!\d)(?:\+?\d{1,3}[\s-]?)?(?:\(?\d{2,4}\)?[\s-]?)?\d{3,4}[\s-]?\d{4}(?!\d)|(?<!\d)1[3-9]\d{9}(?!\d)", text)
        return "\n".join(dict.fromkeys(emails + phones))
    return text


def text_stats(text: str) -> dict:
    return {
        "chars": len(text),
        "chars_no_space": len(re.sub(r"\s", "", text)),
        "lines": len(text.splitlines()) if text else 0,
        "words": len(re.findall(r"[A-Za-z0-9]+|[\u4e00-\u9fff]", text)),
    }


def generate_password(length: int = 16) -> str:
    length = max(8, min(64, int(length)))
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*_-"
    while True:
        password = "".join(secrets.choice(alphabet) for _ in range(length))
        if (
            any(c.islower() for c in password)
            and any(c.isupper() for c in password)
            and any(c.isdigit() for c in password)
            and any(c in "!@#$%^&*_-" for c in password)
        ):
            return password


def folder_size(folder: str | Path, max_files: int = 20000) -> dict:
    folder = Path(folder).expanduser()
    total = 0
    count = 0
    truncated = False
    for path in iter_files(folder, recursive=True):
        try:
            total += path.stat().st_size
            count += 1
        except OSError:
            continue
        if count >= max_files:
            truncated = True
            break
    return {"path": str(folder), "exists": folder.exists(), "files": count, "size": total, "truncated": truncated}


def cleanup_candidates(data: dict) -> list[dict]:
    home = Path.home()
    candidates = [
        ("下载文件夹", data["config"].get("downloads", str(home / "Downloads"))),
        ("桌面", data["config"].get("desktop", str(home / "Desktop"))),
        ("文档", str(home / "Documents")),
        ("图片", str(home / "Pictures")),
        ("临时文件", os.environ.get("TEMP") or os.environ.get("TMP") or "/tmp"),
    ]
    result = []
    for name, path in candidates:
        info = folder_size(path)
        info["name"] = name
        result.append(info)
    return result


def startup_apps() -> list[dict]:
    """只读列出 Windows 开机启动项；不修改注册表。"""
    apps = []
    if os.name == "nt":
        try:
            import winreg

            locations = [
                (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run"),
                (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Run"),
            ]
            for hive, subkey in locations:
                try:
                    with winreg.OpenKey(hive, subkey) as key:
                        index = 0
                        while True:
                            try:
                                name, value, _ = winreg.EnumValue(key, index)
                            except OSError:
                                break
                            apps.append({"name": name, "command": str(value), "source": "注册表"})
                            index += 1
                except OSError:
                    continue
        except Exception:
            pass
        startup_dirs = [
            Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs/Startup",
            Path(os.environ.get("ProgramData", "")) / "Microsoft/Windows/Start Menu/Programs/Startup",
        ]
        for folder in startup_dirs:
            if folder.exists():
                for path in folder.iterdir():
                    if path.is_file():
                        apps.append({"name": path.stem, "command": str(path), "source": "启动文件夹"})
    return apps


def network_info() -> dict:
    hostname = socket.gethostname()
    addresses = []
    try:
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = info[4][0]
            if ip not in addresses:
                addresses.append(ip)
    except OSError:
        pass
    return {"hostname": hostname, "ipv4": addresses}


def ping_host(host: str = "1.1.1.1", count: int = 4) -> str:
    host = host.strip() or "1.1.1.1"
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", host):
        return "地址格式不对，只填域名或 IP，例如 1.1.1.1"
    if os.name == "nt":
        cmd = ["ping", "-n", str(count), host]
    else:
        cmd = ["ping", "-c", str(count), host]
    try:
        out = subprocess.check_output(cmd, text=True, encoding="utf-8", errors="replace", timeout=20, stderr=subprocess.STDOUT)
        return out.strip()
    except Exception as e:
        return f"Ping 失败：{e}"


def schedule_shutdown(minutes: int, action: str = "shutdown") -> str:
    if os.name != "nt":
        return "定时关机只支持 Windows。"
    seconds = max(60, int(minutes) * 60)
    flag = {"shutdown": "/s", "restart": "/r", "sleep": "/h"}.get(action, "/s")
    try:
        subprocess.check_call(["shutdown", flag, "/t", str(seconds)])
        label = {"shutdown": "关机", "restart": "重启", "sleep": "休眠"}.get(action, "关机")
        return f"已设置 {minutes} 分钟后{label}。后悔了点“取消定时关机”。"
    except Exception as e:
        return f"设置失败：{e}"


def cancel_shutdown() -> str:
    if os.name != "nt":
        return "定时关机只支持 Windows。"
    try:
        subprocess.check_call(["shutdown", "/a"])
        return "已取消定时关机/重启。"
    except Exception as e:
        return f"取消失败，可能本来就没有定时任务：{e}"


def backup_plan(source: str | Path, dest: str | Path) -> list[dict]:
    source = Path(source).expanduser()
    dest = Path(dest).expanduser()
    plan = []
    if not source.exists() or not str(dest):
        return plan
    try:
        if source.resolve() == dest.resolve():
            return plan
        dest_resolved = dest.resolve()
    except OSError:
        dest_resolved = dest
    for path in iter_files(source, recursive=True):
        # 备份目录如果在源目录里面，跳过它，避免把备份再备份一遍
        try:
            if dest_resolved == path.resolve() or dest_resolved in path.resolve().parents:
                continue
        except OSError:
            pass
        try:
            relative = path.relative_to(source)
        except ValueError:
            continue
        target = dest / relative
        try:
            needs_copy = (not target.exists()) or path.stat().st_size != target.stat().st_size or path.stat().st_mtime > target.stat().st_mtime + 1
        except OSError:
            needs_copy = True
        if needs_copy:
            plan.append({"src": str(path), "dest": str(target), "size": path.stat().st_size})
    return plan


def apply_backup(plan: list[dict]) -> dict:
    copied = 0
    total_size = 0
    for item in plan:
        src, dest = Path(item["src"]), Path(item["dest"])
        if not src.exists():
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        copied += 1
        total_size += item.get("size", 0)
    return {"copied": copied, "size": total_size}


def open_target(target: str) -> str:
    target = target.strip()
    if not target:
        return "目标是空的。"
    try:
        if re.match(r"https?://", target):
            webbrowser.open(target)
            return f"已打开网址：{target}"
        if target.startswith("ms-settings:") and os.name == "nt":
            os.startfile(target)  # type: ignore[attr-defined]
            return "已打开 Windows 设置。"
        path = Path(target).expanduser()
        if not path.exists():
            return f"找不到：{target}"
        if os.name == "nt":
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
        return f"已打开：{target}"
    except Exception as e:
        return f"打开失败：{e}"


def search_files(folder: str | Path, query: str, recursive: bool = True, limit: int = 200) -> list[dict]:
    query = query.strip().lower()
    if not query:
        return []
    results = []
    for path in iter_files(Path(folder).expanduser(), recursive=recursive):
        if query in path.name.lower():
            try:
                stat = path.stat()
                results.append({"path": str(path), "name": path.name, "size": stat.st_size, "modified": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M")})
            except OSError:
                continue
            if len(results) >= limit:
                break
    return results


def old_files(folder: str | Path, days: int = 90, limit: int = 100) -> list[dict]:
    cutoff = time.time() - max(1, days) * 86400
    results = []
    for path in iter_files(Path(folder).expanduser(), recursive=True):
        try:
            stat = path.stat()
        except OSError:
            continue
        if stat.st_mtime < cutoff:
            results.append({"path": str(path), "name": path.name, "size": stat.st_size, "modified": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d")})
    return sorted(results, key=lambda x: x["size"], reverse=True)[:limit]


def empty_folders(folder: str | Path, limit: int = 100) -> list[str]:
    folder = Path(folder).expanduser()
    result = []
    if not folder.exists():
        return result
    for root, dirs, files in os.walk(folder, topdown=False, followlinks=False):
        if Path(root) == folder:
            continue
        if not dirs and not files:
            result.append(root)
            if len(result) >= limit:
                break
    return result


def duplicate_report_text(groups: list[dict]) -> str:
    lines = [f"DayDesk 重复文件报告｜{datetime.now().strftime('%Y-%m-%d %H:%M')}", f"共 {len(groups)} 组", ""]
    for index, group in enumerate(groups, 1):
        lines.append(f"第 {index} 组｜每份 {format_size(group['size'])}｜多占 {format_size(group['wasted'])}")
        lines.extend(group["files"])
        lines.append("")
    return "\n".join(lines)


def drives_info() -> list[dict]:
    drives = []
    if os.name == "nt":
        for letter in string.ascii_uppercase:
            root = f"{letter}:\\"
            if Path(root).exists():
                try:
                    usage = shutil.disk_usage(root)
                    drives.append({"name": root, "total": usage.total, "free": usage.free, "used_percent": round(usage.used / usage.total * 100, 1)})
                except OSError:
                    continue
    else:
        usage = shutil.disk_usage(Path.home())
        drives.append({"name": str(Path.home()), "total": usage.total, "free": usage.free, "used_percent": round(usage.used / usage.total * 100, 1)})
    return drives


def top_processes(limit: int = 15) -> list[dict]:
    processes = []
    try:
        if os.name == "nt":
            out = subprocess.check_output(["tasklist", "/fo", "csv", "/nh"], text=True, encoding="utf-8", errors="replace", timeout=15)
            import csv
            import io
            for row in csv.reader(io.StringIO(out)):
                if len(row) >= 5:
                    memory = re.sub(r"[^0-9]", "", row[4])
                    processes.append({"name": row[0], "pid": row[1], "memory_kb": int(memory or 0)})
        else:
            out = subprocess.check_output(["ps", "-eo", "comm,pid,rss", "--sort=-rss"], text=True, timeout=15)
            for line in out.splitlines()[1:]:
                parts = line.rsplit(None, 2)
                if len(parts) == 3:
                    processes.append({"name": parts[0], "pid": parts[1], "memory_kb": int(parts[2])})
    except Exception:
        return []
    return sorted(processes, key=lambda x: x["memory_kb"], reverse=True)[:limit]


def installed_apps(limit: int = 200) -> list[dict]:
    apps = []
    if os.name != "nt":
        return apps
    try:
        import winreg
        locations = [
            (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        ]
        seen = set()
        for hive, subkey in locations:
            try:
                with winreg.OpenKey(hive, subkey) as key:
                    for index in range(winreg.QueryInfoKey(key)[0]):
                        try:
                            child_name = winreg.EnumKey(key, index)
                            with winreg.OpenKey(key, child_name) as child:
                                name = str(winreg.QueryValueEx(child, "DisplayName")[0]).strip()
                                if not name or name.lower() in seen:
                                    continue
                                seen.add(name.lower())
                                def _reg_value(value_name):
                                    try:
                                        return str(winreg.QueryValueEx(child, value_name)[0]).strip()
                                    except OSError:
                                        return ""
                                apps.append({
                                    "name": name,
                                    "version": _reg_value("DisplayVersion"),
                                    "publisher": _reg_value("Publisher"),
                                    "install_location": _reg_value("InstallLocation"),
                                    "uninstall_string": _reg_value("UninstallString"),
                                    "quiet_uninstall_string": _reg_value("QuietUninstallString"),
                                    "registry_key": child_name,
                                })
                        except OSError:
                            continue
            except OSError:
                continue
    except Exception:
        return []
    return sorted(apps, key=lambda x: x["name"].lower())[:limit]


def uninstall_app(app: dict) -> str:
    """Run the app's own uninstaller (like Geek Uninstaller step 1)."""
    if os.name != "nt":
        return "卸载只支持 Windows。"
    command = (app.get("uninstall_string") or "").strip()
    if not command:
        return "这个软件没有登记卸载命令，请用 Windows 设置卸载。"
    # MSI repair/install switches -> uninstall switch
    command = re.sub(r"(?i)(msiexec(?:\.exe)?\s+)/I", r"\1/X", command)
    try:
        subprocess.Popen(command, shell=True)
        return f"已启动「{app.get('name', '')}」的卸载程序，请按卸载窗口操作。完成后回来点「扫描残留」。"
    except Exception as e:
        return f"启动卸载程序失败：{e}"


def leftover_candidates(app: dict) -> list[str]:
    """Geek-style leftover scan: install folder + AppData folders matching name/publisher."""
    candidates = []
    roots = []
    for env_name in ("APPDATA", "LOCALAPPDATA", "ProgramData"):
        value = os.environ.get(env_name)
        if value:
            roots.append(Path(value))
    names = {str(app.get("name", "")).strip(), str(app.get("publisher", "")).strip()}
    install_location = str(app.get("install_location", "")).strip().strip('"')
    if install_location and Path(install_location).exists():
        candidates.append(install_location)
    for root in roots:
        for name in names:
            if not name:
                continue
            for candidate in (root / name,):
                if candidate.exists() and str(candidate) not in candidates:
                    candidates.append(str(candidate))
            try:
                for child in root.iterdir():
                    if child.is_dir() and name.lower() in child.name.lower() and str(child) not in candidates:
                        candidates.append(str(child))
            except OSError:
                continue
    return candidates[:50]


def delete_leftovers(paths: list[str]) -> str:
    """Delete only leftover folders under Program Files / AppData / ProgramData."""
    allowed_roots = []
    for env_name in ("APPDATA", "LOCALAPPDATA", "ProgramData", "ProgramFiles", "ProgramFiles(x86)"):
        value = os.environ.get(env_name)
        if value:
            allowed_roots.append(Path(value).resolve())
    deleted = 0
    skipped = []
    for raw in paths:
        try:
            path = Path(raw).resolve()
        except OSError:
            skipped.append(raw)
            continue
        if not any(str(path).lower().startswith(str(root).lower() + os.sep) for root in allowed_roots):
            skipped.append(raw)
            continue
        try:
            if path.is_dir():
                shutil.rmtree(path)
            elif path.exists():
                path.unlink()
            deleted += 1
        except OSError:
            skipped.append(raw)
    message = f"已删除 {deleted} 个残留项。"
    if skipped:
        message += f" 跳过 {len(skipped)} 个（不在安全目录内或删不掉，可能需要管理员权限）。"
    return message


def verify_backup(source: str | Path, dest: str | Path) -> dict:
    source, dest = Path(source).expanduser(), Path(dest).expanduser()
    ok = missing = different = 0
    examples = []
    for path in iter_files(source, recursive=True):
        try:
            relative = path.relative_to(source)
        except ValueError:
            continue
        target = dest / relative
        if not target.exists():
            missing += 1
            if len(examples) < 20:
                examples.append(f"缺少：{relative}")
        elif path.stat().st_size != target.stat().st_size:
            different += 1
            if len(examples) < 20:
                examples.append(f"大小不同：{relative}")
        else:
            ok += 1
    return {"ok": ok, "missing": missing, "different": different, "examples": examples}


def task_sort_key(task: dict):
    priority_rank = {"高": 0, "中": 1, "低": 2}
    return (bool(task.get("done")), priority_rank.get(task.get("priority", "中"), 1), task.get("due") or "9999-12-31", task.get("text", ""))


def reminder_should_fire(item: dict, now: datetime | None = None) -> bool:
    now = now or datetime.now()
    if item.get("time") != now.strftime("%H:%M"):
        return False
    if item.get("fired_date") == now.strftime("%Y-%m-%d"):
        return False
    repeat = item.get("repeat", "每天")
    if repeat == "工作日" and now.weekday() >= 5:
        return False
    if repeat == "只提醒一次" and item.get("fired_date"):
        return False
    return True



def generate_report(data: dict) -> Path:
    snap = system_snapshot()
    scan = scan_folder(data["config"]["downloads"])
    desktop = scan_folder(data["config"].get("desktop", str(Path.home() / "Desktop")))
    tasks_html = "".join(
        f"<li>{'✅' if t.get('done') else '⬜'} {html.escape(t.get('text', ''))}</li>" for t in data["tasks"]
    ) or "<li>今天还没有待办</li>"
    reminders_html = "".join(
        f"<li>{html.escape(r.get('time', ''))} {html.escape(r.get('text', ''))}</li>" for r in data.get("reminders", [])
    ) or "<li>没有提醒</li>"
    largest_html = "".join(
        f"<li>{html.escape(item['name'])}｜{format_size(item['size'])}</li>" for item in scan["largest"][:10]
    )
    focus_minutes = sum(
        int(x.get("minutes", 0)) for x in data.get("focus_logs", []) if x.get("date") == datetime.now().strftime("%Y-%m-%d")
    )
    content = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>DayDesk 每日简报</title>
<style>
body{{font-family:"Microsoft YaHei",sans-serif;background:#10131a;color:#eef2ff;margin:0;padding:28px}}
.card{{background:#1a2030;border:1px solid #2b3550;border-radius:18px;padding:20px;margin:16px 0}}
h1{{margin:0 0 8px}} h2{{margin-top:0;color:#8fd3ff}} li{{margin:7px 0}} pre{{white-space:pre-wrap;line-height:1.7}}
</style></head><body>
<h1>DayDesk 每日简报</h1><div>{snap['time']}</div>
<section class="card"><h2>电脑状态</h2><pre>{html.escape(snapshot_text(snap))}</pre></section>
<section class="card"><h2>下载与桌面</h2><pre>{html.escape(scan_text(scan))}</pre><p>桌面文件：{desktop['total_files']} 个，共 {format_size(desktop['total_size'])}</p><h3>下载文件夹大文件</h3><ul>{largest_html}</ul></section>
<section class="card"><h2>今日待办</h2><ul>{tasks_html}</ul><p>今日专注：{focus_minutes} 分钟</p></section>
<section class="card"><h2>提醒</h2><ul>{reminders_html}</ul></section>
</body></html>"""
    REPORT_FILE.write_text(content, encoding="utf-8")
    return REPORT_FILE

def run_gui() -> int:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    data = load_data()
    lang = data["config"].get("language", "")
    if lang not in ("zh", "en"):
        import locale as _locale
        _sys_lang = ((_locale.getlocale()[0] or "") + " " + (_locale.getdefaultlocale()[0] or "")).lower()
        lang = "zh" if ("zh" in _sys_lang or "chinese" in _sys_lang) else "en"
    translations = {
        '今日概览': 'Today',
        '文件整理': 'Files',
        '待办专注': 'Tasks & Focus',
        '剪贴板与文本': 'Clipboard & Text',
        '电脑维护': 'Maintenance',
        '快捷启动与备份': 'Shortcuts & Backup',
        '设置与数据': 'Settings & Data',
        '刷新概览': 'Refresh',
        '打开下载文件夹': 'Open Downloads',
        '打开桌面文件夹': 'Open Desktop',
        '生成每日简报': 'Daily Report',
        '选文件夹': 'Choose Folder',
        '扫描时包含子文件夹': 'Include subfolders',
        '整理方式': 'Organize by',
        '按类型': 'By type',
        '按月份': 'By month',
        '按类型+月份': 'By type + month',
        '批量重命名前缀': 'Rename prefix',
        '加日期': 'Add date',
        '重命名预览': 'Rename Preview',
        '确认重命名': 'Rename',
        '按文件名搜索': 'Search by name',
        '搜索': 'Search',
        '90天旧文件': '90-day old files',
        '空文件夹': 'Empty folders',
        '导出重复报告': 'Export duplicate report',
        '扫描': 'Scan',
        '找重复文件': 'Find Duplicates',
        '取消查找': 'Cancel Search',
        '整理预览': 'Organize Preview',
        '确认整理': 'Organize',
        '撤销上一步': 'Undo',
        '打开这个文件夹': 'Open Folder',
        '专注分钟': 'Focus minutes',
        '今日专注': 'Focus today',
        '开始专注': 'Start Focus',
        '暂停': 'Pause',
        '重置计时': 'Reset Timer',
        '待办（双击切换完成；可设优先级和截止日期）': 'Tasks (double-click to toggle; priority and due date supported)',
        '待办（双击切换完成）': 'Tasks (double-click to toggle)',
        '筛选': 'Filter',
        '全部': 'All',
        '未完成': 'Open',
        '已完成': 'Done',
        '逾期': 'Overdue',
        '高': 'High',
        '中': 'Medium',
        '低': 'Low',
        '截止': 'Due',
        '加待办': 'Add Task',
        '切换完成状态': 'Toggle Done',
        '编辑选中': 'Edit Selected',
        '保存修改': 'Save Edit',
        '删除选中待办': 'Delete Task',
        '重置今日待办': "Reset Today's Tasks",
        '提醒（格式 14:30；程序开着时到点弹窗）': 'Reminders (14:30; popup while app is open)',
        '提醒（14:30；程序开着时弹窗）': 'Reminders (14:30; popup while app is open)',
        '每天': 'Daily',
        '工作日': 'Weekdays',
        '只提醒一次': 'Once',
        '加提醒': 'Add Reminder',
        '删除选中提醒': 'Delete Reminder',
        '随手记（自动保存到本机）': 'Notes (saved locally)',
        '随手记': 'Notes',
        '保存随手记': 'Save Notes',
        '把文字粘贴到下面，或点“读取剪贴板”。处理结果可一键复制。': 'Paste text below, or click Read Clipboard. Copy the result with one click.',
        '把文字粘贴到上面，或点「读取剪贴板」。': 'Paste text above, or click Read Clipboard.',
        '读取剪贴板': 'Read Clipboard',
        '复制结果': 'Copy Result',
        '查看本次剪贴板记录': 'View Clipboard History',
        '去空行和首尾空格': 'Trim Lines',
        '去空行': 'Trim Lines',
        '删除重复行': 'Remove Duplicate Lines',
        '删重复行': 'Remove Duplicates',
        '合并成一行': 'Join Lines',
        '合并一行': 'Join Lines',
        '转大写': 'Uppercase',
        '转小写': 'Lowercase',
        '格式化 JSON': 'Format JSON',
        '提取链接': 'Extract Links',
        '清理链接跟踪参数': 'Clean Link Parameters',
        '清理链接参数': 'Clean Links',
        '提取邮箱/手机号': 'Extract Email/Phone',
        '提取邮箱/手机': 'Extract Email/Phone',
        '提取邮箱手机': 'Extract Email/Phone',
        '强密码长度': 'Password length',
        '生成强密码': 'Generate Password',
        '统计字数': 'Count Characters',
        '剪贴板记录（默认只记本次运行；可在“设置与数据”开启长期保存）': 'Clipboard history (this session only by default; enable long-term saving in Settings)',
        '剪贴板记录（双击载入）': 'Clipboard history (double-click to load)',
        '置顶/取消置顶': 'Pin/Unpin',
        '清空记录': 'Clear History',
        '看哪里占空间': 'Check Disk Usage',
        '看开机启动项': 'Startup Items',
        '看本机网络': 'Network Info',
        '看所有磁盘': 'All Drives',
        '看占用内存的程序': 'Memory-heavy Apps',
        '占用内存的程序': 'Memory-heavy Apps',
        '看已安装软件': 'Installed Apps', '卸载选中软件': 'Uninstall Selected', '扫描残留': 'Scan Leftovers', '删除选中残留': 'Delete Selected Leftovers', '打开安装文件夹': 'Open Install Folder', '搜索软件': 'Search apps', '刷新列表': 'Refresh List',
        '已安装软件': 'Installed Apps',
        '打开 Windows 存储设置': 'Open Windows Storage Settings',
        '打开存储设置': 'Open Storage Settings',
        'Ping 地址': 'Ping address',
        '开始 Ping': 'Start Ping',
        '定时关机分钟': 'Shutdown in minutes',
        '定时关机': 'Schedule Shutdown',
        '定时重启': 'Schedule Restart',
        '取消定时关机': 'Cancel Shutdown',
        '常用文件夹、程序和网址（双击打开）': 'Folders, apps and websites (double-click to open)',
        '名称': 'Name',
        '路径或网址': 'Path or URL',
        '选文件/文件夹': 'Choose File/Folder',
        '打开选中项': 'Open Selected',
        '添加快捷方式': 'Add Shortcut',
        '删除选中项': 'Delete Selected',
        '简单备份：只复制新增/改过的文件，不删除备份里的旧文件': 'Simple backup: copies new/changed files only; never deletes old backup files',
        '简单备份：只复制新增/改过的文件，不删除旧备份': 'Simple backup: copies new/changed files only',
        '要备份的文件夹': 'Folder to back up',
        '备份到哪里': 'Backup destination',
        '选择': 'Choose',
        '备份预览': 'Backup Preview',
        '确认备份': 'Back Up',
        '检查备份': 'Verify Backup',
        '从备份恢复': 'Restore Backup',
        '上次备份：还没备份过': 'Last backup: never',
        '界面字体大小（保存后重启 DayDesk 生效）': 'Font size (restart DayDesk to apply)',
        '保存字体大小': 'Save Font Size',
        '长期保存剪贴板记录（默认关闭，更保护隐私）': 'Keep clipboard history long-term (off by default for privacy)',
        '导出全部数据': 'Export All Data',
        '导入数据': 'Import Data',
        '打开数据文件夹': 'Open Data Folder',
        '语言 / Language': 'Language / 语言',
        '保存语言（重启生效）': 'Save Language (restart to apply)',
        '就绪': 'Ready',
        '概览已刷新': 'Overview refreshed',
        '正在刷新概览……': 'Refreshing overview...',
        '数据已导出': 'Data exported',
        '随手记已保存': 'Notes saved',
        '结果已复制到剪贴板': 'Result copied to clipboard',
        '空间统计完成': 'Disk check complete',
        '正在统计空间……': 'Checking disk usage...',
        '重复文件查找完成': 'Duplicate search complete',
        '正在找重复文件，大文件多时会慢……': 'Finding duplicates; large files may take a while...',
        '重复文件报告已保存': 'Duplicate report saved',
        '确认': 'Confirm',
        '导入失败': 'Import failed',
        '时间到': "Time's up",
        '提醒': 'Reminder',
        '【电脑状态】': '[Computer]',
        '时间：': 'Time: ',
        '系统：': 'System: ',
        '内存：共': 'Memory: ',
        '空闲': 'free',
        'C 盘：剩余': 'C drive: ',
        '已用': 'used',
        '【下载文件夹】': '[Downloads]',
        '【桌面】': '[Desktop]',
        '文件夹：': 'Folder: ',
        '文件：': 'Files: ',
        '个｜总大小：': ' | Total: ',
        '分类：': 'Categories:',
        '最大的文件：': 'Largest files:',
        '【今日待办】': "[Today's tasks]",
        '今天还没有待办，去「待办专注」添加。': 'No tasks today. Add one in Tasks & Focus.',
        '【提醒】': '[Reminders]',
        '没有提醒。': 'No reminders.',
        '今日专注：': 'Focus today: ',
        '分钟': 'minutes',
        '其他': 'Other',
        '视频': 'Video',
        '图片': 'Images',
        '音频': 'Audio',
        '文档': 'Documents',
        '压缩包': 'Archives',
        '安装包': 'Installers',
        '代码': 'Code', '个，共': 'files, total', '文件 0 个，共': '0 files, total', '先清大文件。': 'clean large files first.', '系统盘剩余不到': 'System drive has less than', '（不代表没显卡）': '(does not mean no GPU)', '未检测到': 'Not detected', '线程：': 'Threads: ', '刷新概览完成': 'Overview refreshed', '就绪': 'Ready', '不用账号': 'No account', '数据只保存在本机': 'Data stays on this PC', '快速找功能': 'Quick search', '电脑名：': 'Computer: ', '系统盘：共': 'System drive: ', '剩余': 'free', '显卡：': 'GPU: ', '提醒：': 'Note: ', '文件夹不存在：': 'Folder not found: ', '桌面文件太多时，先整理下载和桌面。': 'If the desktop gets crowded, tidy Downloads and Desktop first.', '今天还没有待办，去“待办专注”添加。': 'No tasks today. Add one in Tasks & Focus.',
        '这里只检查和打开系统页面，不自动删除文件、不改注册表。': 'This page only checks and opens system pages. It does not delete files or change the registry.',
        '先看哪里占空间，再决定要不要清理。下载、桌面和文档里的个人文件不要乱删。': 'Check what uses space first, then decide what to clean. Do not delete personal files in Downloads, Desktop or Documents.',
        '先看哪里占空间，再决定要不要清理。': 'Check what uses space first, then decide what to clean.',
        '先点「扫描」看这个文件夹有什么；点「整理预览」只预览，不会动文件。': 'Click Scan to see this folder. Organize Preview only previews; it does not move files.',
        '常见占空间位置（只统计，不删除）：': 'Common space users (counted only, nothing deleted):',
        '个文件，': ' files, ',
        '（文件太多，只统计前一部分）': ' (too many files; only the first part was counted)',
        '建议：先看下载文件夹和桌面，再用 Windows“设置 -> 系统 -> 存储”清理临时文件。': 'Tip: check Downloads and Desktop first, then use Windows Settings -> System -> Storage for temp files.',
        '开机启动项检查只支持 Windows。': 'Startup item check is Windows only.',
        '没读到开机启动项。': 'No startup items found.',
        '开机启动项共': 'Startup items:',
        '个（只读列表，不在这里修改）：': ' (read-only list):',
        '要关闭启动项：按 Ctrl+Shift+Esc 打开任务管理器 -> 启动应用。': 'To disable one: press Ctrl+Shift+Esc, open Task Manager -> Startup apps.',
        '本机 IPv4：': 'Local IPv4: ',
        '未读到': 'not found',
        '网络不通时先 Ping 网关或 1.1.1.1。': 'If the network is down, ping your gateway or 1.1.1.1 first.',
        '磁盘空间：': 'Disk space:',
        '共': 'total',
        '，剩余': ', free ',
        '，已用': ', used ',
        '没读到进程列表。': 'No process list found.',
        '占用内存较多的程序（只读，不在这里结束进程）：': 'Memory-heavy apps (read-only):',
        '电脑卡时先看排在前面的程序，确认不用了再到任务管理器关闭。': 'If the PC is slow, check the top apps and close unused ones in Task Manager.',
        '已安装软件列表只支持 Windows。': 'Installed apps list is Windows only.',
        '已安装软件共': 'Installed apps:',
        '个。选中后点「卸载选中软件」，卸载完再点「扫描残留」。': '. Select one and click Uninstall Selected; after uninstalling, click Scan Leftovers.',
        '先在列表里选中一个软件。': 'Select an app in the list first.',
        '确认卸载': 'Confirm uninstall',
        '确定卸载「': 'Uninstall "',
        '」吗？': '"?',
        '将运行它自己的卸载程序：': 'Its own uninstaller will run:',
        '（没有登记卸载命令）': '(no uninstall command registered)',
        '这个软件没有登记卸载命令，请用 Windows 设置卸载。': 'This app has no registered uninstall command. Use Windows Settings.',
        '卸载只支持 Windows。': 'Uninstall is Windows only.',
        '已启动「': 'Started the uninstaller for "',
        '」的卸载程序，请按卸载窗口操作。完成后回来点「扫描残留」。': '". Follow its window, then come back and click Scan Leftovers.',
        '启动卸载程序失败：': 'Failed to start uninstaller: ',
        '找到': 'Found',
        '个疑似残留。确认不要了再选中点「删除选中残留」；点「刷新列表」回到软件列表。': ' possible leftovers. Select and click Delete Selected Leftovers only if sure; Refresh List returns to apps.',
        '没找到明显残留。点「刷新列表」回到软件列表。': 'No obvious leftovers found. Click Refresh List to return to apps.',
        '先扫描残留，再选中要删除的项。': 'Scan leftovers first, then select items to delete.',
        '确认删除残留': 'Confirm deleting leftovers',
        '确定删除选中的残留文件夹吗？删了不能恢复。': 'Delete the selected leftover folders? This cannot be undone.',
        '这个软件没有登记安装文件夹。': 'This app has no registered install folder.',
        '已删除': 'Deleted',
        '个残留项。': ' leftover items.',
        '跳过': 'Skipped',
        '个（不在安全目录内或删不掉，可能需要管理员权限）。': ' (outside safe folders or could not be deleted; may need admin rights).',
        '没有可处理的文件。正在下载的半成品会自动跳过。': 'No files to process. Partial downloads are skipped automatically.',
        '没有可处理的文件。': 'No files to process.',
        '没找到重复文件。': 'No duplicate files found.',
        '没有可撤销的记录。': 'Nothing to undo.',
        '已撤销': 'Undid',
        '个文件。': ' files.',
        '完成，处理了': 'done, processed',
        '不满意就点「撤销上一步」。': 'Click Undo if you do not like the result.',
        '没找到名字里带「': 'No files with "',
        '」的文件。': '" in the name.',
        '没有超过 90 天没改过的文件。': 'No files untouched for over 90 days.',
        '没有空文件夹。': 'No empty folders.',
        '上次备份：': 'Last backup: ',
        '还没备份过': 'No backup yet',
        '备份完成：复制': 'Backup complete: copied',
        '个文件，共': ' files, total',
        '恢复完成：复制': 'Restore complete: copied',
        '已设置': 'Set to',
        '分钟后关机。后悔了点「取消定时关机」。': 'minutes to shut down. Click Cancel Shutdown to undo.',
        '分钟后重启。': 'minutes to restart.',
        '已尝试取消定时关机/重启。': 'Tried to cancel the scheduled shutdown/restart.',
        '定时关机只支持 Windows。': 'Scheduled shutdown is Windows only.',
        '已取消定时关机/重启。': 'Scheduled shutdown/restart cancelled.',
        '地址格式不对，只填域名或 IP，例如 1.1.1.1': 'Invalid address. Enter a domain or IP, e.g. 1.1.1.1',
        'Ping 失败：': 'Ping failed: ',
        '只支持 Windows': 'Windows only',
        '今日桌面': 'Today Desktop',
        '免安装版': 'No-install',
        '正在读取电脑状态、下载文件夹和桌面……': 'Reading PC status, Downloads and Desktop...',
        '正在扫描……': 'Scanning...',
        '扫描文件夹': 'Scan Folder',
        '整理文件': 'Organize Files',
        '搜索文件': 'Search Files',
        '查找旧文件': 'Find Old Files',
        '查找空文件夹': 'Find Empty Folders',
        '导出报告': 'Export Report',
        '统计空间': 'Disk Usage',
        '读取启动项': 'Startup Items',
        '读取进程': 'Processes',
        '备份文件': 'Back Up',
        '恢复备份': 'Restore Backup',
        '中……': '...',
        '完成': 'Done',
        '失败': 'Failed',
    }
    def tr(text):
        if lang != "en" or not isinstance(text, str):
            return text
        if text in translations:
            return translations[text]
        result = text
        for key in sorted(translations, key=len, reverse=True):
            if key in result:
                result = result.replace(key, translations[key])
        return result
    for _cls in (ttk.Button, ttk.Label, ttk.Checkbutton):
        _orig_init = _cls.__init__
        def _patched_init(self, *args, _orig=_orig_init, **kwargs):
            if "text" in kwargs:
                kwargs["text"] = tr(kwargs["text"])
            _orig(self, *args, **kwargs)
        _cls.__init__ = _patched_init
    _orig_notebook_add = ttk.Notebook.add
    def _patched_add(self, child, **kwargs):
        if "text" in kwargs:
            kwargs["text"] = tr(kwargs["text"])
        return _orig_notebook_add(self, child, **kwargs)
    ttk.Notebook.add = _patched_add
    for _name in ("showinfo", "showwarning", "showerror", "askyesno", "askokcancel"):
        _orig_mb = getattr(messagebox, _name)
        def _patched_mb(title=None, message=None, _orig=_orig_mb, **kwargs):
            return _orig(tr(title) if title else title, tr(message) if message else message, **kwargs)
        setattr(messagebox, _name, _patched_mb)
    root = tk.Tk()
    root.title(tr(f"DayDesk 今日桌面 v{VERSION}"))
    root.geometry(data["config"].get("window_geometry") or "1080x820")
    root.minsize(920, 700)
    style = ttk.Style()
    try:
        style.theme_use("clam")
    except Exception:
        pass

    font_size = max(9, min(16, int(data["config"].get("font_size", 11) or 11)))
    root.configure(background="#F2F5F9")
    style.configure(".", background="#FFFFFF", foreground="#1D2939", font=("Microsoft YaHei", font_size))
    style.configure("TFrame", background="#FFFFFF")
    style.configure("TLabel", background="#FFFFFF", foreground="#344054", padding=(2, 3))
    style.configure("TButton", background="#FFFFFF", foreground="#1D2939", bordercolor="#CBD5E1",
                    padding=(10, 9), font=("Microsoft YaHei", font_size))
    style.map("TButton", background=[("active", "#EAF1FE"), ("pressed", "#DCE9FD")])
    style.configure("TNotebook", background="#F2F5F9", borderwidth=0, tabmargins=(6, 8, 6, 0))
    style.configure("TNotebook.Tab", background="#E6ECF5", foreground="#344054",
                    padding=(20, 11), font=("Microsoft YaHei", font_size, "bold"))
    style.map("TNotebook.Tab", background=[("selected", "#FFFFFF")], foreground=[("selected", "#175CD3")])
    style.configure("TEntry", padding=(8, 6))
    style.configure("TCombobox", padding=(8, 6))
    root.option_add("*Font", f"{{Microsoft YaHei}} {font_size}")
    status_var = tk.StringVar(value=tr(f"就绪｜v{VERSION}｜不用账号｜数据只保存在本机｜Ctrl+K 快速找功能"))
    _orig_status_set = status_var.set
    status_var.set = lambda value: _orig_status_set(tr(value))
    ttk.Label(root, textvariable=status_var, anchor="w").pack(fill="x", padx=12, pady=(8, 0))
    notebook = ttk.Notebook(root)
    notebook.pack(fill="both", expand=True, padx=10, pady=10)

    def make_tab(title: str):
        frame = ttk.Frame(notebook, padding=12)
        notebook.add(frame, text=title)
        return frame

    def text_box(parent, height=18):
        box = tk.Text(parent, height=height, wrap="word", font=("Microsoft YaHei", font_size),
                      background="#FCFDFE", foreground="#1D2939", relief="solid", borderwidth=1,
                      padx=14, pady=12, spacing1=7, spacing3=7, highlightthickness=0)
        box.pack(fill="both", expand=True, pady=8)
        return box

    def set_text(box, content: str):
        box.delete("1.0", "end")
        box.insert("1.0", tr(content))

    def run_async(label: str, work, done):
        status_var.set(f"{label}中……")

        def runner():
            try:
                result = work()
                root.after(0, lambda: (done(result), status_var.set(f"{label}完成")))
            except Exception as e:
                root.after(0, lambda: (messagebox.showerror(label + "失败", str(e)), status_var.set(f"{label}失败")))

        threading.Thread(target=runner, daemon=True).start()

    # 1. 今日概览
    tab_today = make_tab("今日概览")
    today_box = text_box(tab_today, 15)

    def refresh_today():
        set_text(today_box, "正在读取电脑状态、下载文件夹和桌面……")

        def work():
            downloads = scan_folder(data["config"]["downloads"])
            desktop = scan_folder(data["config"].get("desktop", str(Path.home() / "Desktop")))
            tasks = "\n".join(f"{'✅' if t.get('done') else '⬜'} {t.get('text')}" for t in data["tasks"]) or "今天还没有待办，去“待办专注”添加。"
            reminders = "\n".join(f"{r.get('time')} {r.get('text')}" for r in data.get("reminders", [])) or "没有提醒。"
            today = datetime.now().strftime("%Y-%m-%d")
            focus = sum(int(x.get("minutes", 0)) for x in data.get("focus_logs", []) if x.get("date") == today)
            return (
                "【电脑状态】\n" + snapshot_text()
                + "\n\n【下载文件夹】\n" + scan_text(downloads)
                + f"\n\n【桌面】\n文件 {desktop['total_files']} 个，共 {format_size(desktop['total_size'])}。桌面文件太多时，先整理下载和桌面。"
                + f"\n\n【今日待办】\n{tasks}\n\n【提醒】\n{reminders}\n\n今日专注：{focus} 分钟"
            )

        run_async("刷新概览", work, lambda t: set_text(today_box, tr(t)))

    row = ttk.Frame(tab_today)
    row.pack(fill="x")
    ttk.Button(row, text="刷新概览", command=refresh_today).pack(side="left", padx=4)
    ttk.Button(row, text="打开下载文件夹", command=lambda: status_var.set(open_target(data["config"]["downloads"]))).pack(side="left", padx=4)
    ttk.Button(row, text="打开桌面文件夹", command=lambda: status_var.set(open_target(data["config"].get("desktop", str(Path.home() / "Desktop"))))).pack(side="left", padx=4)
    ttk.Button(row, text="生成每日简报", command=lambda: webbrowser.open(generate_report(data).as_uri())).pack(side="left", padx=4)

    # 2. 文件整理
    tab_files = make_tab("文件整理")
    folder_var = tk.StringVar(value=data["config"]["downloads"])
    row = ttk.Frame(tab_files)
    row.pack(fill="x")
    ttk.Entry(row, textvariable=folder_var).pack(side="left", fill="x", expand=True, padx=4)
    ttk.Button(row, text="选文件夹", command=lambda: folder_var.set(filedialog.askdirectory() or folder_var.get())).pack(side="left", padx=4)
    recursive_var = tk.BooleanVar(value=False)
    row = ttk.Frame(tab_files)
    row.pack(fill="x", pady=(6, 0))
    ttk.Checkbutton(row, text="扫描时包含子文件夹", variable=recursive_var).pack(side="left")
    ttk.Label(row, text="整理方式").pack(side="left", padx=(18, 4))
    organize_mode_var = tk.StringVar(value="按类型")
    ttk.Combobox(row, textvariable=organize_mode_var, values=["按类型", "按月份", "按类型+月份"], state="readonly", width=14).pack(side="left")
    last_duplicate_groups = {"groups": []}
    file_box = text_box(tab_files, 11)
    set_text(file_box, "先点「扫描」看这个文件夹有什么；点「整理预览」只预览，不会动文件。")
    duplicate_cancel = threading.Event()

    def save_folder():
        data["config"]["downloads"] = folder_var.get()
        save_data(data)

    def do_scan():
        save_folder()
        folder, recursive = folder_var.get(), recursive_var.get()
        set_text(file_box, "正在扫描……")
        run_async("扫描文件夹", lambda: scan_text(scan_folder(folder, recursive=recursive)), lambda t: set_text(file_box, t))

    def do_duplicates():
        save_folder()
        duplicate_cancel.clear()
        folder = folder_var.get()
        set_text(file_box, "正在找重复文件。大文件多时会慢，可以点“取消查找”。")

        def progress(done, total, path):
            if done == total or done % 10 == 0:
                root.after(0, lambda: status_var.set(f"找重复文件：{done}/{total}"))

        def done(groups):
            if duplicate_cancel.is_set():
                set_text(file_box, "已取消查找重复文件。")
                return
            last_duplicate_groups["groups"] = groups
            if not groups:
                set_text(file_box, "没找到重复文件。")
                return
            lines = [f"找到 {len(groups)} 组重复文件，只列出来，不自动删除。\n"]
            for group in groups[:30]:
                lines.append(f"每份 {format_size(group['size'])}，多占 {format_size(group['wasted'])}：")
                lines.extend(f"  {path}" for path in group["files"])
                lines.append("")
            set_text(file_box, "\n".join(lines))

        run_async("找重复文件", lambda: find_duplicates(folder, recursive=True, progress=progress, cancel_event=duplicate_cancel), done)

    def show_plan(plan, title):
        if not plan:
            set_text(file_box, "没有可处理的文件。正在下载的半成品会自动跳过。")
            return
        lines = [f"{title}：共 {len(plan)} 个文件\n"]
        lines.extend(f"{Path(p['src']).name}  ->  {Path(p['dest']).name}" for p in plan[:100])
        if len(plan) > 100:
            lines.append(f"\n后面还有 {len(plan) - 100} 个没列出来。")
        set_text(file_box, "\n".join(lines))

    def do_preview():
        save_folder()
        run_async("整理预览", lambda: organize_plan(folder_var.get(), {"按类型": "category", "按月份": "month", "按类型+月份": "category_month"}[organize_mode_var.get()]), lambda plan: show_plan(plan, "整理预览"))

    def apply_plan(plan, label):
        if not plan:
            messagebox.showinfo(label, "没有可处理的文件。")
            return
        if not messagebox.askyesno(label, f"确定处理这 {len(plan)} 个文件吗？完成后可连续撤销最近 20 次。"):
            return
        run_async(label, lambda: apply_organize(plan), lambda moves: set_text(file_box, f"{label}完成，处理了 {len(moves)} 个文件。\n不满意就点“撤销上一步”。"))

    def do_apply():
        save_folder()
        apply_plan(organize_plan(folder_var.get(), {"按类型": "category", "按月份": "month", "按类型+月份": "category_month"}[organize_mode_var.get()]), "整理文件")

    rename_prefix_var = tk.StringVar(value="文件")
    rename_date_var = tk.BooleanVar(value=False)
    row = ttk.Frame(tab_files)
    row.pack(fill="x", pady=4)
    ttk.Label(row, text="批量重命名前缀").pack(side="left")
    ttk.Entry(row, textvariable=rename_prefix_var, width=18).pack(side="left", padx=4)
    ttk.Checkbutton(row, text="加日期", variable=rename_date_var).pack(side="left", padx=4)
    ttk.Button(row, text="重命名预览", command=lambda: run_async("重命名预览", lambda: batch_rename_plan(folder_var.get(), rename_prefix_var.get(), rename_date_var.get()), lambda plan: show_plan(plan, "重命名预览"))).pack(side="left", padx=4)
    ttk.Button(row, text="确认重命名", command=lambda: apply_plan(batch_rename_plan(folder_var.get(), rename_prefix_var.get(), rename_date_var.get()), "批量重命名")).pack(side="left", padx=4)

    row = ttk.Frame(tab_files)
    row.pack(fill="x", pady=4)
    ttk.Label(row, text="按文件名搜索").pack(side="left")
    file_search_var = tk.StringVar()
    ttk.Entry(row, textvariable=file_search_var, width=24).pack(side="left", padx=4)

    def do_file_search():
        query = file_search_var.get().strip()
        if not query:
            messagebox.showinfo("搜索文件", "先输入文件名关键词。")
            return
        def done(results):
            if not results:
                set_text(file_box, f"没找到名字里带“{query}”的文件。")
                return
            lines = [f"找到 {len(results)} 个文件：\n"]
            lines.extend(f"{r['name']}｜{format_size(r['size'])}｜{r['modified']}\n  {r['path']}" for r in results)
            set_text(file_box, "\n".join(lines))
        run_async("搜索文件", lambda: search_files(folder_var.get(), query, recursive=True), done)

    def do_old_files():
        def done(results):
            if not results:
                set_text(file_box, "没有超过 90 天没改过的文件。")
                return
            lines = ["超过 90 天没改过的文件（只列出来，不删除）：\n"]
            lines.extend(f"{r['name']}｜{format_size(r['size'])}｜{r['modified']}\n  {r['path']}" for r in results)
            set_text(file_box, "\n".join(lines))
        run_async("查找旧文件", lambda: old_files(folder_var.get(), 90), done)

    def do_empty_folders():
        run_async("查找空文件夹", lambda: empty_folders(folder_var.get()), lambda r: set_text(file_box, "空文件夹（只列出来，不删除）：\n\n" + ("\n".join(r) or "没有空文件夹。")))

    def export_duplicate_report():
        groups = last_duplicate_groups["groups"]
        if not groups:
            messagebox.showinfo("导出报告", "先点“找重复文件”，找到后再导出。")
            return
        path = filedialog.asksaveasfilename(defaultextension=".txt", filetypes=[("文本文件", "*.txt")], initialfile="重复文件报告.txt")
        if path:
            Path(path).write_text(duplicate_report_text(groups), encoding="utf-8")
            status_var.set(f"重复文件报告已保存：{path}")

    ttk.Button(row, text="搜索", command=do_file_search).pack(side="left", padx=4)
    ttk.Button(row, text="90天旧文件", command=do_old_files).pack(side="left", padx=4)
    ttk.Button(row, text="空文件夹", command=do_empty_folders).pack(side="left", padx=4)
    ttk.Button(row, text="导出重复报告", command=export_duplicate_report).pack(side="left", padx=4)


    row = ttk.Frame(tab_files)
    row.pack(fill="x")
    for label, cmd in [
        ("扫描", do_scan),
        ("找重复文件", do_duplicates),
        ("取消查找", duplicate_cancel.set),
        ("整理预览", do_preview),
        ("确认整理", do_apply),
        ("撤销上一步", lambda: run_async("撤销", undo_last_organize, lambda c: set_text(file_box, f"已撤销 {c} 个文件。" if c else "没有可撤销的记录。"))),
        ("打开这个文件夹", lambda: status_var.set(open_target(folder_var.get()))),
    ]:
        ttk.Button(row, text=label, command=cmd).pack(side="left", padx=4)

    # 3. 待办专注
    tab_focus = make_tab("待办专注")
    timer_top = ttk.Frame(tab_focus)
    timer_top.pack(fill="x")
    ttk.Label(timer_top, text="专注分钟：").pack(side="left")
    timer_minutes_var = tk.IntVar(value=int(data["config"].get("timer_minutes", 25) or 25))
    ttk.Spinbox(timer_top, from_=5, to=120, increment=5, width=6, textvariable=timer_minutes_var).pack(side="left", padx=4)
    timer_label = ttk.Label(timer_top, text="25:00", font=("Microsoft YaHei", 30, "bold"))
    timer_label.pack(side="left", padx=18)
    focus_today_var = tk.StringVar(value="")
    ttk.Label(timer_top, textvariable=focus_today_var).pack(side="left", padx=8)
    timer_state = {"seconds": timer_minutes_var.get() * 60, "total_minutes": timer_minutes_var.get(), "running": False, "job": None, "deadline": None}

    def draw_timer():
        minutes, seconds = divmod(max(0, int(timer_state["seconds"])), 60)
        timer_label.config(text=f"{minutes:02d}:{seconds:02d}")

    def refresh_focus_today():
        today = datetime.now().strftime("%Y-%m-%d")
        minutes = sum(int(x.get("minutes", 0)) for x in data.get("focus_logs", []) if x.get("date") == today)
        focus_today_var.set(f"今日专注：{minutes} 分钟")

    def finish_timer():
        timer_state["running"] = False
        timer_state["job"] = None
        minutes = int(timer_state["total_minutes"])
        data.setdefault("focus_logs", []).append({"date": datetime.now().strftime("%Y-%m-%d"), "minutes": minutes})
        save_data(data)
        refresh_focus_today()
        messagebox.showinfo("时间到", f"{minutes} 分钟完成，休息一下眼睛。")

    def tick():
        if not timer_state["running"]:
            return
        timer_state["seconds"] = max(0, round(timer_state["deadline"] - time.monotonic()))
        draw_timer()
        if timer_state["seconds"] <= 0:
            finish_timer()
            return
        timer_state["job"] = root.after(250, tick)

    def start_timer():
        if timer_state["running"]:
            return
        if timer_state["seconds"] <= 0:
            reset_timer()
        timer_state["running"] = True
        timer_state["deadline"] = time.monotonic() + timer_state["seconds"]
        tick()

    def pause_timer():
        if timer_state["running"] and timer_state["deadline"]:
            timer_state["seconds"] = max(0, round(timer_state["deadline"] - time.monotonic()))
        timer_state["running"] = False
        if timer_state["job"]:
            root.after_cancel(timer_state["job"])
            timer_state["job"] = None
        draw_timer()

    def reset_timer():
        pause_timer()
        minutes = max(5, min(120, int(timer_minutes_var.get() or 25)))
        timer_minutes_var.set(minutes)
        data["config"]["timer_minutes"] = minutes
        save_data(data)
        timer_state["total_minutes"] = minutes
        timer_state["seconds"] = minutes * 60
        draw_timer()

    row = ttk.Frame(tab_focus)
    row.pack(pady=4)
    ttk.Button(row, text="开始专注", command=start_timer).pack(side="left", padx=4)
    ttk.Button(row, text="暂停", command=pause_timer).pack(side="left", padx=4)
    ttk.Button(row, text="重置计时", command=reset_timer).pack(side="left", padx=4)

    ttk.Label(tab_focus, text="待办（双击切换完成；可设优先级和截止日期）").pack(anchor="w", pady=(8, 2))
    task_filter_var = tk.StringVar(value="全部")
    row = ttk.Frame(tab_focus)
    row.pack(fill="x")
    ttk.Label(row, text="筛选").pack(side="left")
    ttk.Combobox(row, textvariable=task_filter_var, values=["全部", "未完成", "已逾期", "高优先级", "已完成"], state="readonly", width=12).pack(side="left", padx=4)
    task_list = tk.Listbox(tab_focus, height=5, font=("Microsoft YaHei", font_size), activestyle="none", relief="solid", borderwidth=1, highlightthickness=0, selectbackground="#DCE9FD", selectforeground="#1D2939")
    task_list.pack(fill="x", pady=4)
    visible_task_indices = []
    task_var = tk.StringVar()
    task_priority_var = tk.StringVar(value="中")
    task_due_var = tk.StringVar()
    row = ttk.Frame(tab_focus)
    row.pack(fill="x", pady=6)
    ttk.Entry(row, textvariable=task_var).pack(side="left", fill="x", expand=True, padx=4)
    ttk.Combobox(row, textvariable=task_priority_var, values=["高", "中", "低"], state="readonly", width=6).pack(side="left", padx=4)
    ttk.Label(row, text="截止").pack(side="left")
    ttk.Entry(row, textvariable=task_due_var, width=12).pack(side="left", padx=4)

    def refresh_tasks():
        task_list.delete(0, "end")
        visible_task_indices.clear()
        today = datetime.now().strftime("%Y-%m-%d")
        ordered = sorted(range(len(data["tasks"])), key=lambda i: task_sort_key(data["tasks"][i]))
        for index in ordered:
            task = data["tasks"][index]
            mode = task_filter_var.get()
            if mode == "未完成" and task.get("done"):
                continue
            if mode == "已完成" and not task.get("done"):
                continue
            if mode == "高优先级" and task.get("priority") != "高":
                continue
            if mode == "已逾期" and (task.get("done") or not task.get("due") or task.get("due") >= today):
                continue
            visible_task_indices.append(index)
            due = f"｜截止 {task.get('due')}" if task.get("due") else ""
            overdue = "｜已逾期" if task.get("due") and task.get("due") < today and not task.get("done") else ""
            task_list.insert("end", f"{'✅' if task.get('done') else '⬜'} [{task.get('priority', '中')}] {task.get('text')}{due}{overdue}")
        refresh_focus_today()

    task_filter_var.trace_add("write", lambda *_args: refresh_tasks())

    def valid_due(text):
        if not text:
            return True
        try:
            datetime.strptime(text, "%Y-%m-%d")
            return True
        except ValueError:
            return False

    def add_task():
        text = task_var.get().strip()
        due = task_due_var.get().strip()
        if not text:
            return
        if not valid_due(due):
            messagebox.showerror("日期不对", "截止日期填 2026-12-31 这种格式，或留空。")
            return
        data["tasks"].append({"text": text, "done": False, "priority": task_priority_var.get(), "due": due})
        save_data(data)
        task_var.set("")
        task_due_var.set("")
        refresh_tasks()

    def selected_task_index():
        selection = task_list.curselection()
        return visible_task_indices[selection[0]] if selection and selection[0] < len(visible_task_indices) else None

    def toggle_task(_event=None):
        index = selected_task_index()
        if index is None:
            return
        data["tasks"][index]["done"] = not data["tasks"][index].get("done")
        save_data(data)
        refresh_tasks()

    def edit_task():
        index = selected_task_index()
        if index is None:
            return
        task = data["tasks"][index]
        task_var.set(task.get("text", ""))
        task_priority_var.set(task.get("priority", "中"))
        task_due_var.set(task.get("due", ""))
        status_var.set("已回填到输入框，改完点“保存修改”")

    def save_task_edit():
        index = selected_task_index()
        text, due = task_var.get().strip(), task_due_var.get().strip()
        if index is None or not text:
            return
        if not valid_due(due):
            messagebox.showerror("日期不对", "截止日期填 2026-12-31 这种格式，或留空。")
            return
        data["tasks"][index].update({"text": text, "priority": task_priority_var.get(), "due": due})
        save_data(data)
        task_var.set("")
        task_due_var.set("")
        refresh_tasks()

    def delete_task():
        index = selected_task_index()
        if index is not None and messagebox.askyesno("删除待办", f"确定删除“{data['tasks'][index].get('text')}”吗？"):
            data["tasks"].pop(index)
            save_data(data)
            refresh_tasks()

    task_list.bind("<Double-Button-1>", toggle_task)
    ttk.Button(row, text="加待办", command=add_task).pack(side="left", padx=4)
    row = ttk.Frame(tab_focus)
    row.pack(fill="x")
    ttk.Button(row, text="切换完成状态", command=toggle_task).pack(side="left", padx=4)
    ttk.Button(row, text="编辑选中", command=edit_task).pack(side="left", padx=4)
    ttk.Button(row, text="保存修改", command=save_task_edit).pack(side="left", padx=4)
    ttk.Button(row, text="删除选中待办", command=delete_task).pack(side="left", padx=4)
    ttk.Button(row, text="重置今日待办", command=lambda: (reset_tasks(data), save_data(data), refresh_tasks())).pack(side="left", padx=4)

    ttk.Label(tab_focus, text="提醒（格式 14:30；程序开着时到点弹窗）").pack(anchor="w", pady=(12, 2))
    reminder_time_var, reminder_text_var = tk.StringVar(), tk.StringVar()
    reminder_repeat_var = tk.StringVar(value="每天")
    row = ttk.Frame(tab_focus)
    row.pack(fill="x")
    ttk.Entry(row, textvariable=reminder_time_var, width=10).pack(side="left", padx=4)
    ttk.Entry(row, textvariable=reminder_text_var).pack(side="left", fill="x", expand=True, padx=4)
    ttk.Combobox(row, textvariable=reminder_repeat_var, values=["每天", "工作日", "只提醒一次"], state="readonly", width=12).pack(side="left", padx=4)
    reminder_list = tk.Listbox(tab_focus, height=3, font=("Microsoft YaHei", font_size), activestyle="none", relief="solid", borderwidth=1, highlightthickness=0, selectbackground="#DCE9FD", selectforeground="#1D2939")
    reminder_list.pack(fill="x", pady=6)

    def refresh_reminders():
        reminder_list.delete(0, "end")
        for item in data.get("reminders", []):
            reminder_list.insert("end", f"{item.get('time')}  [{item.get('repeat', '每天')}]  {item.get('text')}")

    def add_reminder():
        time_text, text = reminder_time_var.get().strip(), reminder_text_var.get().strip()
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", time_text) or not text:
            messagebox.showerror("提醒没填对", "时间填 14:30 这种格式，内容不能为空。")
            return
        data.setdefault("reminders", []).append({"time": time_text, "text": text, "repeat": reminder_repeat_var.get(), "fired_date": ""})
        save_data(data)
        reminder_text_var.set("")
        refresh_reminders()

    def delete_reminder():
        index = selected_index(reminder_list, data.get("reminders", []))
        if index is not None:
            data["reminders"].pop(index)
            save_data(data)
            refresh_reminders()

    def show_reminder(item):
        win = tk.Toplevel(root)
        win.title("提醒")
        win.geometry("380x180")
        win.transient(root)
        ttk.Label(win, text=item.get("text", ""), wraplength=340, font=("Microsoft YaHei", font_size + 2, "bold")).pack(padx=16, pady=20)
        row = ttk.Frame(win)
        row.pack(pady=8)
        ttk.Button(row, text="知道了", command=win.destroy).pack(side="left", padx=6)
        def snooze():
            from datetime import timedelta
            item["time"] = (datetime.now() + timedelta(minutes=10)).strftime("%H:%M")
            item["fired_date"] = ""
            save_data(data)
            refresh_reminders()
            win.destroy()
        ttk.Button(row, text="10分钟后再提醒", command=snooze).pack(side="left", padx=6)
        win.lift()
        win.focus_set()

    def check_reminders():
        now = datetime.now()
        changed = False
        for item in data.get("reminders", []):
            if reminder_should_fire(item, now):
                item["fired_date"] = now.strftime("%Y-%m-%d")
                changed = True
                show_reminder(item)
        if changed:
            save_data(data)
        root.after(30000, check_reminders)

    ttk.Button(row, text="加提醒", command=add_reminder).pack(side="left", padx=4)
    ttk.Button(tab_focus, text="删除选中提醒", command=delete_reminder).pack(anchor="w")
    ttk.Label(tab_focus, text="随手记（自动保存到本机）").pack(anchor="w", pady=(10, 2))
    notes_box = tk.Text(tab_focus, height=2, wrap="word", font=("Microsoft YaHei", font_size))
    notes_box.pack(fill="both", expand=True)
    notes_box.insert("1.0", data.get("notes", ""))

    def save_notes(_event=None):
        data["notes"] = notes_box.get("1.0", "end-1c")
        save_data(data)
        status_var.set("随手记已保存")

    notes_box.bind("<FocusOut>", save_notes)
    ttk.Button(tab_focus, text="保存随手记", command=save_notes).pack(anchor="w", pady=4)
    draw_timer()

    # 4. 剪贴板与文本
    tab_text = make_tab("剪贴板与文本")
    ttk.Label(tab_text, text="把文字粘贴到下面，或点“读取剪贴板”。处理结果可一键复制。").pack(anchor="w")
    input_box = tk.Text(tab_text, height=7, wrap="word", font=("Microsoft YaHei", font_size))
    input_box.pack(fill="both", expand=True, pady=6)
    output_box = tk.Text(tab_text, height=7, wrap="word", font=("Microsoft YaHei", font_size))
    output_box.pack(fill="both", expand=True, pady=6)
    clipboard_history = []
    if data["config"].get("clipboard_history_enabled"):
        for item in data.get("clipboard_history", []):
            if isinstance(item, dict) and item.get("text"):
                clipboard_history.append(item)
            elif isinstance(item, str):
                clipboard_history.append({"text": item, "pinned": False, "time": ""})

    def get_input():
        return input_box.get("1.0", "end-1c")

    def set_output(text):
        output_box.delete("1.0", "end")
        output_box.insert("1.0", text)
        stats = text_stats(text)
        status_var.set(f"结果：{stats['chars']} 字符｜{stats['lines']} 行｜约 {stats['words']} 个字/词")

    def read_clipboard():
        try:
            text = root.clipboard_get()
        except Exception:
            messagebox.showinfo("剪贴板", "剪贴板里没有可读取的文字。")
            return
        input_box.delete("1.0", "end")
        input_box.insert("1.0", text)
        if text and all(item.get("text") != text for item in clipboard_history):
            clipboard_history.insert(0, {"text": text, "pinned": False, "time": datetime.now().strftime("%Y-%m-%d %H:%M")})
            pinned = [x for x in clipboard_history if x.get("pinned")]
            normal = [x for x in clipboard_history if not x.get("pinned")][:50]
            clipboard_history[:] = pinned + normal
            if data["config"].get("clipboard_history_enabled"):
                data["clipboard_history"] = clipboard_history
                save_data(data)
            refresh_clipboard_history()
        status_var.set(f"已读取剪贴板，本次运行已记录 {len(clipboard_history)} 条")

    def copy_output():
        text = output_box.get("1.0", "end-1c")
        root.clipboard_clear()
        root.clipboard_append(text)
        root.update()
        status_var.set("结果已复制到剪贴板")

    def transform(mode):
        try:
            set_output(clean_text(get_input(), mode))
        except Exception as e:
            messagebox.showerror("处理失败", str(e))

    row = ttk.Frame(tab_text)
    row.pack(fill="x")
    ttk.Button(row, text="读取剪贴板", command=read_clipboard).pack(side="left", padx=4)
    ttk.Button(row, text="复制结果", command=copy_output).pack(side="left", padx=4)
    ttk.Button(row, text="查看本次剪贴板记录", command=lambda: set_output("\n\n---\n\n".join(item.get("text", "") for item in clipboard_history) or "还没有记录。")).pack(side="left", padx=4)
    text_actions = [("去空行", "trim"), ("删重复行", "dedupe_lines"), ("合并一行", "one_line"), ("转大写", "upper"), ("转小写", "lower"), ("格式化 JSON", "json"), ("提取链接", "extract_links"), ("清理链接参数", "clean_links"), ("提取邮箱/手机", "extract_contacts")]
    for chunk in [text_actions[:5], text_actions[5:]]:
        row = ttk.Frame(tab_text)
        row.pack(fill="x", pady=2)
        for label, mode in chunk:
            ttk.Button(row, text=label, command=lambda m=mode: transform(m)).pack(side="left", padx=4)
    row = ttk.Frame(tab_text)
    row.pack(fill="x", pady=4)
    ttk.Label(row, text="强密码长度").pack(side="left")
    password_len_var = tk.IntVar(value=16)
    ttk.Spinbox(row, from_=8, to=64, width=6, textvariable=password_len_var).pack(side="left", padx=4)
    ttk.Button(row, text="生成强密码", command=lambda: set_output(generate_password(password_len_var.get()))).pack(side="left", padx=4)
    ttk.Button(row, text="统计字数", command=lambda: set_output(str(text_stats(get_input())))).pack(side="left", padx=4)

    ttk.Label(tab_text, text="剪贴板记录（默认只记本次运行；可在“设置与数据”开启长期保存）").pack(anchor="w", pady=(12, 2))
    row = ttk.Frame(tab_text)
    row.pack(fill="x")
    clipboard_search_var = tk.StringVar()
    ttk.Entry(row, textvariable=clipboard_search_var).pack(side="left", fill="x", expand=True, padx=4)
    clipboard_list = tk.Listbox(tab_text, height=4, font=("Microsoft YaHei", font_size), activestyle="none", relief="solid", borderwidth=1, highlightthickness=0, selectbackground="#DCE9FD", selectforeground="#1D2939")
    clipboard_list.pack(fill="x", pady=6)
    visible_clipboard_indices = []

    def refresh_clipboard_history(*_args):
        query = clipboard_search_var.get().strip().lower()
        clipboard_list.delete(0, "end")
        visible_clipboard_indices.clear()
        for index, item in enumerate(clipboard_history):
            text = item.get("text", "")
            if query and query not in text.lower():
                continue
            visible_clipboard_indices.append(index)
            preview = text.replace("\n", " ")[:90]
            clipboard_list.insert("end", f"{'📌 ' if item.get('pinned') else ''}{item.get('time', '')} {preview}")

    def selected_clipboard_index():
        selection = clipboard_list.curselection()
        return visible_clipboard_indices[selection[0]] if selection and selection[0] < len(visible_clipboard_indices) else None

    def load_clipboard_item(_event=None):
        index = selected_clipboard_index()
        if index is not None:
            input_box.delete("1.0", "end")
            input_box.insert("1.0", clipboard_history[index].get("text", ""))

    def toggle_clipboard_pin():
        index = selected_clipboard_index()
        if index is None:
            return
        clipboard_history[index]["pinned"] = not clipboard_history[index].get("pinned")
        if data["config"].get("clipboard_history_enabled"):
            data["clipboard_history"] = clipboard_history
            save_data(data)
        refresh_clipboard_history()

    def clear_clipboard_history():
        if messagebox.askyesno("清空剪贴板记录", "确定清空 DayDesk 里的剪贴板记录吗？不会影响 Windows 剪贴板。"):
            clipboard_history.clear()
            data["clipboard_history"] = []
            save_data(data)
            refresh_clipboard_history()

    clipboard_search_var.trace_add("write", refresh_clipboard_history)
    clipboard_list.bind("<Double-Button-1>", load_clipboard_item)
    ttk.Button(row, text="置顶/取消置顶", command=toggle_clipboard_pin).pack(side="left", padx=4)
    ttk.Button(row, text="清空记录", command=clear_clipboard_history).pack(side="left", padx=4)
    refresh_clipboard_history()


    # 5. 电脑维护
    tab_maint = make_tab("电脑维护")
    maint_box = text_box(tab_maint, 12)
    set_text(
        maint_box,
        "这里只检查和打开系统页面，不自动删除文件、不改注册表。\n"
        "先看哪里占空间，再决定要不要清理。下载、桌面和文档里的个人文件不要乱删。",
    )

    def show_cleanup():
        def work():
            lines = ["常见占空间位置（只统计，不删除）：\n"]
            for item in cleanup_candidates(data):
                note = "（文件太多，只统计前一部分）" if item["truncated"] else ""
                lines.append(f"{item['name']}：{item['files']} 个文件，{format_size(item['size'])}{note}\n  {item['path']}")
            lines.append("\n建议：先看下载文件夹和桌面，再用 Windows“设置 -> 系统 -> 存储”清理临时文件。")
            return "\n".join(lines)

        run_async("统计空间", work, lambda t: set_text(maint_box, t))

    def show_startup():
        def work():
            apps = startup_apps()
            if os.name != "nt":
                return "开机启动项检查只支持 Windows。"
            if not apps:
                return "没读到开机启动项。"
            lines = [f"开机启动项共 {len(apps)} 个（只读列表，不在这里修改）：\n"]
            lines.extend(f"- {a['name']}（{a['source']}）\n  {a['command']}" for a in apps)
            lines.append("\n要关闭启动项：按 Ctrl+Shift+Esc 打开任务管理器 -> 启动应用。")
            return "\n".join(lines)

        run_async("读取启动项", work, lambda t: set_text(maint_box, t))

    def show_network():
        info = network_info()
        set_text(maint_box, f"电脑名：{info['hostname']}\n本机 IPv4：{'、'.join(info['ipv4']) or '未读到'}\n\n网络不通时先 Ping 网关或 1.1.1.1。")

    def show_drives():
        lines = ["磁盘空间：\n"]
        for drive in drives_info():
            lines.append(f"{drive['name']} 共 {format_size(drive['total'])}，剩余 {format_size(drive['free'])}，已用 {drive['used_percent']}%")
        set_text(maint_box, "\n".join(lines))

    def show_processes():
        def work():
            processes = top_processes()
            if not processes:
                return "没读到进程列表。"
            lines = ["占用内存较多的程序（只读，不在这里结束进程）：\n"]
            lines.extend(f"{x['name']}｜PID {x['pid']}｜{format_size(x['memory_kb'] * 1024)}" for x in processes)
            lines.append("\n电脑卡时先看排在前面的程序，确认不用了再到任务管理器关闭。")
            return "\n".join(lines)
        run_async("读取进程", work, lambda t: set_text(maint_box, t))

    def show_installed_apps():
        if os.name != "nt":
            set_text(maint_box, tr("已安装软件列表只支持 Windows。"))
            return
        win = tk.Toplevel(root)
        win.title(tr("已安装软件"))
        win.geometry("800x600")
        win.configure(background="#F2F5F9")
        search_var = tk.StringVar()
        row = ttk.Frame(win)
        row.pack(fill="x", padx=10, pady=8)
        ttk.Label(row, text="搜索软件").pack(side="left")
        ttk.Entry(row, textvariable=search_var, width=36).pack(side="left", padx=6)
        app_list = tk.Listbox(win, font=("Microsoft YaHei", font_size + 1), activestyle="none", relief="solid", borderwidth=1, highlightthickness=0, selectbackground="#DCE9FD", selectforeground="#1D2939")
        app_list.pack(fill="both", expand=True, padx=10)
        info_var = tk.StringVar(value="")
        ttk.Label(win, textvariable=info_var, wraplength=720).pack(anchor="w", padx=10, pady=6)
        state = {"apps": [], "shown": [], "leftovers": []}

        def refresh_list():
            state["apps"] = installed_apps(limit=500)
            query = search_var.get().strip().lower()
            state["shown"] = [a for a in state["apps"] if query in a["name"].lower() or query in a.get("publisher", "").lower()]
            app_list.delete(0, "end")
            for app in state["shown"]:
                label = app["name"]
                if app.get("version"):
                    label += f"  {app['version']}"
                if app.get("publisher"):
                    label += f"  |  {app['publisher']}"
                app_list.insert("end", label)
            info_var.set(tr(f"已安装软件共 {len(state['shown'])} 个。选中后点「卸载选中软件」，卸载完再点「扫描残留」。"))

        def selected_app():
            selection = app_list.curselection()
            if not selection or selection[0] >= len(state["shown"]):
                messagebox.showinfo(tr("已安装软件"), tr("先在列表里选中一个软件。"))
                return None
            return state["shown"][selection[0]]

        def do_uninstall():
            app = selected_app()
            if not app:
                return
            if not messagebox.askyesno(tr("确认卸载"), tr(f"确定卸载「{app['name']}」吗？\n\n将运行它自己的卸载程序：\n{app.get('uninstall_string') or '（没有登记卸载命令）'}")):
                return
            info_var.set(tr(uninstall_app(app)))

        def do_scan_leftovers():
            app = selected_app()
            if not app:
                return
            state["leftovers"] = leftover_candidates(app)
            app_list.delete(0, "end")
            for path in state["leftovers"]:
                app_list.insert("end", path)
            state["shown"] = []
            info_var.set(tr(f"找到 {len(state['leftovers'])} 个疑似残留。确认不要了再选中点「删除选中残留」；点「刷新列表」回到软件列表。") if state["leftovers"] else tr("没找到明显残留。点「刷新列表」回到软件列表。"))

        def do_delete_leftovers():
            selection = app_list.curselection()
            if not state["leftovers"] or not selection:
                messagebox.showinfo(tr("扫描残留"), tr("先扫描残留，再选中要删除的项。"))
                return
            paths = [state["leftovers"][i] for i in selection if i < len(state["leftovers"])]
            if not messagebox.askyesno(tr("确认删除残留"), tr("确定删除选中的残留文件夹吗？删了不能恢复。\n\n" + "\n".join(paths))):
                return
            info_var.set(tr(delete_leftovers(paths)))
            state["leftovers"] = []
            refresh_list()

        def do_open_folder():
            app = selected_app()
            if app and app.get("install_location"):
                info_var.set(tr(open_target(app["install_location"])))
            elif app:
                info_var.set(tr("这个软件没有登记安装文件夹。"))

        row = ttk.Frame(win)
        row.pack(fill="x", padx=10, pady=8)
        ttk.Button(row, text="卸载选中软件", command=do_uninstall).pack(side="left", padx=4)
        ttk.Button(row, text="扫描残留", command=do_scan_leftovers).pack(side="left", padx=4)
        ttk.Button(row, text="删除选中残留", command=do_delete_leftovers).pack(side="left", padx=4)
        ttk.Button(row, text="打开安装文件夹", command=do_open_folder).pack(side="left", padx=4)
        ttk.Button(row, text="刷新列表", command=refresh_list).pack(side="left", padx=4)
        search_var.trace_add("write", lambda *_: refresh_list())
        refresh_list()

    row = ttk.Frame(tab_maint)
    row.pack(fill="x")
    ttk.Button(row, text="看哪里占空间", command=show_cleanup).pack(side="left", padx=4)
    ttk.Button(row, text="看开机启动项", command=show_startup).pack(side="left", padx=4)
    ttk.Button(row, text="看本机网络", command=show_network).pack(side="left", padx=4)
    ttk.Button(row, text="看所有磁盘", command=show_drives).pack(side="left", padx=4)
    ttk.Button(row, text="看占用内存的程序", command=show_processes).pack(side="left", padx=4)
    ttk.Button(row, text="看已安装软件", command=show_installed_apps).pack(side="left", padx=4)
    ttk.Button(row, text="打开 Windows 存储设置", command=lambda: status_var.set(open_target("ms-settings:storagesense") if os.name == "nt" else "只支持 Windows")).pack(side="left", padx=4)

    row = ttk.Frame(tab_maint)
    row.pack(fill="x", pady=8)
    ttk.Label(row, text="Ping 地址").pack(side="left")
    ping_var = tk.StringVar(value="1.1.1.1")
    ttk.Entry(row, textvariable=ping_var, width=22).pack(side="left", padx=4)
    ttk.Button(row, text="开始 Ping", command=lambda: run_async("Ping", lambda: ping_host(ping_var.get()), lambda t: set_text(maint_box, t))).pack(side="left", padx=4)

    row = ttk.Frame(tab_maint)
    row.pack(fill="x", pady=4)
    ttk.Label(row, text="定时关机分钟").pack(side="left")
    shutdown_minutes_var = tk.IntVar(value=30)
    ttk.Spinbox(row, from_=1, to=1440, width=8, textvariable=shutdown_minutes_var).pack(side="left", padx=4)

    def do_shutdown(action):
        label = {"shutdown": "关机", "restart": "重启"}.get(action, action)
        if messagebox.askyesno("确认", f"确定设置 {shutdown_minutes_var.get()} 分钟后{label}吗？请先保存正在编辑的文件。"):
            set_text(maint_box, schedule_shutdown(shutdown_minutes_var.get(), action))

    ttk.Button(row, text="定时关机", command=lambda: do_shutdown("shutdown")).pack(side="left", padx=4)
    ttk.Button(row, text="定时重启", command=lambda: do_shutdown("restart")).pack(side="left", padx=4)
    ttk.Button(row, text="取消定时关机", command=lambda: set_text(maint_box, cancel_shutdown())).pack(side="left", padx=4)

    # 6. 快捷启动与备份
    tab_quick = make_tab("快捷启动与备份")
    ttk.Label(tab_quick, text="常用文件夹、程序和网址（双击打开）").pack(anchor="w")
    shortcut_list = tk.Listbox(tab_quick, height=6, font=("Microsoft YaHei", font_size), activestyle="none", relief="solid", borderwidth=1, highlightthickness=0, selectbackground="#DCE9FD", selectforeground="#1D2939")
    shortcut_list.pack(fill="x", pady=6)
    shortcut_name_var, shortcut_target_var = tk.StringVar(), tk.StringVar()
    row = ttk.Frame(tab_quick)
    row.pack(fill="x", pady=3)
    ttk.Label(row, text="名称").pack(side="left")
    ttk.Entry(row, textvariable=shortcut_name_var, width=18).pack(side="left", padx=4)
    ttk.Label(row, text="路径或网址").pack(side="left")
    ttk.Entry(row, textvariable=shortcut_target_var).pack(side="left", fill="x", expand=True, padx=4)
    ttk.Button(row, text="选文件/文件夹", command=lambda: shortcut_target_var.set(filedialog.askopenfilename() or filedialog.askdirectory() or shortcut_target_var.get())).pack(side="left", padx=4)

    def refresh_shortcuts():
        shortcut_list.delete(0, "end")
        for item in data.get("shortcuts", []):
            shortcut_list.insert("end", f"{item.get('name')}  ->  {item.get('target')}")

    def open_shortcut(_event=None):
        index = selected_index(shortcut_list, data.get("shortcuts", []))
        if index is not None:
            status_var.set(open_target(data["shortcuts"][index].get("target", "")))

    def add_shortcut():
        name, target = shortcut_name_var.get().strip(), shortcut_target_var.get().strip()
        if not name or not target:
            messagebox.showerror("没填完整", "名称和路径/网址都要填。")
            return
        data.setdefault("shortcuts", []).append({"name": name, "target": target})
        save_data(data)
        shortcut_name_var.set("")
        shortcut_target_var.set("")
        refresh_shortcuts()

    def delete_shortcut():
        index = selected_index(shortcut_list, data.get("shortcuts", []))
        if index is not None and messagebox.askyesno("删除快捷方式", "只删除列表里的快捷方式，不删除原文件。确定吗？"):
            data["shortcuts"].pop(index)
            save_data(data)
            refresh_shortcuts()

    shortcut_list.bind("<Double-Button-1>", open_shortcut)
    row = ttk.Frame(tab_quick)
    row.pack(fill="x")
    ttk.Button(row, text="打开选中项", command=open_shortcut).pack(side="left", padx=4)
    ttk.Button(row, text="添加快捷方式", command=add_shortcut).pack(side="left", padx=4)
    ttk.Button(row, text="删除选中项", command=delete_shortcut).pack(side="left", padx=4)

    ttk.Label(tab_quick, text="简单备份：只复制新增/改过的文件，不删除备份里的旧文件").pack(anchor="w", pady=(16, 4))
    backup_source_var = tk.StringVar(value=data["config"].get("backup_source", str(Path.home() / "Documents")))
    backup_dest_var = tk.StringVar(value=data["config"].get("backup_dest", ""))
    for label, var in [("要备份的文件夹", backup_source_var), ("备份到哪里", backup_dest_var)]:
        row = ttk.Frame(tab_quick)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text=label, width=16).pack(side="left")
        ttk.Entry(row, textvariable=var).pack(side="left", fill="x", expand=True, padx=4)
        ttk.Button(row, text="选择", command=lambda v=var: v.set(filedialog.askdirectory() or v.get())).pack(side="left", padx=4)
    backup_box = text_box(tab_quick, 6)

    def save_backup_config():
        data["config"]["backup_source"] = backup_source_var.get()
        data["config"]["backup_dest"] = backup_dest_var.get()
        save_data(data)

    def preview_backup():
        save_backup_config()
        if not backup_dest_var.get().strip():
            messagebox.showerror("没选备份位置", "先选一个备份文件夹，最好是移动硬盘或另一个磁盘。")
            return
        run_async(
            "备份预览",
            lambda: backup_plan(backup_source_var.get(), backup_dest_var.get()),
            lambda plan: set_text(backup_box, f"需要复制 {len(plan)} 个文件，共 {format_size(sum(p['size'] for p in plan))}。\n" + "\n".join(Path(p["src"]).name for p in plan[:50])),
        )

    def do_backup():
        save_backup_config()
        plan = backup_plan(backup_source_var.get(), backup_dest_var.get())
        if not plan:
            messagebox.showinfo("备份", "没有需要复制的新文件。")
            return
        if not messagebox.askyesno("确认备份", f"确定复制 {len(plan)} 个文件到备份文件夹吗？不会删除任何文件。"):
            return
        run_async("备份文件", lambda: apply_backup(plan), lambda r: (data["config"].__setitem__("last_backup_at", datetime.now().strftime("%Y-%m-%d %H:%M")), save_data(data), refresh_backup_label(), set_text(backup_box, f"备份完成：复制 {r['copied']} 个文件，共 {format_size(r['size'])}。")))

    backup_label_var = tk.StringVar(value="")
    ttk.Label(tab_quick, textvariable=backup_label_var).pack(anchor="w", pady=4)

    def refresh_backup_label():
        last = data["config"].get("last_backup_at") or "还没备份过"
        backup_label_var.set(f"上次备份：{last}")

    def verify_current_backup():
        save_backup_config()
        if not backup_dest_var.get().strip():
            messagebox.showerror("没选备份位置", "先选备份文件夹。")
            return
        def done(result):
            lines = [f"备份检查：正常 {result['ok']} 个，缺少 {result['missing']} 个，大小不同 {result['different']} 个。"]
            lines.extend(result["examples"])
            set_text(backup_box, "\n".join(lines))
        run_async("检查备份", lambda: verify_backup(backup_source_var.get(), backup_dest_var.get()), done)

    def restore_backup():
        save_backup_config()
        if not backup_dest_var.get().strip():
            messagebox.showerror("没选备份位置", "先选备份文件夹。")
            return
        plan = backup_plan(backup_dest_var.get(), backup_source_var.get())
        if not plan:
            messagebox.showinfo("恢复备份", "没有需要恢复的新文件。")
            return
        if not messagebox.askyesno("确认恢复", f"确定把备份里的 {len(plan)} 个文件复制回原文件夹吗？只复制缺少或较新的文件，不删除现有文件。"):
            return
        run_async("恢复备份", lambda: apply_backup(plan), lambda r: set_text(backup_box, f"恢复完成：复制 {r['copied']} 个文件，共 {format_size(r['size'])}。"))

    refresh_backup_label()


    row = ttk.Frame(tab_quick)
    row.pack(fill="x")
    ttk.Button(row, text="备份预览", command=preview_backup).pack(side="left", padx=4)
    ttk.Button(row, text="确认备份", command=do_backup).pack(side="left", padx=4)
    ttk.Button(row, text="检查备份", command=verify_current_backup).pack(side="left", padx=4)
    ttk.Button(row, text="从备份恢复", command=restore_backup).pack(side="left", padx=4)

    # 7. 设置与数据
    tab_settings = make_tab("设置与数据")

    ttk.Label(tab_settings, text="语言 / Language").pack(anchor="w")
    language_var = tk.StringVar(value="English" if lang == "en" else "中文")
    row = ttk.Frame(tab_settings)
    row.pack(fill="x", pady=6)
    ttk.Combobox(row, textvariable=language_var, values=["中文", "English"], state="readonly", width=16).pack(side="left", padx=4)
    ttk.Button(row, text="保存语言（重启生效）", command=lambda: (data["config"].__setitem__("language", "en" if language_var.get() == "English" else "zh"), save_data(data), status_var.set(tr("语言已保存，重启后生效")))).pack(side="left", padx=4)
    ttk.Label(tab_settings, text="界面字体大小（保存后重启 DayDesk 生效）").pack(anchor="w")
    font_size_var = tk.IntVar(value=font_size)
    row = ttk.Frame(tab_settings)
    row.pack(fill="x", pady=6)
    ttk.Spinbox(row, from_=9, to=16, width=6, textvariable=font_size_var).pack(side="left", padx=4)
    ttk.Button(row, text="保存字体大小", command=lambda: (data["config"].__setitem__("font_size", int(font_size_var.get())), save_data(data), status_var.set("字体大小已保存，重启后生效"))).pack(side="left", padx=4)

    clipboard_persist_var = tk.BooleanVar(value=bool(data["config"].get("clipboard_history_enabled")))

    def save_clipboard_setting():
        data["config"]["clipboard_history_enabled"] = bool(clipboard_persist_var.get())
        if clipboard_persist_var.get():
            data["clipboard_history"] = clipboard_history
        else:
            data["clipboard_history"] = []
        save_data(data)
        status_var.set("剪贴板长期保存已开启" if clipboard_persist_var.get() else "剪贴板长期保存已关闭，已保存记录已清除")

    ttk.Checkbutton(tab_settings, text="长期保存剪贴板记录（默认关闭，更保护隐私）", variable=clipboard_persist_var, command=save_clipboard_setting).pack(anchor="w", pady=8)

    def export_data():
        path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("JSON 文件", "*.json")], initialfile="daydesk-data-backup.json")
        if path:
            Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            status_var.set(f"数据已导出：{path}")

    def import_data():
        path = filedialog.askopenfilename(filetypes=[("JSON 文件", "*.json")])
        if not path:
            return
        if not messagebox.askyesno("导入数据", "导入会替换当前待办、提醒、笔记和快捷方式。确定吗？建议先导出一份当前数据。"):
            return
        try:
            imported = json.loads(Path(path).read_text(encoding="utf-8"))
            if not isinstance(imported, dict) or "tasks" not in imported:
                raise ValueError("这不是 DayDesk 数据文件")
            data.clear()
            data.update(imported)
            save_data(data)
            messagebox.showinfo("导入完成", "数据已导入，请重启 DayDesk 让全部页面刷新。")
        except Exception as e:
            messagebox.showerror("导入失败", str(e))

    row = ttk.Frame(tab_settings)
    row.pack(fill="x", pady=8)
    ttk.Button(row, text="导出全部数据", command=export_data).pack(side="left", padx=4)
    ttk.Button(row, text="导入数据", command=import_data).pack(side="left", padx=4)
    ttk.Button(row, text="打开数据文件夹", command=lambda: status_var.set(open_target(str(APP_DIR)))).pack(side="left", padx=4)

    settings_box = text_box(tab_settings, 10)
    set_text(
        settings_box,
        f"DayDesk 今日桌面 v{VERSION}\n\n"
        "快捷键：\n"
        "- Ctrl+K：快速找功能\n"
        "- Ctrl+1 到 Ctrl+7：切换页签\n\n"
        "隐私：\n"
        "- 不用账号，不上传数据；\n"
        "- 待办、提醒、笔记和快捷方式只存在本机 data.json；\n"
        "- 剪贴板长期保存默认关闭；\n"
        "- 不自动删除文件，不擅自修改系统设置。\n\n"
        "数据文件位置：\n"
        f"{DATA_FILE}\n\n"
        "换电脑时：先导出全部数据，再在新电脑导入。",
    )


    def on_close():
        data["config"]["window_geometry"] = root.geometry()
        save_data(data)
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)

    def quick_search(_event=None):
        actions = [
            ("今日概览", lambda: notebook.select(0)),
            ("文件整理：扫描下载文件夹", lambda: (notebook.select(1), do_scan())),
            ("文件整理：找重复文件", lambda: notebook.select(1)),
            ("文件整理：批量重命名", lambda: notebook.select(1)),
            ("待办专注：添加待办", lambda: notebook.select(2)),
            ("待办专注：开始专注计时", lambda: notebook.select(2)),
            ("剪贴板与文本：读取剪贴板", lambda: (notebook.select(3), read_clipboard())),
            ("剪贴板与文本：生成强密码", lambda: notebook.select(3)),
            ("电脑维护：看哪里占空间", lambda: (notebook.select(4), show_cleanup())),
            ("电脑维护：开机启动项", lambda: notebook.select(4)),
            ("电脑维护：定时关机", lambda: notebook.select(4)),
            ("快捷启动与备份：备份文件", lambda: notebook.select(5)),
            ("设置与数据", lambda: notebook.select(6)),
            ("生成每日简报", lambda: webbrowser.open(generate_report(data).as_uri())),
            ("打开下载文件夹", lambda: status_var.set(open_target(data["config"]["downloads"]))),
        ]
        win = tk.Toplevel(root)
        win.title("快速找功能")
        win.geometry("520x420")
        win.transient(root)
        query_var = tk.StringVar()
        entry = ttk.Entry(win, textvariable=query_var)
        entry.pack(fill="x", padx=10, pady=10)
        listbox = tk.Listbox(win, font=("Microsoft YaHei", font_size + 1), activestyle="none", relief="solid", borderwidth=1, highlightthickness=0, selectbackground="#DCE9FD", selectforeground="#1D2939")
        listbox.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        visible = []

        def refresh_list(*_args):
            query = query_var.get().strip().lower()
            visible.clear()
            listbox.delete(0, "end")
            for label, action in actions:
                if query in label.lower():
                    visible.append((label, action))
                    listbox.insert("end", label)
            if visible:
                listbox.selection_set(0)

        def run_selected(_event=None):
            selection = listbox.curselection()
            if selection and selection[0] < len(visible):
                action = visible[selection[0]][1]
                win.destroy()
                action()

        query_var.trace_add("write", refresh_list)
        listbox.bind("<Double-Button-1>", run_selected)
        entry.bind("<Return>", run_selected)
        win.bind("<Escape>", lambda _e: win.destroy())
        refresh_list()
        entry.focus_set()

    root.bind_all("<Control-k>", quick_search)
    for number in range(1, 8):
        root.bind_all(f"<Control-Key-{number}>", lambda _e, n=number: notebook.select(n - 1))


    refresh_today()
    refresh_tasks()
    refresh_reminders()
    refresh_shortcuts()
    root.after(30000, check_reminders)
    root.mainloop()
    return 0

def main() -> int:
    parser = argparse.ArgumentParser(description="DayDesk 今日桌面：普通 Windows 用户的每日电脑助手")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("gui", help="打开图形界面")
    sub.add_parser("snapshot", help="电脑体检")
    sub.add_parser("report", help="生成每日简报 HTML")
    sub.add_parser("undo", help="撤销上次文件整理")

    p_scan = sub.add_parser("scan", help="扫描文件夹")
    p_scan.add_argument("folder", nargs="?", default=str(Path.home() / "Downloads"))
    p_scan.add_argument("--recursive", action="store_true")

    p_dup = sub.add_parser("duplicates", help="查找重复文件")
    p_dup.add_argument("folder", nargs="?", default=str(Path.home() / "Downloads"))
    p_dup.add_argument("--recursive", action="store_true")

    p_org = sub.add_parser("organize", help="整理文件夹（默认只预览）")
    p_org.add_argument("folder", nargs="?", default=str(Path.home() / "Downloads"))
    p_org.add_argument("--apply", action="store_true", help="真的移动文件")


    p_rename = sub.add_parser("rename", help="批量重命名预览")
    p_rename.add_argument("folder")
    p_rename.add_argument("--prefix", default="文件")
    p_rename.add_argument("--date", action="store_true")

    p_backup = sub.add_parser("backup", help="备份预览")
    p_backup.add_argument("source")
    p_backup.add_argument("dest")

    args = parser.parse_args()
    data = load_data()

    if args.command in {None, "gui"}:
        return run_gui()
    if args.command == "snapshot":
        print(snapshot_text())
    elif args.command == "report":
        path = generate_report(data)
        print(f"简报已生成：{path}")
    elif args.command == "scan":
        print(scan_text(scan_folder(args.folder, recursive=args.recursive)))
    elif args.command == "duplicates":
        groups = find_duplicates(args.folder, recursive=args.recursive)
        print(f"找到 {len(groups)} 组重复文件")
        for group in groups:
            print(f"\n每份 {format_size(group['size'])}，多占 {format_size(group['wasted'])}：")
            for path in group["files"]:
                print(" ", path)
    elif args.command == "organize":
        plan = organize_plan(args.folder)
        print(f"计划移动 {len(plan)} 个文件")
        for item in plan:
            print(f"{Path(item['src']).name} -> {item['category']}")
        if args.apply:
            moves = apply_organize(plan)
            print(f"已移动 {len(moves)} 个文件，可用 undo 撤销")
        else:
            print("这是预览，没动文件。确认后加 --apply")
    elif args.command == "undo":
        print(f"已撤销 {undo_last_organize()} 个文件")
    elif args.command == "rename":
        plan = batch_rename_plan(args.folder, args.prefix, args.date)
        print(f"计划重命名 {len(plan)} 个文件（只预览）")
        for item in plan:
            print(f"{Path(item['src']).name} -> {Path(item['dest']).name}")
    elif args.command == "backup":
        plan = backup_plan(args.source, args.dest)
        print(f"需要复制 {len(plan)} 个文件，共 {format_size(sum(p['size'] for p in plan))}（只预览）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
