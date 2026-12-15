"""Standalone GUI bootstrapper for the Upwork AI Assistant Windows companion.

Upwork OAuth remains in the official locally installed Codex CLI. This GUI never
reads browser cookies or handles Upwork passwords/tokens.
"""
from __future__ import annotations

import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk

import httpx

from mcp_adapter import CodexMCPAdapter
from job_search import JobReadError, decode_mcp_response, normalize_upwork_job
from codex_runtime import resolve_codex_executable

APP_NAME = "Upwork AI Assistant"
APP_DIR = Path(os.getenv("LOCALAPPDATA", Path.home())) / "UpworkAIAssistant"
DEVICE_FILE = APP_DIR / "device.json"
SUPABASE_URL = "https://vwuzyxwmgrfwrdrwmirn.supabase.co"
SUPABASE_KEY = os.getenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_lhGPUo9uBXmp3X1aak8mqg_MsGhjMkz")
API_URL = "https://upwork-ai-assistant-api-pvoy.onrender.com"
URL_RE = re.compile(r"https?://[^\s\])<>]+")


def _extract_marketplace_description(payload: object) -> str:
    """Return the original description field from an Upwork detail response."""
    if not isinstance(payload, dict):
        return ""
    data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    posting = data.get("marketplaceJobPosting") if isinstance(data, dict) else None
    if not isinstance(posting, dict):
        posting = payload.get("marketplaceJobPosting")
    content = posting.get("content") if isinstance(posting, dict) else None
    description = content.get("description") if isinstance(content, dict) else None
    return description if isinstance(description, str) else ""


def _enrich_search_descriptions(adapter: CodexMCPAdapter, payload: object) -> object:
    """Fetch each missing full description from Upwork before saving search rows."""
    if isinstance(payload, list):
        rows = payload
        parent = None
        rows_key = None
    elif isinstance(payload, dict):
        rows_key = next((key for key in ("jobs", "results", "items")
                         if isinstance(payload.get(key), list)), None)
        if rows_key is None:
            return payload
        rows = payload[rows_key]
        parent = payload
    else:
        return payload

    errors = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        job_id = row.get("id") or row.get("job_id") or row.get("upwork_job_id")
        if not job_id:
            row["description_fetch_error"] = "Upwork search result did not include a job ID."
            continue
        try:
            try:
                current = normalize_upwork_job(row)
                if current.get("description_status") == "full" and current.get("description_clean"):
                    continue
            except JobReadError:
                pass
            detail = adapter.call("find_jobs", {
                "action": "get",
                "params": {"id": str(job_id)},
            })
            if not detail.ok:
                raise RuntimeError(detail.error or "Upwork detail lookup failed.")
            detail_payload = decode_mcp_response(detail.text)
            normalized = normalize_upwork_job(detail_payload)
            original = _extract_marketplace_description(detail_payload)
            if normalized.get("description_status") != "full" or not original:
                raise RuntimeError("Upwork did not return a complete original job description.")
            row.update({
                "description": original,
                "full_description": original,
                "description_clean": normalized["description_clean"],
                "description_status": "full",
            })
        except Exception as exc:
            reason = str(exc)[:700]
            row["description_fetch_error"] = reason
            errors.append({"job_id": str(job_id), "reason": reason})

    if errors and isinstance(parent, dict):
        parent["detail_fetch_errors"] = errors
    return rows if parent is None else parent


