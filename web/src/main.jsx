import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { createClient } from "@supabase/supabase-js";
import "./styles.css";
import { getJobDescription, mergeJobPayload } from "./job-data.js";
import { appendToast, createToast } from "./ui-state.js";
import { formatUpworkPublishedAt, getUpworkPublishedAt } from "./upwork-publication-date.js";

const initialFilters = {
  q: "", payment_type: "", experience_level: "", min_budget: "",
  max_budget: "", skills: "", posted_within_days: "", project_duration: "",
  hours_per_week: "", client_country: "", client_payment_verified: "",
  min_client_hire_rate: "", min_client_spend: "", max_proposals: "",
  contract_to_hire: "", sort_by: "newest"
};
const SAVED_SEARCHES_KEY = "upwork-ai-assistant.saved-searches.v1";
const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
// Public browser credentials for this dedicated Upwork Supabase project.
// Deployment environment variables can override these defaults.
// Never place a service_role/secret key in this file or in browser code.
const supabaseUrl = import.meta.env.VITE_SUPABASE_URL || "https://vwuzyxwmgrfwrdrwmirn.supabase.co";
const supabaseAnonKey = import.meta.env.VITE_SUPABASE_ANON_KEY || "sb_publishable_lhGPUo9uBXmp3X1aak8mqg_MsGhjMkz";
const supabase = supabaseUrl && supabaseAnonKey
  ? createClient(supabaseUrl, supabaseAnonKey)
  : null;

function readLocalSearches() {
  try {
    const value = JSON.parse(localStorage.getItem(SAVED_SEARCHES_KEY) || "[]");
    return Array.isArray(value) ? value.filter((item) => item && typeof item.name === "string" && item.filters) : [];
  } catch {
    return [];
  }
}

function displayJobValue(value) {
  if (typeof value === "string" || typeof value === "number") return String(value);
  if (Array.isArray(value)) return value.map(displayJobValue).filter(Boolean).join("، ");
  return "";
}
function sanitizeJobText(value) {
  return displayJobValue(value).replace(/<\/?untrusted_participant_content>/gi, "").trim();
}
function formatExperienceLabel(value) {
  const raw = displayJobValue(value).trim();
  const labels = {
    entry_level: "مبتدئ",
    intermediate: "متوسط",
    expert: "خبير",
    full_time: "دوام كامل",
    part_time: "دوام جزئي"
  };
  return labels[raw.toLowerCase()] || raw;
}
function formatRelativeArabicDate(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  const seconds = Math.round((date.getTime() - Date.now()) / 1000);
  const abs = Math.abs(seconds);
  const rtf = new Intl.RelativeTimeFormat("ar", { numeric: "auto" });
  if (abs < 60) return rtf.format(Math.round(seconds), "second");
  if (abs < 3600) return rtf.format(Math.round(seconds / 60), "minute");
  if (abs < 86400) return rtf.format(Math.round(seconds / 3600), "hour");
  if (abs < 604800) return rtf.format(Math.round(seconds / 86400), "day");
  return date.toLocaleDateString("ar", { year: "numeric", month: "short", day: "numeric" });
}
function formatProposalCount(value) {
  const raw = displayJobValue(value).trim();
  if (!raw) return "";
  const match = raw.match(/\d+/);
  if (!match) return raw;
  const number = Number(match[0]);
  const localized = raw.replace(/\d+/g, (digits) => Number(digits).toLocaleString("ar"));
  return localized.includes("+") ? `${localized} عرض` : `${localized} عرضاً`;
}
function getStableJobId(item) {
  return String(item?.upwork_job_id || item?.id || item?.job_id || item?.external_job_id || item?.url || item?.job_url || item?.link || "");
}

