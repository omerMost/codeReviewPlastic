import json
import os
import queue
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
import traceback
import webbrowser
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk


def get_app_base_dir():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def get_resource_base_dir():
    bundle_dir = getattr(sys, "_MEIPASS", None)
    if bundle_dir:
        return Path(bundle_dir)
    return get_app_base_dir()


APP_VERSION = "v2026.05.24"
APP_TITLE = f"Plastic AI Review {APP_VERSION}"

APP_BASE_DIR = get_app_base_dir()
RESOURCE_BASE_DIR = get_resource_base_dir()
CONFIG_PATH = APP_BASE_DIR / "plastic_tool_config.json"
LOGO_PATH = RESOURCE_BASE_DIR / "image.png"
IGNORED_FOLDERS = {".plastic", ".git", "obj", "bin"}
APP_BG = "#f5f7fb"
SURFACE_BG = "#ffffff"
BORDER_COLOR = "#d8dee9"
TEXT_COLOR = "#172033"
MUTED_TEXT = "#5f6b7a"
PRIMARY_COLOR = "#165dff"
PRIMARY_DARK = "#0f47c8"
DANGER_COLOR = "#b42318"
SUCCESS_COLOR = "#177245"
WARNING_COLOR = "#b54708"
INPUT_BG = "#fbfcff"
OUTPUT_BG = "#161a22"
OUTPUT_FG = "#d7dde8"
CODEX_MODEL = "gpt-5.5"
CODEX_REASONING_EFFORT = "xhigh"
GEMINI_MODEL = "gemini-2.5-pro"

AI_TOOL_CONFIGS = {
    "Claude": {
        "exe": "claude",
        "windows_exe": r"node_modules\@anthropic-ai\claude-code\bin\claude.exe",
        "args": [
            "-p",
            "--permission-mode", "bypassPermissions",
            "--no-session-persistence",
            "--output-format", "stream-json",
            "--verbose",
        ],
        "add_dir_arg": "--add-dir",
        "prompt_from_stdin": True,
        "no_task_arg": True,
        "output_format": "stream-json",
    },
    "Codex": {
        "exe": "codex",
        "windows_node_script": r"node_modules\@openai\codex\bin\codex.js",
        "args": [
            "-m", CODEX_MODEL,
            "-c", f"model_reasoning_effort={CODEX_REASONING_EFFORT}",
            "-c", "features.powershell_utf8=false",
            "exec",
            "--ignore-user-config",
            "--full-auto",
            "--skip-git-repo-check",
            "--color", "never",
        ],
        "repo_arg": "-C",
        "add_dir_arg": "--add-dir",
        "final_output_arg": "--output-last-message",
        "prompt_from_stdin": True,
        "output_format": "text",
    },
    "Gemini": {
        "exe": "gemini",
        "windows_node_script": r"node_modules\@google\gemini-cli\bundle\gemini.js",
        "windows_node_args": ["--no-warnings=DEP0040"],
        "args": [
            "--yolo",
            "--skip-trust",
            "-m", GEMINI_MODEL,
            "--output-format", "text",
            "--prompt", "",
        ],
        "add_dir_arg": "--include-directories",
        "prompt_from_stdin": True,
        "no_task_arg": True,
        "output_format": "text",
    },
}


class RunCanceled(Exception):
    pass


class FilterableDropdown(tk.Frame):
    def __init__(self, parent, width=60):
        super().__init__(parent, bg=SURFACE_BG)
        self.full_values = []
        self.filtered_values = []
        self.selection_callbacks = []
        self.is_open = False

        self.entry = tk.Entry(
            self,
            width=width,
            bg=INPUT_BG,
            fg=TEXT_COLOR,
            relief="solid",
            bd=1,
            highlightthickness=1,
            highlightbackground=BORDER_COLOR,
            highlightcolor=PRIMARY_COLOR,
            insertbackground=TEXT_COLOR,
        )
        self.entry.pack(side="left", fill="x", expand=True)
        self.button = tk.Button(
            self,
            text="v",
            width=2,
            command=self.toggle_dropdown,
            padx=0,
            pady=0,
            takefocus=False,
            bg="#eef2f8",
            fg=TEXT_COLOR,
            relief="flat",
            activebackground="#dfe6f0",
            activeforeground=TEXT_COLOR,
            cursor="hand2",
        )
        self.button.pack(side="right")

        self.popup = None
        self.listbox = None
        self.scrollbar = None

        self.entry.bind("<KeyRelease>", self.on_key_release, add="+")
        self.entry.bind("<Down>", self.on_down_key, add="+")
        self.entry.bind("<Up>", self.on_up_key, add="+")
        self.entry.bind("<Return>", self.on_return_key, add="+")
        self.entry.bind("<Tab>", self.on_tab_key, add="+")
        self.entry.bind("<Escape>", self.on_escape_key, add="+")
        self.winfo_toplevel().bind("<ButtonPress-1>", self.on_global_click, add="+")

    def create_popup(self):
        if self.popup is not None:
            return

        self.popup = tk.Toplevel(self)
        self.popup.withdraw()
        self.popup.overrideredirect(True)
        self.popup.transient(self.winfo_toplevel())

        popup_frame = tk.Frame(self.popup, borderwidth=1, relief="solid", bg=SURFACE_BG)
        popup_frame.pack(fill="both", expand=True)

        self.listbox = tk.Listbox(
            popup_frame,
            exportselection=False,
            activestyle="none",
            bg=SURFACE_BG,
            fg=TEXT_COLOR,
            selectbackground=PRIMARY_COLOR,
            selectforeground="white",
            relief="flat",
        )
        self.listbox.pack(side="left", fill="both", expand=True)

        self.scrollbar = tk.Scrollbar(popup_frame, orient="vertical", command=self.listbox.yview)
        self.scrollbar.pack(side="right", fill="y")
        self.listbox.configure(yscrollcommand=self.scrollbar.set)

        self.listbox.bind("<ButtonRelease-1>", self.on_listbox_click, add="+")
        self.listbox.bind("<Double-Button-1>", self.on_listbox_click, add="+")

    def bind_selected(self, callback):
        self.selection_callbacks.append(callback)

    def get(self):
        return self.entry.get().strip()

    def set(self, value):
        self.entry.delete(0, tk.END)
        self.entry.insert(0, value)

    def set_values(self, values):
        self.full_values = [value for value in values if value]
        self.apply_filter()

    def clear(self):
        self.entry.delete(0, tk.END)
        self.filtered_values = list(self.full_values)
        self.close_dropdown()

    def set_enabled(self, enabled):
        state = "normal" if enabled else "disabled"
        self.entry.configure(state=state)
        self.button.configure(state=state)
        if not enabled:
            self.close_dropdown()

    def toggle_dropdown(self):
        if self.is_open:
            self.close_dropdown()
        else:
            self.open_dropdown()

    def on_key_release(self, event):
        if event.keysym in {
            "Up",
            "Down",
            "Left",
            "Right",
            "Home",
            "End",
            "Prior",
            "Next",
            "Return",
            "KP_Enter",
            "Tab",
            "Escape",
            "Shift_L",
            "Shift_R",
            "Control_L",
            "Control_R",
            "Alt_L",
            "Alt_R",
        }:
            return

        self.apply_filter()
        self.open_dropdown()

    def on_down_key(self, event):
        if not self.is_open:
            self.open_dropdown()
        self.move_selection(1)
        return "break"

    def on_up_key(self, event):
        if not self.is_open:
            self.open_dropdown()
        self.move_selection(-1)
        return "break"

    def on_return_key(self, event):
        if self.is_open:
            self.choose_active()
            return "break"

    def on_tab_key(self, event):
        if self.is_open:
            self.choose_active()
        next_widget = self.entry.tk_focusNext()
        if next_widget is not None:
            next_widget.focus_set()
        return "break"

    def on_escape_key(self, event):
        self.close_dropdown()
        return "break"

    def on_listbox_click(self, event):
        self.choose_active()
        return "break"

    def on_global_click(self, event):
        if not self.is_open:
            return

        widget_path = str(event.widget)
        popup_path = str(self.popup) if self.popup is not None else ""
        if widget_path.startswith(str(self)) or (popup_path and widget_path.startswith(popup_path)):
            return

        self.close_dropdown()

    def apply_filter(self):
        search_text = self.get().lower()
        if search_text:
            self.filtered_values = [value for value in self.full_values if search_text in value.lower()]
        else:
            self.filtered_values = list(self.full_values)
        self.refresh_listbox()

    def refresh_listbox(self):
        if self.listbox is None:
            return

        self.listbox.delete(0, tk.END)
        for value in self.filtered_values:
            self.listbox.insert(tk.END, value)

        visible_rows = min(max(len(self.filtered_values), 1), 12)
        self.listbox.configure(height=visible_rows)

        if self.filtered_values:
            self.listbox.selection_clear(0, tk.END)
            self.listbox.selection_set(0)
            self.listbox.activate(0)
            self.listbox.see(0)

    def open_dropdown(self):
        self.create_popup()
        self.apply_filter()
        self.popup.update_idletasks()

        width = max(self.winfo_width(), 200)
        x = self.winfo_rootx()
        y = self.winfo_rooty() + self.winfo_height()

        self.popup.geometry(f"{width}x{self.popup.winfo_reqheight()}+{x}+{y}")
        self.popup.deiconify()
        self.popup.lift()
        self.is_open = True
        self.entry.focus_set()
        self.entry.icursor(tk.END)

    def close_dropdown(self):
        if self.popup is not None:
            self.popup.withdraw()
        self.is_open = False

    def move_selection(self, delta):
        if self.listbox is None or self.listbox.size() == 0:
            return

        current_selection = self.listbox.curselection()
        current_index = current_selection[0] if current_selection else 0
        next_index = max(0, min(self.listbox.size() - 1, current_index + delta))

        self.listbox.selection_clear(0, tk.END)
        self.listbox.selection_set(next_index)
        self.listbox.activate(next_index)
        self.listbox.see(next_index)

    def choose_active(self):
        if self.listbox is None or self.listbox.size() == 0:
            self.close_dropdown()
            return

        selection = self.listbox.curselection()
        index = selection[0] if selection else 0
        value = self.listbox.get(index)
        self.set(value)
        self.close_dropdown()
        for callback in self.selection_callbacks:
            callback()


