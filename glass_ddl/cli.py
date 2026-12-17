"""Command-line interface for GlassDDL."""

from __future__ import annotations

import argparse
import sys
from typing import Optional

from . import win_desktop
from .models import VALID_TAGS, countdown_info
from .storage import TaskStore


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="glass-ddl",
        description="GlassDDL - Apple-style floating desktop schedule & DDL widget + CLI",
    )
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("ui", help="启动桌面悬浮小组件（默认行为）")

    add_p = sub.add_parser("add", help="添加一条日程或 DDL")
    add_p.add_argument("title", help="日程/任务标题")
    add_p.add_argument(
        "-d",
        "--due",
        default=None,
        help="截止时间（如 '2026-12-20 18:00', '12-20', '+2h', '+3d', '今天 20:00', '明天'）",
    )
    add_p.add_argument(
        "-t",
        "--tag",
        choices=VALID_TAGS,
        default="blue",
        help="标签颜色（默认 blue）",
    )
    add_p.add_argument("-n", "--note", default="", help="可选备注")

    list_p = sub.add_parser("list", help="列出当前日程与 DDL")
    group = list_p.add_mutually_exclusive_group()
    group.add_argument("--all", action="store_true", help="显示全部（含已完成）")
    group.add_argument("--done", action="store_true", help="仅显示已完成")

    done_p = sub.add_parser("done", help="标记任务为已完成")
    done_p.add_argument("id", help="任务 ID 或前缀")

    undone_p = sub.add_parser("undone", help="将已完成任务重新标为待办")
    undone_p.add_argument("id", help="任务 ID 或前缀")

    rm_p = sub.add_parser("rm", help="删除指定任务")
    rm_p.add_argument("id", help="任务 ID 或前缀")

    sub.add_parser("clear-done", help="清理所有已完成任务")

    auto_p = sub.add_parser("autostart", help="管理 Windows 开机自动启动")
    auto_p.add_argument(
        "action",
        choices=("on", "off", "status"),
        help="on 开启自启，off 关闭自启，status 查看状态",
    )
    return parser


def _print_tasks(tasks: list) -> None:
    if not tasks:
        print("暂无符合条件的日程或 DDL。")
        return
    print(f"{'ID':<10} {'状态':<4} {'倒计时':<14} {'截止时间':<17} {'标题'}")
    print("-" * 68)
    for task in tasks:
        status_icon = "[x]" if task.completed else "[ ]"
        cd_label, _ = countdown_info(task)
        due_text = task.due or "-"
        note_suffix = f" ({task.note})" if task.note else ""
        print(f"{task.id:<10} {status_icon:<4} {cd_label:<14} {due_text:<17} {task.title}{note_suffix}")


def main(argv: Optional[list[str]] = None) -> int:
    """CLI entrypoint."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command in (None, "ui"):
        from .ui.main_window import run_app

        return run_app()

    store = TaskStore()

    try:
        if args.command == "add":
            task = store.add_task(
                title=args.title,
                due=args.due,
                tag=args.tag,
                note=args.note,
            )
            cd_label, _ = countdown_info(task)
            print(f"已添加 [{task.id}] {task.title} ({cd_label})")
            return 0

        if args.command == "list":
            status = "all" if args.all else ("done" if args.done else "pending")
            _print_tasks(store.list_tasks(status))
            return 0

        if args.command == "done":
            task = store.set_completed(args.id, True)
            print(f"已完成 [{task.id}] {task.title}")
            return 0

        if args.command == "undone":
            task = store.set_completed(args.id, False)
            print(f"已恢复待办 [{task.id}] {task.title}")
            return 0

        if args.command == "rm":
            task = store.delete_task(args.id)
            print(f"已删除 [{task.id}] {task.title}")
            return 0

        if args.command == "clear-done":
            removed = store.clear_completed()
            print(f"已清理 {removed} 条已完成任务。")
            return 0

        if args.command == "autostart":
            if not win_desktop.IS_WINDOWS:
                print("当前非 Windows 系统，不支持注册表开机自启。")
                return 0
            if args.action == "on":
                cmd = win_desktop.set_autostart(True)
                print(f"已开启开机自启: {cmd}")
            elif args.action == "off":
                win_desktop.set_autostart(False)
                print("已关闭开机自启。")
            else:
                cmd = win_desktop.get_autostart_registered_command()
                if cmd:
                    print(f"开机自启状态: 已开启 ({cmd})")
                else:
                    print("开机自启状态: 未开启")
            return 0

    except (ValueError, KeyError) as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1

    return 0
