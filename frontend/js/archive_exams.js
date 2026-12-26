(() => {
  'use strict';

  const {
    $, esc, OPTS, parseNullableInt, formatVnDateTime, state, api, downloadFile, toast, setBusy,
    onCatalogChange, currentCourseObj, switchView, examUi, applyExamMatrix,
  } = window.SQB;

  const MAX_SHUFFLE_TRIES = 20;
  const FIXED_OPT_RE = new RegExp(
    '\\b('
      + 'tat ca(?: cac)? (?:phuong an|dap an|phat bieu|nhan dinh|menh de|cau|y|deu|tren|dung|sai)'
      + '|ca [a-d](?:,\\s*[a-d])*\\s+va\\s+[a-d]'
      + '|[a-d]\\s*(?:va|,)\\s*[a-d]\\s+deu\\s+(?:dung|sai)'
      + '|ca (?:2|3|hai|ba) (?:phuong an|dap an|phat bieu|nhan dinh|menh de|cau|y)'
      + '|cac (?:phuong an|dap an|phat bieu|nhan dinh|menh de|cau|y) tren'
      + '|khong (?:co )?(?:phuong an|dap an|phat bieu|nhan dinh|menh de|cau|y) nao'
      + '|khong co (?:phuong an|dap an)'
      + '|(?:all|none) of the above'
      + '|both [a-d] and [a-d]'
      + ')\\b',
    'i'
  );
  const ANS_PREFIX_RE = /^(?:dap\s*an(?:\s*dung)?|phuong\s*an(?:\s*dung)?|lua\s*chon|cau|chon|answer|correct(?:\s*answer)?|key)\s*[:=\-]?\s*/i;
  const ANS_LETTER_RE = /^\(?([A-D])\)?(?:$|\s*[.):\-]\s*.*)$/i;
  const NUM_TO_OPT = { 1: 'A', 2: 'B', 3: 'C', 4: 'D' };

  let currentSaved = null;
  let savedList = [];
  let showAnswers = false;
  let previewBusy = false;
  let savedVariantCount = 3;
  let shuffledState = null;
  let activeSavedVariant = 'goc';
  let savedDetailStale = false;
  let lastCourse = null;
  let listReqId = 0;
  let detailReqId = 0;

  const isExamsVisible = () =>
    state.activeView === 'archive' && !$('archive-exams')?.classList.contains('is-hidden');

  function resetSavedShuffle() {
    shuffledState = null;
    activeSavedVariant = 'goc';
  }

  function stripAccentLower(text) {
    return String(text || '')
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .replace(/[đĐ]/g, 'd')
      .toLowerCase()
      .replace(/\s+/g, ' ')
      .trim();
  }

  function canShuffleOptions(luaChon) {
    return !OPTS.some((k) => FIXED_OPT_RE.test(stripAccentLower(luaChon[k])));
  }

  function normalizeMcqAnswer(raw, luaChon) {
    const clean = String(raw || '').trim();
    if (!clean) return '';
    const upper = clean.toUpperCase();
    if (OPTS.includes(upper)) return upper;

    const noAccent = stripAccentLower(clean);
    const trimmed = noAccent.replace(ANS_PREFIX_RE, '').trim();
    const letterMatch = trimmed.match(ANS_LETTER_RE);
    if (letterMatch) return letterMatch[1].toUpperCase();

    const matchedByText = OPTS.filter((k) => stripAccentLower(luaChon[k]) === noAccent);
    if (matchedByText.length === 1) return matchedByText[0];
    if (trimmed !== noAccent) {
      const matchedShort = OPTS.filter((k) => stripAccentLower(luaChon[k]) === trimmed);
      if (matchedShort.length === 1) return matchedShort[0];
    }
    if (NUM_TO_OPT[trimmed]) return NUM_TO_OPT[trimmed];
    return upper;
  }

  function normalizeSavedQuestion(q, idx) {
    const rawDa = q?.dap_an && typeof q.dap_an === 'object' ? q.dap_an : {};
    const loaiCau = String(q?.loai_cau || rawDa.loai_cau || 'ESSAY').trim().toUpperCase();
    const rawLc = q?.lua_chon && typeof q.lua_chon === 'object'
      ? q.lua_chon
      : rawDa.lua_chon && typeof rawDa.lua_chon === 'object' ? rawDa.lua_chon : {};
    const luaChon = loaiCau === 'MCQ'
      ? Object.fromEntries(OPTS.map((k) => [k, String(rawLc[k] || '').trim()]))
      : {};
    const rawAns = String(q?.dap_an_dung ?? rawDa.dap_an_dung ?? '').trim();
    const dapAnDung = loaiCau === 'MCQ' ? normalizeMcqAnswer(rawAns, luaChon) : rawAns;
    const maCauCha = parseNullableInt(q?.ma_cau_cha);
    const thuTuY = parseNullableInt(q?.thu_tu_y);
    let loaiNhom = String(q?.loai_nhom ?? rawDa.loai_nhom ?? '').trim().toUpperCase();
    if (maCauCha !== null && !loaiNhom) loaiNhom = loaiCau === 'MCQ' ? 'GROUP_MCQ' : 'GROUP_ESSAY';

    return {
      thu_tu: Number(q?.thu_tu) || idx + 1,
      ma_cau_hoi: Number(q?.ma_cau_hoi),
      ma_chuong: Number(q?.ma_chuong) || 0,
      thu_tu_chuong: Number(q?.thu_tu_chuong) || 0,
      ten_chuong: String(q?.ten_chuong || ''),
      ma_muc_do: Number(q?.ma_muc_do) || 1,
      ten_muc_do: String(q?.ten_muc_do || ''),
      clo: String(q?.clo || rawDa.clo || ''),
      loai_cau: loaiCau,
      noi_dung: String(q?.noi_dung || ''),
      lua_chon: luaChon,
      dap_an_dung: dapAnDung,
      dap_an: { ...rawDa, lua_chon: luaChon, dap_an_dung: dapAnDung },
      diem: Number(q?.diem) || 0,
      ma_cau_cha: maCauCha,
      thu_tu_y: thuTuY,
      noi_dung_cha: String(q?.noi_dung_cha ?? rawDa.noi_dung_cha ?? '').trim(),
      loai_nhom: loaiNhom,
      kieu_hien_thi: String(q?.kieu_hien_thi ?? rawDa.kieu_hien_thi ?? '').trim().toLowerCase(),
    };
  }

  function groupExamBlocks(list) {
    const groupMap = new Map();
    const order = [];
    for (const q of list) {
      if (q.ma_cau_cha === null) {
        order.push({ isGroup: false, item: q });
      } else {
        if (!groupMap.has(q.ma_cau_cha)) {
          groupMap.set(q.ma_cau_cha, []);
          order.push({ isGroup: true, parentId: q.ma_cau_cha });
        }
        groupMap.get(q.ma_cau_cha).push(q);
      }
    }
    return order.map((entry) => {
      if (!entry.isGroup) return [entry.item];
      return groupMap.get(entry.parentId).slice().sort((a, b) => (
        ((a.thu_tu_y || 0) - (b.thu_tu_y || 0))
        || ((a.thu_tu || 0) - (b.thu_tu || 0))
        || ((a.ma_cau_hoi || 0) - (b.ma_cau_hoi || 0))
      ));
    });
  }

  function fisherYates(items) {
    const arr = items.slice();
    for (let i = arr.length - 1; i > 0; i -= 1) {
      const j = Math.floor(Math.random() * (i + 1));
      [arr[i], arr[j]] = [arr[j], arr[i]];
    }
    return arr;
  }

  function buildOneVariant(mcqBlocks, essayBlocks) {
    const flat = [...fisherYates(mcqBlocks), ...fisherYates(essayBlocks)].flat();
    const cacCauMoi = [];
    const sigParts = [];

    flat.forEach((cau, idx) => {
      let lcMoi = { ...cau.lua_chon };
      let daMoi = cau.dap_an_dung;

      if (
        cau.loai_cau === 'MCQ'
        && OPTS.includes(daMoi)
        && OPTS.every((k) => Boolean(lcMoi[k]))
        && canShuffleOptions(lcMoi)
      ) {
        const order = fisherYates(OPTS);
        lcMoi = {};
        OPTS.forEach((newKey, i) => {
          lcMoi[newKey] = cau.lua_chon[order[i]];
        });
        daMoi = OPTS[order.indexOf(daMoi)];
      }

      cacCauMoi.push({
        ...cau,
        thu_tu: idx + 1,
        lua_chon: lcMoi,
        dap_an_dung: daMoi,
        dap_an: { ...cau.dap_an, lua_chon: lcMoi, dap_an_dung: daMoi },
      });
      sigParts.push(`${cau.ma_cau_hoi}:${OPTS.map((k) => lcMoi[k] || '').join('|')}`);
    });

    return { cac_cau: cacCauMoi, signature: sigParts.join('||') };
  }

  function buildShuffledState(rawQuestions, soMa) {
    const deGoc = rawQuestions.map((q, idx) => normalizeSavedQuestion(q, idx));
    const mcqBlocks = groupExamBlocks(deGoc.filter((q) => q.loai_cau === 'MCQ'));
    const essayBlocks = groupExamBlocks(deGoc.filter((q) => q.loai_cau !== 'MCQ'));
    const seen = new Set();
    const cacMaDe = [];

    for (let i = 0; i < soMa; i += 1) {
      const maDe = String(101 + i);
      let chosen = null;
      for (let t = 0; t < MAX_SHUFFLE_TRIES; t += 1) {
        const candidate = buildOneVariant(mcqBlocks, essayBlocks);
        chosen = candidate;
        if (!seen.has(candidate.signature)) break;
      }
      if (chosen) {
        seen.add(chosen.signature);
        cacMaDe.push({ ma_de: maDe, cac_cau: chosen.cac_cau });
      }
    }
    return { deGoc, cacMaDe };
  }

  function renderEmptySavedPreview() {
    $('saved-exam-meta').textContent = 'Chưa chọn đề';
    $('saved-exam-preview').innerHTML = `
      <div class="empty-box">
        <p>Chọn nút <b>Mở xem</b> ở một đề thi bên trái để xem chi tiết nội dung, trộn xem trước mã đề, bật/tắt đáp án hoặc xuất file Word / bộ mã đề ZIP.</p>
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
          const savedAt = formatVnDateTime(d.ngay_tao);
          const timeHtml = savedAt ? `<span class="muted small-text saved-exam-time">${esc(savedAt)}</span>` : '';
          return `
            <div class="item-card saved-exam-card ${isSelected ? 'is-selected' : ''}">
              <div class="saved-exam-head">
                <b>${esc(d.tieu_de)}</b>
                ${timeHtml}
              </div>
              <div class="muted small-text">${esc(d.ma_de_thi)} · ${esc(d.tong_so_cau)} câu · ${esc(d.thoi_gian_lam_bai)} phút</div>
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

    const rawQuestions = Array.isArray(currentSaved.cac_cau) ? currentSaved.cac_cau : [];
    let questions = rawQuestions;
    if (shuffledState) {
      if (activeSavedVariant !== 'goc') {
        const found = shuffledState.cacMaDe.find((v) => v.ma_de === activeSavedVariant);
        questions = found ? found.cac_cau : shuffledState.deGoc;
      } else {
        questions = shuffledState.deGoc;
      }
    }

    const displayModel = examUi.buildExamDisplayModel(questions);
    const leafCount = Number(currentSaved.tong_so_cau ?? displayModel.totalLeafItems) || displayModel.totalLeafItems;
    const countLabel = examUi.formatQuestionCount(displayModel.totalDisplayedQuestions, leafCount);
    const savedAt = formatVnDateTime(currentSaved.ngay_tao);
    $('saved-exam-meta').textContent = `${savedAt ? `Lưu lúc ${savedAt} · ` : ''}Mã: ${currentSaved.ma_de_thi}`;

    const isEmpty = !rawQuestions.length;
    const expDis = isEmpty || previewBusy ? 'disabled' : '';
    const sheetHtml = isEmpty
      ? '<div class="empty-box">Đề thi này chưa có câu hỏi nào để xem trước hoặc xuất file.</div>'
      : `<div class="exam-sheet">${examUi.renderExamSectionsHtml(displayModel, showAnswers)}</div>`;

    const chipBarHtml = shuffledState?.cacMaDe?.length
      ? `
        <div class="btn-group wrap">
          <button class="chip ${activeSavedVariant === 'goc' ? 'is-active' : ''}" type="button" data-saved-var="goc">Đề gốc</button>
          ${shuffledState.cacMaDe.map((v) => `<button class="chip ${activeSavedVariant === v.ma_de ? 'is-active' : ''}" type="button" data-saved-var="${esc(v.ma_de)}">Mã ${esc(v.ma_de)}</button>`).join('')}
        </div>`
      : '';

    const zipLabel = shuffledState
      ? `Tải bộ ${shuffledState.cacMaDe.length} mã (.zip)`
      : 'Tải bộ mã đề (.zip)';

    box.innerHTML = `
      <div class="stats-strip">
        <div><b>${esc(currentSaved.tieu_de)}</b> (${esc(currentSaved.ma_mon_hoc)}) · ${esc(countLabel)} · ${esc(currentSaved.thoi_gian_lam_bai)} phút</div>
      </div>
      <div class="row-between wrap">
        <div class="saved-toolbar-left wrap">
          <span class="badge badge-ok">Đề đã lưu</span>
          <label class="saved-var-ctrl" for="saved-variants">
            <span class="small-text muted">Số mã đề</span>
            <input id="saved-variants" class="ctrl ctrl-sm ctrl-narrow" type="number" min="1" max="20" value="${esc(savedVariantCount)}" ${expDis} />
          </label>
          <button id="btn-shuffle-saved" class="btn btn-outline btn-sm" type="button" ${expDis}>Trộn xem trước</button>
        </div>
        <label class="check-row"><input id="saved-chk-show-ans" type="checkbox" ${showAnswers ? 'checked' : ''} /> <span>Hiện đáp án</span></label>
      </div>
      ${chipBarHtml}
      ${sheetHtml}
      <div class="actions actions-end wrap">
        <div class="actions-right wrap">
          <button class="btn btn-outline" type="button" data-saved-exp="de" ${expDis}>Tải Đề (.docx)</button>
          <button class="btn btn-outline" type="button" data-saved-exp="dap_an" ${expDis}>Tải Đáp án (.docx)</button>
          <button class="btn btn-outline" type="button" data-saved-exp="zip" ${expDis}>${esc(zipLabel)}</button>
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
      savedDetailStale = false;
      resetSavedShuffle();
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
        savedDetailStale = false;
        resetSavedShuffle();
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

  async function handleOpenExam(examId, btn = null) {
    if (btn?.disabled || previewBusy) return;
    const targetCourse = state.selectedCourse;
    const reqId = ++detailReqId;
    savedDetailStale = false;
    previewBusy = true;
    if (btn) setBusy(btn, true, 'Đang mở...');
    else if (currentSaved) renderSavedPreview();
    try {
      const detail = await api(`/api/de-thi/${encodeURIComponent(examId)}`);
      if (reqId !== detailReqId || state.selectedCourse !== targetCourse) return;
      currentSaved = detail;
      resetSavedShuffle();
      previewBusy = false;
      renderSavedList();
      renderSavedPreview();
    } catch (err) {
      if (reqId === detailReqId && currentSaved?.ma_de_thi === examId) savedDetailStale = true;
      toast(err.message, 'err');
    } finally {
      previewBusy = false;
      if (btn) setBusy(btn, false);
      else if (currentSaved) renderSavedPreview();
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
        savedDetailStale = false;
        resetSavedShuffle();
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

  function handleShuffleSaved() {
    if (previewBusy || !currentSaved) return;
    const rawQuestions = Array.isArray(currentSaved.cac_cau) ? currentSaved.cac_cau : [];
    if (!rawQuestions.length) {
      return toast('Đề thi chưa có câu hỏi nào để trộn mã đề.', 'err');
    }
    const varInput = $('saved-variants');
    savedVariantCount = examUi.normalizeVariantCount(varInput ? varInput.value : savedVariantCount, 3);
    shuffledState = buildShuffledState(rawQuestions, savedVariantCount);
    activeSavedVariant = shuffledState.cacMaDe[0]?.ma_de || 'goc';
    renderSavedPreview();
    toast(
      `Đã trộn xem trước ${shuffledState.cacMaDe.length} mã đề (101${shuffledState.cacMaDe.length > 1 ? `–${100 + shuffledState.cacMaDe.length}` : ''}).`,
      'ok'
    );
  }

  async function handleExportSaved(loai, btn) {
    if (previewBusy || !currentSaved) return;
    if (!(currentSaved.cac_cau || []).length) {
      return toast('Đề thi chưa có câu hỏi nào để xuất file.', 'err');
    }
    const varInput = $('saved-variants');
    const soMa = examUi.normalizeVariantCount(varInput ? varInput.value : savedVariantCount, 3);
    savedVariantCount = soMa;
    if (shuffledState && shuffledState.cacMaDe.length !== soMa) {
      resetSavedShuffle();
    }
    if (varInput) {
      varInput.value = String(soMa);
      varInput.disabled = true;
    }

    previewBusy = true;
    setBusy(btn, true, 'Đang xuất...');
    try {
      if (shuffledState) {
        const isVar = activeSavedVariant !== 'goc';
        const found = isVar
          ? shuffledState.cacMaDe.find((v) => v.ma_de === activeSavedVariant)
          : null;
        const tenMon = currentSaved.ten_mon_hoc || currentCourseObj()?.ten_mon_hoc || '';
        await downloadFile(
          '/api/de-thi/xuat-truoc',
          {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              loai,
              tieu_de: currentSaved.tieu_de,
              ma_mon_hoc: currentSaved.ma_mon_hoc,
              ten_mon_hoc: tenMon,
              thoi_gian_lam_bai: currentSaved.thoi_gian_lam_bai,
              ma_de: found ? found.ma_de : '',
              cac_cau: found ? found.cac_cau : shuffledState.deGoc,
              cac_ma_de: shuffledState.cacMaDe,
            }),
          },
          `${currentSaved.ma_de_thi}.${loai === 'zip' ? 'zip' : 'docx'}`
        );
      } else {
        const q = new URLSearchParams({ loai, so_ma_de: String(soMa) });
        await downloadFile(
          `/api/de-thi/${encodeURIComponent(currentSaved.ma_de_thi)}/xuat?${q}`,
          {},
          `${currentSaved.ma_de_thi}.${loai === 'zip' ? 'zip' : 'docx'}`
        );
      }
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
        savedDetailStale = false;
        resetSavedShuffle();
        renderEmptySavedPreview();
        loadSavedExams();
      }
    });

    window.addEventListener('sqb:question-mutated', () => {
      resetSavedShuffle();
      if (!currentSaved?.ma_de_thi) return;
      savedDetailStale = true;
      if (isExamsVisible()) {
        handleOpenExam(currentSaved.ma_de_thi);
      } else {
        renderSavedPreview();
      }
    });

    document.addEventListener('sqb:exam-saved', () => loadSavedExams());
    document.addEventListener('sqb:archivetab', (e) => {
      if (e.detail?.tab === 'exams') {
        loadSavedExams();
        if (savedDetailStale && currentSaved?.ma_de_thi) {
          handleOpenExam(currentSaved.ma_de_thi);
        }
      }
    });
    document.addEventListener('sqb:view', (e) => {
      if (e.detail?.view === 'archive' && isExamsVisible() && savedDetailStale && currentSaved?.ma_de_thi) {
        handleOpenExam(currentSaved.ma_de_thi);
      }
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
      if (e.target.id === 'btn-shuffle-saved') return handleShuffleSaved();
      const varBtn = e.target.closest('[data-saved-var]');
      if (varBtn) {
        activeSavedVariant = varBtn.dataset.savedVar;
        return renderSavedPreview();
      }
      const expBtn = e.target.closest('[data-saved-exp]');
      if (expBtn && !expBtn.disabled) return handleExportSaved(expBtn.dataset.savedExp, expBtn);
    });

    $('saved-exam-preview').addEventListener('input', (e) => {
      if (e.target.id === 'saved-variants') {
        if (previewBusy) return;
        const raw = e.target.value;
        const trimmed = raw.trim();
        const n = trimmed ? Number(trimmed) : NaN;
        if (Number.isInteger(n) && n >= 1 && n <= 20) savedVariantCount = n;
        if (shuffledState && (!Number.isInteger(n) || n !== shuffledState.cacMaDe.length)) {
          resetSavedShuffle();
          renderSavedPreview();
          const nextInput = $('saved-variants');
          if (nextInput) {
            nextInput.value = raw;
            nextInput.focus();
            try { nextInput.setSelectionRange(raw.length, raw.length); } catch (_) {}
          }
        }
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
        const nextCount = examUi.normalizeVariantCount(e.target.value, 3);
        savedVariantCount = nextCount;
        e.target.value = String(nextCount);
        if (shuffledState && shuffledState.cacMaDe.length !== nextCount) {
          resetSavedShuffle();
          renderSavedPreview();
        }
      }
    });
  }

  document.addEventListener('DOMContentLoaded', initArchiveExams);
})();
