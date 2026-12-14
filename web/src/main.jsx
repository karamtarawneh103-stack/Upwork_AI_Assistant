import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";

const initialFilters = {
  q: "", payment_type: "", experience_level: "", min_budget: "",
  max_budget: "", skills: "", posted_within_days: ""
};

function App() {
  const [health, setHealth] = useState("checking");
  const [filters, setFilters] = useState(initialFilters);
  const [sourceMessage, setSourceMessage] = useState("جارٍ التحقق من اتصال الخدمة...");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    fetch("/api/health")
      .then((response) => {
        if (!response.ok) throw new Error("تعذر الوصول إلى خدمة الموقع.");
        return response.json();
      })
      .then((data) => {
        setHealth(data.status);
        setSourceMessage(data.opportunity_source === "connected"
          ? "مصدر الوظائف متصل."
          : "مصدر الوظائف غير متصل حالياً. لن نعرض بيانات تجريبية.");
      })
      .catch(() => {
        setHealth("offline");
        setSourceMessage("تعذر الاتصال بالخادم. تحقق من تشغيل خدمة API.");
      });
  }, []);

  function update(key, value) {
    setFilters((current) => ({ ...current, [key]: value }));
  }

  async function search(event) {
    event.preventDefault();
    setLoading(true);
    const params = new URLSearchParams();
    Object.entries(filters).forEach(([key, value]) => {
      if (value !== "") params.set(key, value);
    });
    try {
      const response = await fetch(`/api/v1/opportunities?${params.toString()}`);
      const result = await response.json();
      if (response.status === 503) {
        setSourceMessage(result.detail?.message || "مصدر الوظائف غير متاح.");
      } else if (!response.ok) {
        setSourceMessage(result.detail || "تعذر تنفيذ البحث.");
      } else {
        setSourceMessage("تم تحديث نتائج البحث من المصدر المتصل.");
      }
    } catch {
      setSourceMessage("تعذر الاتصال بالخادم. لم يتم تحميل وظائف.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand-mark">U<span>AI</span></div>
        <div className="brand-copy"><strong>Upwork Assistant</strong><small>بيئة إنجاز المشاريع</small></div>
        <nav aria-label="التنقل الرئيسي">
          <a className="active" href="#opportunities">⌕ <span>اكتشاف الوظائف</span></a>
          <a href="#proposals">↗ <span>عروض التقديم</span></a>
          <a href="#projects">▤ <span>مشاريعي</span></a>
          <a href="#workspace">✳ <span>مساحة التنفيذ</span></a>
          <a href="#delivery">✓ <span>المراجعة والتسليم</span></a>
        </nav>
        <div className="sidebar-note"><span className="pulse"></span> الإنسان يقود، والذكاء الاصطناعي يساعد.</div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div><span className="eyebrow">مساحة العمل</span><h1>ابدأ من الفرصة، وانتهِ بإنجاز المشروع.</h1></div>
          <div className={`connection-pill ${health}`}><i></i>{health === "ok" ? "الخادم متصل" : health === "checking" ? "جارٍ الاتصال" : "الخادم غير متاح"}</div>
        </header>

        <section className="intro-card">
          <div><span className="eyebrow light">مسار العمل</span><h2>من البحث عن وظيفة إلى تسليم عمل متقن</h2><p>ابحث، قيّم، قدّم، ثم نفّذ بالتعاون مع الذكاء الاصطناعي. قراراتك وموافقتك تبقيان أساس كل خطوة.</p></div>
          <div className="workflow"><span>01 <b>اكتشف</b></span><span>02 <b>حلّل</b></span><span>03 <b>قدّم</b></span><span>04 <b>أنجز</b></span></div>
        </section>

        <section className="section-heading" id="opportunities">
          <div><span className="eyebrow">الخطوة الأولى</span><h2>البحث المتقدم عن الوظائف</h2><p>اجمع معايير البحث لتضييق النتائج دون إخفاء الوظائف لمجرد انخفاض المطابقة.</p></div>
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
          <div className="form-actions"><button className="primary-button" type="submit" disabled={loading}>{loading ? "جارٍ البحث..." : "بحث بالمعايير المحددة ←"}</button><button className="text-button" type="button" onClick={() => setFilters(initialFilters)}>مسح الفلاتر</button></div>
        </form>

        <section className="status-card" aria-live="polite">
          <div className="status-icon">i</div><div><strong>حالة مصدر الوظائف</strong><p>{sourceMessage}</p></div>
        </section>

        <section className="next-steps">
          <div><span className="step-number">02</span><h3>تحليل الفرص</h3><p>مطابقة الخبرة، قابلية التنفيذ، مساهمة AI، التدخل البشري والجدوى.</p></div>
          <div><span className="step-number">03</span><h3>التقديم والمتابعة</h3><p>إعداد عرض إنجليزي وترجمة عربية للمراجعة قبل أي إرسال.</p></div>
          <div><span className="step-number">04</span><h3>تنفيذ المشروع</h3><p>تقسيم العمل، إنتاج المخرجات، الاختبار والمراجعة قبل التسليم.</p></div>
        </section>
        <footer>نسخة تأسيسية قيد التطوير · لا تُعرض وظائف افتراضية أو نتائج مختلقة.</footer>
      </main>
    </div>
  );
}

createRoot(document.getElementById("root")).render(<App />);
