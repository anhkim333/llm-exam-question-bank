(() => {
  'use strict';

  const API_BASE = 'http://127.0.0.1:8000';

  const state = {
    online: false,
    courses: [],
    chapters: [],
    selectedCourse: '',
    questionType: 'MCQ',
    importFile: null,
    importItems: [],
    importFilter: 'ALL',
  };

  const $ = (id) => document.getElementById(id);
  const esc = (v) =>
    String(v ?? '').replace(/[&<>"']/g, (c) => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#39;',
    }[c]));

  /* ========================================================================
     1. API & THÔNG BÁO
     ======================================================================== */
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

  function toast(message, type = 'info') {
    const box = $('toast-region');
    if (!box) return;
    const el = document.createElement('div');
    el.className = `toast is-${type}`;
    el.textContent = message;
    box.appendChild(el);
    setTimeout(() => el.remove(), 3800);
  }

  function setStatus(online, label) {
    state.online = online;
    const badge = $('connection-status');
    const text = $('connection-label');
    if (!badge || !text) return;
    badge.classList.toggle('is-live', online);
    badge.classList.toggle('is-offline', !online);
    text.textContent = label || (online ? 'API đã kết nối' : 'Chưa kết nối API');
  }

  function setBusy(btn, busy, busyText) {
    if (!btn) return;
    if (busy) {
      btn.dataset.origHtml = btn.innerHTML;
      btn.disabled = true;
      btn.textContent = busyText;
    } else {
      btn.disabled = false;
      if (btn.dataset.origHtml) btn.innerHTML = btn.dataset.origHtml;
    }
  }

  /* ========================================================================
     2. ĐIỀU HƯỚNG MODULE & COMBOBOX HỌC PHẦN
     ======================================================================== */
  function switchModule(name) {
    const inputView = $('input-view') || $('main-content');
    const searchView = $('search-view');
    document.querySelectorAll('.module-tab[data-module]').forEach((btn) => {
      btn.classList.toggle('is-active', btn.dataset.module === name);
    });
    inputView?.classList.toggle('is-hidden', name !== 'input');
    searchView?.classList.toggle('is-hidden', name !== 'search');
  }

  function togglePopover(open) {
    const pop = $('course-popover');
    const trigger = $('course-trigger');
    if (!pop || !trigger) return;
    const next = open ?? pop.classList.contains('is-hidden');
    pop.classList.toggle('is-hidden', !next);
    trigger.setAttribute('aria-expanded', String(next));
    if (next) {
      const search = $('course-search');
      if (search) {
        search.value = '';
        renderCourseList('');
        search.focus();
      }
    }
  }

  function renderCourseList(keyword = '') {
    const list = $('course-list');
    if (!list) return;
    const q = keyword.trim().toLowerCase();
    const items = state.courses.filter(
      (c) =>
        !q ||
        c.ma_mon_hoc.toLowerCase().includes(q) ||
        c.ten_mon_hoc.toLowerCase().includes(q)
    );

    if (!items.length) {
      list.innerHTML = '<div class="course-empty">Không tìm thấy học phần phù hợp.</div>';
      return;
    }

    list.innerHTML = items
      .map((c) => {
        const active = c.ma_mon_hoc === state.selectedCourse;
        return `
          <button class="course-option ${active ? 'is-selected' : ''}" type="button" data-code="${esc(c.ma_mon_hoc)}">
            <span class="course-check">${active ? '✓' : ''}</span>
            <span class="course-badge">${esc(c.ma_mon_hoc)}</span>
            <span class="course-option-name">${esc(c.ten_mon_hoc)}</span>
            <span class="course-option-count">${c.so_cau ?? 0} câu</span>
          </button>`;
      })
      .join('');
  }

  function updateCourseHeader() {
    const current = state.courses.find((c) => c.ma_mon_hoc === state.selectedCourse);
    $('course-trigger-code').textContent = current ? current.ma_mon_hoc : '—';
    $('course-trigger-name').textContent = current ? current.ten_mon_hoc : 'Chưa chọn học phần';
    renderChapterOptions();
  }

  function renderChapterOptions() {
    const filtered = state.chapters.filter(
      (ch) => !state.selectedCourse || ch.ma_mon_hoc === state.selectedCourse
    );

    const datalist = $('chapter-suggestions');
    if (datalist) {
      datalist.innerHTML = filtered
        .map((ch) => `<option value="${esc(ch.ten_chuong)}"></option>`)
        .join('');
    }

    const searchChapter = $('search-chapter');
    if (searchChapter) {
      const prev = searchChapter.value;
      const allCourses = $('search-all-courses')?.checked;
      const source = allCourses ? state.chapters : filtered;
      searchChapter.innerHTML =
        '<option value="">Tất cả chương / chủ đề</option>' +
        source
          .map((ch) => {
            const label = allCourses ? `[${ch.ma_mon_hoc}] ${ch.ten_chuong}` : ch.ten_chuong;
            return `<option value="${ch.ma_chuong}">${esc(label)}</option>`;
          })
          .join('');
      if ([...searchChapter.options].some((o) => o.value === prev)) {
        searchChapter.value = prev;
      }
    }
  }

  async function refreshCatalog(preferCode) {
    const [overview, catalog] = await Promise.all([
      api('/api/tong-quan'),
      api('/api/danh-muc'),
    ]);

    $('question-count').textContent = `${overview.tong_cau_hoi ?? 0} câu`;
    state.courses = catalog.mon_hoc || [];
    state.chapters = catalog.chuong || [];

    const target = preferCode || state.selectedCourse;
    if (target && state.courses.some((c) => c.ma_mon_hoc === target)) {
      state.selectedCourse = target;
    } else if (state.courses.length) {
      state.selectedCourse = state.courses[0].ma_mon_hoc;
    }

    updateCourseHeader();
    renderCourseList('');
  }

  /* ========================================================================
     3. MODULE 01 — NHẬP THỦ CÔNG & KIỂM TRA TRÙNG (STS)
     ======================================================================== */
  function setQuestionType(type) {
    state.questionType = type;
    document.querySelectorAll('#question-type .segment').forEach((btn) => {
      const on = btn.dataset.type === type;
      btn.classList.toggle('is-active', on);
      btn.setAttribute('aria-checked', String(on));
    });
    $('mcq-answer-group')?.classList.toggle('is-hidden', type !== 'MCQ');
    $('essay-answer-group')?.classList.toggle('is-hidden', type !== 'ESSAY');
  }

  function stsBadgeMeta(code) {
    if (code === 'TRUNG') return { cls: 'status-duplicate', label: 'TRÙNG' };
    if (code === 'NGHI_TRUNG') return { cls: 'status-suspect', label: 'NGHI TRÙNG' };
    return { cls: 'status-new', label: 'MỚI' };
  }

  function renderStsEmpty() {
    $('sts-content').innerHTML = `
      <div class="empty-state">
        <div class="empty-icon" aria-hidden="true">
          <svg viewBox="0 0 20 20" fill="none">
            <circle cx="9" cy="9" r="5.5" stroke="currentColor" stroke-width="1.7"/>
            <path d="M13.5 13.5L17 17" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>
          </svg>
        </div>
        <h3>Sẵn sàng đối chiếu ngữ nghĩa</h3>
        <p>Nhập nội dung câu hỏi ở cột trái rồi bấm <strong>Kiểm tra trùng lặp</strong> để xem Top-10 câu tương đồng nhất trong kho.</p>
        <div class="status-legend">
          <div class="legend-row"><span class="status-badge status-new">MỚI</span><span>An toàn, có thể thêm vào ngân hàng.</span></div>
          <div class="legend-row"><span class="status-badge status-suspect">NGHI TRÙNG</span><span>Cần rà soát lại nội dung hoặc khác biệt tinh vi.</span></div>
          <div class="legend-row"><span class="status-badge status-duplicate">TRÙNG</span><span>Khả năng cao đã tồn tại trong học phần.</span></div>
        </div>
      </div>`;
  }

  function renderStsLoading() {
    $('sts-content').innerHTML = `
      <div class="sts-loading" aria-busy="true">
        <div class="skeleton wide"></div>
        <div class="skeleton medium"></div>
        <div class="skeleton"></div>
        <div class="skeleton short"></div>
      </div>`;
  }

  function renderStsResult(data) {
    const main = stsBadgeMeta(data.ket_luan);
    const pct = ((Number(data.diem_cao_nhat || 0)) * 100).toFixed(1);
    const traps = data.ly_do_bay || [];
    const list = data.ung_vien || [];

    const trapHtml = traps.length
      ? `<div class="trap-warning">
           <div class="trap-title">⚠ Phát hiện điểm cần xem kỹ</div>
           <p>Hệ thống hậu kiểm phát hiện khác biệt dễ gây nhầm trùng:</p>
           <ul>${traps.map((t) => `<li>${esc(t)}</li>`).join('')}</ul>
         </div>`
      : '';

    const cardsHtml = list.length
      ? list
          .map((u) => {
            const b = stsBadgeMeta(u.ket_luan);
            const score = u.phan_tram_tuong_dong ?? Number((u.diem_cosine * 100).toFixed(1));
            const tags = [u.ten_chuong, u.ten_muc_do, u.clo]
              .filter(Boolean)
              .map((t) => `<span class="tag">${esc(t)}</span>`)
              .join('');
            const cardTrap = (u.ly_do_bay || []).length
              ? `<span class="card-trap">⚠ ${esc(u.ly_do_bay.join(' · '))}</span>`
              : '';

            return `
              <article class="similar-card">
                <div class="similar-card-top">
                  <span class="similar-code">${esc(u.ma_hien_thi || `#${u.ma_cau_hoi}`)}</span>
                  <div class="result-score-group">
                    <span class="similar-score">${score}%</span>
                    <span class="status-badge ${b.cls}">${b.label}</span>
                  </div>
                </div>
                ${tags ? `<div class="result-tags">${tags}</div>` : ''}
                <p class="similar-question">${esc(u.noi_dung)}</p>
                ${cardTrap}
              </article>`;
          })
          .join('')
      : '<p class="sts-footnote">Chưa có câu hỏi tương đồng nào trong học phần này.</p>';

    $('sts-content').innerHTML = `
      <div class="result-summary">
        <div class="result-topline">
          <span class="status-badge ${main.cls}">${main.label}</span>
          <span class="cosine-score">${pct}%</span>
        </div>
        <div class="result-meta">
          <span><span class="meta-key">Thuật toán:</span> ${esc(data.thuat_toan || 'COSINE')}</span>
          <span><span class="meta-key">Học phần:</span> ${esc(state.selectedCourse || 'DSA')}</span>
        </div>
        ${trapHtml}
      </div>
      <div class="similar-list">
        <div class="similar-heading">
          <h3>Câu hỏi tương đồng trong kho</h3>
          <span>${list.length} kết quả</span>
        </div>
        <div class="similar-cards">${cardsHtml}</div>
      </div>`;
  }

  async function handleCheckDuplicate() {
    const content = $('question-content').value.trim();
    if (!content) {
      toast('Vui lòng nhập nội dung câu hỏi trước khi kiểm tra.', 'warning');
      $('question-content').focus();
      return;
    }
    if (!state.selectedCourse) {
      toast('Chưa chọn học phần.', 'warning');
      return;
    }

    const btn = $('check-duplicate');
    setBusy(btn, true, 'Đang kiểm tra...');
    renderStsLoading();
    try {
      const res = await api('/api/cau-hoi/kiem-tra-trung', {
        method: 'POST',
        body: JSON.stringify({
          ma_mon_hoc: state.selectedCourse,
          noi_dung: content,
          top_k: 10,
          ghi_log: true,
        }),
      });
      renderStsResult(res);
    } catch (err) {
      renderStsEmpty();
      toast(err.message, 'error');
    } finally {
      setBusy(btn, false);
    }
  }

  async function handleAddQuestion() {
    const noi_dung = $('question-content').value.trim();
    const chuong = $('chapter-input').value.trim();
    const bloom = $('bloom-select').value;
    const clo = $('clo-select').value;

    if (!state.selectedCourse) return toast('Vui lòng chọn học phần.', 'warning');
    if (!noi_dung) return toast('Nội dung câu hỏi không được để trống.', 'warning');
    if (!chuong) return toast('Vui lòng nhập Chương / Chủ đề.', 'warning');
    if (!bloom) return toast('Vui lòng chọn mức độ Bloom.', 'warning');

    let lua_chon = {};
    let dap_an = '';

    if (state.questionType === 'MCQ') {
      document.querySelectorAll('.answer-input').forEach((inp) => {
        const key = inp.dataset.answer;
        const val = inp.value.trim();
        if (val) lua_chon[key] = val;
      });
      if (Object.keys(lua_chon).length < 2) {
        return toast('Câu trắc nghiệm cần ít nhất 2 phương án trả lời.', 'warning');
      }
      dap_an = document.querySelector('input[name="correct-answer"]:checked')?.value || 'A';
      if (!lua_chon[dap_an]) {
        return toast(`Phương án đúng (${dap_an}) đang bị bỏ trống.`, 'warning');
      }
    } else {
      dap_an = $('essay-guidance').value.trim();
    }

    const btn = $('add-question');
    setBusy(btn, true, 'Đang lưu...');
    try {
      const res = await api('/api/cau-hoi', {
        method: 'POST',
        body: JSON.stringify({
          ma_mon_hoc: state.selectedCourse,
          noi_dung,
          chuong,
          bloom,
          clo,
          loai_cau: state.questionType,
          lua_chon,
          dap_an,
        }),
      });

      if (res.trang_thai === 'TRUNG_HASH') {
        toast('Câu hỏi trùng khớp 100% với dữ liệu đã có (SHA-256).', 'warning');
      } else {
        toast(`Đã lưu câu hỏi vào ngân hàng (#${res.ma_cau_hoi ?? 'OK'}).`, 'success');
        clearManualDraft();
        await refreshCatalog(state.selectedCourse);
      }
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setBusy(btn, false);
    }
  }

  function clearManualDraft() {
    $('question-content').value = '';
    $('question-counter').textContent = '0 / 2.000';
    document.querySelectorAll('.answer-input').forEach((i) => (i.value = ''));
    const radioA = document.querySelector('input[name="correct-answer"][value="A"]');
    if (radioA) radioA.checked = true;
    $('essay-guidance').value = '';
    renderStsEmpty();
  }

  /* ========================================================================
     4. MODULE 01 — IMPORT EXCEL / WORD
     ======================================================================== */
  function setImportFile(file) {
    if (!file) return;
    const ext = file.name.split('.').pop()?.toLowerCase();
    if (!['xlsx', 'docx'].includes(ext)) {
      toast('Chỉ hỗ trợ file .xlsx hoặc .docx.', 'error');
      return;
    }
    state.importFile = file;
    $('selected-file').textContent = `${file.name} (${(file.size / 1024).toFixed(1)} KB)`;
  }

  function renderImportPreview() {
    const items = state.importItems;
    const counts = { ALL: items.length, MOI: 0, NGHI_TRUNG: 0, TRUNG: 0 };
    items.forEach((it) => {
      const st = it.kiem_tra_sts?.ket_luan || 'MOI';
      if (counts[st] !== undefined) counts[st] += 1;
    });

    $('preview-total').textContent = `${items.length} câu`;
    $('preview-summary').innerHTML = `
      <span class="summary-item"><strong>${counts.MOI}</strong> Mới</span>
      <span class="summary-item"><strong>${counts.NGHI_TRUNG}</strong> Nghi trùng</span>
      <span class="summary-item"><strong>${counts.TRUNG}</strong> Trùng</span>
      <span class="summary-item">Đang chọn: <strong>${items.filter((x) => x._selected).length}</strong></span>`;

    const filters = [
      ['ALL', `Tất cả (${counts.ALL})`],
      ['MOI', `Mới (${counts.MOI})`],
      ['NGHI_TRUNG', `Nghi trùng (${counts.NGHI_TRUNG})`],
      ['TRUNG', `Trùng (${counts.TRUNG})`],
    ];
    $('import-filters').innerHTML = filters
      .map(
        ([key, label]) =>
          `<button class="filter-button ${state.importFilter === key ? 'is-active' : ''}" type="button" data-filter="${key}">${label}</button>`
      )
      .join('');

    const visible = items.filter((it) => {
      const st = it.kiem_tra_sts?.ket_luan || 'MOI';
      return state.importFilter === 'ALL' || st === state.importFilter;
    });

    $('import-table-body').innerHTML = visible
      .map((it) => {
        const c = it.cau_hoi || {};
        const st = it.kiem_tra_sts?.ket_luan || 'MOI';
        const b = stsBadgeMeta(st);
        const score = it.kiem_tra_sts
          ? `${(Number(it.kiem_tra_sts.diem_cao_nhat || 0) * 100).toFixed(0)}%`
          : '—';
        const meta = [
          c.chuong ? `Ch.${c.chuong}` : '',
          c.bloom ? `B${c.bloom}` : '',
          c.clo || '',
        ]
          .filter(Boolean)
          .join(' · ');

        return `
          <tr data-idx="${it._idx}" class="${it._selected ? 'is-selected' : ''}">
            <td><input type="checkbox" data-check="${it._idx}" ${it._selected ? 'checked' : ''} /></td>
            <td>${it.thu_tu}</td>
            <td class="summary-cell">${esc(c.noi_dung || '')}</td>
            <td><span class="type-label">${esc((c.loai_cau || 'ESSAY').toUpperCase())}</span></td>
            <td class="meta-cell">${esc(meta || 'Theo mặc định')}</td>
            <td><span class="status-badge ${b.cls}">${b.label} ${score}</span></td>
          </tr>`;
      })
      .join('');

    $('import-preview').classList.remove('is-hidden');
  }

  async function handleReadImport() {
    if (!state.importFile) return toast('Vui lòng chọn file .xlsx hoặc .docx trước.', 'warning');
    if (!state.selectedCourse) return toast('Vui lòng chọn học phần.', 'warning');

    const btn = $('read-import');
    setBusy(btn, true, 'Đang đọc & quét STS...');
    try {
      const form = new FormData();
      form.append('file', state.importFile);
      form.append('ma_mon_hoc', state.selectedCourse);
      form.append('kiem_tra_sts', 'true');

      const res = await api('/api/cau-hoi/import/xem-truoc', { method: 'POST', body: form });
      state.importItems = (res.danh_sach || []).map((item, idx) => ({
        ...item,
        _idx: idx,
        _selected: (item.kiem_tra_sts?.ket_luan || 'MOI') === 'MOI',
      }));
      state.importFilter = 'ALL';
      renderImportPreview();

      if ((res.loi_doc_file || []).length) {
        toast(`Đọc được ${res.tong_doc_duoc} câu (${res.loi_doc_file.length} dòng cảnh báo).`, 'warning');
      } else {
        toast(`Đã đọc và quét STS cho ${res.tong_doc_duoc} câu hỏi.`, 'success');
      }
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setBusy(btn, false);
    }
  }

  async function handleSaveImport() {
    const selected = state.importItems.filter((it) => it._selected).map((it) => it.cau_hoi);
    if (!selected.length) return toast('Chưa chọn câu hỏi nào để lưu.', 'warning');

    const btn = $('save-import');
    setBusy(btn, true, 'Đang lưu vào kho...');
    try {
      const res = await api('/api/cau-hoi/import/luu', {
        method: 'POST',
        body: JSON.stringify({
          ma_mon_hoc: state.selectedCourse,
          chuong_mac_dinh: $('default-chapter').value.trim() || null,
          bloom_mac_dinh: $('default-bloom').value || null,
          clo_mac_dinh: $('default-clo').value || '',
          danh_sach: selected,
        }),
      });

      const saved = res.da_luu ?? res.thanh_cong ?? selected.length;
      const skipped = res.trung_hash ?? res.bo_qua ?? 0;
      toast(`Đã lưu ${saved} câu hỏi${skipped ? ` (bỏ qua ${skipped} câu trùng hash)` : ''}.`, 'success');
      await refreshCatalog(state.selectedCourse);
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setBusy(btn, false);
    }
  }

  /* ========================================================================
     5. MODULE 02 — TÌM KIẾM NGỮ NGHĨA (STR)
     ======================================================================== */
  function strBadgeMeta(code) {
    if (code === 'RAT_LIEN_QUAN') return { cls: 'status-new', label: 'RẤT LIÊN QUAN' };
    if (code === 'LIEN_QUAN') return { cls: 'status-info', label: 'LIÊN QUAN' };
    return { cls: 'status-muted', label: 'ÍT LIÊN QUAN' };
  }

  function renderSearchEmpty() {
    $('search-result-meta').textContent = 'Chưa tìm';
    $('search-results').innerHTML = `
      <div class="empty-state">
        <div class="empty-icon" aria-hidden="true">
          <svg viewBox="0 0 20 20" fill="none">
            <circle cx="9" cy="9" r="5.5" stroke="currentColor" stroke-width="1.7"/>
            <path d="M13.5 13.5L17 17" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>
          </svg>
        </div>
        <h3>Bắt đầu tra cứu câu hỏi</h3>
        <p>Nhập từ khóa hoặc mô tả câu hỏi ở bên trái rồi bấm <strong>Tìm kiếm</strong> để xếp hạng ngữ nghĩa theo Bloom và CLO.</p>
        <div class="search-hint">
          <div class="hint-row"><span class="hint-key">Từ khóa</span><span>Tìm theo ngữ nghĩa nội dung, chủ đề hoặc thuật toán.</span></div>
          <div class="hint-row"><span class="hint-key">Bộ lọc</span><span>Lọc cứng theo Chương / Loại câu và ưu tiên Bloom / CLO.</span></div>
          <div class="hint-row"><span class="hint-key">Kết quả</span><span>Bấm <em>Xem đầy đủ</em> trên từng thẻ để đọc trọn câu và điểm chi tiết.</span></div>
        </div>
      </div>`;
  }

  function renderSearchResults(data) {
    const items = data.ket_qua || [];
    const showCourse = !data.ma_mon_hoc;
    $('search-result-meta').textContent = `${items.length} / ${data.tong_ung_vien_loc_tho ?? items.length} ứng viên`;

    if (!items.length) {
      $('search-results').innerHTML = `
        <div class="empty-state">
          <h3>Không tìm thấy câu hỏi phù hợp</h3>
          <p>Thử đổi từ khóa ngắn gọn hơn, nới lỏng bộ lọc Chương / Loại câu hoặc bật tìm trên tất cả học phần.</p>
        </div>`;
      return;
    }

    $('search-results').innerHTML = `
      <div class="search-results-list">
        ${items
          .map((item) => {
            const b = strBadgeMeta(item.muc_lien_quan);
            const tags = [
              `<span class="tag tag-type">${esc(item.loai_cau)}</span>`,
              showCourse ? `<span class="tag">${esc(item.ten_mon_hoc || item.ma_mon_hoc)}</span>` : '',
              item.ten_chuong ? `<span class="tag">${esc(item.ten_chuong)}</span>` : '',
              item.ten_muc_do ? `<span class="tag">${esc(item.ten_muc_do)}</span>` : '',
              item.clo ? `<span class="tag">${esc(item.clo)}</span>` : '',
            ]
              .filter(Boolean)
              .join('');

            const cosPct = (Number(item.diem_cosine || 0) * 100).toFixed(1);
            return `
              <article class="result-card">
                <div class="result-card-top">
                  <span class="similar-code">${esc(item.ma_hien_thi)}</span>
                  <div class="result-score-group">
                    <span class="similar-score">${item.phan_tram_lien_quan}%</span>
                    <span class="status-badge ${b.cls}">${b.label}</span>
                  </div>
                </div>
                <div class="result-tags">${tags}</div>
                <p class="result-question">${esc(item.noi_dung)}</p>
                <button class="result-toggle" type="button">Xem đầy đủ</button>
                <div class="result-detail is-hidden">
                  <span>Ngữ nghĩa: <strong>${cosPct}%</strong></span>
                  <span>Bloom: <strong>${item.match_bloom ? 'Khớp' : '—'}</strong></span>
                  <span>CLO: <strong>${item.match_clo ? 'Khớp' : '—'}</strong></span>
                </div>
              </article>`;
          })
          .join('')}
      </div>`;
  }

  async function handleSearch(e) {
    e?.preventDefault();
    const noi_dung = $('search-keyword').value.trim();
    if (!noi_dung) {
      toast('Vui lòng nhập từ khóa hoặc mô tả cần tìm.', 'warning');
      $('search-keyword').focus();
      return;
    }

    const allCourses = $('search-all-courses')?.checked;
    const payload = {
      noi_dung,
      ma_mon_hoc: allCourses ? null : state.selectedCourse || null,
      top_k: 15,
      ma_chuong: $('search-chapter').value ? Number($('search-chapter').value) : null,
      bloom: $('search-bloom').value ? Number($('search-bloom').value) : null,
      clo: $('search-clo').value || null,
      loai_cau: $('search-type').value || null,
    };

    const btn = $('run-search');
    setBusy(btn, true, 'Đang tìm...');
    $('search-results').innerHTML = `
      <div class="sts-loading" aria-busy="true">
        <div class="skeleton wide"></div>
        <div class="skeleton medium"></div>
        <div class="skeleton"></div>
      </div>`;

    try {
      const res = await api('/api/tim-kiem', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      renderSearchResults(res);
    } catch (err) {
      renderSearchEmpty();
      toast(err.message, 'error');
    } finally {
      setBusy(btn, false);
    }
  }

  /* ========================================================================
     6. MODAL THÊM HỌC PHẦN MỚI
     ======================================================================== */
  function toggleCourseModal(open) {
    const modal = $('add-course-modal');
    if (!modal) return;
    modal.classList.toggle('is-hidden', !open);
    if (open) {
      $('add-course-form')?.reset();
      $('new-course-code')?.focus();
    }
  }

  async function handleCreateCourse(e) {
    e.preventDefault();
    const ma_mon_hoc = $('new-course-code').value.trim().toUpperCase();
    const ten_mon_hoc = $('new-course-name').value.trim();
    const mo_ta = $('new-course-desc').value.trim();
    if (!ma_mon_hoc || !ten_mon_hoc) return;

    const btn = $('submit-add-course');
    setBusy(btn, true, 'Đang lưu...');
    try {
      const created = await api('/api/mon-hoc', {
        method: 'POST',
        body: JSON.stringify({ ma_mon_hoc, ten_mon_hoc, mo_ta }),
      });
      toggleCourseModal(false);
      await refreshCatalog(created.ma_mon_hoc);
      toast(`Đã thêm học phần ${created.ma_mon_hoc}.`, 'success');
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setBusy(btn, false);
    }
  }

  /* ========================================================================
     7. GẮN SỰ KIỆN & KHỞI ĐỘNG
     ======================================================================== */
  function bindEvents() {
    // Chuyển module Nhập liệu / Tìm kiếm
    document.querySelectorAll('.module-tab[data-module]').forEach((btn) => {
      btn.addEventListener('click', () => switchModule(btn.dataset.module));
    });

    // Chuyển tab Nhập thủ công / Import
    document.querySelectorAll('.source-tab').forEach((tab) => {
      tab.addEventListener('click', () => {
        const src = tab.dataset.source;
        document.querySelectorAll('.source-tab').forEach((t) => {
          const on = t.dataset.source === src;
          t.classList.toggle('is-active', on);
          t.setAttribute('aria-selected', String(on));
        });
        $('manual-pane').classList.toggle('is-hidden', src !== 'manual');
        $('import-pane').classList.toggle('is-hidden', src !== 'import');
      });
    });

    // Combobox học phần
    $('course-trigger')?.addEventListener('click', () => togglePopover());
    $('course-search')?.addEventListener('input', (e) => renderCourseList(e.target.value));
    $('course-list')?.addEventListener('click', (e) => {
      const opt = e.target.closest('.course-option');
      if (!opt) return;
      state.selectedCourse = opt.dataset.code;
      updateCourseHeader();
      renderCourseList('');
      togglePopover(false);
    });
    document.addEventListener('click', (e) => {
      if (!e.target.closest('#course-combobox')) togglePopover(false);
    });

    // Modal thêm học phần
    $('open-add-course')?.addEventListener('click', () => {
      togglePopover(false);
      toggleCourseModal(true);
    });
    $('close-add-course')?.addEventListener('click', () => toggleCourseModal(false));
    $('cancel-add-course')?.addEventListener('click', () => toggleCourseModal(false));
    $('add-course-form')?.addEventListener('submit', handleCreateCourse);

    // Form nhập thủ công & STS
    document.querySelectorAll('#question-type .segment').forEach((btn) => {
      btn.addEventListener('click', () => setQuestionType(btn.dataset.type));
    });
    $('question-content')?.addEventListener('input', (e) => {
      $('question-counter').textContent = `${e.target.value.length.toLocaleString('vi-VN')} / 2.000`;
    });
    $('clear-draft')?.addEventListener('click', clearManualDraft);
    $('check-duplicate')?.addEventListener('click', handleCheckDuplicate);
    $('add-question')?.addEventListener('click', handleAddQuestion);

    // Import file
    const dropzone = $('dropzone');
    const fileInput = $('file-input');
    $('browse-file')?.addEventListener('click', (e) => {
      e.stopPropagation();
      fileInput.click();
    });
    dropzone?.addEventListener('click', () => fileInput.click());
    dropzone?.addEventListener('dragover', (e) => {
      e.preventDefault();
      dropzone.classList.add('is-dragover');
    });
    dropzone?.addEventListener('dragleave', () => dropzone.classList.remove('is-dragover'));
    dropzone?.addEventListener('drop', (e) => {
      e.preventDefault();
      dropzone.classList.remove('is-dragover');
      setImportFile(e.dataTransfer.files[0]);
    });
    fileInput?.addEventListener('change', (e) => setImportFile(e.target.files[0]));
    $('read-import')?.addEventListener('click', handleReadImport);
    $('save-import')?.addEventListener('click', handleSaveImport);
    $('select-new')?.addEventListener('click', () => {
      state.importItems.forEach((it) => {
        it._selected = (it.kiem_tra_sts?.ket_luan || 'MOI') === 'MOI';
      });
      renderImportPreview();
    });
    $('import-filters')?.addEventListener('click', (e) => {
      const btn = e.target.closest('.filter-button');
      if (!btn) return;
      state.importFilter = btn.dataset.filter;
      renderImportPreview();
    });
    $('import-table-body')?.addEventListener('click', (e) => {
      const row = e.target.closest('tr[data-idx]');
      if (!row) return;
      const item = state.importItems[Number(row.dataset.idx)];
      if (!item) return;
      item._selected = e.target.matches('input[type="checkbox"]')
        ? e.target.checked
        : !item._selected;
      renderImportPreview();
    });

    // Tìm kiếm STR
    $('search-form')?.addEventListener('submit', handleSearch);
    if (!$('search-form')) {
      $('run-search')?.addEventListener('click', handleSearch);
    }
    $('search-all-courses')?.addEventListener('change', renderChapterOptions);
    $('reset-search')?.addEventListener('click', () => {
      $('search-form')?.reset();
      renderChapterOptions();
      renderSearchEmpty();
    });
    $('search-results')?.addEventListener('click', (e) => {
      const btn = e.target.closest('.result-toggle');
      if (!btn) return;
      const card = btn.closest('.result-card');
      const open = card.classList.toggle('is-open');
      card.querySelector('.result-detail')?.classList.toggle('is-hidden', !open);
      btn.textContent = open ? 'Thu gọn' : 'Xem đầy đủ';
    });
  }

  async function init() {
    bindEvents();
    renderStsEmpty();
    renderSearchEmpty();

    try {
      await api('/api/health');
      setStatus(true, 'API đã kết nối');
      await refreshCatalog();
    } catch {
      setStatus(false, 'Chưa kết nối API');
      toast('Chưa kết nối được FastAPI (http://127.0.0.1:8000). Hãy bật uvicorn.', 'error');
    }
  }

  document.addEventListener('DOMContentLoaded', init);
})();