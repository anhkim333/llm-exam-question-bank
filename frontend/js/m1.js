(() => {
  'use strict';

  const { $, esc, state, api, toast, setBusy, refreshCatalog, onCatalogChange } = window.SQB;
  const OPTS = ['A', 'B', 'C', 'D'];
  let importItems = [];
  let importFilter = 'ALL';
  let lastCourse = '';

  const STATUS_META = {
    MOI: { cls: 'badge-ok', text: 'MỚI (An toàn)' },
    NGHI_TRUNG: { cls: 'badge-warn', text: 'NGHI TRÙNG (Cần xem kỹ)' },
    TRUNG: { cls: 'badge-err', text: 'TRÙNG LẶP' },
  };

  function getQuestionType() {
    return document.querySelector('input[name="q-type"]:checked')?.value || 'MCQ';
  }

  function renderStsEmpty() {
    $('sts-meta').textContent = 'Chưa kiểm tra';
    $('sts-panel').innerHTML = `
      <div class="empty-box">
        <p>Nhập câu hỏi bên trái rồi bấm <b>Kiểm tra trùng lặp</b>, hoặc bấm vào một dòng trong bảng Import để xem đối chiếu chi tiết.</p>
        <p class="muted">Ngưỡng mặc định: Cosine &ge; 0.85 là <b>Trùng</b> · 0.65 – 0.85 là <b>Nghi trùng</b> · &lt; 0.65 là <b>Mới</b>.</p>
      </div>`;
  }

  function renderStsResult(data) {
    if (!data) return renderStsEmpty();
    const kl = data.ket_luan || 'MOI';
    const meta = STATUS_META[kl] || STATUS_META.MOI;
    const maxCos = data.diem_cao_nhat == null ? '—' : Number(data.diem_cao_nhat).toFixed(4);
    const list = data.ung_vien || [];

    $('sts-meta').textContent = `Thuật toán: ${data.thuat_toan || 'COSINE'}`;

    const traps = list.flatMap((u) => u.ly_do_bay || []);
    const trapHtml = traps.length
      ? `<div class="alert alert-warn"><b>Cảnh báo bẫy ngữ nghĩa (đã hạ xuống Nghi trùng):</b><ul>${traps.map((t) => `<li>${esc(t)}</li>`).join('')}</ul></div>`
      : '';

    const cards = list.length
      ? list.map((u) => {
          const b = STATUS_META[u.ket_luan] || STATUS_META.MOI;
          const uTraps = (u.ly_do_bay || []).length
            ? `<div class="trap-line">Cảnh báo: ${esc(u.ly_do_bay.join(' · '))}</div>`
            : '';
          return `
            <div class="item-card">
              <div class="row-between wrap">
                <span class="badge ${b.cls}">${esc(u.ma_hien_thi || '#' + u.ma_cau_hoi)} · Cosine ${Number(u.diem_cosine).toFixed(4)}</span>
                <span class="muted">${esc([u.ten_chuong, u.ten_muc_do, u.clo].filter(Boolean).join(' · '))}</span>
              </div>
              <p class="item-text">${esc(u.noi_dung)}</p>
              ${uTraps}
            </div>`;
        }).join('')
      : '<p class="muted">Không tìm thấy câu hỏi tương đồng nào trong học phần này.</p>';

    $('sts-panel').innerHTML = `
      <div class="summary-bar">
        <span class="badge ${meta.cls}">${meta.text}</span>
        <span>Cosine cao nhất: <b>${maxCos}</b></span>
      </div>
      ${trapHtml}
      <div class="stack-sm">${cards}</div>`;
  }

  function readManualPayload() {
    if (!state.selectedCourse) throw new Error('Hãy chọn một học phần trước.');
    const noi_dung = $('q-content').value.trim();
    if (!noi_dung) throw new Error('Nội dung câu hỏi không được để trống.');
    const chuong = $('q-chapter').value.trim();
    if (!chuong) throw new Error('Vui lòng nhập Chương / Chủ đề.');

    const loai_cau = getQuestionType();
    const lua_chon = {};
    let dap_an = '';

    if (loai_cau === 'MCQ') {
      for (const k of OPTS) {
        const val = $(`opt-${k}`).value.trim();
        if (!val) throw new Error(`Câu trắc nghiệm cần nhập đủ 4 phương án (đang thiếu ${k}).`);
        lua_chon[k] = val;
      }
      dap_an = document.querySelector('input[name="q-correct"]:checked')?.value || 'A';
    } else {
      dap_an = $('q-essay-answer').value.trim();
    }

    return {
      ma_mon_hoc: state.selectedCourse,
      noi_dung,
      chuong,
      bloom: Number($('q-bloom').value),
      clo: $('q-clo').value,
      loai_cau,
      lua_chon,
      dap_an,
    };
  }

  async function handleCheckSts() {
    if (!state.selectedCourse) return toast('Hãy chọn một học phần trước.', 'err');
    const noi_dung = $('q-content').value.trim();
    if (!noi_dung) return toast('Nhập nội dung câu hỏi trước khi kiểm tra.', 'err');

    const targetCourse = state.selectedCourse;
    let dap_an_dung_noi_dung = '';
    if (getQuestionType() === 'MCQ') {
      const key = document.querySelector('input[name="q-correct"]:checked')?.value || 'A';
      dap_an_dung_noi_dung = $(`opt-${key}`).value.trim();
    }

    const btn = $('btn-check-sts');
    setBusy(btn, true, 'Đang kiểm tra...');
    try {
      const res = await api('/api/cau-hoi/kiem-tra-trung', {
        method: 'POST',
        body: JSON.stringify({
          ma_mon_hoc: targetCourse,
          noi_dung,
          top_k: 5,
          ghi_log: true,
          dap_an_dung_noi_dung,
        }),
      });
      if (state.selectedCourse !== targetCourse) return;
      renderStsResult(res);
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setBusy(btn, false);
    }
  }

  async function handleSaveQuestion() {
    let payload;
    try {
      payload = readManualPayload();
    } catch (err) {
      return toast(err.message, 'err');
    }

    const btn = $('btn-save-q');
    setBusy(btn, true, 'Đang lưu...');
    try {
      const res = await api('/api/cau-hoi', { method: 'POST', body: JSON.stringify(payload) });
      if (res.trang_thai === 'TRUNG_HASH') {
        toast(`Câu hỏi đã tồn tại trong học phần (ID #${res.ma_cau_hoi ?? '?'}).`, 'warn');
      } else {
        toast(`Đã lưu câu hỏi mới (#${res.ma_cau_hoi}).`, 'ok');
        clearDraft();
        await refreshCatalog();
      }
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setBusy(btn, false);
    }
  }

  function clearDraft() {
    $('q-content').value = '';
    $('q-counter').textContent = '0 / 2000';
    OPTS.forEach((k) => ($(`opt-${k}`).value = ''));
    $('q-essay-answer').value = '';
    renderStsEmpty();
  }

  function getStsStatus(item) {
    const kl = item?.kiem_tra_sts?.ket_luan;
    return typeof kl === 'string' && Object.prototype.hasOwnProperty.call(STATUS_META, kl) ? kl : null;
  }

  function renderImportErrors(errors, totalRead) {
    const list = Array.isArray(errors) ? errors : [];
    if (!list.length) {
      $('imp-errors').innerHTML = '';
      return;
    }
    const cls = totalRead === 0 ? 'alert-err' : 'alert-warn';
    $('imp-errors').innerHTML = `
      <div class="alert ${cls}">
        <b>Có ${list.length} lỗi khi đọc / kiểm tra file:</b>
        <ul>${list.map((e) => `<li>${esc(e)}</li>`).join('')}</ul>
      </div>`;
  }

  function resetImportPreview(summaryText = 'Chưa chọn file.') {
    importItems = [];
    importFilter = 'ALL';
    document.querySelectorAll('#imp-filters .chip').forEach((c) => c.classList.toggle('is-active', c.dataset.filter === 'ALL'));
    $('imp-errors').innerHTML = '';
    $('imp-tbody').innerHTML = '';
    $('imp-summary').textContent = summaryText;
    $('imp-selected-count').textContent = 'Đã chọn: 0 câu';
    $('imp-preview').classList.add('is-hidden');
  }

  function renderImportTable() {
    const visible = importItems.filter((it) => {
      const kl = getStsStatus(it);
      return importFilter === 'ALL' || kl === importFilter;
    });

    $('imp-tbody').innerHTML = visible.map((it) => {
      const kl = getStsStatus(it);
      const cos = it.kiem_tra_sts?.diem_cao_nhat;
      const cosTxt = cos == null ? '' : ` (${Number(cos).toFixed(2)})`;
      const badgeHtml = kl
        ? `<span class="badge ${STATUS_META[kl].cls}">${kl === 'MOI' ? 'Mới' : kl === 'TRUNG' ? 'Trùng' : 'Nghi trùng'}${cosTxt}</span>`
        : '<span class="badge badge-neutral">Chưa kiểm tra</span>';
      return `
        <tr data-idx="${it._idx}">
          <td><input type="checkbox" ${it._selected ? 'checked' : ''} /></td>
          <td>${esc(it.thu_tu)}</td>
          <td>${esc(it.cau_hoi.noi_dung)}</td>
          <td>${esc(it.cau_hoi.loai_cau)}</td>
          <td>${badgeHtml}</td>
        </tr>`;
    }).join('') || '<tr><td colspan="5" class="muted">Không có câu nào trong bộ lọc này.</td></tr>';

    const selCount = importItems.filter((it) => it._selected).length;
    $('imp-selected-count').textContent = `Đã chọn: ${selCount} / ${importItems.length} câu`;
  }

  async function handleReadImport() {
    if (!state.selectedCourse) return toast('Hãy chọn một học phần trước.', 'err');
    const file = $('imp-file').files[0];
    if (!file) return toast('Hãy chọn file .xlsx hoặc .docx trước.', 'err');

    const targetCourse = state.selectedCourse;
    const fd = new FormData();
    fd.append('file', file);
    fd.append('ma_mon_hoc', targetCourse);
    fd.append('kiem_tra_sts', 'true');

    const btn = $('btn-read-import');
    setBusy(btn, true, 'Đang đọc & quét STS...');
    try {
      const res = await api('/api/cau-hoi/import/xem-truoc', { method: 'POST', body: fd });
      if (state.selectedCourse !== targetCourse) return;
      importItems = (res.danh_sach || []).map((it, idx) => ({
        ...it,
        _idx: idx,
        _selected: getStsStatus(it) === 'MOI',
      }));
      importFilter = 'ALL';
      document.querySelectorAll('#imp-filters .chip').forEach((c) => c.classList.toggle('is-active', c.dataset.filter === 'ALL'));
      const errCount = res.loi_doc_file?.length || 0;
      const errNote = errCount ? ` · ${errCount} dòng lỗi định dạng` : '';
      $('imp-summary').textContent = `Đọc được ${res.tong_doc_duoc} câu từ "${res.ten_file}"${errNote}.`;
      renderImportErrors(res.loi_doc_file, res.tong_doc_duoc);
      $('imp-preview').classList.remove('is-hidden');
      renderImportTable();
      if (importItems[0]?.kiem_tra_sts) {
        renderStsResult(importItems[0].kiem_tra_sts);
      } else {
        renderStsEmpty();
      }
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setBusy(btn, false);
    }
  }

  async function handleSaveImport() {
    if (!state.selectedCourse) return toast('Hãy chọn một học phần trước.', 'err');
    const selectedItems = importItems.filter((it) => it._selected);
    if (!selectedItems.length) return toast('Chưa chọn câu hỏi nào để lưu.', 'err');

    const targetCourse = state.selectedCourse;
    const btn = $('btn-save-import');
    setBusy(btn, true, 'Đang lưu...');
    try {
      const res = await api('/api/cau-hoi/import/luu', {
        method: 'POST',
        body: JSON.stringify({
          ma_mon_hoc: targetCourse,
          chuong_mac_dinh: $('imp-chapter').value.trim() || null,
          bloom_mac_dinh: $('imp-bloom').value ? Number($('imp-bloom').value) : null,
          clo_mac_dinh: $('imp-clo').value || '',
          danh_sach: selectedItems.map((it) => it.cau_hoi),
        }),
      });
      const loiList = Array.isArray(res.loi) ? res.loi : [];
      const msg = `Đã lưu ${res.da_luu}/${res.tong} câu (bỏ qua trùng hash: ${res.trung_hash}${loiList.length ? `, lỗi: ${loiList.length}` : ''}).`;
      toast(msg, res.da_luu > 0 ? 'ok' : 'warn');
      if (loiList.length) toast(loiList.slice(0, 2).join(' | '), 'err');

      if (state.selectedCourse === targetCourse) {
        if (res.da_luu > 0 || res.trung_hash > 0) {
          const failedSet = new Set();
          if (loiList.length) {
            selectedItems.forEach((it, idx) => {
              const label = String(it.cau_hoi?.nguon || `câu ${idx + 1}`);
              if (loiList.some((m) => String(m).startsWith(`${label}:`))) {
                failedSet.add(it);
              }
            });
          }
          const savedSet = new Set(selectedItems.filter((it) => !failedSet.has(it)));
          importItems = importItems.filter((it) => !savedSet.has(it));
          importItems.forEach((it, i) => {
            it._idx = i;
          });
        }

        if (!importItems.length && !loiList.length) {
          resetImportPreview('Đã lưu xong các câu hỏi đã chọn.');
          renderStsEmpty();
        } else {
          renderImportErrors(loiList, res.da_luu);
          if (res.da_luu > 0 || res.trung_hash > 0) {
            $('imp-summary').textContent = `Còn lại ${importItems.length} câu chưa lưu trong bảng xem trước.`;
          }
          renderImportTable();
          if (importItems[0]?.kiem_tra_sts) {
            renderStsResult(importItems[0].kiem_tra_sts);
          } else {
            renderStsEmpty();
          }
        }
      }

      await refreshCatalog();
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setBusy(btn, false);
    }
  }

  function initM1() {
    renderStsEmpty();

    onCatalogChange(() => {
      if (state.selectedCourse !== lastCourse) {
        lastCourse = state.selectedCourse;
        resetImportPreview();
        renderStsEmpty();
      }
    });

    document.querySelectorAll('[data-m1tab]').forEach((b) =>
      b.addEventListener('click', () => {
        const t = b.dataset.m1tab;
        document.querySelectorAll('[data-m1tab]').forEach((x) => x.classList.toggle('is-active', x.dataset.m1tab === t));
        $('m1-manual').classList.toggle('is-hidden', t !== 'manual');
        $('m1-import').classList.toggle('is-hidden', t !== 'import');
      })
    );

    document.querySelectorAll('input[name="q-type"]').forEach((r) =>
      r.addEventListener('change', () => {
        const isMcq = getQuestionType() === 'MCQ';
        $('q-mcq-box').classList.toggle('is-hidden', !isMcq);
        $('q-essay-box').classList.toggle('is-hidden', isMcq);
      })
    );

    $('q-content').addEventListener('input', (e) => {
      $('q-counter').textContent = `${e.target.value.length} / 2000`;
    });
    $('btn-clear-q').addEventListener('click', clearDraft);
    $('btn-check-sts').addEventListener('click', handleCheckSts);
    $('btn-save-q').addEventListener('click', handleSaveQuestion);

    $('btn-read-import').addEventListener('click', handleReadImport);
    $('btn-save-import').addEventListener('click', handleSaveImport);
    $('btn-select-new').addEventListener('click', () => {
      importItems.forEach((it) => (it._selected = getStsStatus(it) === 'MOI'));
      renderImportTable();
    });
    $('imp-filters').addEventListener('click', (e) => {
      const btn = e.target.closest('.chip');
      if (!btn) return;
      importFilter = btn.dataset.filter;
      document.querySelectorAll('#imp-filters .chip').forEach((c) => c.classList.toggle('is-active', c === btn));
      renderImportTable();
    });
    $('imp-tbody').addEventListener('click', (e) => {
      const tr = e.target.closest('tr[data-idx]');
      if (!tr) return;
      const item = importItems[Number(tr.dataset.idx)];
      if (!item) return;
      if (e.target.matches('input[type="checkbox"]')) {
        item._selected = e.target.checked;
        renderImportTable();
      } else if (item.kiem_tra_sts) {
        renderStsResult(item.kiem_tra_sts);
      } else {
        renderStsEmpty();
      }
    });
  }

  document.addEventListener('DOMContentLoaded', initM1);
})();