import os
import sys
import io
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import threading

try:
    import fitz
    _HAS_FITZ = True
except ImportError:
    fitz = None
    _HAS_FITZ = False

from scanner import TextScanner, SEVERITY_COLORS, SEVERITY_LEVELS
from word_bank import WordBankManager
from replace_dict import REPLACEMENTS

APP_TITLE = "笔记守"
APP_VERSION = "1.0"
WINDOW_WIDTH = 1150
WINDOW_HEIGHT = 740

PLATFORMS = ["通用", "小红书", "抖音", "淘宝"]


def _get_tesseract_path():
    if getattr(sys, "frozen", False):
        base = sys._MEIPASS
        candidate = os.path.join(base, "tesseract.exe")
        if os.path.exists(candidate):
            return candidate
    candidates = [
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    return "tesseract"


class NoteGuardApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title(f"{APP_TITLE} v{APP_VERSION} — AI内容合规检查")
        self.root.geometry(f"{WINDOW_WIDTH}x{WINDOW_HEIGHT}")
        self.root.minsize(950, 600)

        self.files = []
        self.output_dir = tk.StringVar(value=os.path.expanduser("~\\Desktop"))
        self.platform = tk.StringVar(value="通用")
        self._cancel_flag = False

        bank_dir = os.path.join(self._app_dir(), "word_banks")
        self.scanner = TextScanner()
        self.scanner.load_banks(bank_dir)
        self.bank_mgr = WordBankManager(bank_dir)

        self.scan_results = []
        self.current_text = ""
        self.current_file = ""
        self.paste_text = ""

        self._build_ui()

    def _app_dir():
        if getattr(sys, "frozen", False):
            return sys._MEIPASS
        return os.path.dirname(__file__)

    # ═══════════════════════════════════════════════════════
    # UI
    # ═══════════════════════════════════════════════════════

    def _build_ui(self):
        self._build_topbar()
        self._build_main_area()
        self._build_statusbar()

    def _build_topbar(self):
        topbar = tk.Frame(self.root, bg="#1a1a2e", height=44)
        topbar.pack(fill=tk.X, side=tk.TOP)
        topbar.pack_propagate(False)

        tk.Label(topbar, text=f"{APP_TITLE} v{APP_VERSION}",
                 font=("Microsoft YaHei", 13, "bold"),
                 bg="#1a1a2e", fg="#e94560").pack(side=tk.LEFT, padx=18, pady=6)

        tk.Label(topbar, text="开源版 · 免费使用",
                 font=("Microsoft YaHei", 9),
                 bg="#1a1a2e", fg="#27ae60").pack(side=tk.LEFT, padx=(8, 0), pady=6)

        tk.Label(topbar, text="目标平台:",
                 font=("Microsoft YaHei", 9),
                 bg="#1a1a2e", fg="#aaa").pack(side=tk.RIGHT, padx=(0, 4), pady=6)
        plat_menu = ttk.Combobox(topbar, textvariable=self.platform,
                                  values=PLATFORMS, state="readonly", width=8)
        plat_menu.pack(side=tk.RIGHT, padx=(0, 15), pady=6)

        tk.Label(topbar, text="敏感度:",
                 font=("Microsoft YaHei", 9),
                 bg="#1a1a2e", fg="#aaa").pack(side=tk.RIGHT, padx=(0, 4), pady=6)
        self.sensitivity_var = tk.StringVar(value="标准")
        sens_menu = ttk.Combobox(topbar, textvariable=self.sensitivity_var,
                                  values=["严格", "标准", "宽松"], state="readonly", width=6)
        sens_menu.pack(side=tk.RIGHT, padx=(0, 10), pady=6)

        self.bank_label = tk.Label(topbar,
            text=f"词库: {self.scanner.word_count} 词 | 完全离线",
            font=("Microsoft YaHei", 9), bg="#1a1a2e", fg="#666")
        self.bank_label.pack(side=tk.RIGHT, padx=15, pady=6)

    def _build_main_area(self):
        pane = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        pane.pack(fill=tk.BOTH, expand=True, padx=5, pady=(0, 5))

        left = tk.Frame(pane)
        pane.add(left, weight=1)
        self._build_left_panel(left)

        right = tk.Frame(pane)
        pane.add(right, weight=2)
        self._build_right_panel(right)

    def _build_left_panel(self, parent):
        # 输入模式切换
        mode_frame = tk.Frame(parent)
        mode_frame.pack(fill=tk.X, padx=3, pady=(3, 0))

        self.mode_var = tk.StringVar(value="paste")
        tk.Radiobutton(mode_frame, text="粘贴文本", variable=self.mode_var,
                       value="paste", command=self._switch_mode,
                       font=("Microsoft YaHei", 10)).pack(side=tk.LEFT, padx=(0, 10))
        tk.Radiobutton(mode_frame, text="文件扫描", variable=self.mode_var,
                       value="file", command=self._switch_mode,
                       font=("Microsoft YaHei", 10)).pack(side=tk.LEFT)

        # 粘贴输入面板
        self.paste_panel = tk.LabelFrame(parent, text="粘贴笔记内容 (Ctrl+V)", font=("Microsoft YaHei", 9))
        self.paste_text_widget = tk.Text(self.paste_panel, wrap=tk.WORD,
                                          font=("Microsoft YaHei", 10), height=12)
        p_scroll = tk.Scrollbar(self.paste_panel, command=self.paste_text_widget.yview)
        self.paste_text_widget.configure(yscrollcommand=p_scroll.set)
        self.paste_text_widget.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        p_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        paste_btns = tk.Frame(self.paste_panel)
        paste_btns.pack(fill=tk.X, padx=5, pady=(0, 5))
        tk.Button(paste_btns, text="清空", command=self._clear_paste,
                  font=("Microsoft YaHei", 9)).pack(side=tk.LEFT, padx=(0, 5))
        tk.Button(paste_btns, text="从剪贴板粘贴", command=self._paste_from_clipboard,
                  font=("Microsoft YaHei", 9)).pack(side=tk.LEFT)

        # 批量模式
        self.batch_var = tk.BooleanVar(value=False)
        tk.Checkbutton(paste_btns, text="批量模式", variable=self.batch_var,
                       command=self._toggle_batch,
                       font=("Microsoft YaHei", 9)).pack(side=tk.LEFT, padx=(15, 5))
        tk.Label(paste_btns, text="分隔符:", font=("Microsoft YaHei", 9)).pack(side=tk.LEFT)
        self.sep_var = tk.StringVar(value="---")
        self.sep_entry = tk.Entry(paste_btns, textvariable=self.sep_var,
                                   font=("Microsoft YaHei", 9), width=8, state=tk.DISABLED)
        self.sep_entry.pack(side=tk.LEFT, padx=(2, 0))

        # 文件面板 (默认隐藏)
        self.file_panel = tk.LabelFrame(parent, text="文件 (PDF/TXT)", font=("Microsoft YaHei", 9))
        list_frame = tk.Frame(self.file_panel)
        list_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        scrollbar = tk.Scrollbar(list_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.file_listbox = tk.Listbox(list_frame, selectmode=tk.EXTENDED,
                                        yscrollcommand=scrollbar.set, font=("Microsoft YaHei", 9))
        self.file_listbox.pack(fill=tk.BOTH, expand=True)
        self.file_listbox.bind("<<ListboxSelect>>", self._on_file_select)
        scrollbar.config(command=self.file_listbox.yview)

        self.file_count_label = tk.Label(self.file_panel, text="已添加 0 个文件",
                                          font=("Microsoft YaHei", 9), fg="gray")
        self.file_count_label.pack(anchor=tk.W, padx=5)

        file_btns = tk.Frame(self.file_panel)
        file_btns.pack(fill=tk.X, padx=5, pady=(0, 5))
        tk.Button(file_btns, text="添加文件", command=self._add_files,
                  font=("Microsoft YaHei", 9)).pack(side=tk.LEFT, padx=(0, 5))
        tk.Button(file_btns, text="移除", command=self._remove_selected,
                  font=("Microsoft YaHei", 9)).pack(side=tk.LEFT, padx=(0, 5))
        tk.Button(file_btns, text="清空", command=self._clear_files,
                  font=("Microsoft YaHei", 9)).pack(side=tk.LEFT)

        # 默认显示粘贴面板
        self.paste_panel.pack(fill=tk.BOTH, expand=True, padx=3, pady=3)

        # 输出设置
        out_frame = tk.LabelFrame(parent, text="输出目录", font=("Microsoft YaHei", 9))
        out_frame.pack(fill=tk.X, padx=3, pady=3)
        out_row = tk.Frame(out_frame)
        out_row.pack(fill=tk.X, padx=5, pady=5)
        tk.Entry(out_row, textvariable=self.output_dir,
                 font=("Microsoft YaHei", 9)).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))
        tk.Button(out_row, text="浏览", command=self._choose_output_dir,
                  font=("Microsoft YaHei", 9)).pack(side=tk.RIGHT)

    def _build_right_panel(self, parent):
        # 操作按钮
        action_frame = tk.Frame(parent)
        action_frame.pack(side=tk.BOTTOM, fill=tk.X, padx=3, pady=(2, 3))
        action_frame.columnconfigure(0, weight=1)
        action_frame.columnconfigure(1, weight=1)
        action_frame.columnconfigure(2, weight=1)
        self.scan_btn = tk.Button(action_frame, text="开始检查", command=self._start_scan,
                                   font=("Microsoft YaHei", 12, "bold"),
                                   bg="#e94560", fg="white", height=1)
        self.scan_btn.grid(row=0, column=0, padx=2, sticky="ew")
        self.cancel_btn = tk.Button(action_frame, text="取消", command=self._cancel,
                                     font=("Microsoft YaHei", 11), height=1)
        self.cancel_btn.grid(row=0, column=1, padx=2, sticky="ew")
        tk.Button(action_frame, text="管理词库", command=self._open_bank_editor,
                  font=("Microsoft YaHei", 11), height=1).grid(row=0, column=2, padx=2, sticky="ew")

        # 替换建议 (点击结果时显示)
        sugg_frame = tk.LabelFrame(parent, text="替换建议", font=("Microsoft YaHei", 9))
        sugg_frame.pack(fill=tk.X, padx=3, pady=(0, 3))
        self.sugg_text = tk.Text(sugg_frame, height=2, font=("Microsoft YaHei", 10),
                                  state=tk.DISABLED, bg="#fafafa", fg="#c62828")
        self.sugg_text.pack(fill=tk.X, padx=5, pady=3)

        # 结果表格
        result_frame = tk.LabelFrame(parent, text="检查结果", font=("Microsoft YaHei", 9))
        result_frame.pack(fill=tk.BOTH, expand=False, padx=3, pady=(0, 2))

        columns = ("para", "severity", "hits", "keywords", "context")
        self.result_tree = ttk.Treeview(result_frame, columns=columns, show="headings",
                                         selectmode="browse", height=7)
        self.result_tree.heading("para", text="段")
        self.result_tree.heading("severity", text="风险等级")
        self.result_tree.heading("hits", text="命中")
        self.result_tree.heading("keywords", text="违规词")
        self.result_tree.heading("context", text="段落内容")
        self.result_tree.column("para", width=35, anchor=tk.CENTER)
        self.result_tree.column("severity", width=65, anchor=tk.CENTER)
        self.result_tree.column("hits", width=40, anchor=tk.CENTER)
        self.result_tree.column("keywords", width=130)
        self.result_tree.column("context", width=320)

        tree_scroll = tk.Scrollbar(result_frame, command=self.result_tree.yview)
        self.result_tree.configure(yscrollcommand=tree_scroll.set)
        self.result_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        tree_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        self.result_tree.bind("<<TreeviewSelect>>", self._on_result_select)
        self.result_tree.bind("<Double-1>", self._on_result_double_click)

        # 统计 + 导出
        bottom = tk.Frame(parent)
        bottom.pack(fill=tk.X, padx=3, pady=(0, 0))

        self.stats_var = tk.StringVar(value="")
        tk.Label(bottom, textvariable=self.stats_var, font=("Microsoft YaHei", 9), fg="#555").pack(side=tk.LEFT)

        tk.Button(bottom, text="净化替换", command=self._export_replaced,
                  font=("Microsoft YaHei", 9)).pack(side=tk.RIGHT, padx=2)
        tk.Button(bottom, text="HTML报告", command=self._export_html,
                  font=("Microsoft YaHei", 9)).pack(side=tk.RIGHT, padx=2)

        # 文本预览
        preview_frame = tk.LabelFrame(parent, text="原文预览 (双击结果行跳转高亮)", font=("Microsoft YaHei", 9))
        preview_frame.pack(fill=tk.BOTH, expand=True, padx=3, pady=(2, 0))
        self.preview_text = tk.Text(preview_frame, wrap=tk.WORD, state=tk.DISABLED,
                                     font=("Microsoft YaHei", 9), bg="#fafafa")
        p_scroll = tk.Scrollbar(preview_frame, command=self.preview_text.yview)
        self.preview_text.configure(yscrollcommand=p_scroll.set)
        self.preview_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        p_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.preview_text.tag_configure("highlight", background="#ff5252")
        self.preview_text.tag_configure("highlight_orange", background="#ff9800")

    def _build_statusbar(self):
        bar = tk.Frame(self.root, height=28, bg="#e0e0e0")
        bar.pack(fill=tk.X, side=tk.BOTTOM)
        bar.pack_propagate(False)

        self.progress = ttk.Progressbar(bar, length=200, mode="determinate")
        self.progress.pack(side=tk.LEFT, padx=(10, 5), pady=3)

        self.status_label = tk.Label(bar, text="就绪 — 粘贴文本或添加文件后点击「开始检查」",
                                      font=("Microsoft YaHei", 9), bg="#e0e0e0", anchor=tk.W)
        self.status_label.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)

    # ═══════════════════════════════════════════════════════
    # 输入模式切换
    # ═══════════════════════════════════════════════════════

    def _switch_mode(self):
        mode = self.mode_var.get()
        if mode == "paste":
            self.file_panel.pack_forget()
            self.paste_panel.pack(fill=tk.BOTH, expand=True, padx=3, pady=3,
                                  before=self.file_panel.master.winfo_children()[-1])
            self._set_status("粘贴模式 — 直接粘贴笔记内容，Ctrl+V 或右键粘贴")
        else:
            self.paste_panel.pack_forget()
            self.file_panel.pack(fill=tk.BOTH, expand=True, padx=3, pady=3)
            self._set_status("文件模式 — 添加PDF/TXT文件进行批量检查")

    def _clear_paste(self):
        self.paste_text_widget.delete("1.0", tk.END)
        self.paste_text = ""

    def _paste_from_clipboard(self):
        try:
            text = self.root.clipboard_get()
            self.paste_text_widget.delete("1.0", tk.END)
            self.paste_text_widget.insert("1.0", text)
            self._set_status(f"已从剪贴板粘贴 {len(text)} 字符")
        except tk.TclError:
            pass

    def _toggle_batch(self):
        if self.batch_var.get():
            self.sep_entry.config(state=tk.NORMAL)
            self._set_status("批量模式: 用分隔符分割多篇笔记，逐篇独立检查")
        else:
            self.sep_entry.config(state=tk.DISABLED)
            self._set_status("单篇模式: 整个文本框作为一篇笔记检查")

    # ═══════════════════════════════════════════════════════
    # 文件管理
    # ═══════════════════════════════════════════════════════

    def _add_files(self):
        if _HAS_FITZ:
            ft = [("支持的文件", "*.pdf;*.txt"), ("PDF", "*.pdf"), ("TXT", "*.txt"), ("所有", "*.*")]
        else:
            ft = [("文本文件", "*.txt"), ("所有", "*.*")]
        files = filedialog.askopenfilenames(title="选择文件", filetypes=ft)
        if files:
            for f in files:
                if f not in self.files:
                    self.files.append(f)
            self._refresh_list()
            self._set_status(f"已添加 {len(files)} 个文件")

    def _clear_files(self):
        self.files = []
        self._refresh_list()

    def _remove_selected(self):
        sel = self.file_listbox.curselection()
        if sel:
            for idx in sorted(sel, reverse=True):
                if idx < len(self.files):
                    self.files.pop(idx)
            self._refresh_list()

    def _refresh_list(self):
        self.file_listbox.delete(0, tk.END)
        for f in self.files:
            ext = os.path.splitext(f)[1].upper().replace(".", "")
            self.file_listbox.insert(tk.END, f"[{ext}] {os.path.basename(f)}")
        self.file_count_label.config(text=f"已添加 {len(self.files)} 个文件")

    def _on_file_select(self, event):
        pass

    def _choose_output_dir(self):
        d = filedialog.askdirectory(title="选择输出目录", initialdir=self.output_dir.get())
        if d:
            self.output_dir.set(d)

    # ═══════════════════════════════════════════════════════
    # 扫描
    # ═══════════════════════════════════════════════════════

    def _start_scan(self):
        mode = self.mode_var.get()
        if mode == "paste":
            text = self.paste_text_widget.get("1.0", tk.END).strip()
            if not text:
                messagebox.showinfo("提示", "请在左侧粘贴笔记内容")
                return
            self.paste_text = text
            self._run_scan_text(text, source="粘贴内容")
        else:
            if not self.files:
                messagebox.showinfo("提示", "请先添加文件")
                return
            sel = self.file_listbox.curselection()
            if not sel:
                messagebox.showinfo("提示", "请先在左侧文件列表中选择要检查的文件")
                return
            selected = [self.files[idx] for idx in sel]
            self._run_scan_files(selected)

    def _run_scan_text(self, text, source):
        self._cancel_flag = False
        self.scan_results.clear()
        self.current_text = text
        self.current_file = ""
        self.result_tree.delete(*self.result_tree.get_children())

        is_batch = self.batch_var.get()
        sep = self.sep_var.get().strip() if is_batch else ""
        note_count = 0
        if is_batch and sep:
            notes = [n.strip() for n in text.split(sep) if n.strip()]
            note_count = len(notes)
            if note_count < 2:
                is_batch = False

        self.scan_btn.config(state=tk.DISABLED, text="检查中...")
        if is_batch:
            self._set_status(f"批量检查: {note_count}篇笔记 ({len(text)} 字符)")
        else:
            self._set_status(f"检查中: {source} ({len(text)} 字符)")

        thread = threading.Thread(target=self._scan_text_thread, args=(text, is_batch, sep), daemon=True)
        thread.start()

    def _scan_text_thread(self, text, is_batch, sep):
        self.scanner.sensitivity = self.sensitivity_var.get()
        results = []

        if is_batch:
            notes = [n.strip() for n in text.split(sep) if n.strip()]
            for note_idx, note_text in enumerate(notes):
                if self._cancel_flag:
                    return
                if len(note_text) < 5:
                    continue
                paras = self.scanner.scan_paragraphs(note_text)
                for p in paras:
                    if p["hit_count"] > 0:
                        p["file"] = f"笔记 #{note_idx + 1}"
                        p["id"] = len(results)
                        results.append(p)
        else:
            paras = self.scanner.scan_paragraphs(text)
            for p in paras:
                if p["hit_count"] > 0:
                    p["file"] = "粘贴内容"
                    p["id"] = len(results)
                    results.append(p)

        self.root.after(0, lambda r=results: self._scan_done(r))

    def _run_scan_files(self, files):
        self._cancel_flag = False
        self.scan_results.clear()
        self.current_text = ""
        self.current_file = ""
        self.result_tree.delete(*self.result_tree.get_children())

        self.scan_btn.config(state=tk.DISABLED, text="检查中...")
        self._set_status(f"检查中... (0/{len(files)})")
        self.progress.config(mode="indeterminate")
        self.progress.start()

        thread = threading.Thread(target=self._scan_files_thread, args=(files,), daemon=True)
        thread.start()

    def _scan_files_thread(self, files):
        self.scanner.sensitivity = self.sensitivity_var.get()
        all_results = []
        for fi, filepath in enumerate(files):
            if self._cancel_flag:
                self.root.after(0, lambda: self._done("已取消"))
                return

            basename = os.path.basename(filepath)
            print(f"[检查] [{fi+1}/{len(files)}] {basename}")

            if filepath.lower().endswith(".pdf"):
                try:
                    text = self._extract_pdf_text(filepath)
                except Exception as e:
                    import traceback
                    traceback.print_exc()
                    print(f"[检查] 提取失败: {e}")
                    continue
            else:
                with open(filepath, "r", encoding="utf-8") as f:
                    text = f.read()

            print(f"[检查] {basename}: {len(text)} 字符")

            self.root.after(0, lambda n=basename: self._set_status(f"扫描: {n}"))
            paras = self.scanner.scan_paragraphs(text)

            for p in paras:
                if p["hit_count"] == 0:
                    continue
                p["file"] = basename
                p["id"] = len(all_results)
                all_results.append(p)

            if fi == len(files) - 1:
                self.current_text = text
                self.current_file = basename

            pct = int((fi + 1) / len(files) * 100)
            self.root.after(0, lambda p=pct, n=fi+1, t=len(files), c=len(all_results): (
                self._set_status(f"检查: {n}/{t} | 检出 {c} 处违禁")
            ))

        self.root.after(0, lambda r=all_results: self._scan_done(r))

    def _extract_pdf_text(self, filepath):
        if not _HAS_FITZ:
            raise RuntimeError("PDF支持需要安装PyMuPDF: pip install PyMuPDF")
        doc = fitz.open(filepath)
        total = doc.page_count
        all_text = []
        direct_count = 0

        for i in range(total):
            page = doc[i]
            text = page.get_text()
            if text and len(text.strip()) > 30:
                direct_count += 1
                all_text.append(text)

        if total > 0 and direct_count / total > 0.8:
            doc.close()
            print(f"[提取] 直接提取 {direct_count}/{total} 页")
            return "\n\n".join(all_text)

        doc.close()
        doc = fitz.open(filepath)
        all_text = []

        import pytesseract
        pytesseract.pytesseract.tesseract_cmd = _get_tesseract_path()
        from PIL import Image

        print(f"[OCR] 扫描件PDF, {total}页")
        for i in range(total):
            if self._cancel_flag:
                doc.close()
                return ""

            page = doc[i]
            mat = fitz.Matrix(2.0, 2.0)
            pix = page.get_pixmap(matrix=mat)
            img = Image.open(io.BytesIO(pix.tobytes("png")))
            text = pytesseract.image_to_string(img, lang="chi_sim+eng", config="--psm 6")
            all_text.append(text)

            pct = int((i + 1) / total * 100)
            self.root.after(0, lambda p=pct: self._update_pb(p))

        doc.close()
        return "\n\n".join(all_text)

    def _update_pb(self, pct):
        self.progress.config(mode="determinate")
        self.progress.stop()
        self.progress.config(value=pct)

    def _scan_done(self, results):
        self.scan_btn.config(state=tk.NORMAL, text="开始检查")
        self.progress.config(mode="determinate")
        self.progress.stop()
        self.progress.config(value=100)

        self.scan_results = results
        total_violations = sum(r["hit_count"] for r in results)
        self._set_status(f"检查完成: {len(results)} 个问题段落, {total_violations} 处违规")

        self._populate_tree()
        if self.current_text:
            self._show_preview(self.current_text)
        self._update_stats()

        # 自动选中第一条结果，触发替换建议显示
        if self.result_tree.get_children():
            first = self.result_tree.get_children()[0]
            self.result_tree.selection_set(first)
            self.result_tree.focus(first)
            self.result_tree.see(first)
            self._show_suggestion(int(first))

    def _cancel(self):
        self._cancel_flag = True
        self._set_status("正在取消...")

    def _done(self, msg):
        self.scan_btn.config(state=tk.NORMAL, text="开始检查")
        self.progress.config(mode="determinate")
        self.progress.stop()
        self.progress.config(value=100 if "完成" in msg else 0)
        self._set_status(msg)

    # ═══════════════════════════════════════════════════════
    # 结果 & 建议
    # ═══════════════════════════════════════════════════════

    def _populate_tree(self):
        self.result_tree.delete(*self.result_tree.get_children())
        order = {"严重": 0, "高危": 1, "危险": 2, "一般": 3}
        sorted_results = sorted(self.scan_results, key=lambda r: (order.get(r["severity"], 99), -r["hit_count"]))
        for r in sorted_results:
            kw = ", ".join(sorted(r["unique_words"])[:8])
            if len(r["unique_words"]) > 8:
                kw += f" +{len(r['unique_words'])-8}"
            self.result_tree.insert("", tk.END, iid=str(r["id"]),
                                     values=(r["para_idx"], r["severity"], r["hit_count"], kw, r["text"][:120]),
                                     tags=(r["severity"],))
        self._refresh_colors()

    def _refresh_colors(self):
        for iid in self.result_tree.get_children():
            rid = int(iid)
            sev = self.scan_results[rid]["severity"]
            color = SEVERITY_COLORS.get(sev, "#fff3cd")
            self.result_tree.tag_configure(sev, background=color)
            self.result_tree.item(iid, tags=(sev,))

    def _show_suggestion(self, idx):
        if idx < 0 or idx >= len(self.scan_results):
            return
        r = self.scan_results[idx]
        words = list(r["unique_words"])
        lines = []
        for w in words[:8]:
            repl = REPLACEMENTS.get(w, "—")
            lines.append(f"「{w}」→ {repl}")
        suggestion = " | ".join(lines)
        if len(words) > 8:
            suggestion += f" | ...还有{len(words)-8}个"

        self.sugg_text.config(state=tk.NORMAL)
        self.sugg_text.delete("1.0", tk.END)
        self.sugg_text.insert("1.0", suggestion)
        self.sugg_text.config(state=tk.DISABLED)

    def _on_result_select(self, event):
        sel = self.result_tree.selection()
        if not sel:
            return
        self._show_suggestion(int(sel[0]))

    def _on_result_double_click(self, event):
        sel = self.result_tree.selection()
        if not sel:
            return
        r = self.scan_results[int(sel[0])]
        self.preview_text.tag_remove("highlight", "1.0", tk.END)
        self.preview_text.tag_remove("highlight_orange", "1.0", tk.END)
        self.preview_text.config(state=tk.NORMAL)
        self.preview_text.see(f"1.0 + {r['start_pos']} chars")
        for h in r["hits"]:
            color = "highlight" if r["severity"] in ("严重", "高危") else "highlight_orange"
            try:
                self.preview_text.tag_add(color,
                    f"1.0 + {h['position']} chars",
                    f"1.0 + {h['position'] + len(h['word'])} chars")
            except tk.TclError:
                pass
        self.preview_text.config(state=tk.DISABLED)

    def _show_preview(self, text):
        self.preview_text.config(state=tk.NORMAL)
        self.preview_text.delete("1.0", tk.END)
        self.preview_text.insert("1.0", text[:500000])
        self.preview_text.config(state=tk.DISABLED)

    def _update_stats(self):
        if not self.scan_results:
            self.stats_var.set("")
            return
        yz = sum(1 for r in self.scan_results if r["severity"] == "严重")
        hi = sum(1 for r in self.scan_results if r["severity"] == "高危")
        da = sum(1 for r in self.scan_results if r["severity"] == "危险")
        no = sum(1 for r in self.scan_results if r["severity"] == "一般")
        self.stats_var.set(f"严重:{yz} | 高危:{hi} | 危险:{da} | 一般:{no} | 总计:{len(self.scan_results)}段")

    # ═══════════════════════════════════════════════════════
    # 导出
    # ═══════════════════════════════════════════════════════

    def _export_html(self):
        if not self.scan_results:
            messagebox.showwarning("提示", "没有检查结果")
            return
        path = filedialog.asksaveasfilename(defaultextension=".html",
            filetypes=[("HTML", "*.html")],
            initialdir=self.output_dir.get(), initialfile="合规检查报告.html")
        if not path:
            return

        rows = ""
        for r in self.scan_results:
            bg = SEVERITY_COLORS.get(r["severity"], "#fff")
            kw = ", ".join(sorted(r["unique_words"])[:8])
            repl_parts = []
            for w in sorted(r["unique_words"])[:5]:
                repl = REPLACEMENTS.get(w, "—")
                repl_parts.append(f"{w}→{repl}")
            repl_str = "; ".join(repl_parts)
            rows += f'<tr style="background:{bg}"><td>{r["file"]}</td><td>{r["para_idx"]}</td>' \
                    f'<td><b>{r["severity"]}</b></td><td>{r["hit_count"]}</td>' \
                    f'<td>{kw}</td><td>{repl_str}</td><td>{r["text"][:120]}</td></tr>'

        yz = sum(1 for r in self.scan_results if r["severity"] == "严重")
        hi = sum(1 for r in self.scan_results if r["severity"] == "高危")
        da = sum(1 for r in self.scan_results if r["severity"] == "危险")
        no = sum(1 for r in self.scan_results if r["severity"] == "一般")

        html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>笔记守·合规检查报告</title>
