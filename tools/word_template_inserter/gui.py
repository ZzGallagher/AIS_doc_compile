"""Tkinter desktop front-end for :mod:`word_template_inserter`."""

from __future__ import annotations

import threading
from pathlib import Path
from threading import Event
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from .service import FillRequest, FillResult, PreviewResult, execute_fill, preview_fill


class WordTemplateInserterApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Word 模板内容填充助手")
        self.root.geometry("1120x760")
        self.root.minsize(900, 620)
        self.root.protocol("WM_DELETE_WINDOW", self._close)

        self.mode = tk.StringVar(value="single")
        self.output_enabled = tk.BooleanVar(value=False)
        self.output_dir = tk.StringVar()
        self.status = tk.StringVar(value="请选择填充模式并设置输入文件。")
        self._worker: threading.Thread | None = None
        self._cancel_event: Event | None = None
        self._request: FillRequest | None = None
        self._preview: PreviewResult | None = None
        self._closing = False

        self.single_target = tk.StringVar()
        self.single_material = tk.StringVar()
        self.single_tag = tk.StringVar()
        self.directory_path = tk.StringVar()
        self.directory_material = tk.StringVar()
        self.directory_tag = tk.StringVar()

        self._build_ui()

    def _build_ui(self) -> None:
        main = ttk.Frame(self.root, padding=12)
        main.pack(fill=tk.BOTH, expand=True)

        mode_frame = ttk.LabelFrame(main, text="填充模式", padding=8)
        mode_frame.pack(fill=tk.X)
        for value, label in (
            ("single", "单文件填充"),
            ("batch", "多文件批量填充"),
            ("directory", "目录自动检索"),
        ):
            ttk.Radiobutton(
                mode_frame,
                text=label,
                value=value,
                variable=self.mode,
                command=self._switch_mode,
            ).pack(side=tk.LEFT, padx=(0, 24))

        self.mode_container = ttk.Frame(main)
        self.mode_container.pack(fill=tk.X, pady=(10, 0))
        self.single_frame = self._build_single_frame(self.mode_container)
        self.batch_frame = self._build_batch_frame(self.mode_container)
        self.directory_frame = self._build_directory_frame(self.mode_container)

        output_frame = ttk.LabelFrame(main, text="输出设置", padding=8)
        output_frame.pack(fill=tk.X, pady=(10, 0))
        ttk.Checkbutton(
            output_frame,
            text="输出到指定目录（不修改原文件）",
            variable=self.output_enabled,
            command=self._toggle_output,
        ).pack(side=tk.LEFT)
        ttk.Entry(output_frame, textvariable=self.output_dir, width=72).pack(
            side=tk.LEFT, padx=(10, 6), fill=tk.X, expand=True
        )
        self.output_browse = ttk.Button(
            output_frame, text="选择目录", command=self._choose_output_dir
        )
        self.output_browse.pack(side=tk.LEFT)
        self.overwrite = tk.BooleanVar(value=False)
        self.overwrite_check = ttk.Checkbutton(
            output_frame,
            text="允许覆盖已有输出",
            variable=self.overwrite,
        )
        self.overwrite_check.pack(side=tk.LEFT, padx=(10, 0))

        actions = ttk.Frame(main)
        actions.pack(fill=tk.X, pady=(10, 8))
        self.start_button = ttk.Button(
            actions, text="开始填充", command=self._start_preview
        )
        self.start_button.pack(side=tk.LEFT)
        self.cancel_button = ttk.Button(
            actions, text="取消任务", command=self._cancel, state=tk.DISABLED
        )
        self.cancel_button.pack(side=tk.LEFT, padx=(8, 0))
        ttk.Label(actions, text="执行前会先扫描并显示预览。").pack(
            side=tk.LEFT, padx=(14, 0)
        )

        result_frame = ttk.LabelFrame(main, text="执行结果", padding=6)
        result_frame.pack(fill=tk.BOTH, expand=True, pady=(4, 0))
        columns = ("file", "status", "tag", "count", "message")
        self.results_tree = ttk.Treeview(result_frame, columns=columns, show="headings")
        headings = {
            "file": "文件",
            "status": "状态",
            "tag": "Tag",
            "count": "控件数量",
            "message": "说明",
        }
        widths = {"file": 390, "status": 90, "tag": 180, "count": 80, "message": 300}
        for column in columns:
            self.results_tree.heading(column, text=headings[column])
            self.results_tree.column(column, width=widths[column], anchor=tk.W)
        self.results_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar = ttk.Scrollbar(
            result_frame, orient=tk.VERTICAL, command=self.results_tree.yview
        )
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.results_tree.configure(yscrollcommand=scrollbar.set)
        ttk.Label(main, textvariable=self.status).pack(anchor=tk.W, pady=(8, 0))

        self._switch_mode()
        self._toggle_output()

    def _build_single_frame(self, parent: ttk.Frame) -> ttk.Frame:
        frame = ttk.LabelFrame(parent, text="单文件填充", padding=8)
        self._path_row(frame, "目标 DOCX", self.single_target, self._choose_single_target)
        self._path_row(frame, "材料文件", self.single_material, self._choose_single_material)
        self._text_row(frame, "目标 Tag（可选，默认使用材料文件名）", self.single_tag)
        return frame

    def _build_directory_frame(self, parent: ttk.Frame) -> ttk.Frame:
        frame = ttk.LabelFrame(parent, text="目录自动检索", padding=8)
        self._path_row(frame, "目标目录", self.directory_path, self._choose_directory)
        self._path_row(frame, "材料文件", self.directory_material, self._choose_directory_material)
        self._text_row(frame, "目标 Tag（可选，默认使用材料文件名）", self.directory_tag)
        return frame

    def _build_batch_frame(self, parent: ttk.Frame) -> ttk.Frame:
        frame = ttk.LabelFrame(parent, text="多文件批量填充", padding=8)
        ttk.Label(frame, text="目标 DOCX 列表").grid(row=0, column=0, sticky=tk.W)
        self.batch_targets = tk.Listbox(frame, height=5, selectmode=tk.EXTENDED)
        self.batch_targets.grid(row=1, column=0, sticky="nsew", padx=(0, 8), pady=(4, 0))
        target_buttons = ttk.Frame(frame)
        target_buttons.grid(row=1, column=1, sticky="ns")
        ttk.Button(target_buttons, text="添加", command=self._add_batch_targets).pack(fill=tk.X)
        ttk.Button(target_buttons, text="删除", command=self._remove_batch_targets).pack(fill=tk.X, pady=4)
        ttk.Button(target_buttons, text="清空", command=self._clear_batch_targets).pack(fill=tk.X)

        ttk.Label(frame, text="材料与 Tag 映射").grid(row=0, column=2, sticky=tk.W)
        self.batch_materials = ttk.Treeview(
            frame, columns=("material", "tag"), show="headings", height=5
        )
        self.batch_materials.heading("material", text="材料文件")
        self.batch_materials.heading("tag", text="Tag")
        self.batch_materials.column("material", width=390)
        self.batch_materials.column("tag", width=180)
        self.batch_materials.grid(row=1, column=2, sticky="nsew", padx=(8, 8), pady=(4, 0))
        material_buttons = ttk.Frame(frame)
        material_buttons.grid(row=1, column=3, sticky="ns")
        ttk.Button(material_buttons, text="添加", command=self._add_batch_materials).pack(fill=tk.X)
        ttk.Button(material_buttons, text="设置 Tag", command=self._edit_batch_tag).pack(fill=tk.X, pady=4)
        ttk.Button(material_buttons, text="删除", command=self._remove_batch_materials).pack(fill=tk.X)

        frame.columnconfigure(0, weight=1)
        frame.columnconfigure(2, weight=2)
        frame.rowconfigure(1, weight=1)
        return frame

    @staticmethod
    def _path_row(frame, label: str, variable: tk.StringVar, command) -> None:
        row = frame.grid_size()[1]
        ttk.Label(frame, text=label).grid(row=row, column=0, sticky=tk.W, pady=4)
        ttk.Entry(frame, textvariable=variable, width=78).grid(
            row=row, column=1, sticky="ew", padx=(10, 6), pady=4
        )
        ttk.Button(frame, text="选择", command=command).grid(row=row, column=2, pady=4)
        frame.columnconfigure(1, weight=1)

    @staticmethod
    def _text_row(frame, label: str, variable: tk.StringVar) -> None:
        row = frame.grid_size()[1]
        ttk.Label(frame, text=label).grid(row=row, column=0, sticky=tk.W, pady=4)
        ttk.Entry(frame, textvariable=variable, width=78).grid(
            row=row, column=1, columnspan=2, sticky="ew", padx=(10, 6), pady=4
        )

    def _switch_mode(self) -> None:
        for frame in (self.single_frame, self.batch_frame, self.directory_frame):
            frame.pack_forget()
        frame = {
            "single": self.single_frame,
            "batch": self.batch_frame,
            "directory": self.directory_frame,
        }[self.mode.get()]
        frame.pack(fill=tk.X)

    def _toggle_output(self) -> None:
        state = tk.NORMAL if self.output_enabled.get() else tk.DISABLED
        self.output_browse.configure(state=state)
        self.overwrite_check.configure(state=state)

    def _choose_file(self, variable: tk.StringVar, *, multiple: bool = False) -> None:
        paths = filedialog.askopenfilenames(
            title="选择材料或目标文件",
            filetypes=[("Word/Markdown", "*.docx *.md *.markdown"), ("所有文件", "*.*")],
        ) if multiple else filedialog.askopenfilename(
            title="选择材料或目标文件",
            filetypes=[("Word/Markdown", "*.docx *.md *.markdown"), ("所有文件", "*.*")],
        )
        if multiple:
            return
        if paths:
            variable.set(paths)

    def _choose_single_target(self) -> None:
        path = filedialog.askopenfilename(filetypes=[("Word 文档", "*.docx"), ("所有文件", "*.*")])
        if path:
            self.single_target.set(path)

    def _choose_single_material(self) -> None:
        self._choose_file(self.single_material)

    def _choose_directory(self) -> None:
        path = filedialog.askdirectory(title="选择目标目录")
        if path:
            self.directory_path.set(path)

    def _choose_directory_material(self) -> None:
        self._choose_file(self.directory_material)

    def _choose_output_dir(self) -> None:
        path = filedialog.askdirectory(title="选择输出目录")
        if path:
            self.output_dir.set(path)

    def _add_batch_targets(self) -> None:
        paths = filedialog.askopenfilenames(filetypes=[("Word 文档", "*.docx"), ("所有文件", "*.*")])
        for path in paths:
            if path not in self.batch_targets.get(0, tk.END):
                self.batch_targets.insert(tk.END, path)

    def _remove_batch_targets(self) -> None:
        for index in reversed(self.batch_targets.curselection()):
            self.batch_targets.delete(index)

    def _clear_batch_targets(self) -> None:
        self.batch_targets.delete(0, tk.END)

    def _add_batch_materials(self) -> None:
        paths = filedialog.askopenfilenames(
            filetypes=[("Word/Markdown", "*.docx *.md *.markdown"), ("所有文件", "*.*")]
        )
        existing = {self.batch_materials.set(item, "material") for item in self.batch_materials.get_children()}
        for path in paths:
            if path not in existing:
                self.batch_materials.insert("", tk.END, values=(path, Path(path).stem))

    def _edit_batch_tag(self) -> None:
        selected = self.batch_materials.selection()
        if not selected:
            messagebox.showinfo("提示", "请先选择要设置 Tag 的材料。")
            return
        item = selected[0]
        current = self.batch_materials.set(item, "tag")
        value = simpledialog.askstring("设置 Tag", "请输入目标 Tag：", initialvalue=current)
        if value and value.strip():
            self.batch_materials.set(item, "tag", value.strip())

    def _remove_batch_materials(self) -> None:
        for item in self.batch_materials.selection():
            self.batch_materials.delete(item)

    def _build_request(self) -> FillRequest:
        output_text = self.output_dir.get().strip()
        if self.output_enabled.get() and not output_text:
            raise ValueError("已启用指定输出目录，请填写输出目录")
        output_dir = Path(output_text) if self.output_enabled.get() else None
        mode = self.mode.get()
        if mode == "single":
            target_text = self.single_target.get().strip()
            material_text = self.single_material.get().strip()
            if not target_text:
                raise ValueError("单文件填充至少需要一个目标 Word 文档")
            if not material_text:
                raise ValueError("单文件填充至少需要一个材料文件")
            return FillRequest(
                mode="single",
                target_docs=[Path(target_text)],
                materials=[Path(material_text)],
                target_tags=[self.single_tag.get()],
                output_dir=output_dir,
                overwrite=self.overwrite.get(),
            )
        if mode == "directory":
            target_dir_text = self.directory_path.get().strip()
            material_text = self.directory_material.get().strip()
            if not target_dir_text:
                raise ValueError("目录自动检索至少需要一个目标目录")
            if not material_text:
                raise ValueError("目录自动检索至少需要一个材料文件")
            return FillRequest(
                mode="directory",
                target_dir=Path(target_dir_text),
                materials=[Path(material_text)],
                target_tags=[self.directory_tag.get()],
                output_dir=output_dir,
                overwrite=self.overwrite.get(),
            )
        if self.batch_targets.size() == 0:
            raise ValueError("多文件批量填充至少需要一个目标 Word 文档")
        target_paths = [
            path.strip()
            for path in self.batch_targets.get(0, tk.END)
            if path.strip()
        ]
        if not target_paths:
            raise ValueError("多文件批量填充至少需要一个目标 Word 文档")
        material_items = self.batch_materials.get_children()
        if not material_items:
            raise ValueError("多文件批量填充至少需要一个材料文件及 Tag 映射")
        materials = []
        tags = []
        for item in material_items:
            material_text = self.batch_materials.set(item, "material").strip()
            tag_text = self.batch_materials.set(item, "tag").strip()
            if not material_text or not tag_text:
                raise ValueError("每个材料文件都必须设置材料路径和 Tag")
            materials.append(Path(material_text))
            tags.append(tag_text)
        return FillRequest(
            mode="batch",
            target_docs=[Path(path) for path in target_paths],
            materials=materials,
            target_tags=tags,
            output_dir=output_dir,
            overwrite=self.overwrite.get(),
        )

    def _set_busy(self, busy: bool) -> None:
        self.start_button.configure(state=tk.DISABLED if busy else tk.NORMAL)
        self.cancel_button.configure(state=tk.NORMAL if busy else tk.DISABLED)

    def _start_preview(self) -> None:
        if self._worker and self._worker.is_alive():
            return
        try:
            request = self._build_request()
        except Exception as exc:
            messagebox.showerror("输入错误", str(exc))
            return
        self._request = request
        self._set_busy(True)
        self.status.set("正在扫描并生成预览，请稍候……")
        self._worker = threading.Thread(target=self._preview_worker, daemon=True)
        self._worker.start()

    def _preview_worker(self) -> None:
        try:
            preview = preview_fill(self._request)
        except Exception as exc:
            self.root.after(0, lambda: self._preview_failed(str(exc)))
            return
        self.root.after(0, lambda: self._preview_finished(preview))

    def _preview_failed(self, error: str) -> None:
        self._worker = None
        self._set_busy(False)
        self.status.set("预览失败。")
        messagebox.showerror("预览失败", error)

    def _preview_finished(self, preview: PreviewResult) -> None:
        self._worker = None
        self._set_busy(False)
        self._preview = preview
        if preview.output_conflicts:
            messagebox.showerror("输出冲突", self._format_conflicts(preview))
            self.status.set("预览发现输出冲突，未执行填充。")
            return
        dialog = tk.Toplevel(self.root)
        dialog.title("填充预览")
        dialog.geometry("900x560")
        dialog.transient(self.root)
        text = tk.Text(dialog, wrap=tk.WORD, state=tk.NORMAL)
        text.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        text.insert("1.0", self._format_preview(preview))
        text.configure(state=tk.DISABLED)
        buttons = ttk.Frame(dialog)
        buttons.pack(fill=tk.X, padx=10, pady=(0, 10))
        ttk.Button(buttons, text="返回修改", command=dialog.destroy).pack(side=tk.LEFT)
        ttk.Button(
            buttons,
            text="确认开始填充",
            command=lambda: (dialog.destroy(), self._start_execute()),
        ).pack(side=tk.RIGHT)

    @staticmethod
    def _format_preview(preview: PreviewResult) -> str:
        lines = [
            f"扫描目标文件：{preview.scanned_count} 个",
            f"将修改文件：{len(preview.matched_targets)} 个",
            f"未匹配文件：{len(preview.unmatched_targets)} 个",
            f"预览失败：{len(preview.failures)} 个",
            "",
        ]
        for plan in preview.matched_targets:
            lines.append(f"[将修改] {plan['target']}")
            lines.append(f"  输出：{plan['output']}")
            for item in plan["materials"]:
                lines.append(
                    f"  - {item['tag']}：{Path(item['material']).name}，"
                    f"{item['control_count']} 个控件"
                )
        return "\n".join(lines)

    @staticmethod
    def _format_conflicts(preview: PreviewResult) -> str:
        return "\n".join(
            f"{item['output']}：{item['reason']}"
            for item in preview.output_conflicts
        )

    def _start_execute(self) -> None:
        if self._request is None or self._preview is None:
            return
        self._cancel_event = Event()
        self._set_busy(True)
        self.status.set("正在填充……")
        self._worker = threading.Thread(target=self._execute_worker, daemon=True)
        self._worker.start()

    def _execute_worker(self) -> None:
        def progress(done: int, total: int, current: str) -> None:
            self.root.after(0, lambda: self.status.set(f"正在处理 {done + 1}/{total}：{current}"))

        try:
            result = execute_fill(
                self._request,
                progress=progress,
                cancel_event=self._cancel_event,
                replace_prompt=self._locked_file_prompt,
                preview=self._preview,
            )
        except Exception as exc:
            self.root.after(0, lambda: self._execute_failed(str(exc)))
            return
        self.root.after(0, lambda: self._execute_finished(result))

    def _execute_failed(self, error: str) -> None:
        self._worker = None
        self._set_busy(False)
        self.status.set("填充失败。")
        messagebox.showerror("填充失败", error)

    def _locked_file_prompt(self, target: Path):
        choice: dict[str, str] = {}
        done = Event()

        def ask() -> None:
            answer = messagebox.askyesnocancel(
                "文件被占用",
                f"文件正在被 Word/WPS 占用：\n{target}\n\n"
                "是：关闭文件后重试\n否：跳过此文件\n取消：终止任务",
                parent=self.root,
            )
            choice["value"] = "retry" if answer is True else "skip" if answer is False else "cancel"
            done.set()

        self.root.after(0, ask)
        done.wait()
        return choice["value"]

    def _execute_finished(self, result: FillResult) -> None:
        self._worker = None
        self._set_busy(False)
        self._show_result(result)
        self.status.set(
            f"完成：成功 {len(result.modified_targets)} 个，"
            f"未匹配 {len(result.unmatched_targets)} 个，"
            f"失败 {len(result.failures)} 个"
            + ("，已取消" if result.cancelled else "。")
        )

    def _show_result(self, result: FillResult) -> None:
        for item in self.results_tree.get_children():
            self.results_tree.delete(item)
        for target in result.modified_targets:
            for material in target["materials"]:
                self.results_tree.insert(
                    "", tk.END,
                    values=(target["target"], "已修改", material["tag"], material["control_count"], "填充成功"),
                )
        for target in result.unmatched_targets:
            for material in target["materials"]:
                self.results_tree.insert(
                    "", tk.END,
                    values=(target["target"], "未匹配", material["tag"], 0, "未找到 Tag"),
                )
        for failure in result.failures:
            self.results_tree.insert(
                "", tk.END,
                values=(failure["target"], "失败", "", "—", failure["reason"]),
            )

    def _cancel(self) -> None:
        if self._cancel_event is not None:
            self._cancel_event.set()
            self.status.set("正在取消，当前文件处理完成后停止……")

    def _close(self) -> None:
        if self._worker and self._worker.is_alive():
            if not messagebox.askyesno("确认退出", "任务仍在执行，确定取消并退出吗？"):
                return
            self._closing = True
            self._cancel()
            self.root.after(100, self._wait_close)
            return
        self.root.destroy()

    def _wait_close(self) -> None:
        if self._worker and self._worker.is_alive():
            self.root.after(100, self._wait_close)
        else:
            self.root.destroy()


def main() -> None:
    root = tk.Tk()
    try:
        ttk.Style(root).theme_use("vista")
    except tk.TclError:
        pass
    WordTemplateInserterApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