class AssistantSetup(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(APP_NAME + " — Windows Connector")
        self.geometry("720x590")
        self.minsize(640, 520)
        self.events: queue.Queue[tuple[str, str]] = queue.Queue()
        self.oauth_process: subprocess.Popen[str] | None = None
        self.app_token: str | None = None
        self.device_id: str | None = None
        self.polling = False
        self.stop_event = threading.Event()
        self.oauth_verified = False
        self._build()
        self.after(150, self._drain_events)

    def _build(self) -> None:
        root = ttk.Frame(self, padding=18)
        root.pack(fill="both", expand=True)
        ttk.Label(root, text="Upwork AI Assistant", font=("Segoe UI", 19, "bold")).pack(anchor="w")
        ttk.Label(root, text="إعداد الاتصال الآمن بجهاز Windows وحساب Upwork", font=("Segoe UI", 11)).pack(anchor="w", pady=(2, 12))

        self.status = tk.StringVar(value="الخطوة 1 من 2: المصادقة الرسمية مع Upwork")
        ttk.Label(root, textvariable=self.status, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 8))

        oauth_box = ttk.LabelFrame(root, text="أولاً: مصادقة Upwork", padding=10)
        oauth_box.pack(fill="x")
        ttk.Label(oauth_box, text="اضغط بدء المصادقة. سيفتح المتصفح الرسمي لتسجيل الدخول والموافقة.").pack(anchor="w")
        self.oauth_btn = ttk.Button(oauth_box, text="بدء مصادقة Upwork", command=self.start_oauth)
        self.oauth_btn.pack(anchor="w", pady=8)
        self.redirect_var = tk.StringVar()
        ttk.Label(oauth_box, text="بعد الموافقة، الصق رابط التحويل الكامل هنا إذا طلب Codex ذلك:").pack(anchor="w")
        redirect_row = ttk.Frame(oauth_box)
        redirect_row.pack(fill="x", pady=(4, 0))
        ttk.Entry(redirect_row, textvariable=self.redirect_var).pack(side="left", fill="x", expand=True)
        self.redirect_btn = ttk.Button(redirect_row, text="إرسال", command=self.submit_redirect, state="disabled")
        self.redirect_btn.pack(side="left", padx=(8, 0))

        app_box = ttk.LabelFrame(root, text="ثانياً: حساب التطبيق", padding=10)
        app_box.pack(fill="x", pady=12)
        ttk.Label(app_box, text="استخدم البريد وكلمة المرور نفسيهما اللذين تستخدمهما في موقع Upwork AI Assistant.").pack(anchor="w")
        form = ttk.Frame(app_box)
        form.pack(fill="x", pady=6)
        ttk.Label(form, text="البريد الإلكتروني").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=4)
        self.email = ttk.Entry(form, width=42)
        self.email.grid(row=0, column=1, sticky="ew", pady=4)
        ttk.Label(form, text="كلمة مرور التطبيق").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=4)
        self.password = ttk.Entry(form, width=42, show="•")
        self.password.grid(row=1, column=1, sticky="ew", pady=4)
        form.columnconfigure(1, weight=1)
        self.connect_btn = ttk.Button(app_box, text="تسجيل الجهاز والاتصال بالموقع", command=self.connect_app, state="disabled")
        self.connect_btn.pack(anchor="w", pady=(4, 0))

        self.log = tk.Text(root, height=11, wrap="word", state="disabled", font=("Consolas", 9))
        self.log.pack(fill="both", expand=True, pady=(4, 0))
        ttk.Label(root, text="لا تُدخل كلمة مرور Upwork هنا. لا تُقرأ ملفات تعريف الارتباط ولا تُرسل رموز Upwork إلى الخادم.").pack(anchor="w", pady=(8, 0))

    def write_log(self, message: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", message.rstrip() + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def start_oauth(self) -> None:
        if self.oauth_process and self.oauth_process.poll() is None:
            messagebox.showinfo(APP_NAME, "عملية المصادقة جارية بالفعل.")
            return
        codex = self._find_codex()
        if not codex:
            messagebox.showerror(APP_NAME, "تعذر تجهيز Codex CLI المضمّن. أعد تنزيل نسخة البرنامج من المصدر الرسمي.")
            self.write_log("لم يُعثر على Codex CLI المضمّن أو تثبيت رسمي صالح.")
            return
        self.write_log("تم تجهيز Codex CLI الرسمي المضمّن محلياً.")
        self.oauth_btn.configure(state="disabled")
        self.status.set("جارٍ بدء مصادقة Upwork...")
        threading.Thread(target=self._oauth_worker, args=(codex,), daemon=True).start()

    @staticmethod
    def _find_codex() -> str | None:
        return resolve_codex_executable(APP_DIR)

    def _oauth_worker(self, codex: str) -> None:
        try:
            subprocess.run([codex, "mcp", "add", "upwork", "--url", "https://mcp.upwork.com/mcp"],
                           capture_output=True, text=True, timeout=30, check=False)
            self.oauth_process = subprocess.Popen(
                [codex, "mcp", "login", "upwork", "--no-browser"],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", bufsize=1,
            )
            self.events.put(("log", "بدأت عملية OAuth الرسمية من Codex. اتبع التعليمات التالية."))
            assert self.oauth_process.stdout is not None
            for line in self.oauth_process.stdout:
                line = line.rstrip()
                self.events.put(("log", line))
                match = URL_RE.search(line)
                if match and "mcp.upwork.com" in match.group(0):
                    url = match.group(0).rstrip(".,")
                    self.events.put(("url", url))
            code = self.oauth_process.wait()
            self.events.put(("oauth_done", str(code)))
        except Exception as exc:
            self.events.put(("error", f"تعذر بدء المصادقة: {exc}"))

    def submit_redirect(self) -> None:
        process = self.oauth_process
        if not process or process.poll() is not None or process.stdin is None:
            messagebox.showwarning(APP_NAME, "لا توجد عملية OAuth تنتظر رابط التحويل.")
            return
        redirect = self.redirect_var.get().strip()
        if not redirect.startswith("http"):
            messagebox.showwarning(APP_NAME, "الصق رابط التحويل الكامل الذي يعرضه Codex.")
            return
        try:
            process.stdin.write(redirect + "\n")
            process.stdin.flush()
            self.redirect_btn.configure(state="disabled")
            self.write_log("تم إرسال رابط التحويل إلى Codex CLI محلياً.")
        except (OSError, BrokenPipeError) as exc:
            self.write_log(f"تعذر إرسال الرابط: {exc}")

    def connect_app(self) -> None:
        if not self.oauth_verified:
            messagebox.showwarning(APP_NAME, "أكمل مصادقة Upwork والتحقق منها أولاً.")
            return
        email = self.email.get().strip()
        password = self.password.get()
        if not email or not password:
            messagebox.showwarning(APP_NAME, "أدخل بيانات حساب التطبيق.")
            return
        self.connect_btn.configure(state="disabled")
        threading.Thread(target=self._connect_worker, args=(email, password), daemon=True).start()

    def _connect_worker(self, email: str, password: str) -> None:
        try:
            response = httpx.post(
                f"{SUPABASE_URL}/auth/v1/token", params={"grant_type": "password"},
                headers={"apikey": SUPABASE_KEY}, json={"email": email, "password": password}, timeout=25,
            )
            if response.status_code >= 400:
                raise RuntimeError("فشل تسجيل الدخول إلى حساب التطبيق. تحقق من البريد وكلمة المرور وتأكيد الحساب.")
            token = response.json().get("access_token")
            if not token:
                raise RuntimeError("لم يُرجع نظام المصادقة رمز جلسة صالحاً.")
            APP_DIR.mkdir(parents=True, exist_ok=True)
            headers = {"Authorization": f"Bearer {token}"}
            with httpx.Client(base_url=API_URL, timeout=25) as client:
                saved = {}
                try:
                    saved = json.loads(DEVICE_FILE.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    saved = {}
                device_id = saved.get("device_id") if isinstance(saved, dict) else None
                heartbeat = None
                if isinstance(device_id, str) and device_id:
                    heartbeat = client.post(f"/api/v1/agent-devices/{device_id}/heartbeat", headers=headers)
                if heartbeat is None or heartbeat.status_code >= 400:
                    devices = client.post("/api/v1/agent-devices", headers=headers,
                                          json={"device_name": os.getenv("COMPUTERNAME", "Windows device")})
                    if devices.status_code >= 400:
                        raise RuntimeError(f"تعذر تسجيل الجهاز في التطبيق ({devices.status_code}).")
                    data = devices.json()
                    if not isinstance(data, list) or not data:
                        raise RuntimeError("لم يُرجع الخادم جهازاً مسجلاً.")
                    device_id = data[0]["id"]
                    DEVICE_FILE.write_text(json.dumps({"device_id": device_id}, indent=2), encoding="utf-8")
                    heartbeat = client.post(f"/api/v1/agent-devices/{device_id}/heartbeat", headers=headers)
                if heartbeat.status_code >= 400:
                    raise RuntimeError("تعذر تأكيد اتصال الجهاز المسجل.")
            self.app_token = token
            self.device_id = device_id
            self.events.put(("connected", "تم تسجيل الدخول وتسجيل هذا الجهاز بنجاح."))
        except Exception as exc:
            self.events.put(("error", str(exc)))
        finally:
            password = ""

    def _drain_events(self) -> None:
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind == "log":
                    self.write_log(value)
                elif kind == "url":
                    self.redirect_btn.configure(state="normal")
                    self.write_log("يفتح البرنامج صفحة موافقة Upwork في المتصفح الافتراضي.")
                    webbrowser.open(value)
                elif kind == "oauth_done":
                    self.oauth_btn.configure(state="normal")
                    if value == "0":
                        self.status.set("تم إنهاء خطوة OAuth؛ جارٍ التحقق من الاتصال...")
                        threading.Thread(target=self._verify_oauth, daemon=True).start()
                    else:
                        self.status.set("لم تكتمل مصادقة Upwork.")
                        self.write_log("انتهت عملية OAuth دون نجاح. راجع الرسائل أعلاه.")
                elif kind == "oauth_verified":
                    self.oauth_verified = True
                    self.connect_btn.configure(state="normal")
                    self.status.set("تم التحقق من Upwork. أدخل حساب التطبيق لتسجيل الجهاز.")
                    self.write_log(value)
                elif kind == "connected":
                    self.connect_btn.configure(state="normal")
                    self.status.set("الجهاز متصل وجاهز لاستقبال طلبات البحث.")
                    self.write_log(value)
                    self.password.delete(0, "end")
                    ttk.Button(self, text="فتح موقع Upwork AI Assistant", command=lambda: webbrowser.open("https://upwork-ai-assistant-web-pvoy.onrender.com")).pack(pady=(0, 8))
                    self.write_log("افتح موقع Upwork AI Assistant وسجّل الدخول بالحساب نفسه. اترك هذا البرنامج مفتوحاً.")
                    if not self.polling:
                        self.polling = True
                        threading.Thread(target=self._poll_worker, daemon=True).start()
                elif kind == "error":
                    self.connect_btn.configure(state="normal")
                    self.oauth_btn.configure(state="normal")
                    self.status.set("تحتاج العملية إلى مراجعة.")
                    self.write_log("خطأ: " + value)
                    messagebox.showerror(APP_NAME, value)
        except queue.Empty:
            pass
        self.after(150, self._drain_events)

    def _verify_oauth(self) -> None:
        try:
            adapter = CodexMCPAdapter(executable=self._find_codex(), timeout=120, cwd=Path.home())
            status = adapter.health_check()
            if not status.get("ok") or status.get("mcp") != "configured":
                raise RuntimeError("لم يتم العثور على إعداد Upwork MCP في Codex.")
            result = adapter.call("list_accounts", {})
            if not result.ok:
                raise RuntimeError("لم ينجح التحقق المباشر من OAuth عبر list_accounts: " + result.error)
            self.events.put(("log", "تم التحقق من OAuth باستدعاء Upwork MCP للقراءة فقط (list_accounts)."))
            self.events.put(("oauth_verified", "تم التحقق من مصادقة Upwork بنجاح."))
        except Exception as exc:
            self.events.put(("error", str(exc)))

    def _poll_worker(self) -> None:
        adapter = CodexMCPAdapter(executable=self._find_codex(), timeout=120, cwd=Path.home())
        headers = {"Authorization": f"Bearer {self.app_token}"}
        self.events.put(("log", "الوكيل المحلي يعمل؛ ينتظر طلبات البحث التي ترسلها من الموقع."))
        with httpx.Client(base_url=API_URL, timeout=30) as client:
            while not self.stop_event.is_set():
                try:
                    client.post(f"/api/v1/agent-devices/{self.device_id}/heartbeat", headers=headers)
                    response = client.post(f"/api/v1/agent-devices/{self.device_id}/jobs/next", headers=headers)
                    response.raise_for_status()
                    payload = response.json()
                    job = payload[0] if isinstance(payload, list) and payload else None
                    if not job:
                        self.stop_event.wait(4)
                        continue
                    job_id = job.get("id")
                    request = job.get("request_payload") or {}
                    tool = request.get("tool")
                    arguments = request.get("arguments")
                    self.events.put(("log", f"استلام طلب بحث: {job_id}"))
                    if tool != "find_jobs" or not isinstance(arguments, dict) or arguments.get("action") not in {"search", "smart_search"}:
                        raise RuntimeError("تم رفض طلب لا يطابق عمليات البحث المسموح بها.")
                    result = adapter.call(tool, arguments)
                    if not result.ok:
                        client.patch(f"/api/v1/agent-jobs/{job_id}", headers=headers,
                                     json={"status": "failed", "error_message": (result.error or "MCP search failed")[:1000]}).raise_for_status()
                        self.events.put(("log", "تعذر تنفيذ طلب البحث: " + result.error))
                        continue
                    try:
                        data = decode_mcp_response(result.text)
                    except JobReadError as exc:
                        raise RuntimeError(
                            "Upwork MCP returned malformed or truncated JSON; refusing partial data: "
                            + str(exc)
                        ) from exc
                    if tool == "find_jobs" and arguments.get("action") in {"search", "smart_search"}:
                        data = _enrich_search_descriptions(adapter, data)
                    result_payload = {"results": data} if isinstance(data, list) else (
                        data if isinstance(data, dict) else {"data": data}
                    )
                    client.patch(f"/api/v1/agent-jobs/{job_id}", headers=headers,
                                 json={"status": "completed", "result_payload": result_payload}).raise_for_status()
                    self.events.put(("log", "اكتمل البحث وأُرسلت النتائج إلى مساحة المستخدم في الموقع."))
                except Exception as exc:
                    self.events.put(("log", "مشكلة اتصال/بحث: " + str(exc)))
                    self.stop_event.wait(8)

    def destroy(self) -> None:
        self.stop_event.set()
        if self.oauth_process and self.oauth_process.poll() is None:
            self.oauth_process.terminate()
        super().destroy()


if __name__ == "__main__":
    APP_DIR.mkdir(parents=True, exist_ok=True)
    app = AssistantSetup()
    app.mainloop()