<style>
body{{font-family:'Microsoft YaHei',sans-serif;margin:20px;background:#f5f5f5}}
h1{{color:#1a1a2e}}.sum{{display:flex;gap:10px;margin:15px 0;flex-wrap:wrap}}
.s{{padding:10px 16px;border-radius:6px;color:#fff;font-weight:bold;font-size:14px}}
table{{border-collapse:collapse;width:100%;margin-top:15px;background:#fff}}
th,td{{border:1px solid #ddd;padding:8px;font-size:13px}}
th{{background:#1a1a2e;color:#fff}}
</style></head><body>
<h1>📋 笔记守 · 合规检查报告</h1>
<p>检查时间: {self._now()} | 平台: {self.platform.get()} | 词库: {self.scanner.word_count}词</p>
<div class="sum">
<div class="s" style="background:#c62828">严重: {yz}</div>
<div class="s" style="background:#e74c3c">高危: {hi}</div>
<div class="s" style="background:#f39c12">危险: {da}</div>
<div class="s" style="background:#fbc02d">一般: {no}</div>
<div class="s" style="background:#27ae60">总计: {len(self.scan_results)}段</div>
</div>
<table><tr><th>文件</th><th>段落</th><th>风险</th><th>命中</th><th>违规词</th><th>替换建议</th><th>内容</th></tr>
{rows}</table></body></html>"""
        with open(path, "w", encoding="utf-8") as f:
            f.write(html)
        self._set_status(f"报告已导出: {os.path.basename(path)}")

    def _export_replaced(self):
        if not self.current_text and not self.paste_text:
            messagebox.showwarning("提示", "没有文本可处理")
            return
        text = self.current_text or self.paste_text
        if not text:
            return
        path = filedialog.asksaveasfilename(defaultextension=".txt",
            filetypes=[("文本", "*.txt")],
            initialdir=self.output_dir.get(), initialfile="净化后文本.txt")
        if not path:
            return

        # 收集违禁词并替换
        all_words = set()
        for r in self.scan_results:
            all_words.update(r["unique_words"])

        replaced_count = 0
        lines = []
        for line in text.split("\n"):
            modified = line
            for w in all_words:
                if w in modified:
                    repl = REPLACEMENTS.get(w, "[已删除]")
                    modified = modified.replace(w, f"【{repl}】")
                    replaced_count += 1
            lines.append(modified)

        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        self._set_status(f"净化导出: {os.path.basename(path)} (替换{replaced_count}处)")

    # ═══════════════════════════════════════════════════════
    # 词库管理
    # ═══════════════════════════════════════════════════════

    def _open_bank_editor(self):
        win = tk.Toplevel(self.root)
        win.title("词库管理")
        win.geometry("650x560")
        win.transient(self.root)

        banks = self.bank_mgr.list_banks()
        if not banks:
            messagebox.showwarning("提示", "没有找到词库文件", parent=win)
            win.destroy()
            return

        bank_names = [b["name"] for b in banks]
        current_bank = bank_names[0]
        current_filename = f"{current_bank}.txt"

        top_bar = tk.Frame(win)
        top_bar.pack(fill=tk.X, padx=10, pady=(10, 0))

        tk.Label(top_bar, text="切换词库:",
                 font=("Microsoft YaHei", 9)).pack(side=tk.LEFT)

        bank_var = tk.StringVar(value=current_bank)
        bank_combo = ttk.Combobox(top_bar, textvariable=bank_var,
                                   values=bank_names, state="readonly", width=20)
        bank_combo.pack(side=tk.LEFT, padx=5)

        word_count_label = tk.Label(top_bar, text="",
                                     font=("Microsoft YaHei", 9), fg="#666")
        word_count_label.pack(side=tk.LEFT, padx=10)

        def load_bank(name):
            nonlocal current_bank, current_filename
            current_bank = name
            current_filename = f"{name}.txt"
            words = self.bank_mgr.load_bank(current_filename)
            text_widget.delete("1.0", tk.END)
            text_widget.insert("1.0", "\n".join(words))
            word_count_label.config(text=f"({len(words)}词)")

        def on_bank_select(event):
            load_bank(bank_var.get())

        bank_combo.bind("<<ComboboxSelected>>", on_bank_select)

        def save():
            content = text_widget.get("1.0", tk.END).strip()
            new_words = []
            for line in content.split("\n"):
                line = line.strip()
                if line and not line.startswith("#"):
                    if "#" in line:
                        line = line.split("#")[0].strip()
                    if line:
                        new_words.append(line)
            self.bank_mgr.save_bank(current_filename, new_words)
            bank_dir = os.path.join(self._app_dir(), "word_banks")
            self.scanner.load_banks(bank_dir)
            count = self.scanner.word_count
            self.bank_label.config(text=f"词库: {count} 词 | 完全离线")
            word_count_label.config(text=f"({len(new_words)}词)")
            self._set_status(f"词库 [{current_bank}] 已保存: {len(new_words)} 词")

        tk.Button(top_bar, text="保存", command=save, font=("Microsoft YaHei", 10),
                  bg="#27ae60", fg="white", width=8).pack(side=tk.RIGHT, padx=3)
        tk.Button(top_bar, text="关闭", command=win.destroy,
                  font=("Microsoft YaHei", 10), width=8).pack(side=tk.RIGHT, padx=3)

        tk.Label(win, text="每行一个词，支持粘贴批量添加。以 # 开头为注释行",
                 font=("Microsoft YaHei", 8), fg="gray").pack(anchor=tk.W, padx=10)

        tf = tk.Frame(win)
        tf.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        text_widget = tk.Text(tf, font=("Microsoft YaHei", 10), wrap=tk.WORD)
        ts = tk.Scrollbar(tf, orient=tk.VERTICAL, command=text_widget.yview)
        text_widget.configure(yscrollcommand=ts.set)
        text_widget.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        ts.pack(side=tk.RIGHT, fill=tk.Y)

        load_bank(current_bank)

    # ═══════════════════════════════════════════════════════
    # 工具
    # ═══════════════════════════════════════════════════════

    def _set_status(self, text):
        self.status_label.config(text=text)

    @staticmethod
    def _now():
        from datetime import datetime
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    @staticmethod
    def _app_dir():
        if getattr(sys, "frozen", False):
            return sys._MEIPASS
        return os.path.dirname(__file__)

    def _on_close(self):
        self.root.destroy()

    def run(self):
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.mainloop()


if __name__ == "__main__":
    NoteGuardApp().run()
