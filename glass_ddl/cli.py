"""Command-line interface for GlassDDL."""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path
from typing import Optional

from . import win_desktop
from .models import (
    REPEAT_LABELS,
    VALID_REPEATS,
    VALID_TAGS,
    countdown_info,
    smart_parse_quick_input,
)
from .storage import ConfigStore, TaskStore
from .timetable import (
    TimetableStore,
    WEEKDAY_NAMES_ZH,
    export_sample_csv,
    export_sample_ics,
    import_timetable_file,
)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="glass-ddl",
        description="GlassDDL - Apple-style floating desktop schedule, timetable & DDL widget + CLI",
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
    add_p.add_argument(
        "-r",
        "--repeat",
        choices=VALID_REPEATS,
        default="none",
        help="周期性重复（none/daily/weekdays/weekly/monthly）",
    )
    add_p.add_argument(
        "--remind",
        type=int,
        default=None,
        help="提前提醒分钟数（-1 表示关闭该任务提醒）",
    )

    list_p = sub.add_parser("list", help="列出当前日程与 DDL")
    group = list_p.add_mutually_exclusive_group()
    group.add_argument("--all", action="store_true", help="显示全部（含已完成）")
    group.add_argument("--done", action="store_true", help="仅显示已完成")

    done_p = sub.add_parser("done", help="标记任务为已完成（周期性任务会自动生成下一期）")
    done_p.add_argument("id", help="任务 ID 或前缀")

    undone_p = sub.add_parser("undone", help="将已完成任务重新标为待办")
    undone_p.add_argument("id", help="任务 ID 或前缀")

    rm_p = sub.add_parser("rm", help="删除指定任务")
    rm_p.add_argument("id", help="任务 ID 或前缀")

    sub.add_parser("clear-done", help="清理所有已完成任务")

    quick_p = sub.add_parser("quick", help="自然语言速记一条日程（如 '明天 18:00 交报告 #red 每周'）")
    quick_p.add_argument("text", help="自然语言描述")

    star_p = sub.add_parser("star", help="标星或取消标星任务")
    star_p.add_argument("id", help="任务 ID 或前缀")

    sn_p = sub.add_parser("snooze", help="延后任务截止时间")
    sn_p.add_argument("id", help="任务 ID 或前缀")
    sn_p.add_argument("minutes", type=int, help="延后分钟数（如 30 / 120）")

    tt_p = sub.add_parser("timetable", help="管理课程表")
    tt_sub = tt_p.add_subparsers(dest="tt_command", required=True)

    tt_imp = tt_sub.add_parser("import", help="导入 .ics / .csv / .json 课表")
    tt_imp.add_argument("file", help="课表文件路径")
    tt_imp.add_argument("--replace", action="store_true", help="覆盖现有课表（默认合并追加）")

    tt_sub.add_parser("today", help="查看今日课程安排")

    tt_tpl = tt_sub.add_parser("sample", help="导出课表示例模板（.csv 或 .ics）")
    tt_tpl.add_argument("out_path", help="输出文件路径")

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
    print("-" * 72)
    for task in tasks:
        status_icon = "[x]" if task.completed else "[ ]"
        cd_label, _ = countdown_info(task)
        due_text = task.due or "-"
        rep_suffix = f" [↻{REPEAT_LABELS[task.repeat]}]" if task.repeat != "none" else ""
        note_suffix = f" ({task.note})" if task.note else ""
        print(
            f"{task.id:<10} {status_icon:<4} {cd_label:<14} {due_text:<17} "
            f"{task.title}{rep_suffix}{note_suffix}"
        )


def main(argv: Optional[list[str]] = None) -> int:
    """CLI entrypoint."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command in (None, "ui"):
        from .ui.main_window import run_app

        return run_app()

    store = TaskStore()
    cfg_store = ConfigStore(store.base_dir)
    tt_store = TimetableStore(store.base_dir)

    try:
        if args.command == "add":
            task = store.add_task(
                title=args.title,
                due=args.due,
                tag=args.tag,
                note=args.note,
                repeat=args.repeat,
                remind_before_min=args.remind,
            )
            cd_label, _ = countdown_info(task)
            rep = f" [↻{REPEAT_LABELS[task.repeat]}]" if task.repeat != "none" else ""
            print(f"已添加 [{task.id}] {task.title} ({cd_label}){rep}")
            return 0

        if args.command == "list":
            status = "all" if args.all else ("done" if args.done else "pending")
            _print_tasks(store.list_tasks(status))
            return 0

        if args.command == "done":
            task, nxt = store.complete_with_repeat(args.id)
            print(f"已完成 [{task.id}] {task.title}")
            if nxt is not None:
                print(f"已自动生成下一期 [{nxt.id}] {nxt.title} ({nxt.due or '待定'})")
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

        if args.command == "quick":
            parsed = smart_parse_quick_input(args.text)
            task = store.add_task(
                title=parsed["title"],
                due=parsed["due"],
                tag=parsed["tag"],
                repeat=parsed["repeat"],
            )
            cd_label, _ = countdown_info(task)
            print(f"⚡ 已速记 [{task.id}] {task.title} ({cd_label})")
            return 0

        if args.command == "star":
            task = store.toggle_star(args.id)
            state = "已标星 ★" if task.starred else "已取消标星"
            print(f"{state} [{task.id}] {task.title}")
            return 0

        if args.command == "snooze":
            task = store.snooze_task(args.id, args.minutes)
            print(f"已延后 [{task.id}] {task.title} -> {task.due}")
            return 0

        if args.command == "timetable":
            cfg = cfg_store.load()
            if args.tt_command == "import":
                courses = import_timetable_file(
                    Path(args.file),
                    semester_start=cfg.get("semester_start"),
                )
                if args.replace:
                    count = tt_store.replace_all(courses)
                    print(f"已覆盖导入 {count} 条课程。")
                else:
                    added = tt_store.merge_courses(courses)
                    print(f"已解析 {len(courses)} 条，新增合并 {added} 条课程。")
                return 0

            if args.tt_command == "today":
                today = date.today()
                courses = tt_store.courses_for_day(today, cfg.get("semester_start"))
                wd = WEEKDAY_NAMES_ZH[today.isoweekday()]
                print(f"今日课表（{today.isoformat()} {wd}）：")
                if not courses:
                    print("暂无课程安排。")
                    return 0
                for c in courses:
                    loc = f" @ {c.location}" if c.location else ""
                    teacher = f" ({c.teacher})" if c.teacher else ""
                    print(f"  {c.start_time}-{c.end_time}  {c.name}{loc}{teacher}")
                return 0

            if args.tt_command == "sample":
                out_p = Path(args.out_path)
                if out_p.suffix.lower() == ".ics":
                    export_sample_ics(out_p)
                else:
                    export_sample_csv(out_p)
                print(f"已生成课表模板: {out_p}")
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

    except (ValueError, KeyError, OSError) as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1

    return 0
