"""Bilingual, local-first Upwork assistant desktop application (Tkinter)."""
from __future__ import annotations

import csv
import html
import json
import logging
import os
import queue
import threading
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from mcp_adapter import AdapterResult, CodexMCPAdapter
from opportunity_core import PROFILE_FIELDS, OpportunityStore, classify_job_source, evaluate_opportunity, load_profile, save_profile
from job_search import JobReadError, JobSearchSession, decode_mcp_response, extract_job_page

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = APP_DIR / "data"
LOG_DIR = APP_DIR / "logs"
PROFILE_FILE = DATA_DIR / "profile_draft.json"
TEAM_FILE = DATA_DIR / "team.json"
OPPORTUNITIES_FILE = DATA_DIR / "opportunities.json"
DRAFTS_FILE = DATA_DIR / "drafts.json"
UPWORK_URL = "https://www.upwork.com/nx/find-work/"
DOCS_URL = "https://www.upwork.com/ai/mcp"

DATA_DIR.mkdir(exist_ok=True)
LOG_DIR.mkdir(exist_ok=True)
logging.basicConfig(filename=LOG_DIR / "activity.log", level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8")

TEXT = {
    "en": {
        "title": "Upwork Studio", "subtitle": "Your read-only freelance workspace",
        "dashboard": "Dashboard", "jobs": "Smart Job Search", "proposals": "Proposal Writer",
        "messages": "Messages", "contracts": "Contracts & Milestones", "profile": "Profile Manager",
        "finance": "Financial Overview", "reports": "Reports", "team": "Team & Skills", "evaluate": "Opportunity Evaluation", "connected": "Connection",
        "readonly": "READ ONLY", "welcome": "Good work starts with a clear view.",
        "overview": "Workspace overview", "search_title": "Find work that fits your strengths",
        "search_hint": "Search live Upwork jobs. Keywords and filters are optional; leaving Skills blank does not filter by skills.",
        "search": "Search Upwork", "proposal_title": "Write a proposal draft",
        "job_title": "Job title", "job_desc": "Job description / client needs",
        "skills": "Your relevant experience and skills", "generate": "Create English draft",
        "translate": "Translate draft to Arabic", "save": "Save draft", "drafts": "Saved drafts",
        "message_title": "Messages workspace", "message_hint": "Connect to read messages through configured Codex MCP. Reply suggestions stay as local drafts.",
        "contracts_hint": "Contracts and milestones are read through MCP when available. No contract actions are exposed here.",
        "profile_hint": "Keep profile ideas as local drafts. This app never updates your Upwork profile.",
        "finance_hint": "Financial information is read-only and will appear here when supported by the connected MCP tools.",
        "reports_hint": "Export this local workspace snapshot as HTML or CSV. PDF uses Google Chrome if installed.",
        "export_html": "Export HTML", "export_csv": "Export CSV", "export_pdf": "Export PDF",
        "check": "Check Codex & MCP", "open_upwork": "Open Upwork in Chrome", "status": "Ready",
        "fit": "Fit", "local": "Local only", "read_live": "Read from MCP",
        "mcp_result": "MCP result", "empty": "No saved drafts yet.", "direction": "LTR",
    },
    "ar": {
        "title": "استوديو Upwork", "subtitle": "مساحة عمل مستقلة بوضع القراءة فقط",
        "dashboard": "لوحة المعلومات", "jobs": "البحث الذكي عن الوظائف", "proposals": "كاتب العروض",
        "messages": "الرسائل", "contracts": "العقود والمراحل", "profile": "إدارة الملف الشخصي",
        "finance": "نظرة مالية", "reports": "التقارير", "team": "الفريق والمهارات", "evaluate": "تقييم الفرص", "connected": "الاتصال",
        "readonly": "للقراءة فقط", "welcome": "العمل الجيد يبدأ برؤية واضحة.",
        "overview": "ملخص مساحة العمل", "search_title": "اعثر على عمل يناسب خبراتك",
        "search_hint": "ابحث في وظائف Upwork الحية. الكلمات والمرشحات اختيارية؛ ترك المهارات فارغة يعني عدم التصفية بها.",
        "search": "بحث Upwork", "proposal_title": "أنشئ مسودة عرض",
        "job_title": "عنوان الوظيفة", "job_desc": "وصف الوظيفة واحتياجات العميل",
        "skills": "خبراتك ومهاراتك ذات الصلة", "generate": "إنشاء مسودة إنجليزية",
        "translate": "ترجمة المسودة إلى العربية", "save": "حفظ المسودة", "drafts": "المسودات المحفوظة",
        "message_title": "مساحة الرسائل", "message_hint": "يمكن قراءة الرسائل عبر MCP في Codex عند توفر الاتصال. تبقى اقتراحات الرد مسودات محلية.",
        "contracts_hint": "تُقرأ العقود والمراحل عبر MCP عند توفره. لا توجد هنا إجراءات تعاقدية.",
        "profile_hint": "احتفظ بأفكار الملف الشخصي كمسودات محلية. لا يعدّل التطبيق ملف Upwork.",
        "finance_hint": "تظهر المعلومات المالية هنا للقراءة فقط عند دعمها من أدوات MCP المتصلة.",
        "reports_hint": "صدّر ملخص مساحة العمل كـ HTML أو CSV. يتطلب PDF توفر Google Chrome.",
        "export_html": "تصدير HTML", "export_csv": "تصدير CSV", "export_pdf": "تصدير PDF",
        "check": "فحص Codex وMCP", "open_upwork": "فتح Upwork في Chrome", "status": "جاهز",
        "fit": "التوافق", "local": "محلي فقط", "read_live": "قراءة عبر MCP",
        "mcp_result": "نتيجة MCP", "empty": "لا توجد مسودات محفوظة بعد.", "direction": "RTL",
    },
}

class UpworkStudio:
    def __init__(self, root: tk.Tk):
        self.root = root
        DATA_DIR.mkdir(exist_ok=True)
        LOG_DIR.mkdir(exist_ok=True)
        self.lang = "ar"
        self.adapter = CodexMCPAdapter(cwd=APP_DIR)
        self.page = "dashboard"
        self.drafts: list[dict] = self.load_drafts()
        self.profile_data = load_profile(PROFILE_FILE)
        self.team_data = self.load_json(TEAM_FILE, [])
        self.opportunity_store = OpportunityStore(OPPORTUNITIES_FILE)
        self.live_jobs: list[dict] = []
        self.job_search: JobSearchSession | None = None
        self.job_searches: dict[str, JobSearchSession] = {}
        self.job_search_key: str | None = None
        self.job_pending_key: str | None = None
        self.job_ui_generation = 0
        self.last_successful_read: str | None = None
        self.job_task_queue: queue.Queue = queue.Queue()
        self.job_task_id = 0
        self.job_cancel_event: threading.Event | None = None
        self.job_task_active = False
        self.job_task_label = ""
        self.job_task_success = None
        self.job_task_error = None
        self.job_pending_session: JobSearchSession | None = None
        self.job_pending_cursor: str | None = None
        self._poll_after_id = None
        self.root.geometry("1180x780")
        self.root.minsize(900, 620)
        self.root.configure(bg="#f3f6fb")
        self.build_shell()
        self.root.bind("<Destroy>", self._on_root_destroy, add="+")
        self.show_page("dashboard")

    def _on_root_destroy(self, event):
        if event.widget is not self.root: return
        if self.job_cancel_event: self.job_cancel_event.set()
        try:
            if self._poll_after_id is not None: self.root.after_cancel(self._poll_after_id)
        except tk.TclError: pass
        self._poll_after_id = None
        try:
            if hasattr(self, "jobs_progress"): self.jobs_progress.stop()
        except tk.TclError: pass

    def t(self, key: str) -> str:
        return TEXT[self.lang].get(key, key)

    def load_drafts(self):
        try:
            return json.loads(DRAFTS_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []

    def save_drafts_file(self):
        DRAFTS_FILE.write_text(json.dumps(self.drafts, ensure_ascii=False, indent=2), encoding="utf-8")

    @staticmethod
    def load_json(path, fallback):
        try: return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError): return fallback

    def build_shell(self):
        self.root.title(self.t("title"))
        self.shell = tk.Frame(self.root, bg="#f3f6fb")
        self.shell.pack(fill="both", expand=True)
        self.sidebar = tk.Frame(self.shell, bg="#15243a", width=240)
        self.sidebar.pack(side="right" if self.lang == "ar" else "left", fill="y")
        self.sidebar.pack_propagate(False)
        tk.Label(self.sidebar, text="UPWORK\nSTUDIO", bg="#15243a", fg="white",
                 font=("Segoe UI", 20, "bold"), justify="left").pack(anchor="w", padx=24, pady=(24, 4))
        tk.Label(self.sidebar, text=self.t("subtitle"), bg="#15243a", fg="#b9c8db",
                 font=("Segoe UI", 9), wraplength=185, justify="left").pack(anchor="w", padx=24, pady=(0, 18))
        self.nav = tk.Frame(self.sidebar, bg="#15243a")
        self.nav.pack(fill="x", padx=12)
        self.nav_items = [("dashboard", "dashboard", "⌂"), ("jobs", "jobs", "⌕"),
                          ("proposals", "proposals", "✎"), ("messages", "messages", "✉"),
                          ("contracts", "contracts", "▤"), ("profile", "profile", "◉"),
                          ("finance", "finance", "$"), ("reports", "reports", "▥"),
                          ("team", "team", "♙"), ("evaluate", "evaluate", "✓")]
        self.nav_buttons = {}
        for page, key, icon in self.nav_items:
            button = tk.Button(self.nav, text=f"{icon}   {self.t(key)}", command=lambda p=page: self.show_page(p),
                               anchor="w", bg="#20334d", fg="#e9f0f8", activebackground="#2c4667",
                               activeforeground="white", relief="flat", font=("Segoe UI", 10, "bold"), padx=14, pady=10)
            button.pack(fill="x", pady=3)
            self.nav_buttons[page] = button
        tk.Label(self.sidebar, text=self.t("readonly"), bg="#244836", fg="#a7f3c3",
                 font=("Segoe UI", 9, "bold"), padx=12, pady=6).pack(side="bottom", anchor="w", padx=22, pady=22)
        self.main = tk.Frame(self.shell, bg="#f3f6fb")
        self.main.pack(side="left" if self.lang == "ar" else "right", fill="both", expand=True)
        self.header = tk.Frame(self.main, bg="#ffffff", height=68)
        self.header.pack(fill="x")
        self.header.pack_propagate(False)
        self.page_title = tk.Label(self.header, text="", bg="white", fg="#15243a", font=("Segoe UI", 16, "bold"))
        self.page_title.pack(side="right" if self.lang == "ar" else "left", padx=25)
        controls = tk.Frame(self.header, bg="white")
        controls.pack(side="left" if self.lang == "ar" else "right", padx=16)
        tk.Button(controls, text=self.t("open_upwork"), command=self.open_upwork_in_chrome,
                  relief="flat", bg="#e9eff8", fg="#253a55",
                  font=("Segoe UI", 9, "bold"), padx=10, pady=7).pack(side="left", padx=(0, 6))
        tk.Button(controls, text="EN / ع", command=self.toggle_language, relief="flat", bg="#e9eff8",
                  fg="#253a55", font=("Segoe UI", 10, "bold"), padx=12, pady=7).pack(side="left")
        self.status_var = tk.StringVar(value=self.t("status"))
        tk.Label(self.main, textvariable=self.status_var, bg="#e9eff8", fg="#425874",
                 anchor="w", padx=18, pady=7, font=("Segoe UI", 9)).pack(side="bottom", fill="x")
        self.content = tk.Frame(self.main, bg="#f3f6fb")
        self.content.pack(fill="both", expand=True, padx=24, pady=22)

    def toggle_language(self):
        current_page = self.page
        self.lang = "en" if self.lang == "ar" else "ar"
        for child in self.root.winfo_children(): child.destroy()
        self.build_shell()
        self.show_page(current_page)

    def clear_content(self):
        for child in self.content.winfo_children():
            child.destroy()

    def card(self, parent, title, body=None):
        frame = tk.Frame(parent, bg="white", highlightbackground="#e0e7f0", highlightthickness=1)
        frame.pack(fill="x", pady=7)
        tk.Label(frame, text=title, bg="white", fg="#172b45", font=("Segoe UI", 12, "bold"),
                 anchor="w").pack(fill="x", padx=18, pady=(14, 6))
        if body:
            tk.Label(frame, text=body, bg="white", fg="#62748b", font=("Segoe UI", 10),
                     anchor="w", justify="left", wraplength=800).pack(fill="x", padx=18, pady=(0, 14))
        return frame

    def show_page(self, page):
        self.page = page
        self.clear_content()
        labels = dict((p, k) for p, k, _ in self.nav_items)
        self.page_title.config(text=self.t(labels.get(page, "dashboard")))
        for p, b in self.nav_buttons.items():
            b.config(bg="#33547a" if p == page else "#20334d")
        getattr(self, f"page_{page}")()
        self.apply_direction(self.root)

    def apply_direction(self, parent):
        rtl = self.lang == "ar"
        for child in parent.winfo_children():
            try:
                if isinstance(child, (tk.Text, tk.Entry)):
                    child.configure(justify="right" if rtl else "left")
                elif isinstance(child, tk.Label):
                    child.configure(anchor="e" if rtl else "w", justify="right" if rtl else "left")
                elif isinstance(child, tk.Button):
                    child.configure(anchor="e" if rtl else "w")
            except tk.TclError:
                pass
            self.apply_direction(child)

    def page_dashboard(self):
        tk.Label(self.content, text=self.t("welcome"), bg="#f3f6fb", fg="#142943",
                 font=("Segoe UI", 23, "bold")).pack(anchor="w", pady=(0, 4))
        tk.Label(self.content, text=self.t("overview"), bg="#f3f6fb", fg="#6b7c91",
                 font=("Segoe UI", 11)).pack(anchor="w", pady=(0, 18))
        row = tk.Frame(self.content, bg="#f3f6fb")
        row.pack(fill="x")
        for title, value, detail, color in [("Saved drafts", str(len(self.drafts)), "Local proposal drafts", "#5b6ee1"),
                                            ("Live Upwork jobs", str(sum(len(p['jobs']) for s in self.job_searches.values() for p in s.pages)), "Loaded from Upwork in this session", "#13a88a"),
                                            ("Workspace mode", self.t("readonly"), "No account changes", "#e79a28")]:
            tile = tk.Frame(row, bg="white", highlightbackground="#e0e7f0", highlightthickness=1)
            tile.pack(side="left", fill="both", expand=True, padx=(0, 10), pady=8)
            tk.Label(tile, text=title, bg="white", fg="#63758b", font=("Segoe UI", 10)).pack(anchor="w", padx=16, pady=(14, 4))
            tk.Label(tile, text=value, bg="white", fg=color, font=("Segoe UI", 19, "bold")).pack(anchor="w", padx=16)
            tk.Label(tile, text=detail, bg="white", fg="#8291a4", font=("Segoe UI", 9)).pack(anchor="w", padx=16, pady=(0, 14))
        self.card(self.content, self.t("connected"), "Codex CLI and configured Upwork MCP can be checked from Reports. Live account data is only fetched on request.")
        self.card(self.content, "Privacy", "Drafts and activity logs remain in this project folder. No passwords or OAuth tokens are stored by the app.")

    def page_jobs(self):
        self.card(self.content, self.t("search_title"), self.t("search_hint"))
        self.job_form = tk.Frame(self.content, bg="#f3f6fb"); self.job_form.pack(fill="x", pady=(4, 8))
        row = tk.Frame(self.job_form, bg="#f3f6fb"); row.pack(fill="x", pady=3)
        tk.Label(row, text="Keywords (optional)", bg="#f3f6fb").pack(side="left")
        self.live_job_query = tk.Entry(row, font=("Segoe UI", 10), relief="flat", bg="white")
        self.live_job_query.pack(side="left", fill="x", expand=True, ipady=6, padx=6)
        tk.Label(row, text="Feed", bg="#f3f6fb").pack(side="left", padx=(6, 2))
        self.job_mode = ttk.Combobox(row, state="readonly", width=16, values=("Best match", "Most recent"))
        self.job_mode.set("Best match"); self.job_mode.pack(side="left")
        row2 = tk.Frame(self.job_form, bg="#f3f6fb"); row2.pack(fill="x", pady=3)
        tk.Label(row2, text="Skills (optional, comma separated)", bg="#f3f6fb").pack(side="left")
        self.job_skills = tk.Entry(row2, font=("Segoe UI", 10), relief="flat", bg="white")
        self.job_skills.pack(side="left", fill="x", expand=True, ipady=6, padx=6)
        tk.Label(row2, text="Type", bg="#f3f6fb").pack(side="left", padx=(5, 2))
        self.job_type_filter = ttk.Combobox(row2, state="readonly", width=12, values=("Any", "Hourly", "Fixed"))
        self.job_type_filter.set("Any"); self.job_type_filter.pack(side="left")
        tk.Label(row2, text="Experience", bg="#f3f6fb").pack(side="left", padx=(5, 2))
        self.job_exp_filter = ttk.Combobox(row2, state="readonly", width=14, values=("Any", "Entry level", "Intermediate", "Expert"))
        self.job_exp_filter.set("Any"); self.job_exp_filter.pack(side="left")
        actions = tk.Frame(self.job_form, bg="#f3f6fb"); actions.pack(fill="x", pady=4)
        tk.Button(actions, text="Search live Upwork", command=self.live_job_search, bg="#3168d5", fg="white", relief="flat", padx=12, pady=7).pack(side="left")
        tk.Button(actions, text="Refresh current search", command=self.refresh_live_search, bg="#e6edf7", relief="flat", padx=10, pady=7).pack(side="left", padx=5)
        self.jobs_progress = ttk.Progressbar(actions, mode="indeterminate", length=150)
        self.jobs_operation_var = tk.StringVar(value="Idle")
        tk.Label(actions, textvariable=self.jobs_operation_var, bg="#f3f6fb").pack(side="left", padx=8)
        self.jobs_cancel_button = tk.Button(actions, text="Cancel", command=self.cancel_job_operation, bg="#f5dddd", relief="flat", padx=9, pady=6)
        self.jobs_cancel_button.pack(side="right"); self.jobs_cancel_button.pack_forget()
        self.jobs_connection_var = tk.StringVar()
        tk.Label(self.content, textvariable=self.jobs_connection_var, bg="#e9eff8", fg="#263d5a", anchor="w", padx=10, pady=5).pack(fill="x", pady=(0, 5))
        self.jobs_result_count = tk.StringVar()
        tk.Label(self.content, textvariable=self.jobs_result_count, bg="#f3f6fb", anchor="w").pack(fill="x")
        self.jobs_pager = tk.Frame(self.content, bg="#f3f6fb"); self.jobs_pager.pack(fill="x")
        self.jobs_prev = tk.Button(self.jobs_pager, text="← Previous", command=self.previous_job_page, relief="flat")
        self.jobs_prev.pack(side="left")
        self.jobs_next = tk.Button(self.jobs_pager, text="Next →", command=self.next_job_page, relief="flat")
        self.jobs_next.pack(side="left", padx=6)
        self.job_ui_generation += 1
        self.jobs_results = self._scrollable_frame(self.content)
        if self.job_search and self.job_search.current:
            self.render_live_jobs()
        else:
            self._render_job_page_state()
        if self.job_task_active:
            self._set_job_operation(self.job_task_label, True)

    def _scrollable_frame(self, parent):
        wrapper = tk.Frame(parent, bg="#f3f6fb"); wrapper.pack(fill="both", expand=True)
        canvas = tk.Canvas(wrapper, bg="#f3f6fb", highlightthickness=0)
        scrollbar = ttk.Scrollbar(wrapper, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y"); canvas.pack(side="left", fill="both", expand=True)
        inner = tk.Frame(canvas, bg="#f3f6fb")
        window = canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(window, width=e.width))
        return inner

    def _search_criteria(self):
        query = self.live_job_query.get().strip()
        params: dict[str, Any] = {"limit": 10}
        if query: params["query"] = query
        skills = [part.strip() for part in self.job_skills.get().split(",") if part.strip()]
        if skills: params["skills"] = skills[:5]
        job_type = {"Hourly": "hourly", "Fixed": "fixed"}.get(self.job_type_filter.get())
        experience = {"Entry level": "entry_level", "Intermediate": "intermediate", "Expert": "expert"}.get(self.job_exp_filter.get())
        if job_type: params["job_type"] = job_type
        if experience: params["experience_level"] = experience
        has_filters = any(k in params for k in ("skills", "job_type", "experience_level"))
        if query or has_filters:
            return "search", params
        mode = "most_recent" if self.job_mode.get() == "Most recent" else "best_match"
        return "smart_search", {"limit": 10, "mode": mode}

    def live_job_search(self):
        if self.job_task_active: return
        action, params = self._search_criteria()
        key = json.dumps([action, params], sort_keys=True, ensure_ascii=False)
        # Search is an explicit live read. Cached sessions are shown on navigation;
        # pressing Search again always asks MCP for a fresh first page.
        session = JobSearchSession(action, dict(params))
        self.job_pending_key = key
        self._request_job_page(session, None, "Searching Upwork jobs…", new_search=True)

    def refresh_live_search(self):
        if self.job_task_active: return
        action, params = self._search_criteria()
        key = json.dumps([action, params], sort_keys=True, ensure_ascii=False)
        self.job_pending_key = key
        self._request_job_page(JobSearchSession(action, dict(params)), None, "Refreshing Upwork search…", new_search=True)

    def _request_job_page(self, session, cursor, label, new_search=False):
        params = dict(session.params)
        if cursor: params["cursor"] = cursor
        self.job_pending_session = session
        self.job_pending_cursor = cursor
        self._start_job_operation(label, lambda cancel: self.adapter.call("find_jobs", {"action": session.action, "params": params}, cancel_event=cancel),
                                  lambda result: self._accept_job_page(result, new_search))

    def _start_job_operation(self, label, work, on_success):
        if self.job_task_active:
            self.status_var.set("Another operation is already running. Wait for it or cancel it.")
            return False
        self.job_task_id += 1; task_id = self.job_task_id
        self.job_cancel_event = threading.Event(); self.job_task_active = True
        self.job_task_label = label
        self.job_task_success = on_success
        # Generic page operations have callbacks that render explicit unavailable states.
        # Job-search callbacks are excluded because their payload parsers require success.
        self.job_task_error = on_success if self.page != "jobs" else None
        self._set_job_operation(label, True)
        def run():
            try: result = work(self.job_cancel_event)
            except Exception as exc:
                from mcp_adapter import AdapterResult
                result = AdapterResult(False, error=f"{type(exc).__name__}: {exc}")
            self.job_task_queue.put((task_id, result))
        threading.Thread(target=run, name="upwork-read", daemon=True).start()
        self._poll_after_id = self.root.after(100, self._poll_job_operation)
        return True

    def _set_job_operation(self, label, active):
        try:
            self.jobs_operation_var.set(label if active else "Idle")
            if active:
                self.jobs_progress.pack(side="left", padx=6); self.jobs_progress.start(12)
                self.jobs_cancel_button.pack(side="right")
            else:
                self.jobs_progress.stop(); self.jobs_progress.pack_forget(); self.jobs_cancel_button.pack_forget()
        except (AttributeError, tk.TclError): pass

    def cancel_job_operation(self):
        if self.job_cancel_event and self.job_task_active:
            self.job_cancel_event.set()
            self._set_job_operation("Cancelling current read…", True)

    def _poll_job_operation(self):
        self._poll_after_id = None
        try:
            if not self.root.winfo_exists(): return
        except tk.TclError: return
        try: task_id, result = self.job_task_queue.get_nowait()
        except queue.Empty:
            if self.job_task_active: self._poll_after_id = self.root.after(100, self._poll_job_operation)
            return
        if task_id != self.job_task_id: return
        callback = self.job_task_success
        error_callback = self.job_task_error
        self.job_task_active = False
        self.job_cancel_event = None
        self.job_task_success = None
        self.job_task_error = None
        self._set_job_operation("Idle", False)
        if result.cancelled:
            if self.page == "jobs" and hasattr(self, "jobs_connection_var"):
                self.jobs_connection_var.set("Read cancelled · no new data loaded")
            self.status_var.set("Upwork read cancelled")
        elif not result.ok:
            error = result.error or result.text or "MCP returned no error details."
            if self.page == "jobs" and hasattr(self, "jobs_connection_var"):
                self.jobs_connection_var.set("Upwork read unavailable · " + error)
                self.jobs_operation_var.set("Read failed")
            self.status_var.set("Upwork MCP read failed")
            logging.error("Background operation failed: %s", error)
            if error_callback:
                try:
                    error_callback(result)
                except Exception:
                    logging.exception("Could not render background operation error")
            self._render_job_page_state()
        else:
            try: callback(result)
            except Exception as exc:
                error = f"{type(exc).__name__}: {exc}"
                if self.page == "jobs" and hasattr(self, "jobs_connection_var"):
                    self.jobs_connection_var.set("Upwork returned an unexpected response · " + error)
                    self.jobs_operation_var.set("Response could not be parsed")
                logging.exception("Could not process Upwork response")
                self._render_job_page_state()

    def _accept_job_page(self, result, new_search):
        page = extract_job_page(decode_mcp_response(result.text))
        session = self.job_pending_session
        if session is None: raise JobReadError("Search session ended before the response arrived.")
        stored = session.add_page(page, self.job_pending_cursor)
        self.last_successful_read = datetime.now().astimezone().isoformat(timespec="seconds")
        if new_search:
            self.job_search = session
            self.job_search_key = self.job_pending_key
            if self.job_search_key: self.job_searches[self.job_search_key] = session
        self.live_jobs = stored["jobs"]
        self.jobs_connection_var.set(f"Connected · Upwork direct · last successful read {self.last_successful_read}")
        self.status_var.set("Upwork jobs loaded")
        self._render_job_page_state()
        self.render_live_jobs()
        logging.info("Live Upwork jobs loaded count=%s page=%s", len(stored["jobs"]), session.current_index + 1)

    def _render_job_page_state(self):
        if not hasattr(self, "jobs_next") or not self.jobs_next.winfo_exists(): return
        session = self.job_search
        current = session.current if session else None
        if current:
            self.jobs_result_count.set(f"{len(current['jobs'])} jobs on this page · {len(session.seen_ids)} unique jobs loaded · " + ("more pages available" if current["has_more"] else "last page"))
            self.jobs_prev.config(state="normal" if session.can_previous else "disabled")
            self.jobs_next.config(state="normal" if session.can_next else "disabled")
            if self.last_successful_read:
                self.jobs_connection_var.set(f"Upwork direct data · last successful read {self.last_successful_read}")
        else:
            self.jobs_result_count.set("No live Upwork results loaded.")
            self.jobs_prev.config(state="disabled"); self.jobs_next.config(state="disabled")

    def previous_job_page(self):
        if self.job_search and self.job_search.previous():
            self.live_jobs = self.job_search.current["jobs"]
            self._render_job_page_state(); self.render_live_jobs()

    def next_job_page(self):
        if not self.job_search or self.job_task_active: return
        cached = self.job_search.cached_next()
        if cached:
            self.live_jobs = cached["jobs"]; self._render_job_page_state(); self.render_live_jobs(); return
        cursor = self.job_search.cursor_for_next()
        if cursor: self._request_job_page(self.job_search, cursor, "Loading next Upwork page…")

    def render_live_jobs(self):
        if not hasattr(self, "jobs_results") or not self.jobs_results.winfo_exists(): return
        for widget in self.jobs_results.winfo_children(): widget.destroy()
        for job in self.live_jobs:
            title = job.get("title") or job.get("job_title") or "Title unavailable"
            description = job.get("description_snippet") or "Description unavailable in the search response."
            item = tk.Frame(self.jobs_results, bg="white", highlightbackground="#e0e7f0", highlightthickness=1)
            item.pack(fill="x", pady=5)
            tk.Label(item, text=title, bg="white", fg="#172b45", font=("Segoe UI", 11, "bold"), anchor="w").pack(fill="x", padx=12, pady=(9, 2))
            tk.Label(item, text=f"LIVE · {job.get('budget', 'Budget unavailable')} · {job.get('experience_level', 'Experience unavailable')}\n{description}",
                     bg="white", fg="#62748b", font=("Segoe UI", 9), justify="left", wraplength=900, anchor="w").pack(fill="x", padx=12, pady=3)
            tk.Button(item, text="View full details", command=lambda j=job: self.show_job_details(j), bg="#e6edf7", relief="flat", padx=10, pady=5).pack(anchor="w", padx=12, pady=(2, 8))

    def show_job_details(self, job):
        if self.job_task_active:
            if hasattr(self, "jobs_connection_var"):
                self.jobs_connection_var.set("A read is already in progress. Wait for it or cancel before opening another item.")
            return
        job_id = job.get("id") or job.get("job_id")
        if not job_id:
            self.jobs_connection_var.set("Cannot load details: Upwork result did not include a job ID.")
            return
        self.job_ui_generation += 1
        generation = self.job_ui_generation
        self._start_job_operation("Loading full job details…",
            lambda cancel: self.adapter.call("find_jobs", {"action": "get", "params": {"id": str(job_id)}}, cancel_event=cancel),
            lambda result: self._render_full_job_details(result, job, generation))

    def _render_full_job_details(self, result, summary, generation):
        full = decode_mcp_response(result.text)
        self.last_successful_read = datetime.now().astimezone().isoformat(timespec="seconds")
        if self.page != "jobs" or generation != self.job_ui_generation:
            summary["_full_response"] = full
            return
        self.clear_content()
        tk.Button(self.content, text="← Back to live results", command=lambda: self.show_page("jobs"), bg="#e6edf7", relief="flat", padx=12, pady=7).pack(anchor="w", pady=(0, 8))
        tk.Label(self.content, text=summary.get("title") or summary.get("job_title") or "Title unavailable", bg="#f3f6fb", fg="#142943", font=("Segoe UI", 18, "bold"), wraplength=900).pack(anchor="w")
        tk.Label(self.content, text=f"Upwork direct · fetched {self.last_successful_read}", bg="#f3f6fb", fg="#17835e", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=5)
        outer = tk.Frame(self.content, bg="white", padx=12, pady=10); outer.pack(fill="both", expand=True)
        box = tk.Text(outer, wrap="word", font=("Segoe UI", 10), relief="flat", padx=10, pady=8); box.pack(fill="both", expand=True)
        box.insert("1.0", json.dumps(full, ensure_ascii=False, indent=2))
        box.configure(state="disabled")
        self.jobs_connection_var.set(f"Details read from Upwork · {self.last_successful_read}")

    def render_jobs(self):
        """Compatibility shim: production search results always come from Upwork MCP."""
        if self.job_search and self.job_search.current: self.render_live_jobs()

    def page_proposals(self):
        self.card(self.content, self.t("proposal_title"), "Drafting is local. Review all claims before using them.")
        self.field("job_title", 1)
        self.field("job_desc", 4)
        self.field("skills", 3)
        btnrow = tk.Frame(self.content, bg="#f3f6fb"); btnrow.pack(fill="x", pady=8)
        tk.Button(btnrow, text=self.t("generate"), command=self.generate_proposal, bg="#3168d5", fg="white", relief="flat", padx=14, pady=9).pack(side="left", padx=(0, 8))
        tk.Button(btnrow, text=self.t("translate"), command=self.translate_proposal, bg="#e6edf7", fg="#263d5a", relief="flat", padx=14, pady=9).pack(side="left", padx=8)
        tk.Button(btnrow, text=self.t("save"), command=self.save_proposal, bg="#e6edf7", fg="#263d5a", relief="flat", padx=14, pady=9).pack(side="left", padx=8)
        self.proposal_text = tk.Text(self.content, height=9, wrap="word", font=("Segoe UI", 10), relief="flat", padx=12, pady=12)
        self.proposal_text.pack(fill="both", expand=True, pady=6)
        self.card(self.content, self.t("drafts"), f"{len(self.drafts)} {self.t('local')}")

    def field(self, key, height):
        tk.Label(self.content, text=self.t(key), bg="#f3f6fb", fg="#435974", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(8, 4))
        widget = tk.Text(self.content, height=height, wrap="word", font=("Segoe UI", 10), relief="flat", padx=10, pady=8)
        widget.pack(fill="x")
        setattr(self, "field_" + key, widget)

    def generate_proposal(self):
        title = self.field_job_title.get("1.0", "end").strip()
        desc = self.field_job_desc.get("1.0", "end").strip()
        skills = self.field_skills.get("1.0", "end").strip()
        if not any((title, desc, skills)):
            self.status_var.set("Enter actual job details and verified experience before drafting.")
            return
        source = json.dumps({"job_title": title, "client_needs": desc,
                             "freelancer_experience": skills}, ensure_ascii=False)
        self.status_var.set("Drafting with Codex…")
        target = self.proposal_text
        self._start_job_operation(
            "Generating proposal draft…",
            lambda cancel: self.adapter.text_task(
                "Write a concise, professional English Upwork proposal using only facts in the source data. "
                "Do not invent credentials, years, results, promises, or portfolio examples. Address the client needs, "
                "suggest a practical next step, and return only the proposal draft.", source, cancel_event=cancel),
            lambda result: self._accept_proposal_draft(result, target))

    def _accept_proposal_draft(self, result, target):
        if not result.ok or not result.text.strip():
            self.status_var.set("Proposal generation unavailable; no fallback text was inserted.")
            messagebox.showwarning("Proposal draft", result.error or "Codex returned no draft.")
            return
        try:
            if not target.winfo_exists():
                return
            target.delete("1.0", "end")
            target.insert("1.0", result.text.strip())
            self.status_var.set("AI proposal draft ready; save locally only after review.")
        except tk.TclError:
            return

    def translate_proposal(self):
        source = self.proposal_text.get("1.0", "end").strip()
        if not source:
            self.status_var.set("There is no proposal text to translate.")
            return
        target = self.proposal_text
        self._start_job_operation(
            "Translating proposal…",
            lambda cancel: self.adapter.text_task(
                "Translate the source text into clear Modern Standard Arabic. Preserve meaning and tone.", source,
                cancel_event=cancel),
            lambda result: self._append_translation(target, result, "Proposal"))

    def _append_translation(self, widget, result, label):
        try:
            if not widget.winfo_exists():
                return
            if result.ok and result.text.strip():
                widget.insert("end", "\n\n--- Arabic draft ---\n" + result.text.strip())
                self.status_var.set(f"{label} translated; original text preserved.")
            else:
                self.status_var.set(f"{label} translation unavailable; original text preserved.")
                messagebox.showinfo("Translation", result.error or "No translation was returned.")
        except tk.TclError:
            return

    def save_proposal(self):
        self.drafts.append({"created": datetime.now().isoformat(timespec="seconds"), "title": self.field_job_title.get("1.0", "end").strip(), "text": self.proposal_text.get("1.0", "end").strip()})
        self.save_drafts_file(); logging.info("Saved local proposal draft")
        self.status_var.set("Draft saved locally")

    def page_messages(self):
        self.card(self.content, self.t("message_title"), self.t("message_hint"))
        tk.Label(self.content, text="Paste actual client message / ألصق رسالة العميل الفعلية", bg="#f3f6fb", fg="#435974",
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(8, 4))
        self.reply_text = tk.Text(self.content, height=5, wrap="word", font=("Segoe UI", 10), relief="flat", padx=10, pady=8)
        self.reply_text.pack(fill="x")
        row = tk.Frame(self.content, bg="#f3f6fb"); row.pack(fill="x", pady=7)
        tk.Button(row, text="Generate reply / إنشاء رد", command=self.suggest_reply, bg="#e6edf7", fg="#263d5a", relief="flat", padx=12, pady=8).pack(side="left", padx=(0, 8))
        tk.Button(row, text="Translate to Arabic / ترجمة", command=self.translate_reply, bg="#e6edf7", fg="#263d5a", relief="flat", padx=12, pady=8).pack(side="left")
        self.read_panel("get_messages", {"action": "list_rooms", "params": {"limit": 10}})

    def suggest_reply(self):
        source = self.reply_text.get("1.0", "end").strip()
        if not source:
            self.status_var.set("Paste the actual client message into the reply box before requesting a suggestion.")
            return
        target = self.reply_text
        self._start_job_operation(
            "Drafting a reply from the supplied client message…",
            lambda cancel: self.adapter.text_task(
                "Draft a concise, professional English reply to the client's message below. "
                "Use only information in the message; do not invent commitments, facts, or project status. "
                "Return only the reply draft.", source, cancel_event=cancel),
            lambda result: self._replace_reply_draft(result, target))

    def _replace_reply_draft(self, result, target):
        try:
            if not target.winfo_exists():
                return
            if result.ok and result.text.strip():
                target.delete("1.0", "end")
                target.insert("1.0", result.text.strip())
                self.status_var.set("Reply draft generated from the supplied message.")
            else:
                self.status_var.set("Reply suggestion unavailable; supplied text was preserved.")
                messagebox.showinfo("Reply suggestion", result.error or "No reply was returned.")
        except tk.TclError:
            return

    def translate_reply(self):
        source = self.reply_text.get("1.0", "end").strip()
        if not source:
            self.status_var.set("There is no reply text to translate.")
            return
        target = self.reply_text
        self._start_job_operation(
            "Translating reply…",
            lambda cancel: self.adapter.text_task(
                "Translate the source text into clear Modern Standard Arabic. Preserve meaning and tone.", source,
                cancel_event=cancel),
            lambda result: self._append_translation(target, result, "Reply"))

    def page_contracts(self):
        self.card(self.content, self.t("contracts"), self.t("contracts_hint"))
        self.read_panel("list_contracts", {"action": "search", "params": {"limit": 25}})
        tk.Label(self.content, text="Milestone contract ID (from contract results)", bg="#f3f6fb",
                 fg="#435974", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(9, 4))
        self.contract_id = tk.Entry(self.content, font=("Segoe UI", 10), relief="flat", bg="white")
        self.contract_id.pack(fill="x", ipady=8)
        tk.Button(self.content, text="Read milestones / قراءة المراحل", command=self.read_milestones,
                  bg="#e6edf7", fg="#263d5a", relief="flat", padx=12, pady=8).pack(anchor="w", pady=7)

    def read_milestones(self):
        contract_id = self.contract_id.get().strip()
        if not contract_id:
            self.status_var.set("Enter a contract ID from the read-only contract results")
            return
        self.read_tool("list_milestones", {"action": "list", "params": {"contract_id": contract_id}})
    def page_profile(self):
        self.card(self.content, self.t("profile"), "Local editable draft only. Saving here never updates Upwork. Empty items mean no source data was supplied.")
        self.profile_widgets = {}
        fields = [("headline", "Headline"), ("overview", "Overview"), ("skills", "Skills — one per line"),
                  ("work_history", "Work history — factual items"), ("certifications", "Certifications"),
                  ("education", "Education"), ("portfolio", "Portfolio projects"), ("project_catalog", "Project Catalog services")]
        for key, label in fields:
            tk.Label(self.content, text=label, bg="#f3f6fb", fg="#435974", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(3, 1))
            box = tk.Text(self.content, height=2 if key in ("headline", "overview") else 3, wrap="word", font=("Segoe UI", 9), relief="flat")
            box.pack(fill="x")
            value = self.profile_data.get(key, "")
            box.insert("1.0", value if isinstance(value, str) else "\n".join(str(x) for x in value))
            self.profile_widgets[key] = box
        row = tk.Frame(self.content, bg="#f3f6fb"); row.pack(fill="x", pady=5)
        actions = [("Save local draft", self.save_profile_notes), ("Preview EN / AR", self.preview_profile),
                   ("AI suggestions", self.suggest_profile), ("Read Upwork profile", self.compare_profile), ("Backup JSON", self.export_profile_backup)]
        for label, action in actions: tk.Button(row, text=label, command=action, bg="#e6edf7", relief="flat", padx=7, pady=5).pack(side="left", padx=2)

    def save_profile_notes(self):
        value = {key: box.get("1.0", "end").strip() for key, box in self.profile_widgets.items()}
        for key in PROFILE_FIELDS:
            if key not in ("headline", "overview"): value[key] = [x.strip() for x in value[key].splitlines() if x.strip()]
        self.profile_data = value
        save_profile(PROFILE_FILE, value)
        logging.info("Saved local profile draft")
        self.status_var.set("Profile draft saved locally")

    def preview_profile(self):
        self.save_profile_notes()
        win = tk.Toplevel(self.root); win.title("Profile preview / معاينة الملف الشخصي"); win.geometry("750x600")
        source = "\n\n".join(f"{key.replace('_',' ').title()}\n{value if isinstance(value, str) else chr(10).join(value)}" for key, value in self.profile_data.items() if value)
        tk.Label(win, text="English source draft", font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=12, pady=(10, 2))
        english = tk.Text(win, height=12, wrap="word"); english.pack(fill="both", expand=True, padx=12); english.insert("1.0", source)
        tk.Label(win, text="Arabic translation preview", font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=12, pady=(10, 2))
        arabic = tk.Text(win, height=12, wrap="word"); arabic.pack(fill="both", expand=True, padx=12)
        self._start_job_operation(
            "Translating profile preview…",
            lambda cancel: self.adapter.text_task(
                "Translate this profile draft into clear Modern Standard Arabic. Preserve every fact, qualification, name, and uncertainty. Do not add or infer information.", source,
                cancel_event=cancel),
            lambda result: self._set_profile_translation(arabic, result))

    def _set_profile_translation(self, widget, result):
        try:
            if not widget.winfo_exists():
                return
            if result.ok and result.text.strip():
                widget.insert("1.0", result.text.strip())
            else:
                widget.insert("1.0", "Arabic translation unavailable. The English source remains unchanged.\n" + (result.error or "No translation returned.")[:500])
        except tk.TclError:
            return

    def suggest_profile(self):
        self.save_profile_notes()
        if not any(self.profile_data.values()):
            self.status_var.set("No local profile information is available for AI suggestions.")
            return
        source = json.dumps(self.profile_data, ensure_ascii=False)
        self._start_job_operation(
            "Reviewing profile draft…",
            lambda cancel: self.adapter.text_task(
                "Suggest truthful profile improvements using only facts explicitly supplied. Flag missing evidence; do not invent credentials, jobs, or results.", source,
                cancel_event=cancel),
            lambda result: self._show_profile_suggestions(result))

    def _show_profile_suggestions(self, result):
        messagebox.showinfo("Suggestions", result.text if result.ok else "AI unavailable: " + (result.error or "No result.")[:500])

    def compare_profile(self):
        self.profile_read_box = tk.Text(self.content, height=9, wrap="word", font=("Consolas", 9), relief="flat")
        self.profile_read_box.pack(fill="both", expand=True)
        target = self.profile_read_box
        self._start_job_operation(
            "Reading Upwork profile…",
            lambda cancel: self.adapter.call("get_profile", {"action": "get"}, cancel_event=cancel),
            lambda result: self._finish_profile_comparison(target, result))

    def _finish_profile_comparison(self, widget, result):
        try:
            if not widget.winfo_exists():
                return
            widget.insert("1.0", result.text if result.ok else "Upwork profile unavailable through MCP: " + (result.error or "No result."))
        except tk.TclError:
            return

    def export_profile_backup(self):
        self.save_profile_notes()
        path = filedialog.asksaveasfilename(defaultextension=".json", initialfile="profile-backup.json")
        if path: save_profile(Path(path), self.profile_data)

    def page_team(self):
        self.card(self.content, self.t("team"), "Local team records. Availability defaults to false; only proven skills count toward coverage.")
        self.team_editor = tk.Text(self.content, wrap="word", font=("Consolas", 10)); self.team_editor.pack(fill="both", expand=True)
        self.team_editor.insert("1.0", json.dumps(self.team_data, ensure_ascii=False, indent=2))
        tk.Button(self.content, text="Save team", command=self.save_team, bg="#3168d5", fg="white", relief="flat", padx=12, pady=7).pack(anchor="w", pady=6)

    def save_team(self):
        try:
            value = json.loads(self.team_editor.get("1.0", "end"))
            if not isinstance(value, list): raise ValueError("Expected JSON array of members")
            self.team_data = value
            TEAM_FILE.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
            self.status_var.set("Team saved locally")
        except (json.JSONDecodeError, ValueError) as exc: messagebox.showerror("Team JSON", str(exc))

    def page_evaluate(self):
        self.card(self.content, self.t("evaluate"), "Uses only proven skills and explicitly available members. Incomplete requirements or missing budgets produce a conditional decision.")
        self.eval_input = tk.Text(self.content, height=10, wrap="word", font=("Consolas", 10)); self.eval_input.pack(fill="x")
        tk.Label(self.content, text="Paste a real Upwork job JSON from live search, or enter job requirements you supplied locally.", bg="#f3f6fb", anchor="w").pack(anchor="w")
        self.eval_output = tk.Text(self.content, height=12, wrap="word", font=("Consolas", 10)); self.eval_output.pack(fill="both", expand=True, pady=5)
        tk.Button(self.content, text="Evaluate", command=self.run_evaluation, bg="#3168d5", fg="white", relief="flat", padx=12, pady=7).pack(anchor="w")
        tk.Label(self.content, text="Document a real result for learning (requires a source reference)", bg="#f3f6fb", anchor="w").pack(anchor="w", pady=(8, 2))
        self.learning_input = tk.Text(self.content, height=5, wrap="word", font=("Consolas", 9)); self.learning_input.pack(fill="x")
        tk.Label(self.content, text="Enter a real outcome record as JSON. Required: job_id, outcome, source_reference.", bg="#f3f6fb", anchor="w").pack(anchor="w", pady=(2, 4))
        tk.Button(self.content, text="Record documented outcome", command=self.record_learning_outcome, bg="#e6edf7", relief="flat", padx=10, pady=6).pack(anchor="w", pady=4)

    def run_evaluation(self):
        try:
            job = json.loads(self.eval_input.get("1.0", "end"))
            if not isinstance(job, dict): raise ValueError("Expected one job object")
            known_live_ids = {
                str(item.get("id") or item.get("job_id"))
                for item in self.loaded_upwork_jobs()
                if item.get("id") is not None or item.get("job_id") is not None
            }
            record_source, job_id = classify_job_source(job, known_live_ids)
            decision = evaluate_opportunity(job, self.team_data)
            record_id = job_id or f"local:{datetime.now().isoformat(timespec='seconds')}"
            decision["new_record"] = self.opportunity_store.record(
                record_id, {"source": record_source, "evaluation": decision})
            self.eval_output.delete("1.0", "end"); self.eval_output.insert("1.0", json.dumps(decision, ensure_ascii=False, indent=2))
        except (json.JSONDecodeError, TypeError, ValueError) as exc: messagebox.showerror("Evaluation", str(exc))

    def record_learning_outcome(self):
        try:
            self.opportunity_store.record_outcome(json.loads(self.learning_input.get("1.0", "end")))
            self.status_var.set("Documented outcome recorded")
        except (json.JSONDecodeError, ValueError) as exc: messagebox.showerror("Learning record", str(exc))
    def page_finance(self):
        self.card(self.content, self.t("finance"), self.t("finance_hint"))
        self.read_panel("get_freelancer_financials", {"action": "summary"})
        tk.Button(self.content, text="Read available balance / قراءة الرصيد المتاح",
                  command=lambda: self.read_tool("get_freelancer_financials", {"action": "available_balance"}),
                  bg="#e6edf7", fg="#263d5a", relief="flat", padx=12, pady=8).pack(anchor="w", pady=7)

    def read_panel(self, tool, args):
        row = tk.Frame(self.content, bg="#f3f6fb"); row.pack(fill="x", pady=10)
        tk.Button(row, text=self.t("read_live"), command=lambda: self.read_tool(tool, args), bg="#3168d5", fg="white", relief="flat", padx=15, pady=9).pack(side="left")
        box = tk.Text(self.content, height=13, wrap="word", font=("Consolas", 9), relief="flat", padx=10, pady=10)
        box.pack(fill="both", expand=True)
        box.insert("1.0", "Read-only MCP query. Select the button to ask Codex CLI to use the configured tool.\n")
        setattr(self, "read_result", box)

    def read_tool(self, tool, args):
        if self.job_task_active:
            self.status_var.set("Another read is already running. Wait for it or cancel it.")
            return
        target = self.read_result
        self.status_var.set("Contacting Upwork MCP…")
        self._start_job_operation(
            f"Reading {tool}…",
            lambda cancel: self.adapter.call(tool, args, cancel_event=cancel),
            lambda result: self._finish_read_tool(tool, target, result))

    def _finish_read_tool(self, tool, target, result):
        try:
            if not target.winfo_exists():
                return
            target.delete("1.0", "end")
            target.insert("1.0", result.text if result.ok else (result.error or result.text or "Upwork data unavailable."))
            self.status_var.set("Read completed" if result.ok else "Upwork MCP read unavailable; see details")
            logging.info("Read-only MCP call %s result=%s", tool, "ok" if result.ok else "error")
        except tk.TclError:
            return

    def page_reports(self):
        self.card(self.content, self.t("reports"), self.t("reports_hint"))
        row = tk.Frame(self.content, bg="#f3f6fb"); row.pack(fill="x", pady=8)
        for label, method in [("export_html", self.export_html), ("export_csv", self.export_csv), ("export_pdf", self.export_pdf)]:
            tk.Button(row, text=self.t(label), command=method, bg="#3168d5", fg="white", relief="flat", padx=15, pady=10).pack(side="left", padx=(0, 8))
        tk.Button(row, text=self.t("check"), command=self.check_connection, bg="#e6edf7", fg="#263d5a", relief="flat", padx=15, pady=10).pack(side="left", padx=8)
        self.report_status = tk.Text(self.content, height=14, wrap="word", font=("Consolas", 9), relief="flat", padx=12, pady=12)
        self.report_status.pack(fill="both", expand=True)
        self.report_status.insert("end", f"{self.t('connected')}: Not checked\n")

    def check_connection(self):
        target = self.report_status
        self.status_var.set("Checking Codex CLI and Upwork MCP…")
        def work(_cancel):
            status = self.adapter.health_check()
            connected = bool(status.get("ok")) and status.get("mcp") == "configured" and status.get("auth") == "authenticated"
            return AdapterResult(connected, text=json.dumps(status, ensure_ascii=False, indent=2),
                                 error="" if connected else status.get("message", "Codex or Upwork MCP is unavailable."))
        self._start_job_operation(
            "Checking Codex and Upwork MCP…",
            work,
            lambda result: self._finish_connection_check(target, result))

    def _finish_connection_check(self, widget, result):
        try:
            if not widget.winfo_exists():
                return
            widget.delete("1.0", "end")
            widget.insert("1.0", result.text or result.error or "Connection status unavailable.")
            self.status_var.set("Connection check completed" if result.ok else "Codex or Upwork MCP unavailable; see details.")
            logging.info("Codex/MCP health check completed ok=%s", result.ok)
        except tk.TclError:
            return

    def snapshot(self):
        jobs = self.loaded_upwork_jobs()
        return {"generated": datetime.now().isoformat(timespec="seconds"), "mode": "read-only", "saved_drafts": len(self.drafts),
                "jobs_source": "Upwork MCP response cache" if jobs else "not_available", "jobs_loaded": len(jobs), "jobs": jobs}

    def loaded_upwork_jobs(self):
        seen, jobs = set(), []
        for session in self.job_searches.values():
            for page in session.pages:
                for job in page.get("jobs", []):
                    job_id = str(job.get("id") or job.get("job_id") or "")
                    if job_id and job_id not in seen:
                        seen.add(job_id); jobs.append(job)
        return jobs

    def export_csv(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")], initialfile="upwork-report.csv")
        if not path: return
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f); writer.writerow(["source", "job_id", "title", "description", "budget", "skills"])
            for job in self.loaded_upwork_jobs():
                skills = job.get("skills") or job.get("skills_required") or []
                writer.writerow(["Upwork MCP cache", job.get("id") or job.get("job_id", ""), job.get("title") or job.get("job_title", ""),
                                 job.get("description") or job.get("description_snippet", ""), job.get("budget", ""),
                                 ", ".join(skills) if isinstance(skills, list) else skills])
        self.status_var.set("CSV report exported")

    def export_html(self):
        path = filedialog.asksaveasfilename(defaultextension=".html", filetypes=[("HTML", "*.html")], initialfile="upwork-report.html")
        if not path: return
        jobs = "".join(f"<tr><td>{html.escape(str(j.get('title') or j.get('job_title') or 'Unavailable'))}</td><td>{html.escape(str(j.get('skills') or j.get('skills_required') or 'Unavailable'))}</td><td>{html.escape(str(j.get('budget', 'Unavailable')))}</td></tr>" for j in self.loaded_upwork_jobs())
        doc = f"<!doctype html><meta charset='utf-8'><title>Upwork Studio Report</title><style>body{{font:16px Segoe UI,Arial;max-width:900px;margin:50px auto;color:#172b45}}table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #ccd6e2;padding:12px;text-align:left}}th{{background:#eaf0f8}}</style><h1>Upwork Studio Report</h1><p>Generated {datetime.now():%Y-%m-%d %H:%M} · Read-only workspace · Saved drafts: {len(self.drafts)}</p><table><tr><th>Job</th><th>Skills</th><th>Budget</th></tr>{jobs}</table>"
        Path(path).write_text(doc, encoding="utf-8")
        self.status_var.set("HTML report exported")

    def export_pdf(self):
        chrome = self.find_chrome()
        if not chrome:
            messagebox.showerror("Google Chrome", "Google Chrome was not found. Install Chrome to export PDF."); return
        out = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF", "*.pdf")], initialfile="upwork-report.pdf")
        if not out: return
        html_path = APP_DIR / "data" / "report-print.html"
        jobs = "".join(f"<tr><td>{html.escape(str(j.get('title') or j.get('job_title') or 'Unavailable'))}</td><td>{html.escape(str(j.get('skills') or j.get('skills_required') or 'Unavailable'))}</td><td>{html.escape(str(j.get('budget', 'Unavailable')))}</td></tr>" for j in self.loaded_upwork_jobs())
        html_path.write_text(f"<meta charset='utf-8'><h1>Upwork Studio Report</h1><p>Read-only · Saved drafts: {len(self.drafts)}</p><table border='1' cellpadding='8'><tr><th>Job</th><th>Skills</th><th>Budget</th></tr>{jobs}</table>", encoding="utf-8")
        try:
            subprocess.run([chrome, "--headless", "--disable-gpu", f"--print-to-pdf={out}", html_path.resolve().as_uri()], timeout=45, check=True, capture_output=True)
            self.status_var.set("PDF report exported using Chrome")
        except (OSError, subprocess.SubprocessError) as exc:
            messagebox.showerror("PDF export", str(exc))

    def open_upwork_in_chrome(self):
        chrome = self.find_chrome()
        if not chrome:
            messagebox.showerror("Google Chrome", "Google Chrome was not found. Install Chrome before opening Upwork.")
            return
        try:
            subprocess.Popen([chrome, UPWORK_URL], close_fds=True)
            self.status_var.set("Opened Upwork in Google Chrome.")
        except OSError as exc:
            messagebox.showerror("Google Chrome", f"Could not open Upwork in Chrome: {exc}")
            self.status_var.set("Could not open Upwork in Chrome.")

    @staticmethod
    def find_chrome():
        candidates = [os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
                      r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                      r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"]
        return next((c for c in candidates if Path(c).exists()), None)


def main():
    LOG_DIR.mkdir(exist_ok=True)
    root = tk.Tk()
    UpworkStudio(root)
    root.mainloop()


if __name__ == "__main__":
    main()
