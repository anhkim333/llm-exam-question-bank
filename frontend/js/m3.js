(() => {
  'use strict';

  const { $, esc, state, api, downloadFile, toast, setBusy, onCatalogChange, currentCourseObj } = window.SQB;
  const CLOS = ['CLO1', 'CLO2', 'CLO3', 'CLO4'];

  let currentDraft = null;   // KetQuaSinhDe từ /sinh-thu
  let currentSaved = null;   // Chi tiết đề đã lưu từ GET /de-thi/{ma}
  let activeVariant = 'goc'; // 'goc' hoặc mã đề '101', '102'...
  let showAnswers = false;
  let draftSaved = false;
  let previewBusy = false;
  let savedVariantCount = 3;
  let lastCourse = '';
  let savedReqId = 0;

  function normalizeVariantCount(raw, fallback = 3) {
    const n = Number.parseInt(String(raw ?? '').trim(), 10);
    if (!Number.isFinite(n)) return fallback;
    return Math.min(20, Math.max(1, n));
  }

  function renderEmptyPreview() {
    $('e-meta').textContent = 'Chưa sinh đề';
    $('e-preview').innerHTML = `
      <div class="empty-box">
        <p>Thiết lập số câu, mức Bloom và ràng buộc bên trái, sau đó bấm <b>Sinh đề xem trước</b>.</p>
        <p class="muted">Hệ thống tự ưu tiên câu ít sử dụng, tránh hai câu trùng ý trong cùng đề và xuất file Word chuẩn biểu mẫu UNETI.</p>
      </div>`;
  }

  function resetExamPreview() {
    currentDraft = null;
    currentSaved = null;
    activeVariant = 'goc';
    draftSaved = false;
    renderEmptyPreview();
  }

  function updateBloomSum() {
    const total = Number($('e-total').value) || 0;
    const sum = [1, 2, 3, 4].reduce((acc, i) => acc + (Number($(`e-b${i}`).value) || 0), 0);
    const el = $('e-bloom-sum');
    if (sum === 0) {
      el.textContent = 'Tự do theo kho';
      el.className = 'badge badge-neutral';
    } else if (sum === total) {
      el.textContent = `${sum} / ${total} ✓`;
      el.className = 'badge badge-ok';
    } else {
      el.textContent = `${sum} / ${total} (chưa khớp)`;
      el.className = 'badge badge-err';
    }
  }

  function renderChapterConstraints(preserveInputs = false) {
    const box = $('e-chapter-limits');
    const prevVals = new Map();
    if (preserveInputs) {
      box.querySelectorAll('.limit-row').forEach((row) => {
        prevVals.set(row.dataset.chap, {
          min: row.querySelector('.lim-min')?.value || '',
          max: row.querySelector('.lim-max')?.value || '',
        });
      });
    }
    const chaps = state.chapters.filter((c) => c.ma_mon_hoc === state.selectedCourse);
    if (!chaps.length) {
      box.innerHTML = '<p class="muted">Học phần này chưa có chương nào trong kho.</p>';
      return;
    }
    box.innerHTML = chaps.map((c) => {
      const prev = prevVals.get(String(c.ma_chuong)) || { min: '', max: '' };
      return `
      <div class="limit-row" data-chap="${esc(c.ma_chuong)}">
        <span class="limit-label">${esc(c.ten_chuong)}</span>
        <input class="ctrl ctrl-sm lim-min" type="number" min="0" placeholder="Min" value="${esc(prev.min)}" />
        <input class="ctrl ctrl-sm lim-max" type="number" min="0" placeholder="Max" value="${esc(prev.max)}" />
      </div>`;
    }).join('');
  }

  function renderCloConstraints() {
    $('e-clo-limits').innerHTML = CLOS.map((clo) => `
      <div class="limit-row" data-clo="${clo}">
        <span class="limit-label"><b>${clo}</b></span>
        <input class="ctrl ctrl-sm lim-min" type="number" min="0" placeholder="Min" />
        <input class="ctrl ctrl-sm lim-max" type="number" min="0" placeholder="Max" />
      </div>`).join('');
  }

  function collectRangeMap(selector, attr) {
    const out = {};
    const total = Number($('e-total').value) || 200;
    document.querySelectorAll(selector).forEach((row) => {
      const minV = row.querySelector('.lim-min').value.trim();
      const maxV = row.querySelector('.lim-max').value.trim();
      if (minV === '' && maxV === '') return;
      const lo = minV === '' ? 0 : Number(minV);
      const hi = maxV === '' ? total : Number(maxV);
      out[row.dataset[attr]] = [lo, hi];
    });
    return out;
  }

  function normalizeQuestion(q) {
    const da = q.dap_an && typeof q.dap_an === 'object' ? q.dap_an : {};
    return {
      thu_tu: q.thu_tu,
      ma_cau_hoi: q.ma_cau_hoi,
      diem: q.diem,
      ten_chuong: q.ten_chuong || '',
      ten_muc_do: q.ten_muc_do || '',
      clo: q.clo || da.clo || '',
      loai_cau: (q.loai_cau || da.loai_cau || 'ESSAY').toUpperCase(),
      noi_dung: q.noi_dung || '',
      lua_chon: q.lua_chon || da.lua_chon || {},
      dap_an_dung: q.dap_an_dung || da.dap_an_dung || '',
    };
  }

  function renderExamSheet() {
    const box = $('e-preview');
    if (currentDraft && !currentDraft.kha_thi) {
      $('e-meta').textContent = 'Không khả thi';
      const errs = (currentDraft.loi_kha_thi || []).map((l) => `<li>${esc(l)}</li>`).join('');
      box.innerHTML = `<div class="alert alert-err"><b>Không thể sinh đề với ma trận hiện tại:</b><ul>${errs}</ul></div>`;
      return;
    }

    const isSaved = Boolean(currentSaved);
    const src = isSaved ? currentSaved : currentDraft;
    if (!src) return renderEmptyPreview();

    const variants = isSaved ? [] : (currentDraft.cac_ma_de || []);
    let questions = isSaved ? (currentSaved.cac_cau || []) : (currentDraft.de_goc || []);
    if (!isSaved && activeVariant !== 'goc') {
      const found = variants.find((v) => v.ma_de === activeVariant);
      if (found) questions = found.cac_cau || [];
    }

    $('e-meta').textContent = isSaved
      ? `Mã lưu: ${src.ma_de_thi}`
      : `Xem trước · ${src.tong_so_cau} câu (thang 10 điểm)`;

    let statsHtml = '';
    if (!isSaved) {
      const maxSim = src.diem_tuong_dong_cao_nhat_trong_de == null
        ? '—'
        : Number(src.diem_tuong_dong_cao_nhat_trong_de).toFixed(4);
      const tk = src.thong_ke || {};
      const bloomTxt = Object.entries(tk.bloom || {}).map(([k, v]) => `B${k}:${v}`).join(' · ');
      const chCount = Object.keys(tk.chuong || {}).length;
      const cloCount = Object.keys(tk.clo || {}).filter((k) => k !== 'CHUA_GAN_CLO').length;
      statsHtml = `
        <div class="stats-strip">
          <div>Ứng viên hợp lệ: <b>${esc(src.so_ung_vien_hop_le)}</b> · Cặp xung đột đã né: <b>${esc(src.so_cap_xung_dot)}</b> · Max cosine trong đề: <b>${esc(maxSim)}</b> (&le; ${esc(src.nguong_tuong_dong_toi_da)})</div>
          <div class="muted">Phủ chuẩn: ${esc(bloomTxt || '—')} · ${chCount} chương · ${cloCount} CLO</div>
        </div>`;
    } else {
      statsHtml = `
        <div class="stats-strip">
          <div><b>${esc(src.tieu_de)}</b> (${esc(src.ma_mon_hoc)}) · ${esc(src.tong_so_cau)} câu · ${esc(src.thoi_gian_lam_bai)} phút</div>
        </div>`;
    }

    const varBtns = !isSaved
      ? [
          `<button class="chip ${activeVariant === 'goc' ? 'is-active' : ''}" type="button" data-var="goc">Đề gốc</button>`,
          ...variants.map((v) => `<button class="chip ${activeVariant === v.ma_de ? 'is-active' : ''}" type="button" data-var="${esc(v.ma_de)}">Mã ${esc(v.ma_de)}</button>`),
        ].join('')
      : `<span class="badge badge-ok">Đề đã lưu</span>`;

    const qListHtml = questions.map((raw, i) => {
      const q = normalizeQuestion(raw);
      const meta = [q.ten_chuong, q.ten_muc_do, q.clo].filter(Boolean).join(' · ');
      let optHtml = '';
      if (q.loai_cau === 'MCQ') {
        optHtml = `<div class="q-opts">${['A', 'B', 'C', 'D'].map((k) => {
          const isRight = showAnswers && q.dap_an_dung.toUpperCase() === k;
          return `<div class="${isRight ? 'opt-right' : ''}"><b>${k}.</b> ${esc(q.lua_chon[k] || '')}${isRight ? ' ✓' : ''}</div>`;
        }).join('')}</div>`;
      } else if (showAnswers) {
        optHtml = `<div class="essay-key"><b>Hướng dẫn chấm:</b> ${esc(q.dap_an_dung || '(Chưa có)')}</div>`;
      }
      return `
        <div class="exam-q">
          <div class="row-between wrap">
            <b>Câu ${esc(q.thu_tu || i + 1)} (${Number(q.diem || 0)} điểm)</b>
            <span class="muted small-text">${esc(meta)}</span>
          </div>
          <p class="item-text">${esc(q.noi_dung)}</p>
          ${optHtml}
        </div>`;
    }).join('');

    const isEmptyQuestions = !questions.length;
    const sheetHtml = isEmptyQuestions
      ? '<div class="empty-box">Đề thi này chưa có câu hỏi nào để xem trước hoặc xuất file.</div>'
      : `<div class="exam-sheet">${qListHtml}</div>`;

    const saveBtn = !isSaved
      ? `<button id="btn-save-exam" class="btn btn-primary" type="button" ${draftSaved || isEmptyQuestions ? 'disabled' : ''}>${draftSaved ? 'Đã lưu' : 'Lưu đề vào kho'}</button>`
      : '';

    const expDis = isEmptyQuestions || previewBusy ? 'disabled' : '';
    const savedVarCtrl = isSaved
      ? `<label class="saved-var-ctrl" for="saved-variants">
          <span class="small-text muted">Số mã đề</span>
          <input id="saved-variants" class="ctrl ctrl-sm ctrl-narrow" type="number" min="1" max="20" value="${esc(savedVariantCount)}" ${expDis} />
        </label>`
      : '';
    box.innerHTML = `
      ${statsHtml}
      <div class="row-between wrap">
        <div class="btn-group" id="var-switcher">${varBtns}</div>
        <label class="check-row"><input id="chk-show-ans" type="checkbox" ${showAnswers ? 'checked' : ''} /> <span>Hiện đáp án</span></label>
      </div>
      ${sheetHtml}
      <div class="actions wrap">
        ${saveBtn}
        <div class="actions-right wrap">
          <button class="btn btn-outline" type="button" data-exp="de" ${expDis}>Tải Đề (.docx)</button>
          <button class="btn btn-outline" type="button" data-exp="dap_an" ${expDis}>Tải Đáp án (.docx)</button>
          ${savedVarCtrl}
          <button class="btn btn-outline" type="button" data-exp="zip" ${expDis}>Tải bộ mã đề (.zip)</button>
        </div>
      </div>`;
  }

  async function handleGenerate(e) {
    e.preventDefault();
    if (previewBusy) return;
    if (!state.selectedCourse) return toast('Hãy chọn một học phần trước.', 'err');

    const targetCourse = state.selectedCourse;
    const phan_bo_bloom = {};
    [1, 2, 3, 4].forEach((b) => {
      const v = Number($(`e-b${b}`).value) || 0;
      if (v > 0) phan_bo_bloom[b] = v;
    });

    const payload = {
      ma_mon_hoc: targetCourse,
      tieu_de: $('e-title').value.trim(),
      tong_so_cau: Number($('e-total').value),
      thoi_gian_lam_bai: Number($('e-minutes').value),
      phan_bo_bloom,
      rang_buoc_chuong: collectRangeMap('#e-chapter-limits .limit-row', 'chap'),
      rang_buoc_clo: collectRangeMap('#e-clo-limits .limit-row', 'clo'),
      loai_cau: $('e-type').value || null,
      loai_tru_n_de_gan_nhat: Number($('e-exclude').value) || 0,
      nguong_tuong_dong_toi_da: Number($('e-threshold').value) || 0.7,
      so_ma_de: Number($('e-variants').value) || 1,
      tong_diem: 10,
      seed: null,
    };

    const btn = $('btn-gen-exam');
    previewBusy = true;
    setBusy(btn, true, 'Đang sinh đề...');
    try {
      const draft = await api('/api/de-thi/sinh-thu', { method: 'POST', body: JSON.stringify(payload) });
      if (state.selectedCourse !== targetCourse) return;
      currentDraft = draft;
      currentSaved = null;
      activeVariant = 'goc';
      draftSaved = false;
      previewBusy = false;
      renderExamSheet();
      if (currentDraft.kha_thi) toast('Đã sinh đề xem trước thành công.', 'ok');
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      previewBusy = false;
      setBusy(btn, false);
    }
  }

  async function handleSaveExam(btn) {
    if (!currentDraft?.kha_thi || draftSaved || previewBusy) return;
    const draftRef = currentDraft;
    const targetCourse = state.selectedCourse;
    const draftVariantLen = Array.isArray(draftRef.cac_ma_de) ? draftRef.cac_ma_de.length : 0;
    let switchedToSaved = false;

    previewBusy = true;
    setBusy(btn, true, 'Đang lưu...');
    try {
      const res = await api('/api/de-thi', {
        method: 'POST',
        body: JSON.stringify({
          ma_mon_hoc: draftRef.ma_mon_hoc,
          tieu_de: draftRef.tieu_de,
          thoi_gian_lam_bai: draftRef.thoi_gian_lam_bai,
          chi_tiet: draftRef.de_goc.map((c) => ({
            ma_cau_hoi: c.ma_cau_hoi,
            thu_tu: c.thu_tu,
            diem: c.diem,
          })),
        }),
      });
      if (currentDraft === draftRef) {
        draftSaved = true;
      }

      if (state.selectedCourse === targetCourse && currentDraft === draftRef) {
        try {
          const detail = await api(`/api/de-thi/${encodeURIComponent(res.ma_de_thi)}`);
          if (state.selectedCourse === targetCourse && currentDraft === draftRef) {
            currentSaved = detail;
            currentDraft = null;
            activeVariant = 'goc';
            draftSaved = false;
            if (draftVariantLen >= 1) {
              savedVariantCount = normalizeVariantCount(draftVariantLen, savedVariantCount);
            }
            switchedToSaved = true;
            previewBusy = false;
            renderExamSheet();
          }
          toast(`Đã lưu đề thi ${res.ma_de_thi}.`, 'ok');
        } catch (detailErr) {
          toast(`Đã lưu đề thi ${res.ma_de_thi}, nhưng chưa mở được bản đã lưu: ${detailErr.message}`, 'warn');
        }
      } else {
        toast(`Đã lưu đề thi ${res.ma_de_thi}.`, 'ok');
      }

      await loadSavedExams();
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      previewBusy = false;
      if (switchedToSaved) {
        // Đã chuyển khung xem trước sang đề đã lưu; không khôi phục nút Lưu cũ
      } else if (currentDraft === draftRef && draftSaved) {
        btn.disabled = true;
        btn.textContent = 'Đã lưu';
      } else {
        setBusy(btn, false);
      }
    }
  }

  async function handleExport(loai, btn) {
    if (previewBusy) return;
    if (currentSaved && !(currentSaved.cac_cau || []).length) {
      return toast('Đề thi chưa có câu hỏi nào để xuất file.', 'err');
    }
    if (!currentSaved && !currentDraft?.kha_thi) return;

    const varInput = currentSaved ? $('saved-variants') : null;
    previewBusy = true;
    setBusy(btn, true, 'Đang xuất...');
    if (varInput) varInput.disabled = true;
    try {
      if (currentSaved) {
        const soMa = normalizeVariantCount(varInput ? varInput.value : savedVariantCount, 3);
        savedVariantCount = soMa;
        if (varInput) varInput.value = String(soMa);
        const q = new URLSearchParams({ loai, so_ma_de: String(soMa) });
        await downloadFile(
          `/api/de-thi/${encodeURIComponent(currentSaved.ma_de_thi)}/xuat?${q}`,
          {},
          `${currentSaved.ma_de_thi}.${loai === 'zip' ? 'zip' : 'docx'}`
        );
      } else if (currentDraft?.kha_thi) {
        const course = currentCourseObj();
        const isVar = activeVariant !== 'goc';
        const found = isVar ? currentDraft.cac_ma_de.find((v) => v.ma_de === activeVariant) : null;
        await downloadFile(
          '/api/de-thi/xuat-truoc',
          {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              loai,
              tieu_de: currentDraft.tieu_de,
              ma_mon_hoc: currentDraft.ma_mon_hoc,
              ten_mon_hoc: course?.ten_mon_hoc || '',
              thoi_gian_lam_bai: currentDraft.thoi_gian_lam_bai,
              ma_de: found ? found.ma_de : '',
              cac_cau: found ? found.cac_cau : currentDraft.de_goc,
              cac_ma_de: currentDraft.cac_ma_de,
            }),
          },
          `${currentDraft.ma_mon_hoc}.${loai === 'zip' ? 'zip' : 'docx'}`
        );
      }
      toast('Đã tải xuống file thành công.', 'ok');
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      previewBusy = false;
      setBusy(btn, false);
      const varInputAfter = $('saved-variants');
      if (varInputAfter && currentSaved && (currentSaved.cac_cau || []).length) {
        varInputAfter.disabled = false;
      }
    }
  }

  async function loadSavedExams(btn = null) {
    if (btn?.disabled) return;
    const targetCourse = state.selectedCourse;
    const reqId = ++savedReqId;
    if (!targetCourse) {
      $('saved-exam-count').textContent = '0';
      $('saved-exam-list').innerHTML = '<div class="empty-box">Hãy chọn một học phần để xem danh sách đề đã lưu.</div>';
      return;
    }
    const q = `?ma_mon_hoc=${encodeURIComponent(targetCourse)}`;
    if (btn) setBusy(btn, true, 'Đang tải...');
    try {
      const res = await api(`/api/de-thi${q}`);
      if (reqId !== savedReqId || state.selectedCourse !== targetCourse) return;
      const list = res.danh_sach || [];
      $('saved-exam-count').textContent = String(list.length);
      $('saved-exam-list').innerHTML = list.length
        ? list.map((d) => `
            <div class="item-card row-between wrap">
              <div>
                <b>${esc(d.tieu_de)}</b>
                <div class="muted small-text">${esc(d.ma_de_thi)} · ${esc(d.tong_so_cau)} câu · ${esc(d.thoi_gian_lam_bai)} phút</div>
              </div>
              <div class="btn-group">
                <button class="btn btn-outline btn-sm" type="button" data-open-exam="${esc(d.ma_de_thi)}">Mở xem</button>
                <button class="btn btn-quiet btn-sm" type="button" data-del-exam="${esc(d.ma_de_thi)}">Xóa</button>
              </div>
            </div>`).join('')
        : '<div class="empty-box">Chưa có đề thi nào được lưu cho học phần này.</div>';
    } catch (err) {
      if (reqId !== savedReqId || state.selectedCourse !== targetCourse) return;
      $('saved-exam-count').textContent = '0';
      $('saved-exam-list').innerHTML = `<div class="empty-box">${esc(err.message)}</div>`;
    } finally {
      if (btn) setBusy(btn, false);
    }
  }

  function initM3() {
    renderCloConstraints();
    renderEmptyPreview();
    updateBloomSum();

    onCatalogChange(() => {
      const changed = state.selectedCourse !== lastCourse;
      lastCourse = state.selectedCourse;
      if (changed) {
        resetExamPreview();
        renderChapterConstraints(false);
        loadSavedExams();
      } else {
        renderChapterConstraints(true);
      }
    });

    document.querySelectorAll('[data-m3tab]').forEach((b) =>
      b.addEventListener('click', () => {
        const t = b.dataset.m3tab;
        document.querySelectorAll('[data-m3tab]').forEach((x) => x.classList.toggle('is-active', x.dataset.m3tab === t));
        $('m3-form').classList.toggle('is-hidden', t !== 'config');
        $('m3-saved').classList.toggle('is-hidden', t !== 'saved');
        if (t === 'saved') loadSavedExams();
      })
    );

    ['e-total', 'e-b1', 'e-b2', 'e-b3', 'e-b4'].forEach((id) => $(id).addEventListener('input', updateBloomSum));
    $('m3-form').addEventListener('submit', handleGenerate);
    $('btn-reset-exam').addEventListener('click', () => {
      $('m3-form').reset();
      updateBloomSum();
      resetExamPreview();
    });
    $('btn-reload-exams').addEventListener('click', () => loadSavedExams($('btn-reload-exams')));

    $('e-preview').addEventListener('click', (e) => {
      if (previewBusy) return;
      const varBtn = e.target.closest('[data-var]');
      if (varBtn) {
        activeVariant = varBtn.dataset.var;
        return renderExamSheet();
      }
      if (e.target.id === 'btn-save-exam') return handleSaveExam(e.target);
      const expBtn = e.target.closest('[data-exp]');
      if (expBtn && !expBtn.disabled) return handleExport(expBtn.dataset.exp, expBtn);
    });
    $('e-preview').addEventListener('input', (e) => {
      if (e.target.id === 'saved-variants') {
        const raw = e.target.value.trim();
        if (!raw) return;
        const n = Number(raw);
        if (Number.isInteger(n) && n >= 1 && n <= 20) {
          savedVariantCount = n;
        }
      }
    });
    $('e-preview').addEventListener('change', (e) => {
      if (e.target.id === 'chk-show-ans') {
        if (previewBusy) {
          e.target.checked = showAnswers;
          return;
        }
        showAnswers = e.target.checked;
        renderExamSheet();
        return;
      }
      if (e.target.id === 'saved-variants') {
        if (previewBusy) {
          e.target.value = String(savedVariantCount);
          return;
        }
        savedVariantCount = normalizeVariantCount(e.target.value, 3);
        e.target.value = String(savedVariantCount);
      }
    });

    $('saved-exam-list').addEventListener('click', async (e) => {
      const openBtn = e.target.closest('[data-open-exam]');
      if (openBtn) {
        if (openBtn.disabled || previewBusy) return;
        const targetCourse = state.selectedCourse;
        previewBusy = true;
        setBusy(openBtn, true, 'Đang mở...');
        try {
          const detail = await api(`/api/de-thi/${encodeURIComponent(openBtn.dataset.openExam)}`);
          if (state.selectedCourse !== targetCourse) return;
          currentSaved = detail;
          currentDraft = null;
          draftSaved = false;
          activeVariant = 'goc';
          previewBusy = false;
          renderExamSheet();
        } catch (err) {
          toast(err.message, 'err');
        } finally {
          previewBusy = false;
          setBusy(openBtn, false);
        }
        return;
      }
      const delBtn = e.target.closest('[data-del-exam]');
      if (delBtn) {
        if (delBtn.disabled) return;
        const examId = delBtn.dataset.delExam;
        if (!confirm(`Xóa đề thi ${examId}?`)) return;
        setBusy(delBtn, true, 'Đang xóa...');
        try {
          await api(`/api/de-thi/${encodeURIComponent(examId)}`, { method: 'DELETE' });
          if (currentSaved?.ma_de_thi === examId) {
            resetExamPreview();
          }
          toast('Đã xóa đề thi.', 'ok');
          await loadSavedExams();
        } catch (err) {
          toast(err.message, 'err');
        } finally {
          setBusy(delBtn, false);
        }
      }
    });
  }

  document.addEventListener('DOMContentLoaded', initM3);
})();