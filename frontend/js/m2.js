(() => {
  'use strict';

  const { $, esc, state, api, toast, setBusy, onCatalogChange } = window.SQB;
  const LABEL = {
    RAT_LIEN_QUAN: { cls: 'badge-ok', text: 'Rất liên quan' },
    LIEN_QUAN: { cls: 'badge-warn', text: 'Liên quan' },
    IT_LIEN_QUAN: { cls: 'badge-neutral', text: 'Ít liên quan' },
  };

  function syncChapterSelect() {
    const sel = $('s-chapter');
    const all = $('s-all-courses').checked;
    const prev = sel.value;
    const list = all ? state.chapters : state.chapters.filter((c) => c.ma_mon_hoc === state.selectedCourse);
    sel.innerHTML =
      '<option value="">Tất cả chương</option>' +
      list.map((c) => `<option value="${c.ma_chuong}">${esc(all ? `[${c.ma_mon_hoc}] ${c.ten_chuong}` : c.ten_chuong)}</option>`).join('');
    if ([...sel.options].some((o) => o.value === prev)) sel.value = prev;
  }

  function renderEmpty() {
    $('s-meta').textContent = 'Chưa tìm kiếm';
    $('s-results').innerHTML = '<div class="empty-box">Nhập từ khóa mô tả kiến thức bên trái và bấm <b>Tìm kiếm</b> để tra cứu theo ngữ nghĩa.</div>';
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
      const tags = [c.ma_hien_thi, c.ma_mon_hoc, c.ten_chuong, c.ten_muc_do, c.clo, c.loai_cau].filter(Boolean);
      return `
        <div class="item-card">
          <div class="row-between wrap">
            <span class="badge ${b.cls}">#${idx + 1} · ${b.text} (${Number(c.diem_lien_quan).toFixed(3)})</span>
            <span class="muted">Cosine: ${Number(c.diem_cosine).toFixed(4)}</span>
          </div>
          <p class="item-text">${esc(c.noi_dung)}</p>
          <div class="muted small-text">${esc(tags.join(' · '))}</div>
        </div>`;
    }).join('');
  }

  async function handleSearch(e) {
    e.preventDefault();
    const noi_dung = $('s-query').value.trim();
    if (!noi_dung) return toast('Nhập từ khóa tìm kiếm trước.', 'err');

    const all = $('s-all-courses').checked;
    const btn = $('btn-run-search');
    setBusy(btn, true, 'Đang tìm...');
    try {
      const res = await api('/api/tim-kiem', {
        method: 'POST',
        body: JSON.stringify({
          noi_dung,
          ma_mon_hoc: all ? null : (state.selectedCourse || null),
          top_k: 15,
          ma_chuong: $('s-chapter').value ? Number($('s-chapter').value) : null,
          bloom: $('s-bloom').value ? Number($('s-bloom').value) : null,
          clo: $('s-clo').value || null,
          loai_cau: $('s-type').value || null,
        }),
      });
      renderResults(res);
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setBusy(btn, false);
    }
  }

  function initM2() {
    renderEmpty();
    onCatalogChange(syncChapterSelect);
    $('s-all-courses').addEventListener('change', syncChapterSelect);
    $('m2-form').addEventListener('submit', handleSearch);
    $('btn-reset-search').addEventListener('click', () => {
      $('m2-form').reset();
      syncChapterSelect();
      renderEmpty();
    });
  }

  document.addEventListener('DOMContentLoaded', initM2);
})();