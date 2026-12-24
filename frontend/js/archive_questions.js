(() => {
  'use strict';

  const {
    $, esc, formatQuestionTypeLabel, state, api, toast, setBusy, refreshCatalog, onCatalogChange,
    toggleSymbolPopover, closeSymbolPopover,
  } = window.SQB;

  const OPTS = ['A', 'B', 'C', 'D'];
  const CLOS = ['CLO1', 'CLO2', 'CLO3', 'CLO4'];
  const PAGE_SIZE = 20;
  const MAX_LEN = 5000;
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
  let editingItem = null;
  let editSaving = false;
  let backdropMouseDown = false;

  const partLetter = (idx) => (idx >= 0 && idx < 26 ? String.fromCharCode(97 + idx) : `y${idx + 1}`);
  const isQuestionsVisible = () => state.activeView === 'archive' && activeArchiveTab === 'questions';
  const getBloomsList = () => (state.blooms.length ? state.blooms : DEFAULT_BLOOMS);
  const findUnitById = (id) => (lastPayload?.danh_sach || []).find((x) => Number(x.ma_cau_hoi) === Number(id)) || null;

  function getGroupKindMeta(item) {
    const loai = String(item?.loai_cau || '').trim().toUpperCase();
    const kieu = String(item?.kieu_hien_thi || '').trim().toLowerCase();
    return {
      badge: formatQuestionTypeLabel(loai || 'GROUP_ESSAY', kieu),
      isMultiLetter: loai === 'GROUP_ESSAY' && kieu !== 'chum',
    };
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

  function renderCardActions(item) {
    const id = esc(item.ma_cau_hoi);
    return `<div class="bank-card-actions"><button class="btn btn-outline btn-xs" type="button" data-bank-edit="${id}">Sửa</button><button class="btn btn-quiet btn-xs btn-danger-quiet" type="button" data-bank-del="${id}">Xóa</button></div>`;
  }

  function renderUsageBadge(item) {
    const n = Number(item?.so_de_dang_dung || 0);
    return n > 0 ? `<span class="badge badge-warn">Đang dùng trong ${esc(n)} đề</span>` : '';
  }

  function renderSingleCard(item) {
    const loai = String(item.loai_cau || 'ESSAY').toUpperCase();
    const meta = [
      item.ten_chuong,
      item.ma_muc_do ? `B${item.ma_muc_do} · ${item.ten_muc_do}` : item.ten_muc_do,
      item.clo, item.trong_so ? `Trọng số ${item.trong_so}` : '',
    ].filter(Boolean).join(' · ');
    return `<div class="item-card"><div class="row-between wrap"><div class="btn-group wrap"><span class="badge badge-neutral">${esc(item.ma_hien_thi)}</span><span class="badge ${loai === 'MCQ' ? 'badge-ok' : 'badge-warn'}">${esc(formatQuestionTypeLabel(loai))}</span>${renderUsageBadge(item)}</div><div class="btn-group wrap"><span class="muted small-text">${esc(meta)}</span>${renderCardActions(item)}</div></div><p class="item-text">${esc(item.noi_dung)}</p>${renderAnswerBlock(item)}</div>`;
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
    return `<div class="item-card bank-group-card"><div class="row-between wrap"><div class="btn-group wrap"><span class="badge badge-neutral">${esc(item.ma_hien_thi)}</span><span class="badge badge-ok">${esc(kind.badge)}</span>${renderUsageBadge(item)}</div><div class="btn-group wrap"><span class="muted small-text">${esc(headMeta)}</span>${renderCardActions(item)}</div></div><p class="item-text">${esc(item.noi_dung)}</p><div class="bank-children">${childrenHtml || '<p class="muted small-text">Nhóm chưa có ý con.</p>'}</div></div>`;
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
    closeEditModal(true);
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

  /* ---- Modal Sửa & Xóa mềm đơn vị câu hỏi ---- */

  function parseOptionalWeight(raw, prefix = '') {
    const str = String(raw ?? '').trim();
    if (!str) return null;
    const val = Number(str.replace(',', '.'));
    if (!Number.isFinite(val) || val <= 0) throw new Error(`${prefix}Trọng số điểm phải lớn hơn 0.`);
    return val;
  }

  function renderChapterSelectHtml(maMon, selectedChapterId) {
    const chaps = state.chapters.filter((c) => c.ma_mon_hoc === maMon);
    if (!chaps.length) return '<option value="">Chưa có chương</option>';
    return chaps.map((c) => {
      const sel = Number(c.ma_chuong) === Number(selectedChapterId) ? 'selected' : '';
      return `<option value="${esc(c.ma_chuong)}" ${sel}>${esc(c.ten_chuong)}</option>`;
    }).join('');
  }

  function renderBloomOptionsHtml(selectedBloom) {
    return getBloomsList().map((b) => {
      const sel = Number(b.ma_muc_do) === Number(selectedBloom) ? 'selected' : '';
      return `<option value="${esc(b.ma_muc_do)}" ${sel}>${esc(b.ma_muc_do)} - ${esc(b.ten_muc_do)}</option>`;
    }).join('');
  }

  function renderCloOptionsHtml(selectedClo) {
    const cur = String(selectedClo || '').trim().toUpperCase();
    return `<option value="">Không chọn</option>${CLOS.map((c) => `<option value="${esc(c)}" ${cur === c ? 'selected' : ''}>${esc(c)}</option>`).join('')}`;
  }

  function renderEditMcqOptsHtml(radioName, luaChon, dapAnDung, idPrefix) {
    const opts = luaChon && typeof luaChon === 'object' ? luaChon : {};
    const right = String(dapAnDung || 'A').trim().toUpperCase();
    return `<div class="grid-opt">${OPTS.map((k) => `<label class="opt-row"><input type="radio" name="${esc(radioName)}" value="${esc(k)}" ${right === k ? 'checked' : ''} /> <b>${esc(k)}.</b> <input id="${esc(idPrefix)}-${esc(k)}" class="ctrl ctrl-sm" type="text" data-opt="${esc(k)}" value="${esc(opts[k] || '')}" placeholder="Phương án ${esc(k)}" /></label>`).join('')}</div>`;
  }

  function closeEditModal(force = false) {
    if (editSaving && !force) return;
    closeSymbolPopover();
    editingItem = null;
    const modal = $('bank-edit-modal');
    if (modal) modal.classList.add('is-hidden');
    const form = $('bank-edit-form');
    if (form) form.innerHTML = '';
  }

  function openEditModal(item) {
    if (!item || editSaving) return;
    closeSymbolPopover();
    editingItem = item;

    const modal = $('bank-edit-modal');
    const titleEl = $('bank-edit-title');
    const warnEl = $('bank-edit-warn');
    const form = $('bank-edit-form');

    const typeLabel = item.la_nhom
      ? getGroupKindMeta(item).badge
      : formatQuestionTypeLabel(item.loai_cau);
    titleEl.textContent = `Sửa ${item.ma_hien_thi} (${typeLabel})`;

    const soDe = Number(item.so_de_dang_dung || 0);
    if (soDe > 0) {
      warnEl.textContent = `Lưu ý: Đơn vị câu hỏi này đang xuất hiện trong ${soDe} đề thi đã lưu. Lưu thay đổi sẽ cập nhật nội dung mới trong kho và tự động tính lại vector ngữ nghĩa.`;
      warnEl.classList.remove('is-hidden');
    } else {
      warnEl.textContent = '';
      warnEl.classList.add('is-hidden');
    }

    const chapterHtml = `<label class="field"><span>Chương / Chủ đề <b>*</b></span><select id="edit-chapter" class="ctrl">${renderChapterSelectHtml(item.ma_mon_hoc, item.ma_chuong)}</select></label>`;

    if (!item.la_nhom) {
      const isMcq = String(item.loai_cau || '').toUpperCase() === 'MCQ';
      const ansHtml = isMcq
        ? `<div class="stack-xs"><span class="label-title">Phương án trả lời (chọn chấm tròn đánh dấu đáp án đúng) <b>*</b></span>${renderEditMcqOptsHtml('edit-single-correct', item.lua_chon, item.dap_an_dung, 'edit-opt')}</div>`
        : `<div class="field"><div class="field-head"><label for="edit-single-ans" class="field-label">Hướng dẫn chấm (tùy chọn)</label><button class="sym-btn" type="button" data-sym-target="edit-single-ans" title="Chèn ký tự Toán – CNTT" aria-label="Chèn ký tự Toán – CNTT">&sum;</button></div><textarea id="edit-single-ans" class="ctrl" rows="3" placeholder="Nhập ý chính chấm điểm...">${esc(item.dap_an_dung || '')}</textarea></div>`;

      form.innerHTML = `
        <div class="field">
          <div class="field-head">
            <label for="edit-content" class="field-label">Nội dung câu hỏi <b>*</b></label>
            <button class="sym-btn" type="button" data-sym-target="edit-content" title="Chèn ký tự Toán – CNTT" aria-label="Chèn ký tự Toán – CNTT">&sum;</button>
          </div>
          <textarea id="edit-content" class="ctrl" rows="4" maxlength="${esc(MAX_LEN)}">${esc(item.noi_dung || '')}</textarea>
        </div>
        ${ansHtml}
        <div class="grid-4">
          ${chapterHtml}
          <label class="field"><span>Mức độ Bloom <b>*</b></span><select id="edit-bloom" class="ctrl">${renderBloomOptionsHtml(item.ma_muc_do || 1)}</select></label>
          <label class="field"><span>CLO</span><select id="edit-clo" class="ctrl">${renderCloOptionsHtml(item.clo)}</select></label>
          <label class="field"><span>Trọng số</span><input id="edit-weight" class="ctrl" type="number" step="0.25" min="0.01" value="${esc(item.trong_so ?? '')}" placeholder="Mặc định đều" /></label>
        </div>`;
    } else {
      const kind = getGroupKindMeta(item);
      const isMcqGroup = String(item.loai_cau || '').toUpperCase() === 'GROUP_MCQ';
      const children = Array.isArray(item.cac_y_con) ? item.cac_y_con : [];
      const childrenHtml = children.map((c, idx) => {
        const orderNum = Number(c.thu_tu_y) || idx + 1;
        const prefix = kind.isMultiLetter ? `Ý ${partLetter(orderNum - 1)})` : `Câu con ${orderNum}`;
        const cid = esc(c.ma_cau_hoi);
        const ndId = `edit-child-nd-${cid}`;
        const ansId = `edit-child-ans-${cid}`;
        const ansBlock = isMcqGroup
          ? renderEditMcqOptsHtml(`edit-child-correct-${cid}`, c.lua_chon, c.dap_an_dung, `edit-child-opt-${cid}`)
          : `<div class="field"><div class="field-head"><label for="${esc(ansId)}" class="field-label small-text">Hướng dẫn chấm</label><button class="sym-btn" type="button" data-sym-target="${esc(ansId)}" title="Chèn ký tự Toán – CNTT" aria-label="Chèn ký tự Toán – CNTT">&sum;</button></div><textarea id="${esc(ansId)}" class="ctrl ctrl-sm" rows="2" data-child-ans="1" placeholder="Nhập ý chính chấm điểm...">${esc(c.dap_an_dung || '')}</textarea></div>`;
        return `
          <div class="child-card" data-edit-child-id="${cid}">
            <div class="child-head"><b>${esc(prefix)}</b><span class="muted small-text">${esc(c.ma_hien_thi)}</span></div>
            <div class="field">
              <div class="field-head"><label for="${esc(ndId)}" class="field-label small-text">Nội dung ${esc(prefix)} <b>*</b></label><button class="sym-btn" type="button" data-sym-target="${esc(ndId)}" title="Chèn ký tự Toán – CNTT" aria-label="Chèn ký tự Toán – CNTT">&sum;</button></div>
              <textarea id="${esc(ndId)}" class="ctrl ctrl-sm" rows="2" maxlength="${esc(MAX_LEN)}" data-child-nd="1">${esc(c.noi_dung || '')}</textarea>
            </div>
            ${ansBlock}
            <div class="grid-3">
              <label class="field"><span class="small-text">Bloom <b>*</b></span><select class="ctrl ctrl-sm" data-child-bloom="1">${renderBloomOptionsHtml(c.ma_muc_do || 1)}</select></label>
              <label class="field"><span class="small-text">CLO</span><select class="ctrl ctrl-sm" data-child-clo="1">${renderCloOptionsHtml(c.clo)}</select></label>
              <label class="field"><span class="small-text">Trọng số</span><input class="ctrl ctrl-sm" type="number" step="0.25" min="0.01" data-child-weight="1" value="${esc(c.trong_so ?? '')}" placeholder="Mặc định đều" /></label>
            </div>
          </div>`;
      }).join('');

      form.innerHTML = `
        <div class="field">
          <div class="field-head">
            <label for="edit-content" class="field-label">Đề dẫn / Ngữ liệu chung (Cha) <b>*</b></label>
            <button class="sym-btn" type="button" data-sym-target="edit-content" title="Chèn ký tự Toán – CNTT" aria-label="Chèn ký tự Toán – CNTT">&sum;</button>
          </div>
          <textarea id="edit-content" class="ctrl" rows="4" maxlength="${esc(MAX_LEN)}">${esc(item.noi_dung || '')}</textarea>
        </div>
        ${chapterHtml}
        <div class="stack-sm">
          <span class="label-title">Các ý con hiện có (${esc(children.length)} ý · không đổi số lượng ý)</span>
          ${childrenHtml}
        </div>`;
    }

    modal.classList.remove('is-hidden');
    $('edit-content')?.focus();
  }

  function buildEditPayload(item) {
    const noi_dung = ($('edit-content')?.value || '').trim();
    if (!noi_dung) throw new Error(item.la_nhom ? 'Đề dẫn Cha không được để trống.' : 'Nội dung câu hỏi không được để trống.');
    const ma_chuong = Number($('edit-chapter')?.value || 0);
    if (!Number.isInteger(ma_chuong) || ma_chuong < 1) throw new Error('Vui lòng chọn chương hợp lệ.');

    if (!item.la_nhom) {
      const isMcq = String(item.loai_cau || '').toUpperCase() === 'MCQ';
      const bloom = Number($('edit-bloom')?.value || 0);
      const clo = $('edit-clo')?.value || '';
      const trong_so = parseOptionalWeight($('edit-weight')?.value);
      let lua_chon = {};
      let dap_an = '';
      if (isMcq) {
        for (const k of OPTS) {
          const v = ($(`edit-opt-${k}`)?.value || '').trim();
          if (!v) throw new Error(`Câu trắc nghiệm cần nhập đủ 4 phương án (đang thiếu ${k}).`);
          lua_chon[k] = v;
        }
        dap_an = document.querySelector('#bank-edit-form input[name="edit-single-correct"]:checked')?.value || 'A';
      } else {
        dap_an = ($('edit-single-ans')?.value || '').trim();
      }
      return { noi_dung, ma_chuong, bloom, clo, trong_so, lua_chon, dap_an };
    }

    const isMcqGroup = String(item.loai_cau || '').toUpperCase() === 'GROUP_MCQ';
    const cards = [...$('bank-edit-form').querySelectorAll('.child-card[data-edit-child-id]')];
    const cac_y_con = cards.map((card, idx) => {
      const ma_cau_hoi = Number(card.dataset.editChildId);
      const label = `Ý con #${idx + 1}`;
      const ndCon = (card.querySelector('[data-child-nd]')?.value || '').trim();
      if (!ndCon) throw new Error(`${label}: nội dung không được để trống.`);
      const bloom = Number(card.querySelector('[data-child-bloom]')?.value || 0);
      const clo = card.querySelector('[data-child-clo]')?.value || '';
      const trong_so = parseOptionalWeight(card.querySelector('[data-child-weight]')?.value, `${label}: `);
      let lua_chon = {};
      let dap_an = '';
      if (isMcqGroup) {
        for (const k of OPTS) {
          const v = (card.querySelector(`input[data-opt="${k}"]`)?.value || '').trim();
          if (!v) throw new Error(`${label}: thiếu phương án ${k}.`);
          lua_chon[k] = v;
        }
        dap_an = card.querySelector(`input[name="edit-child-correct-${ma_cau_hoi}"]:checked`)?.value || 'A';
      } else {
        dap_an = (card.querySelector('[data-child-ans]')?.value || '').trim();
      }
      return { ma_cau_hoi, noi_dung: ndCon, bloom, clo, trong_so, lua_chon, dap_an };
    });

    return { noi_dung, ma_chuong, cac_y_con };
  }

  async function handleSaveEdit(e) {
    e.preventDefault();
    if (!editingItem || editSaving) return;
    let payload;
    try {
      payload = buildEditPayload(editingItem);
    } catch (err) {
      return toast(err.message, 'err');
    }

    const targetId = editingItem.ma_cau_hoi;
    const targetPage = currentPage;
    const btn = $('btn-bank-edit-save');
    editSaving = true;
    setBusy(btn, true, 'Đang lưu...');
    try {
      const res = await api(`/api/cau-hoi/${encodeURIComponent(targetId)}`, {
        method: 'PUT',
        body: JSON.stringify(payload),
      });
      closeEditModal(true);
      const vecNote = res.da_tinh_lai_vector ? ' (đã cập nhật vector ngữ nghĩa)' : '';
      toast(`Đã lưu thay đổi câu hỏi${vecNote}.`, 'ok');
      await refreshCatalog();
      await loadBank(targetPage);
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      editSaving = false;
      setBusy(btn, false);
    }
  }

  async function handleDeleteQuestion(item, btn) {
    if (!item || btn?.disabled) return;
    const soCon = Array.isArray(item.cac_y_con) ? item.cac_y_con.length : 0;
    const soDe = Number(item.so_de_dang_dung || 0);
    const lines = [
      item.la_nhom
        ? `Ẩn toàn bộ nhóm câu hỏi ${item.ma_hien_thi} (gồm đề dẫn Cha và ${soCon} ý con) khỏi ngân hàng câu hỏi?`
        : `Ẩn câu hỏi ${item.ma_hien_thi} khỏi ngân hàng câu hỏi?`,
    ];
    if (soDe > 0) {
      lines.push(`Lưu ý: Câu hỏi này đang thuộc ${soDe} đề thi đã lưu — các đề thi cũ vẫn được giữ nguyên vẹn.`);
    }
    if (!confirm(lines.join('\n\n'))) return;

    const targetPage = (lastPayload?.danh_sach?.length || 0) <= 1 && currentPage > 1
      ? currentPage - 1
      : currentPage;

    setBusy(btn, true, 'Đang xóa...');
    try {
      await api(`/api/cau-hoi/${encodeURIComponent(item.ma_cau_hoi)}`, { method: 'DELETE' });
      toast(
        item.la_nhom
          ? `Đã ẩn nhóm câu hỏi ${item.ma_hien_thi} (${soCon} ý con).`
          : `Đã ẩn câu hỏi ${item.ma_hien_thi}.`,
        'ok'
      );
      await refreshCatalog();
      await loadBank(targetPage);
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setBusy(btn, false);
    }
  }

  function initArchiveQuestions() {
    if (!$('m1-bank')) return;
    syncFilterOptions(true);

    document.querySelectorAll('[data-archivetab]').forEach((b) =>
      b.addEventListener('click', () => switchArchiveTab(b.dataset.archivetab))
    );

    document.addEventListener('sqb:view', (e) => {
      if (e.detail?.view !== 'archive') closeEditModal(true);
      if (e.detail?.view === 'archive' && activeArchiveTab === 'questions') {
        loadBank(1);
      }
    });

    onCatalogChange(() => {
      const changed = state.selectedCourse !== lastCourse;
      lastCourse = state.selectedCourse;
      syncFilterOptions(changed);
      if (changed) {
        closeEditModal(true);
        currentPage = 1;
        if (isQuestionsVisible()) loadBank(1);
      }
    });

    $('bank-list').addEventListener('click', (e) => {
      const editBtn = e.target.closest('[data-bank-edit]');
      if (editBtn) {
        const item = findUnitById(editBtn.dataset.bankEdit);
        if (item) openEditModal(item);
        return;
      }
      const delBtn = e.target.closest('[data-bank-del]');
      if (delBtn) {
        const item = findUnitById(delBtn.dataset.bankDel);
        if (item) handleDeleteQuestion(item, delBtn);
      }
    });

    const editModal = $('bank-edit-modal');
    const editForm = $('bank-edit-form');
    if (editModal && editForm) {
      editForm.addEventListener('submit', handleSaveEdit);
      editForm.addEventListener('click', (e) => {
        const symBtn = e.target.closest('.sym-btn[data-sym-target]');
        if (!symBtn) return;
        const target = $(symBtn.dataset.symTarget);
        if (target) toggleSymbolPopover(symBtn, target);
      });
      $('btn-bank-edit-close')?.addEventListener('click', () => closeEditModal());
      $('btn-bank-edit-cancel')?.addEventListener('click', () => closeEditModal());
      editModal.addEventListener('mousedown', (e) => {
        backdropMouseDown = e.target === editModal;
      });
      editModal.addEventListener('click', (e) => {
        if (backdropMouseDown && e.target === editModal) closeEditModal();
        backdropMouseDown = false;
      });
      document.addEventListener('keydown', (e) => {
        if (e.key !== 'Escape' || !editingItem) return;
        const symOpen = document.querySelector('.sym-popover:not(.is-hidden)');
        if (!symOpen) closeEditModal();
      });
    }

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
