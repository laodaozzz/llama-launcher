"""
LlamaCraft Launcher — llama-server GUI 启动器
支持拖入 GGUF 文件，可视化调节所有参数，一键启动/停止
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
import subprocess
import threading
import json
from pathlib import Path
from datetime import datetime

# ─── 配置文件路径 ──────────────────────────────────────────────────────────────
CONFIG_FILE = Path.home() / ".llama_launcher_config.json"

# ─── 默认配置 ──────────────────────────────────────────────────────────────────
DEFAULT_CONFIG = {
    "llama_server_path": "llama-server",
    "last_model": "",
    "presets": [],
    "ngl": 99,
    "ctx_size": 32768,
    "threads": 8,
    "host": "0.0.0.0",
    "port": 8081,
    "batch_size": 512,
    "ubatch_size": 512,
    "rope_freq_base": 0,
    "yarn_orig_ctx": 32768,
    "flash_attn": False,
    "mmap": True,
    "mlock": False,
    "numa": False,
}

PRESET_TEMPLATES = [
    {"name": "Qwen3 全 GPU", "ngl": 99, "ctx_size": 32768, "threads": 8, "port": 8081},
    {"name": "Gemma 混合 GPU", "ngl": 25, "ctx_size": 32768, "threads": 8, "port": 8081},
    {"name": "超长上下文 180K", "ngl": 99, "ctx_size": 180224, "threads": 8, "port": 8081},
    {"name": "超长上下文 256K", "ngl": 25, "ctx_size": 262144, "threads": 8, "port": 8081},
]


def load_config():
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                cfg = {**DEFAULT_CONFIG, **data}
                return cfg
        except Exception:
            pass
    return dict(DEFAULT_CONFIG)


def save_config(cfg):
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[警告] 无法保存配置: {e}")


# ─── 颜色主题 ──────────────────────────────────────────────────────────────────
THEME = {
    "bg":           "#1A1A2E",
    "bg2":          "#16213E",
    "bg3":          "#0F3460",
    "accent":       "#E94560",
    "accent2":      "#533483",
    "text":         "#E8E8E8",
    "text2":        "#A0A0B0",
    "text3":        "#6A6A80",
    "success":      "#4CAF50",
    "warning":      "#FF9800",
    "danger":       "#F44336",
    "border":       "#2A2A4A",
    "input_bg":     "#0D1B2A",
    "btn":          "#E94560",
    "btn_hover":    "#C73652",
    "btn_stop":     "#FF6B35",
    "green":        "#00C896",
}


class ToolTip:
    """悬停提示"""
    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self.tip = None
        widget.bind("<Enter>", self.show)
        widget.bind("<Leave>", self.hide)

    def show(self, _=None):
        try:
            x, y, _, _ = self.widget.bbox("insert")
        except (AttributeError, tk.TclError):
            # 非 Text 控件或无 bbox,使用控件尺寸计算位置
            x = self.widget.winfo_width() // 2
            y = self.widget.winfo_height()
        x += self.widget.winfo_rootx() + 20
        y += self.widget.winfo_rooty() + 20
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f"+{x}+{y}")
        lbl = tk.Label(self.tip, text=self.text, background="#2A2A4A",
                       foreground=THEME["text"], relief="flat",
                       font=("Consolas", 9), padx=8, pady=4)
        lbl.pack()

    def hide(self, _=None):
        if self.tip:
            self.tip.destroy()
            self.tip = None


class LlamaLauncher(tk.Tk):
    def __init__(self):
        super().__init__()
        self.cfg = load_config()
        self.process = None
        self._build_ui()
        self._load_last_state()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ── 窗口构建 ──────────────────────────────────────────────────────────────

    def _build_ui(self):
        self.title("🦙 LlamaCraft Launcher")
        self.geometry("920x780")
        self.minsize(800, 680)
        self.configure(bg=THEME["bg"])
        self.resizable(True, True)

        # 标题栏
        self._build_header()

        # 主体：左参数面板 + 右日志
        main = tk.Frame(self, bg=THEME["bg"])
        main.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        main.columnconfigure(0, weight=3)
        main.columnconfigure(1, weight=4)
        main.rowconfigure(0, weight=1)

        left = tk.Frame(main, bg=THEME["bg"])
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        right = tk.Frame(main, bg=THEME["bg"])
        right.grid(row=0, column=1, sticky="nsew")

        self._build_model_section(left)
        self._build_params_section(left)
        self._build_advanced_section(left)
        self._build_cmd_preview(left)
        self._build_controls(left)
        self._build_log_section(right)

    def _build_header(self):
        hdr = tk.Frame(self, bg=THEME["bg2"], height=60)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)

        tk.Label(hdr, text="🦙  LlamaCraft", font=("Consolas", 18, "bold"),
                 bg=THEME["bg2"], fg=THEME["accent"]).pack(side="left", padx=20, pady=14)

        self.status_dot = tk.Label(hdr, text="●", font=("Arial", 14),
                                   bg=THEME["bg2"], fg=THEME["text3"])
        self.status_dot.pack(side="right", padx=(0, 8), pady=14)
        self.status_label = tk.Label(hdr, text="待机", font=("Consolas", 11),
                                     bg=THEME["bg2"], fg=THEME["text2"])
        self.status_label.pack(side="right", pady=14)

        # llama-server 路径设置
        tk.Label(hdr, text="llama-server:", font=("Consolas", 10),
                 bg=THEME["bg2"], fg=THEME["text3"]).pack(side="right", padx=(20, 4), pady=14)
        self.server_path_var = tk.StringVar(value=self.cfg.get("llama_server_path", "llama-server"))
        ep = tk.Entry(hdr, textvariable=self.server_path_var, width=22,
                      bg=THEME["input_bg"], fg=THEME["text"], insertbackground=THEME["text"],
                      relief="flat", font=("Consolas", 10), bd=4)
        ep.pack(side="right", pady=14)
        ToolTip(ep, "llama-server 可执行文件路径，可输入全路径或命令名")

    def _build_model_section(self, parent):
        sec = self._section(parent, "模型文件")

        # 拖放区域
        drop = tk.Frame(sec, bg=THEME["bg3"], relief="flat", bd=0)
        drop.pack(fill="x", pady=(0, 8))

        self.drop_label = tk.Label(drop,
            text="📂  拖入 .gguf 文件，或点击选择",
            font=("Consolas", 11), bg=THEME["bg3"], fg=THEME["text2"],
            pady=18, cursor="hand2")
        self.drop_label.pack(fill="x")

        # 绑定拖放（Windows 需要 tkinterdnd2；这里用点击代替）
        drop.bind("<Button-1>", lambda e: self._browse_model())
        self.drop_label.bind("<Button-1>", lambda e: self._browse_model())
        drop.bind("<Enter>", lambda e: drop.configure(bg=THEME["accent2"]))
        drop.bind("<Leave>", lambda e: drop.configure(bg=THEME["bg3"]))

        # 尝试启用真实拖放
        self._try_enable_drop(drop)

        # 路径输入
        row = tk.Frame(sec, bg=THEME["bg"])
        row.pack(fill="x")
        self.model_var = tk.StringVar()
        self.model_var.trace_add("write", self._update_cmd_preview)
        entry = tk.Entry(row, textvariable=self.model_var,
                         bg=THEME["input_bg"], fg=THEME["text"],
                         insertbackground=THEME["text"], relief="flat",
                         font=("Consolas", 10), bd=4)
        entry.pack(side="left", fill="x", expand=True)
        btn = tk.Button(row, text="浏览", font=("Consolas", 10),
                        bg=THEME["accent2"], fg=THEME["text"], relief="flat",
                        padx=10, cursor="hand2", command=self._browse_model)
        btn.pack(side="right", padx=(6, 0))



    def _build_params_section(self, parent):
        sec = self._section(parent, "核心参数")

        # GPU层数、线程数、端口用通用行
        params = [
            ("GPU 层数  -ngl", "ngl_var", 0, 200, 99,
             "卸载到 GPU 的层数，99 = 全部。纯 CPU 推理设为 0"),
            ("CPU 线程  --threads", "threads_var", 1, 64, 8,
             "CPU 并行线程数，建议设为物理核心数"),
            ("端口  --port", "port_var", 1024, 65535, 8081,
             "HTTP 服务端口，默认 8081"),
        ]
        for label, varname, mn, mx, default, tip in params:
            self._param_row(sec, label, varname, mn, mx, default, tip)

        # 上下文长度：1024 步长，旁边显示 K
        self._ctx_row(sec)

        # Host
        host_row = tk.Frame(sec, bg=THEME["bg"])
        host_row.pack(fill="x", pady=3)
        tk.Label(host_row, text="监听地址  --host", font=("Consolas", 10),
                 bg=THEME["bg"], fg=THEME["text2"], width=22, anchor="w").pack(side="left")
        self.host_var = tk.StringVar(value="0.0.0.0")
        self.host_var.trace_add("write", self._update_cmd_preview)
        hentry = tk.Entry(host_row, textvariable=self.host_var, width=16,
                          bg=THEME["input_bg"], fg=THEME["text"],
                          insertbackground=THEME["text"], relief="flat",
                          font=("Consolas", 10), bd=4)
        hentry.pack(side="left", padx=(6, 0))
        ToolTip(hentry, "0.0.0.0 = 所有网卡；127.0.0.1 = 仅本机")

    def _ctx_row(self, parent):
        """上下文长度专用行：1024 步长，显示 K 单位，超过原始窗口自动提示 YaRN"""
        # 可选的上下文档位（均为 1024 倍数）
        CTX_STEPS = [
            1024, 2048, 4096, 8192, 16384, 32768,
            49152, 65536, 98304, 131072, 180224, 196608, 262144
        ]
        self._ctx_steps = CTX_STEPS
        default_ctx = 32768
        default_idx = CTX_STEPS.index(default_ctx) if default_ctx in CTX_STEPS else 5

        self.ctx_idx_var = tk.IntVar(value=default_idx)  # 滑块存索引
        self.ctx_var = tk.IntVar(value=default_ctx)       # 实际值供命令使用

        # ── 模型原始上下文选择行（用于 YaRN 基准） ──
        orig_row = tk.Frame(parent, bg=THEME["bg"])
        orig_row.pack(fill="x", pady=(3, 0))
        tk.Label(orig_row, text="模型原始窗口  --yarn-orig-ctx",
                 font=("Consolas", 10), bg=THEME["bg"], fg=THEME["text2"],
                 width=28, anchor="w").pack(side="left")

        # 常见模型原始上下文选项
        ORIG_CTX_OPTIONS = [
            ("4K  (LLaMA-1/2, DeepSeek-V2-lite)", 4096),
            ("8K  (LLaMA-3, Mistral-0.3)",         8192),
            ("16K (CodeLLaMA, Yi-6B)",              16384),
            ("32K (Qwen1.5, DeepSeek-V2)",          32768),
            ("64K (Qwen2-7B, DeepSeek-V2-Chat)",    65536),
            ("128K (Qwen2-72B, Llama-3.1)",         131072),
        ]
        orig_labels = [o[0] for o in ORIG_CTX_OPTIONS]
        self._orig_ctx_values = [o[1] for o in ORIG_CTX_OPTIONS]
        # 默认选 32K
        default_orig_idx = 3
        self._yarn_orig_ctx = self._orig_ctx_values[default_orig_idx]
        self.orig_ctx_combo = ttk.Combobox(
            orig_row, values=orig_labels, state="readonly",
            font=("Consolas", 9), width=30)
        self.orig_ctx_combo.current(default_orig_idx)
        self.orig_ctx_combo.pack(side="left", padx=(6, 0))

        def _on_orig_ctx_change(_=None):
            idx = self.orig_ctx_combo.current()
            if idx >= 0:
                self._yarn_orig_ctx = self._orig_ctx_values[idx]
                _refresh(self.ctx_var.get())

        self.orig_ctx_combo.bind("<<ComboboxSelected>>", _on_orig_ctx_change)
        ToolTip(self.orig_ctx_combo,
                "选择模型训练时的原始上下文长度\n"
                "此值决定 YaRN 缩放比例，必须与模型元数据一致\n"
                "可查阅模型卡片或 GGUF 元数据中的 llama.context_length")

        def _idx_to_ctx(idx):
            return CTX_STEPS[max(0, min(idx, len(CTX_STEPS) - 1))]

        def _ctx_to_k(val):
            k = val / 1024
            return f"{int(k)}K" if k == int(k) else f"{k:.1f}K"

        def _yarn_info(ctx):
            """返回 (需要YaRN, rope_scale_float, 提示文字)"""
            orig = self._yarn_orig_ctx
            if ctx <= orig:
                return False, 1.0, ""
            # ✅ 直接使用浮点数，不取整、不设下限
            scale = ctx / orig
            scale_str = f"{scale:.4f}".rstrip("0").rstrip(".")
            return True, scale, (
                f"⚡ 已自动启用 YaRN 缩放  --rope-scaling yarn  "
                f"--rope-scale {scale_str}  --yarn-orig-ctx {orig}"
            )

        def _refresh(ctx):
            self.ctx_k_label.configure(text=_ctx_to_k(ctx))
            orig = self._yarn_orig_ctx
            needs_yarn, scale, tip_text = _yarn_info(ctx)
            if needs_yarn:
                self.yarn_hint_label.configure(
                    text=tip_text, fg=THEME["warning"])
            else:
                orig_k = _ctx_to_k(orig)
                self.yarn_hint_label.configure(
                    text=f"✔ 原生上下文范围（≤ {orig_k}），无需 YaRN 缩放",
                    fg=THEME["text3"])
            self._update_cmd_preview()

        def _on_slider(val):
            idx = int(float(val))
            ctx = _idx_to_ctx(idx)
            self.ctx_var.set(ctx)
            self.ctx_entry_var.set(str(ctx))
            _refresh(ctx)

        def _on_entry(_=None):
            try:
                raw = int(self.ctx_entry_var.get())
                aligned = max(1024, round(raw / 1024) * 1024)
                aligned = min(aligned, CTX_STEPS[-1])
                self.ctx_var.set(aligned)
                best = min(range(len(CTX_STEPS)), key=lambda i: abs(CTX_STEPS[i] - aligned))
                self.ctx_idx_var.set(best)
                self.ctx_entry_var.set(str(aligned))
                _refresh(aligned)
            except ValueError:
                pass

        # ── 主行 ──
        row = tk.Frame(parent, bg=THEME["bg"])
        row.pack(fill="x", pady=3)

        tk.Label(row, text="上下文长度  -c", font=("Consolas", 10),
                 bg=THEME["bg"], fg=THEME["text2"],
                 width=22, anchor="w").pack(side="left")

        # K 单位标签（右侧最远）
        self.ctx_k_label = tk.Label(row, text=_ctx_to_k(default_ctx),
                                     font=("Consolas", 10, "bold"),
                                     bg=THEME["bg"], fg=THEME["green"], width=6, anchor="e")
        self.ctx_k_label.pack(side="right")

        # 直接输入框
        self.ctx_entry_var = tk.StringVar(value=str(default_ctx))
        entry = tk.Entry(row, textvariable=self.ctx_entry_var, width=7,
                         bg=THEME["input_bg"], fg=THEME["text"],
                         insertbackground=THEME["text"], relief="flat",
                         font=("Consolas", 10), bd=3, justify="right")
        entry.pack(side="right", padx=(0, 4))
        entry.bind("<Return>", _on_entry)
        entry.bind("<FocusOut>", _on_entry)

        slider = tk.Scale(row, from_=0, to=len(CTX_STEPS) - 1,
                          orient="horizontal", variable=self.ctx_idx_var,
                          showvalue=False, resolution=1,
                          bg=THEME["bg"], fg=THEME["text"], troughcolor=THEME["bg3"],
                          activebackground=THEME["accent"],
                          highlightthickness=0, bd=0,
                          command=_on_slider)
        slider.pack(side="left", fill="x", expand=True, padx=(6, 4))

        ToolTip(slider, "滑动选择上下文长度（1K~256K，均为 1024 的倍数）")
        ToolTip(self.ctx_k_label, "当前上下文 token 数（K = 1024）")

        # ── YaRN 提示行 ──
        hint_row = tk.Frame(parent, bg=THEME["bg"])
        hint_row.pack(fill="x", pady=(0, 2))
        self.yarn_hint_label = tk.Label(
            hint_row,
            text="✔ 原生上下文范围（≤ 32K），无需 YaRN 缩放",
            font=("Consolas", 9), bg=THEME["bg"], fg=THEME["text3"],
            anchor="w", wraplength=380, justify="left"
        )
        self.yarn_hint_label.pack(fill="x", padx=4)

    def _build_advanced_section(self, parent):
        # 折叠面板
        self.adv_open = tk.BooleanVar(value=False)
        toggle_btn = tk.Button(parent, text="▶  高级参数",
                               font=("Consolas", 10, "bold"),
                               bg=THEME["bg2"], fg=THEME["text2"],
                               relief="flat", anchor="w", padx=12, pady=6,
                               cursor="hand2", command=self._toggle_advanced)
        toggle_btn.pack(fill="x", pady=(8, 0))
        self.adv_toggle_btn = toggle_btn

        # 创建锚点框架,用于固定 adv_frame 插入位置
        self.adv_anchor = tk.Frame(parent, bg=THEME["bg"], height=0)
        self.adv_anchor.pack(fill="x")

        self.adv_frame = tk.Frame(parent, bg=THEME["bg"],
                                  highlightbackground=THEME["border"],
                                  highlightthickness=1)

        adv_params = [
            ("Batch Size  -b", "batch_var", 1, 4096, 512,
             "批处理大小，影响推理吞吐"),
            ("μBatch  -ub", "ubatch_var", 1, 4096, 512,
             "微批大小，一般与 batch 相同"),
        ]
        for label, varname, mn, mx, default, tip in adv_params:
            self._param_row(self.adv_frame, label, varname, mn, mx, default, tip)

        # 布尔选项
        bool_row = tk.Frame(self.adv_frame, bg=THEME["bg"])
        bool_row.pack(fill="x", pady=4, padx=8)
        bools = [
            ("Flash Attention", "flash_var", False, "--flash-attn 加速注意力计算"),
            ("mmap", "mmap_var", True, "内存映射模型文件，节省 RAM"),
            ("mlock", "mlock_var", False, "锁定内存，防止换页"),
            ("NUMA", "numa_var", False, "NUMA 架构多 CPU 优化"),
        ]
        for i, (label, varname, default, tip) in enumerate(bools):
            var = tk.BooleanVar(value=default)
            setattr(self, varname, var)
            var.trace_add("write", self._update_cmd_preview)
            cb = tk.Checkbutton(bool_row, text=label, variable=var,
                                bg=THEME["bg"], fg=THEME["text2"],
                                activebackground=THEME["bg"],
                                activeforeground=THEME["text"],
                                selectcolor=THEME["input_bg"],
                                font=("Consolas", 10))
            cb.grid(row=i // 2, column=i % 2, sticky="w", padx=4, pady=2)
            ToolTip(cb, tip)

    def _build_cmd_preview(self, parent):
        sec = self._section(parent, "命令预览")
        self.cmd_text = tk.Text(sec, height=4, bg=THEME["input_bg"],
                                 fg=THEME["green"], insertbackground=THEME["text"],
                                 relief="flat", font=("Consolas", 9), bd=4,
                                 wrap="word", state="disabled")
        self.cmd_text.pack(fill="x")

        btn_row = tk.Frame(sec, bg=THEME["bg"])
        btn_row.pack(fill="x", pady=(4, 0))
        tk.Button(btn_row, text="📋 复制命令", font=("Consolas", 9),
                  bg=THEME["bg3"], fg=THEME["text2"], relief="flat",
                  padx=8, cursor="hand2", command=self._copy_cmd).pack(side="left")

    def _build_controls(self, parent):
        ctrl = tk.Frame(parent, bg=THEME["bg"])
        ctrl.pack(fill="x", pady=(10, 0))

        self.start_btn = tk.Button(ctrl, text="▶  启动服务器",
                                   font=("Consolas", 13, "bold"),
                                   bg=THEME["btn"], fg="white",
                                   activebackground=THEME["btn_hover"],
                                   activeforeground="white",
                                   relief="flat", padx=20, pady=10,
                                   cursor="hand2", command=self._start_server)
        self.start_btn.pack(side="left", fill="x", expand=True, padx=(0, 6))

        self.stop_btn = tk.Button(ctrl, text="⏹  停止",
                                  font=("Consolas", 13, "bold"),
                                  bg=THEME["bg3"], fg=THEME["text3"],
                                  relief="flat", padx=16, pady=10,
                                  cursor="hand2", command=self._stop_server,
                                  state="disabled")
        self.stop_btn.pack(side="right")

    def _build_log_section(self, parent):
        sec = self._section(parent, "服务器日志", fill=True)

        # 工具栏
        bar = tk.Frame(sec, bg=THEME["bg"])
        bar.pack(fill="x", pady=(0, 4))
        tk.Button(bar, text="清空", font=("Consolas", 9),
                  bg=THEME["bg3"], fg=THEME["text2"], relief="flat",
                  padx=8, cursor="hand2", command=self._clear_log).pack(side="left")
        tk.Button(bar, text="保存日志", font=("Consolas", 9),
                  bg=THEME["bg3"], fg=THEME["text2"], relief="flat",
                  padx=8, cursor="hand2", command=self._save_log).pack(side="left", padx=4)

        self.log_area = scrolledtext.ScrolledText(
            sec, bg=THEME["input_bg"], fg=THEME["text"],
            insertbackground=THEME["text"], relief="flat",
            font=("Consolas", 9), bd=4, state="disabled",
            wrap="word"
        )
        self.log_area.pack(fill="both", expand=True)

        # 日志颜色标签
        self.log_area.tag_config("info",    foreground=THEME["text2"])
        self.log_area.tag_config("ok",      foreground=THEME["success"])
        self.log_area.tag_config("warn",    foreground=THEME["warning"])
        self.log_area.tag_config("err",     foreground=THEME["danger"])
        self.log_area.tag_config("launch",  foreground=THEME["accent"])
        self.log_area.tag_config("time",    foreground=THEME["text3"])

    # ── 辅助构建方法 ─────────────────────────────────────────────────────────

    def _section(self, parent, title, fill=False):
        wrapper = tk.Frame(parent, bg=THEME["bg"])
        if fill:
            wrapper.pack(fill="both", expand=True, pady=(0, 0))
        else:
            wrapper.pack(fill="x", pady=(0, 10))
        tk.Label(wrapper, text=title, font=("Consolas", 10, "bold"),
                 bg=THEME["bg"], fg=THEME["accent"]).pack(anchor="w", pady=(0, 4))
        inner = tk.Frame(wrapper, bg=THEME["bg"],
                         highlightbackground=THEME["border"], highlightthickness=1)
        inner.pack(fill="both" if fill else "x", expand=fill, padx=0)
        inner.configure(pady=8, padx=10)
        return inner

    def _param_row(self, parent, label, varname, mn, mx, default, tip):
        row = tk.Frame(parent, bg=THEME["bg"])
        row.pack(fill="x", pady=3)

        tk.Label(row, text=label, font=("Consolas", 10),
                 bg=THEME["bg"], fg=THEME["text2"],
                 width=22, anchor="w").pack(side="left")

        var = tk.IntVar(value=default)
        setattr(self, varname, var)

        val_lbl = tk.Label(row, textvariable=var, font=("Consolas", 10, "bold"),
                           bg=THEME["bg"], fg=THEME["accent"], width=8, anchor="e")
        val_lbl.pack(side="right")

        slider = tk.Scale(row, from_=mn, to=mx, orient="horizontal",
                          variable=var, showvalue=False,
                          bg=THEME["bg"], fg=THEME["text"], troughcolor=THEME["bg3"],
                          activebackground=THEME["accent"],
                          highlightthickness=0, bd=0,
                          command=lambda v: self._update_cmd_preview())
        slider.pack(side="left", fill="x", expand=True, padx=(6, 4))

        # 直接输入框
        entry = tk.Entry(row, textvariable=var, width=7,
                         bg=THEME["input_bg"], fg=THEME["text"],
                         insertbackground=THEME["text"], relief="flat",
                         font=("Consolas", 10), bd=3, justify="right")
        entry.pack(side="right", padx=(0, 4))
        entry.bind("<Return>", lambda e: self._update_cmd_preview())
        entry.bind("<FocusOut>", lambda e: self._update_cmd_preview())

        ToolTip(slider, tip)
        ToolTip(val_lbl, tip)

    # ── 交互逻辑 ─────────────────────────────────────────────────────────────

    def _try_enable_drop(self, widget):
        """尝试启用 tkinterdnd2 拖放"""
        try:
            import tkinterdnd2
            widget.drop_target_register(tkinterdnd2.DND_FILES)
            widget.dnd_bind("<<Drop>>", self._on_drop)
            self.drop_label.configure(text="📂  拖入 .gguf 文件（或点击选择）\n✅ 拖放已启用")
        except ImportError:
            self.drop_label.configure(
                text="📂  点击此处选择 .gguf 模型文件\n（安装 tkinterdnd2 后可启用拖放）")

    def _on_drop(self, event):
        path = event.data.strip().strip("{}")
        if path.lower().endswith(".gguf"):
            self.model_var.set(path)
            self._log(f"已载入模型: {path}", "ok")
        else:
            self._log(f"⚠ 不是 .gguf 文件: {path}", "warn")

    def _browse_model(self):
        path = filedialog.askopenfilename(
            title="选择 GGUF 模型文件",
            filetypes=[("GGUF 模型", "*.gguf"), ("所有文件", "*.*")]
        )
        if path:
            self.model_var.set(path)
            self._update_cmd_preview()

    def _toggle_advanced(self):
        if self.adv_open.get():
            self.adv_frame.pack_forget()
            self.adv_open.set(False)
            self.adv_toggle_btn.configure(text="▶  高级参数")
        else:
            self.adv_frame.pack(fill="x", pady=(0, 8), before=self.adv_anchor)
            self.adv_open.set(True)
            self.adv_toggle_btn.configure(text="▼  高级参数")

    def _yarn_params(self):
        """当上下文超过训练窗口时，返回需要追加的 YaRN 参数列表，否则返回空列表"""
        ctx = self.ctx_var.get()
        orig = getattr(self, "_yarn_orig_ctx", 32768)
        if ctx <= orig:
            return []
        # ✅ 直接使用浮点数，不取整、不设下限，精确缩放
        scale = ctx / orig
        scale_str = f"{scale:.4f}".rstrip("0").rstrip(".")
        return [
            "--rope-scaling", "yarn",
            "--rope-scale", scale_str,
            "--yarn-orig-ctx", str(orig),
        ]

    def _build_command(self):
        model = self.model_var.get().strip()
        parts = [self.server_path_var.get().strip() or "llama-server"]
        if model:
            parts += ["-m", f'"{model}"']
        parts += ["-ngl", str(self.ngl_var.get())]
        parts += ["-c",   str(self.ctx_var.get())]
        parts += ["--threads", str(self.threads_var.get())]
        parts += ["--host", self.host_var.get().strip() or "0.0.0.0"]
        parts += ["--port", str(self.port_var.get())]

        if hasattr(self, "batch_var") and self.batch_var.get() != 512:
            parts += ["-b", str(self.batch_var.get())]
        if hasattr(self, "ubatch_var") and self.ubatch_var.get() != 512:
            parts += ["-ub", str(self.ubatch_var.get())]
        if hasattr(self, "flash_var") and self.flash_var.get():
            parts.append("--flash-attn")
        if hasattr(self, "mmap_var") and not self.mmap_var.get():
            parts.append("--no-mmap")
        if hasattr(self, "mlock_var") and self.mlock_var.get():
            parts.append("--mlock")
        if hasattr(self, "numa_var") and self.numa_var.get():
            parts.append("--numa")

        # 超过模型原始上下文时自动追加 YaRN 缩放参数
        parts += self._yarn_params()

        return " ".join(parts)

    def _update_cmd_preview(self, *_):
        cmd = self._build_command()
        self.cmd_text.configure(state="normal")
        self.cmd_text.delete("1.0", "end")
        self.cmd_text.insert("1.0", cmd)
        self.cmd_text.configure(state="disabled")

    def _copy_cmd(self):
        self.clipboard_clear()
        self.clipboard_append(self._build_command())
        self._log("命令已复制到剪贴板", "ok")

    # ── 服务器控制 ────────────────────────────────────────────────────────────

    def _build_command_list(self):
        """返回参数列表（用于实际启动，避免 shell 路径缓存问题）"""
        model = self.model_var.get().strip()
        server = self.server_path_var.get().strip() or "llama-server"
        parts = [server]
        if model:
            parts += ["-m", model]
        parts += ["-ngl", str(self.ngl_var.get())]
        parts += ["-c",   str(self.ctx_var.get())]
        parts += ["--threads", str(self.threads_var.get())]
        parts += ["--host", self.host_var.get().strip() or "0.0.0.0"]
        parts += ["--port", str(self.port_var.get())]
        if hasattr(self, "batch_var") and self.batch_var.get() != 512:
            parts += ["-b", str(self.batch_var.get())]
        if hasattr(self, "ubatch_var") and self.ubatch_var.get() != 512:
            parts += ["-ub", str(self.ubatch_var.get())]
        if hasattr(self, "flash_var") and self.flash_var.get():
            parts.append("--flash-attn")
        if hasattr(self, "mmap_var") and not self.mmap_var.get():
            parts.append("--no-mmap")
        if hasattr(self, "mlock_var") and self.mlock_var.get():
            parts.append("--mlock")
        if hasattr(self, "numa_var") and self.numa_var.get():
            parts.append("--numa")
        # 超过模型原始上下文时自动追加 YaRN 缩放参数
        parts += self._yarn_params()
        return parts

    def _start_server(self):
        # 每次启动时重新读取当前界面上的模型路径（修复切换模型后仍用旧路径的问题）
        model = self.model_var.get().strip()
        if not model:
            messagebox.showwarning("缺少模型", "请先选择一个 .gguf 模型文件")
            return
        if not Path(model).exists():
            messagebox.showerror("文件不存在", f"找不到文件:\n{model}")
            return
        if self.process and self.process.poll() is None:
            messagebox.showinfo("已在运行", "服务器已在运行中，请先停止")
            return

        cmd_list = self._build_command_list()
        cmd_display = self._build_command()
        self._log("=" * 60, "time")
        self._log(f"[{datetime.now().strftime('%H:%M:%S')}] 启动命令:", "launch")
        self._log(cmd_display, "launch")
        self._log("=" * 60, "time")

        try:
            # 用列表传参，不经过 shell，避免路径被缓存或转义问题
            self.process = subprocess.Popen(
                cmd_list,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace",
                bufsize=1
            )
        except FileNotFoundError:
            # llama-server 不在 PATH，尝试 shell=True 兜底
            try:
                # 用命令字符串而非列表,shell 会处理路径
                shell_cmd = " ".join(cmd_list)
                self.process = subprocess.Popen(
                    shell_cmd, shell=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True, encoding="utf-8", errors="replace",
                    bufsize=1
                )
            except Exception as e:
                self._log(f"[错误] 无法启动: {e}", "err")
                return
        except Exception as e:
            self._log(f"[错误] 无法启动: {e}", "err")
            return

        self._set_running(True)
        t = threading.Thread(target=self._read_output, daemon=True)
        t.start()
        t2 = threading.Thread(target=self._watch_process, daemon=True)
        t2.start()

    def _stop_server(self):
        if self.process and self.process.poll() is None:
            self._log("[系统] 正在停止服务器…", "warn")
            try:
                self.process.terminate()
                self.process.wait(timeout=5)
            except Exception:
                try:
                    self.process.kill()
                except Exception as e:
                    self._log(f"[警告] 强制终止失败: {e}", "warn")
        self._set_running(False)

    def _read_output(self):
        if not self.process:
            return
        for line in self.process.stdout:
            line = line.rstrip()
            if not line:
                continue
            tag = "info"
            ll = line.lower()
            if any(k in ll for k in ["error", "failed", "fatal"]):
                tag = "err"
            elif any(k in ll for k in ["warning", "warn"]):
                tag = "warn"
            elif any(k in ll for k in ["loaded", "ready", "listening", "llm_load"]):
                tag = "ok"
            try:
                self.after(0, self._log, line, tag)
            except RuntimeError:
                break

    def _watch_process(self):
        if self.process:
            self.process.wait()
            self.after(0, self._on_process_exit)

    def _on_process_exit(self):
        if self.process:
            rc = self.process.returncode
            self._log(f"[系统] 服务器已退出，返回码: {rc}", "warn" if rc else "ok")
        self._set_running(False)

    def _set_running(self, running: bool):
        if running:
            self.start_btn.configure(state="disabled", bg=THEME["bg3"], fg=THEME["text3"])
            self.stop_btn.configure(state="normal", bg=THEME["btn_stop"], fg="white")
            self.status_dot.configure(fg=THEME["success"])
            self.status_label.configure(text="运行中", fg=THEME["success"])
        else:
            self.start_btn.configure(state="normal", bg=THEME["btn"], fg="white")
            self.stop_btn.configure(state="disabled", bg=THEME["bg3"], fg=THEME["text3"])
            self.status_dot.configure(fg=THEME["text3"])
            self.status_label.configure(text="已停止", fg=THEME["text2"])

    # ── 日志 ─────────────────────────────────────────────────────────────────

    def _log(self, text, tag="info"):
        self.log_area.configure(state="normal")
        self.log_area.insert("end", text + "\n", tag)
        self.log_area.see("end")
        self.log_area.configure(state="disabled")

    def _clear_log(self):
        self.log_area.configure(state="normal")
        self.log_area.delete("1.0", "end")
        self.log_area.configure(state="disabled")

    def _save_log(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".txt",
            filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")],
            initialfile=f"llama_log_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        )
        if path:
            content = self.log_area.get("1.0", "end")
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
            self._log(f"日志已保存: {path}", "ok")

    # ── 状态持久化 ────────────────────────────────────────────────────────────

    def _load_last_state(self):
        self.ngl_var.set(self.cfg.get("ngl", 99))
        self.threads_var.set(self.cfg.get("threads", 8))
        self.host_var.set(self.cfg.get("host", "0.0.0.0"))
        self.port_var.set(self.cfg.get("port", 8081))

        # 恢复上下文长度（对齐到最近的档位）
        saved_ctx = self.cfg.get("ctx_size", 32768)
        steps = self._ctx_steps
        best_idx = min(range(len(steps)), key=lambda i: abs(steps[i] - saved_ctx))
        actual_ctx = steps[best_idx]
        self.ctx_idx_var.set(best_idx)
        self.ctx_var.set(actual_ctx)
        k = actual_ctx / 1024
        self.ctx_k_label.configure(text=f"{int(k)}K" if k == int(k) else f"{k:.1f}K")
        self.ctx_entry_var.set(str(actual_ctx))

        if self.cfg.get("last_model"):
            self.model_var.set(self.cfg["last_model"])

        # 恢复模型原始上下文选择
        saved_orig = self.cfg.get("yarn_orig_ctx", 32768)
        if hasattr(self, "_orig_ctx_values"):
            best_orig = min(range(len(self._orig_ctx_values)),
                            key=lambda i: abs(self._orig_ctx_values[i] - saved_orig))
            self.orig_ctx_combo.current(best_orig)
            self._yarn_orig_ctx = self._orig_ctx_values[best_orig]

        # 刷新 YaRN 提示以匹配恢复的上下文长度
        def _ctx_to_k(val):
            k = val / 1024
            return f"{int(k)}K" if k == int(k) else f"{k:.1f}K"

        def _yarn_info(ctx):
            orig = self._yarn_orig_ctx
            if ctx <= orig:
                return False, 1.0, ""
            scale = ctx / orig
            scale_str = f"{scale:.4f}".rstrip("0").rstrip(".")
            return True, scale, (
                f"⚡ 已自动启用 YaRN 缩放  --rope-scaling yarn  "
                f"--rope-scale {scale_str}  --yarn-orig-ctx {orig}"
            )

        needs_yarn, scale, tip_text = _yarn_info(actual_ctx)
        if needs_yarn:
            self.yarn_hint_label.configure(text=tip_text, fg=THEME["warning"])
        else:
            orig_k = _ctx_to_k(self._yarn_orig_ctx)
            self.yarn_hint_label.configure(
                text=f"✔ 原生上下文范围（≤ {orig_k}），无需 YaRN 缩放",
                fg=THEME["text3"])

        self._update_cmd_preview()
        self._log("🦙 LlamaCraft Launcher 已就绪", "ok")
        self._log("请选择模型文件，调整参数后点击「启动服务器」", "info")

    def _on_close(self):
        if self.process and self.process.poll() is None:
            if not messagebox.askyesno("确认退出", "服务器仍在运行，确认退出并停止？"):
                return
            self._stop_server()

        self.cfg["ngl"] = self.ngl_var.get()
        self.cfg["ctx_size"] = self.ctx_var.get()
        self.cfg["threads"] = self.threads_var.get()
        self.cfg["host"] = self.host_var.get()
        self.cfg["port"] = self.port_var.get()
        self.cfg["last_model"] = self.model_var.get()
        self.cfg["llama_server_path"] = self.server_path_var.get()
        self.cfg["yarn_orig_ctx"] = getattr(self, "_yarn_orig_ctx", 32768)
        save_config(self.cfg)
        self.destroy()


# ── 入口 ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    try:
        import tkinter.simpledialog
    except ImportError:
        pass

    app = LlamaLauncher()
    app.mainloop()