class PlasticAIReviewTool:
    def apply_theme(self):
        self.root.configure(bg=APP_BG)
        self.root.option_add("*Font", "{Segoe UI} 10")
        self.root.option_add("*Label.Background", SURFACE_BG)
        self.root.option_add("*Label.Foreground", TEXT_COLOR)
        self.root.option_add("*Checkbutton.Background", SURFACE_BG)
        self.root.option_add("*Checkbutton.Foreground", TEXT_COLOR)
        self.root.option_add("*Entry.Font", "{Segoe UI} 10")
        self.root.option_add("*Text.Font", "{Segoe UI} 10")

        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "TProgressbar",
            troughcolor="#e7ebf2",
            background=PRIMARY_COLOR,
            bordercolor="#e7ebf2",
            lightcolor=PRIMARY_COLOR,
            darkcolor=PRIMARY_DARK,
        )

    def section_options(self):
        return {
            "padx": 14,
            "pady": 10,
            "bg": SURFACE_BG,
            "fg": TEXT_COLOR,
            "font": ("Segoe UI", 9, "bold"),
            "bd": 1,
            "relief": "solid",
        }

    def make_button(self, parent, text, command, kind="secondary"):
        if kind == "primary":
            bg = PRIMARY_COLOR
            active_bg = PRIMARY_DARK
            fg = "white"
        elif kind == "danger":
            bg = DANGER_COLOR
            active_bg = "#8f1d14"
            fg = "white"
        else:
            bg = "#eef2f8"
            active_bg = "#dfe6f0"
            fg = TEXT_COLOR

        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            activebackground=active_bg,
            activeforeground=fg,
            relief="flat",
            bd=0,
            padx=14,
            pady=8,
            cursor="hand2",
            font=("Segoe UI", 10, "bold" if kind in {"primary", "danger"} else "normal"),
        )

    def make_entry(self, parent):
        return tk.Entry(
            parent,
            bg=INPUT_BG,
            fg=TEXT_COLOR,
            relief="solid",
            bd=1,
            highlightthickness=1,
            highlightbackground=BORDER_COLOR,
            highlightcolor=PRIMARY_COLOR,
            insertbackground=TEXT_COLOR,
        )

    def __init__(self, root):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("900x920")
        self.root.minsize(820, 720)
        self.root.resizable(True, True)
        self.apply_theme()

        self.config = self.load_config()
        self.progress_var = tk.DoubleVar(value=0)
        self.status_var = tk.StringVar(value="Select a Plastic workspace to begin.")
        self.logo_image = None
        self.logo_icon = None
        self.ai_tool_vars = {}
        self.ai_tool_checkboxes = []
        self.keep_repo_copy_var = tk.BooleanVar(value=bool(self.config.get("keep_repo_copy_after_review", False)))
        self.keep_repo_copy_checkbox = None
        self.tool_text_widgets = {}
        self.tool_stop_buttons = {}
        self.tool_cancel_events = {}
        self.output_container = None
        self.cancel_event = threading.Event()
        self.current_processes = {}
        self.process_lock = threading.Lock()
        self.requirement_labels = {}
        self.requirements = {}
        self.requirements_frame = None
        self.btn_refresh_requirements = None
        self.btn_install_git = None
        self.btn_open_git_download = None
        self.install_status_var = tk.StringVar(value="")
        self.install_in_progress = False

        self.setup_branding()
        self.setup_requirements_section(root)

        frame_ws = tk.LabelFrame(root, text=" 1. Workspace ", **self.section_options())
        frame_ws.pack(fill="x", padx=20, pady=10)
        self.path_entry = self.make_entry(frame_ws)
        self.path_entry.pack(side="left", fill="x", expand=True)
        self.btn_browse = self.make_button(frame_ws, "Browse...", self.browse_folder)
        self.btn_browse.pack(side="right", padx=5)

        self.frame_start = tk.LabelFrame(root, text=" 2. Start Point ", **self.section_options())
        self.frame_start.pack(fill="x", padx=20, pady=5)
        self.branch_a = FilterableDropdown(self.frame_start, width=60)
        self.branch_a.pack(fill="x", pady=2)
        self.cs_a = FilterableDropdown(self.frame_start, width=60)
        self.cs_a.pack(fill="x", pady=2)

        self.frame_end = tk.LabelFrame(root, text=" 3. End Point ", **self.section_options())
        self.frame_end.pack(fill="x", padx=20, pady=5)
        self.branch_b = FilterableDropdown(self.frame_end, width=60)
        self.branch_b.pack(fill="x", pady=2)
        self.cs_b = FilterableDropdown(self.frame_end, width=60)
        self.cs_b.pack(fill="x", pady=2)

        self.frame_notes = tk.LabelFrame(root, text=" 4. Review Notes ", **self.section_options())
        self.frame_notes.pack(fill="both", padx=20, pady=8)
        self.notes_text = tk.Text(
            self.frame_notes,
            height=5,
            wrap="word",
            bg=INPUT_BG,
            fg=TEXT_COLOR,
            relief="solid",
            bd=1,
            highlightthickness=1,
            highlightbackground=BORDER_COLOR,
            highlightcolor=PRIMARY_COLOR,
            insertbackground=TEXT_COLOR,
        )
        self.notes_text.pack(fill="both", expand=True)

        self.branch_a.bind_selected(lambda: self.load_cs(self.branch_a, self.cs_a))
        self.branch_b.bind_selected(lambda: self.load_cs(self.branch_b, self.cs_b))

        self.setup_ai_tools_section(root)

        run_buttons = tk.Frame(root, bg=APP_BG)
        run_buttons.pack(pady=(16, 10))

        self.btn_generate = self.make_button(run_buttons, "RUN AI CODE REVIEW", self.generate_files, kind="primary")
        self.btn_generate.pack(side="left", padx=(0, 8))

        self.btn_cancel = self.make_button(run_buttons, "CANCEL RUN", self.cancel_run, kind="danger")
        self.btn_cancel.configure(state="disabled")
        self.btn_cancel.pack(side="left")

        self.progress = ttk.Progressbar(
            root,
            orient="horizontal",
            mode="determinate",
            maximum=100,
            variable=self.progress_var,
        )
        self.progress.pack(fill="x", padx=20)

        self.status_label = tk.Label(root, textvariable=self.status_var, anchor="w", justify="left", bg=APP_BG, fg=MUTED_TEXT)
        self.status_label.pack(fill="x", padx=20, pady=(8, 0))

        output_frame = tk.LabelFrame(root, text=" Review Output ", **self.section_options())
        output_frame.pack(fill="both", expand=True, padx=20, pady=(8, 12))
        self.output_container = tk.Frame(output_frame, bg=SURFACE_BG)
        self.output_container.pack(fill="both", expand=True)
        placeholder = tk.Label(
            self.output_container,
            text="No review in progress.",
            fg=MUTED_TEXT,
            bg=SURFACE_BG,
        )
        placeholder.place(relx=0.5, rely=0.5, anchor="center")
        self._output_placeholder = placeholder

        self.restore_last_workspace()

    def setup_branding(self):
        header_frame = tk.Frame(self.root, bg=APP_BG)
        header_frame.pack(fill="x", padx=20, pady=(16, 4))
        self.header_frame = header_frame

        text_frame = tk.Frame(header_frame, bg=APP_BG)
        text_frame.pack(side="left", fill="x", expand=True)
        tk.Label(text_frame, text=APP_TITLE, font=("Segoe UI", 18, "bold"), bg=APP_BG, fg=TEXT_COLOR).pack(anchor="w")
        tk.Label(
            text_frame,
            text="Generate Plastic SCM review packages and run AI agents with repo context.",
            bg=APP_BG,
            fg=MUTED_TEXT,
        ).pack(anchor="w", pady=(2, 0))

        if not LOGO_PATH.is_file():
            return

        try:
            raw_logo = tk.PhotoImage(file=str(LOGO_PATH))
        except tk.TclError:
            return

        display_scale = max(1, max((raw_logo.width() + 159) // 160, (raw_logo.height() + 79) // 80))
        icon_scale = max(1, max((raw_logo.width() + 63) // 64, (raw_logo.height() + 63) // 64))

        self.logo_image = raw_logo.subsample(display_scale, display_scale)
        self.logo_icon = raw_logo.subsample(icon_scale, icon_scale)

        logo_label = tk.Label(header_frame, image=self.logo_image, bg=APP_BG)
        logo_label.pack(side="right")
        self.root.iconphoto(True, self.logo_icon)

    def detect_ai_tools(self):
        return {name: shutil.which(cfg["exe"]) is not None for name, cfg in AI_TOOL_CONFIGS.items()}

    def setup_requirements_section(self, root):
        frame = tk.LabelFrame(root, text=" Setup Attention Required ", **self.section_options())
        frame.pack(fill="x", padx=20, pady=8)
        self.requirements_frame = frame

        tk.Label(
            frame,
            text="The app needs Plastic CLI and a diff tool before it can generate review packages.",
            wraplength=680,
            justify="left",
            fg=MUTED_TEXT,
            bg=SURFACE_BG,
        ).grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 6))

        rows = [
            ("cm", "Plastic CLI"),
            ("diff", "Diff tool"),
            ("rg", "Ripgrep"),
        ]
        for row_index, (key, label_text) in enumerate(rows, start=1):
            tk.Label(frame, text=f"{label_text}:", bg=SURFACE_BG, fg=TEXT_COLOR).grid(row=row_index, column=0, sticky="w", padx=(0, 8))
            value = tk.Label(frame, text="checking...", anchor="w", bg=SURFACE_BG)
            value.grid(row=row_index, column=1, sticky="ew")
            self.requirement_labels[key] = value

        button_frame = tk.Frame(frame, bg=SURFACE_BG)
        button_frame.grid(row=1, column=2, rowspan=3, sticky="e", padx=(12, 0))
        self.btn_refresh_requirements = self.make_button(button_frame, "Refresh", self.refresh_requirements)
        self.btn_refresh_requirements.pack(side="left", padx=(0, 6))
        self.btn_install_git = self.make_button(button_frame, "Install Git", self.install_git_with_winget)
        self.btn_install_git.pack(side="left", padx=(0, 6))
        self.btn_open_git_download = self.make_button(button_frame, "Git Download", self.open_git_download_page)
        self.btn_open_git_download.pack(side="left")

        status = tk.Label(frame, textvariable=self.install_status_var, anchor="w", fg=MUTED_TEXT, bg=SURFACE_BG)
        status.grid(row=4, column=0, columnspan=4, sticky="ew", pady=(6, 0))

        frame.columnconfigure(1, weight=1)
        self.refresh_requirements()

    def refresh_requirements(self):
        self.requirements = self.check_requirements()
        cm_path = self.requirements.get("cm_path")
        diff_path = self.requirements.get("diff_path")
        diff_source = self.requirements.get("diff_source")
        rg_path = self.requirements.get("rg_path")

        self.set_requirement_status("cm", bool(cm_path), f"found: {cm_path}" if cm_path else "missing - install Plastic SCM CLI and add `cm` to PATH")
        if diff_path:
            self.set_requirement_status("diff", True, f"found ({diff_source}): {diff_path}")
        else:
            self.set_requirement_status("diff", False, "missing - install Git for Windows or rebuild with bundled diff.exe")
        self.set_requirement_status("rg", bool(rg_path), f"found: {rg_path}" if rg_path else "missing - recommended for faster Claude/Gemini repo searches")

        has_diff = bool(diff_path)
        has_winget = bool(self.requirements.get("winget_path"))
        install_state = "normal" if (not has_diff and has_winget and not self.install_in_progress) else "disabled"
        download_state = "normal" if not has_diff and not self.install_in_progress else "disabled"
        refresh_state = "disabled" if self.install_in_progress else "normal"
        if self.btn_install_git:
            self.btn_install_git.configure(state=install_state)
        if self.btn_open_git_download:
            self.btn_open_git_download.configure(state=download_state)
        if self.btn_refresh_requirements:
            self.btn_refresh_requirements.configure(state=refresh_state)

        required_ready = bool(cm_path and diff_path)
        if self.requirements_frame:
            if required_ready and not self.install_in_progress:
                self.requirements_frame.pack_forget()
            elif not self.requirements_frame.winfo_ismapped():
                pack_options = {"fill": "x", "padx": 20, "pady": 8}
                header_frame = getattr(self, "header_frame", None)
                if header_frame is not None:
                    pack_options["after"] = header_frame
                self.requirements_frame.pack(**pack_options)

    def set_requirement_status(self, key, ok, text):
        label = self.requirement_labels.get(key)
        if not label:
            return
        label.configure(text=text, fg=SUCCESS_COLOR if ok else DANGER_COLOR)

    def check_requirements(self):
        diff_path, diff_source = self.get_diff_tool_info()
        return {
            "cm_path": shutil.which("cm"),
            "diff_path": diff_path,
            "diff_source": diff_source,
            "rg_path": shutil.which("rg"),
            "winget_path": shutil.which("winget"),
        }

    def preflight_requirements(self):
        self.refresh_requirements()

        if not self.requirements.get("cm_path"):
            messagebox.showerror(
                "Plastic CLI Missing",
                "The Plastic SCM command line tool `cm` was not found.\n\n"
                "Install Plastic SCM or add its client folder to PATH before running a review.",
            )
            return False

        if self.requirements.get("diff_path"):
            if not self.requirements.get("rg_path"):
                messagebox.showwarning(
                    "Ripgrep Recommended",
                    "`rg` was not found. The review can still run, but Claude/Gemini may search the repo more slowly.\n\n"
                    "Install ripgrep later for better agent performance.",
                )
            return True

        action = self.show_missing_diff_dialog()
        if action == "install":
            self.install_git_with_winget()
        elif action == "download":
            self.open_git_download_page()
        return False

    def show_missing_diff_dialog(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Diff Tool Missing")
        dialog.transient(self.root)
        dialog.resizable(False, False)
        result = {"action": "cancel"}

        dialog.configure(bg=APP_BG)
        body = tk.Frame(dialog, padx=18, pady=14, bg=SURFACE_BG)
        body.pack(fill="both", expand=True)
        tk.Label(
            body,
            text=(
                "Git for Windows is recommended.\n\n"
                "Plastic needs a diff tool to generate the review patch. Installing Git provides diff.exe "
                "and gives the AI agents the best review context.\n\n"
                "The app can install Git with winget, or open the Git download page."
            ),
            justify="left",
            wraplength=460,
            bg=SURFACE_BG,
            fg=TEXT_COLOR,
        ).pack(anchor="w")

        buttons = tk.Frame(body, bg=SURFACE_BG)
        buttons.pack(fill="x", pady=(14, 0))

        def choose(action):
            result["action"] = action
            dialog.destroy()

        install_state = "normal" if self.requirements.get("winget_path") else "disabled"
        install_button = self.make_button(buttons, "Install Git", lambda: choose("install"), kind="primary")
        install_button.configure(state=install_state)
        install_button.pack(side="left", padx=(0, 8))
        self.make_button(buttons, "Open Download Page", lambda: choose("download")).pack(side="left", padx=(0, 8))
        self.make_button(buttons, "Cancel", lambda: choose("cancel")).pack(side="right")

        dialog.update_idletasks()
        x = self.root.winfo_rootx() + max((self.root.winfo_width() - dialog.winfo_reqwidth()) // 2, 0)
        y = self.root.winfo_rooty() + max((self.root.winfo_height() - dialog.winfo_reqheight()) // 2, 0)
        dialog.geometry(f"+{x}+{y}")
        dialog.grab_set()
        self.root.wait_window(dialog)
        return result["action"]

    def open_git_download_page(self):
        webbrowser.open("https://git-scm.com/download/win")

    def install_git_with_winget(self):
        if self.install_in_progress:
            return

        winget_path = self.requirements.get("winget_path") or shutil.which("winget")
        if not winget_path:
            messagebox.showerror(
                "winget Missing",
                "Windows Package Manager (`winget`) was not found.\n\n"
                "Open the Git download page and install Git manually.",
            )
            return

        command = [
            winget_path,
            "install",
            "--id", "Git.Git",
            "-e",
            "--source", "winget",
            "--accept-package-agreements",
            "--accept-source-agreements",
        ]
        command_text = self.format_command_for_display(command)
        if not messagebox.askyesno(
            "Install Git for Windows",
            f"The app will run this command:\n\n{command_text}\n\nContinue?",
        ):
            return

        self.install_in_progress = True
        self.install_status_var.set("Installing Git for Windows...")
        self.refresh_requirements()

        worker = threading.Thread(target=self.run_git_installer, args=(command,), daemon=True)
        worker.start()

    def run_git_installer(self, command):
        exit_code = None
        last_line = ""
        try:
            proc = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                **self.subprocess_ui_kwargs(),
            )
            for line in proc.stdout:
                clean_line = line.strip()
                if clean_line:
                    last_line = self.shorten_text(clean_line, 180)
                    self.root.after(0, lambda text=last_line: self.install_status_var.set(f"Installing Git: {text}"))
            exit_code = proc.wait()
        except OSError as exc:
            last_line = str(exc)
            exit_code = -1

        self.root.after(0, lambda code=exit_code, detail=last_line: self.finish_git_install(code, detail))

    def finish_git_install(self, exit_code, detail):
        self.install_in_progress = False
        self.refresh_requirements()
        if exit_code == 0 and self.requirements.get("diff_path"):
            self.install_status_var.set("Git installed. Diff tool is available.")
            messagebox.showinfo("Git Installed", "Git for Windows is installed and diff.exe is available.")
        elif exit_code == 0:
            self.install_status_var.set("Git installer finished, but diff.exe was not found yet.")
            messagebox.showwarning(
                "Git Install Finished",
                "The Git installer finished, but diff.exe was not found yet.\n\n"
                "If installation just completed, restart the app or use Refresh after a moment.",
            )
        else:
            self.install_status_var.set(f"Git install failed or was canceled. Exit code: {exit_code}")
            messagebox.showerror(
                "Git Install Failed",
                f"Git installation did not complete successfully.\n\nExit code: {exit_code}\n{detail}",
            )

    def setup_output_panel(self, tool_names):
        self._output_placeholder.place_forget()
        for child in self.output_container.winfo_children():
            if child is not self._output_placeholder:
                child.destroy()
        self.tool_text_widgets.clear()
        self.tool_stop_buttons.clear()

        for col in range(3):
            self.output_container.columnconfigure(col, weight=0, uniform="")
        for row in range(3):
            self.output_container.rowconfigure(row, weight=0, uniform="")

        columns = max(1, min(len(tool_names), 3))
        for col in range(columns):
            self.output_container.columnconfigure(col, weight=1, uniform="ai_output")
        rows = max(1, (len(tool_names) + columns - 1) // columns)
        for row in range(rows):
            self.output_container.rowconfigure(row, weight=1, uniform="ai_output")

        for index, tool_name in enumerate(tool_names):
            row = index // columns
            col = index % columns

            frame = tk.LabelFrame(
                self.output_container,
                text=f" {tool_name} ",
                padx=2,
                pady=2,
                bg=OUTPUT_BG,
                fg=OUTPUT_FG,
                bd=1,
                relief="solid",
            )
            frame.grid(row=row, column=col, sticky="nsew", padx=3, pady=3)
            frame.rowconfigure(1, weight=1)
            frame.columnconfigure(0, weight=1)

            header = tk.Frame(frame, bg=OUTPUT_BG)
            header.grid(row=0, column=0, columnspan=2, sticky="ew", padx=2, pady=(0, 2))
            header.columnconfigure(0, weight=1)
            tk.Label(
                header,
                text=tool_name,
                bg=OUTPUT_BG,
                fg=OUTPUT_FG,
                font=("Segoe UI", 9, "bold"),
            ).grid(row=0, column=0, sticky="w")
            stop_button = tk.Button(
                header,
                text="Stop",
                command=lambda tn=tool_name: self.cancel_tool_run(tn),
                bg="#3a4150",
                fg=OUTPUT_FG,
                activebackground=DANGER_COLOR,
                activeforeground="white",
                relief="flat",
                bd=0,
                padx=8,
                pady=2,
                cursor="hand2",
                state="disabled",
                font=("Segoe UI", 8, "bold"),
            )
            stop_button.grid(row=0, column=1, sticky="e")

            text = tk.Text(
                frame, wrap="word", state="disabled",
                bg=OUTPUT_BG, fg=OUTPUT_FG,
                font=("Consolas", 9), relief="flat",
                insertbackground=OUTPUT_FG,
            )
            sb = tk.Scrollbar(frame, orient="vertical", command=text.yview)
            text.configure(yscrollcommand=sb.set)
            text.grid(row=1, column=0, sticky="nsew")
            sb.grid(row=1, column=1, sticky="ns")

            self.tool_text_widgets[tool_name] = text
            self.tool_stop_buttons[tool_name] = stop_button

        if not tool_names:
            self._output_placeholder.place(relx=0.5, rely=0.5, anchor="center")

    def append_to_tool(self, tool_name, text):
        widget = self.tool_text_widgets.get(tool_name)
        if not widget:
            return
        widget.configure(state="normal")
        widget.insert(tk.END, text)
        widget.see(tk.END)
        widget.configure(state="disabled")

    def append_to_selected_tools(self, tool_names, text):
        for tool_name in tool_names:
            self.root.after(0, lambda tn=tool_name, t=text: self.append_to_tool(tn, t))

    def append_to_open_tools(self, text):
        for tool_name in list(self.tool_text_widgets):
            self.root.after(0, lambda tn=tool_name, t=text: self.append_to_tool(tn, t))

    def set_tool_stop_enabled(self, tool_name, enabled):
        button = self.tool_stop_buttons.get(tool_name)
        if button:
            button.configure(state="normal" if enabled else "disabled")

    def cancel_run(self):
        if self.cancel_event.is_set():
            return

        self.cancel_event.set()
        self.status_var.set("Cancel requested. Stopping active AI reviews...")
        self.btn_cancel.configure(state="disabled")
        self.append_to_open_tools("\n[Cancel requested]\n")

        self.terminate_active_processes()

    def cancel_tool_run(self, tool_name):
        cancel_event = self.tool_cancel_events.get(tool_name)
        if cancel_event is None or cancel_event.is_set():
            return

        cancel_event.set()
        self.status_var.set(f"Cancel requested for {tool_name}. Other AI reviews will continue.")
        self.root.after(0, lambda tn=tool_name: self.set_tool_stop_enabled(tn, False))
        self.root.after(0, lambda tn=tool_name: self.append_to_tool(tn, "\n[Cancel requested for this tool]\n"))
        self.terminate_tool_process(tool_name)

    def terminate_active_processes(self):
        with self.process_lock:
            processes = list(self.current_processes.values())

        for proc in processes:
            self.terminate_process_tree(proc)

    def terminate_tool_process(self, tool_name):
        with self.process_lock:
            proc = self.current_processes.get(tool_name)

        self.terminate_process_tree(proc)

    def register_process(self, tool_name, proc):
        with self.process_lock:
            self.current_processes[tool_name] = proc

    def unregister_process(self, tool_name, proc):
        with self.process_lock:
            if self.current_processes.get(tool_name) is proc:
                del self.current_processes[tool_name]

    def terminate_process_tree(self, proc):
        if proc is None or proc.poll() is not None:
            return

        if sys.platform == "win32":
            try:
                result = subprocess.run(
                    ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    stdin=subprocess.DEVNULL,
                    timeout=5,
                    **self.subprocess_ui_kwargs(),
                )
                if result.returncode == 0:
                    return
            except (OSError, subprocess.TimeoutExpired):
                pass

        try:
            proc.kill()
        except OSError:
            pass

    def raise_if_canceled(self):
        if self.cancel_event.is_set():
            raise RunCanceled()

    def is_tool_canceled(self, tool_name):
        cancel_event = self.tool_cancel_events.get(tool_name)
        return bool(cancel_event and cancel_event.is_set())

    def setup_ai_tools_section(self, root):
        frame = tk.LabelFrame(root, text=" 5. AI Review Tools ", **self.section_options())
        frame.pack(fill="x", padx=20, pady=8)

        tk.Label(
            frame,
            text="Selected agents run independently and write PRD-<Tool>.md plus a run log.",
            wraplength=680,
            justify="left",
            fg=MUTED_TEXT,
            bg=SURFACE_BG,
        ).pack(anchor="w", pady=(0, 6))

        tools_frame = tk.Frame(frame, bg=SURFACE_BG)
        tools_frame.pack(fill="x")

        available = self.detect_ai_tools()
        for tool_name in AI_TOOL_CONFIGS:
            var = tk.BooleanVar(value=False)
            self.ai_tool_vars[tool_name] = var

            col = tk.Frame(tools_frame, bg=SURFACE_BG)
            col.pack(side="left", padx=(0, 20))

            cb = tk.Checkbutton(
                col,
                text=tool_name,
                variable=var,
                bg=SURFACE_BG,
                fg=TEXT_COLOR,
                activebackground=SURFACE_BG,
                state="normal" if available[tool_name] else "disabled",
            )
            cb.pack(side="left")
            self.ai_tool_checkboxes.append(cb)

            found = available[tool_name]
            tk.Label(col, text="found" if found else "not found",
                     fg=SUCCESS_COLOR if found else MUTED_TEXT,
                     bg=SURFACE_BG,
                     font=("Segoe UI", 8)).pack(side="left", padx=(3, 0))

        self.keep_repo_copy_checkbox = tk.Checkbutton(
            frame,
            text="Keep copied repo for debugging",
            variable=self.keep_repo_copy_var,
            bg=SURFACE_BG,
            fg=TEXT_COLOR,
            activebackground=SURFACE_BG,
        )
        self.keep_repo_copy_checkbox.pack(anchor="w", pady=(8, 0))

    def load_config(self):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as config_file:
                config = json.load(config_file)
            return config if isinstance(config, dict) else {}
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            return {}

    def save_config(self):
        try:
            with open(CONFIG_PATH, "w", encoding="utf-8") as config_file:
                json.dump(self.config, config_file, indent=2)
        except OSError:
            pass

    def restore_last_workspace(self):
        last_source_path = self.config.get("last_source_path", "").strip()
        if last_source_path and os.path.isdir(last_source_path):
            self.path_entry.insert(0, last_source_path)
            self.load_workspace(last_source_path)

    def get_browse_start_dir(self):
        last_source_path = self.config.get("last_source_path", "").strip()
        if last_source_path and os.path.isdir(last_source_path):
            return last_source_path

        parent_dir = os.path.dirname(last_source_path)
        if parent_dir and os.path.isdir(parent_dir):
            return parent_dir

        return str(Path.home())

    def get_export_start_dir(self):
        last_export_path = self.config.get("last_export_path", "").strip()
        if last_export_path and os.path.isdir(last_export_path):
            return last_export_path

        parent_dir = os.path.dirname(last_export_path)
        if parent_dir and os.path.isdir(parent_dir):
            return parent_dir

        return self.get_browse_start_dir()

    def run_cm(self, args, cwd=None, raise_on_error=False):
        cm_args = ["cm"] + args
        if args and args[0] == "find" and not any(arg == "--nototal" for arg in args):
            cm_args.append("--nototal")

        try:
            result = subprocess.run(
                cm_args,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=True,
                cwd=cwd,
                stdin=subprocess.DEVNULL,
                timeout=60,
                **self.subprocess_ui_kwargs(),
            )
            return [line for line in result.stdout.splitlines() if line.strip()]
        except FileNotFoundError as exc:
            if raise_on_error:
                raise RuntimeError("The `cm` command was not found. Install Plastic SCM CLI or add it to PATH.") from exc
            return []
        except subprocess.CalledProcessError as exc:
            if raise_on_error:
                error_text = exc.stderr.strip() or exc.stdout.strip() or str(exc)
                raise RuntimeError(error_text) from exc
            return []
        except subprocess.TimeoutExpired:
            if raise_on_error:
                raise RuntimeError(f"cm {args[0] if args else ''} timed out after 60 s.")
            return []

    def get_workspace_selector(self, src_path):
        lines = self.run_cm(["getselector", src_path], cwd=src_path, raise_on_error=True)
        return "\n".join(lines) + "\n"

    def get_selector_changeset_id(self, selector_text):
        match = re.search(r'changeset\s+"(\d+)"', selector_text)
        return match.group(1) if match else None

    def switch_workspace_to_changeset(self, src_path, changeset_id):
        self.run_cm(
            ["switch", f"cs:{changeset_id}", f"--workspace={src_path}"],
            cwd=src_path,
            raise_on_error=True,
        )

    def restore_workspace_selector(self, src_path, selector_text):
        subprocess.run(
            ["cm", "setselector", src_path],
            input=selector_text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
            cwd=src_path,
            timeout=60,
            **self.subprocess_ui_kwargs(),
        )

    def subprocess_ui_kwargs(self):
        if sys.platform != "win32":
            return {}

        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = 0
        return {
            "startupinfo": startupinfo,
            "creationflags": subprocess.CREATE_NO_WINDOW,
        }

    def format_command_for_display(self, command):
        if sys.platform == "win32":
            return subprocess.list2cmdline(command)
        return shlex.join(command)

    def resolve_ai_command_prefix(self, tool_name):
        cfg = AI_TOOL_CONFIGS[tool_name]
        exe_path = shutil.which(cfg["exe"]) or cfg["exe"]

        if sys.platform == "win32" and exe_path.lower().endswith((".cmd", ".bat")):
            npm_bin = Path(exe_path).resolve().parent

            windows_exe = cfg.get("windows_exe")
            if windows_exe:
                exe_override = npm_bin / windows_exe
                if exe_override.is_file():
                    return [str(exe_override)]

            node_script = cfg.get("windows_node_script")
            if node_script:
                script_path = npm_bin / node_script
                node_path = npm_bin / "node.exe"
                node_exe = str(node_path) if node_path.is_file() else (shutil.which("node") or "node")
                if script_path.is_file():
                    return [node_exe] + cfg.get("windows_node_args", []) + [str(script_path)]

        return [exe_path]

    def build_ai_command(self, tool_name, task, repo_path=None, add_dir_path=None, final_output_path=None):
        cfg = AI_TOOL_CONFIGS[tool_name]
        args = list(cfg["args"])
        if repo_path and cfg.get("repo_arg"):
            args += [cfg["repo_arg"], str(repo_path)]
        if add_dir_path and cfg.get("add_dir_arg"):
            args += [cfg["add_dir_arg"], str(add_dir_path)]
        if final_output_path and cfg.get("final_output_arg"):
            args += [cfg["final_output_arg"], str(final_output_path)]
        cmd = self.resolve_ai_command_prefix(tool_name) + args
        if not cfg.get("no_task_arg"):
            cmd.append(task)
        return cmd

    def browse_folder(self):
        folder = filedialog.askdirectory(
            title="Select Plastic Workspace",
            initialdir=self.get_browse_start_dir(),
        )
        if folder:
            self.path_entry.delete(0, tk.END)
            self.path_entry.insert(0, folder)
            self.config["last_source_path"] = folder
            self.save_config()
            self.load_workspace(folder)

    def load_workspace(self, folder):
        branches = self.run_cm(["find", "branch", "--format={name}"], cwd=folder)
        self.branch_a.set_values(branches)
        self.branch_b.set_values(branches)
        self.cs_a.set_values([])
        self.cs_b.set_values([])
        self.branch_a.clear()
        self.branch_b.clear()
        self.cs_a.clear()
        self.cs_b.clear()

        if branches:
            self.status_var.set(f"Loaded {len(branches)} branches from the selected workspace.")
        else:
            self.status_var.set("No branches were loaded. Confirm this folder is a valid Plastic workspace and `cm` is available.")

    def load_cs(self, branch_cb, cs_cb):
        folder = self.path_entry.get().strip()
        branch = branch_cb.get().strip()
        if not folder or not branch:
            cs_cb.set_values([])
            cs_cb.clear()
            return

        cs_list = self.run_cm(
            ["find", "changeset", f"where branch='{branch}'", "--format={changesetid} - {comment}"],
            cwd=folder,
        )
        cs_cb.set_values(cs_list)
        cs_cb.clear()
        self.status_var.set(f"Loaded {len(cs_list)} changesets for {branch}.")

    def normalize_dropdown_value(self, value):
        return value.rstrip()

    def is_valid_dropdown_selection(self, dropdown, value):
        normalized_value = self.normalize_dropdown_value(value)
        normalized_options = {self.normalize_dropdown_value(option) for option in dropdown.full_values}
        return normalized_value in normalized_options

    def generate_files(self):
        src_path = self.path_entry.get().strip()
        cs_a_raw = self.cs_a.get().strip()
        cs_b_raw = self.cs_b.get().strip()
        review_notes = self.notes_text.get("1.0", tk.END).strip()

        if not os.path.isdir(src_path):
            messagebox.showwarning("Missing Workspace", "Select a valid Plastic workspace first.")
            return

        if not (cs_a_raw and cs_b_raw):
            messagebox.showwarning("Missing Data", "Select both changesets.")
            return

        if not self.is_valid_dropdown_selection(self.cs_a, cs_a_raw) or not self.is_valid_dropdown_selection(self.cs_b, cs_b_raw):
            messagebox.showwarning("Invalid Changeset", "Choose both changesets from the dropdown list.")
            return

        id_a = self.extract_changeset_id(cs_a_raw)
        id_b = self.extract_changeset_id(cs_b_raw)
        if not (id_a and id_b):
            messagebox.showwarning("Invalid Changeset", "Could not read one of the selected changeset IDs.")
            return

        if not self.preflight_requirements():
            return

        try:
            current_selector = self.get_workspace_selector(src_path)
        except RuntimeError as exc:
            messagebox.showerror("Plastic Error", f"Could not read workspace selector:\n{exc}")
            return

        restore_selector = None
        current_cs_id = self.get_selector_changeset_id(current_selector)
        if current_cs_id != id_b:
            switch_now = messagebox.askyesno(
                "Switch Workspace Changeset",
                f"The workspace is not currently at changeset cs:{id_b} (the end point of the review range).\n\n"
                f"Switch the workspace to cs:{id_b} now so the AI review reflects the correct files?\n\n"
                "The workspace will be restored to its current changeset after the review finishes.",
            )
            if switch_now:
                try:
                    self.switch_workspace_to_changeset(src_path, id_b)
                except RuntimeError as exc:
                    messagebox.showerror("Plastic Error", f"Could not switch workspace to cs:{id_b}:\n{exc}")
                    return
                restore_selector = current_selector

        review_root = filedialog.askdirectory(
            title="Select Destination Folder",
            initialdir=self.get_export_start_dir(),
        )
        if not review_root:
            return

        self.config["last_export_path"] = review_root
        self.config["keep_repo_copy_after_review"] = bool(self.keep_repo_copy_var.get())
        self.save_config()

        src_path = os.path.abspath(src_path)
        review_root = os.path.abspath(review_root)

        if self.is_subpath(review_root, src_path):
            messagebox.showwarning(
                "Invalid Destination",
                "Choose a destination folder outside the source workspace.",
            )
            return

        review_name = self.build_review_name(src_path, id_a, id_b)
        package_path = self.resolve_unique_package_path(review_root, review_name)
        selected_tools = [name for name, var in self.ai_tool_vars.items() if var.get()]

        self.setup_output_panel(selected_tools)

        self.cancel_event.clear()
        with self.process_lock:
            self.current_processes.clear()
        self.tool_cancel_events = {tool_name: threading.Event() for tool_name in selected_tools}
        self.set_controls_enabled(False)
        self.start_progress(100, "Preparing review package...")

        worker = threading.Thread(
            target=self.generate_review_package,
            args=(src_path, package_path, id_a, id_b, review_notes, selected_tools, bool(self.keep_repo_copy_var.get()), restore_selector),
            daemon=True,
        )
        worker.start()

    def extract_changeset_id(self, changeset_text):
        if not changeset_text:
            return ""
        match = re.match(r"^\s*(\d+)", changeset_text)
        return match.group(1) if match else ""

    def resolve_unique_package_path(self, parent, name):
        candidate = os.path.join(parent, name)
        if not os.path.exists(candidate):
            return candidate
        counter = 1
        while os.path.exists(f"{candidate}_{counter}"):
            counter += 1
        return f"{candidate}_{counter}"

    def is_subpath(self, candidate_path, parent_path):
        try:
            Path(candidate_path).resolve().relative_to(Path(parent_path).resolve())
            return True
        except ValueError:
            return False

    def build_review_name(self, src_path, id_a, id_b):
        project_name = Path(src_path).name or "workspace"
        safe_project_name = self.sanitize_name(project_name)
        return f"{safe_project_name}_cs{id_a}_to_cs{id_b}"

    def build_tool_repo_copy_paths(self, package_dir, repo_folder_name, selected_tools):
        if not selected_tools:
            return {}
        if len(selected_tools) == 1:
            return {selected_tools[0]: package_dir / repo_folder_name}
        return {
            tool_name: package_dir / f"{repo_folder_name}_{self.sanitize_name(tool_name)}"
            for tool_name in selected_tools
        }

    def unique_repo_copy_paths(self, repo_copy_paths):
        unique_paths = []
        seen_paths = set()
        for repo_copy_path in repo_copy_paths:
            resolved = Path(repo_copy_path).resolve()
            key = str(resolved).casefold() if sys.platform == "win32" else str(resolved)
            if key in seen_paths:
                continue
            seen_paths.add(key)
            unique_paths.append(resolved)
        return unique_paths

    def cleanup_repo_copies(self, repo_copy_paths, package_dir):
        cleaned_count = 0
        warnings = []
        for repo_copy_path in self.unique_repo_copy_paths(repo_copy_paths):
            warning = self.cleanup_repo_copy(repo_copy_path, package_dir)
            if warning:
                warnings.append(warning)
            else:
                cleaned_count += 1

        if warnings:
            return "\n".join(warnings)
        if cleaned_count == 1:
            return "Temporary repo copy deleted."
        if cleaned_count > 1:
            return "Temporary repo copies deleted."
        return None

    def format_kept_repo_copies_note(self, repo_copy_paths):
        kept_paths = self.unique_repo_copy_paths(repo_copy_paths)
        if not kept_paths:
            return None
        if len(kept_paths) == 1:
            return f"Temporary repo copy kept for debugging: {kept_paths[0]}"
        path_lines = "\n".join(f"  - {path}" for path in kept_paths)
        return f"Temporary repo copies kept for debugging:\n{path_lines}"

    def sanitize_name(self, value):
        safe_value = re.sub(r'[<>:"/\\|?*]+', "_", value.strip())
        safe_value = safe_value.strip(" .")
        return safe_value or "review"

    def cleanup_repo_copy(self, repo_copy_path, package_dir):
        target = Path(repo_copy_path).resolve()
        package = Path(package_dir).resolve()

        if not target.exists():
            return None
        if not target.is_dir():
            return f"Cleanup warning: repo copy path is not a folder: {target}"

        try:
            relative_target = target.relative_to(package)
        except ValueError:
            return f"Cleanup warning: refused to delete path outside the package folder: {target}"

        if target == package or target.parent != package or not relative_target.parts:
            return f"Cleanup warning: refused to delete unsafe repo copy path: {target}"

        try:
            shutil.rmtree(target)
        except OSError as exc:
            return f"Cleanup warning: could not delete repo copy {target}: {exc}"

        return None

    def generate_review_package(self, src_path, package_path, id_a, id_b, review_notes, selected_tools, keep_repo_copy, restore_selector=None):
        package_dir = Path(package_path)
        repo_copy_paths = []
        try:
            repo_folder_name = self.sanitize_name(Path(src_path).name or "repo")
            diff_name = f"Changes_cs{id_a}_to_cs{id_b}.diff"
            diff_path = package_dir / diff_name
            instructions_path = package_dir / "AI_markdown.md"
            tool_repo_paths = self.build_tool_repo_copy_paths(package_dir, repo_folder_name, selected_tools)
            if selected_tools:
                repo_copy_paths = list(tool_repo_paths.values())
            else:
                repo_copy_paths = [package_dir / repo_folder_name]
            primary_repo_copy_path = repo_copy_paths[0]

            self.raise_if_canceled()
            package_dir.mkdir(parents=True, exist_ok=False)
            self.append_to_selected_tools(selected_tools, "[Package] Generating Plastic diff...\n")
            self.start_indeterminate("Generating diff patch...")
            self.generate_diff(src_path, str(diff_path), id_a, id_b)
            self.raise_if_canceled()

            if selected_tools:
                for idx, tool_name in enumerate(selected_tools, 1):
                    repo_copy_path = tool_repo_paths[tool_name]
                    if len(selected_tools) == 1:
                        copy_label = "[Package] Copying repository files...\n"
                        self.append_to_selected_tools(selected_tools, copy_label)
                    else:
                        copy_label = f"[Package] Copying repository files for {tool_name}... ({idx}/{len(selected_tools)})\n"
                        self.root.after(0, lambda tn=tool_name, text=copy_label: self.append_to_tool(tn, text))
                    self.copy_repo_with_progress(src_path, str(repo_copy_path))
                    self.raise_if_canceled()
                    shutil.copy2(str(diff_path), str(repo_copy_path / diff_name))
            else:
                self.copy_repo_with_progress(src_path, str(primary_repo_copy_path))
                self.raise_if_canceled()
                shutil.copy2(str(diff_path), str(primary_repo_copy_path / diff_name))

            self.append_to_selected_tools(selected_tools, "[Package] Writing AI instructions...\n")
            self.start_progress(1, "Creating review instructions...")
            output_targets = [package_dir / f"PRD-{tool_name}.md" for tool_name in selected_tools]
            self.write_instructions(
                instructions_path,
                primary_repo_copy_path.name,
                diff_name,
                id_a,
                id_b,
                review_notes,
                repo_path=primary_repo_copy_path,
                diff_path=diff_path,
                output_dir=package_dir,
                output_targets=output_targets,
            )
            if selected_tools:
                for tool_name, repo_copy_path in tool_repo_paths.items():
                    # Place cwd-relative instructions inside each isolated repo copy.
                    self.write_instructions(
                        repo_copy_path / "AI_markdown.md",
                        ".",
                        diff_name,
                        id_a,
                        id_b,
                        review_notes,
                        repo_path=repo_copy_path,
                        diff_path=repo_copy_path / diff_name,
                        output_dir=package_dir,
                        output_targets=[package_dir / f"PRD-{tool_name}.md"],
                    )
            else:
                self.write_instructions(
                    primary_repo_copy_path / "AI_markdown.md",
                    ".",
                    diff_name,
                    id_a,
                    id_b,
                    review_notes,
                    repo_path=primary_repo_copy_path,
                    diff_path=primary_repo_copy_path / diff_name,
                    output_dir=package_dir,
                    output_targets=[],
                )
            self.update_progress(1, 1, "Package ready.")
            self.raise_if_canceled()

            if not selected_tools:
                prd_path = package_dir / "PRD.md"
                self.write_prd_placeholder(prd_path, id_a, id_b, diff_name, review_notes)
                self.finish_success(str(package_dir), tools_ran=[])
                return

            self.hide_progress(f"Running {len(selected_tools)} AI review(s) in parallel. Live output is shown below.")
            failed_tools, canceled_tools = self.run_ai_reviews_parallel(selected_tools, tool_repo_paths, package_dir)

            preserve_repo_copies = keep_repo_copy or bool(failed_tools) or bool(canceled_tools) or self.cancel_event.is_set()
            cleanup_note = None
            if preserve_repo_copies:
                cleanup_note = self.format_kept_repo_copies_note(repo_copy_paths)
                if cleanup_note:
                    self.append_to_selected_tools(selected_tools, f"[Package] {cleanup_note}\n")
            else:
                cleanup_label = "repo copies" if len(repo_copy_paths) > 1 else "repo copy"
                self.append_to_selected_tools(selected_tools, f"[Package] Deleting temporary {cleanup_label}...\n")
                cleanup_note = self.cleanup_repo_copies(repo_copy_paths, package_dir)
                if cleanup_note:
                    self.append_to_selected_tools(selected_tools, f"[Package] {cleanup_note}\n")

            self.update_progress(1, 1, "All reviews complete.")
            if self.cancel_event.is_set():
                self.finish_canceled(str(package_dir), cleanup_note=cleanup_note)
            else:
                self.finish_success(
                    str(package_dir),
                    tools_ran=selected_tools,
                    failed_tools=failed_tools,
                    canceled_tools=canceled_tools,
                    cleanup_note=cleanup_note,
                )
        except RunCanceled:
            cleanup_note = None
            if repo_copy_paths:
                cleanup_note = self.format_kept_repo_copies_note(repo_copy_paths)
            self.finish_canceled(str(package_dir), cleanup_note=cleanup_note)
        except Exception as exc:
            self.append_to_selected_tools(selected_tools, f"\n[Package error]\n{exc}\n")
            self.write_package_error_artifacts(package_dir, selected_tools, exc)
            self.finish_error(str(exc))
        finally:
            if restore_selector is not None:
                try:
                    self.restore_workspace_selector(src_path, restore_selector)
                    self.append_to_selected_tools(selected_tools, "[Package] Restored workspace to its previous changeset.\n")
                except Exception as exc:
                    self.append_to_selected_tools(
                        selected_tools, f"[Package] Warning: failed to restore workspace to its previous changeset: {exc}\n"
                    )

    def write_package_error_artifacts(self, package_dir, selected_tools, exc):
        try:
            package_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            return

        error_text = (
            "# Package Generation Error\n\n"
            "The run stopped before all AI review artifacts could be produced.\n\n"
            f"## Error\n\n```text\n{exc}\n```\n\n"
            "## Traceback\n\n"
            f"```text\n{traceback.format_exc()}\n```\n"
        )

        try:
            (package_dir / "Package-Error.md").write_text(error_text, encoding="utf-8")
        except OSError:
            pass

        for tool_name in selected_tools:
            prd_path = package_dir / f"PRD-{tool_name}.md"
            log_path = package_dir / f"Log-{tool_name}.md"
            if not prd_path.exists():
                try:
                    prd_path.write_text(error_text, encoding="utf-8")
                except OSError:
                    pass
            if not log_path.exists():
                try:
                    log_path.write_text(error_text, encoding="utf-8")
                except OSError:
                    pass

    def run_ai_reviews_parallel(self, selected_tools, tool_repo_paths, package_dir):
        result_queue = queue.Queue()
        threads = []

        def worker(tool_name):
            prd_path = package_dir / f"PRD-{tool_name}.md"
            log_path = package_dir / f"Log-{tool_name}.md"
            repo_path = tool_repo_paths[tool_name]
            failed = False
            canceled = False

            try:
                start_msg = f"[Package] Starting {tool_name} review in `{repo_path.name}`.\n"
                self.root.after(0, lambda tn=tool_name, text=start_msg: self.append_to_tool(tn, text))
                self.root.after(0, lambda tn=tool_name: self.set_tool_stop_enabled(tn, True))
                output = self.run_ai_review(
                    tool_name,
                    str(repo_path),
                    str(package_dir),
                    str(prd_path),
                    str(log_path),
                )
            except Exception as exc:
                output = f"**Error:** {tool_name} review failed unexpectedly.\n\n```text\n{exc}\n```"

            try:
                with open(prd_path, "w", encoding="utf-8") as fh:
                    fh.write(output)
            except OSError as exc:
                output = f"**Error:** Could not write {tool_name} review output to `{prd_path}`.\n\n```text\n{exc}\n```"

            failed = output.startswith("**Error:**")
            canceled = output.startswith("**Canceled:**")
            sep = "\n" + "-" * 60 + "\n"
            if canceled:
                done_label = "Review canceled."
            elif failed:
                done_label = "Review ended with errors."
            else:
                done_label = "Review complete."
            self.root.after(0, lambda tn=tool_name: self.set_tool_stop_enabled(tn, False))
            self.root.after(0, lambda tn=tool_name, text=sep + done_label + "\n": self.append_to_tool(tn, text))
            result_queue.put((tool_name, failed, canceled))

        for tool_name in selected_tools:
            thread = threading.Thread(target=worker, args=(tool_name,), daemon=True)
            threads.append(thread)
            thread.start()

        failed_tools = []
        canceled_tools = []
        completed_count = 0
        while completed_count < len(selected_tools):
            try:
                tool_name, failed, canceled = result_queue.get(timeout=0.2)
            except queue.Empty:
                if self.cancel_event.is_set():
                    self.terminate_active_processes()
                continue

            completed_count += 1
            if failed:
                failed_tools.append(tool_name)
            if canceled:
                canceled_tools.append(tool_name)

        for thread in threads:
            thread.join(timeout=1)

        return failed_tools, canceled_tools

    def build_ai_prompt(self, tool_name, repo_path, package_path, output_path):
        repo_dir = Path(repo_path).resolve()
        package_dir = Path(package_path).resolve()
        output_file = Path(output_path).resolve()
        instructions_file = repo_dir / "AI_markdown.md"
        diff_files = sorted(repo_dir.glob("Changes_*.diff"))
        diff_file = diff_files[0].resolve() if diff_files else package_dir.resolve()

        try:
            base_prompt = instructions_file.read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            base_prompt = "Perform a deep code review of the generated diff and repository snapshot."

        return (
            "## Critical Automation Runtime Rules\n\n"
            "- Do not use MCP servers, Linear, GitHub, Google Drive, Vercel, browser tools, or any external connector for this review.\n"
            "- Use only local filesystem and shell inspection inside the copied repository and generated package folder.\n"
            "- Do not launch nested shells such as `powershell`, `powershell.exe`, or `pwsh` from shell commands.\n"
            "- The command runner already executes Windows commands through PowerShell; use direct commands such as `Get-Content -LiteralPath ... -Raw`.\n"
            "- Prefer `rg` and targeted file reads over broad PowerShell listings.\n"
            "- Do not load or depend on the user's PowerShell profile.\n\n"
            f"{base_prompt}\n\n"
            "## Automation Runtime Context\n\n"
            f"- Active AI tool: `{tool_name}`\n"
            f"- Active repository root: `{repo_dir}`\n"
            f"- Generated files directory: `{package_dir}`\n"
            f"- Diff file to read directly: `{diff_file}`\n"
            f"- Final output target: `{output_file}`\n\n"
            "## Required Workflow\n\n"
            "1. Read `AI_markdown.md` and the diff file directly from disk.\n"
            "2. Identify the changed files and the behavior changed by the diff.\n"
            "3. Inspect the changed files and the surrounding repository code needed to understand call flow, data ownership, and integration effects.\n"
            "4. Do not rely only on the diff text. Use repository inspection before writing findings.\n"
            "5. Continue past the first risk cluster. Check async state, cache/session lifecycle, command/response handling, UI/menu navigation, build flags, validation paths, and shared protocol compatibility.\n"
            "6. Report every meaningful, concrete issue you can support from the code. Do not pad with generic advice, but do not omit real issues to keep the report short.\n"
            "7. Keep repository inspection targeted. Start from the changed files in the diff and avoid broad full-repo listings unless needed.\n"
            "8. Never read the entire diff file in one operation. First identify file headers with targeted searches, then read only small diff chunks or changed source files needed for specific findings.\n"
            "9. Keep command output concise. Do not dump the full diff, full files, or full repository file lists into stdout; use targeted searches and short snippets.\n"
            "10. On Windows, prefer `rg` and targeted file reads. If PowerShell syntax is necessary, run the cmdlet directly; do not wrap it in another `powershell -Command` call.\n"
            "11. Avoid repeated rereads of the same large diff or file with gradually larger limits. Once the changed files and concrete findings are clear, write the final report.\n"
            "12. Produce only the final markdown review document for the output target. Do not include command logs or transcript text.\n"
        )

    def get_subprocess_env(self, tool_name):
        env = os.environ.copy()
        if tool_name == "Gemini":
            rg_path = shutil.which("rg")
            if rg_path:
                rg_dir = str(Path(rg_path).parent)
                sep = ";" if sys.platform == "win32" else ":"
                if rg_dir.lower() not in env.get("PATH", "").lower():
                    env["PATH"] = rg_dir + sep + env.get("PATH", "")
        return env

    def extract_prd_from_lines(self, tool_name, raw_lines):
        cfg = AI_TOOL_CONFIGS[tool_name]
        output_format = cfg.get("output_format", "text")

        if output_format == "stream-json":
            for line in raw_lines:
                line = line.strip()
                if not line:
                    continue
                try:
                    event = json.loads(line)
                    if event.get("type") == "result" and event.get("subtype") == "success":
                        result = event.get("result", "").strip()
                        if result:
                            return result
                except (json.JSONDecodeError, KeyError, TypeError):
                    continue
            return "".join(raw_lines).strip()

        return "".join(raw_lines).strip()

    def extract_stream_error_from_lines(self, tool_name, raw_lines):
        cfg = AI_TOOL_CONFIGS[tool_name]
        if cfg.get("output_format") != "stream-json":
            return None

        last_rate_limit = None
        for line in raw_lines:
            try:
                event = json.loads(line)
            except (json.JSONDecodeError, TypeError):
                continue

            if event.get("type") == "rate_limit_event":
                last_rate_limit = event.get("rate_limit_info") or {}
                continue

            if event.get("type") != "result":
                continue

            if not (event.get("is_error") or event.get("api_error_status")):
                continue

            result = str(event.get("result") or event.get("error") or "Provider returned an error.").strip()
            api_status = event.get("api_error_status")
            if api_status == 429 or "limit" in result.lower() or "rate" in result.lower():
                details = result
                if last_rate_limit and last_rate_limit.get("resetsAt"):
                    details = f"{details}\nRate limit reset timestamp: {last_rate_limit.get('resetsAt')}"
                return (
                    f"**Error:** {tool_name} hit a provider rate limit.\n\n"
                    f"```text\n{details}\n```\n\n"
                    "The review package, repo copy, and log were kept so the run can be retried later."
                )

            status_text = f"API status {api_status}" if api_status else "provider error"
            return (
                f"**Error:** {tool_name} returned {status_text}.\n\n"
                f"```text\n{result}\n```"
            )

        return None

    def extract_provider_error_from_lines(self, tool_name, raw_lines):
        stream_error = self.extract_stream_error_from_lines(tool_name, raw_lines)
        if stream_error:
            return stream_error

        raw = "".join(raw_lines)
        lowered = raw.lower()
        rate_limit_markers = [
            "429",
            "rate limit",
            "rate_limit",
            "rate_limit_exceeded",
            "too many requests",
            "quota exceeded",
            "exceeded your current quota",
            "insufficient_quota",
            "resource_exhausted",
            "resource exhausted",
            "daily limit exceeded",
            "ratelimitexceeded",
            "you've hit your limit",
            "you have hit your limit",
            "hit your limit",
        ]
        if any(marker in lowered for marker in rate_limit_markers):
            detail = self.extract_relevant_error_detail(raw, rate_limit_markers)
            return (
                f"**Error:** {tool_name} hit a provider rate limit or quota limit.\n\n"
                f"```text\n{detail}\n```\n\n"
                "The review package, repo copy, and log were kept so the run can be retried later."
            )

        auth_markers = [
            "401",
            "403",
            "unauthorized",
            "forbidden",
            "invalid api key",
            "api key",
            "authentication",
            "permission denied",
        ]
        if any(marker in lowered for marker in auth_markers):
            detail = self.extract_relevant_error_detail(raw, auth_markers)
            return (
                f"**Error:** {tool_name} failed because of an authentication or permission problem.\n\n"
                f"```text\n{detail}\n```\n\n"
                "Check the tool login/API key and retry. The full raw output is in the log file."
            )

        return None

    def extract_relevant_error_detail(self, text, markers, max_lines=24):
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        selected = []
        normalized_markers = [marker.lower() for marker in markers]

        for idx, line in enumerate(lines):
            lowered = line.lower()
            if any(marker in lowered for marker in normalized_markers):
                start = max(0, idx - 1)
                end = min(len(lines), idx + 2)
                for selected_line in lines[start:end]:
                    if selected_line not in selected:
                        selected.append(selected_line)
                if len(selected) >= max_lines:
                    break

        if not selected:
            return self.trim_error_detail(text, max_chars=4000)

        return self.trim_error_detail("\n".join(selected), max_chars=4000)

    def trim_error_detail(self, text, max_chars=12000):
        detail = text.strip() if text and text.strip() else "No output was produced."
        if len(detail) <= max_chars:
            return detail

        head_len = max_chars // 2
        tail_len = max_chars - head_len
        return (
            detail[:head_len].rstrip()
            + "\n\n... output truncated; see the Log file for the full raw output ...\n\n"
            + detail[-tail_len:].lstrip()
        )

    def summarize_stream_event_for_ui(self, event):
        event_type = event.get("type")

        if event_type == "system":
            subtype = event.get("subtype")
            if subtype == "init":
                model = event.get("model") or event.get("message", {}).get("model")
                cwd = event.get("cwd")
                details = []
                if model:
                    details.append(f"model: {model}")
                if cwd:
                    details.append(f"cwd: {cwd}")
                suffix = f" ({', '.join(details)})" if details else ""
                return f"[Claude] Session initialized{suffix}\n"
            return None

        if event_type == "rate_limit_event":
            info = event.get("rate_limit_info", {})
            utilization = info.get("utilization")
            status = info.get("status")
            resets_at = info.get("resetsAt")
            parts = []
            if status:
                parts.append(str(status))
            if isinstance(utilization, (int, float)):
                parts.append(f"{utilization * 100:.0f}% used")
            if resets_at:
                parts.append(f"reset: {resets_at}")
            return f"[Claude] Rate limit warning: {', '.join(parts)}\n" if parts else "[Claude] Rate limit warning\n"

        if event_type == "assistant":
            lines = []
            message = event.get("message", {})
            for chunk in message.get("content", []):
                if not isinstance(chunk, dict):
                    continue
                chunk_type = chunk.get("type")
                if chunk_type == "text":
                    text = chunk.get("text", "")
                    if text:
                        lines.append(text if text.endswith("\n") else text + "\n")
                elif chunk_type == "tool_use":
                    lines.append(self.summarize_tool_use_for_ui(chunk))
            return "".join(lines) if lines else None

        if event_type == "user":
            message = event.get("message", {})
            content = message.get("content", [])
            result_count = sum(1 for item in content if isinstance(item, dict) and item.get("type") == "tool_result")
            if result_count:
                return f"[Claude] Tool result received ({result_count})\n"
            return None

        if event_type == "result":
            if event.get("is_error") or event.get("api_error_status"):
                result = event.get("result") or event.get("error") or "Provider error."
                return f"[Claude] Error: {self.shorten_text(result, 220)}\n"
            subtype = event.get("subtype")
            if subtype == "success":
                return "[Claude] Final review received.\n"
            if subtype:
                return f"[Claude] Result: {subtype}\n"
            return "[Claude] Result received.\n"

        return None

    def summarize_tool_use_for_ui(self, chunk):
        name = chunk.get("name", "tool")
        data = chunk.get("input") if isinstance(chunk.get("input"), dict) else {}

        if name == "Read":
            file_path = data.get("file_path") or data.get("path") or ""
            limit = data.get("limit")
            suffix = f" (limit {limit})" if limit else ""
            return f"[Claude] Read: {self.shorten_display_path(file_path)}{suffix}\n"

        if name == "Grep":
            pattern = data.get("pattern") or ""
            path = data.get("path") or ""
            glob = data.get("glob")
            location = self.shorten_display_path(path)
            suffix = f" [{glob}]" if glob else ""
            return f"[Claude] Grep: {pattern} in {location}{suffix}\n"

        if name == "Glob":
            pattern = data.get("pattern") or ""
            path = data.get("path") or ""
            return f"[Claude] Glob: {pattern} in {self.shorten_display_path(path)}\n"

        if name in {"Bash", "PowerShell"}:
            command = data.get("command") or data.get("script") or ""
            return f"[Claude] {name}: {self.shorten_text(command, 180)}\n"

        if name == "Task":
            description = data.get("description") or data.get("prompt") or ""
            return f"[Claude] Task: {self.shorten_text(description, 180)}\n"

        return f"[Claude] Tool: {name}\n"

    def shorten_display_path(self, value, max_len=120):
        text = str(value or "")
        if not text:
            return ""
        try:
            cwd = Path.cwd().resolve()
            path = Path(text)
            if path.is_absolute():
                try:
                    text = str(path.resolve().relative_to(cwd))
                except (OSError, ValueError):
                    text = path.name if len(str(path)) > max_len else str(path)
        except OSError:
            pass
        return self.shorten_text(text, max_len)

    def shorten_text(self, value, max_len=120):
        text = re.sub(r"\s+", " ", str(value or "")).strip()
        if len(text) <= max_len:
            return text
        return text[: max_len - 3].rstrip() + "..."

    def run_ai_review(self, tool_name, repo_path, package_path, output_path, log_path=None):
        cfg = AI_TOOL_CONFIGS[tool_name]
        prompt_text = self.build_ai_prompt(tool_name, repo_path, package_path, output_path)
        task = "-" if cfg.get("prompt_from_stdin") else prompt_text
        final_output_path = None
        if cfg.get("final_output_arg"):
            final_output_path = Path(output_path)
            try:
                final_output_path.unlink()
            except FileNotFoundError:
                pass

        full_cmd = self.build_ai_command(
            tool_name,
            task,
            repo_path=Path(repo_path).resolve(),
            add_dir_path=Path(package_path).resolve(),
            final_output_path=final_output_path,
        )
        timeout_seconds = 10 * 60
        command_text = self.format_command_for_display(full_cmd)
        started_at = datetime.now().isoformat(timespec="seconds")
        log_fh = None
        if log_path:
            try:
                log_fh = open(log_path, "w", encoding="utf-8", errors="replace")
                log_fh.write(f"# {tool_name} Run Log\n\n")
                log_fh.write(f"- Started: `{started_at}`\n")
                log_fh.write(f"- Repository: `{Path(repo_path).resolve()}`\n")
                log_fh.write(f"- Package: `{Path(package_path).resolve()}`\n")
                log_fh.write(f"- Output: `{Path(output_path).resolve()}`\n")
                log_fh.write(f"- Command: `{command_text}`\n\n")
                log_fh.write("## Raw Output\n\n")
                log_fh.flush()
            except OSError:
                log_fh = None

        output_format = cfg.get("output_format", "text")

        def log_write(text):
            if log_fh:
                log_fh.write(text)
                log_fh.flush()

        def emit_ui(text):
            self.root.after(0, lambda t=text, tn=tool_name: self.append_to_tool(tn, t))

        def emit(text):
            emit_ui(text)
            log_write(text)

        def process_line(line):
            log_write(line)
            if output_format == "stream-json":
                try:
                    event = json.loads(line)
                    summary = self.summarize_stream_event_for_ui(event)
                    if summary:
                        emit_ui(summary)
                except (json.JSONDecodeError, KeyError, TypeError):
                    emit_ui(line)
            else:
                emit_ui(line)

        if self.is_tool_canceled(tool_name):
            msg = f"**Canceled:** {tool_name} review was canceled before the process started. Other AI reviews were allowed to continue."
            emit(msg + "\n")
            return msg

        emit(f"$ {command_text}\n\n")

        try:
            proc = subprocess.Popen(
                full_cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                stdin=subprocess.PIPE if cfg.get("prompt_from_stdin") else subprocess.DEVNULL,
                cwd=repo_path,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=self.get_subprocess_env(tool_name),
                **self.subprocess_ui_kwargs(),
            )
            self.register_process(tool_name, proc)
            if cfg.get("prompt_from_stdin"):
                def _write_stdin():
                    try:
                        proc.stdin.write(prompt_text)
                        proc.stdin.flush()
                        proc.stdin.close()
                    except OSError:
                        pass
                threading.Thread(target=_write_stdin, daemon=True).start()

            output_queue = queue.Queue()
            lines = []
            timed_out = False
            canceled = False
            canceled_by_tool = False

            def read_output():
                for line in proc.stdout:
                    output_queue.put(line)

            reader = threading.Thread(target=read_output, daemon=True)
            reader.start()

            deadline = time.monotonic() + timeout_seconds
            while True:
                while True:
                    try:
                        line = output_queue.get_nowait()
                    except queue.Empty:
                        break
                    lines.append(line)
                    process_line(line)

                if proc.poll() is not None:
                    break

                if self.cancel_event.is_set() or self.is_tool_canceled(tool_name):
                    canceled = True
                    canceled_by_tool = self.is_tool_canceled(tool_name) and not self.cancel_event.is_set()
                    self.terminate_process_tree(proc)
                    break

                if time.monotonic() >= deadline:
                    timed_out = True
                    self.terminate_process_tree(proc)
                    break

                time.sleep(0.1)

            try:
                if canceled or timed_out:
                    proc.wait(timeout=5)
                else:
                    proc.wait()
            except subprocess.TimeoutExpired:
                try:
                    proc.kill()
                    proc.wait(timeout=5)
                except (OSError, subprocess.TimeoutExpired):
                    pass
            reader.join(timeout=2)

            while True:
                try:
                    line = output_queue.get_nowait()
                except queue.Empty:
                    break
                lines.append(line)
                process_line(line)

            emit(f"\n[Exit code: {proc.returncode}]\n")
            if log_fh:
                log_fh.write("\n## Result\n\n")
                log_fh.write(f"- Ended: `{datetime.now().isoformat(timespec='seconds')}`\n")
                log_fh.write(f"- Exit code: `{proc.returncode}`\n")
                log_fh.write(f"- Timed out: `{timed_out}`\n")
                log_fh.write(f"- Canceled: `{canceled}`\n")
                log_fh.flush()

            raw = "".join(lines)
            if canceled:
                if canceled_by_tool:
                    return f"**Canceled:** {tool_name} review was canceled by the user. Other AI reviews were allowed to continue."
                return f"**Canceled:** {tool_name} review was canceled by the user."
            if timed_out:
                return f"**Error:** {tool_name} timed out after {timeout_seconds // 60} minutes."
            if proc.returncode == 0:
                provider_error = self.extract_stream_error_from_lines(tool_name, lines)
            else:
                provider_error = self.extract_provider_error_from_lines(tool_name, lines)
            if provider_error:
                return provider_error
            if proc.returncode != 0:
                detail = self.trim_error_detail(raw)
                return f"**Error:** {tool_name} exited with code {proc.returncode}.\n\n```text\n{detail}\n```"
            if final_output_path and final_output_path.is_file():
                final_result = final_output_path.read_text(encoding="utf-8", errors="replace").strip()
                if final_result:
                    try:
                        final_output_path.unlink()
                    except OSError:
                        pass
                    return final_result
            prd = self.extract_prd_from_lines(tool_name, lines)
            return prd if prd else f"**Error:** No output was produced (exit code {proc.returncode})."

        except FileNotFoundError:
            msg = f"**Error:** `{cfg['exe']}` was not found on PATH."
            emit(msg + "\n")
            return msg
        except OSError as exc:
            msg = f"**Error:** {exc}"
            emit(msg + "\n")
            return msg
        finally:
            proc = locals().get("proc")
            if proc is not None:
                self.unregister_process(tool_name, proc)
            if log_fh:
                log_fh.close()

    def find_diff_exe(self):
        diff_path, _ = self.get_diff_tool_info()
        return diff_path

    def get_diff_tool_info(self):
        # 1. Bundled inside the PyInstaller package
        bundled = RESOURCE_BASE_DIR / "diff.exe"
        if bundled.is_file():
            return str(bundled), "bundled"

        # 2. Common Git for Windows install locations
        git_diff = self.find_git_diff_exe()
        if git_diff:
            return git_diff, "Git for Windows"

        # 3. Anything on PATH
        found = shutil.which("diff")
        if found:
            return found, "PATH"

        return None, None

    def find_git_diff_exe(self):
        git_candidates = [
            r"C:\Program Files\Git\usr\bin\diff.exe",
            r"C:\Program Files (x86)\Git\usr\bin\diff.exe",
        ]
        for path in git_candidates:
            if os.path.isfile(path):
                return path

        return None

    def generate_diff(self, src_path, diff_path, id_a, id_b):
        diff_exe = self.find_diff_exe()
        if not diff_exe:
            raise RuntimeError(
                "diff.exe not found.\n\n"
                "Install Git for Windows (https://git-scm.com) to enable diff generation.\n"
                "Git includes diff.exe at: C:\\Program Files\\Git\\usr\\bin\\diff.exe"
            )
        self.run_cm(
            ["patch", f"cs:{id_a}", f"cs:{id_b}",
             f"--output={diff_path}", f"--tool={diff_exe}"],
            cwd=src_path,
            raise_on_error=True,
        )

    def should_skip_dir(self, dir_name):
        return dir_name.lower() in IGNORED_FOLDERS

    def count_files_to_copy(self, src_path):
        total_files = 0
        for current_root, dirs, files in os.walk(src_path):
            dirs[:] = [dir_name for dir_name in dirs if not self.should_skip_dir(dir_name)]
            total_files += len(files)
        return max(total_files, 1)

    def copy_repo_with_progress(self, src_path, dst_path):
        total_files = self.count_files_to_copy(src_path)
        update_every = max(total_files // 200, 1)
        copied_files = 0
        skipped_files = []

        self.start_progress(total_files, f"Copying repository files... (0/{total_files})")

        for current_root, dirs, files in os.walk(src_path):
            self.raise_if_canceled()
            dirs[:] = [dir_name for dir_name in dirs if not self.should_skip_dir(dir_name)]
            relative_root = os.path.relpath(current_root, src_path)
            target_root = dst_path if relative_root == "." else os.path.join(dst_path, relative_root)
            os.makedirs(target_root, exist_ok=True)

            for file_name in files:
                self.raise_if_canceled()
                source_file = os.path.join(current_root, file_name)
                target_file = os.path.join(target_root, file_name)
                try:
                    shutil.copy2(source_file, target_file)
                except OSError as exc:
                    relative_file = os.path.relpath(source_file, src_path)
                    skipped_files.append(f"{relative_file}: {exc}")
                copied_files += 1

                if copied_files == total_files or copied_files % update_every == 0:
                    self.update_progress(
                        copied_files,
                        total_files,
                        f"Copying repository files... ({copied_files}/{total_files})",
                    )

        if skipped_files:
            warning_text = f"{len(skipped_files)} file(s) could not be copied:\n\n" + "\n".join(skipped_files[:20])
            if len(skipped_files) > 20:
                warning_text += f"\n... and {len(skipped_files) - 20} more."
            self.root.after(0, lambda: messagebox.showwarning("Some Files Skipped", warning_text))

    def format_notes_block(self, review_notes):
        if not review_notes:
            return ""
        return f"```text\n{review_notes}\n```"

    def write_instructions(
        self,
        instructions_path,
        repo_folder_name,
        diff_name,
        id_a,
        id_b,
        review_notes,
        repo_path=None,
        diff_path=None,
        output_dir=None,
        output_targets=None,
    ):
        formatted_notes = self.format_notes_block(review_notes)
        user_notes_section = (
            "## User-Supplied Change Notes\n\n"
            f"{formatted_notes}\n\n"
            "Treat these notes as important context and verify them against the actual code and diff.\n\n"
        ) if review_notes else ""
        repo_path_line = f"- Absolute repository path: `{Path(repo_path).resolve()}`\n" if repo_path else ""
        diff_path_line = f"- Absolute diff path: `{Path(diff_path).resolve()}`\n" if diff_path else ""
        output_dir_line = f"- Output directory: `{Path(output_dir).resolve()}`\n" if output_dir else ""
        target_lines = ""
        if output_targets:
            target_lines = "".join(f"  - `{Path(target).resolve()}`\n" for target in output_targets)
            target_lines = f"- Output target file(s):\n{target_lines}"

        with open(instructions_path, "w", encoding="utf-8") as instructions_file:
            instructions_file.write(
                "# System Prompt\n\n"
                "You are performing a deep logic review of a source control changeset range.\n\n"
                "## Review Context\n\n"
                f"- Review scope: changes from changeset `{id_a}` to changeset `{id_b}`\n"
                f"- Full repository snapshot: `{repo_folder_name}/`\n"
                f"- Diff file to review: `{diff_name}`\n\n"
                f"{repo_path_line}"
                f"{diff_path_line}"
                f"{output_dir_line}"
                f"{target_lines}\n"
                f"{user_notes_section}"
                "## Instructions\n\n"
                "Use the full repository snapshot for context, but focus your review on the changes described in the diff file.\n"
                "Read the diff and repository files directly from disk using the paths above.\n"
                "Do not read the entire diff file in one operation. First identify changed file headers, then read targeted diff chunks and source files.\n"
                "Do not only summarize the diff; inspect changed files and relevant surrounding files before writing findings.\n"
                "Trace call paths, data flow, integration points, and side effects beyond the diff when needed.\n"
                "Prioritize concrete defects, regressions, risky assumptions, missing wiring, and incomplete work.\n"
                "Also look for redundant code, duplicate logic, bad writing, weak naming, and poor code readability.\n"
                "Include syntax and code-writing issues even when they are not in critical logic, as long as they reduce maintainability or clarity.\n"
                "Prefer findings that are specific, actionable, and grounded in the actual code.\n\n"
                "## Critical Review Points\n\n"
                "1. Unfinished work: search for TODOs, missing function implementations, empty case statements, disabled paths, or partially integrated logic related to the new code.\n"
                "2. Cross-file integration: verify that changed logic is correctly wired through callers, callees, command flows, initialization paths, and any related modules.\n"
                "3. Interface and data consistency: check that structs, enums, constants, file formats, data tables, configuration, and assumptions stay aligned across the change.\n"
                "4. Redundancy and writing quality: identify repeated code, unnecessary complexity, bad wording, weak naming, dead code, and low-value boilerplate.\n"
                "5. Non-critical syntax and style issues: note syntax, formatting, or code-writing problems that should still be cleaned up even if they are outside critical paths.\n"
                "6. Risk assessment: identify assumptions, edge cases, hidden coupling, or integration points that could lead to bugs or regressions.\n"
                "7. Shared/common impact: if common or shared files were changed, verify that all required downstream updates were made and call out anything missing.\n\n"
                "8. Async and lifecycle safety: check request/response correlation, stale state, cache invalidation, reconnect/session reset behavior, retries, and timeout/error paths.\n"
                "9. UI and navigation safety: if UI/menu code changed, verify entry points, back paths, hidden/disabled states, build-flag variants, and whether reused screens expose unrelated behavior.\n"
                "10. Validation and persistence: verify that setters wait for success where needed, failure rolls back or invalidates local state, and saved data cannot diverge from device state.\n\n"
                "## Output Expectations\n\n"
                "Return only the final review document in markdown format. Do not include tool logs, command output, token counts, or process notes.\n"
                "Start with `# Review Report` and include the changeset range, diff file, and a short `Scope reviewed` line.\n"
                "If user-supplied notes were provided, include a `## User Notes Verification` section that confirms, corrects, or narrows those notes using the code.\n"
                "Use a `## Findings` section with findings ordered by severity. Prefix each major finding title with `[P1]`, `[P2]`, or `[P3]`.\n"
                "For each finding, include the affected file/function, why it is a real risk, and a recommended fix.\n"
                "Cite relevant files and line numbers when possible.\n"
                "Include all meaningful high-confidence findings. Do not stop after the first category of bugs; continue through integration, UI, build, validation, lifecycle, and cleanup risks.\n"
                "Avoid generic style commentary unless it is tied to changed code and has concrete maintenance impact.\n"
                "End with `## Residual Notes` for lower-risk cleanup items and `## Conclusion` for the main blockers.\n"
            )

    def write_prd_placeholder(self, prd_path, id_a, id_b, diff_name, review_notes):
        notes_section = (
            "## User Notes\n\n"
            f"{self.format_notes_block(review_notes)}\n\n"
        ) if review_notes else ""
        with open(prd_path, "w", encoding="utf-8") as prd_file:
            prd_file.write(
                f"# Review Report\n\n"
                f"- Changeset range: `{id_a}` to `{id_b}`\n"
                f"- Diff file: `{diff_name}`\n\n"
                f"{notes_section}"
                "Replace this placeholder with the final AI review results.\n"
            )

    def set_controls_enabled(self, enabled):
        state = "normal" if enabled else "disabled"
        available = self.detect_ai_tools()

        def apply_state():
            self.path_entry.configure(state=state)
            self.btn_browse.configure(state=state)
            self.branch_a.set_enabled(enabled)
            self.branch_b.set_enabled(enabled)
            self.cs_a.set_enabled(enabled)
            self.cs_b.set_enabled(enabled)
            self.notes_text.configure(state=state)
            self.btn_generate.configure(state=state)
            self.btn_cancel.configure(state="disabled" if enabled else "normal")
            if self.keep_repo_copy_checkbox:
                self.keep_repo_copy_checkbox.configure(state=state)
            if not enabled:
                if self.btn_refresh_requirements:
                    self.btn_refresh_requirements.configure(state="disabled")
                if self.btn_install_git:
                    self.btn_install_git.configure(state="disabled")
                if self.btn_open_git_download:
                    self.btn_open_git_download.configure(state="disabled")
            for cb in self.ai_tool_checkboxes:
                tool_name = cb.cget("text")
                if enabled and available.get(tool_name, False):
                    cb.configure(state="normal")
                else:
                    cb.configure(state="disabled")
            for button in self.tool_stop_buttons.values():
                button.configure(state="disabled")
            if enabled:
                self.refresh_requirements()

        self.root.after(0, apply_state)

    def start_progress(self, maximum, status_text):
        def apply_progress():
            self.ensure_progress_visible()
            self.progress.stop()
            self.progress.configure(mode="determinate", maximum=max(maximum, 1))
            self.progress_var.set(0)
            self.status_var.set(status_text)

        self.root.after(0, apply_progress)

    def start_indeterminate(self, status_text):
        def apply_progress():
            self.ensure_progress_visible()
            self.progress.stop()
            self.progress.configure(mode="indeterminate")
            self.progress_var.set(0)
            self.progress.start(10)
            self.status_var.set(status_text)

        self.root.after(0, apply_progress)

    def hide_progress(self, status_text):
        def apply_progress():
            self.progress.stop()
            if self.progress.winfo_ismapped():
                self.progress.pack_forget()
            self.status_var.set(status_text)

        self.root.after(0, apply_progress)

    def ensure_progress_visible(self):
        if not self.progress.winfo_ismapped():
            self.progress.pack(fill="x", padx=20, before=self.status_label)

    def update_progress(self, value, maximum=None, status_text=None):
        def apply_progress():
            self.ensure_progress_visible()
            self.progress.stop()
            self.progress.configure(mode="determinate")
            if maximum is not None:
                self.progress.configure(maximum=max(maximum, 1))
            self.progress_var.set(value)
            if status_text is not None:
                self.status_var.set(status_text)

        self.root.after(0, apply_progress)

    def finish_success(self, package_path, tools_ran=None, failed_tools=None, canceled_tools=None, cleanup_note=None):
        tools_ran = tools_ran or []
        failed_tools = failed_tools or []
        canceled_tools = canceled_tools or []

        def show_success():
            self.progress.stop()
            self.progress.configure(mode="determinate", maximum=100)
            self.progress_var.set(100)
            self.set_controls_enabled(True)

            if not tools_ran:
                self.status_var.set("Package exported. No AI tools were selected.")
                messagebox.showinfo("Done", f"Review package created in:\n{package_path}")
                return

            succeeded = [t for t in tools_ran if t not in failed_tools and t not in canceled_tools]
            cleanup_text = f"\n\n{cleanup_note}" if cleanup_note else ""
            if failed_tools or canceled_tools:
                status_parts = [f"{len(succeeded)} succeeded"]
                if failed_tools:
                    status_parts.append(f"{len(failed_tools)} failed")
                if canceled_tools:
                    status_parts.append(f"{len(canceled_tools)} canceled")
                status = "Done. " + ", ".join(status_parts) + "."
                if cleanup_note and cleanup_note.startswith("Cleanup warning:"):
                    status += " Cleanup warning."
                self.status_var.set(status)
                detail_lines = []
                if failed_tools:
                    detail_lines.append("Failed:")
                    detail_lines.extend(f"  - {t}" for t in failed_tools)
                if canceled_tools:
                    detail_lines.append("Canceled:")
                    detail_lines.extend(f"  - {t}" for t in canceled_tools)
                messagebox.showwarning(
                    "Partial Success",
                    f"Review package created in:\n{package_path}\n\n"
                    "Each failed or canceled tool wrote details to its PRD/log file.\n\n"
                    f"{chr(10).join(detail_lines)}"
                    f"{cleanup_text}",
                )
            else:
                status = f"Done. {len(succeeded)} AI review(s) complete."
                if cleanup_note == "Temporary repo copy deleted.":
                    status += " Repo copy deleted."
                elif cleanup_note == "Temporary repo copies deleted.":
                    status += " Repo copies deleted."
                elif cleanup_note and cleanup_note.startswith("Cleanup warning:"):
                    status += " Cleanup warning."
                self.status_var.set(status)
                prd_list = "\n".join(f"  - PRD-{t}.md" for t in succeeded)
                messagebox.showinfo(
                    "Reviews Complete",
                    f"Review package created in:\n{package_path}\n\nGenerated:\n{prd_list}"
                    f"{cleanup_text}",
                )

        self.root.after(0, show_success)

    def finish_canceled(self, package_path, cleanup_note=None):
        def show_canceled():
            self.progress.stop()
            self.progress.configure(mode="determinate", maximum=100)
            self.progress_var.set(0)
            self.status_var.set("Run canceled.")
            self.set_controls_enabled(True)
            cleanup_text = f"\n\n{cleanup_note}" if cleanup_note else ""
            messagebox.showinfo(
                "Run Canceled",
                f"Review run canceled.\n\nPartial outputs, if any, are in:\n{package_path}"
                f"{cleanup_text}",
            )

        self.root.after(0, show_canceled)

    def finish_error(self, error_text):
        def show_error():
            self.progress.stop()
            self.progress.configure(mode="determinate", maximum=100)
            self.progress_var.set(0)
            self.status_var.set("Generation failed.")
            self.set_controls_enabled(True)
            messagebox.showerror("Generation Error", error_text)

        self.root.after(0, show_error)

def main():
    root = tk.Tk()
    PlasticAIReviewTool(root)
    root.mainloop()


if __name__ == "__main__":
    main()
