(() => {
  'use strict';

  const API_BASE = 'http://127.0.0.1:8000';
  const OPTS = ['A', 'B', 'C', 'D'];const API_BASE =
  window.location.port === '5500'
    ? `${window.location.protocol}//${window.location.hostname}:8000`
    : window.location.origin;
  const CLOS = ['CLO1', 'CLO2', 'CLO3', 'CLO4'];
  const state = { courses: [], chapters: [], blooms: [], selectedCourse: '', activeView: 'm1' };
  const listeners = [];

  const $ = (id) => document.getElementById(id);
  const esc = (v) =>
    String(v ?? '').replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  const partLetter = (idx) => (idx >= 0 && idx < 26 ? String.fromCharCode(97 + idx) : `y${idx + 1}`);

  function parseOptionalWeight(raw, prefix = '') {
    const str = String(raw ?? '').trim();
    if (!str) return null;
    const val = Number(str.replace(',', '.'));
    if (!Number.isFinite(val) || val <= 0) {
      throw new Error(`${prefix}Trọng số điểm phải là số lớn hơn 0.`);
    }
    return val;
  }

  function parseNullableInt(raw) {
    if (raw === null || raw === undefined || typeof raw === 'boolean') return null;
    const str = String(raw).trim();
    if (!str) return null;
    const n = Number(str);
    return Number.isInteger(n) ? n : null;
  }

  function formatQuestionTypeLabel(loaiCau, kieuHienThi = '') {
    const loai = String(loaiCau || '').trim().toUpperCase();
    const kieu = String(kieuHienThi || '').trim().toLowerCase();
    if (loai === 'MCQ') return 'Trắc nghiệm';
    if (loai === 'ESSAY') return 'Tự luận';
    if (loai === 'GROUP_MCQ') return 'Trắc nghiệm chùm';
    if (loai === 'GROUP_ESSAY') return kieu === 'chum' ? 'Tự luận chùm' : 'Tự luận nhiều ý';
    return loai || 'Tự luận';
  }

  function formatSimilarityPct(score) {
    if (score == null || score === '') return '';
    const n = Number(score);
    if (!Number.isFinite(n)) return '';
    const clamped = Math.max(0, Math.min(1, n));
    return `${(clamped * 100).toFixed(1)}%`;
  }

  function isAbortError(err, signal = null) {
    return err?.name === 'AbortError' || Boolean(signal?.aborted);
  }

  function setApiStatus(connected) {
    const st = $('api-status');
    if (!st) return;
    st.textContent = connected ? 'Đã kết nối API' : 'Chưa kết nối API';
    st.className = connected ? 'pill pill-on' : 'pill pill-off';
  }

  function extractErrorMessage(data, fallback) {
    const detail = data?.detail;
    if (typeof detail === 'string' && detail.trim()) return detail.trim();
    if (Array.isArray(detail) && detail.length) {
      const parts = detail
        .map((e) => {
          if (typeof e === 'string') return e;
          if (e && typeof e === 'object') {
            const loc = Array.isArray(e.loc)
              ? e.loc.filter((p) => p !== 'body' && p !== 'query' && p !== 'path').join('.')
              : '';
            const msg = typeof e.msg === 'string' ? e.msg : JSON.stringify(e);
            return loc ? `${loc}: ${msg}` : msg;
          }
          return String(e);
        })
        .filter(Boolean);
      if (parts.length) return parts.join('; ');
    }
    if (detail && typeof detail === 'object') {
      if (typeof detail.msg === 'string' && detail.msg.trim()) return detail.msg.trim();
      if (typeof detail.message === 'string' && detail.message.trim()) return detail.message.trim();
      return JSON.stringify(detail);
    }
    return fallback;
  }

  async function safeFetch(path, options = {}) {
    let res;
    try {
      res = await fetch(`${API_BASE}${path}`, options);
    } catch (err) {
      if (isAbortError(err, options.signal)) throw err;
      setApiStatus(false);
      throw new Error(`Không kết nối được tới máy chủ API (${API_BASE}). Hãy kiểm tra uvicorn đang chạy.`);
    }
    setApiStatus(true);
    return res;
  }

  async function api(path, options = {}) {
    const isForm = options.body instanceof FormData;
    const headers = isForm ? {} : { 'Content-Type': 'application/json' };
    const res = await safeFetch(path, {
      ...options,
      headers: { ...headers, ...(options.headers || {}) },
    });
    const data = await res.json().catch(() => ({}));
    if (options.signal?.aborted) {
      throw new DOMException('Aborted', 'AbortError');
    }
    if (!res.ok) {
      throw new Error(extractErrorMessage(data, `Lỗi HTTP ${res.status}`));
    }
    return data;
  }

  async function downloadFile(path, options = {}, fallbackName = 'de_thi.docx') {
    const res = await safeFetch(path, options);
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(extractErrorMessage(data, `Không tải được file (HTTP ${res.status})`));
    }
    const cd = res.headers.get('Content-Disposition') || '';
    const match = cd.match(/(?:^|;\s*)filename="?([^";\r\n]+)"?/i);
    const rawName = match ? match[1].trim().replace(/[\\/]+/g, '_') : '';
    const filename = rawName || fallbackName;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function toast(msg, type = 'info') {
    const box = $('toast-box');
    const el = document.createElement('div');
    el.className = `toast toast-${type}`;
    el.textContent = msg;
    box.appendChild(el);
    setTimeout(() => el.remove(), 4000);
  }

  function setBusy(btn, busy, label = 'Đang xử lý...') {
    if (!btn) return;
    if (busy) {
      if (!btn.dataset.orig) btn.dataset.orig = btn.textContent;
      btn.disabled = true;
      btn.textContent = label;
    } else {
      btn.disabled = false;
      if (btn.dataset.orig) {
        btn.textContent = btn.dataset.orig;
        delete btn.dataset.orig;
      }
    }
  }

  function onCatalogChange(fn) {
    listeners.push(fn);
  }

  function notifyCatalog() {
    const filtered = state.chapters.filter((c) => c.ma_mon_hoc === state.selectedCourse);
    $('chapter-list').innerHTML = filtered
      .map((c) => `<option value="${esc(c.ten_chuong)}"></option>`)
      .join('');
    listeners.forEach((fn) => fn());
  }

  function currentCourseObj() {
    return state.courses.find((c) => c.ma_mon_hoc === state.selectedCourse) || null;
  }

  async function refreshCatalog(preferCode) {
    const [overview, catalog] = await Promise.all([api('/api/tong-quan'), api('/api/danh-muc')]);
    $('total-questions').textContent = `Tổng kho: ${overview.tong_cau_hoi ?? 0} câu`;
    state.courses = catalog.mon_hoc || [];
    state.chapters = catalog.chuong || [];
    state.blooms = catalog.bloom || [];

    const sel = $('course-select');
    if (!state.courses.length) {
      state.selectedCourse = '';
      sel.innerHTML = '<option value="">Chưa có học phần</option>';
    } else {
      const target = preferCode || state.selectedCourse;
      state.selectedCourse = state.courses.some((c) => c.ma_mon_hoc === target)
        ? target
        : state.courses[0].ma_mon_hoc;
      sel.innerHTML = state.courses
        .map((c) => `<option value="${esc(c.ma_mon_hoc)}">${esc(c.ma_mon_hoc)} — ${esc(c.ten_mon_hoc)} (${esc(c.so_cau ?? 0)})</option>`)
        .join('');
      sel.value = state.selectedCourse;
    }
    notifyCatalog();
  }

  function switchView(name) {
    closeSymbolPopover();
    state.activeView = name;
    document.querySelectorAll('.nav-btn').forEach((b) => b.classList.toggle('is-active', b.dataset.view === name));
    ['m1', 'm2', 'm3', 'archive'].forEach((v) => $(`view-${v}`)?.classList.toggle('is-hidden', v !== name));
    document.dispatchEvent(new CustomEvent('sqb:view', { detail: { view: name } }));
  }

  /* ---- Helper Popover ký tự Toán–CNTT Unicode dùng chung (M1, M2) ---- */
  const SYMBOL_GROUPS = [
    {
      title: 'Toán & Độ phức tạp',
      items: ['≤', '≥', '≠', '≈', '±', '×', '÷', '∞', '∑', '∏', '√', '→', '↔', '²', '³', 'ⁿ', 'ᵢ', 'ⱼ', 'log₂'],
    },
    {
      title: 'Đại số quan hệ & Logic',
      items: ['σ', 'π', '⋈', '∪', '∩', '−', '∀', '∃', '∈', '∉', '⊂', '⊆', '∅', '∧', '∨', '¬', '⇒', '⇔'],
    },
  ];

  let symPopoverEl = null;
  let symActiveTarget = null;
  let symActiveBtn = null;

  function insertAtCursor(el, text) {
    if (!el || typeof el.value !== 'string') return;
    const val = el.value;
    const start = typeof el.selectionStart === 'number' ? el.selectionStart : val.length;
    const end = typeof el.selectionEnd === 'number' ? el.selectionEnd : val.length;
    el.value = val.slice(0, start) + text + val.slice(end);
    const nextPos = start + text.length;
    el.focus();
    if (typeof el.setSelectionRange === 'function') {
      el.setSelectionRange(nextPos, nextPos);
    }
    el.dispatchEvent(new Event('input', { bubbles: true }));
  }

  function isSymbolPopoverOpen() {
    return Boolean(symPopoverEl && !symPopoverEl.classList.contains('is-hidden'));
  }

  function closeSymbolPopover() {
    if (symPopoverEl) symPopoverEl.classList.add('is-hidden');
    symActiveTarget = null;
    symActiveBtn = null;
  }

  function ensureSymbolPopover() {
    if (symPopoverEl) return symPopoverEl;
    const pop = document.createElement('div');
    pop.className = 'sym-popover is-hidden';
    pop.setAttribute('role', 'dialog');
    pop.setAttribute('aria-label', 'Bảng ký tự Toán – CNTT');
    pop.innerHTML = SYMBOL_GROUPS.map((g) => `
      <div>
        <div class="sym-group-title">${esc(g.title)}</div>
        <div class="sym-grid">${g.items.map((sym) => `<button class="sym-key" type="button" data-sym="${esc(sym)}">${esc(sym)}</button>`).join('')}</div>
      </div>`).join('');

    pop.addEventListener('mousedown', (e) => {
      if (e.target.closest('.sym-key')) e.preventDefault();
    });
    pop.addEventListener('click', (e) => {
      const btn = e.target.closest('.sym-key');
      if (!btn || !symActiveTarget) return;
      insertAtCursor(symActiveTarget, btn.dataset.sym || '');
    });
    document.addEventListener('mousedown', (e) => {
      if (!symPopoverEl || symPopoverEl.classList.contains('is-hidden')) return;
      if (symPopoverEl.contains(e.target) || (symActiveBtn && symActiveBtn.contains(e.target))) return;
      closeSymbolPopover();
    });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') closeSymbolPopover();
    });
    document.body.appendChild(pop);
    symPopoverEl = pop;
    return pop;
  }

  function toggleSymbolPopover(triggerBtn, targetEl) {
    if (!triggerBtn || !targetEl) return;
    const pop = ensureSymbolPopover();
    if (!pop.classList.contains('is-hidden') && symActiveBtn === triggerBtn) {
      closeSymbolPopover();
      return;
    }
    symActiveBtn = triggerBtn;
    symActiveTarget = targetEl;
    pop.classList.remove('is-hidden');

    const rect = triggerBtn.getBoundingClientRect();
    const popW = pop.offsetWidth || 312;
    const popH = pop.offsetHeight || 220;
    const left = Math.max(8, Math.min(rect.right - popW, window.innerWidth - popW - 8));
    const spaceBelow = window.innerHeight - rect.bottom;
    const top = spaceBelow >= popH + 8
      ? rect.bottom + 6
      : Math.max(8, rect.top - popH - 6);
    pop.style.left = `${Math.round(left)}px`;
    pop.style.top = `${Math.round(top)}px`;
  }

  const VN_DATETIME_FMT = new Intl.DateTimeFormat('vi-VN', {
    timeZone: 'Asia/Ho_Chi_Minh',
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  });

  function formatVnDateTime(isoInput) {
    if (!isoInput) return '';
    let raw = String(isoInput).trim();
    if (!raw) return '';
    if (/^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}/.test(raw) && !/(?:Z|[+-]\d{2}:?\d{2})$/i.test(raw)) {
      raw = `${raw.replace(' ', 'T')}Z`;
    }
    const dt = new Date(raw);
    if (Number.isNaN(dt.getTime())) return '';
    const parts = {};
    for (const p of VN_DATETIME_FMT.formatToParts(dt)) {
      if (p.type !== 'literal') parts[p.type] = p.value;
    }
    const hh = parts.hour === '24' ? '00' : parts.hour;
    if (!parts.day || !parts.month || !parts.year || !hh || !parts.minute) return '';
    return `${parts.day}/${parts.month}/${parts.year} ${hh}:${parts.minute}`;
  }

  async function initApp() {
    document.addEventListener('mousedown', (e) => {
      if (e.target.closest('.sym-btn')) e.preventDefault();
    });
    document.querySelectorAll('.nav-btn').forEach((b) =>
      b.addEventListener('click', () => switchView(b.dataset.view))
    );
    $('course-select').addEventListener('change', (e) => {
      state.selectedCourse = e.target.value;
      notifyCatalog();
    });

    try {
      await api('/api/health');
    } catch (err) {
      setApiStatus(false);
      toast(err.message, 'err');
      return;
    }

    try {
      await refreshCatalog();
    } catch (err) {
      toast(err.message, 'err');
    }
  }

  window.SQB = {
    $,
    esc,
    OPTS,
    CLOS,
    partLetter,
    parseOptionalWeight,
    parseNullableInt,
    formatQuestionTypeLabel,
    formatSimilarityPct,
    formatVnDateTime,
    isAbortError,
    state,
    api,
    downloadFile,
    toast,
    setBusy,
    refreshCatalog,
    onCatalogChange,
    currentCourseObj,
    switchView,
    SYMBOL_GROUPS,
    insertAtCursor,
    isSymbolPopoverOpen,
    toggleSymbolPopover,
    closeSymbolPopover,
  };
  document.addEventListener('DOMContentLoaded', initApp);
})();