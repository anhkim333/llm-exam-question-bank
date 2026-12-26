(() => {
  'use strict';

  const {
    $, esc, formatQuestionTypeLabel, formatSimilarityPct, state, api, toast, setBusy, onCatalogChange,
    toggleSymbolPopover, closeSymbolPopover,
  } = window.SQB;
  let lastCourse = null;
  const LABEL = {
    RAT_LIEN_QUAN: { cls: 'badge-ok', text: 'Rất liên quan' },
    LIEN_QUAN: { cls: 'badge-warn', text: 'Liên quan' },
    IT_LIEN_QUAN: { cls: 'badge-neutral', text: 'Ít liên quan' },
  };

  function syncChapterSelect(resetValue = true) {
    const sel = $('s-chapter');
    const prev = resetValue ? '' : sel.value;
    const list = state.chapters.filter((c) => c.ma_mon_hoc === state.selectedCourse);
    sel.innerHTML =
      '<option value="">Tất cả chương</option>' +
      list.map((c) => `<option value="${esc(c.ma_chuong)}">${esc(c.ten_chuong)}</option>`).join('');
    sel.value = prev && [...sel.options].some((o) => o.value === prev) ? prev : '';
  }

  function renderEmpty() {
    $('s-meta').textContent = 'Chưa tìm kiếm';
    $('s-results').innerHTML = '<div class="empty-box">Nhập từ khóa mô tả kiến thức bên trái và bấm <b>Tìm kiếm</b> để tra cứu theo ngữ nghĩa.</div>';
  }

  function formatParentContextTitle(c) {
    const thuTu = Number(c?.thu_tu_y);
    if (!Number.isInteger(thuTu) || thuTu < 1) return 'Đề dẫn Cha:';
    const loaiNhom = String(c?.loai_nhom || '').trim().toUpperCase();
    const kieu = String(c?.kieu_hien_thi || '').trim().toLowerCase();
    if (loaiNhom === 'GROUP_ESSAY' && kieu !== 'chum') {
      const letter = thuTu <= 26 ? String.fromCharCode(96 + thuTu) : `y${thuTu}`;
      return `Đề dẫn Cha (Ý ${letter}):`;
    }
    return `Đề dẫn Cha (Câu chùm #${thuTu}):`;
  }

  function renderResults(data) {
    const items = data.ket_qua || [];
    $('s-meta').textContent = `${items.length} kết quả (lọc từ ${data.tong_ung_vien_loc_tho ?? 0} ứng viên)`;
    if (!items.length) {
      $('s-results').innerHTML = '<div class="empty-box">Không tìm thấy câu hỏi phù hợp với bộ lọc hiện tại.</div>';
      return;
    }

    $('s-results').innerHTML = items.map((c, idx) => {
      const b = LABEL[c.muc_lien_quan] || LABEL.IT_LIEN_QUAN;
      const typeLabel = formatQuestionTypeLabel(c.loai_nhom || c.loai_cau, c.kieu_hien_thi);
      const tags = [c.ma_hien_thi, c.ma_mon_hoc, c.ten_chuong, c.ten_muc_do, c.clo, typeLabel].filter(Boolean);
      const parentText = String(c.noi_dung_cha || '').trim();
      const parentHtml = parentText
        ? `<div class="sts-parent-ctx"><b>${esc(formatParentContextTitle(c))}</b>\n${esc(parentText)}</div>`
        : '';
      const totalPct = formatSimilarityPct(c.diem_lien_quan) || '0.0%';
      const cosPct = formatSimilarityPct(c.diem_cosine) || '0.0%';
      const totalTitle = `Điểm tổng hợp STR: ${Number(c.diem_lien_quan ?? 0).toFixed(4)}`;
      const cosTitle = `Cosine: ${Number(c.diem_cosine ?? 0).toFixed(4)}`;
      return `
        <div class="item-card">
          <div class="row-between wrap">
            <span class="badge ${esc(b.cls)}" title="${esc(totalTitle)}">#${esc(idx + 1)} · ${esc(b.text)} · Tổng hợp ${esc(totalPct)}</span>
            <span class="muted" title="${esc(cosTitle)}">Tương đồng: <b>${esc(cosPct)}</b></span>
          </div>
          ${parentHtml}
          <p class="item-text">${esc(c.noi_dung)}</p>
          <div class="muted small-text">${esc(tags.join(' · '))}</div>
        </div>`;
    }).join('');
  }

  async function handleSearch(e) {
    e.preventDefault();
    closeSymbolPopover();
    if (!state.selectedCourse) return toast('Hãy chọn một học phần trước.', 'err');
    const noi_dung = $('s-query').value.trim();
    if (!noi_dung) return toast('Nhập từ khóa tìm kiếm trước.', 'err');
    if (!/[\p{L}\p{N}]/u.test(noi_dung)) {
      $('s-meta').textContent = 'Cần thêm chữ hoặc số';
      $('s-results').innerHTML =
        '<div class="alert alert-warn">Tìm kiếm ngữ nghĩa cần có chữ hoặc số đi kèm ký hiệu (ví dụ: <b>P ∧ Q</b>, <b>O(n²)</b>). Nếu muốn lọc theo ký hiệu đơn lẻ, hãy dùng <b>Kho câu hỏi</b> ở tab <b>Kho lưu trữ</b>.</div>';
      return;
    }

    const targetCourse = state.selectedCourse;
    const btn = $('btn-run-search');
    setBusy(btn, true, 'Đang tìm...');
    try {
      const res = await api('/api/tim-kiem', {
        method: 'POST',
        body: JSON.stringify({
          noi_dung,
          ma_mon_hoc: targetCourse,
          top_k: 15,
          ma_chuong: $('s-chapter').value ? Number($('s-chapter').value) : null,
          bloom: $('s-bloom').value ? Number($('s-bloom').value) : null,
          clo: $('s-clo').value || null,
          loai_cau: $('s-type').value || null,
        }),
      });
      if (state.selectedCourse !== targetCourse) return;
      renderResults(res);
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setBusy(btn, false);
    }
  }

  function initM2() {
    renderEmpty();
    onCatalogChange(() => {
      const changed = state.selectedCourse !== lastCourse;
      lastCourse = state.selectedCourse;
      syncChapterSelect(changed);
      if (changed) renderEmpty();
    });
    window.addEventListener('sqb:question-mutated', () => {
      renderEmpty();
    });
    $('m2-form').addEventListener('click', (e) => {
      const symBtn = e.target.closest('.sym-btn[data-sym-target]');
      if (!symBtn) return;
      const target = $(symBtn.dataset.symTarget);
      if (target) toggleSymbolPopover(symBtn, target);
    });
    $('m2-form').addEventListener('submit', handleSearch);
    $('btn-reset-search').addEventListener('click', () => {
      closeSymbolPopover();
      $('m2-form').reset();
      syncChapterSelect(true);
      renderEmpty();
    });
  }

  document.addEventListener('DOMContentLoaded', initM2);
})();