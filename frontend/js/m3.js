(() => {
  'use strict';

  const { $, esc, state, api, downloadFile, toast, setBusy, onCatalogChange, currentCourseObj } = window.SQB;
  const CLOS = ['CLO1', 'CLO2', 'CLO3', 'CLO4'];

  let currentDraft = null;   // KetQuaSinhDe từ /sinh-thu
  let currentSaved = null;   // Chi tiết đề đã lưu từ GET /de-thi/{ma}
  let activeVariant = 'goc'; // 'goc' hoặc mã đề '101', '102'...
  let showAnswers = false;

  function renderEmptyPreview() {
    $('e-meta').textContent = 'Chưa sinh đề';
    $('e-preview').innerHTML = `
      <div class="empty-box">
        <p>Thiết lập số câu, mức Bloom và ràng buộc bên trái, sau đó bấm <b>Sinh đề xem trước</b>.</p>
        <p class="muted">Hệ thống tự ưu tiên câu ít sử dụng, tránh hai câu trùng ý trong cùng đề và xuất file Word chuẩn biểu mẫu UNETI.</p>
      </div>`;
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

  function renderChapterConstraints() {
    const box = $('e-chapter-limits');
    const chaps = state.chapters.filter((c) => c.ma_mon_hoc === state.selectedCourse);
    if (!chaps.length) {
      box.innerHTML = '<p class="muted">Học phần này chưa có chương nào trong kho.</p>';
      return;
    }
    box.innerHTML = chaps.map((c) => `
      <div class="limit-row" data-chap="${c.ma_chuong}">
        <span class="limit-label">${esc(c.ten_chuong)}</span>
        <input class="ctrl ctrl-sm lim-min" type="number" min="0" placeholder="Min" />
        <input class="ctrl ctrl-sm lim-max" type="number" min="0" placeholder="Max" />
      </div>`).join('');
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
          <div>Ứng viên hợp lệ: <b>${src.so_ung_vien_hop_le}</b> · Cặp xung đột đã né: <b>${src.so_cap_xung_dot}</b> · Max cosine trong đề: <b>${maxSim}</b> (&le; ${src.nguong_tuong_dong_toi_da})</div>
          <div class="muted">Phủ chuẩn: ${esc(bloomTxt || '—')} · ${chCount} chương · ${cloCount} CLO</div>
        </div>`;
    } else {
      statsHtml = `
        <div class="stats-strip">
          <div><b>${esc(src.tieu_de)}</b> (${esc(src.ma_mon_hoc)}) · ${src.tong_so_cau} câu · ${src.thoi_gian_lam_bai} phút</div>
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
            <b>Câu ${q.thu_tu || i + 1} (${Number(q.diem || 0)} điểm)</b>
            <span class="muted small-text">${esc(meta)}</span>
          </div>
          <p class="item-text">${esc(q.noi_dung)}</p>
          ${optHtml}
        </div>`;
    }).join('');

    const saveBtn = !isSaved
      ? '<button id="btn-save-exam" class="btn btn-primary" type="button">Lưu đề vào kho</button>'
      : '';

    box.innerHTML = `
      ${statsHtml}
      <div class="row-between wrap">
        <div class="btn-group" id="var-switcher">${varBtns}</div>
        <label class="check-row"><input id="chk-show-ans" type="checkbox" ${showAnswers ? 'checked' : ''} /> <span>Hiện đáp án</span></label>
      </div>
      <div class="exam-sheet">${qListHtml}</div>
      <div class="actions wrap">
        ${saveBtn}
        <div class="actions-right wrap">
          <button class="btn btn-outline" type="button" data-exp="de">Tải Đề (.docx)</button>
          <button class="btn btn-outline" type="button" data-exp="dap_an">Tải Đáp án (.docx)</button>
          <button class="btn btn-outline" type="button" data-exp="zip">Tải bộ mã đề (.zip)</button>
        </div>
      </div>`;
  }

  async function handleGenerate(e) {
    e.preventDefault();
    if (!state.selectedCourse) return toast('Hãy chọn học phần trước.', 'err');

    const phan_bo_bloom = {};
    [1, 2, 3, 4].forEach((b) => {
      const v = Number($(`e-b${b}`).value) || 0;
      if (v > 0) phan_bo_bloom[b] = v;
    });

    const payload = {
      ma_mon_hoc: state.selectedCourse,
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
    setBusy(btn, true, 'Đang sinh đề...');
    try {
      currentDraft = await api('/api/de-thi/sinh-thu', { method: 'POST', body: JSON.stringify(payload) });
      currentSaved = null;
      activeVariant = 'goc';
      renderExamSheet();
      if (currentDraft.kha_thi) toast('Đã sinh đề xem trước thành công.', 'ok');
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setBusy(btn, false);
    }
  }

  async function handleSaveExam(btn) {
    if (!currentDraft?.kha_thi) return;
    setBusy(btn, true, 'Đang lưu...');
    try {
      const res = await api('/api/de-thi', {
        method: 'POST',
        body: JSON.stringify({
          ma_mon_hoc: currentDraft.ma_mon_hoc,
          tieu_de: currentDraft.tieu_de,
          thoi_gian_lam_bai: currentDraft.thoi_gian_lam_bai,
          chi_tiet: currentDraft.de_goc.map((c) => ({
            ma_cau_hoi: c.ma_cau_hoi,
            thu_tu: c.thu_tu,
            diem: c.diem,
          })),
        }),
      });
      toast(`Đã lưu đề thi ${res.ma_de_thi}.`, 'ok');
      await loadSavedExams();
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setBusy(btn, false);
    }
  }

  async function handleExport(loai, btn) {
    setBusy(btn, true, 'Đang xuất...');
    try {
      if (currentSaved) {
        const soMa = Number($('e-variants').value) || 2;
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
      setBusy(btn, false);
    }
  }

  async function loadSavedExams() {
    const q = state.selectedCourse ? `?ma_mon_hoc=${encodeURIComponent(state.selectedCourse)}` : '';
    try {
      const res = await api(`/api/de-thi${q}`);
      const list = res.danh_sach || [];
      $('saved-exam-count').textContent = String(list.length);
      $('saved-exam-list').innerHTML = list.length
        ? list.map((d) => `
            <div class="item-card row-between wrap">
              <div>
                <b>${esc(d.tieu_de)}</b>
                <div class="muted small-text">${esc(d.ma_de_thi)} · ${d.tong_so_cau} câu · ${d.thoi_gian_lam_bai} phút</div>
              </div>
              <div class="btn-group">
                <button class="btn btn-outline btn-sm" type="button" data-open-exam="${esc(d.ma_de_thi)}">Mở xem</button>
                <button class="btn btn-quiet btn-sm" type="button" data-del-exam="${esc(d.ma_de_thi)}">Xóa</button>
              </div>
            </div>`).join('')
        : '<div class="empty-box">Chưa có đề thi nào được lưu cho học phần này.</div>';
    } catch (err) {
      $('saved-exam-list').innerHTML = `<div class="empty-box">${esc(err.message)}</div>`;
    }
  }

  function initM3() {
    renderCloConstraints();
    renderEmptyPreview();
    updateBloomSum();

    onCatalogChange(() => {
      renderChapterConstraints();
      loadSavedExams();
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
      currentDraft = null;
      currentSaved = null;
      renderEmptyPreview();
    });
    $('btn-reload-exams').addEventListener('click', loadSavedExams);

    $('e-preview').addEventListener('click', (e) => {
      const varBtn = e.target.closest('[data-var]');
      if (varBtn) {
        activeVariant = varBtn.dataset.var;
        return renderExamSheet();
      }
      if (e.target.id === 'btn-save-exam') return handleSaveExam(e.target);
      const expBtn = e.target.closest('[data-exp]');
      if (expBtn) return handleExport(expBtn.dataset.exp, expBtn);
    });
    $('e-preview').addEventListener('change', (e) => {
      if (e.target.id === 'chk-show-ans') {
        showAnswers = e.target.checked;
        renderExamSheet();
      }
    });

    $('saved-exam-list').addEventListener('click', async (e) => {
      const openBtn = e.target.closest('[data-open-exam]');
      if (openBtn) {
        try {
          currentSaved = await api(`/api/de-thi/${encodeURIComponent(openBtn.dataset.openExam)}`);
          currentDraft = null;
          renderExamSheet();
        } catch (err) {
          toast(err.message, 'err');
        }
        return;
      }
      const delBtn = e.target.closest('[data-del-exam]');
      if (delBtn && confirm(`Xóa đề thi ${delBtn.dataset.delExam}?`)) {
        try {
          await api(`/api/de-thi/${encodeURIComponent(delBtn.dataset.delExam)}`, { method: 'DELETE' });
          if (currentSaved?.ma_de_thi === delBtn.dataset.delExam) {
            currentSaved = null;
            renderEmptyPreview();
          }
          toast('Đã xóa đề thi.', 'ok');
          loadSavedExams();
        } catch (err) {
          toast(err.message, 'err');
        }
      }
    });
  }

  document.addEventListener('DOMContentLoaded', initM3);
})();