function App() {
  const [health, setHealth] = useState("checking");
  const [activePage, setActivePage] = useState("opportunities");
  const [toasts, setToasts] = useState([]);
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const [browserNotifications, setBrowserNotifications] = useState(() => localStorage.getItem("upwork-ai.browser-notifications") === "true");
  const [agentStatus, setAgentStatus] = useState("checking");
  const [agentLastSeen, setAgentLastSeen] = useState(null);
  const [projectEditingId, setProjectEditingId] = useState(null);
  const [localOpportunityEditingId, setLocalOpportunityEditingId] = useState(null);
  const [opportunitySourceConnected, setOpportunitySourceConnected] = useState(false);
  const [filters, setFilters] = useState(initialFilters);
  const [savedSearches, setSavedSearches] = useState(() => supabase ? [] : readLocalSearches());
  const [savedSearchName, setSavedSearchName] = useState("");
  const [savedSearchEditingId, setSavedSearchEditingId] = useState(null);
  const [theme, setTheme] = useState(() => localStorage.getItem("upwork-ai.theme") || "dark");
  const [sourceMessage, setSourceMessage] = useState("جارٍ التحقق من اتصال الخدمة...");
  const [loading, setLoading] = useState(false);
  const [session, setSession] = useState(null);
  const [authMode, setAuthMode] = useState("signin");
  const [authEmail, setAuthEmail] = useState("");
  const [authPassword, setAuthPassword] = useState("");
  const [authBusy, setAuthBusy] = useState(false);
  const [authMessage, setAuthMessage] = useState("");
  const [projects, setProjects] = useState([]);
  const [projectTitle, setProjectTitle] = useState("");
  const [projectDescription, setProjectDescription] = useState("");
  const [projectTasks, setProjectTasks] = useState({});
  const [taskDrafts, setTaskDrafts] = useState({});
  const [taskStatusFilter, setTaskStatusFilter] = useState("all");
  const [proposalTitle, setProposalTitle] = useState("");
  const [proposalEditingId, setProposalEditingId] = useState(null);
  const [proposalUpworkJobId, setProposalUpworkJobId] = useState(null);
  const [proposalEditorOpen, setProposalEditorOpen] = useState(false);
  const [proposalListSearch, setProposalListSearch] = useState("");
  const [proposalStatusFilter, setProposalStatusFilter] = useState("all");
  const [proposalMobileTab, setProposalMobileTab] = useState("english");
  const [proposalCopied, setProposalCopied] = useState(false);
  const [proposalEnglish, setProposalEnglish] = useState("");
  const [proposalArabic, setProposalArabic] = useState("");
  const [proposalDescription, setProposalDescription] = useState("");
  const [proposals, setProposals] = useState([]);
  const [workspaceMessage, setWorkspaceMessage] = useState("");
  const [profile, setProfile] = useState({ display_name: "", experience_level: "", english_level: "", has_certifications: "", service_categories: "", skills: "", profile_summary_en: "", profile_summary_ar: "", upwork_title: "", upwork_hourly_rate: "", upwork_profile_url: "", upwork_overview: "", portfolio_items: [] });
  const [portfolioDraft, setPortfolioDraft] = useState({ title: "", role: "Full-Stack Developer", description: "", project_url: "", skills: "" });
  const [profileBusy, setProfileBusy] = useState(false);
  const [localOpportunities, setLocalOpportunities] = useState([]);
  const [localOpportunityTitle, setLocalOpportunityTitle] = useState("");
  const [localOpportunityDescription, setLocalOpportunityDescription] = useState("");
  const [opportunityAnalysis, setOpportunityAnalysis] = useState({});
  const [opportunityBusy, setOpportunityBusy] = useState({});
  const [proposalBusy, setProposalBusy] = useState(false);
  const [clientAnalysisBusy, setClientAnalysisBusy] = useState(false);
  const [opportunityDecisions, setOpportunityDecisions] = useState({});
  const [savedOpportunities, setSavedOpportunities] = useState([]);
  const [ignoredOpportunities, setIgnoredOpportunities] = useState([]);
  const [decisionsLoading, setDecisionsLoading] = useState(false);
  const [geminiTestBusy, setGeminiTestBusy] = useState(false);
  const [geminiTestMessage, setGeminiTestMessage] = useState("");
  const [clients, setClients] = useState([]);
  const [clientName, setClientName] = useState("");
  const [selectedClientId, setSelectedClientId] = useState("");
  const [clientMessage, setClientMessage] = useState("");
  const [clientMessages, setClientMessages] = useState([]);
  const [clientAnalysis, setClientAnalysis] = useState("");
  const [sourceSearchBusy, setSourceSearchBusy] = useState(false);
  const [upworkJobs, setUpworkJobs] = useState([]);
  const [upworkJobsLoading, setUpworkJobsLoading] = useState(false);
  const [jobFilters, setJobFilters] = useState({
    published_within_hours: "", proposals_max: "", client_verified: "",
    min_client_rating: "", budget_type: "", min_budget: "",
    interested_only: false, include_ignored: false, preset: "", sort_by: "newest"
  });

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("upwork-ai.theme", theme);
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", theme === "dark" ? "#0b0f19" : "#f4f7fb");
  }, [theme]);

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "smooth" });
  }, [activePage]);

  useEffect(() => {
    fetch(`${API_BASE_URL}/api/health`)
      .then((response) => {
        if (!response.ok) throw new Error("تعذر الوصول إلى خدمة الموقع.");
        return response.json();
      })
      .then((data) => {
        setHealth(data.status);
        setOpportunitySourceConnected(data.opportunity_source === "connected");
        setSourceMessage(data.opportunity_source === "connected"
          ? "مصدر الوظائف متصل."
          : "مصدر الوظائف غير متصل حالياً. لن نعرض بيانات تجريبية.");
      })
      .catch(() => {
        setHealth("offline");
        setSourceMessage("تعذر الاتصال بالخادم. تحقق من تشغيل خدمة API.");
      });
  }, []);

  function pushToast(level, message) {
    const id = globalThis.crypto?.randomUUID?.() || (Date.now() + "-" + Math.random());
    const entry = createToast(level, message, id);
    setToasts((current) => appendToast(current, entry, 6));
    if (browserNotifications && "Notification" in window && Notification.permission === "granted") {
      try { new Notification("Upwork AI Assistant", { body: entry.message }); } catch { /* optional */ }
    }
  }
  async function enableBrowserNotifications() {
    if (!("Notification" in window)) { pushToast("warning", "هذا المتصفح لا يدعم إشعارات سطح المكتب."); return; }
    const permission = Notification.permission === "granted" ? "granted" : await Notification.requestPermission();
    const enabled = permission === "granted";
    setBrowserNotifications(enabled); localStorage.setItem("upwork-ai.browser-notifications", String(enabled));
    pushToast(enabled ? "success" : "warning", enabled ? "تم تفعيل إشعارات المتصفح." : "لم يمنح المتصفح إذن الإشعارات.");
  }
  useEffect(() => {
    if (!session?.access_token) { setAgentStatus("offline"); setAgentLastSeen(null); return undefined; }
    let active = true;
    const refresh = async () => {
      try {
        const devices = await apiRequest("/api/v1/agent-devices");
        if (!active) return;
        const now = Date.now();
        const live = (Array.isArray(devices) ? devices : []).filter((d) => !d.revoked_at && d.last_seen_at && now - new Date(d.last_seen_at).getTime() < 120000);
        live.sort((a, b) => new Date(b.last_seen_at) - new Date(a.last_seen_at));
        setAgentStatus(live.length ? "online" : "offline"); setAgentLastSeen(live[0]?.last_seen_at || null);
      } catch { if (active) setAgentStatus("unknown"); }
    };
    refresh(); const timer = window.setInterval(refresh, 30000);
    return () => { active = false; window.clearInterval(timer); };
  }, [session?.access_token]);

  useEffect(() => {
    if (!supabase) return undefined;
    let active = true;
    supabase.auth.getSession().then(({ data, error }) => {
      if (!active) return;
      if (error) setAuthMessage(error.message);
      setSession(data?.session || null);
    });
    const { data: listener } = supabase.auth.onAuthStateChange((_event, nextSession) => {
      setSession(nextSession);
      setAuthMessage("");
    });
    return () => {
      active = false;
      listener.subscription.unsubscribe();
    };
  }, []);

  useEffect(() => {
    if (!supabase) {
      setSavedSearches(readLocalSearches());
      return;
    }
    if (!session?.user) {
      setSavedSearches([]);
      return;
    }
    let active = true;
    supabase.from("saved_searches").select("id,name,filters,created_at,updated_at")
      .order("updated_at", { ascending: false })
      .then(({ data, error }) => {
        if (!active) return;
        if (error) {
          setSourceMessage("تعذر تحميل عمليات البحث من قاعدة البيانات: " + error.message);
          return;
        }
        setSavedSearches((data || []).map((row) => ({
          id: row.id, name: row.name, filters: row.filters, savedAt: row.created_at
        })));
      });
    return () => { active = false; };
  }, [session?.user?.id]);


  async function apiRequest(path, options = {}) {
    if (!session?.access_token) throw new Error("سجّل الدخول أولاً.");
    const response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${session.access_token}`,
        ...(options.headers || {})
      }
    });
    const body = response.status === 204 ? null : await response.json();
    if (!response.ok) throw new Error(body?.detail?.message || body?.detail || "تعذر إكمال الطلب.");
    return body;
  }

  async function loadUpworkJobs() {
    if (!session?.access_token) { setUpworkJobs([]); return; }
    setUpworkJobsLoading(true);
    try {
      const params = new URLSearchParams();
      Object.entries(jobFilters).forEach(([key, value]) => {
        if (value !== "" && value !== null && value !== undefined && value !== false) params.set(key, String(value));
      });
      const rows = await apiRequest("/api/v1/upwork-jobs?" + params.toString());
      setUpworkJobs(Array.isArray(rows) ? rows : []);
    } catch (error) {
      const message = "تعذر قراءة الوظائف المحفوظة محلياً: " + error.message;
      setWorkspaceMessage(message);
      pushToast("error", message);
    } finally { setUpworkJobsLoading(false); }
  }

  async function deleteSavedUpworkJob(item) {
    if (!item?.upwork_job_id || !window.confirm("حذف الوظيفة المحفوظة من قاعدة بيانات حسابك؟")) return;
    try {
      await apiRequest("/api/v1/upwork-jobs/" + encodeURIComponent(item.upwork_job_id), { method: "DELETE" });
      await loadUpworkJobs(); pushToast("success", "تم حذف الوظيفة المحفوظة من بيانات حسابك.");
    } catch (error) { pushToast("error", error.message); }
  }

  async function updateUpworkJob(item, updates) {
    try {
      const rows = await apiRequest("/api/v1/upwork-jobs/" + encodeURIComponent(item.upwork_job_id), {
        method: "PATCH", body: JSON.stringify(updates)
      });
      if (!Array.isArray(rows) || rows.length === 0) {
        throw new Error("لم يعثر الخادم على سجل الوظيفة ضمن الوظائف المحفوظة لهذا الحساب.");
      }
      await loadUpworkJobs();
      setWorkspaceMessage("تم حفظ التغيير في بياناتك المحلية دون تعديل بيانات Upwork.");
      pushToast("success", "تم حفظ التغيير في سجل الوظيفة.");
    } catch (error) {
      const message = "تعذر حفظ التغيير: " + error.message;
      setWorkspaceMessage(message);
      pushToast("error", message);
    }
  }

  async function fetchFullJobDetails(item) {
    if (!item?.upwork_job_id) { pushToast("warning", "لا يتوفر معرّف Upwork أصلي لهذه الوظيفة."); return; }
    setWorkspaceMessage("جارٍ إرسال طلب جلب التفاصيل إلى Windows Agent المحلي...");
    try {
      const devices = await apiRequest("/api/v1/agent-devices");
      const now = Date.now();
      const device = (Array.isArray(devices) ? devices : []).filter((d) => !d.revoked_at && d.id && d.last_seen_at && now - new Date(d.last_seen_at).getTime() < 120000).sort((a, b) => new Date(b.last_seen_at) - new Date(a.last_seen_at))[0];
      if (!device) throw new Error("Windows Agent غير متصل. شغّل الوكيل المحلي ثم أعد المحاولة.");
      const queued = await apiRequest("/api/v1/agent-jobs/details", { method: "POST", body: JSON.stringify({ device_id: device.id, job_id: String(item.upwork_job_id) }) });
      const job = Array.isArray(queued) ? queued[0] : queued;
      if (!job?.id) throw new Error("لم يُرجع الخادم معرّف طلب التفاصيل.");
      const completed = await waitForAgentJob(job.id, 150000);
      await loadUpworkJobs();
      pushToast("success", "اكتمل جلب التفاصيل عبر Windows Agent وتم تحديث السجل.");
      setWorkspaceMessage(completed.database_sync?.sync_warning || "اكتمل جلب تفاصيل الوظيفة.");
    } catch (error) { pushToast("error", error.message); setWorkspaceMessage("تعذر جلب التفاصيل: " + error.message); }
  }

  async function loadWorkspace() {
    if (!session?.access_token) {
      setProjects([]);
      setProposals([]);
      setLocalOpportunities([]);
      setClients([]);
      setSavedOpportunities([]);
      setIgnoredOpportunities([]);
      setOpportunityDecisions({});
      setProjectTasks({});
      return;
    }
    try {
      const [projectRows, proposalRows, profileRow, opportunityRows, clientRows] = await Promise.all([
        apiRequest("/api/v1/projects"),
        apiRequest("/api/v1/proposals"),
        apiRequest("/api/v1/profile"),
        apiRequest("/api/v1/my-opportunities"),
        apiRequest("/api/v1/clients")
      ]);
      setProjects(projectRows || []);
      setProposals(proposalRows || []);
      setLocalOpportunities(opportunityRows || []);
      setClients(clientRows || []);
      if (profileRow) setProfile({
        display_name: profileRow.display_name || "",
        experience_level: profileRow.experience_level || "",
        english_level: profileRow.english_level || "",
        has_certifications: profileRow.has_certifications === null ? "" : String(profileRow.has_certifications),
        service_categories: (profileRow.service_categories || []).join(", "),
        skills: (profileRow.skills || []).join(", "),
        profile_summary_en: profileRow.profile_summary_en || "",
        profile_summary_ar: profileRow.profile_summary_ar || "",
        upwork_title: profileRow.upwork_profile?.title || "",
        upwork_hourly_rate: profileRow.upwork_profile?.hourly_rate == null ? "" : String(profileRow.upwork_profile.hourly_rate),
        upwork_profile_url: profileRow.upwork_profile?.profile_url || "",
        upwork_overview: profileRow.upwork_profile?.overview || "",
        portfolio_items: Array.isArray(profileRow.portfolio_items) ? profileRow.portfolio_items : []
      });
      const taskPairs = await Promise.all((projectRows || []).map(async (project) => [
        project.id, await apiRequest(`/api/v1/projects/${project.id}/tasks`)
      ]));
      setProjectTasks(Object.fromEntries(taskPairs));
    } catch (error) {
      setWorkspaceMessage(error.message);
    }
  }

  useEffect(() => { loadWorkspace(); }, [session?.access_token]);

  // DB-first: page entry and filter changes read Supabase only; no Upwork request is issued here.
  useEffect(() => { loadUpworkJobs(); }, [session?.access_token, jobFilters]);

  // Load only this account's decisions; surface both PostgREST errors and network failures.
  useEffect(() => {
    let active = true;
    if (!session?.user?.id || !supabase) {
      setSavedOpportunities([]);
      setIgnoredOpportunities([]);
      setOpportunityDecisions({});
      setDecisionsLoading(false);
      return () => { active = false; };
    }
    setDecisionsLoading(true);
    void (async () => {
      try {
        const { data, error } = await supabase.from("opportunity_decisions")
          .select("user_id,external_job_id,title,status,job_url,description,original_payload,updated_at")
          .eq("user_id", session.user.id)
          .order("updated_at", { ascending: false });
        if (!active) return;
        if (error) throw error;
        const rows = (data || []).filter((row) => row.user_id === session.user.id);
        setOpportunityDecisions(Object.fromEntries(rows.map((row) => [row.external_job_id, row.status])));
        setSavedOpportunities(rows.filter((row) => row.status === "interested"));
        setIgnoredOpportunities(rows.filter((row) => row.status === "ignored"));
      } catch (error) {
        if (!active) return;
        const message = "تعذر تحميل الوظائف المهتم بها: " + (error?.message || String(error));
        setWorkspaceMessage(message);
        pushToast("error", message);
      } finally {
        if (active) setDecisionsLoading(false);
      }
    })();
    return () => { active = false; };
  }, [session?.user?.id]);

  // Cloud provider calls are user-initiated; no local device heartbeat or polling is used.


  function addPortfolioDraft(event) {
    event.preventDefault();
    const title = portfolioDraft.title.trim();
    const description = portfolioDraft.description.trim();
    if (!title || !description) {
      setWorkspaceMessage("أدخل عنوان المشروع ووصفه قبل إضافته إلى المسودات.");
      return;
    }
    if (title.length > 70 || portfolioDraft.role.trim().length > 100 || description.length > 600) {
      setWorkspaceMessage("تحقق من الحدود: العنوان 70 حرفاً، الدور 100 حرف، والوصف 600 حرف.");
      return;
    }
    const item = {
      id: crypto.randomUUID(),
      title,
      role: portfolioDraft.role.trim(),
      description,
      project_url: portfolioDraft.project_url.trim(),
      skills: portfolioDraft.skills.split(",").map((x) => x.trim()).filter(Boolean).slice(0, 5),
      status: "draft",
      source: "user_prepared"
    };
    setProfile((current) => ({ ...current, portfolio_items: [...(current.portfolio_items || []), item] }));
    setPortfolioDraft({ title: "", role: "Full-Stack Developer", description: "", project_url: "", skills: "" });
    setWorkspaceMessage("أُضيف المشروع إلى مسودات معرض الأعمال. اضغط حفظ الملف المهني لحفظه في حسابك.");
  }

  function removePortfolioDraft(itemId) {
    setProfile((current) => ({ ...current, portfolio_items: (current.portfolio_items || []).filter((item) => item.id !== itemId) }));
    setWorkspaceMessage("أُزيل المشروع من المسودة المحلية. احفظ الملف المهني لتثبيت التغيير.");
  }

  async function saveProfile(event) {
    event.preventDefault();
    setProfileBusy(true);
    try {
      await apiRequest("/api/v1/profile", {
        method: "PATCH",
        body: JSON.stringify({
          display_name: profile.display_name,
          experience_level: profile.experience_level || null,
          english_level: profile.english_level || null,
          has_certifications: profile.has_certifications === "" ? null : profile.has_certifications === "true",
          service_categories: profile.service_categories.split(",").map((x) => x.trim()).filter(Boolean),
          skills: profile.skills.split(",").map((x) => x.trim()).filter(Boolean),
          profile_summary_en: profile.profile_summary_en,
          profile_summary_ar: profile.profile_summary_ar,
          upwork_profile: {
            title: profile.upwork_title.trim(),
            hourly_rate: profile.upwork_hourly_rate === "" ? null : Number(profile.upwork_hourly_rate),
            profile_url: profile.upwork_profile_url.trim(),
            overview: profile.upwork_overview,
            skills: profile.skills.split(",").map((x) => x.trim()).filter(Boolean)
          },
          portfolio_items: profile.portfolio_items || []
        })
      });
      setWorkspaceMessage("تم حفظ بيانات الملف ومسودات معرض الأعمال داخل التطبيق. لم تُرسل تغييرات إلى Upwork.");
    } catch (error) { setWorkspaceMessage(error.message); }
    finally { setProfileBusy(false); }
  }

  async function generateProposalDraft() {
    setProposalBusy(true);
    setWorkspaceMessage("تم الضغط على توليد المسودة. جارٍ إرسال تفاصيل الوظيفة إلى Gemini...");
    try {
      if (!proposalUpworkJobId) {
        throw new Error("اختر وظيفة محفوظة في سجل Upwork وبوصف كامل قبل توليد العرض.");
      }
      const result = await apiRequest("/api/v1/ai/draft-proposal", {
        method: "POST",
        body: JSON.stringify({
          upwork_job_id: proposalUpworkJobId,
          additional_direction: proposalDescription
        })
      });
      setProposalEnglish(result.draft_en || result.draft_for_review || "");
      setProposalArabic(result.draft_ar || "");
      setWorkspaceMessage(result.draft_ar
        ? "اكتمل توليد المسودة بواسطة Gemini. ظهرت النسختان الإنجليزية والعربية؛ راجعهما قبل الحفظ."
        : "اكتمل توليد المسودة الإنجليزية، لكن الترجمة العربية غير متاحة بشكل منفصل.");
    } catch (error) { setWorkspaceMessage("فشل توليد المسودة: " + error.message); }
    finally { setProposalBusy(false); }
  }

  async function createProject(event) {
    event.preventDefault();
    try {
      const editing = !!projectEditingId;
      await apiRequest(editing ? "/api/v1/projects/" + projectEditingId : "/api/v1/projects", { method: editing ? "PATCH" : "POST", body: JSON.stringify({ title: projectTitle, description: projectDescription }) });
      setProjectTitle(""); setProjectDescription(""); setProjectEditingId(null);
      setWorkspaceMessage(editing ? "تم تحديث المشروع." : "تم إنشاء المشروع."); pushToast("success", editing ? "تم تحديث المشروع." : "تم إنشاء المشروع.");
      await loadWorkspace();
    } catch (error) { setWorkspaceMessage(error.message); pushToast("error", error.message); }
  }
  function editProject(project) { setProjectEditingId(project.id); setProjectTitle(project.title || ""); setProjectDescription(project.description || ""); setActivePage("projects"); }
  async function deleteProject(project) {
    if (!window.confirm("حذف المشروع وجميع مهامه؟")) return;
    try { await apiRequest("/api/v1/projects/" + project.id, { method: "DELETE" }); await loadWorkspace(); pushToast("success", "تم حذف المشروع ومهامه."); }
    catch (error) { pushToast("error", error.message); }
  }
  async function editTask(task) {
    const title = window.prompt("عنوان المهمة", task.title || ""); if (title === null || !title.trim()) return;
    try { await apiRequest("/api/v1/projects/" + task.project_id + "/tasks/" + task.id, { method: "PATCH", body: JSON.stringify({ title: title.trim() }) }); await loadWorkspace(); pushToast("success", "تم تحديث المهمة."); }
    catch (error) { pushToast("error", error.message); }
  }
  async function deleteTask(projectId, taskId) {
    if (!window.confirm("هل تريد حذف هذه المهمة نهائياً؟")) return;
    try { await apiRequest("/api/v1/projects/" + projectId + "/tasks/" + taskId, { method: "DELETE" }); await loadWorkspace(); pushToast("success", "تم حذف المهمة."); }
    catch (error) { pushToast("error", error.message); }
  }

  async function createTask(event, projectId) {
    event.preventDefault();
    const title = (taskDrafts[projectId] || "").trim();
    if (!title) return;
    try {
      await apiRequest(`/api/v1/projects/${projectId}/tasks`, {
        method: "POST",
        body: JSON.stringify({ title, human_approval_required: true })
      });
      setTaskDrafts((current) => ({ ...current, [projectId]: "" }));
      await loadWorkspace();
      setWorkspaceMessage("أضيفت المهمة. إتمامها يتطلب اعتماداً بشرياً صريحاً.");
    } catch (error) { setWorkspaceMessage(error.message); }
  }

  async function updateTaskStatus(projectId, taskId, status) {
    if (status === "done") {
      setWorkspaceMessage("اعتماد الإكمال إجراء منفصل يتطلب تأكيدك الصريح.");
      return;
    }
    try {
      await apiRequest(`/api/v1/projects/${projectId}/tasks/${taskId}`, {
        method: "PATCH", body: JSON.stringify({ status })
      });
      await loadWorkspace();
      setWorkspaceMessage("تم تحديث حالة المهمة.");
    } catch (error) { setWorkspaceMessage(error.message); }
  }

  async function approveTask(projectId, taskId) {
    try {
      await apiRequest(`/api/v1/projects/${projectId}/tasks/${taskId}`, {
        method: "PATCH", body: JSON.stringify({ approved: true })
      });
      await loadWorkspace();
      setWorkspaceMessage("تم اعتماد إكمال المهمة.");
    } catch (error) { setWorkspaceMessage(error.message); }
  }



    const waitForAgentJob = async (jobId, timeoutMs = 150000) => {
    const startedAt = Date.now();
    while (Date.now() - startedAt < timeoutMs) {
      await new Promise((resolve) => window.setTimeout(resolve, 2500));
      const jobs = await apiRequest('/api/v1/agent-jobs');
      const current = (Array.isArray(jobs) ? jobs : []).find((job) => job.id === jobId);
      if (current?.status === 'completed') return current;
      if (current?.status === 'failed') throw new Error(current.error_message || 'فشل Windows Agent في تنفيذ بحث Upwork.');
    }
    throw new Error('انتهت مهلة انتظار Windows Agent. اترك نافذة الوكيل مفتوحة وتحقق من اتصالها ثم أعد البحث.');
  };

  async function requestOpportunitySearch(searchFilters = filters) {
    if (!session?.access_token) {
      setSourceMessage('سجّل الدخول أولاً لتنفيذ البحث.');
      return false;
    }
    setSourceSearchBusy(true);
    setOpportunitySourceConnected(false);
    setSourceMessage('جارٍ التحقق من Windows Agent وإرسال طلب البحث إلى Upwork...');
    try {
      const devices = await apiRequest('/api/v1/agent-devices');
      const now = Date.now();
      const activeDevices = (Array.isArray(devices) ? devices : [])
        .filter((device) => !device.revoked_at && device.id && device.last_seen_at && (now - new Date(device.last_seen_at).getTime()) < 120000)
        .sort((a, b) => new Date(b.last_seen_at) - new Date(a.last_seen_at));
      if (!activeDevices.length) {
        throw new Error('Windows Agent غير متصل حالياً. شغّل نافذة RUN_UPWORK_AGENT واتركها تعمل، ثم أعد البحث.');
      }
      const payload = { device_id: activeDevices[0].id, include_full_details: true, mode: 'best_match' };
      const textQuery = String(searchFilters.q || '').trim();
      if (textQuery) payload.query = textQuery;
      const skills = String(searchFilters.skills || '').split(',').map((value) => value.trim()).filter(Boolean).slice(0, 5);
      if (skills.length) payload.skills = skills;
      if (searchFilters.payment_type === 'hourly' || searchFilters.payment_type === 'fixed') payload.job_type = searchFilters.payment_type;
      const experience = { entry: 'entry_level', intermediate: 'intermediate', expert: 'expert' }[searchFilters.experience_level];
      if (experience) payload.experience_level = experience;
      if (searchFilters.payment_type === 'hourly') {
        if (searchFilters.min_budget !== '' && Number(searchFilters.min_budget) > 0) payload.rate_min = Number(searchFilters.min_budget);
        if (searchFilters.max_budget !== '' && Number(searchFilters.max_budget) > 0) payload.rate_max = Number(searchFilters.max_budget);
      } else {
        if (searchFilters.min_budget !== '' && Number(searchFilters.min_budget) > 0) payload.budget_min = Number(searchFilters.min_budget);
        if (searchFilters.max_budget !== '' && Number(searchFilters.max_budget) > 0) payload.budget_max = Number(searchFilters.max_budget);
      }
      const duration = { less_than_month: 'less_than_1_month', one_to_three_months: '1_to_3_months', three_to_six_months: '3_to_6_months', more_than_six_months: 'more_than_6_months' }[searchFilters.project_duration];
      if (duration) payload.duration = duration;
      const workload = { less_than_30: 'part_time', '30_plus': 'full_time' }[searchFilters.hours_per_week];
      if (workload) payload.workload = workload;
      if (searchFilters.client_country) payload.location = String(searchFilters.client_country).trim().slice(0, 100);
      if (searchFilters.client_payment_verified !== '') payload.verified_payment_only = searchFilters.client_payment_verified === 'true';
      if (searchFilters.max_proposals !== '') payload.proposals_max = Number(searchFilters.max_proposals);
      if (searchFilters.posted_within_days !== '') payload.days_posted = Number(searchFilters.posted_within_days);
      const sort = { newest: 'recency', best_match: 'relevance', client_spend: 'client_total_charge' }[searchFilters.sort_by] || 'recency';
      payload.sort = sort;
      if (!textQuery && payload.days_posted) payload.mode = 'most_recent';
      if (payload.budget_min != null && payload.budget_max != null && payload.budget_min > payload.budget_max) throw new Error('الحد الأدنى للميزانية أكبر من الحد الأعلى.');
      if (payload.rate_min != null && payload.rate_max != null && payload.rate_min > payload.rate_max) throw new Error('الحد الأدنى للأجر أكبر من الحد الأعلى.');

      const created = await apiRequest('/api/v1/agent-jobs', { method: 'POST', body: JSON.stringify(payload) });
      const queued = Array.isArray(created) ? created[0] : created;
      if (!queued?.id) throw new Error('لم يُرجع الخادم معرّف طلب البحث.');
      setSourceMessage('تم إرسال البحث إلى Windows Agent. جارٍ انتظار نتائج Upwork الحقيقية...');
      await waitForAgentJob(queued.id);
      await loadUpworkJobs();
      setOpportunitySourceConnected(true);
      setSourceMessage('اكتمل البحث المباشر وحُفظت النتائج في قاعدة بيانات حسابك. تم تحديث قائمة الوظائف أدناه.');
      setWorkspaceMessage('وصلت نتائج Upwork عبر Windows Agent وتم حفظها في قاعدة بيانات حسابك. لم يتم إرسال أي عروض أو تنفيذ إجراءات على Upwork.');
      return true;
    } catch (error) {
      setOpportunitySourceConnected(false);
      setSourceMessage(error.message || 'تعذر تنفيذ البحث المباشر من Upwork.');
      return false;
    } finally {
      setSourceSearchBusy(false);
    }
  }

  async function createClient(event) {
    event.preventDefault();
    try {
      const rows = await apiRequest("/api/v1/clients", {
        method: "POST", body: JSON.stringify({ display_name: clientName })
      });
      setClientName("");
      await loadWorkspace();
      if (rows?.[0]?.id) setSelectedClientId(rows[0].id);
      setWorkspaceMessage("تم حفظ سجل العميل.");
    } catch (error) { setWorkspaceMessage(error.message); }
  }

  async function editClient(client) {
    const display_name = window.prompt("اسم العميل", client.display_name || "");
    if (display_name === null || !display_name.trim()) return;
    const notes = window.prompt("ملاحظات العميل (اتركها فارغة لمسحها)", client.notes || "");
    if (notes === null) return;
    try {
      await apiRequest("/api/v1/clients/" + encodeURIComponent(client.id), { method: "PATCH", body: JSON.stringify({ display_name: display_name.trim(), notes }) });
      await loadWorkspace(); pushToast("success", "تم تحديث بيانات العميل.");
    } catch (error) { pushToast("error", error.message); }
  }

  async function deleteClient(client) {
    if (!window.confirm("حذف العميل وجميع الرسائل المرتبطة به؟")) return;
    try {
      await apiRequest("/api/v1/clients/" + encodeURIComponent(client.id), { method: "DELETE" });
      if (selectedClientId === client.id) { setSelectedClientId(""); setClientMessages([]); }
      await loadWorkspace(); pushToast("success", "تم حذف العميل.");
    } catch (error) { pushToast("error", error.message); }
  }

  async function editClientMessage(message) {
    const body_original = window.prompt("تعديل نص الرسالة", message.body_original || "");
    if (body_original === null || !body_original.trim()) return;
    try {
      await apiRequest(`/api/v1/clients/${selectedClientId}/messages/${message.id}`, { method: "PATCH", body: JSON.stringify({ body_original: body_original.trim() }) });
      await loadClientMessages(selectedClientId); pushToast("success", "تم تعديل الرسالة.");
    } catch (error) { pushToast("error", error.message); }
  }

  async function deleteClientMessage(message) {
    if (!window.confirm("هل تريد حذف هذه الرسالة نهائياً؟")) return;
    try {
      await apiRequest(`/api/v1/clients/${selectedClientId}/messages/${message.id}`, { method: "DELETE" });
      await loadClientMessages(selectedClientId); pushToast("success", "تم حذف الرسالة.");
    } catch (error) { pushToast("error", error.message); }
  }

  async function loadClientMessages(clientId) {
    setSelectedClientId(clientId);
    setClientAnalysis("");
    try {
      setClientMessages(await apiRequest(`/api/v1/clients/${clientId}/messages`));
    } catch (error) { setWorkspaceMessage(error.message); }
  }

  async function saveClientMessage(event) {
    event.preventDefault();
    if (!selectedClientId) return;
    try {
      await apiRequest(`/api/v1/clients/${selectedClientId}/messages`, {
        method: "POST",
        body: JSON.stringify({ direction: "inbound", body_original: clientMessage })
      });
      setClientMessage("");
      await loadClientMessages(selectedClientId);
    } catch (error) { setWorkspaceMessage(error.message); }
  }

  async function analyzeClientMessage() {
    if (!clientMessage.trim()) {
      setWorkspaceMessage("أدخل رسالة العميل أولاً حتى يمكن تحليلها.");
      return;
    }
    setClientAnalysisBusy(true);
    setClientAnalysis("تم الضغط على زر التحليل. جارٍ إرسال الرسالة إلى Gemini...");
    setWorkspaceMessage("بدأ تحليل رسالة العميل بواسطة Gemini.");
    try {
      const result = await apiRequest("/api/v1/ai/analyze-client-message", {
        method: "POST",
        body: JSON.stringify({ body_original: clientMessage })
      });
      setClientAnalysis(result.analysis_and_reply || "استجاب الخادم دون إرجاع تحليل.");
      setWorkspaceMessage("اكتمل تحليل رسالة العميل بواسطة Gemini.");
    } catch (error) {
      setClientAnalysis("فشل تحليل الرسالة: " + error.message);
      setWorkspaceMessage("فشل تحليل رسالة العميل: " + error.message);
    } finally { setClientAnalysisBusy(false); }
  }

  async function addLocalOpportunity(event) {
    event.preventDefault();
    try {
      const editing = !!localOpportunityEditingId;
      if (editing) await apiRequest("/api/v1/my-opportunities/" + localOpportunityEditingId, { method: "PATCH", body: JSON.stringify({ title: localOpportunityTitle, description: localOpportunityDescription }) });
      else await apiRequest("/api/v1/my-opportunities/import", { method: "POST", body: JSON.stringify({ records: [{ title: localOpportunityTitle, description: localOpportunityDescription, original_payload: { entered_via: "web_form", source_note: "User-entered content; not verified as live Upwork data." } }] }) });
      setLocalOpportunityTitle(""); setLocalOpportunityDescription(""); setLocalOpportunityEditingId(null);
      setWorkspaceMessage(editing ? "تم تحديث الفرصة المحلية." : "حُفظت الفرصة كبيانات محلية أدخلها المستخدم، وليست بيانات حية."); pushToast("success", editing ? "تم تحديث الفرصة المحلية." : "تم حفظ الفرصة المحلية.");
      await loadWorkspace();
    } catch (error) { setWorkspaceMessage(error.message); pushToast("error", error.message); }
  }
  function editLocalOpportunity(item) { setLocalOpportunityEditingId(item.id); setLocalOpportunityTitle(item.title || ""); setLocalOpportunityDescription(item.description || ""); setActivePage("local"); }
  async function deleteLocalOpportunity(item) {
    if (!window.confirm("هل تريد حذف هذه الفرصة المحلية؟")) return;
    try { await apiRequest("/api/v1/my-opportunities/" + item.id, { method: "DELETE" }); await loadWorkspace(); pushToast("success", "تم حذف الفرصة المحلية."); }
    catch (error) { pushToast("error", error.message); }
  }
  async function useOpportunityForProposal(item) {
    if (!item?.title || !item?.description?.trim()) { pushToast("warning", "أدخل عنواناً ووصفاً قبل إعداد العرض."); return; }
    setProposalEditingId(null); setProposalUpworkJobId(null); setProposalTitle(item.title);
    setProposalDescription(item.description); setProposalEnglish(""); setProposalArabic("");
    setProposalEditorOpen(true); setActivePage("proposals");
    setWorkspaceMessage("أُدرجت الفرصة اليدوية في محرر العرض. يمكنك كتابة المسودة وحفظها؛ توليد AI يتطلب وظيفة Upwork محفوظة بوصفها الأصلي.");
  }

  async function analyzeLocalOpportunity(item) {
    await analyzeOpportunity(item, `local:${item.id}`);
  }

  async function analyzeOpportunity(item, key) {
    const jobId = String(item?.upwork_job_id || "");
    if (!jobId) {
      setOpportunityAnalysis((current) => ({
        ...current,
        [key]: "يتطلب التحليل وظيفة محفوظة في سجل Upwork معرّفها الأصلي؛ لا يمكن استخدام سجل محلي غير مرتبط."
      }));
      setWorkspaceMessage("لم يُرسل أي نص إلى Gemini: الوظيفة غير مرتبطة بسجل Upwork المحفوظ.");
      return;
    }
    const savedRecord = [...savedOpportunities, ...ignoredOpportunities].find((row) => String(row.external_job_id) === jobId);
    const description = getJobDescription(item) || getJobDescription(savedRecord);
    if (!description.trim()) {
      setOpportunityAnalysis((current) => ({
        ...current,
        [key]: "الوصف الكامل غير محفوظ لهذه الوظيفة؛ لم نرسل مقتطف البحث إلى Gemini. يمكن إعادة المحاولة بعد تفعيل مصدر Upwork السحابي المعتمد."
      }));
      setWorkspaceMessage("تعذر التحليل لأن مصدر الوظائف لم يوفّر الوصف الكامل. لم يتم استخدام مقتطف أو بيانات تخمينية.");
      return;
    }
    setOpportunityBusy((current) => ({ ...current, [key]: true }));
    setOpportunityAnalysis((current) => ({ ...current, [key]: "تم الضغط على الزر. يتحقق الخادم من الوصف الكامل المحفوظ قبل إرساله إلى Gemini..." }));
    setWorkspaceMessage("بدأ التحقق من الوصف الأصلي المحفوظ ثم تحليله بواسطة Gemini.");
    try {
      const result = await apiRequest("/api/v1/ai/analyze-opportunity", {
        method: "POST",
        body: JSON.stringify({ upwork_job_id: jobId })
      });
      const answer = result.analysis_ar || result.analysis || "";
      if (!answer.trim()) throw new Error("استجاب الخادم دون إرجاع نص التحليل.");
      setOpportunityAnalysis((current) => ({ ...current, [key]: answer }));
      if (item?.upwork_job_id) {
        try {
          await apiRequest("/api/v1/upwork-jobs/" + encodeURIComponent(item.upwork_job_id), {
            method: "PATCH",
            body: JSON.stringify({ ai_analysis: { analysis_ar: answer, saved_at: new Date().toISOString() } })
          });
          await loadUpworkJobs();
        } catch (saveError) {
          setWorkspaceMessage("اكتمل تحليل Gemini، لكن تعذر حفظه في سجل الوظيفة: " + saveError.message);
          return;
        }
      }
      setWorkspaceMessage("اكتمل تحليل Gemini وحُفظ في سجل الوظيفة المحلي. النتيجة معروضة أسفل الوظيفة.");
    } catch (error) {
      setOpportunityAnalysis((current) => ({ ...current, [key]: "فشل تحليل Gemini: " + error.message }));
      setWorkspaceMessage("لم يكتمل تحليل الوظيفة: " + error.message);
    } finally {
      setOpportunityBusy((current) => ({ ...current, [key]: false }));
    }
  }

  async function testGeminiProvider() {
    setGeminiTestBusy(true);
    setGeminiTestMessage("جارٍ إرسال اختبار اتصال واحد إلى Gemini...");
    try {
      const result = await apiRequest("/api/v1/ai/provider-test", { method: "POST", body: JSON.stringify({}) });
      setGeminiTestMessage(result.status === "ok"
        ? "نجح الاختبار: Gemini استقبل الطلب وأعاد GEMINI_OK."
        : "لم يكتمل اختبار Gemini.");
    } catch (error) {
      setGeminiTestMessage("فشل اختبار Gemini: " + error.message);
    } finally {
      setGeminiTestBusy(false);
    }
  }

  async function saveLiveOpportunityDecision(item, status) {
    // Prefer the canonical Upwork identifier; item.id may be an internal row ID.
    const externalJobId = item?.upwork_job_id || item?.external_job_id || item?.id ||
      item?.job_id || item?.url || item?.job_url || item?.link;
    if (!session?.user?.id || !supabase) {
      const message = "سجّل الدخول لحفظ قرارك في حسابك.";
      setWorkspaceMessage(message);
      pushToast("error", message);
      return;
    }
    if (!externalJobId) {
      const message = "لم يزوّد مصدر Upwork هذه الوظيفة بمعرّف ثابت؛ لم نحفظ قراراً قد يرتبط بوظيفة أخرى.";
      setWorkspaceMessage(message);
      pushToast("error", message);
      return;
    }
    try {
      const normalizedId = String(externalJobId).trim();
      const existing = [...savedOpportunities, ...ignoredOpportunities]
        .find((row) => String(row.external_job_id) === normalizedId);
      const preservedDescription = getJobDescription(item) || getJobDescription(existing) || existing?.description || "";
      const preservedPayload = mergeJobPayload(existing?.original_payload || {}, item || {});
      const { data, error } = await supabase.from("opportunity_decisions").upsert({
        user_id: session.user.id,
        external_job_id: normalizedId,
        title: item?.title || existing?.title || "وظيفة على Upwork",
        status,
        job_url: item?.url || item?.job_url || item?.link || existing?.job_url || null,
        description: preservedDescription || null,
        original_payload: preservedPayload
      }, { onConflict: "user_id,external_job_id" })
        .select("user_id,external_job_id,title,status,job_url,description,original_payload,updated_at")
        .single();
      if (error) throw error;
      if (!data || data.user_id !== session.user.id || data.external_job_id !== normalizedId) {
        throw new Error("لم يؤكد Supabase حفظ القرار ضمن حساب المستخدم الحالي.");
      }
      setOpportunityDecisions((current) => ({ ...current, [normalizedId]: status }));
      setSavedOpportunities((current) => status === "interested"
        ? [data, ...current.filter((row) => row.external_job_id !== normalizedId)]
        : current.filter((row) => row.external_job_id !== normalizedId));
      setIgnoredOpportunities((current) => status === "ignored"
        ? [data, ...current.filter((row) => row.external_job_id !== normalizedId)]
        : current.filter((row) => row.external_job_id !== normalizedId));

      let backendWarning = "";
      if (item?.upwork_job_id) {
        try {
          const updatedRows = await apiRequest("/api/v1/upwork-jobs/" + encodeURIComponent(item.upwork_job_id), {
            method: "PATCH", body: JSON.stringify({ user_status: status })
          });
          if (!Array.isArray(updatedRows) || updatedRows.length === 0) {
            throw new Error("لم يعثر الخادم على سجل الوظيفة ضمن الوظائف المحفوظة لهذا الحساب.");
          }
          await loadUpworkJobs();
        } catch (error) {
          backendWarning = " حُفظت في قائمة المهتم بها، لكن تعذر مزامنة حالة سجل Upwork: " + error.message;
        }
      }
      const successMessage = status === "interested"
        ? "حُفظت الوظيفة ضمن الوظائف المهتم بها في حسابك."
        : "حُفظت الوظيفة ضمن الوظائف التي تجاهلتها في حسابك. يمكنك تغيير القرار لاحقاً.";
      setWorkspaceMessage(successMessage + backendWarning);
      pushToast(backendWarning ? "warning" : "success", successMessage + backendWarning);
    } catch (error) {
      const message = "تعذر حفظ القرار: " + (error?.message || String(error));
      setWorkspaceMessage(message);
      pushToast("error", message);
    }
  }

  async function deleteOpportunityDecision(item) {
    const externalJobId = String(item?.external_job_id || "").trim();
    if (!session?.user?.id || !externalJobId) {
      const message = "تعذر تحديد الوظيفة أو حساب المستخدم لحذف القرار.";
      setWorkspaceMessage(message);
      pushToast("error", message);
      return;
    }
    if (!window.confirm("هل تريد حذف قرار تجاهل هذه الوظيفة نهائياً من قائمتك؟")) return;
    try {
      await apiRequest("/api/v1/opportunity-decisions/" + encodeURIComponent(externalJobId), {
        method: "DELETE"
      });
      setIgnoredOpportunities((current) => current.filter((row) => row.external_job_id !== externalJobId));
      setOpportunityDecisions((current) => {
        const next = { ...current };
        delete next[externalJobId];
        return next;
      });
      pushToast("success", "تم حذف قرار الوظيفة من قائمتك.");
      setWorkspaceMessage("تم حذف قرار الوظيفة بنجاح.");
    } catch (error) {
      const message = "تعذر حذف قرار الوظيفة: " + (error?.message || String(error));
      setWorkspaceMessage(message);
      pushToast("error", message);
    }
  }

  function prepareLiveJobProposal(item) {
    const jobId = String(item?.id || item?.job_id || item?.external_job_id || "");
    const savedRecord = [...savedOpportunities, ...ignoredOpportunities].find((row) => String(row.external_job_id) === jobId);
    const description = getJobDescription(item) || getJobDescription(savedRecord);
    if (!description.trim()) {
      setWorkspaceMessage("لا يتوفر وصف الوظيفة في البيانات المحفوظة. افتح الوظيفة على Upwork لاسترجاع التفاصيل؛ لن ننشئ عرضاً بمعلومات غير موثوقة.");
      return;
    }
    setProposalTitle(item.title || "Upwork opportunity");
    setProposalUpworkJobId(item?.upwork_job_id || null);
    setProposalEditorOpen(true);
    setProposalDescription("");
    setProposalEnglish("");
    setProposalArabic("");
    setWorkspaceMessage("نُقلت بيانات الوظيفة إلى صفحة عروض التقديم. أنشئ المسودة وراجعها قبل حفظها؛ لن تُرسل إلى Upwork.");
    setActivePage("proposals");
  }

  async function createProposal(event) {
    event.preventDefault();
    try {
      let savedProposal;
      if (proposalEditingId) {
        savedProposal = await apiRequest("/api/v1/proposals/" + proposalEditingId, {
          method: "PATCH",
          body: JSON.stringify({ title: proposalTitle, cover_letter_en: proposalEnglish, cover_letter_ar: proposalArabic, status: "draft" })
        });
      } else {
        savedProposal = await apiRequest("/api/v1/proposals", {
          method: "POST",
          body: JSON.stringify({ title: proposalTitle, cover_letter_en: proposalEnglish, cover_letter_ar: proposalArabic })
        });
      }
      let jobDraftWarning = "";
      if (proposalUpworkJobId) {
        const job = upworkJobs.find((row) => row.upwork_job_id === proposalUpworkJobId);
        const drafts = Array.isArray(job?.proposal_drafts) ? job.proposal_drafts : [];
        const proposalId = Array.isArray(savedProposal) ? savedProposal[0]?.id : savedProposal?.id;
        const draft = { proposal_id: proposalId || proposalEditingId || null, title: proposalTitle,
          cover_letter_en: proposalEnglish, cover_letter_ar: proposalArabic,
          status: "draft", updated_at: new Date().toISOString() };
        const nextDrafts = drafts.filter((entry) => entry.proposal_id !== draft.proposal_id);
        try {
          await apiRequest("/api/v1/upwork-jobs/" + encodeURIComponent(proposalUpworkJobId), {
            method: "PATCH", body: JSON.stringify({ proposal_drafts: [...nextDrafts, draft] })
          });
        } catch (saveError) { jobDraftWarning = " تعذر تحديث نسخة المسودة داخل سجل الوظيفة: " + saveError.message; }
      }
      setProposalTitle("");
      setProposalEnglish("");
      setProposalArabic("");
      setProposalEditingId(null);
      setProposalUpworkJobId(null);
      setProposalEditorOpen(false);
      await loadWorkspace();
      await loadUpworkJobs();
      setWorkspaceMessage((proposalEditingId ? "تم تحديث مسودة العرض." : "حُفظت مسودة العرض.") +
        " لم يتم إرسالها إلى Upwork." + jobDraftWarning);
    } catch (error) { setWorkspaceMessage(error.message); }
  }

  async function deleteProposal(proposal) {
    if (proposal.status === "submitted") { pushToast("warning", "لا يمكن حذف عرض تم تقديمه."); return; }
    if (!window.confirm("هل تريد حذف مسودة العرض نهائياً؟")) return;
    try {
      await apiRequest("/api/v1/proposals/" + encodeURIComponent(proposal.id), { method: "DELETE" });
      if (proposalEditingId === proposal.id) { setProposalEditingId(null); setProposalEditorOpen(false); }
      await loadWorkspace(); pushToast("success", "تم حذف مسودة العرض.");
    } catch (error) { pushToast("error", error.message); }
  }

  async function copyProposalAsDraft(proposal) {
    try {
      await apiRequest("/api/v1/proposals", { method: "POST", body: JSON.stringify({
        title: (proposal.title || "عرض").trim() + " — نسخة",
        cover_letter_en: proposal.cover_letter_en || "", cover_letter_ar: proposal.cover_letter_ar || ""
      }) });
      await loadWorkspace(); pushToast("success", "نُسخت صياغة العرض كمسودة جديدة للمراجعة.");
    } catch (error) { pushToast("error", error.message); }
  }

  function editProposal(proposal) {
    setProposalEditorOpen(true);
    setProposalEditingId(proposal.id);
    setProposalUpworkJobId(null);
    setProposalTitle(proposal.title || "");
    setProposalDescription("");
    setProposalEnglish(proposal.cover_letter_en || "");
    setProposalArabic(proposal.cover_letter_ar || "");
    setWorkspaceMessage("أنت تعدّل مسودة محفوظة. احفظ التعديلات بعد المراجعة.");
  }

  async function updateProposalStatus(proposalId, status) {
    const messages = { draft: "أُعيد العرض إلى المسودات.", review: "أُرسل العرض إلى مرحلة المراجعة الداخلية فقط.", approved: "اعتمدت العرض للمراجعة النهائية؛ لم يُرسل إلى Upwork." };
    try {
      await apiRequest(`/api/v1/proposals/${proposalId}`, { method: "PATCH", body: JSON.stringify({ status }) });
      await loadWorkspace();
      setWorkspaceMessage(messages[status] || "تم تحديث حالة العرض.");
    } catch (error) { setWorkspaceMessage(error.message); }
  }

  function update(key, value) {
    setFilters((current) => ({ ...current, [key]: value }));
  }

  async function authenticate(event) {
    event.preventDefault();
    if (!supabase) return;
    setAuthBusy(true);
    setAuthMessage("");
    try {
      const result = authMode === "signup"
        ? await supabase.auth.signUp({
            email: authEmail.trim(),
            password: authPassword,
            options: { data: { preferred_language: "ar" } }
          })
        : await supabase.auth.signInWithPassword({
            email: authEmail.trim(),
            password: authPassword
          });
      if (result.error) throw result.error;
      if (authMode === "signup" && !result.data.session) {
        setAuthMessage("تم إنشاء طلب التسجيل. افحص بريدك الإلكتروني لتأكيد الحساب، ثم سجّل الدخول.");
      } else {
        setAuthMessage(authMode === "signup" ? "تم إنشاء الحساب وتسجيل الدخول." : "تم تسجيل الدخول.");
      }
      setAuthPassword("");
    } catch (error) {
      setAuthMessage(error.message || "تعذر إتمام عملية الحساب.");
    } finally {
      setAuthBusy(false);
    }
  }

  async function signOut() {
    if (!supabase) return;
    const { error } = await supabase.auth.signOut();
    if (error) setAuthMessage("تعذر تسجيل الخروج: " + error.message);
    else {
      setSavedSearches([]);
      setAuthMessage("تم تسجيل الخروج.");
    }
  }

  async function saveSearch() {
    const name = savedSearchName.trim();
    if (!name) { setSourceMessage("اكتب اسماً لعملية البحث قبل الحفظ."); return; }
    if (supabase && !session?.user) { setSourceMessage("سجّل الدخول أولاً لحفظ عمليات البحث في حسابك."); return; }
    try {
      if (savedSearchEditingId) {
        const updated = { name, filters: { ...filters } };
        if (supabase) await apiRequest("/api/v1/saved-searches/" + encodeURIComponent(savedSearchEditingId), {
          method: "PATCH", body: JSON.stringify(updated)
        });
        const next = savedSearches.map((item) => item.id === savedSearchEditingId ? { ...item, ...updated } : item);
        setSavedSearches(next);
        if (!supabase) localStorage.setItem(SAVED_SEARCHES_KEY, JSON.stringify(next));
        setSavedSearchEditingId(null); setSavedSearchName("");
        setSourceMessage("تم تحديث اسم ومعايير عملية البحث."); pushToast("success", "تم تحديث البحث المحفوظ.");
        return;
      }
      if (supabase) {
        const { data, error } = await supabase.from("saved_searches")
          .insert({ user_id: session.user.id, name, filters: { ...filters } })
          .select("id,name,filters,created_at").single();
        if (error) throw error;
        setSavedSearches((current) => [{ id: data.id, name: data.name, filters: data.filters, savedAt: data.created_at }, ...current]);
        setSavedSearchName(""); setSourceMessage("حُفظت عملية البحث في حسابك السحابي."); return;
      }
      const next = [...savedSearches, { id: globalThis.crypto?.randomUUID?.() || String(Date.now()), name, filters: { ...filters }, savedAt: new Date().toISOString() }];
      setSavedSearches(next); localStorage.setItem(SAVED_SEARCHES_KEY, JSON.stringify(next));
      setSavedSearchName(""); setSourceMessage("حُفظت معايير البحث محلياً في هذا المتصفح.");
    } catch (error) { setSourceMessage("تعذر حفظ عملية البحث: " + error.message); }
  }

  function editSavedSearch(item) {
    setSavedSearchEditingId(item.id); setSavedSearchName(item.name);
    setFilters({ ...initialFilters, ...(item.filters || {}) }); setActivePage("filters");
    setSourceMessage("عدّل الاسم أو المعايير ثم اضغط تحديث البحث المحفوظ.");
  }

  function loadSearch(item) {
    setFilters({ ...initialFilters, ...item.filters });
    setSourceMessage(`تم تحميل معايير البحث: ${item.name}. اضغط بحث لتنفيذها.`);
  }

  async function deleteSearch(id) {
    if (!window.confirm("هل تريد حذف عملية البحث المحفوظة؟")) return;
    if (supabase) {
      if (!session?.user) return;
      const { error } = await supabase.from("saved_searches")
        .delete().eq("id", id).eq("user_id", session.user.id);
      if (error) {
        setSourceMessage("تعذر حذف عملية البحث: " + error.message);
        return;
      }
      setSavedSearches((current) => current.filter((item) => item.id !== id));
      pushToast("success", "تم حذف عملية البحث.");
      return;
    }
    const next = savedSearches.filter((item) => item.id !== id);
    setSavedSearches(next);
    localStorage.setItem(SAVED_SEARCHES_KEY, JSON.stringify(next));
    pushToast("success", "تم حذف عملية البحث المحلية.");
  }

  async function search(event, searchFilters = filters) {
    event?.preventDefault();
    if (searchFilters.min_budget && searchFilters.max_budget &&
        Number(searchFilters.min_budget) > Number(searchFilters.max_budget)) {
      setSourceMessage("الحد الأدنى للميزانية لا يمكن أن يتجاوز الحد الأعلى.");
      return;
    }
    if (searchFilters.project_duration && searchFilters.payment_type === "fixed") {
      setSourceMessage("مدة المشروع في مصدر Upwork تُطبّق على الوظائف بالساعة فقط. غيّر نوع الدفع إلى «بالساعة» أو أزل هذا القيد.");
      return;
    }
    if (searchFilters.project_duration && !searchFilters.payment_type && (searchFilters.min_budget || searchFilters.max_budget)) {
      setSourceMessage("لأن مدة المشروع تخص الوظائف بالساعة بينما الميزانية تخص السعر الثابت، اختر نوع الدفع أولاً حتى لا تُطبّق معايير متعارضة.");
      return;
    }
    if (!session?.access_token) {
      setSourceMessage("سجّل الدخول أولاً لتنفيذ البحث المباشر عبر Windows Agent.");
      return;
    }
    setLoading(true);
    try {
      const submitted = await requestOpportunitySearch(searchFilters);
      if (submitted) setActivePage("opportunities");
    } finally {
      setLoading(false);
    }
  }

  async function executeSavedSearch(item) {
    const selectedFilters = { ...initialFilters, ...(item?.filters || {}) };
    if (selectedFilters.min_budget && selectedFilters.max_budget && Number(selectedFilters.min_budget) > Number(selectedFilters.max_budget)) {
      setSourceMessage("معايير البحث المحفوظة غير صالحة: الحد الأدنى للميزانية يتجاوز الحد الأعلى.");
      return;
    }
    if (selectedFilters.project_duration && selectedFilters.payment_type === "fixed") {
      setSourceMessage("معايير البحث المحفوظة متعارضة: مدة المشروع تتطلب اختيار الدفع بالساعة.");
      return;
    }
    setFilters(selectedFilters);
    setSourceMessage("جارٍ تنفيذ عملية البحث المحفوظة: " + item.name);
    await search(null, selectedFilters);
  }

  async function copyProposalEnglish() {
    if (!proposalEnglish.trim()) return;
    try {
      await navigator.clipboard.writeText(proposalEnglish);
      setProposalCopied(true);
      window.setTimeout(() => setProposalCopied(false), 1800);
    } catch {
      setWorkspaceMessage("تعذر النسخ تلقائياً. حدد النص وانسخه يدوياً.");
    }
  }

  function startNewProposal() {
    setProposalEditingId(null);
    setProposalUpworkJobId(null);
    setProposalTitle("");
    setProposalDescription("");
    setProposalEnglish("");
    setProposalArabic("");
    setProposalMobileTab("english");
    setProposalEditorOpen(true);
    setWorkspaceMessage("");
  }


  if (supabase && !session?.user) {
    return (
      <div className="auth-screen" dir="rtl">
        <section className="auth-panel">
          <div className="brand-mark">U<span>AI</span></div>
          <span className="eyebrow">Upwork AI Assistant</span>
          <h1>{authMode === "signup" ? "إنشاء حساب جديد" : "مرحباً بعودتك"}</h1>
          <p>سجّل الدخول أولاً للوصول إلى مساحة العمل والبحث والنتائج.</p>
          <form className="auth-form auth-form-panel" onSubmit={authenticate}>
            <input type="email" required autoComplete="email" value={authEmail} onChange={(e) => setAuthEmail(e.target.value)} placeholder="البريد الإلكتروني" aria-label="البريد الإلكتروني" />
            <input type="password" required minLength="8" autoComplete={authMode === "signup" ? "new-password" : "current-password"} value={authPassword} onChange={(e) => setAuthPassword(e.target.value)} placeholder="كلمة المرور" aria-label="كلمة المرور" />
            <button className="primary-button" disabled={authBusy}>{authBusy ? "جارٍ التحقق..." : authMode === "signup" ? "إنشاء الحساب" : "تسجيل الدخول"}</button>
          </form>
          <button type="button" className="text-button auth-switch" onClick={() => { setAuthMode(authMode === "signup" ? "signin" : "signup"); setAuthMessage(""); }}>
            {authMode === "signup" ? "لديك حساب؟ تسجيل الدخول" : "مستخدم جديد؟ إنشاء حساب"}
          </button>
          {authMessage && <p className="auth-message" role="status">{authMessage}</p>}
        </section>
      </div>
    );
  }


  const unifiedAgentJobs = upworkJobs.map((row) => {
    const source = row.source_payload || {};
    const clientSource = source.client && typeof source.client === "object" ? source.client : {};
    const low = row.budget_min == null ? "" : "$" + row.budget_min;
    const high = row.budget_max == null || row.budget_max === row.budget_min ? "" : "$" + row.budget_max;
    const budgetText = [low, high].filter(Boolean).join("–") + (row.budget_type === "hourly" && (low || high) ? "/hr" : "");
    const item = {
      ...source, ...row, id: row.upwork_job_id, description: row.description_clean,
      full_description: row.description_clean, published_date: row.published_at,
      proposals_tier: row.proposals_label, budget: budgetText,
      url: source.url || source.job_url || source.link,
      client: { ...clientSource, payment_verified: row.client_verified,
        rating: row.client_rating, total_reviews: row.client_reviews_count,
        country: row.client_country,
        verification_status: row.client_verified === true ? "verified" : row.client_verified === false ? "unverified" : clientSource.verification_status }
    };
    return { job: { id: row.upwork_job_id }, item, result: null };
  });
  const latestUpworkSync = upworkJobs.reduce((latest, row) =>
    !latest || (row.last_synced_at && row.last_synced_at > latest) ? row.last_synced_at : latest,
    null);
  return (
    <div className="app-shell" data-theme={theme}>
      <aside className="sidebar">
        <div className="brand-mark">U<span>AI</span></div>
        <div className="brand-copy"><strong>Upwork Assistant</strong><small>بيئة إنجاز المشاريع</small></div>
        <nav aria-label="التنقل الرئيسي">
          <div className="nav-group"><span className="nav-group-title">الفرص والبحث</span>
            <button type="button" className={activePage === "opportunities" ? "active" : ""} onClick={() => setActivePage("opportunities")}>⌕ <span>بحث Upwork المباشر</span></button>
            <button type="button" className={activePage === "saved" ? "active" : ""} onClick={() => setActivePage("saved")}>★ <span>الوظائف المهتم بها</span><span className={`nav-count${savedOpportunities.length > 0 ? " has-count" : ""}`}>{savedOpportunities.length}</span></button>
            <button type="button" className={activePage === "filters" ? "active" : ""} onClick={() => setActivePage("filters")}>☷ <span>معايير البحث</span><span className={`nav-count${savedSearches.length > 0 ? " has-count" : ""}`}>{savedSearches.length}</span></button>
            <button type="button" className={activePage === "local" ? "active" : ""} onClick={() => setActivePage("local")}>＋ <span>فرص مدخلة يدوياً</span><span className={`nav-count${localOpportunities.length > 0 ? " has-count" : ""}`}>{localOpportunities.length}</span></button>
          </div>
          <div className="nav-group"><span className="nav-group-title">التنفيذ والمتابعة</span>
            <button type="button" className={activePage === "proposals" ? "active" : ""} onClick={() => setActivePage("proposals")}>↗ <span>عروض التقديم</span><span className={`nav-count${proposals.length > 0 ? " has-count" : ""}`}>{proposals.length}</span></button>
            <button type="button" className={activePage === "projects" ? "active" : ""} onClick={() => setActivePage("projects")}>▤ <span>المشاريع</span><span className={`nav-count${projects.length > 0 ? " has-count" : ""}`}>{projects.length}</span></button>
            <button type="button" className={activePage === "tasks" ? "active" : ""} onClick={() => setActivePage("tasks")}>✓ <span>مركز المهام</span><span className={`nav-count${projects.reduce((n,p) => n + (projectTasks[p.id] || []).length, 0) > 0 ? " has-count" : ""}`}>{projects.reduce((n,p) => n + (projectTasks[p.id] || []).length, 0)}</span></button>
            <button type="button" className={activePage === "clients" ? "active" : ""} onClick={() => setActivePage("clients")}>♧ <span>العملاء والمحادثات</span><span className={`nav-count${clients.length > 0 ? " has-count" : ""}`}>{clients.length}</span></button>
          </div>
          <div className="nav-group"><span className="nav-group-title">الملف والإعدادات</span>
            <button type="button" className={activePage === "profile" ? "active" : ""} onClick={() => setActivePage("profile")}>◎ <span>ملف Upwork ومعرض الأعمال</span></button>
          </div>
        </nav>
        <div className="sidebar-account" aria-label="حساب المستخدم">
          <div className="sidebar-account-top"><span className="pulse"></span><strong>حساب المستخدم</strong></div>
          <p>{!supabase ? "إعداد الحساب غير مكتمل." : session?.user ? session.user.email : "سجّل الدخول لمزامنة بياناتك."}</p>
          {!supabase ? <small className="sidebar-account-hint">تحقق من إعداد اتصال الحساب.</small> :
            !session?.user ? <form className="sidebar-auth-form" onSubmit={authenticate}>
              <input type="email" required autoComplete="email" value={authEmail} onChange={(e) => setAuthEmail(e.target.value)} placeholder="البريد الإلكتروني" aria-label="البريد الإلكتروني" />
              <input type="password" required minLength="8" autoComplete={authMode === "signup" ? "new-password" : "current-password"} value={authPassword} onChange={(e) => setAuthPassword(e.target.value)} placeholder="كلمة المرور" aria-label="كلمة المرور" />
              <button type="submit" className="sidebar-account-button" disabled={authBusy}>{authBusy ? "جارٍ التنفيذ..." : authMode === "signup" ? "إنشاء حساب" : "تسجيل الدخول"}</button>
              <button type="button" className="sidebar-account-switch" onClick={() => { setAuthMode(authMode === "signup" ? "signin" : "signup"); setAuthMessage(""); }}>{authMode === "signup" ? "لديك حساب؟ دخول" : "إنشاء حساب جديد"}</button>
            </form> :
            <button type="button" className="sidebar-account-button" onClick={signOut}>تسجيل الخروج</button>}
          {authMessage && <small className="sidebar-account-message" role="status">{authMessage}</small>}
        </div>
      </aside>

      <main className="main-content" data-page={activePage}>
        <header className="topbar">
          <div><span className="eyebrow">مساحة العمل</span><h1>{({
            opportunities: "بحث Upwork المباشر والوظائف",
            tasks: "مركز المهام",
            saved: "الوظائف المهتم بها",
            filters: "معايير البحث المتقدم",
            profile: "ملفك المهني",
            proposals: "عروض التقديم ومسوداتها",
            projects: "إدارة المشاريع والمهام",
            clients: "العملاء والمحادثات",
            local: "الفرص المدخلة يدوياً"
          })[activePage]}</h1></div>
          <div className="topbar-actions">
            <span className={"agent-status-pill " + agentStatus} title={agentLastSeen ? "آخر نبض: " + new Date(agentLastSeen).toLocaleString() : "حالة Windows Agent"}><i /> Windows Agent: {agentStatus === "online" ? "متصل" : agentStatus === "offline" ? "غير متصل" : agentStatus === "checking" ? "جارٍ الفحص" : "غير معروف"}</span>
            <button type="button" className="notification-bell" onClick={() => setNotificationsOpen((v) => !v)} aria-label="الإشعارات" aria-expanded={notificationsOpen}><svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4" /></svg><span>{toasts.length}</span></button>
            <button type="button" className="notification-permission" onClick={enableBrowserNotifications}>{browserNotifications ? "إشعارات المتصفح مفعّلة" : "تفعيل إشعارات المتصفح"}</button>
            <button type="button" className="gemini-icon-button" onClick={testGeminiProvider} disabled={!session?.access_token || geminiTestBusy} title={geminiTestBusy ? "جارٍ اختبار Gemini" : "اختبار Gemini"} aria-label="اختبار Gemini">✦</button>
            <button type="button" className="theme-toggle" onClick={() => setTheme((current) => current === "dark" ? "light" : "dark")} aria-label={theme === "dark" ? "تفعيل الوضع الفاتح" : "تفعيل الوضع الداكن"} aria-pressed={theme === "light"} aria-live="polite" title={theme === "dark" ? "التبديل إلى الوضع الفاتح" : "التبديل إلى الوضع الداكن"}>{theme === "dark" ? "☀ فاتح" : "☾ داكن"}</button>
          </div>
          {notificationsOpen && <div className="notification-popover" role="region" aria-label="سجل الإشعارات"><header><strong>الإشعارات</strong><button type="button" onClick={() => setToasts([])}>مسح الكل</button></header>
            {toasts.length ? toasts.map((t) => <div className={"notification-item " + t.level} key={t.id}><span>{t.message}</span><button type="button" onClick={() => setToasts((v) => v.filter((x) => x.id !== t.id))}>×</button></div>) : <p>لا توجد إشعارات جديدة.</p>}
          </div>}
        </header>
        {toasts.length > 0 && <aside className="toast-stack" aria-live="polite">{toasts.map((t) => <div className={"toast-item " + t.level} key={t.id}><b>{t.level === "success" ? "نجاح" : t.level === "warning" ? "تنبيه" : t.level === "error" ? "خطأ" : "معلومة"}</b><span>{t.message}</span><button type="button" onClick={() => setToasts((v) => v.filter((x) => x.id !== t.id))}>×</button></div>)}</aside>}

        {workspaceMessage && activePage !== "proposals" && <p className="status-card global-status" role="status">{workspaceMessage}</p>}
        {geminiTestMessage && <p className="status-card global-status" role="status">{geminiTestMessage}</p>}




        <section className="workspace-section saved-opportunities" id="saved-opportunities">
          <div className="section-heading">
            <div><h2>سجل قرارات الوظائف</h2><p>هذه القرارات محفوظة في قاعدة بيانات حسابك بصورة مستقلة عن اتصال مصدر الوظائف.</p></div>
            <span className="source-tag">{savedOpportunities.length + ignoredOpportunities.length} قرار محفوظ</span>
          </div>
          {decisionsLoading && <p className="empty-saved">جارٍ تحميل قراراتك المحفوظة من قاعدة البيانات...</p>}
          <div className="decision-groups">
            <section className="decision-group">
              <div className="decision-group-heading"><h3>★ الوظائف المهتم بها</h3><span>{savedOpportunities.length}</span></div>
              {savedOpportunities.length === 0 ? <div className="task-empty"><strong>لا توجد وظائف في هذه القائمة.</strong></div> :
                <div className="saved-opportunity-list">{savedOpportunities.map((item) => <article className="saved-opportunity-card" key={item.external_job_id}>
                  <div><strong>{item.title || "وظيفة على Upwork"}</strong><small>آخر تحديث: {item.updated_at ? new Date(item.updated_at).toLocaleString() : "غير متاح"}</small><small className="saved-opportunity-id">معرّف الوظيفة: {item.external_job_id}</small></div>
                  <div className="saved-opportunity-actions">
                    {item.job_url && <a className="decision-button" href={item.job_url} target="_blank" rel="noreferrer">فتح الوظيفة على Upwork ↗</a>}
                    <button type="button" className="decision-button proposal-action" onClick={() => prepareLiveJobProposal({ id: item.external_job_id, title: item.title, url: item.job_url, description: getJobDescription(item) })} disabled={!getJobDescription(item) && !item.job_url}>إعداد عرض لهذه الوظيفة</button>
                    <button type="button" className="decision-button muted" onClick={() => saveLiveOpportunityDecision({ id: item.external_job_id, title: item.title, url: item.job_url, description: getJobDescription(item), original_payload: item.original_payload }, "ignored")}>نقل إلى المتجاهلة</button>
                  </div>
                </article>)}</div>}
            </section>
            <section className="decision-group">
              <div className="decision-group-heading"><h3>— الوظائف المتجاهلة</h3><span>{ignoredOpportunities.length}</span></div>
              {ignoredOpportunities.length === 0 ? <div className="task-empty"><strong>لا توجد وظائف متجاهلة محفوظة.</strong></div> :
                <div className="saved-opportunity-list">{ignoredOpportunities.map((item) => <article className="saved-opportunity-card" key={item.external_job_id}>
                  <div><strong>{item.title || "وظيفة على Upwork"}</strong><small>آخر تحديث: {item.updated_at ? new Date(item.updated_at).toLocaleString() : "غير متاح"}</small><small className="saved-opportunity-id">معرّف الوظيفة: {item.external_job_id}</small></div>
                  <div className="saved-opportunity-actions">
                    {item.job_url && <a className="decision-button" href={item.job_url} target="_blank" rel="noreferrer">فتح الوظيفة على Upwork ↗</a>}
                    <button type="button" className="decision-button selected" onClick={() => saveLiveOpportunityDecision({ id: item.external_job_id, title: item.title, url: item.job_url }, "interested")}>إعادة إلى المهتم بها</button>
                    <button type="button" className="danger-button" onClick={() => deleteOpportunityDecision(item)}>حذف</button>
                  </div>
                </article>)}</div>}
            </section>
          </div>
        </section>

        <section className="workspace-section profile-manager" id="profile">
          <div className="section-heading">
            <div><h2>إدارة ملف Upwork ومعرض الأعمال</h2><p>مساحة مركزية لإعداد بيانات ملفك ومسودات مشاريعك، مع حفظها في حسابك داخل التطبيق.</p></div>
            <span className="source-tag">مسودات محفوظة داخل التطبيق</span>
          </div>
          <div className="profile-sync-notice">
            <strong>حالة الاتصال بـ Upwork: غير مفعّل للكتابة</strong>
            <p>يمكنك تجهيز التعديلات وحفظها هنا. لم يتم ربط صلاحية رسمية تسمح للتطبيق بتعديل ملف Upwork أو نشر المرفقات؛ لذلك لا نعرض هذه المسودات على أنها منشورة. لا يوجد حالياً اتصال رسمي معتمد يسمح للتطبيق بتعديل حساب Upwork أو نشر المرفقات.</p>
          </div>
          <form className="auth-form profile-manager-form" onSubmit={saveProfile}>
            <h3>بيانات ملف Upwork</h3>
            <label className="field"><span>عنوان الملف (حتى 70 حرفاً)</span><input maxLength={70} value={profile.upwork_title} onChange={(e) => setProfile((p) => ({ ...p, upwork_title: e.target.value }))} placeholder="Full-Stack Developer | Python, SaaS & E-Commerce" /></label>
            <div className="filters-grid">
              <label className="field"><span>السعر بالساعة (USD)</span><input type="number" min="0" step="0.5" value={profile.upwork_hourly_rate} onChange={(e) => setProfile((p) => ({ ...p, upwork_hourly_rate: e.target.value }))} placeholder="40" /></label>
              <label className="field"><span>رابط ملف Upwork</span><input type="url" value={profile.upwork_profile_url} onChange={(e) => setProfile((p) => ({ ...p, upwork_profile_url: e.target.value }))} placeholder="https://www.upwork.com/freelancers/..." /></label>
            </div>
            <label className="field"><span>نبذة Upwork بالإنجليزية</span><textarea rows="7" maxLength={5000} value={profile.upwork_overview} onChange={(e) => setProfile((p) => ({ ...p, upwork_overview: e.target.value }))} placeholder="Your Upwork overview..." /></label>
            <label className="field"><span>المهارات (افصل بفواصل)</span><input value={profile.skills} onChange={(e) => setProfile((p) => ({ ...p, skills: e.target.value }))} placeholder="Python, Flask, FastAPI, PostgreSQL..." /></label>
            <div className="profile-manager-divider"></div>
            <h3>بياناتك المهنية المستخدمة في التحليل والعروض</h3>
            <input value={profile.display_name} onChange={(e) => setProfile((p) => ({ ...p, display_name: e.target.value }))} placeholder="الاسم المهني" />
            <div className="filters-grid">
              <label className="field"><span>مستوى الخبرة</span><select value={profile.experience_level} onChange={(e) => setProfile((p) => ({ ...p, experience_level: e.target.value }))}><option value="">غير محدد</option><option value="entry">مبتدئ</option><option value="intermediate">متوسط</option><option value="expert">خبير</option></select></label>
              <label className="field"><span>مستوى الإنجليزية</span><select value={profile.english_level} onChange={(e) => setProfile((p) => ({ ...p, english_level: e.target.value }))}><option value="">غير محدد</option><option value="beginner">مبتدئ</option><option value="basic">أساسي</option><option value="intermediate">متوسط</option><option value="advanced">متقدم</option><option value="fluent">طليق</option><option value="native">لغة أم</option></select></label>
              <label className="field"><span>هل لديك شهادات؟</span><select value={profile.has_certifications} onChange={(e) => setProfile((p) => ({ ...p, has_certifications: e.target.value }))}><option value="">غير محدد</option><option value="true">نعم</option><option value="false">لا</option></select></label>
            </div>
            <input value={profile.service_categories} onChange={(e) => setProfile((p) => ({ ...p, service_categories: e.target.value }))} placeholder="مجالات الخدمات، افصل بفواصل" />
            <textarea rows="3" value={profile.profile_summary_en} onChange={(e) => setProfile((p) => ({ ...p, profile_summary_en: e.target.value }))} placeholder="Professional facts for AI analysis (English)" />
            <textarea rows="3" value={profile.profile_summary_ar} onChange={(e) => setProfile((p) => ({ ...p, profile_summary_ar: e.target.value }))} placeholder="الملخص المهني بالعربية" />
            <button className="secondary-button" type="submit" disabled={!session || profileBusy}>{profileBusy ? "جارٍ الحفظ..." : "حفظ بيانات الملف والمسودات في التطبيق"}</button>
          </form>

          <div className="portfolio-manager">
            <div className="section-heading"><div><h3>معرض الأعمال — مسودات المشاريع</h3><p>عنوان لا يتجاوز 70 حرفاً، دور حتى 100 حرف، وصف حتى 600 حرف، وبحد أقصى 5 مهارات لكل مشروع.</p></div></div>
            <form className="auth-form" onSubmit={addPortfolioDraft}>
              <label className="field"><span>عنوان المشروع</span><input maxLength={70} required value={portfolioDraft.title} onChange={(e) => setPortfolioDraft((p) => ({ ...p, title: e.target.value }))} placeholder="Project title" /></label>
              <label className="field"><span>دورك في المشروع</span><input maxLength={100} value={portfolioDraft.role} onChange={(e) => setPortfolioDraft((p) => ({ ...p, role: e.target.value }))} placeholder="Full-Stack Developer" /></label>
              <label className="field"><span>وصف المشروع (600 حرف كحد أقصى)</span><textarea rows="4" maxLength={600} required value={portfolioDraft.description} onChange={(e) => setPortfolioDraft((p) => ({ ...p, description: e.target.value }))} placeholder="Describe the work, your contribution, and the outcome." /></label>
              <label className="field"><span>رابط المشروع (اختياري)</span><input type="url" value={portfolioDraft.project_url} onChange={(e) => setPortfolioDraft((p) => ({ ...p, project_url: e.target.value }))} placeholder="https://..." /></label>
              <label className="field"><span>المهارات (حتى 5، مفصولة بفواصل)</span><input value={portfolioDraft.skills} onChange={(e) => setPortfolioDraft((p) => ({ ...p, skills: e.target.value }))} placeholder="Python, Flask, PostgreSQL" /></label>
              <button className="secondary-button" type="submit">إضافة إلى المسودات</button>
            </form>
            <div className="portfolio-draft-list">
              {(profile.portfolio_items || []).map((item) => <article className="portfolio-draft-card" key={item.id}>
                <div><strong>{item.title}</strong><small>{item.role || "الدور غير محدد"} · مسودة داخل التطبيق</small><p>{item.description}</p>
                  {item.project_url && <a href={item.project_url} target="_blank" rel="noreferrer">{item.project_url}</a>}
                  {Array.isArray(item.skills) && <small>المهارات: {item.skills.join("، ")}</small>}
                </div>
                <button type="button" className="saved-delete" onClick={() => removePortfolioDraft(item.id)}>إزالة</button>
              </article>)}
              {(!profile.portfolio_items || profile.portfolio_items.length === 0) && <p className="empty-saved">لا توجد مسودات مشاريع محفوظة بعد.</p>}
            </div>
            <button type="button" className="primary-button" onClick={saveProfile} disabled={!session || profileBusy}>حفظ مسودات معرض الأعمال</button>
            <p className="profile-manager-footnote">تنبيه: إضافة وصف أو رابط لا ترفع ملفات PDF والصور إلى Upwork. رفع المرفقات والنشر الخارجي يحتاجان مساراً رسمياً معتمداً من Upwork وموافقة صريحة قبل النشر.</p>
          </div>
        </section>

        <section className="compact-workflow" aria-label="مسار العمل">
          <span>01 <b>اكتشف</b></span><i></i><span>02 <b>حلّل</b></span><i></i><span>03 <b>قدّم</b></span><i></i><span>04 <b>أنجز</b></span>
        </section>

        <section className="section-heading" id="opportunities">
          <div><span className="eyebrow">بحث متقدم</span><h2>معايير البحث المتقدم</h2><p>تُرسل المعايير إلى موصل سحابي رسمي عند اعتماده من Upwork. لا يتطلب التطبيق تثبيت برنامج محلي، ولا يعرض بيانات تجريبية.</p></div>
          <span className="source-tag">بيانات حقيقية فقط</span>
        </section>

        <form className="filters-card" onSubmit={search}>
          <label className="field wide"><span>كلمات البحث</span><input value={filters.q} onChange={(e) => update("q", e.target.value)} placeholder="مثال: web development, data analysis..." /></label>
          <label className="field"><span>نوع الدفع</span><select value={filters.payment_type} onChange={(e) => update("payment_type", e.target.value)}><option value="">الكل</option><option value="hourly">بالساعة</option><option value="fixed">سعر ثابت</option></select></label>
          <label className="field"><span>مستوى الخبرة</span><select value={filters.experience_level} onChange={(e) => update("experience_level", e.target.value)}><option value="">جميع المستويات</option><option value="entry">مبتدئ</option><option value="intermediate">متوسط</option><option value="expert">خبير</option></select></label>
          <label className="field"><span>أقل ميزانية (USD)</span><input type="number" min="0" value={filters.min_budget} onChange={(e) => update("min_budget", e.target.value)} placeholder="—" /></label>
          <label className="field"><span>أعلى ميزانية (USD)</span><input type="number" min="0" value={filters.max_budget} onChange={(e) => update("max_budget", e.target.value)} placeholder="—" /></label>
          <label className="field wide"><span>المهارات</span><input value={filters.skills} onChange={(e) => update("skills", e.target.value)} placeholder="افصل المهارات بفواصل" /></label>
          <label className="field"><span>نُشرت خلال</span><select value={filters.posted_within_days} onChange={(e) => update("posted_within_days", e.target.value)}><option value="">أي وقت</option><option value="1">24 ساعة</option><option value="3">3 أيام</option><option value="7">7 أيام</option><option value="30">30 يوماً</option></select></label>
          <label className="field"><span>مدة المشروع</span><select value={filters.project_duration} onChange={(e) => update("project_duration", e.target.value)}><option value="">أي مدة</option><option value="less_than_month">أقل من شهر</option><option value="one_to_three_months">1–3 أشهر</option><option value="three_to_six_months">3–6 أشهر</option><option value="more_than_six_months">أكثر من 6 أشهر</option></select></label>
          <label className="field"><span>الساعات الأسبوعية</span><select value={filters.hours_per_week} onChange={(e) => update("hours_per_week", e.target.value)}><option value="">غير محدد</option><option value="less_than_30">أقل من 30</option><option value="30_plus">30 ساعة فأكثر</option><option value="not_sure">غير معروف</option></select></label>
          <label className="field"><span>بلد العميل</span><input value={filters.client_country} onChange={(e) => update("client_country", e.target.value)} placeholder="اسم البلد" /></label>
          <label className="field"><span>الحد الأدنى لمعدل التوظيف %</span><input type="number" min="0" max="100" value={filters.min_client_hire_rate} onChange={(e) => update("min_client_hire_rate", e.target.value)} placeholder="—" /></label>
          <label className="field"><span>إنفاق العميل الأدنى (USD)</span><input type="number" min="0" value={filters.min_client_spend} onChange={(e) => update("min_client_spend", e.target.value)} placeholder="—" /></label>
          <label className="field"><span>أقصى عدد عروض</span><input type="number" min="0" value={filters.max_proposals} onChange={(e) => update("max_proposals", e.target.value)} placeholder="—" /></label>
          <label className="field"><span>توثيق وسيلة الدفع</span><select value={filters.client_payment_verified} onChange={(e) => update("client_payment_verified", e.target.value)}><option value="">الكل</option><option value="true">موثقة</option><option value="false">غير موثقة</option></select></label>
          <label className="field"><span>عقد قابل للتحول إلى توظيف</span><select value={filters.contract_to_hire} onChange={(e) => update("contract_to_hire", e.target.value)}><option value="">الكل</option><option value="true">نعم</option><option value="false">لا</option></select></label>
          <div className="filters-card-footer">
            <label className="field"><span>ترتيب النتائج</span><select value={filters.sort_by} onChange={(e) => update("sort_by", e.target.value)}><option value="newest">الأحدث</option><option value="budget_high">الميزانية الأعلى</option><option value="budget_low">الميزانية الأقل</option><option value="client_spend">إنفاق العميل</option><option value="best_match">أفضل مطابقة</option></select></label>
            <div className="form-actions">
              <button className="primary-button" type="submit" disabled={loading || sourceSearchBusy || !session}>{loading || sourceSearchBusy ? "جارٍ التحقق من المصدر..." : "بحث بالمعايير المحددة ←"}</button>
              <button className="text-button" type="button" onClick={() => setFilters(initialFilters)}>مسح الفلاتر</button>
            </div>
          </div>
        </form>

        <section className="saved-searches">
          <div className="saved-header"><div><h3>عمليات البحث المحفوظة</h3><p>{supabase ? session?.user ? "تُحفظ في حسابك السحابي وتخضع لعزل بيانات المستخدم." : "سجّل الدخول لحفظ عمليات البحث في حسابك." : "تُحفظ محلياً في هذا المتصفح فقط حتى إعداد Supabase."}</p></div></div>
          <div className="save-search-form">
            <input aria-label="اسم عملية البحث" value={savedSearchName} onChange={(e) => setSavedSearchName(e.target.value)} placeholder="اسم لعملية البحث الحالية" />
            <button type="button" className="secondary-button" onClick={saveSearch}>{savedSearchEditingId ? "تحديث البحث المحفوظ" : "حفظ المعايير الحالية"}</button>
            {savedSearchEditingId && <button type="button" className="text-button" onClick={() => { setSavedSearchEditingId(null); setSavedSearchName(""); }}>إلغاء التعديل</button>}
          </div>
          {savedSearches.length === 0 ? <p className="empty-saved">لا توجد عمليات بحث محفوظة.</p> :
            <div className="saved-list">{savedSearches.map((item) => <div className="saved-item saved-search-row" key={item.id}>
              <button type="button" className="saved-load" onClick={() => loadSearch(item)}>{item.name}</button>
              <button type="button" className="saved-search-run" onClick={() => executeSavedSearch(item)} disabled={!session || sourceSearchBusy}>{sourceSearchBusy ? "جارٍ التنفيذ..." : "▶ تنفيذ البحث"}</button>
              <button type="button" className="text-button" onClick={() => editSavedSearch(item)}>تعديل</button>
              <button type="button" className="saved-delete" aria-label={`حذف ${item.name}`} onClick={() => deleteSearch(item.id)}>حذف</button>
            </div>)}</div>}
        </section>






        <section className="workspace-section" id="upwork-cloud-source">
          <div className="section-heading mcp-heading">
            <div className="mcp-heading-title"><h2>مصدر وظائف Upwork السحابي</h2></div>
          </div>
          <div className="agent-feed-status" aria-live="polite">
            <span className={`feed-status-dot ${agentStatus === "online" ? "online" : "offline"}`}></span>
            <strong className={agentStatus === "online" ? "agent-connected" : ""}>{agentStatus === "online" ? "متصل عبر Windows Agent" : "Windows Agent غير متصل"}</strong>
            <span>{agentStatus === "online" ? "الوكيل المحلي متصل وجاهز لاستقبال طلبات البحث." : sourceMessage}</span>
            <span className="last-upwork-sync">آخر تحديث محفوظ: {latestUpworkSync ? formatRelativeArabicDate(latestUpworkSync) : "لا توجد مزامنة محفوظة"}</span>
            <button type='button' className='primary-button' onClick={() => requestOpportunitySearch(filters)} disabled={!session || sourceSearchBusy}>{sourceSearchBusy ? 'جارٍ البحث في Upwork...' : 'ابدأ البحث المباشر الآن'}</button>
          </div>
          <p className="empty-saved" role="status">
            حالة خادم التطبيق (API): {health === "ok" ? "يعمل ويمكن الوصول إليه" : health === "checking" ? "جارٍ فحص الاتصال..." : "غير متاح حالياً"}.
            هذه الحالة مستقلة عن اتصال Upwork: قد يعمل التطبيق بينما يظل مصدر الوظائف غير معتمد.
          </p>
          <p className="empty-saved">يعتمد البحث المباشر على Windows Agent الذي يتصل بحساب Upwork عبر OAuth الرسمي. اترك نافذة الوكيل مفتوحة أثناء البحث؛ ستصل النتائج الحقيقية إلى هذه القائمة وتُحفظ في حسابك. لا ينفّذ التطبيق تقديم عروض أو إجراءات كتابة على Upwork.</p>
          <div className="upwork-db-filter-panel">
            <div className="upwork-db-filter-heading">
              <strong>الوظائف المحفوظة — قراءة مباشرة من قاعدة البيانات</strong>
            </div>
            <div className="job-db-filter-grid">
              <label className="field"><span>وقت النشر</span><select value={jobFilters.published_within_hours} onChange={(e) => setJobFilters((v) => ({ ...v, published_within_hours: e.target.value, preset: "" }))}><option value="">الكل</option><option value="2">آخر ساعتين</option><option value="24">آخر 24 ساعة</option><option value="72">آخر 3 أيام</option></select></label>
              <label className="field"><span>عدد العروض</span><select value={jobFilters.proposals_max} onChange={(e) => setJobFilters((v) => ({ ...v, proposals_max: e.target.value, preset: "" }))}><option value="">الكل</option><option value="4">أقل من 5</option><option value="9">أقل من 10</option><option value="14">أقل من 15</option><option value="19">أقل من 20</option></select></label>
              <label className="field"><span>توثيق العميل</span><select value={jobFilters.client_verified} onChange={(e) => setJobFilters((v) => ({ ...v, client_verified: e.target.value, preset: "" }))}><option value="">الكل</option><option value="true">موثّق فقط</option><option value="false">غير موثّق</option></select></label>
              <label className="field"><span>تقييم العميل</span><select value={jobFilters.min_client_rating} onChange={(e) => setJobFilters((v) => ({ ...v, min_client_rating: e.target.value, preset: "" }))}><option value="">أي تقييم</option><option value="4.5">4.5 فأعلى</option></select></label>
              <label className="field"><span>نوع الميزانية</span><select value={jobFilters.budget_type} onChange={(e) => setJobFilters((v) => ({ ...v, budget_type: e.target.value, preset: "" }))}><option value="">الكل</option><option value="hourly">بالساعة</option><option value="fixed">ثابت</option></select></label>
              <label className="field"><span>الحد الأدنى للميزانية (USD)</span><input type="number" min="0" value={jobFilters.min_budget} onChange={(e) => setJobFilters((v) => ({ ...v, min_budget: e.target.value, preset: "" }))} placeholder="—" /></label>
              <label className="field job-sort-field"><span>الترتيب</span><select value={jobFilters.sort_by} onChange={(e) => setJobFilters((v) => ({ ...v, sort_by: e.target.value }))}><option value="newest">الأحدث نشراً</option><option value="proposals">الأقل عروضاً</option><option value="budget">الأعلى ميزانية</option><option value="score">أعلى مؤشر فرصة</option></select></label>
              <label className="job-db-check"><input type="checkbox" checked={jobFilters.interested_only} onChange={(e) => setJobFilters((v) => ({ ...v, interested_only: e.target.checked }))} /> المهتم بها فقط</label>
              <label className="job-db-check"><input type="checkbox" checked={jobFilters.include_ignored} onChange={(e) => setJobFilters((v) => ({ ...v, include_ignored: e.target.checked }))} /> إظهار المتجاهلة</label>
            </div>
            <div className="saved-presets">
              <button type="button" className="secondary-button" onClick={() => setJobFilters({ published_within_hours: "24", proposals_max: "14", client_verified: "true", min_client_rating: "", budget_type: "", min_budget: "", interested_only: false, include_ignored: false, preset: "golden", sort_by: "score" })}>🔥 فرص ذهبية</button>
              <button type="button" className="secondary-button" onClick={() => setJobFilters({ published_within_hours: "", proposals_max: "", client_verified: "", min_client_rating: "", budget_type: "", min_budget: "", interested_only: false, include_ignored: false, preset: "large_projects", sort_by: "budget" })}>💰 مشاريع كبيرة</button>
              <button type="button" className="text-button" onClick={() => setJobFilters({ published_within_hours: "", proposals_max: "", client_verified: "", min_client_rating: "", budget_type: "", min_budget: "", interested_only: false, include_ignored: false, preset: "", sort_by: "newest" })}>إعادة ضبط الفلاتر</button>
            </div>
          </div>
          <div className="agent-job-history">
            {unifiedAgentJobs.length > 0 && <div className="agent-job-cards">
              {unifiedAgentJobs.map(({job,item,result}, index) => {
                const url = item.url || item.job_url || item.link;
                const decisionId = getStableJobId(item);
                const decision = item.user_status || opportunityDecisions[decisionId];
                const client = item.client || {};
                const skills = displayJobValue(item.skills);
                const skillItems = (Array.isArray(item.skills) ? item.skills : skills.split(/[,،]/))
                  .map((skill) => typeof skill === "string" ? skill.trim() : displayJobValue(skill?.name || skill?.skill || ""))
                  .filter(Boolean).slice(0, 6);
                const budget = displayJobValue(item.budget);
                const budgetType = item.budget_type || item.budgetType || item.job_type || "";
                const budgetTypeLabel = /hour/i.test(String(budgetType)) ? "Hourly" : /fixed/i.test(String(budgetType)) ? "Fixed" : formatExperienceLabel(budgetType) !== displayJobValue(budgetType).trim() ? formatExperienceLabel(budgetType) : "";
                const experience = item.experience_level || item.experienceLevel;
                const duration = item.duration || item.durationLabel;
                const engagement = item.engagement || item.hours_per_week || item.hoursPerWeek;
                const description = getJobDescription(item);
                const sourceSnippet = item.description_snippet || item.snippet || item.search_preview;
                const summarySource = sanitizeJobText(sourceSnippet || description);
                const summaryLines = summarySource.split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
                const summaryExcerpt = (summaryLines.length > 1 ? summaryLines.slice(0, 2).join(" ") : summarySource.split(/(?<=[.!?؟])\s+/).slice(0, 2).join(" ")).slice(0, 420);
                const postedDate = formatUpworkPublishedAt(getUpworkPublishedAt(item));
                const proposals = formatProposalCount(item.proposals_label || item.proposals_tier || item.proposals || item.proposal_count);
                const isVerified = client.payment_verified === true || client.is_payment_verified === true || (!/unverified|غير موثق/i.test(String(client.verification_status || "")) && /verified|payment verified|موثق|موثّق/i.test(String(client.verification_status || client.payment_verification_status || "")));
                const hasPaymentStatus = client.payment_verified === true || client.payment_verified === false || client.is_payment_verified === true || client.is_payment_verified === false || Boolean(client.verification_status || client.payment_verification_status);
                const clientRating = client.rating === undefined || client.rating === null ? "" : `★ ${Number(client.rating).toFixed(1)}`;
                const actionKey = `live:${job.id}:${item.upwork_job_id || item.id || item.job_id || index}`;
                return <details className="agent-job-card agent-job-details" key={decisionId}>
                  <summary className="agent-job-summary">
                    <span className="agent-job-summary-main">
                      <strong>{item.title || "وظيفة على Upwork"}</strong>
                      <span className="agent-job-summary-meta">
                        {budgetTypeLabel && <span>{budgetTypeLabel}</span>}
                        {budget && <span className="job-budget" dir="ltr" style={{unicodeBidi:"isolate"}}>{budget}</span>}
                        {experience && <span>{formatExperienceLabel(experience)}</span>}
                        {duration && <span>{displayJobValue(duration)}</span>}
                        {engagement && <span>{formatExperienceLabel(engagement)}</span>}
                        {proposals && <span>{proposals}</span>}
                        {hasPaymentStatus && <span className={isVerified ? "verified-client" : ""}>{isVerified ? "✓ الدفع موثّق" : "الدفع غير موثّق"}</span>}
                        {clientRating && <span>{clientRating}</span>}
                        {client.country && <span>{displayJobValue(client.country)}</span>}
                        <span>{postedDate.relative}{postedDate.local && postedDate.local !== postedDate.relative ? ` · ${postedDate.local}` : ""}</span>
                        {decision === "interested" && <span className="agent-job-decision-chip interested">مهتم بها</span>}
                        {decision === "ignored" && <span className="agent-job-decision-chip ignored">متجاهلة</span>}
                      </span>
                      {summaryExcerpt && <span className="agent-job-summary-excerpt" dir="auto"><small>{sourceSnippet ? "مقتطف من الوصف: " : "نبذة مختصرة: "}{summaryExcerpt}</small></span>}
                      {skillItems.length > 0 && <span className="agent-job-summary-skills">{skillItems.map((skill, skillIndex) => <span className="agent-job-skill-chip" key={`${skill}-${skillIndex}`}>{skill}</span>)}</span>}
                    </span>
                    <span className="agent-job-expand-hint"><span className="when-closed">عرض التفاصيل</span><span className="when-open">إخفاء التفاصيل</span><span className="agent-job-chevron">⌄</span></span>
                  </summary>
                  <div className="agent-job-expanded">
                    <div className="agent-job-meta">
                      {experience && <span>الخبرة: {formatExperienceLabel(experience)}</span>}
                      {item.duration && <span>المدة: {displayJobValue(item.duration)}</span>}
                      {item.engagement && <span>الالتزام: {formatExperienceLabel(item.engagement)}</span>}
                      {client.country && <span>بلد العميل: {displayJobValue(client.country)}</span>}
                    </div>
                    {description && <section className="agent-job-description"><h4>وصف الوظيفة الأصلي</h4><p dir="auto">{description}</p></section>}
                    {!description && <div className="agent-job-description-missing"><p>لم يرسل مصدر Upwork الوصف الكامل لهذه الوظيفة. لم نعرض مقتطفاً أو ملخصاً على أنه الوصف الأصلي.</p>{item.description_fetch_error && <p className="agent-error">سبب تعذر جلب تفاصيل هذه الوظيفة: {item.description_fetch_error}</p>}<button type="button" className="secondary-button" onClick={() => fetchFullJobDetails(item)} disabled={!opportunitySourceConnected}>{opportunitySourceConnected ? "جلب الوصف الكامل من Upwork" : "التفاصيل غير متاحة حالياً"}</button></div>}
                    {skills && <p className="agent-job-skills"><b>المهارات المطلوبة:</b> {skills}</p>}
                    {client.rating !== undefined && client.rating !== null && <p className="agent-client-rating">تقييم العميل: <span className="agent-client-rating-value">★ {Number(client.rating).toFixed(2)}{client.total_reviews ? ` · ${displayJobValue(client.total_reviews)} مراجعة` : ""}</span></p>}
                    <div className="form-actions live-job-actions">
                      <button type="button" className="primary-button job-primary-action" onClick={() => analyzeOpportunity(item, actionKey)} disabled={!session || !decisionId || !!opportunityBusy[actionKey]}>{opportunityBusy[actionKey] ? "جارٍ التحليل..." : "تحليل الفرصة"}</button>
                <button type="button" className="secondary-button job-primary-action" onClick={() => prepareLiveJobProposal(item)} disabled={!session || !decisionId}>إعداد العرض</button>
                      <button type="button" className={decision === "interested" ? "decision-button selected" : "decision-button"} onClick={() => saveLiveOpportunityDecision(item, "interested")} disabled={!session || !decisionId}>{decision === "interested" ? "✓ مهتم" : "مهتم"}</button>
                      <button type="button" className={decision === "ignored" ? "decision-button selected muted" : "decision-button"} onClick={() => saveLiveOpportunityDecision(item, "ignored")} disabled={!session || !decisionId}>{decision === "ignored" ? "✓ تم التجاهل" : "تجاهل"}</button>
                      <button type="button" className={decision === "applied" ? "decision-button selected" : "decision-button"} onClick={() => updateUpworkJob(item, { user_status: "applied" })} disabled={!session || !decisionId}>{decision === "applied" ? "✓ سُجّل التقديم" : "تسجيل: تم التقديم"}</button>
                      {url && <a className="decision-button job-open-link" href={url} target="_blank" rel="noreferrer">فتح على Upwork ↗</a>}
                      <button type="button" className="saved-delete" onClick={() => deleteSavedUpworkJob(item)}>حذف من الوظائف المحفوظة</button>
                    </div>
                    {decision === "interested" && <p className="decision-feedback">محفوظة في قائمة الوظائف المهتم بها.</p>}
                    {decision === "ignored" && <p className="decision-feedback muted">محفوظة في قائمة الوظائف المتجاهلة. يمكنك تغيير القرار.</p>}
                    <label className="job-notes-field"><span>ملاحظاتك الخاصة</span><textarea defaultValue={item.notes || ""} rows="2" maxLength="10000" onBlur={(event) => { if (event.target.value !== (item.notes || "")) updateUpworkJob(item, { notes: event.target.value }); }} /></label>
                    {(opportunityAnalysis[actionKey] || item.ai_analysis?.analysis_ar) && <div className="status-card"><p>{opportunityAnalysis[actionKey] || item.ai_analysis.analysis_ar}</p></div>}
                  </div>
                </details>;
              })}
            </div>}
            {unifiedAgentJobs.length === 0 && <div className="task-empty"><strong>{upworkJobsLoading ? "جارٍ قراءة الوظائف المحفوظة..." : "لا توجد وظائف محفوظة بعد"}</strong><p>يمكنك استعراض السجلات المحفوظة واستيراد بياناتك المحلية. البحث المباشر سيظهر هنا بعد اعتماد مصدر Upwork السحابي.</p></div>}
          </div>

        </section>

        <section className="workspace-section" id="clients">
          <div className="section-heading"><h2>العملاء والمحادثات</h2><p>سجل الرسائل التي تدخلها بنفسك، واطلب تحليلاً أو رداً مقترحاً للمراجعة. لا توجد رسائل آلية.</p></div>
          <form className="save-search-form" onSubmit={createClient}>
            <input value={clientName} onChange={(e) => setClientName(e.target.value)} placeholder="اسم العميل" required />
            <button className="secondary-button" type="submit" disabled={!session}>إضافة عميل</button>
          </form>
          <div className="saved-list">{clients.map((client) => <div className="saved-item" key={client.id}>
            <strong>{client.display_name}</strong>
            <div className="form-actions">
              <button type="button" className="text-button" onClick={() => loadClientMessages(client.id)}>فتح المحادثة</button>
              <button type="button" className="text-button" onClick={() => editClient(client)}>تعديل</button>
              <button type="button" className="saved-delete" onClick={() => deleteClient(client)}>حذف</button>
            </div>
          </div>)}</div>
          {selectedClientId && <form className="auth-form" onSubmit={saveClientMessage}>
            <textarea rows="4" value={clientMessage} onChange={(e) => setClientMessage(e.target.value)} placeholder="ألصق رسالة العميل هنا" required />
            <div className="form-actions">
              <button className="secondary-button" type="submit">حفظ الرسالة الواردة</button>
              <button className="text-button" type="button" onClick={analyzeClientMessage} disabled={clientAnalysisBusy}>تحليل واقتراح رد</button>
            </div>
          </form>}
          {clientAnalysis && <div className="status-card"><p>{clientAnalysis}</p></div>}
          <div className="saved-list">{clientMessages.map((message) => <article className="saved-item" key={message.id}>
            <div><small>{message.direction === "inbound" ? "واردة" : "صادرة مدخلة يدوياً"}</small><p>{message.body_original}</p></div>
            <div className="form-actions">
              <button type="button" className="text-button" onClick={() => editClientMessage(message)}>تعديل</button>
              <button type="button" className="saved-delete" onClick={() => deleteClientMessage(message)}>حذف</button>
            </div>
          </article>)}</div>
        </section>

        <section className="workspace-section" id="local-opportunities">
          <div className="section-heading"><h2>فرص العمل التي أدخلتها</h2><p>ألصق عنوان ووصف الوظيفة التي وصلت إليها بنفسك. تُحفظ كبيانات محلية ولا ندّعي أنها جُلبت مباشرة من Upwork.</p></div>
          <form className="auth-form" onSubmit={addLocalOpportunity}>
            <input value={localOpportunityTitle} onChange={(e) => setLocalOpportunityTitle(e.target.value)} placeholder="عنوان الوظيفة" required />
            <textarea rows="5" value={localOpportunityDescription} onChange={(e) => setLocalOpportunityDescription(e.target.value)} placeholder="الوصف الأصلي للوظيفة" required />
            <button className="secondary-button" type="submit" disabled={!session}>{localOpportunityEditingId ? "حفظ تعديل الفرصة" : "حفظ الفرصة في حسابي"}</button>
            {localOpportunityEditingId && <button type="button" className="text-button" onClick={() => { setLocalOpportunityEditingId(null); setLocalOpportunityTitle(""); setLocalOpportunityDescription(""); }}>إلغاء التعديل</button>}
          </form>
          <div className="saved-list">{localOpportunities.map((item) => <article className="saved-item" key={item.id}>
            <div><strong>{item.title}</strong><small>المصدر: إدخال محلي من المستخدم</small><p>{item.description}</p>
              <div className="form-actions">
                <button type="button" className="secondary-button" onClick={() => analyzeLocalOpportunity(item)} disabled={!session}>تحليل بمساعدة AI</button>
                <button type="button" className="text-button" onClick={() => useOpportunityForProposal(item)}>إعداد عرض لهذه الفرصة</button>
                <button type="button" className="text-button" onClick={() => editLocalOpportunity(item)}>تعديل</button>
                <button type="button" className="saved-delete" onClick={() => deleteLocalOpportunity(item)}>حذف</button>
              </div>
              {opportunityAnalysis[item.id] && <div className="status-card"><p>{opportunityAnalysis[item.id]}</p></div>}
            </div>
          </article>)}</div>
        </section>

        <section className="workspace-section" id="task-center">
          <div className="section-heading"><div><h2>مركز المهام</h2><p>كل مهامك من جميع المشاريع في مكان واحد. لا تظهر هنا أي مهام تجريبية.</p></div>
            <button type="button" className="text-button" onClick={loadWorkspace} disabled={!session}>تحديث القائمة</button>
          </div>
          <div className="task-toolbar">
            <label className="field"><span>تصفية حسب الحالة</span>
              <select value={taskStatusFilter} onChange={(event) => setTaskStatusFilter(event.target.value)}>
                <option value="all">كل الحالات</option><option value="todo">لم تبدأ</option><option value="in_progress">قيد التنفيذ</option><option value="blocked">متوقفة</option><option value="review">بانتظار المراجعة</option><option value="done">مكتملة</option>
              </select>
            </label>
            <div className="task-counts"><span>الإجمالي: {projects.reduce((total, project) => total + (projectTasks[project.id] || []).length, 0)}</span><span>قيد التنفيذ: {projects.reduce((total, project) => total + (projectTasks[project.id] || []).filter((task) => task.status === "in_progress").length, 0)}</span><span>مكتملة: {projects.reduce((total, project) => total + (projectTasks[project.id] || []).filter((task) => task.status === "done").length, 0)}</span></div>
          </div>
          {(() => {
            const allTasks = projects.flatMap((project) => (projectTasks[project.id] || []).map((task) => ({ ...task, projectTitle: project.title })));
            const visibleTasks = allTasks.filter((task) => taskStatusFilter === "all" || task.status === taskStatusFilter);
            return visibleTasks.length ? <div className="task-list">{visibleTasks.map((task) => {
              const project = projects.find((item) => item.id === task.project_id);
              const statusLabels = { todo: "لم تبدأ", in_progress: "قيد التنفيذ", blocked: "متوقفة", review: "بانتظار المراجعة", done: "مكتملة" };
              return <article className="task-card" key={task.id}>
                <div className="task-card-main"><strong>{task.title}</strong><span className="task-project">المشروع: {task.projectTitle}</span>
                  <small>أُنشئت: {task.created_at ? new Date(task.created_at).toLocaleDateString() : "—"}</small>
                </div>
                <div className="task-card-actions">
                  <label className="field"><span>حالة المهمة</span><select value={task.status} disabled={task.status === "done"} onChange={(event) => updateTaskStatus(task.project_id, task.id, event.target.value)}>
                    <option value="todo">لم تبدأ</option><option value="in_progress">قيد التنفيذ</option><option value="blocked">متوقفة</option><option value="review">بانتظار المراجعة</option><option value="done" disabled>مكتملة (تتطلب اعتماداً)</option>
                  </select></label>
                  <button type="button" className="text-button" onClick={() => editTask(task)}>تعديل</button>
                  <button type="button" className="saved-delete" onClick={() => deleteTask(task.project_id, task.id)}>حذف</button>
                  {task.status !== "done" && <button type="button" className="secondary-button" onClick={() => approveTask(task.project_id, task.id)}>اعتماد الإكمال</button>}
                </div>
              </article>;
            })}</div> : <div className="task-empty"><strong>{allTasks.length ? "لا توجد مهام بهذه الحالة." : "لا توجد مهام محفوظة بعد."}</strong><p>{allTasks.length ? "غيّر عامل التصفية لعرض مهام أخرى." : "أنشئ مشروعاً ثم أضف إليه مهامك؛ ستظهر تلقائياً هنا."}</p><button type="button" className="secondary-button" onClick={() => setActivePage("projects")}>الانتقال إلى المشاريع</button></div>;
          })()}
        </section>

        <section className="workspace-section" id="projects">
          <div className="section-heading"><h2>إدارة المشاريع والمهام</h2><p>مساحة عمل خاصة بحسابك؛ لا يُرسل أي شيء إلى العميل دون موافقتك.</p></div>
          <form className="save-search-form" onSubmit={createProject}>
            <input value={projectTitle} onChange={(e) => setProjectTitle(e.target.value)} placeholder="عنوان المشروع" required />
            <input value={projectDescription} onChange={(e) => setProjectDescription(e.target.value)} placeholder="وصف مختصر (اختياري)" />
            <button className="secondary-button" type="submit" disabled={!session}>{projectEditingId ? "حفظ تعديل المشروع" : "إنشاء مشروع"}</button>
            {projectEditingId && <button type="button" className="text-button" onClick={() => { setProjectEditingId(null); setProjectTitle(""); setProjectDescription(""); }}>إلغاء التعديل</button>}
          </form>
          {projects.length === 0 ? <p className="empty-saved">لا توجد مشاريع محفوظة في حسابك.</p> :
            <div className="saved-list">{projects.map((project) => <article className="saved-item" key={project.id}>
              <div><strong>{project.title}</strong><p>{project.description}</p><small>الحالة: {project.status}</small>
                <div className="form-actions"><button type="button" className="text-button" onClick={() => editProject(project)}>تعديل المشروع</button><button type="button" className="saved-delete" onClick={() => deleteProject(project)}>حذف المشروع</button></div>
                {(projectTasks[project.id] || []).map((task) => <div className="saved-item" key={task.id}>
                  <span>{task.title} — {task.status}</span>
                  {task.status !== "done" && <button className="saved-delete" type="button" onClick={() => approveTask(project.id, task.id)}>اعتماد الإكمال</button>}
                </div>)}
                <form className="save-search-form" onSubmit={(e) => createTask(e, project.id)}>
                  <input value={taskDrafts[project.id] || ""} onChange={(e) => setTaskDrafts((current) => ({ ...current, [project.id]: e.target.value }))} placeholder="مهمة جديدة" />
                  <button className="secondary-button" type="submit">إضافة مهمة</button>
                </form>
              </div>
            </article>)}</div>}
        </section>

        <section className="workspace-section proposals-workspace" id="proposals">
          <div className="section-heading proposals-page-heading">
            <div><h2>عروض التقديم ومسوداتها</h2><p>مراجعة منظمة للنسخة الإنجليزية وترجمتها العربية. لا يوجد إرسال آلي إلى Upwork.</p></div>
            <button type="button" className="primary-button" onClick={startNewProposal}>＋ عرض جديد</button>
          </div>
          {workspaceMessage && <div className="proposal-notice" role="status"><span>{workspaceMessage}</span><button type="button" aria-label="إغلاق التنبيه" onClick={() => setWorkspaceMessage("")}>×</button></div>}
          <div className="proposal-split-view">
            <aside className="proposal-library" aria-label="قائمة عروض التقديم">
              <div className="proposal-library-tools">
                <input value={proposalListSearch} onChange={(e) => setProposalListSearch(e.target.value)} placeholder="ابحث في العروض..." aria-label="ابحث في العروض" />
                <select value={proposalStatusFilter} onChange={(e) => setProposalStatusFilter(e.target.value)} aria-label="تصفية حالة العرض">
                  <option value="all">كل الحالات</option><option value="draft">مسودة</option><option value="review">قيد المراجعة</option><option value="approved">جاهز داخلياً</option><option value="withdrawn">مسحوب</option>
                </select>
              </div>
              <div className="proposal-library-count">{proposals.length.toLocaleString("ar")} عرض محفوظ</div>
              <div className="proposal-library-list">
                {proposals.filter((item) => (proposalStatusFilter === "all" || item.status === proposalStatusFilter) && (item.title || "").toLowerCase().includes(proposalListSearch.trim().toLowerCase())).map((proposal) => (
                  <div className="proposal-library-entry" key={proposal.id}>
                    <button type="button" className={`proposal-library-item ${proposalEditingId === proposal.id ? "active" : ""}`} onClick={() => editProposal(proposal)}>
                      <strong>{proposal.title || "عرض دون عنوان"}</strong>
                      <span className={`proposal-status-badge status-${proposal.status}`}>{({draft:"مسودة",review:"قيد المراجعة",approved:"جاهز داخلياً",withdrawn:"مسحوب"})[proposal.status] || proposal.status}</span>
                      <small>{formatRelativeArabicDate(proposal.updated_at || proposal.created_at) || "تاريخ غير متاح"}</small>
                    </button>
                    <div className="form-actions proposal-list-actions">
                      <button type="button" className="text-button" onClick={() => copyProposalAsDraft(proposal)}>نسخ كمسودة</button>
                      {proposal.status !== "submitted" && <button type="button" className="saved-delete" onClick={() => deleteProposal(proposal)}>حذف</button>}
                    </div>
                  </div>
                ))}
                {proposals.filter((item) => (proposalStatusFilter === "all" || item.status === proposalStatusFilter) && (item.title || "").toLowerCase().includes(proposalListSearch.trim().toLowerCase())).length === 0 && <p className="proposal-library-empty">لا توجد عروض مطابقة لهذا البحث.</p>}
              </div>
            </aside>
            <div className="proposal-editor-panel">
              {!proposalEditorOpen ? <div className="proposal-empty-state">
                <div className="proposal-empty-icon">✎</div><h3>اختر عرضاً للمراجعة</h3><p>حدد عرضاً من القائمة، أو أنشئ عرضاً جديداً للبدء.</p>
                <button type="button" className="primary-button" onClick={startNewProposal}>إنشاء عرض جديد</button>
              </div> : <form className="proposal-editor-form" onSubmit={createProposal}>
                <div className="proposal-editor-toolbar">
                  <label className="proposal-title-field"><span>عنوان الوظيفة</span><input value={proposalTitle} onChange={(e) => setProposalTitle(e.target.value)} placeholder="أدخل عنوان الوظيفة" required /></label>
                  <label className="proposal-status-field"><span>الحالة</span><select value={proposals.find((item) => item.id === proposalEditingId)?.status || "draft"} disabled={!proposalEditingId} onChange={(e) => proposalEditingId && updateProposalStatus(proposalEditingId, e.target.value)}>
                    <option value="draft">مسودة</option><option value="review">قيد المراجعة</option><option value="approved">جاهز داخلياً</option><option value="withdrawn">مسحوب</option>
                  </select></label>
                  <div className="proposal-toolbar-actions">
                    <button type="button" className="secondary-button proposal-ai-button" onClick={generateProposalDraft} disabled={!session || proposalBusy || !proposalTitle.trim() || !proposalUpworkJobId}>{proposalBusy ? <><span className="proposal-spinner"></span> جارٍ التوليد</> : "✦ توليد بمساعدة AI"}</button>
                    <button type="submit" className="primary-button" disabled={!session}>{proposalEditingId ? "حفظ التعديلات" : "حفظ المسودة"}</button>
                  </div>
                </div>
                <label className="proposal-context-field"><span>توجيه إضافي للمساعد (اختياري)</span><textarea value={proposalDescription} onChange={(e) => setProposalDescription(e.target.value)} placeholder="أضف توجيهات خاصة لصياغة العرض. سيستخدم النظام الوصف الأصلي المحفوظ للوظيفة تلقائياً..." rows="4" /></label>
                <div className="proposal-language-tabs" role="tablist" aria-label="لغة العرض"><button type="button" className={proposalMobileTab === "english" ? "active" : ""} onClick={() => setProposalMobileTab("english")}>English Proposal</button><button type="button" className={proposalMobileTab === "arabic" ? "active" : ""} onClick={() => setProposalMobileTab("arabic")}>الترجمة العربية</button></div>
                <div className="proposal-language-grid">
                  <section className={`proposal-language-card proposal-english-card ${proposalMobileTab === "english" ? "mobile-active" : ""}`}>
                    <header><div><h3>English Proposal</h3><small>النسخة المخصصة للإرسال بعد مراجعتك</small></div><button type="button" className="proposal-copy-button" onClick={copyProposalEnglish} disabled={!proposalEnglish.trim()}>{proposalCopied ? "تم النسخ ✓" : "نسخ"}</button></header>
                    <textarea dir="ltr" lang="en" value={proposalEnglish} onChange={(e) => setProposalEnglish(e.target.value)} placeholder="Write your proposal in English..." />
                    <footer><span>{proposalEnglish.trim() ? proposalEnglish.trim().split(/\s+/).length : 0} كلمة</span><span>{proposalEnglish.length.toLocaleString("ar")} حرف</span></footer>
                  </section>
                  <section className={`proposal-language-card proposal-arabic-card ${proposalMobileTab === "arabic" ? "mobile-active" : ""}`}>
                    <header><div><h3>الترجمة العربية للمراجعة</h3><small>للمراجعة فقط — لا يوجد إرسال آلي</small></div></header>
                    <textarea dir="rtl" lang="ar" value={proposalArabic} onChange={(e) => setProposalArabic(e.target.value)} placeholder="تظهر هنا الترجمة العربية للمراجعة..." />
                    <footer><span>{proposalArabic.trim() ? proposalArabic.trim().split(/\s+/).length : 0} كلمة</span><span>{proposalArabic.length.toLocaleString("ar")} حرف</span></footer>
                  </section>
                </div>
                <div className="proposal-editor-bottom"><span>المسودات محفوظة في حسابك. التقديم الفعلي يتم يدوياً عبر Upwork.</span><button type="button" className="text-button" onClick={() => { setProposalEditorOpen(false); setProposalEditingId(null); }}>إغلاق المحرر</button></div>
              </form>}
            </div>
          </div>
          <p className="proposal-safety-note">الحالات المعروضة داخل التطبيق فقط؛ اعتماد العرض لا يعني إرساله إلى Upwork.</p>
        </section>


        <section className="next-steps">
          <div><span className="step-number">02</span><h3>تحليل الفرص</h3><p>مطابقة الخبرة، قابلية التنفيذ، مساهمة AI، التدخل البشري والجدوى.</p></div>
          <div><span className="step-number">03</span><h3>التقديم والمتابعة</h3><p>إعداد عرض إنجليزي وترجمة عربية للمراجعة قبل أي إرسال.</p></div>
          <div><span className="step-number">04</span><h3>تنفيذ المشروع</h3><p>تقسيم العمل، إنتاج المخرجات، الاختبار والمراجعة قبل التسليم.</p></div>
        </section>
        <footer className="site-footer">
          <span>Upwork AI Assistant · مساحة عمل ذكية بالتعاون بين الإنسان والذكاء الاصطناعي</span>
          <span className="footer-links">
            <a href="https://htst-d.web.app" target="_blank" rel="noreferrer">تصميم وتطوير HT STUDIO DESIGN ↗</a>
            <a href="https://upwork-ai-assistant-web-pvoy.onrender.com" target="_blank" rel="noreferrer">زيارة Upwork AI Assistant ↗</a>
          </span>
          <small>نسخة قيد التطوير · لا تُعرض وظائف افتراضية أو نتائج مختلقة.</small>
        </footer>
      </main>
    </div>
  );
}

createRoot(document.getElementById("root")).render(<App />);
