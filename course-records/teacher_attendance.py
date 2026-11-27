#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
教师上课考勤、排课与课时费统计程序
- 本地 Python + tkinter，无需联网
- 数据保存在程序同目录 attendance_data.json
- 支持学生库、预排课、上课时间段、课后改状态、整月复制到下月
- 按《教师薪酬与激励制度 V3.1》内置基础课时费、质量奖金、课程级别奖金、教师级别奖金
"""

from __future__ import annotations

import calendar
import json
import os
import tkinter as tk
from datetime import date, datetime
import tkinter.filedialog as filedialog
import tkinter.simpledialog as simpledialog
from tkinter import messagebox, ttk
from typing import Dict, List, Optional, Tuple

APP_TITLE = "课程记录"
DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "课程记录数据.json")
STATUSES = ["待上课", "已上课", "未上课", "请假", "调课", "取消"]
PAID_STATUS = "已上课"
GRADES = ["小一", "小二", "小三", "小四", "小五", "小六", "初一", "初二", "初三", "高一", "高二", "高三"]
COURSE_LEVELS = ["2A", "3A", "4A", "5A", "7A/8A"]
TEACHER_LEVELS = ["实习", "初级", "中级", "高级", "特级"]

COLORS = {
    "bg": "#F4F6FB",
    "card": "#FFFFFF",
    "primary": "#2563EB",
    "primary_dark": "#1D4ED8",
    "primary_light": "#E8F0FE",
    "text": "#1F2937",
    "muted": "#64748B",
    "border": "#E2E8F0",
    "hover": "#EFF6FF",
    "success": "#16A34A",
    "warning": "#D97706",
    "danger": "#DC2626",
    "info": "#2563EB",
    "neutral": "#64748B",
}
STATUS_COLORS = {
    "待上课": "#E8F1FF",
    "已上课": "#E8F5EC",
    "未上课": "#FEECEC",
    "请假": "#FFF6E5",
    "调课": "#F3E8FF",
    "取消": "#F1F5F9",
}
STATUS_TEXT = {
    "待上课": "#1D4ED8",
    "已上课": "#15803D",
    "未上课": "#B91C1C",
    "请假": "#B45309",
    "调课": "#7C3AED",
    "取消": "#475569",
}

# 基础课时奖金 M：行=月度累计课时区间，列=年级
BASE_FEE_BANDS = [
    (0, 30, [10, 10, 10, 10, 10, 10, 14, 16, 20, 20, 25, 30]),
    (30, 60, [35, 35, 35, 35, 35, 35, 40, 45, 50, 50, 55, 65]),
    (60, 90, [40, 40, 40, 40, 40, 40, 45, 50, 60, 60, 65, 75]),
    (90, 120, [45, 45, 45, 45, 45, 45, 50, 55, 75, 75, 80, 90]),
    (120, 150, [50, 50, 50, 50, 50, 50, 60, 70, 80, 80, 90, 100]),
    (150, 180, [55, 55, 55, 55, 55, 55, 65, 75, 85, 85, 95, 105]),
    (180, float("inf"), [60, 60, 60, 60, 60, 60, 70, 80, 90, 90, 100, 110]),
]
QUALITY_BONUS = [(0, 20, 0), (20, 40, 5), (40, 60, 10), (60, 80, 15), (80, float("inf"), 20)]
LEVEL_BONUS = {"2A": 0, "3A": 10, "4A": 15, "5A": 25, "7A/8A": 0}
TEACHER_LEVEL_BONUS = {"实习": 0, "初级": 0, "中级": 0, "高级": 5, "特级": 8}
COUNT_TOTAL_LEVELS = {"2A", "3A", "4A", "5A"}


def default_data() -> dict:
    return {"records": {}, "students": {}, "recent_students": [], "teacher_level": "中级"}


def load_data() -> dict:
    if not os.path.exists(DATA_FILE):
        return default_data()
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return default_data()
        records = data.get("records", {})
        if not isinstance(records, dict):
            records = {}
        students = data.get("students", {})
        if not isinstance(students, dict):
            students = {}
        recent_students = data.get("recent_students", [])
        if not isinstance(recent_students, list):
            recent_students = []
        return {
            "records": {str(k): v for k, v in records.items() if isinstance(v, list)},
            "students": students,
            "recent_students": [str(name) for name in recent_students if name],
            "teacher_level": data.get("teacher_level", "中级"),
        }
    except (json.JSONDecodeError, OSError):
        backup = DATA_FILE + ".broken"
        try:
            os.replace(DATA_FILE, backup)
        except OSError:
            pass
        messagebox.showwarning("数据文件损坏", f"原数据已备份到：{backup}\n本次将从空白数据开始。")
        return default_data()


def save_data(data: dict) -> None:
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def parse_decimal(value: str, field_name: str) -> float:
    text = (value or "").strip().replace("，", ".")
    if text == "":
        return 0.0
    try:
        number = float(text)
        if number < 0:
            raise ValueError("不能为负数")
        return number
    except ValueError as exc:
        raise ValueError(f"{field_name}格式不正确：请输入非负数字") from exc


def quality_bonus(hours: float) -> int:
    for low, high, bonus in QUALITY_BONUS:
        if low < hours <= high:
            return bonus
    return 0


def base_fee_segmented(grade: str, start_hours: float, hours: float) -> Tuple[float, List[str]]:
    """
    分段计算基础课时费。
    档位边界按制度表区间：0～30、30～60、60～90……；
    start_hours 为本次之前的全局累计课时，本次课时先填满当前档，再进入下一档。
    """
    notes: List[str] = []
    grade_index = GRADES.index(grade) if grade in GRADES else GRADES.index("初三")
    remaining = hours
    cursor = start_hours
    total = 0.0
    for low, high, fees in BASE_FEE_BANDS:
        if remaining <= 0:
            break
        if cursor >= high:
            continue
        band_start = max(cursor, low)
        in_band = min(remaining, high - band_start)
        price = fees[grade_index]
        total += in_band * price
        remaining -= in_band
        cursor += in_band
    if remaining > 0:
        notes.append("课时已超出制度表最高档位，超出部分按最高档单价计算")
        total += remaining * BASE_FEE_BANDS[-1][2][grade_index]
    return round(total, 2), notes


def estimate_record_fee(
    record: dict,
    global_total_before: float,
    student_total_before: float,
    teacher_level: str,
) -> Tuple[float, List[str]]:
    notes: List[str] = []
    hours = float(record.get("hours", 0) or 0)
    if hours <= 0:
        return 0.0, ["课时为0，未计费"]

    grade = record.get("grade", "初三")
    level = record.get("course_level", "2A")

    # 7A/8A 本版本不参与自动奖金计算；如公司另有金额，使用手动课酬。
    if level == "7A/8A":
        manual = record.get("manual_fee", None)
        return 0.0 if manual is None else round(float(manual), 2), ["7A/8A 未自动计算奖金"]

    # 基础课时费：先按低年级到高年级排序，再按老师自然月累计课时跨档拆分。
    base_fee, base_notes = base_fee_segmented(grade, global_total_before, hours)
    notes.extend(base_notes)

    # 质量奖金：按同一学生累计课时分段。
    q_bonus = quality_bonus(student_total_before)
    l_bonus = LEVEL_BONUS.get(level, 0)

    # 非高级/特级跨级别授课，按3A结算。
    if level in {"4A", "5A"} and teacher_level not in {"高级", "特级"}:
        notes.append("非高级/特级按制度按3A课程结算")
        l_bonus = LEVEL_BONUS["3A"]

    t_bonus = TEACHER_LEVEL_BONUS.get(teacher_level, 0)
    add_on_fee = hours * (q_bonus + l_bonus + t_bonus)
    return round(base_fee + add_on_fee, 2), notes


class AttendanceApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1180x720")
        self.minsize(920, 560)
        self.configure(bg=COLORS["bg"])

        self.data = load_data()
        today = date.today()
        self.year = today.year
        self.month = today.month
        self.selected_date: Optional[date] = None
        self.selected_record_index: Optional[int] = None
        self.calendar_buttons: Dict[date, tk.Button] = {}
        self.sort_column: str = "student"
        self.sort_reverse: bool = False

        self._build_styles()
        self._build_layout()
        self._render_calendar()
        self._render_stat_cards()

    def _build_styles(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(".", font=("Microsoft YaHei UI", 10), foreground=COLORS["text"], background=COLORS["bg"])
        style.configure("Card.TFrame", background=COLORS["card"])
        style.configure("Header.TLabel", font=("Microsoft YaHei UI", 18, "bold"), foreground=COLORS["text"], background=COLORS["card"])
        style.configure("Sub.TLabel", font=("Microsoft YaHei UI", 10), foreground=COLORS["muted"], background=COLORS["card"])
        style.configure("Month.TLabel", font=("Microsoft YaHei UI", 16, "bold"), foreground=COLORS["text"], background=COLORS["card"])
        style.configure("Card.TLabelframe", background=COLORS["card"], bordercolor=COLORS["border"], relief="solid")
        style.configure("Card.TLabelframe.Label", font=("Microsoft YaHei UI", 11, "bold"), foreground=COLORS["text"], background=COLORS["card"])
        style.configure("TButton", padding=(12, 7), borderwidth=0, bordercolor=COLORS["border"], focuscolor=COLORS["primary"])
        style.configure("Primary.TButton", background=COLORS["primary"], foreground="white", font=("Microsoft YaHei UI", 10, "bold"))
        style.configure("Ghost.TButton", background=COLORS["primary_light"], foreground=COLORS["primary_dark"])
        style.configure("Danger.TButton", background="#FEE2E2", foreground=COLORS["danger"])
        style.map("Primary.TButton", background=[("active", COLORS["primary_dark"])], foreground=[("active", "white")])
        style.map("Ghost.TButton", background=[("active", "#D7E7FF")])
        style.map("Danger.TButton", background=[("active", "#FECACA")])
        style.configure("TEntry", fieldbackground="white", bordercolor=COLORS["border"], padding=6)
        style.configure("TCombobox", fieldbackground="white", bordercolor=COLORS["border"], padding=5)
        style.configure("Treeview", background="white", fieldbackground="white", rowheight=26, bordercolor=COLORS["border"], font=("Microsoft YaHei UI", 10))
        style.configure("Treeview.Heading", font=("Microsoft YaHei UI", 10, "bold"), background="#F8FAFC", foreground=COLORS["text"], padding=8)
        style.map("Treeview", background=[("selected", COLORS["primary_light"])], foreground=[("selected", COLORS["text"])])

    def _build_layout(self) -> None:
        root = ttk.Frame(self, padding=10, style="Card.TFrame")
        root.pack(fill=tk.BOTH, expand=True)

        header = ttk.Frame(root, style="Card.TFrame")
        header.grid(row=0, column=0, sticky=tk.EW, pady=(0, 10))
        ttk.Label(header, text="上课考勤与课时费统计", style="Header.TLabel").pack(side=tk.LEFT)
        teacher_box = ttk.Frame(header, style="Card.TFrame")
        teacher_box.pack(side=tk.RIGHT)
        ttk.Label(teacher_box, text="教师级别：", style="Sub.TLabel").pack(side=tk.LEFT)
        self.teacher_level_var = tk.StringVar(value=self.data.get("teacher_level", "中级"))
        ttk.Combobox(teacher_box, textvariable=self.teacher_level_var, values=TEACHER_LEVELS, width=10, state="readonly").pack(side=tk.LEFT, padx=(6, 0))

        self.stat_cards = ttk.Frame(root, style="Card.TFrame")
        self.stat_cards.grid(row=1, column=0, sticky=tk.EW, pady=(0, 10))
        root.rowconfigure(0, weight=0)
        root.rowconfigure(1, weight=0)
        root.rowconfigure(2, weight=1)

        body = ttk.Frame(root, style="Card.TFrame")
        body.grid(row=2, column=0, sticky=tk.NSEW)
        root.columnconfigure(0, weight=1)
        body.columnconfigure(0, weight=1, minsize=300)
        body.columnconfigure(1, weight=0, minsize=18)
        body.columnconfigure(2, weight=1, minsize=400)
        body.rowconfigure(0, weight=1)
        left = ttk.Frame(body, style="Card.TFrame")
        left.grid(row=0, column=0, sticky=tk.NSEW)
        right = ttk.Frame(body, style="Card.TFrame")
        right.grid(row=0, column=2, sticky=tk.NSEW)

        self.sash = tk.Frame(body, width=10, bg=COLORS["border"], cursor="sb_h_double_arrow")
        self.sash.grid(row=0, column=1, sticky=tk.NS, padx=4)
        self._dragging_sash = False
        self._drag_start_x = 0
        self._drag_start_left_width = 0

        def start_sash_drag(event: tk.Event) -> None:
            self._dragging_sash = True
            self._drag_start_x = event.x_root
            self._drag_start_left_width = left.winfo_width()
            self.sash.configure(bg=COLORS["primary"])
            self.config(cursor="sb_h_double_arrow")

        def stop_sash_drag(_event: tk.Event) -> None:
            self._dragging_sash = False
            self.sash.configure(bg=COLORS["border"])
            self.config(cursor="")

        def on_sash_drag(event: tk.Event) -> None:
            if not self._dragging_sash:
                return
            body_width = body.winfo_width()
            if body_width <= 1:
                return
            delta = event.x_root - self._drag_start_x
            left_width = max(300, min(self._drag_start_left_width + delta, body_width - 400))
            body.columnconfigure(0, minsize=left_width)
            body.columnconfigure(2, minsize=max(360, body_width - left_width - 18))

        def on_sash_leave(_event: tk.Event) -> None:
            if not self._dragging_sash:
                self.sash.configure(bg=COLORS["border"])

        self.sash.bind("<ButtonPress-1>", start_sash_drag)
        self.sash.bind("<ButtonRelease-1>", stop_sash_drag)
        self.sash.bind("<B1-Motion>", on_sash_drag)
        self.sash.bind("<Leave>", on_sash_leave)
        self.bind("<ButtonRelease-1>", stop_sash_drag, add="+")

        left.columnconfigure(0, weight=1)
        left.rowconfigure(0, weight=1)
        cal_card = ttk.Frame(left, style="Card.TFrame", padding=8)
        cal_card.grid(row=0, column=0, sticky=tk.NSEW)
        cal_card.columnconfigure(0, weight=1)
        nav = ttk.Frame(cal_card, style="Card.TFrame")
        nav.grid(row=0, column=0, sticky=tk.EW, pady=(0, 8))
        ttk.Button(nav, text="‹ 上月", style="Ghost.TButton", command=self.prev_month).pack(side=tk.LEFT)
        self.month_label = ttk.Label(nav, text="", style="Month.TLabel")
        self.month_label.pack(side=tk.LEFT, padx=10)
        ttk.Button(nav, text="下月 ›", style="Ghost.TButton", command=self.next_month).pack(side=tk.LEFT)
        ttk.Button(nav, text="回到今天", style="Ghost.TButton", command=self.goto_today).pack(side=tk.RIGHT)

        left_scroll = ttk.Frame(cal_card, style="Card.TFrame")
        left_scroll.grid(row=1, column=0, sticky=tk.NSEW)
        cal_card.rowconfigure(1, weight=1)
        left_scroll.columnconfigure(0, weight=1)
        left_scroll.rowconfigure(0, weight=1)
        left_canvas = tk.Canvas(left_scroll, bg=COLORS["bg"], highlightthickness=0)
        left_y_scroll = ttk.Scrollbar(left_scroll, orient=tk.VERTICAL, command=left_canvas.yview)
        left_canvas.configure(yscrollcommand=left_y_scroll.set)
        left_canvas.grid(row=0, column=0, sticky=tk.NSEW)
        left_y_scroll.grid(row=0, column=1, sticky=tk.NS)
        self.calendar_frame = ttk.Frame(left_canvas, style="Card.TFrame")
        calendar_frame_id = left_canvas.create_window((0, 0), window=self.calendar_frame, anchor=tk.NW)

        def on_calendar_resize(_event: tk.Event) -> None:
            left_canvas.configure(scrollregion=left_canvas.bbox("all"))

        def on_calendar_canvas_resize(event: tk.Event) -> None:
            left_canvas.itemconfigure(calendar_frame_id, width=event.width)

        self.calendar_frame.bind("<Configure>", on_calendar_resize)
        left_canvas.bind("<Configure>", on_calendar_canvas_resize)

        right.columnconfigure(0, weight=1)
        right.rowconfigure(0, weight=1)
        editor = ttk.LabelFrame(right, text="日期记录 / 排课", style="Card.TLabelframe", padding=10)
        editor.grid(row=0, column=0, sticky=tk.NSEW)
        editor.columnconfigure(0, weight=1)

        self.date_label = ttk.Label(editor, text="请选择左侧日期", font=("Microsoft YaHei UI", 13, "bold"), foreground=COLORS["primary_dark"])
        self.date_label.grid(row=0, column=0, sticky=tk.W, pady=(0, 8))

        form = ttk.Frame(editor, style="Card.TFrame")
        form.grid(row=1, column=0, sticky=tk.EW, pady=(0, 8))
        form.columnconfigure(1, weight=1, uniform="field")
        form.columnconfigure(3, weight=1, uniform="field")
        form.columnconfigure(0, weight=0)
        form.columnconfigure(2, weight=0)

        ttk.Label(form, text="学生姓名：").grid(row=0, column=0, sticky=tk.W, padx=(0, 6), pady=4)
        self.student_var = tk.StringVar()
        self.student_combo = ttk.Combobox(form, textvariable=self.student_var, values=[], width=18)
        self.student_combo.grid(row=0, column=1, sticky=tk.EW, pady=4)
        self.student_combo.bind("<<ComboboxSelected>>", self.fill_student_defaults)

        ttk.Label(form, text="时间段：").grid(row=0, column=2, sticky=tk.W, padx=(10, 6), pady=4)
        self.time_var = tk.StringVar()
        ttk.Entry(form, textvariable=self.time_var).grid(row=0, column=3, sticky=tk.EW, pady=4)

        ttk.Label(form, text="课时/节次：").grid(row=1, column=0, sticky=tk.W, padx=(0, 6), pady=4)
        self.hours_var = tk.StringVar(value="1")
        ttk.Entry(form, textvariable=self.hours_var, width=10).grid(row=1, column=1, sticky=tk.W, pady=4)

        ttk.Label(form, text="年级：").grid(row=1, column=2, sticky=tk.W, padx=(10, 6), pady=4)
        self.grade_var = tk.StringVar(value="初三")
        ttk.Combobox(form, textvariable=self.grade_var, values=GRADES, state="readonly").grid(row=1, column=3, sticky=tk.EW, pady=4)

        ttk.Label(form, text="课程级别：").grid(row=2, column=0, sticky=tk.W, padx=(0, 6), pady=4)
        self.course_level_var = tk.StringVar(value="2A")
        ttk.Combobox(form, textvariable=self.course_level_var, values=COURSE_LEVELS, state="readonly").grid(row=2, column=1, sticky=tk.EW, pady=4)

        ttk.Label(form, text="上课状态：").grid(row=2, column=2, sticky=tk.W, padx=(10, 6), pady=4)
        self.status_var = tk.StringVar(value="待上课")
        ttk.Combobox(form, textvariable=self.status_var, values=STATUSES, state="readonly").grid(row=2, column=3, sticky=tk.EW, pady=4)

        ttk.Label(form, text="手动课酬：").grid(row=3, column=0, sticky=tk.W, padx=(0, 6), pady=4)
        self.manual_fee_var = tk.StringVar(value="自动")
        ttk.Entry(form, textvariable=self.manual_fee_var, width=14).grid(row=3, column=1, sticky=tk.W, pady=4)

        ttk.Label(form, text="备注：").grid(row=3, column=2, sticky=tk.W, padx=(10, 6), pady=4)
        self.note_var = tk.StringVar()
        ttk.Entry(form, textvariable=self.note_var).grid(row=3, column=3, sticky=tk.EW, pady=4)

        buttons = ttk.Frame(editor, style="Card.TFrame")
        buttons.grid(row=2, column=0, sticky=tk.EW, pady=(0, 8))
        primary_row = ttk.Frame(buttons, style="Card.TFrame")
        primary_row.pack(fill=tk.X, pady=(0, 6))
        ttk.Button(primary_row, text="新增排课", style="Primary.TButton", command=self.add_record).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(primary_row, text="保存修改", style="Ghost.TButton", command=self.update_record).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(primary_row, text="标记已上课", style="Ghost.TButton", command=lambda: self.mark_selected(PAID_STATUS)).pack(side=tk.LEFT, padx=(0, 6))

        secondary_row = ttk.Frame(buttons, style="Card.TFrame")
        secondary_row.pack(fill=tk.X)
        ttk.Button(secondary_row, text="学生管理", style="Ghost.TButton", command=self.open_student_manager).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(secondary_row, text="导出 Excel", style="Ghost.TButton", command=self.export_excel).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(secondary_row, text="复制到下月", style="Ghost.TButton", command=self.copy_to_next_month).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(secondary_row, text="删除选中", style="Danger.TButton", command=self.delete_record).pack(side=tk.LEFT, padx=(0, 6))

        table_wrap = ttk.Frame(editor, style="Card.TFrame")
        table_wrap.grid(row=3, column=0, sticky=tk.NSEW, pady=(8, 0))
        editor.rowconfigure(3, weight=1)
        table_scroll_y = ttk.Scrollbar(table_wrap, orient=tk.VERTICAL)
        table_scroll_x = ttk.Scrollbar(table_wrap, orient=tk.HORIZONTAL)
        columns = ("student", "time", "hours", "grade", "course_level", "status", "fee", "note")
        self.record_tree = ttk.Treeview(
            table_wrap, columns=columns, show="headings", height=8,
            yscrollcommand=table_scroll_y.set, xscrollcommand=table_scroll_x.set,
        )

        table_scroll_y.config(command=self.record_tree.yview)
        table_scroll_x.config(command=self.record_tree.xview)
        self.record_tree.grid(row=0, column=0, sticky=tk.NSEW)
        table_scroll_y.grid(row=0, column=1, sticky=tk.NS)
        table_scroll_x.grid(row=1, column=0, sticky=tk.EW)
        table_wrap.columnconfigure(0, weight=1)
        table_wrap.rowconfigure(0, weight=1)
        headers = {
            "student": ("学生姓名", 92),
            "time": ("时间段", 80),
            "hours": ("课时", 52),
            "grade": ("年级", 58),
            "course_level": ("级别", 58),
            "status": ("状态", 78),
            "fee": ("课酬", 72),
            "note": ("备注", 150),
        }
        for key, (text, width) in headers.items():
            self.record_tree.heading(key, text=text, command=lambda col=key: self.sort_records(col))
            anchor = tk.CENTER if key in {"hours", "grade", "course_level", "status"} else tk.E if key == "fee" else tk.W
            self.record_tree.column(key, width=width, anchor=anchor, stretch=(key in {"student", "time", "note"}))
        for status in STATUSES:
            self.record_tree.tag_configure(status, background=STATUS_COLORS[status], foreground=STATUS_TEXT[status])
        self.record_tree.bind("<<TreeviewSelect>>", self.on_record_select)
        self.record_tree.bind("<Button-3>", self.show_record_context_menu)

    def _month_key(self, year: int, month: int) -> str:
        return f"{year:04d}-{month:02d}"

    def _selected_date_key(self) -> str:
        assert self.selected_date is not None
        return self.selected_date.isoformat()

    def _records(self) -> dict:
        return self.data.setdefault("records", {})

    def _students(self) -> dict:
        return self.data.setdefault("students", {})

    def _render_calendar(self) -> None:
        self.month_label.config(text=f"{self.year} 年 {self.month} 月")
        self.calendar_buttons.clear()
        for widget in self.calendar_frame.winfo_children():
            widget.destroy()

        weekday_names = ["一", "二", "三", "四", "五", "六", "日"]
        for col, name in enumerate(weekday_names):
            ttk.Label(self.calendar_frame, text=name, anchor=tk.CENTER, font=("Microsoft YaHei UI", 10, "bold"), foreground=COLORS["muted"]).grid(
                row=0, column=col, sticky=tk.EW, padx=4, pady=(0, 10)
            )

        cal = calendar.Calendar(firstweekday=0)
        weeks = cal.monthdayscalendar(self.year, self.month)
        today = date.today()
        for row, week in enumerate(weeks, start=1):
            for col, day in enumerate(week):
                if day == 0:
                    ttk.Frame(self.calendar_frame, width=120, height=96).grid(row=row, column=col, padx=4, pady=4)
                    continue
                current = date(self.year, self.month, day)
                records = self._records().get(current.isoformat(), [])
                paid_records = [r for r in records if r.get("status") == PAID_STATUS]
                hours = sum(float(r.get("hours", 0) or 0) for r in paid_records)
                fee = sum(float(r.get("fee", 0) or 0) for r in paid_records)
                statuses = [r.get("status", "") for r in records if r.get("status")]
                bg = STATUS_COLORS.get(statuses[0], "#FFFFFF") if statuses else "#FFFFFF"
                fg = STATUS_TEXT.get(statuses[0], COLORS["text"]) if statuses else COLORS["text"]
                if current == today:
                    bg = "#FFF7D6"; fg = "#92400E"
                if self.selected_date == current:
                    bg = COLORS["primary_light"]; fg = COLORS["primary_dark"]

                paid_count = len(paid_records)
                pending_count = len(records) - paid_count
                meta = "无记录"
                if records:
                    meta = f"{len(records)} 条｜{paid_count} 已上"
                    if pending_count:
                        meta += f"｜{pending_count} 待上"
                if paid_records:
                    meta += f"\n{hours:g}课时 ¥{fee:g}"

                btn = tk.Button(
                    self.calendar_frame, text=f"{day:02d}\n{meta}", bg=bg, fg=fg,
                    activebackground=COLORS["hover"], activeforeground=COLORS["text"],
                    relief=tk.FLAT, bd=0, font=("Microsoft YaHei UI", 9), justify=tk.CENTER,
                    cursor="hand2", command=lambda d=current: self.select_date(d),
                )
                btn.grid(row=row, column=col, sticky=tk.NSEW, padx=4, pady=4)
                btn.configure(height=4)
                self.calendar_buttons[current] = btn

        for col in range(7):
            self.calendar_frame.columnconfigure(col, weight=1)

    def select_date(self, current: date) -> None:
        self.selected_date = current
        self.selected_record_index = None
        weekday = "一二三四五六日"[current.weekday()]
        self.date_label.config(text=f"{current.isoformat()}（周{weekday}）")
        self._refresh_student_combo()
        self._render_records()
        self._clear_form()
        for day, btn in self.calendar_buttons.items():
            if day == current:
                btn.configure(bg=COLORS["primary_light"], fg=COLORS["primary_dark"])
            elif day == date.today():
                btn.configure(bg="#FFF7D6", fg="#92400E")
            else:
                records = self._records().get(day.isoformat(), [])
                statuses = [r.get("status", "") for r in records if r.get("status")]
                bg = STATUS_COLORS.get(statuses[0], "#FFFFFF") if statuses else "#FFFFFF"
                fg = STATUS_TEXT.get(statuses[0], COLORS["text"]) if statuses else COLORS["text"]
                btn.configure(bg=bg, fg=fg)

    def _recent_students(self) -> List[str]:
        recent = self.data.get("recent_students", [])
        return [str(name) for name in recent if name]

    def _refresh_student_combo(self) -> None:
        recent = self._recent_students()[:5]
        all_students = list(self._students().keys())
        values = recent + [name for name in all_students if name not in recent]
        self.student_combo["values"] = values

    def remember_student(self, record: dict) -> None:
        student = record.get("student", "").strip()
        if not student:
            return
        students = self._students()
        old_info = students.get(student, {})
        note = old_info.get("note", "")
        students[student] = {
            "grade": record.get("grade", old_info.get("grade", "初三")),
            "course_level": record.get("course_level", old_info.get("course_level", "2A")),
            "default_hours": record.get("hours", old_info.get("default_hours", 1)),
            "note": note,
        }
        recent = self._recent_students()
        recent = [name for name in recent if name != student]
        recent.insert(0, student)
        self.data["recent_students"] = recent[:5]

    def fill_student_defaults(self, _event: Optional[tk.Event] = None) -> None:
        student = self.student_var.get().strip()
        info = self._students().get(student, {})
        if info:
            self.grade_var.set(info.get("grade", self.grade_var.get()))
            self.course_level_var.set(info.get("course_level", self.course_level_var.get()))
            self.hours_var.set(str(info.get("default_hours", 1)))

    def _clear_form(self) -> None:
        self.student_var.set("")
        self.time_var.set("")
        self.hours_var.set("1")
        self.grade_var.set("初三")
        self.course_level_var.set("2A")
        self.status_var.set("待上课")
        self.manual_fee_var.set("自动")
        self.note_var.set("")
        self.selected_record_index = None

    def _render_records(self) -> None:
        for item in self.record_tree.get_children():
            self.record_tree.delete(item)
        if self.selected_date is None:
            return
        records = self._records().get(self._selected_date_key(), [])
        if not records:
            return

        def sort_value(record: dict) -> object:
            column = self.sort_column
            if column == "hours":
                return float(record.get("hours", 0) or 0)
            if column == "fee":
                return float(record.get("fee", 0) or 0)
            return str(record.get(column, ""))

        ordered = sorted(enumerate(records), key=lambda item: sort_value(item[1]), reverse=self.sort_reverse)
        for original_idx, record in ordered:
            status = record.get("status", "")
            badge = f"● {status}" if status in STATUS_TEXT else status
            self.record_tree.insert(
                "", tk.END, iid=str(original_idx), tags=(status,),
                values=(
                    record.get("student", ""), record.get("time", ""), record.get("hours", ""),
                    record.get("grade", ""), record.get("course_level", ""), badge,
                    f"{float(record.get('fee', 0) or 0):g}", record.get("note", ""),
                ),
            )

    def sort_records(self, column: str) -> None:
        if self.sort_column == column:
            self.sort_reverse = not self.sort_reverse
        else:
            self.sort_column = column
            self.sort_reverse = False
        self._render_records()

    def show_record_context_menu(self, event: tk.Event) -> None:
        selection = self.record_tree.identify_row(event.y)
        if selection:
            self.record_tree.selection_set(selection)
            self.selected_record_index = int(selection)
        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="编辑选中记录", command=self.edit_selected_from_tree)
        menu.add_command(label="标记已上课", command=lambda: self.mark_selected(PAID_STATUS))
        menu.add_command(label="复制到其他日期", command=self.copy_record_to_date)
        menu.add_separator()
        menu.add_command(label="删除记录", command=self.delete_record)
        menu.tk_popup(event.x_root, event.y_root)

    def edit_selected_from_tree(self) -> None:
        if self.selected_date is None or self.selected_record_index is None:
            messagebox.showinfo("提示", "请先选择记录。")
            return
        self.on_record_select(tk.Event())

    def on_record_select(self, _event: tk.Event) -> None:
        selection = self.record_tree.selection()
        if not selection or self.selected_date is None:
            return
        idx = int(selection[0])
        records = self._records().get(self._selected_date_key(), [])
        if idx < 0 or idx >= len(records):
            return
        record = records[idx]
        self.selected_record_index = idx
        self.student_var.set(record.get("student", ""))
        self.time_var.set(record.get("time", ""))
        self.hours_var.set(str(record.get("hours", 1)))
        self.grade_var.set(record.get("grade", "初三"))
        self.course_level_var.set(record.get("course_level", "2A"))
        self.status_var.set(record.get("status", "待上课"))
        self.manual_fee_var.set(str(record.get("manual_fee", "自动")))
        self.note_var.set(record.get("note", ""))

    def _validate_form(self) -> dict:
        student = self.student_var.get().strip()
        status = self.status_var.get().strip()
        if not student:
            raise ValueError("请填写或选择学生姓名")
        hours = parse_decimal(self.hours_var.get(), "课时/节次")
        manual_text = self.manual_fee_var.get().strip()
        manual_fee: Optional[float] = None
        if manual_text and manual_text != "自动":
            manual_fee = parse_decimal(manual_text, "手动课酬")
        return {
            "student": student,
            "time": self.time_var.get().strip(),
            "hours": hours,
            "grade": self.grade_var.get(),
            "course_level": self.course_level_var.get(),
            "status": status,
            "manual_fee": manual_fee,
            "note": self.note_var.get().strip(),
        }

    def _month_records(self) -> List[dict]:
        prefix = self._month_key(self.year, self.month)
        result: List[dict] = []
        for day_key, records in self._records().items():
            if day_key.startswith(prefix):
                result.extend(records)
        return result

    def export_excel(self) -> None:
        try:
            from openpyxl import Workbook
            from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
            from openpyxl.utils import get_column_letter
        except ImportError:
            messagebox.showerror("缺少依赖", "导出 Excel 需要先安装 openpyxl：\npython -m pip install openpyxl")
            return

        month_prefix = self._month_key(self.year, self.month)
        month_records: List[Tuple[str, dict]] = []
        for day_key, records in self._records().items():
            if day_key.startswith(month_prefix):
                for record in records:
                    month_records.append((day_key, record))

        paid_records = [(day, record) for day, record in month_records if record.get("status") == PAID_STATUS]
        total_hours = sum(float(record.get("hours", 0) or 0) for _, record in paid_records)
        total_fee = sum(float(record.get("fee", 0) or 0) for _, record in paid_records)

        default_name = f"课程记录_{month_prefix}.xlsx"
        file_path = filedialog.asksaveasfilename(
            title="导出 Excel",
            defaultextension=".xlsx",
            initialfile=default_name,
            filetypes=[("Excel 工作簿", "*.xlsx")],
        )
        if not file_path:
            return

        headers = ["日期", "学生姓名", "时间段", "课时", "年级", "课程级别", "上课状态", "课酬", "备注"]
        widths = [13, 14, 12, 8, 8, 11, 10, 10, 24]
        header_fill = PatternFill("solid", fgColor="2563EB")
        header_font = Font(name="微软雅黑", bold=True, color="FFFFFF")
        body_font = Font(name="微软雅黑")
        thin = Side(style="thin", color="E2E8F0")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)

        wb = Workbook()
        ws_all = wb.active
        ws_all.title = "全部记录"
        ws_paid = wb.create_sheet("已上课")

        def fill_sheet(ws, rows: List[Tuple[str, dict]], show_summary: bool) -> None:
            ws.append(headers)
            for cell in ws[1]:
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = Alignment(horizontal="center", vertical="center")
                cell.border = border
            for day, record in rows:
                ws.append([
                    day,
                    record.get("student", ""),
                    record.get("time", ""),
                    float(record.get("hours", 0) or 0),
                    record.get("grade", ""),
                    record.get("course_level", ""),
                    record.get("status", ""),
                    float(record.get("fee", 0) or 0),
                    record.get("note", ""),
                ])
            for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
                for cell in row:
                    cell.font = body_font
                    cell.border = border
                    cell.alignment = Alignment(vertical="center")
            if show_summary:
                start = ws.max_row + 2
                ws.cell(start, 1, "本月已上课课时").font = Font(name="微软雅黑", bold=True)
                ws.cell(start, 2, total_hours)
                ws.cell(start + 1, 1, "本月应发课酬").font = Font(name="微软雅黑", bold=True)
                ws.cell(start + 1, 2, total_fee)
                ws.cell(start + 2, 1, "已上课记录").font = Font(name="微软雅黑", bold=True)
                ws.cell(start + 2, 2, len(paid_records))
            for index, width in enumerate(widths, start=1):
                ws.column_dimensions[get_column_letter(index)].width = width
            ws.freeze_panes = "A2"

        fill_sheet(ws_all, month_records, True)
        fill_sheet(ws_paid, paid_records, False)

        try:
            wb.save(file_path)
        except OSError as exc:
            messagebox.showerror("导出失败", f"文件保存失败：{exc}")
            return
        messagebox.showinfo("导出完成", f"已导出到：\n{file_path}")

    def _recalculate_month_fees(self) -> None:
        teacher_level = self.teacher_level_var.get()
        prefix = self._month_key(self.year, self.month)
        paid_entries: List[Tuple[str, int, dict]] = []
        for day_key, records in self._records().items():
            if day_key.startswith(prefix):
                for idx, record in enumerate(records):
                    if record.get("status") == PAID_STATUS:
                        paid_entries.append((day_key, idx, record))

        # 基础课时费：先按年级从低到高排序，同年级按日期、表格顺序，再跨档累计拆分。
        def grade_sort_key(entry: Tuple[str, int, dict]) -> Tuple[int, str, int]:
            record = entry[2]
            grade = record.get("grade", "初三")
            grade_index = GRADES.index(grade) if grade in GRADES else GRADES.index("初三")
            return grade_index, entry[0], entry[1]

        ordered = sorted(paid_entries, key=grade_sort_key)
        global_before = 0.0
        student_before: Dict[str, float] = {}

        for day_key, idx, record in ordered:
            key = f"{record.get('student', '')}|{record.get('course_level', '')}"
            hours = float(record.get("hours", 0) or 0)
            manual = record.get("manual_fee", None)
            if manual is not None:
                record["fee"] = float(manual)
            else:
                fee, _ = estimate_record_fee(record, global_before, student_before.get(key, 0), teacher_level)
                record["fee"] = fee
            # 2A/3A/4A/5A 计入制度总课时；7A/8A 不计入基础档位累计。
            if record.get("course_level") in COUNT_TOTAL_LEVELS:
                global_before += hours
            student_before[key] = student_before.get(key, 0) + hours

        # 未上课等记录清零，避免旧金额残留。
        for day_key, records in self._records().items():
            if day_key.startswith(prefix):
                for record in records:
                    if record.get("status") != PAID_STATUS:
                        record["fee"] = 0

    def add_record(self) -> None:
        if self.selected_date is None:
            messagebox.showinfo("提示", "请先在左侧选择日期。")
            return
        try:
            record = self._validate_form()
        except ValueError as exc:
            messagebox.showerror("填写有误", str(exc))
            return
        self.data["teacher_level"] = self.teacher_level_var.get()
        self.remember_student(record)
        self._records().setdefault(self._selected_date_key(), []).append(record)
        self._recalculate_month_fees()
        save_data(self.data)
        self._render_records(); self._render_calendar(); self._render_stat_cards()
        self._clear_form()

    def update_record(self) -> None:
        if self.selected_date is None:
            messagebox.showinfo("提示", "请先在左侧选择日期。")
            return
        if self.selected_record_index is None:
            messagebox.showinfo("提示", "请先在右侧表格中选择要修改的记录。")
            return
        try:
            record = self._validate_form()
        except ValueError as exc:
            messagebox.showerror("填写有误", str(exc))
            return
        records = self._records().get(self._selected_date_key(), [])
        if self.selected_record_index >= len(records):
            messagebox.showerror("记录不存在", "该记录已被删除，请重新选择。")
            return
        records[self.selected_record_index] = record
        self.remember_student(record)
        self.data["teacher_level"] = self.teacher_level_var.get()
        self._recalculate_month_fees()
        save_data(self.data)
        self._render_records(); self._render_calendar(); self._render_stat_cards()
        self._clear_form()

    def mark_selected(self, status: str) -> None:
        if self.selected_date is None or self.selected_record_index is None:
            messagebox.showinfo("提示", "请先选择记录。")
            return
        records = self._records().get(self._selected_date_key(), [])
        if self.selected_record_index >= len(records):
            return
        records[self.selected_record_index]["status"] = status
        self._recalculate_month_fees()
        save_data(self.data)
        self._render_records(); self._render_calendar(); self._render_stat_cards()

    def copy_record_to_date(self) -> None:
        if self.selected_date is None or self.selected_record_index is None:
            messagebox.showinfo("提示", "请先选择要复制的记录。")
            return
        records = self._records().get(self._selected_date_key(), [])
        if self.selected_record_index >= len(records):
            messagebox.showerror("记录不存在", "该记录已被删除，请重新选择。")
            return
        source = records[self.selected_record_index]
        if self.selected_date is None:
            return
        default_target = self.selected_date.isoformat()
        target_text = simpledialog.askstring("复制到其他日期", "请输入目标日期，格式：YYYY-MM-DD", initialvalue=default_target, parent=self)
        if not target_text:
            return
        try:
            target_date = datetime.strptime(target_text.strip(), "%Y-%m-%d").date()
        except ValueError:
            messagebox.showerror("日期格式错误", "请输入正确日期，例如：2026-11-28")
            return

        target_key = target_date.isoformat()
        copied = dict(source)
        copied["status"] = "待上课"
        copied["fee"] = 0
        copied["manual_fee"] = source.get("manual_fee", None)

        target_records = self._records().setdefault(target_key, [])
        duplicate = any(
            str(item.get("student", "")) == str(source.get("student", ""))
            and str(item.get("time", "")) == str(source.get("time", ""))
            and str(item.get("course_level", "")) == str(source.get("course_level", ""))
            for item in target_records
        )
        if duplicate:
            if not messagebox.askyesno("存在重复提示", "目标日期已有相同学生、时间段和级别的课程，是否仍要追加？"):
                return
        target_records.append(copied)
        self._recalculate_month_fees()
        save_data(self.data)
        self._render_records(); self._render_calendar(); self._render_stat_cards()
        messagebox.showinfo("复制完成", f"已复制到 {target_date.isoformat()}，状态为待上课，未复制工资结果。")

    def delete_record(self) -> None:
        if self.selected_date is None or self.selected_record_index is None:
            messagebox.showinfo("提示", "请先选择要删除的记录。")
            return
        if not messagebox.askyesno("确认删除", "确定删除选中记录吗？删除后不可恢复。"):
            return
        records = self._records().get(self._selected_date_key(), [])
        del records[self.selected_record_index]
        if not records:
            self._records().pop(self._selected_date_key(), None)
        self._recalculate_month_fees()
        save_data(self.data)
        self._render_records(); self._render_calendar(); self._render_stat_cards()
        self._clear_form()

    def copy_to_next_month(self) -> None:
        if not messagebox.askyesno("复制到下月", "将把本月全部排课复制到下月；复制后的状态统一为“待上课”，不带本月已上课结果。是否继续？"):
            return
        next_year, next_month = (self.year + 1, 1) if self.month == 12 else (self.year, self.month + 1)
        prefix = self._month_key(self.year, self.month)
        target_prefix = self._month_key(next_year, next_month)
        copied = 0
        for day_key, records in self._records().items():
            if not day_key.startswith(prefix):
                continue
            day = int(day_key[-2:])
            target_day = f"{next_year:04d}-{next_month:02d}-{day:02d}"
            for old in records:
                record = dict(old)
                record["status"] = "待上课"
                record["fee"] = 0
                record["manual_fee"] = None
                self._records().setdefault(target_day, []).append(record)
                copied += 1
        save_data(self.data)
        messagebox.showinfo("复制完成", f"已复制 {copied} 条排课到 {target_prefix}。")

    def open_student_manager(self) -> None:
        win = tk.Toplevel(self)
        win.title("学生库管理")
        win.geometry("720x480")
        win.configure(bg=COLORS["bg"])
        ttk.Label(win, text="学生库：保存常用学生的年级、级别和默认课时", style="Sub.TLabel").pack(anchor=tk.W, padx=16, pady=(16, 8))

        tree = ttk.Treeview(win, columns=("name", "grade", "level", "hours", "note"), show="headings", height=12)
        for col, text, width in [("name", "学生姓名", 160), ("grade", "默认年级", 100), ("level", "默认级别", 100), ("hours", "默认课时", 90), ("note", "备注", 220)]:
            tree.heading(col, text=text); tree.column(col, width=width, anchor=tk.CENTER if col != "note" else tk.W)
        tree.pack(fill=tk.BOTH, expand=True, padx=16)

        def refresh_tree() -> None:
            tree.delete(*tree.get_children())
            for name, info in self._students().items():
                tree.insert("", tk.END, values=(name, info.get("grade", ""), info.get("course_level", ""), info.get("default_hours", ""), info.get("note", "")))

        form = ttk.Frame(win, padding=16)
        form.pack(fill=tk.X)
        name_var = tk.StringVar(); grade_var = tk.StringVar(value="初三"); level_var = tk.StringVar(value="2A"); hours_var = tk.StringVar(value="1"); note_var = tk.StringVar()
        ttk.Label(form, text="姓名").grid(row=0, column=0, padx=4)
        ttk.Entry(form, textvariable=name_var, width=16).grid(row=0, column=1, padx=4)
        ttk.Label(form, text="年级").grid(row=0, column=2, padx=4)
        ttk.Combobox(form, textvariable=grade_var, values=GRADES, width=10, state="readonly").grid(row=0, column=3, padx=4)
        ttk.Label(form, text="级别").grid(row=0, column=4, padx=4)
        ttk.Combobox(form, textvariable=level_var, values=COURSE_LEVELS, width=10, state="readonly").grid(row=0, column=5, padx=4)
        ttk.Label(form, text="课时").grid(row=0, column=6, padx=4)
        ttk.Entry(form, textvariable=hours_var, width=8).grid(row=0, column=7, padx=4)
        ttk.Label(form, text="备注").grid(row=1, column=0, padx=4, pady=8)
        ttk.Entry(form, textvariable=note_var, width=52).grid(row=1, column=1, columnspan=7, sticky=tk.EW, pady=8)

        def save_student() -> None:
            name = name_var.get().strip()
            if not name:
                messagebox.showerror("提示", "请填写学生姓名", parent=win); return
            try:
                hours = parse_decimal(hours_var.get(), "默认课时")
            except ValueError as exc:
                messagebox.showerror("填写有误", str(exc), parent=win); return
            self._students()[name] = {"grade": grade_var.get(), "course_level": level_var.get(), "default_hours": hours, "note": note_var.get().strip()}
            save_data(self.data); refresh_tree(); self._refresh_student_combo()
            name_var.set(""); note_var.set(""); hours_var.set("1")

        def delete_student() -> None:
            sel = tree.selection()
            if not sel:
                messagebox.showinfo("提示", "请先选择学生", parent=win); return
            name = tree.item(sel[0], "values")[0]
            if messagebox.askyesno("确认删除", f"删除学生 {name}？历史排课记录会保留。", parent=win):
                self._students().pop(name, None); save_data(self.data); refresh_tree(); self._refresh_student_combo()

        btns = ttk.Frame(win, padding=(0, 0, 16, 16))
        btns.pack(fill=tk.X)
        ttk.Button(btns, text="保存学生", style="Primary.TButton", command=save_student).pack(side=tk.LEFT)
        ttk.Button(btns, text="删除学生", style="Danger.TButton", command=delete_student).pack(side=tk.LEFT, padx=10)
        refresh_tree()

    def prev_month(self) -> None:
        self.month -= 1
        if self.month < 1:
            self.month = 12; self.year -= 1
        self.selected_date = None
        self._render_calendar(); self._render_stat_cards()

    def next_month(self) -> None:
        self.month += 1
        if self.month > 12:
            self.month = 1; self.year += 1
        self.selected_date = None
        self._render_calendar(); self._render_stat_cards()

    def goto_today(self) -> None:
        today = date.today()
        self.year, self.month = today.year, today.month
        self.selected_date = today
        self._render_calendar(); self.select_date(today); self._render_stat_cards()

    def _render_stat_cards(self) -> None:
        summary = self._month_summary_data()
        pending = sum(count for status, count in summary["status_counts"].items() if status != PAID_STATUS)
        cards = [
            ("本月已上课课时", f"{summary['total_hours']:g}", "课时", COLORS["success"]),
            ("本月应发课酬", f"¥{summary['total_fee']:g}", "已上课", COLORS["primary"]),
            ("已上课记录", f"{len(summary['paid'])}", "条", COLORS["info"]),
            ("待处理记录", f"{pending}", "条", COLORS["warning"]),
        ]
        for widget in self.stat_cards.winfo_children():
            widget.destroy()
        for index, (label, value, sub, color) in enumerate(cards):
            card = ttk.Frame(self.stat_cards, style="Card.TFrame", padding=14)
            card.grid(row=0, column=index, sticky=tk.NSEW, padx=(0 if index == 0 else 12, 0))
            self.stat_cards.columnconfigure(index, weight=1)
            ttk.Label(card, text=label, style="Sub.TLabel").pack(anchor=tk.W)
            ttk.Label(card, text=value, font=("Microsoft YaHei UI", 22, "bold"), foreground=color).pack(anchor=tk.W, pady=(6, 2))
            ttk.Label(card, text=sub, style="Sub.TLabel").pack(anchor=tk.W)

    def _month_summary_data(self) -> dict:
        month_records = self._month_records()
        paid = [r for r in month_records if r.get("status") == PAID_STATUS]
        total_hours = sum(float(r.get("hours", 0) or 0) for r in paid if r.get("course_level") in COUNT_TOTAL_LEVELS)
        total_fee = sum(float(r.get("fee", 0) or 0) for r in paid)
        status_counts: Dict[str, int] = {status: 0 for status in STATUSES}
        for r in month_records:
            status_counts[r.get("status", "未上课")] = status_counts.get(r.get("status", "未上课"), 0) + 1
        by_student: Dict[str, Dict[str, float]] = {}
        for r in paid:
            student = r.get("student", "未填写")
            item = by_student.setdefault(student, {"hours": 0.0, "fee": 0.0})
            item["hours"] += float(r.get("hours", 0) or 0)
            item["fee"] += float(r.get("fee", 0) or 0)
        return {"records": month_records, "paid": paid, "total_hours": total_hours, "total_fee": total_fee, "status_counts": status_counts, "by_student": by_student}

def main() -> None:
    try:
        app = AttendanceApp()
        app.mainloop()
    except Exception as exc:
        import traceback
        traceback.print_exc()
        try:
            from tkinter import messagebox
            messagebox.showerror("程序启动失败", f"程序遇到错误，未能打开窗口：\n{exc}")
        except Exception:
            pass
        input("按回车键退出……")


if __name__ == "__main__":
    main()
#（注：内容由AI生成）
