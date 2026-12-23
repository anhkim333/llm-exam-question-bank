(() => {
  'use strict';

  const {
    $, esc, state, api, setBusy, onCatalogChange,
    toggleSymbolPopover, closeSymbolPopover,
  } = window.SQB;

  const OPTS = ['A', 'B', 'C', 'D'];
  const PAGE_SIZE = 20;
  const DEFAULT_BLOOMS = [
    { ma_muc_do: 1, ten_muc_do: 'Nhận biết' }, { ma_muc_do: 2, ten_muc_do: 'Thông hiểu' },
    { ma_muc_do: 3, ten_muc_do: 'Vận dụng' }, { ma_muc_do: 4, ten_muc_do: 'Vận dụng cao' },
  ];

  let activeArchiveTab = 'questions';
  let lastCourse = '';
  let currentPage = 1;
  let totalPages = 0;
  let showAnswers = false;
  let lastPayload = null;
  let bankReqId = 0;

  const partLetter = (idx) => (idx >= 0 && idx < 26 ? String.fromCharCode(97 + idx) : `y${idx + 1}`);
  const isQuestionsVisible = () => state.activeView === 'archive' && activeArchiveTab === 'questions';

  function getGroupKindMeta(item) {
    const loai = String(item?.loai_cau || '').trim().toUpperCase();
    const kieu = String(item?.kieu_hien_thi || '').trim().toLowerCase();
    if (loai === 'GROUP_MCQ') return { badge: 'GROUP_MCQ · Trắc nghiệm chùm', isMultiLetter: false };
    if (loai === 'GROUP_ESSAY' && kieu === 'chum') return { badge: 'Tự luận chùm', isMultiLetter: false };
    return { badge: 'Tự luận nhiều ý', isMultiLetter: true };
  }

  function syncFilterOptions(resetChapter = false) {
    const chSel = $('bank-chapter');
    const prevCh = resetChapter ? '' : chSel.value;
    const chaps = state.chapters.filter((c) => c.ma_mon_hoc === state.selectedCourse);
    chSel.innerHTML =
      '<option value="">Tất cả chương</option>' +
      chaps.map((c) => `<option value="${esc(c.ma_chuong)}">${esc(c.ten_chuong)}</option>`).join('');
    chSel.value = prevCh && [...chSel.options].some((o) => o.value === prevCh) ? prevCh : '';

    const blSel = $('bank-bloom');
    const prevBl = blSel.value;
    const blooms = state.blooms.length ? state.blooms : DEFAULT_BLOOMS;
    blSel.innerHTML =
      '<option value="">Tất cả mức</option>' +
      blooms.map((b) => `<option value="${esc(b.ma_muc_do)}">${esc(b.ma_muc_do)} - ${esc(b.ten_muc_do)}</option>`).join('');
    blSel.value = prevBl && [...blSel.options].some((o) => o.value === prevBl) ? prevBl : '';
  }

  function renderMcqOptions(item) {
    const opts = item?.lua_chon && typeof item.lua_chon === 'object' ? item.lua_chon : {};
    const rightKey = String(item?.dap_an_dung || '').trim().toUpperCase();
    return `<div class="q-opts">${OPTS.map((k) => {
      const isRight = showAnswers && rightKey === k;
      return `<div class="${isRight ? 'opt-right' : ''}"><b>${esc(k)}.</b> ${esc(opts[k] || '')}${isRight ? ' ✓' : ''}</div>`;
    }).join('')}</div>`;
  }

  function renderAnswerBlock(item, label = 'Hướng dẫn chấm') {
    if (String(item?.loai_cau || '').toUpperCase() === 'MCQ') return renderMcqOptions(item);
    if (!showAnswers) return '';
    const key = String(item?.dap_an_dung || '').trim() || '(Chưa nhập hướng dẫn chấm)';
    return `<div class="essay-key"><b>${esc(label)}:</b> ${esc(key)}</div>`;
  }

  function renderSingleCard(item) {
    const loai = String(item.loai_cau || 'ESSAY').toUpperCase();
    const meta = [
      item.ten_chuong,
      item.ma_muc_do ? `B${item.ma_muc_do} · ${item.ten_muc_do}` : item.ten_muc_do,
      item.clo, item.trong_so ? `Trọng số ${item.trong_so}` : '',
    ].filter(Boolean).join(' · ');
    return `<div class="item-card"><div class="row-between wrap"><div class="btn-group wrap"><span class="badge badge-neutral">${esc(item.ma_hien_thi)}</span><span class="badge ${loai === 'MCQ' ? 'badge-ok' : 'badge-warn'}">${esc(loai === 'MCQ' ? 'Trắc nghiệm' : 'Tự luận')}</span></div><span class="muted small-text">${esc(meta)}</span></div><p class="item-text">${esc(item.noi_dung)}</p>${renderAnswerBlock(item)}</div>`;
  }

  function renderGroupCard(item) {
    const kind = getGroupKindMeta(item);
    const children = Array.isArray(item.cac_y_con) ? item.cac_y_con : [];
    const headMeta = [item.ten_chuong, `${children.length} ý con`].filter(Boolean).join(' · ');
    const childrenHtml = children.map((c, idx) => {
      const orderNum = Number(c.thu_tu_y) || idx + 1;
      const prefix = kind.isMultiLetter ? `Ý ${partLetter(orderNum - 1)})` : `Câu con ${orderNum}`;
      const cMeta = [
        c.ma_hien_thi,
        c.ten_chuong && c.ten_chuong !== item.ten_chuong ? c.ten_chuong : '',
        c.ma_muc_do ? `B${c.ma_muc_do} · ${c.ten_muc_do}` : c.ten_muc_do,
        c.clo, c.trong_so ? `Trọng số ${c.trong_so}` : '',
      ].filter(Boolean).join(' · ');
      return `<div class="bank-child-item"><div class="row-between wrap"><b>${esc(prefix)}</b><span class="muted small-text">${esc(cMeta)}</span></div><p class="item-text">${esc(c.noi_dung)}</p>${renderAnswerBlock(c, `Hướng dẫn chấm (${prefix})`)}</div>`;
    }).join('');
    return `<div class="item-card bank-group-card"><div class="row-between wrap"><div class="btn-group wrap"><span class="badge badge-neutral">${esc(item.ma_hien_thi)}</span><span class="badge badge-ok">${esc(kind.badge)}</span></div><span class="muted small-text">${esc(headMeta)}</span></div><p class="item-text">${esc(item.noi_dung)}</p><div class="bank-children">${childrenHtml || '<p class="muted small-text">Nhóm chưa có ý con.</p>'}</div></div>`;
  }

  function renderBankPayload(data) {
    if (!data) return;
    const list = Array.isArray(data.danh_sach) ? data.danh_sach : [];
    const tongDonVi = Number(data.tong_don_vi || 0);
    const tongCauHoi = Number(data.tong_cau_hoi || 0);
    totalPages = Number(data.tong_trang || 0);
    currentPage = Number(data.trang || 1);

    $('bank-summary').textContent = tongDonVi
      ? `Khớp ${tongDonVi} đơn vị gốc (${tongCauHoi} câu/ý)`
      : 'Không có câu hỏi nào khớp bộ lọc.';

    $('bank-list').innerHTML = list.length
      ? list.map((item) => (item.la_nhom ? renderGroupCard(item) : renderSingleCard(item))).join('')
      : '<div class="empty-box">Chưa có câu hỏi phù hợp trong học phần này. Thử xóa bớt bộ lọc hoặc nhập thêm câu mới.</div>';

    const pager = $('bank-pager');
    pager.classList.toggle('is-hidden', totalPages <= 1);
    $('bank-page-info').textContent = `Trang ${currentPage} / ${Math.max(1, totalPages)}`;
    $('btn-bank-prev').disabled = currentPage <= 1;
    $('btn-bank-next').disabled = currentPage >= totalPages;
  }

  async function loadBank(page = 1, triggerBtn = null) {
    closeSymbolPopover();
    const targetCourse = state.selectedCourse;
    const reqId = ++bankReqId;

    if (!targetCourse) {
      lastPayload = null;
      $('bank-summary').textContent = 'Chưa chọn học phần';
      $('bank-list').innerHTML = '<div class="empty-box">Hãy chọn một học phần trên thanh công cụ để xem kho câu hỏi.</div>';
      $('bank-pager').classList.add('is-hidden');
      return;
    }

    const params = new URLSearchParams({
      ma_mon_hoc: targetCourse,
      trang: String(Math.max(1, page)),
      kich_thuoc_trang: String(PAGE_SIZE),
    });
    if ($('bank-chapter').value) params.set('chuong', $('bank-chapter').value);
    if ($('bank-bloom').value) params.set('bloom', $('bank-bloom').value);
    if ($('bank-type').value) params.set('loai_cau', $('bank-type').value);
    const kw = $('bank-keyword').value.trim();
    if (kw) params.set('tu_khoa', kw);

    if (triggerBtn) setBusy(triggerBtn, true, 'Đang tải...');
    else $('bank-summary').textContent = 'Đang tải kho câu hỏi...';

    try {
      const data = await api(`/api/cau-hoi?${params.toString()}`);
      if (reqId !== bankReqId || state.selectedCourse !== targetCourse) return;
      lastPayload = data;
      renderBankPayload(data);
    } catch (err) {
      if (reqId !== bankReqId || state.selectedCourse !== targetCourse) return;
      lastPayload = null;
      $('bank-summary').textContent = 'Lỗi tải dữ liệu';
      $('bank-list').innerHTML = `<div class="alert alert-err">${esc(err.message)}</div>`;
      $('bank-pager').classList.add('is-hidden');
    } finally {
      if (triggerBtn) setBusy(triggerBtn, false);
    }
  }

  function switchArchiveTab(tabName) {
    closeSymbolPopover();
    activeArchiveTab = tabName;
    document.querySelectorAll('[data-archivetab]').forEach((b) =>
      b.classList.toggle('is-active', b.dataset.archivetab === tabName)
    );
    $('m1-bank')?.classList.toggle('is-hidden', tabName !== 'questions');
    $('archive-exams')?.classList.toggle('is-hidden', tabName !== 'exams');
    document.dispatchEvent(new CustomEvent('sqb:archivetab', { detail: { tab: tabName } }));
    if (tabName === 'questions' && state.activeView === 'archive') {
      loadBank(1);
    }
  }

  function initArchiveQuestions() {
    if (!$('m1-bank')) return;
    syncFilterOptions(true);

    document.querySelectorAll('[data-archivetab]').forEach((b) =>
      b.addEventListener('click', () => switchArchiveTab(b.dataset.archivetab))
    );

    document.addEventListener('sqb:view', (e) => {
      if (e.detail?.view === 'archive' && activeArchiveTab === 'questions') {
        loadBank(1);
      }
    });

    onCatalogChange(() => {
      const changed = state.selectedCourse !== lastCourse;
      lastCourse = state.selectedCourse;
      syncFilterOptions(changed);
      currentPage = 1;
      if (isQuestionsVisible()) loadBank(1);
    });

    $('bank-filter-form').addEventListener('submit', (e) => {
      e.preventDefault();
      loadBank(1, $('btn-bank-filter'));
    });

    ['bank-chapter', 'bank-bloom', 'bank-type'].forEach((id) =>
      $(id).addEventListener('change', () => loadBank(1))
    );

    $('bank-filter-form').addEventListener('click', (e) => {
      const symBtn = e.target.closest('.sym-btn[data-sym-target]');
      if (!symBtn) return;
      const target = $(symBtn.dataset.symTarget);
      if (target) toggleSymbolPopover(symBtn, target);
    });

    $('btn-bank-reset').addEventListener('click', () => {
      closeSymbolPopover();
      $('bank-filter-form').reset();
      syncFilterOptions(true);
      loadBank(1);
    });

    $('bank-show-ans').addEventListener('change', (e) => {
      showAnswers = e.target.checked;
      if (lastPayload) renderBankPayload(lastPayload);
    });

    $('btn-bank-prev').addEventListener('click', () => {
      if (currentPage > 1) loadBank(currentPage - 1);
    });
    $('btn-bank-next').addEventListener('click', () => {
      if (currentPage < totalPages) loadBank(currentPage + 1);
    });
  }

  document.addEventListener('DOMContentLoaded', initArchiveQuestions);
})();
