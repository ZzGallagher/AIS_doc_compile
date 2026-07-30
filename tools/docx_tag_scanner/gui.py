"""Double-clickable Windows GUI for recursive DOCX Tag scanning."""

from __future__ import annotations

import re
from pathlib import Path
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from tools.docx_tag_scanner.scanner import MultiScanResult, scan_directory_tags


TAG_SEPARATOR = re.compile(r"[,，;；、\r\n]+")


def executable_directory() -> Path:
    """Return the directory that should be scanned by the packaged app."""

    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def parse_tags(raw_text: str) -> list[str]:
    """Parse one or more Tags, preserving order and removing duplicates."""

    tags: list[str] = []
    seen: set[str] = set()
    for item in TAG_SEPARATOR.split(raw_text):
        tag = item.strip()
        if tag and tag not in seen:
            seen.add(tag)
            tags.append(tag)
    return tags


class TagScannerApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.scan_root = executable_directory()
        self._scan_thread: threading.Thread | None = None

        root.title("DOCX Tag 扫描工具")
        root.geometry("980x640")
        root.minsize(760, 480)

        main = ttk.Frame(root, padding=12)
        main.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main, text="输入 Tag（多个 Tag 用逗号、分号或换行分隔）：").pack(anchor=tk.W)
        self.tag_text = tk.Text(main, height=3, undo=True, wrap=tk.WORD)
        self.tag_text.pack(fill=tk.X, pady=(5, 8))
        self.tag_text.bind("<Control-Return>", self._on_scan_shortcut)

        info = ttk.Frame(main)
        info.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(info, text=f"扫描目录：{self.scan_root}").pack(side=tk.LEFT)
        self.show_zero = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            info,
            text="显示未命中的文件",
            variable=self.show_zero,
            command=self._refresh_tree,
        ).pack(side=tk.RIGHT)

        actions = ttk.Frame(main)
        actions.pack(fill=tk.X, pady=(0, 8))
        self.scan_button = ttk.Button(actions, text="开始扫描", command=self.start_scan)
        self.scan_button.pack(side=tk.LEFT)
        ttk.Button(actions, text="清空结果", command=self.clear_results).pack(
            side=tk.LEFT, padx=(8, 0)
        )
        ttk.Label(actions, text="快捷键：Ctrl+Enter").pack(side=tk.RIGHT)

        columns = ("tag", "file", "count", "status")
        self.tree = ttk.Treeview(main, columns=columns, show="headings")
        self.tree.heading("tag", text="Tag")
        self.tree.heading("file", text="DOCX 文件（相对路径）")
        self.tree.heading("count", text="次数")
        self.tree.heading("status", text="状态")
        self.tree.column("tag", width=190, anchor=tk.W)
        self.tree.column("file", width=510, anchor=tk.W)
        self.tree.column("count", width=70, anchor=tk.CENTER)
        self.tree.column("status", width=90, anchor=tk.CENTER)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        scrollbar = ttk.Scrollbar(main, orient=tk.VERTICAL, command=self.tree.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.configure(yscrollcommand=scrollbar.set)

        self.status = tk.StringVar(value="请输入 Tag 后开始扫描。")
        ttk.Label(main, textvariable=self.status).pack(anchor=tk.W, pady=(8, 0))

        self._results: list[MultiScanResult] = []
        self._tags: list[str] = []

    def _on_scan_shortcut(self, _event: tk.Event) -> str:
        self.start_scan()
        return "break"

    def clear_results(self) -> None:
        self._results = []
        self._tags = []
        for item in self.tree.get_children():
            self.tree.delete(item)
        self.status.set("结果已清空。")

    def start_scan(self) -> None:
        if self._scan_thread and self._scan_thread.is_alive():
            return

        tags = parse_tags(self.tag_text.get("1.0", tk.END))
        if not tags:
            messagebox.showwarning("提示", "请输入至少一个 Tag。")
            self.tag_text.focus_set()
            return

        self._tags = tags
        self._results = []
        self._refresh_tree()
        self.scan_button.configure(state=tk.DISABLED)
        self.status.set(f"正在扫描 {len(tags)} 个 Tag，请稍候……")
        self._scan_thread = threading.Thread(
            target=self._scan_worker,
            args=(set(tags),),
            daemon=True,
        )
        self._scan_thread.start()

    def _scan_worker(self, tags: set[str]) -> None:
        try:
            results = scan_directory_tags(self.scan_root, tags)
        except Exception as exc:  # Keep the GUI alive and report unexpected input errors.
            self.root.after(0, self._scan_failed, str(exc))
            return
        self.root.after(0, self._scan_finished, results)

    def _scan_failed(self, error: str) -> None:
        self.scan_button.configure(state=tk.NORMAL)
        self.status.set("扫描失败。")
        messagebox.showerror("扫描失败", error)

    def _scan_finished(self, results: list[MultiScanResult]) -> None:
        self._scan_thread = None
        self._results = results
        self.scan_button.configure(state=tk.NORMAL)
        self._refresh_tree()

        errors = sum(1 for result in results if result.error)
        total = sum(
            (count or 0)
            for result in results
            if result.counts
            for count in result.counts.values()
        )
        matched = sum(
            1
            for result in results
            if result.counts and any(result.counts.get(tag, 0) for tag in self._tags)
        )
        message = (
            f"扫描完成：{len(results)} 个 DOCX，{matched} 个文件命中，"
            f"Tag 总次数 {total} 次"
        )
        if errors:
            message += f"，{errors} 个文件读取失败"
        self.status.set(message)

    def _refresh_tree(self) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)

        for result in self._results:
            relative = result.path.relative_to(self.scan_root).as_posix()
            if result.error:
                self.tree.insert("", tk.END, values=("（全部 Tag）", relative, "—", "读取失败"))
                continue
            if not result.counts:
                continue
            for tag in self._tags:
                count = result.counts.get(tag, 0)
                if count or self.show_zero.get():
                    self.tree.insert(
                        "",
                        tk.END,
                        values=(tag, relative, count, "已命中" if count else "未命中"),
                    )


def main() -> None:
    root = tk.Tk()
    try:
        ttk.Style(root).theme_use("vista")
    except tk.TclError:
        pass
    TagScannerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
