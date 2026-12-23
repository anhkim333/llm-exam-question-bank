(() => {
  'use strict';

  const {
    $, esc, state, api, downloadFile, toast, setBusy,
    onCatalogChange, switchView, examUi, applyExamMatrix,
  } = window.SQB;

  let currentSaved = null;
  let savedList = [];
  let showAnswers = false;
  let previewBusy = false;
  let savedVariantCount = 3;
  let lastCourse = '';
  let listReqId = 0;
  let detailReqId = 0;

  function renderEmptySavedPreview() {
    $('saved-exam-meta').textContent = 'Chưa chọn đề';
    $('saved-exam-preview').innerHTML = `
      <div class="empty-box">
        <p>Chọn nút <b>Mở xem</b> ở một đề thi bên trái để xem chi tiết nội dung, bật/tắt đáp án hoặc xuất file Word / bộ mã đề ZIP.</p>
        <p class="muted">Hoặc bấm <b>Dùng lại ma trận</b> để nạp nhanh số câu, thời gian, mức Bloom và loại câu sang Module 3.</p>
      </div>`;
  }

  function renderSavedList() {
    const box = $('saved-exam-list');
    if (!state.selectedCourse) {
      $('saved-exam-count').textContent = '0';
      box.innerHTML = '<div class="empty-box">Hãy chọn một học phần để xem danh sách đề đã lưu.</div>';
      return;
    }
    $('saved-exam-count').textContent = String(savedList.length);
    box.innerHTML = savedList.length
      ? savedList.map((d) => {
          const isSelected = currentSaved?.ma_de_thi === d.ma_de_thi;
          return `
            <div class="item-card row-between wrap ${isSelected ? 'is-selected' : ''}">
              <div>
                <b>${esc(d.tieu_de)}</b>
                <div class="muted small-text">${esc(d.ma_de_thi)} · ${esc(d.tong_so_cau)} câu · ${esc(d.thoi_gian_lam_bai)} phút</div>
              </div>
              <div class="btn-group wrap">
                <button class="btn btn-outline btn-sm" type="button" data-open-exam="${esc(d.ma_de_thi)}">Mở xem</button>
                <button class="btn btn-outline btn-sm" type="button" data-reuse-exam="${esc(d.ma_de_thi)}">Dùng lại ma trận</button>
                <button class="btn btn-quiet btn-sm" type="button" data-del-exam="${esc(d.ma_de_thi)}">Xóa</button>
              </div>
            </div>`;
        }).join('')
      : '<div class="empty-box">Chưa có đề thi nào được lưu cho học phần này.</div>';
  }

  function renderSavedPreview() {
    const box = $('saved-exam-preview');
    if (!currentSaved) return renderEmptySavedPreview();

    const questions = Array.isArray(currentSaved.cac_cau) ? currentSaved.cac_cau : [];
    const displayModel = examUi.buildExamDisplayModel(questions);
    const leafCount = Number(currentSaved.tong_so_cau ?? displayModel.totalLeafItems) || displayModel.totalLeafItems;
    const countLabel = examUi.formatQuestionCount(displayModel.totalDisplayedQuestions, leafCount);

    $('saved-exam-meta').textContent = `Mã lưu: ${currentSaved.ma_de_thi}`;

    const isEmpty = !questions.length;
    const expDis = isEmpty || previewBusy ? 'disabled' : '';
    const sheetHtml = isEmpty
      ? '<div class="empty-box">Đề thi này chưa có câu hỏi nào để xem trước hoặc xuất file.</div>'
      : `<div class="exam-sheet">${examUi.renderExamSectionsHtml(displayModel, showAnswers)}</div>`;

    box.innerHTML = `
      <div class="stats-strip">
        <div><b>${esc(currentSaved.tieu_de)}</b> (${esc(currentSaved.ma_mon_hoc)}) · ${esc(countLabel)} · ${esc(currentSaved.thoi_gian_lam_bai)} phút</div>
      </div>
      <div class="row-between wrap">
        <span class="badge badge-ok">Đề đã lưu</span>
        <label class="check-row"><input id="saved-chk-show-ans" type="checkbox" ${showAnswers ? 'checked' : ''} /> <span>Hiện đáp án</span></label>
      </div>
      ${sheetHtml}
      <div class="actions wrap">
        <label class="saved-var-ctrl" for="saved-variants">
          <span class="small-text muted">Số mã đề</span>
          <input id="saved-variants" class="ctrl ctrl-sm ctrl-narrow" type="number" min="1" max="20" value="${esc(savedVariantCount)}" ${expDis} />
        </label>
        <div class="actions-right wrap">
          <button class="btn btn-outline" type="button" data-saved-exp="de" ${expDis}>Tải Đề (.docx)</button>
          <button class="btn btn-outline" type="button" data-saved-exp="dap_an" ${expDis}>Tải Đáp án (.docx)</button>
          <button class="btn btn-outline" type="button" data-saved-exp="zip" ${expDis}>Tải bộ mã đề (.zip)</button>
        </div>
      </div>`;
  }

  async function loadSavedExams(btn = null) {
    if (btn?.disabled) return;
    const targetCourse = state.selectedCourse;
    const reqId = ++listReqId;
    if (!targetCourse) {
      savedList = [];
      currentSaved = null;
      renderSavedList();
      renderEmptySavedPreview();
      return;
    }
    const q = `?ma_mon_hoc=${encodeURIComponent(targetCourse)}`;
    if (btn) setBusy(btn, true, 'Đang tải...');
    try {
      const res = await api(`/api/de-thi${q}`);
      if (reqId !== listReqId || state.selectedCourse !== targetCourse) return;
      savedList = Array.isArray(res.danh_sach) ? res.danh_sach : [];
      if (currentSaved && !savedList.some((d) => d.ma_de_thi === currentSaved.ma_de_thi)) {
        currentSaved = null;
        renderEmptySavedPreview();
      }
      renderSavedList();
    } catch (err) {
      if (reqId !== listReqId || state.selectedCourse !== targetCourse) return;
      savedList = [];
      $('saved-exam-count').textContent = '0';
      $('saved-exam-list').innerHTML = `<div class="alert alert-err">${esc(err.message)}</div>`;
    } finally {
      if (btn) setBusy(btn, false);
    }
  }

  async function handleOpenExam(examId, btn) {
    if (btn.disabled || previewBusy) return;
    const targetCourse = state.selectedCourse;
    const reqId = ++detailReqId;
    previewBusy = true;
    setBusy(btn, true, 'Đang mở...');
    try {
      const detail = await api(`/api/de-thi/${encodeURIComponent(examId)}`);
      if (reqId !== detailReqId || state.selectedCourse !== targetCourse) return;
      currentSaved = detail;
      previewBusy = false;
      renderSavedList();
      renderSavedPreview();
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      previewBusy = false;
      setBusy(btn, false);
    }
  }

  async function handleReuseMatrix(examId, btn) {
    if (btn.disabled) return;
    const targetCourse = state.selectedCourse;
    setBusy(btn, true, 'Đang nạp...');
    try {
      const detail = await api(`/api/de-thi/${encodeURIComponent(examId)}`);
      if (state.selectedCourse !== targetCourse || detail.ma_mon_hoc !== targetCourse) return;
      const applied = applyExamMatrix(detail);
      if (!applied) {
        return toast(`Đề ${examId} không có câu hỏi nào để suy ngược ma trận.`, 'warn');
      }
      switchView('m3');
      window.scrollTo({ top: 0, behavior: 'smooth' });
      const bloomNote = applied.bloomBalanced ? '' : ' (mức Bloom đặt về tự do)';
      toast(
        `Đã nạp ma trận từ đề ${detail.ma_de_thi} (${applied.tongSoCau} câu)${bloomNote}. Kiểm tra lại rồi bấm "Sinh đề xem trước".`,
        'ok'
      );
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setBusy(btn, false);
    }
  }

  async function handleDeleteExam(examId, btn) {
    if (btn.disabled) return;
    if (!confirm(`Xóa đề thi ${examId}?`)) return;
    setBusy(btn, true, 'Đang xóa...');
    try {
      await api(`/api/de-thi/${encodeURIComponent(examId)}`, { method: 'DELETE' });
      if (currentSaved?.ma_de_thi === examId) {
        currentSaved = null;
        renderEmptySavedPreview();
      }
      toast('Đã xóa đề thi.', 'ok');
      await loadSavedExams();
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setBusy(btn, false);
    }
  }

  async function handleExportSaved(loai, btn) {
    if (previewBusy || !currentSaved) return;
    if (!(currentSaved.cac_cau || []).length) {
      return toast('Đề thi chưa có câu hỏi nào để xuất file.', 'err');
    }
    const varInput = $('saved-variants');
    const soMa = examUi.normalizeVariantCount(varInput ? varInput.value : savedVariantCount, 3);
    savedVariantCount = soMa;
    if (varInput) {
      varInput.value = String(soMa);
      varInput.disabled = true;
    }

    previewBusy = true;
    setBusy(btn, true, 'Đang xuất...');
    try {
      const q = new URLSearchParams({ loai, so_ma_de: String(soMa) });
      await downloadFile(
        `/api/de-thi/${encodeURIComponent(currentSaved.ma_de_thi)}/xuat?${q}`,
        {},
        `${currentSaved.ma_de_thi}.${loai === 'zip' ? 'zip' : 'docx'}`
      );
      toast('Đã tải xuống file thành công.', 'ok');
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      previewBusy = false;
      setBusy(btn, false);
      const varAfter = $('saved-variants');
      if (varAfter && currentSaved && (currentSaved.cac_cau || []).length) {
        varAfter.disabled = false;
      }
    }
  }

  function initArchiveExams() {
    if (!$('archive-exams')) return;
    renderEmptySavedPreview();

    onCatalogChange(() => {
      const changed = state.selectedCourse !== lastCourse;
      lastCourse = state.selectedCourse;
      if (changed) {
        currentSaved = null;
        renderEmptySavedPreview();
        loadSavedExams();
      }
    });

    document.addEventListener('sqb:exam-saved', () => loadSavedExams());
    document.addEventListener('sqb:archivetab', (e) => {
      if (e.detail?.tab === 'exams') loadSavedExams();
    });

    $('btn-reload-exams').addEventListener('click', () => loadSavedExams($('btn-reload-exams')));

    $('saved-exam-list').addEventListener('click', (e) => {
      const openBtn = e.target.closest('[data-open-exam]');
      if (openBtn) return handleOpenExam(openBtn.dataset.openExam, openBtn);
      const reuseBtn = e.target.closest('[data-reuse-exam]');
      if (reuseBtn) return handleReuseMatrix(reuseBtn.dataset.reuseExam, reuseBtn);
      const delBtn = e.target.closest('[data-del-exam]');
      if (delBtn) return handleDeleteExam(delBtn.dataset.delExam, delBtn);
    });

    $('saved-exam-preview').addEventListener('click', (e) => {
      if (previewBusy) return;
      const expBtn = e.target.closest('[data-saved-exp]');
      if (expBtn && !expBtn.disabled) return handleExportSaved(expBtn.dataset.savedExp, expBtn);
    });

    $('saved-exam-preview').addEventListener('input', (e) => {
      if (e.target.id === 'saved-variants') {
        const raw = e.target.value.trim();
        if (!raw) return;
        const n = Number(raw);
        if (Number.isInteger(n) && n >= 1 && n <= 20) savedVariantCount = n;
      }
    });

    $('saved-exam-preview').addEventListener('change', (e) => {
      if (e.target.id === 'saved-chk-show-ans') {
        if (previewBusy) {
          e.target.checked = showAnswers;
          return;
        }
        showAnswers = e.target.checked;
        renderSavedPreview();
        return;
      }
      if (e.target.id === 'saved-variants') {
        if (previewBusy) {
          e.target.value = String(savedVariantCount);
          return;
        }
        savedVariantCount = examUi.normalizeVariantCount(e.target.value, 3);
        e.target.value = String(savedVariantCount);
      }
    });
  }

  document.addEventListener('DOMContentLoaded', initArchiveExams);
})();
