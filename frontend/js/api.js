(() => {
  'use strict';

  const API_BASE = 'http://127.0.0.1:8000';
  const state = { courses: [], chapters: [], selectedCourse: '' };
  const listeners = [];

  const $ = (id) => document.getElementById(id);
  const esc = (v) =>
    String(v ?? '').replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));

  async function api(path, options = {}) {
    const isForm = options.body instanceof FormData;
    const headers = isForm ? {} : { 'Content-Type': 'application/json' };
    const res = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers: { ...headers, ...(options.headers || {}) },
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const msg = Array.isArray(data.detail)
        ? data.detail.map((e) => e.msg).join('; ')
        : data.detail || `Lỗi HTTP ${res.status}`;
      throw new Error(msg);
    }
    return data;
  }

  async function downloadFile(path, options = {}, fallbackName = 'de_thi.docx') {
    const res = await fetch(`${API_BASE}${path}`, options);
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(data.detail || `Không tải được file (HTTP ${res.status})`);
    }
    const cd = res.headers.get('Content-Disposition') || '';
    const match = cd.match(/filename="?([^"]+)"?/i);
    const filename = match ? match[1] : fallbackName;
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
      btn.dataset.orig = btn.textContent;
      btn.disabled = true;
      btn.textContent = label;
    } else {
      btn.disabled = false;
      if (btn.dataset.orig) btn.textContent = btn.dataset.orig;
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
    $('total-questions').textContent = `${overview.tong_cau_hoi ?? 0} câu`;
    state.courses = catalog.mon_hoc || [];
    state.chapters = catalog.chuong || [];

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
        .map((c) => `<option value="${esc(c.ma_mon_hoc)}">${esc(c.ma_mon_hoc)} — ${esc(c.ten_mon_hoc)} (${c.so_cau ?? 0})</option>`)
        .join('');
      sel.value = state.selectedCourse;
    }
    notifyCatalog();
  }

  function switchView(name) {
    document.querySelectorAll('.nav-btn').forEach((b) => b.classList.toggle('is-active', b.dataset.view === name));
    ['m1', 'm2', 'm3'].forEach((v) => $(`view-${v}`).classList.toggle('is-hidden', v !== name));
  }

  async function initApp() {
    document.querySelectorAll('.nav-btn').forEach((b) =>
      b.addEventListener('click', () => switchView(b.dataset.view))
    );
    $('course-select').addEventListener('change', (e) => {
      state.selectedCourse = e.target.value;
      notifyCatalog();
    });

    const st = $('api-status');
    try {
      await api('/api/health');
      st.textContent = 'Đã kết nối API';
      st.className = 'pill pill-on';
      await refreshCatalog();
    } catch {
      st.textContent = 'Chưa kết nối API';
      st.className = 'pill pill-off';
      toast('Chưa kết nối được FastAPI (http://127.0.0.1:8000). Hãy bật uvicorn.', 'err');
    }
  }

  window.SQB = { $, esc, state, api, downloadFile, toast, setBusy, refreshCatalog, onCatalogChange, currentCourseObj };
  document.addEventListener('DOMContentLoaded', initApp);
})();