(() => {
  'use strict';

  const {
    $, esc, OPTS, CLOS, partLetter, parseOptionalWeight, formatQuestionTypeLabel, formatSimilarityPct,
    isAbortError, state, api, toast, setBusy, refreshCatalog, onCatalogChange, toggleSymbolPopover, closeSymbolPopover,
  } = window.SQB;

  const BLOOMS = [[1, 'Nhận biết'], [2, 'Thông hiểu'], [3, 'Vận dụng'], [4, 'Vận dụng cao']];
  const MAX_LEN = 5000;
  const MIN_CHILDREN = 1;
  const MAX_CHILDREN = 12;
  const AUTO_STS_DEBOUNCE_MS = 1200;
  const AUTO_STS_MIN_LEN = 20;
  const AUTO_STS_LOADING_TEXT = 'Đang kiểm tra trùng lặp...';
  const HAS_ALNUM_RE = /[\p{L}\p{N}]/u;

  const STATUS_META = {
    MOI: { cls: 'badge-ok', text: 'MỚI (An toàn)', short: 'Mới' },
    NGHI_TRUNG: { cls: 'badge-warn', text: 'NGHI TRÙNG (Cần xem kỹ)', short: 'Nghi trùng' },
    TRUNG: { cls: 'badge-err', text: 'TRÙNG LẶP', short: 'Trùng' },
  };
  const STATUS_RANK = { MOI: 1, NGHI_TRUNG: 2, TRUNG: 3 };

  const MODE_DEFAULTS = { kieu_hien_thi: '', isGroup: false, rows: 4, childPrefix: 'Câu con', helperNote: '', childrenTitle: '' };
  const MODE_CONFIG = {
    'MCQ:single': { loai_cau: 'MCQ', contentLabel: 'Nội dung câu hỏi', placeholder: 'Nhập nội dung câu hỏi trắc nghiệm...' },
    'MCQ:multi': {
      loai_cau: 'MCQ', rows: 6,
      contentLabel: 'Nội dung câu hỏi & các nhận định (giữ xuống dòng)',
      placeholder: 'Ví dụ (Type K hoặc Đúng/Sai):\nCho các nhận định sau:\nI. ...\nII. ...\nIII. ...\nIV. ...\nNhững nhận định nào ĐÚNG?',
      helperNote: 'Lưu như 1 câu MCQ bảo toàn xuống dòng (\\n); khi đảo mã đề chỉ đảo 4 phương án A–D và giữ cố định thứ tự nhận định I, II, III, IV.',
    },
    'MCQ:cluster': {
      loai_cau: 'GROUP_MCQ', isGroup: true,
      contentLabel: 'Đề dẫn / Ngữ liệu chung (Cha)',
      placeholder: 'Nhập đoạn ngữ liệu, đoạn mã hoặc tình huống dùng chung cho chùm câu trắc nghiệm...',
      helperNote: 'Xuất Word in tiêu đề "Dùng ngữ liệu sau cho các câu X–Y:" kèm các câu trắc nghiệm con liền khối.',
      childrenTitle: 'Danh sách câu trắc nghiệm con',
    },
    'ESSAY:single': { loai_cau: 'ESSAY', contentLabel: 'Nội dung câu hỏi', placeholder: 'Nhập nội dung câu hỏi tự luận (hỗ trợ xuống dòng cho đoạn code / ma trận)...' },
    'ESSAY:multi': {
      loai_cau: 'GROUP_ESSAY', isGroup: true, childPrefix: 'Ý',
      contentLabel: 'Đề dẫn chung của câu tự luận nhiều ý (Cha)',
      placeholder: 'Ví dụ: Cho mảng A = [5, 2, 9, 1]. Thực hiện các yêu cầu sau:',
      helperNote: 'Tự luận nhiều ý: xuất Word gộp dưới 1 số thứ tự Câu lớn, các ý con in thụt lề dạng a), b), c)...',
      childrenTitle: 'Danh sách các ý con (a, b, c...)',
    },
    'ESSAY:cluster': {
      loai_cau: 'GROUP_ESSAY', kieu_hien_thi: 'chum', isGroup: true,
      contentLabel: 'Ngữ liệu / Tình huống chung của chùm tự luận (Cha)',
      placeholder: 'Nhập bài toán / lược đồ / tình huống chung cho các câu tự luận độc lập...',
      helperNote: 'Tự luận chùm: xuất Word in "Dùng ngữ liệu sau cho các câu X–Y:" và đánh số Câu độc lập khớp giữa Đề và Đáp án.',
      childrenTitle: 'Danh sách câu tự luận con',
    },
  };

  const manualState = { baseType: 'MCQ', structure: 'single', nextChildUid: 1, children: [] };
  let importBlocks = [];
  let importFilter = 'ALL';
  let lastCourse = null;
  let manualChecking = false;
  let autoStsTimer = null;
  let autoStsAbortCtrl = null;
  let stsReqId = 0;
  let autoStsPrevMeta = 'Chưa kiểm tra';
  let autoStsLastActiveChildUid = null;
  const autoStsSigMap = new Map();

  /* ---- Pure helpers ---- */

  const getMode = () => ({ ...MODE_DEFAULTS, ...(MODE_CONFIG[`${manualState.baseType}:${manualState.structure}`] || MODE_CONFIG['MCQ:single']) });
  const formatChildLabel = (mode, idx) => (mode.childPrefix === 'Ý' ? `Ý ${partLetter(idx)})` : `${mode.childPrefix} ${idx + 1}`);
  const createEmptyChild = (uid) => ({
    uid, noi_dung: '', lua_chon: { A: '', B: '', C: '', D: '' },
    dap_an_mcq: 'A', dap_an_essay: '', bloom: 1, clo: '', trong_so: '', stsResult: null,
  });
  const fillDefaultChildren = () => {
    while (manualState.children.length < 2) manualState.children.push(createEmptyChild(manualState.nextChildUid++));
  };
  const getStsStatus = (item) => {
    const kl = item?.kiem_tra_sts?.ket_luan;
    return typeof kl === 'string' && Object.prototype.hasOwnProperty.call(STATUS_META, kl) ? kl : null;
  };
  const isBlockAllNew = (b) => b.childItems.length > 0 && b.childItems.every((c) => getStsStatus(c) === 'MOI');

  function getSingleMcqText(mode = getMode()) {
    if (mode.loai_cau !== 'MCQ') return '';
    const key = document.querySelector('input[name="q-correct"]:checked')?.value || 'A';
    return $(`opt-${key}`)?.value.trim() || '';
  }

  function getChildMcqText(child) {
    if (manualState.baseType !== 'MCQ') return '';
    return String(child?.lua_chon?.[child.dap_an_mcq || 'A'] || '').trim();
  }

  function extractAnswer(isMcq, rawOpts, dapAnMcq, dapAnEssay, prefix = '') {
    if (!isMcq) return { lua_chon: {}, dap_an: String(dapAnEssay || '').trim() };
    const lua_chon = {};
    for (const k of OPTS) {
      const val = String(rawOpts?.[k] || '').trim();
      if (!val) throw new Error(`${prefix}cần nhập đủ 4 phương án (đang thiếu ${k}).`);
      lua_chon[k] = val;
    }
    return { lua_chon, dap_an: dapAnMcq || 'A' };
  }

  function buildManualPayload() {
    if (!state.selectedCourse) throw new Error('Hãy chọn một học phần trước.');
    const mode = getMode();
    const noi_dung = $('q-content').value.trim();
    if (!noi_dung) throw new Error(mode.isGroup ? 'Đề dẫn / ngữ liệu chung (Cha) không được để trống.' : 'Nội dung câu hỏi không được để trống.');
    const chuong = $('q-chapter').value.trim();
    if (!chuong) throw new Error('Vui lòng nhập Chương / Chủ đề.');

    if (!mode.isGroup) {
      const rawOpts = Object.fromEntries(OPTS.map((k) => [k, $(`opt-${k}`).value]));
      const correct = document.querySelector('input[name="q-correct"]:checked')?.value || 'A';
      const { lua_chon, dap_an } = extractAnswer(mode.loai_cau === 'MCQ', rawOpts, correct, $('q-essay-answer').value, 'Câu trắc nghiệm ');
      return {
        ma_mon_hoc: state.selectedCourse, noi_dung, chuong,
        bloom: Number($('q-bloom').value) || 1, clo: $('q-clo').value,
        loai_cau: mode.loai_cau, kieu_hien_thi: '', trong_so: parseOptionalWeight($('q-weight').value),
        lua_chon, dap_an, cac_y_con: [],
      };
    }

    if (!manualState.children.length) throw new Error('Nhóm câu hỏi cần ít nhất 1 ý con.');
    const isMcqGroup = mode.loai_cau === 'GROUP_MCQ';
    const cac_y_con = manualState.children.map((child, idx) => {
      const label = formatChildLabel(mode, idx);
      const ndCon = String(child.noi_dung || '').trim();
      if (!ndCon) throw new Error(`${label}: nội dung không được để trống.`);
      const { lua_chon, dap_an } = extractAnswer(isMcqGroup, child.lua_chon, child.dap_an_mcq, child.dap_an_essay, `${label}: `);
      return {
        noi_dung: ndCon, chuong, bloom: Number(child.bloom) || 1, clo: String(child.clo || ''),
        loai_cau: isMcqGroup ? 'MCQ' : 'ESSAY', lua_chon, dap_an,
        thu_tu_y: idx + 1, trong_so: parseOptionalWeight(child.trong_so, `${label}: `),
      };
    });

    return {
      ma_mon_hoc: state.selectedCourse, noi_dung, chuong,
      bloom: cac_y_con[0].bloom, clo: cac_y_con[0].clo,
      loai_cau: mode.loai_cau, kieu_hien_thi: mode.kieu_hien_thi,
      trong_so: null, lua_chon: {}, dap_an: '', cac_y_con,
    };
  }

  function resolveKindLabel(cau) {
    return formatQuestionTypeLabel(cau?.loai_cau || 'ESSAY', cau?.kieu_hien_thi || '');
  }

  function isChumGroup(loaiCau, kieuHienThi) {
    const loai = String(loaiCau || '').trim().toUpperCase();
    const kieu = String(kieuHienThi || '').trim().toLowerCase();
    return loai === 'GROUP_MCQ' || (loai === 'GROUP_ESSAY' && kieu === 'chum');
  }

  function groupImportBlocks(rawList) {
    const blocks = [];
    const byGroup = new Map();
    let nextId = 1;

    for (const item of rawList || []) {
      const cau = item?.cau_hoi || {};
      const maNhom = String(cau.ma_nhom || '').trim();
      const loai = String(cau.loai_cau || '').trim().toUpperCase();
      if (!maNhom) {
        const st = getStsStatus(item);
        blocks.push({ blockId: nextId++, isGroup: false, isChum: false, maNhom: '', groupKindLabel: resolveKindLabel(cau), parentItem: null, childItems: [item], status: st, selected: st === 'MOI' });
        continue;
      }
      const key = maNhom.toUpperCase();
      let b = byGroup.get(key);
      if (!b) {
        b = { blockId: nextId++, isGroup: true, isChum: false, maNhom, groupKindLabel: '', parentItem: null, childItems: [], status: null, selected: false };
        byGroup.set(key, b);
        blocks.push(b);
      }
      if (loai === 'GROUP_MCQ' || loai === 'GROUP_ESSAY') {
        b.parentItem = item;
        b.groupKindLabel = resolveKindLabel(cau);
        b.isChum = isChumGroup(loai, cau.kieu_hien_thi);
      } else {
        b.childItems.push(item);
        if (!b.groupKindLabel && cau.loai_nhom) {
          b.groupKindLabel = resolveKindLabel({ loai_cau: cau.loai_nhom, kieu_hien_thi: cau.kieu_hien_thi });
          b.isChum = isChumGroup(cau.loai_nhom, cau.kieu_hien_thi);
        }
      }
    }

    for (const b of blocks) {
      if (!b.isGroup) continue;
      b.status = b.childItems.reduce((w, c) => {
        const st = getStsStatus(c);
        return st && (!w || STATUS_RANK[st] > STATUS_RANK[w]) ? st : w;
      }, null);
      b.selected = isBlockAllNew(b);
      if (!b.groupKindLabel) b.groupKindLabel = 'NHÓM';
    }
    return blocks;
  }

  const blockMatchesFilter = (b, f) => (f === 'ALL' ? true : f === 'MOI' ? isBlockAllNew(b) : b.childItems.some((c) => getStsStatus(c) === f));

  function didBlockFail(b, loiList) {
    if (!loiList.length) return false;
    if (b.isGroup && b.maNhom && loiList.some((m) => String(m).startsWith(`Nhóm '${b.maNhom}':`))) return true;
    const rows = b.parentItem ? [b.parentItem, ...b.childItems] : b.childItems;
    return rows.some((r) => {
      const label = String(r?.cau_hoi?.nguon || '').trim();
      return label && loiList.some((m) => String(m).startsWith(`${label}:`));
    });
  }

  /* ---- Hiển thị cột phải STS ---- */

  const cosineTitleAttr = (cos) => {
    if (cos == null || cos === '') return '';
    const n = Number(cos);
    return Number.isFinite(n) ? ` title="${esc(`Cosine ${n.toFixed(4)}`)}"` : '';
  };

  const renderBadge = (status, cos) => {
    if (!status || !STATUS_META[status]) return '<span class="badge badge-neutral">Chưa kiểm tra</span>';
    const pct = formatSimilarityPct(cos);
    return `<span class="badge ${esc(STATUS_META[status].cls)}"${cosineTitleAttr(cos)}>${esc(STATUS_META[status].short)}${pct ? esc(` (${pct})`) : ''}</span>`;
  };

  function updateChildBadgeDom(uid, stsResult) {
    const slot = $('q-children-list')?.querySelector(`[data-child-badge="${CSS.escape(String(uid))}"]`);
    if (!slot) return;
    slot.innerHTML = stsResult?.ket_luan ? renderBadge(stsResult.ket_luan, stsResult.diem_cao_nhat) : '';
  }

  function clearChildStsResults() {
    manualState.children.forEach((c) => {
      if (c.stsResult) {
        c.stsResult = null;
        updateChildBadgeDom(c.uid, null);
      }
    });
  }

  function invalidateChildSts(child) {
    child.stsResult = null;
    updateChildBadgeDom(child.uid, null);
    autoStsSigMap.delete(`child:${child.uid}`);
  }

  function renderStsEmpty() {
    autoStsPrevMeta = 'Chưa kiểm tra';
    $('sts-meta').textContent = 'Chưa kiểm tra';
    $('sts-panel').innerHTML = `
      <div class="empty-box">
        <p>Nhập câu hỏi bên trái rồi bấm <b>Kiểm tra trùng lặp</b>, hoặc bấm vào một dòng trong bảng Import để xem đối chiếu chi tiết.</p>
        <p class="muted">Ngưỡng mặc định: &ge; 85.0% (Cosine 0.85) là <b>Trùng</b> · 65.0% – 85.0% là <b>Nghi trùng</b> · &lt; 65.0% là <b>Mới</b>.</p>
      </div>`;
  }

  function renderStsResult(data, contextLabel = '') {
    if (!data) return renderStsEmpty();
    const meta = STATUS_META[data.ket_luan] || STATUS_META.MOI;
    const maxPct = formatSimilarityPct(data.diem_cao_nhat) || '—';
    const list = data.ung_vien || [];

    const metaText = `Thuật toán: ${data.thuat_toan || 'COSINE'}`;
    autoStsPrevMeta = metaText;
    $('sts-meta').textContent = metaText;
    const traps = list.flatMap((u) => u.ly_do_bay || []);
    const trapHtml = traps.length
      ? `<div class="alert alert-warn"><b>Cảnh báo bẫy ngữ nghĩa (đã hạ xuống Nghi trùng):</b><ul>${traps.map((t) => `<li>${esc(t)}</li>`).join('')}</ul></div>`
      : '';

    const cards = list.length
      ? list.map((u) => {
          const b = STATUS_META[u.ket_luan] || STATUS_META.MOI;
          const tags = [u.ten_chuong, u.ten_muc_do, u.clo].filter(Boolean).join(' · ');
          const uPct = formatSimilarityPct(u.diem_cosine) || '0.0%';
          return `<div class="item-card"><div class="row-between wrap"><span class="badge ${esc(b.cls)}"${cosineTitleAttr(u.diem_cosine)}>${esc(u.ma_hien_thi || '#' + u.ma_cau_hoi)} · ${esc(uPct)} tương đồng</span><span class="muted">${esc(tags)}</span></div>${u.noi_dung_cha ? `<div class="sts-parent-ctx"><b>Ngữ cảnh Cha:</b> ${esc(u.noi_dung_cha)}</div>` : ''}<p class="item-text">${esc(u.noi_dung)}</p>${(u.ly_do_bay || []).length ? `<div class="trap-line">Cảnh báo: ${esc(u.ly_do_bay.join(' · '))}</div>` : ''}</div>`;
        }).join('')
      : '<p class="muted">Không tìm thấy câu hỏi tương đồng nào trong học phần này.</p>';

    $('sts-panel').innerHTML = `
      ${contextLabel ? `<div class="mode-note">Đang đối chiếu: <b>${esc(contextLabel)}</b></div>` : ''}
      <div class="summary-bar"><span class="badge ${esc(meta.cls)}">${esc(meta.text)}</span><span>Độ tương đồng cao nhất: <b${cosineTitleAttr(data.diem_cao_nhat)}>${esc(maxPct)}</b></span></div>
      ${trapHtml}
      <div class="stack-sm">${cards}</div>`;
  }

  function renderMultiChildStsSummary(results) {
    if (!results.length) return renderStsEmpty();
    const worst = results.reduce((w, r) => ((STATUS_RANK[r.data?.ket_luan] || 0) > (STATUS_RANK[w] || 0) ? r.data.ket_luan : w), 'MOI');
    const meta = STATUS_META[worst] || STATUS_META.MOI;
    const metaText = `Đã quét ${results.length} ý con`;
    autoStsPrevMeta = metaText;
    $('sts-meta').textContent = metaText;

    const cards = results.map((r) => {
      const b = STATUS_META[r.data?.ket_luan] || STATUS_META.MOI;
      const maxPct = formatSimilarityPct(r.data?.diem_cao_nhat);
      const badgeText = maxPct ? `${b.short} · ${maxPct}` : b.short;
      const top = (r.data?.ung_vien || [])[0];
      const candHtml = top
        ? `${top.noi_dung_cha ? `<div class="sts-parent-ctx"><b>Ngữ cảnh Cha:</b> ${esc(top.noi_dung_cha)}</div>` : ''}
           <p class="item-text small-text"><b>Gần nhất (${esc(top.ma_hien_thi || '#' + top.ma_cau_hoi)}):</b> ${esc(top.noi_dung)}</p>
           ${(top.ly_do_bay || []).length ? `<div class="trap-line">Cảnh báo: ${esc(top.ly_do_bay.join(' · '))}</div>` : ''}`
        : '<p class="muted small-text">Không tìm thấy câu hỏi tương đồng trong học phần này.</p>';
      return `<div class="item-card"><div class="row-between wrap"><b>${esc(r.label)}</b><span class="badge ${esc(b.cls)}"${cosineTitleAttr(r.data?.diem_cao_nhat)}>${esc(badgeText)}</span></div>${candHtml}</div>`;
    }).join('');

    $('sts-panel').innerHTML = `
      <div class="summary-bar"><span class="badge ${esc(meta.cls)}">${esc(meta.text)}</span><span>Tổng hợp <b>${esc(results.length)}</b> ý con</span></div>
      <div class="stack-sm">${cards}</div>`;
  }

  /* ---- Quét trùng tự động chạy ngầm (silent + debounce + AbortController) ---- */

  function restoreAutoStsMeta() {
    const metaEl = $('sts-meta');
    if (metaEl && metaEl.textContent === AUTO_STS_LOADING_TEXT) {
      metaEl.textContent = autoStsPrevMeta || 'Chưa kiểm tra';
    }
  }

  function cancelAutoSts() {
    if (autoStsTimer !== null) {
      clearTimeout(autoStsTimer);
      autoStsTimer = null;
    }
    if (autoStsAbortCtrl) {
      autoStsAbortCtrl.abort();
      autoStsAbortCtrl = null;
    }
    stsReqId += 1;
    restoreAutoStsMeta();
  }

  function resetAutoStsCache() {
    autoStsSigMap.clear();
    autoStsLastActiveChildUid = null;
  }

  function isManualViewActive() {
    return state.activeView === 'm1' && !$('m1-manual')?.classList.contains('is-hidden');
  }

  function buildStsSignature(course, parentText, noiDung, dapAnMcq) {
    return JSON.stringify([course, parentText, noiDung, dapAnMcq]);
  }

  function buildAutoStsTarget(childUid = null) {
    if (!state.selectedCourse || manualChecking || !isManualViewActive()) return null;
    const mode = getMode();
    if (!mode.isGroup) {
      const noi_dung = $('q-content').value.trim();
      if (noi_dung.length < AUTO_STS_MIN_LEN || !HAS_ALNUM_RE.test(noi_dung)) return null;
      const dap_an_mcq = getSingleMcqText(mode);
      return {
        key: 'single',
        childUid: null,
        isGroup: false,
        noi_dung,
        noi_dung_cha: '',
        dap_an_mcq,
        sig: buildStsSignature(state.selectedCourse, '', noi_dung, dap_an_mcq),
      };
    }

    if (childUid == null) return null;
    const idx = manualState.children.findIndex((c) => c.uid === childUid);
    if (idx < 0) return null;
    const child = manualState.children[idx];
    const noi_dung = String(child.noi_dung || '').trim();
    if (noi_dung.length < AUTO_STS_MIN_LEN || !HAS_ALNUM_RE.test(noi_dung)) return null;
    const noi_dung_cha = $('q-content').value.trim();
    const dap_an_mcq = getChildMcqText(child);
    return {
      key: `child:${child.uid}`,
      childUid: child.uid,
      isGroup: true,
      noi_dung,
      noi_dung_cha,
      dap_an_mcq,
      sig: buildStsSignature(state.selectedCourse, noi_dung_cha, noi_dung, dap_an_mcq),
    };
  }

  function cleanupInvalidAutoSts(childUid = null) {
    if (manualChecking || !isManualViewActive()) return;
    if (!getMode().isGroup) {
      if (!autoStsSigMap.has('single')) renderStsEmpty();
      return;
    }
    if (childUid == null) return;
    const key = `child:${childUid}`;
    if (autoStsSigMap.has(key)) return;
    const child = manualState.children.find((c) => c.uid === childUid);
    if (child && child.stsResult) {
      child.stsResult = null;
      updateChildBadgeDom(child.uid, null);
    }
    renderStsEmpty();
  }

  async function runAutoStsCheck(childUid = null) {
    const target = buildAutoStsTarget(childUid);
    if (!target) {
      cleanupInvalidAutoSts(childUid);
      return;
    }
    if (autoStsSigMap.get(target.key) === target.sig) return;

    cancelAutoSts();
    const reqId = stsReqId;
    const targetCourse = state.selectedCourse;
    const ctrl = new AbortController();
    autoStsAbortCtrl = ctrl;

    const metaEl = $('sts-meta');
    if (metaEl && metaEl.textContent !== AUTO_STS_LOADING_TEXT) {
      autoStsPrevMeta = metaEl.textContent || 'Chưa kiểm tra';
    }
    if (metaEl) metaEl.textContent = AUTO_STS_LOADING_TEXT;

    try {
      const body = {
        ma_mon_hoc: targetCourse,
        noi_dung: target.noi_dung,
        top_k: 5,
        ghi_log: false,
        dap_an_dung_noi_dung: target.dap_an_mcq,
      };
      if (target.isGroup) body.noi_dung_cha = target.noi_dung_cha;
      const res = await api('/api/cau-hoi/kiem-tra-trung', {
        method: 'POST',
        body: JSON.stringify(body),
        signal: ctrl.signal,
      });
      if (reqId !== stsReqId || state.selectedCourse !== targetCourse || !isManualViewActive()) return;

      let contextLabel = '';
      if (target.isGroup) {
        const curIdx = manualState.children.findIndex((c) => c.uid === target.childUid);
        if (curIdx < 0) return;
        manualState.children[curIdx].stsResult = res;
        updateChildBadgeDom(target.childUid, res);
        contextLabel = formatChildLabel(getMode(), curIdx);
      }
      autoStsSigMap.set(target.key, target.sig);
      renderStsResult(res, contextLabel);
    } catch (err) {
      if (autoStsAbortCtrl === ctrl) autoStsAbortCtrl = null;
      if (reqId === stsReqId) restoreAutoStsMeta();
      if (isAbortError(err, ctrl.signal)) return;
    } finally {
      if (autoStsAbortCtrl === ctrl) autoStsAbortCtrl = null;
    }
  }

  function scheduleAutoSts(childUid = null, delayMs = AUTO_STS_DEBOUNCE_MS) {
    cancelAutoSts();
    const target = buildAutoStsTarget(childUid);
    if (!target) {
      cleanupInvalidAutoSts(childUid);
      return;
    }
    if (delayMs <= 0) {
      runAutoStsCheck(childUid);
      return;
    }
    autoStsTimer = setTimeout(() => {
      autoStsTimer = null;
      runAutoStsCheck(childUid);
    }, delayMs);
  }

  /* ---- Nhập tay 2 tầng (6 dạng câu hỏi) ---- */

  const renderSymBtn = (uid, field) =>
    `<button class="sym-btn" type="button" data-sym-child-uid="${uid}" data-sym-field="${field}" title="Chèn ký tự Toán – CNTT" aria-label="Chèn ký tự Toán – CNTT">&sum;</button>`;

  function renderChildCardHtml(child, idx, mode, canRemove) {
    const label = formatChildLabel(mode, idx);
    const badge = child.stsResult?.ket_luan ? renderBadge(child.stsResult.ket_luan, child.stsResult.diem_cao_nhat) : '';
    const answerHtml = mode.loai_cau === 'GROUP_MCQ'
      ? `<div class="grid-opt">${OPTS.map((k) => `<label class="opt-row"><input type="radio" name="child-correct-${child.uid}" data-field="dap_an_mcq" value="${k}" ${child.dap_an_mcq === k ? 'checked' : ''} /> <b>${k}.</b> <input class="ctrl ctrl-sm" type="text" data-field="opt_${k}" value="${esc(child.lua_chon[k] || '')}" placeholder="Phương án ${k}" /></label>`).join('')}</div>`
      : `<div class="field"><div class="field-head"><span class="field-label small-text">Hướng dẫn chấm (tùy chọn)</span>${renderSymBtn(child.uid, 'dap_an_essay')}</div><textarea class="ctrl ctrl-sm" rows="2" data-field="dap_an_essay" placeholder="Nhập ý chính chấm điểm cho ${esc(label)}...">${esc(child.dap_an_essay)}</textarea></div>`;

    return `
      <div class="child-card" data-child-uid="${child.uid}">
        <div class="child-head">
          <b>${esc(label)}</b>
          <div class="child-actions">
            <span data-child-badge="${esc(child.uid)}">${badge}</span>
            <button class="btn btn-outline btn-xs" type="button" data-action="check-child-sts" data-child-uid="${child.uid}" ${manualChecking ? 'disabled' : ''}>Kiểm tra trùng</button>
            <button class="btn btn-quiet btn-xs" type="button" data-action="remove-child" data-child-uid="${child.uid}" ${canRemove ? '' : 'disabled'}>Xóa</button>
          </div>
        </div>
        <div class="field">
          <div class="field-head"><span class="field-label small-text">Nội dung ${esc(label)} <b>*</b></span>${renderSymBtn(child.uid, 'noi_dung')}</div>
          <textarea class="ctrl ctrl-sm" rows="2" maxlength="${MAX_LEN}" data-field="noi_dung" placeholder="Nhập nội dung ${esc(label)}...">${esc(child.noi_dung)}</textarea>
        </div>
        ${answerHtml}
        <div class="grid-3">
          <label class="field"><span class="small-text">Bloom <b>*</b></span><select class="ctrl ctrl-sm" data-field="bloom">${BLOOMS.map(([v, n]) => `<option value="${v}" ${Number(child.bloom) === v ? 'selected' : ''}>${v} - ${n}</option>`).join('')}</select></label>
          <label class="field"><span class="small-text">CLO</span><select class="ctrl ctrl-sm" data-field="clo"><option value="">Không chọn</option>${CLOS.map((c) => `<option value="${c}" ${child.clo === c ? 'selected' : ''}>${c}</option>`).join('')}</select></label>
          <label class="field"><span class="small-text">Trọng số</span><input class="ctrl ctrl-sm" type="number" step="0.25" min="0.01" data-field="trong_so" value="${esc(child.trong_so)}" placeholder="Mặc định đều" /></label>
        </div>
      </div>`;
  }

  function renderChildrenList() {
    closeSymbolPopover();
    const mode = getMode();
    $('q-children-list').innerHTML = mode.isGroup
      ? manualState.children.map((c, i) => renderChildCardHtml(c, i, mode, manualState.children.length > MIN_CHILDREN)).join('')
      : '';
  }

  function renderManualMode() {
    cancelAutoSts();
    resetAutoStsCache();
    closeSymbolPopover();
    const mode = getMode();
    document.querySelectorAll('#q-structure-group .chip').forEach((b) => b.classList.toggle('is-active', b.dataset.structure === manualState.structure));
    $('q-content-label').textContent = mode.contentLabel;
    $('q-content').rows = mode.rows;
    $('q-content').placeholder = mode.placeholder;
    $('q-mode-note').textContent = mode.helperNote;
    $('q-mode-note').classList.toggle('is-hidden', !mode.helperNote);

    $('q-mcq-box').classList.toggle('is-hidden', mode.isGroup || mode.loai_cau !== 'MCQ');
    $('q-essay-box').classList.toggle('is-hidden', mode.isGroup || mode.loai_cau !== 'ESSAY');
    $('q-children-box').classList.toggle('is-hidden', !mode.isGroup);
    ['q-bloom-wrap', 'q-clo-wrap', 'q-weight-wrap'].forEach((id) => $(id).classList.toggle('is-hidden', mode.isGroup));
    $('q-meta-grid').className = mode.isGroup ? 'stack-xs' : 'grid-4';

    if (mode.isGroup) {
      $('q-children-title').innerHTML = `${esc(mode.childrenTitle)} <b>*</b>`;
      fillDefaultChildren();
      renderChildrenList();
    }
    renderStsEmpty();
  }

  function clearDraft() {
    cancelAutoSts();
    resetAutoStsCache();
    closeSymbolPopover();
    $('q-content').value = '';
    $('q-counter').textContent = `0 / ${MAX_LEN}`;
    OPTS.forEach((k) => { $(`opt-${k}`).value = ''; });
    const radioA = document.querySelector('input[name="q-correct"][value="A"]');
    if (radioA) radioA.checked = true;
    $('q-essay-answer').value = '';
    $('q-weight').value = '';
    manualState.children = [];
    if (getMode().isGroup) { fillDefaultChildren(); renderChildrenList(); }
    renderStsEmpty();
  }

  function setChildCheckBtnsDisabled(disabled) {
    $('q-children-list')?.querySelectorAll('[data-action="check-child-sts"]').forEach((b) => {
      b.disabled = disabled;
    });
  }

  async function runManualStsCheck(entries, triggerBtn, busyLabel) {
    cancelAutoSts();
    const targetCourse = state.selectedCourse;
    const isGroup = getMode().isGroup;
    const parentText = isGroup ? $('q-content').value.trim() : '';
    const results = [];

    manualChecking = true;
    setBusy(triggerBtn, true, busyLabel);
    $('btn-check-sts').disabled = true;
    if (isGroup) setChildCheckBtnsDisabled(true);
    try {
      for (const entry of entries) {
        if (state.selectedCourse !== targetCourse) return;
        const body = { ma_mon_hoc: targetCourse, noi_dung: entry.noi_dung, top_k: 5, ghi_log: true, dap_an_dung_noi_dung: entry.dap_an_mcq };
        if (isGroup) body.noi_dung_cha = parentText;
        const res = await api('/api/cau-hoi/kiem-tra-trung', { method: 'POST', body: JSON.stringify(body) });
        if (state.selectedCourse !== targetCourse) return;
        const sigKey = entry.child ? `child:${entry.child.uid}` : 'single';
        autoStsSigMap.set(sigKey, buildStsSignature(targetCourse, isGroup ? parentText : '', entry.noi_dung, entry.dap_an_mcq));
        if (entry.child) {
          entry.child.stsResult = res;
          updateChildBadgeDom(entry.child.uid, res);
        }
        results.push({ label: entry.label, data: res });
      }
      if (results.length === 1) renderStsResult(results[0].data, results[0].label);
      else renderMultiChildStsSummary(results);
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      manualChecking = false;
      $('btn-check-sts').disabled = false;
      if (isGroup) setChildCheckBtnsDisabled(false);
      setBusy(triggerBtn, false);
    }
  }

  async function handleCheckSts(childUid = null, triggerBtn = $('btn-check-sts')) {
    if (manualChecking) return;
    if (!state.selectedCourse) return toast('Hãy chọn một học phần trước.', 'err');
    const mode = getMode();

    if (!mode.isGroup) {
      const noi_dung = $('q-content').value.trim();
      if (!noi_dung) return toast('Nhập nội dung câu hỏi trước khi kiểm tra.', 'err');
      return runManualStsCheck([{ noi_dung, dap_an_mcq: getSingleMcqText(mode), label: '' }], triggerBtn, 'Đang kiểm tra...');
    }

    const toEntry = (child, idx) => ({
      child, label: formatChildLabel(mode, idx), noi_dung: String(child.noi_dung || '').trim(),
      dap_an_mcq: getChildMcqText(child),
    });

    if (childUid != null) {
      const idx = manualState.children.findIndex((c) => c.uid === childUid);
      if (idx < 0) return;
      const entry = toEntry(manualState.children[idx], idx);
      if (!entry.noi_dung) return toast(`${entry.label}: nội dung chưa được nhập.`, 'err');
      return runManualStsCheck([entry], triggerBtn, 'Đang quét...');
    }

    const entries = manualState.children.map(toEntry).filter((e) => e.noi_dung);
    if (!entries.length) return toast('Nhập nội dung ít nhất 1 ý con trước khi kiểm tra trùng.', 'err');
    return runManualStsCheck(entries, triggerBtn, 'Đang kiểm tra...');
  }

  async function handleSaveQuestion() {
    cancelAutoSts();
    let payload;
    try { payload = buildManualPayload(); } catch (err) { return toast(err.message, 'err'); }
    const btn = $('btn-save-q');
    setBusy(btn, true, 'Đang lưu...');
    try {
      const res = await api('/api/cau-hoi', { method: 'POST', body: JSON.stringify(payload) });
      if (res.trang_thai === 'TRUNG_HASH') {
        toast(`Câu hỏi đã tồn tại trong học phần (ID #${res.ma_cau_hoi ?? '?'}).`, 'warn');
      } else {
        const n = Array.isArray(res.cac_ma_con) ? res.cac_ma_con.length : 0;
        toast(n ? `Đã lưu nhóm câu hỏi (#${res.ma_cau_cha ?? res.ma_cau_hoi}, gồm ${n} ý con).` : `Đã lưu câu hỏi mới (#${res.ma_cau_hoi}).`, 'ok');
        clearDraft();
        await refreshCatalog();
      }
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setBusy(btn, false);
    }
  }

  /* ---- Import gom khối 1 checkbox trên dòng Cha ---- */

  const renderImportErrors = (errors, totalRead) => {
    const list = Array.isArray(errors) ? errors : [];
    $('imp-errors').innerHTML = list.length
      ? `<div class="alert ${totalRead === 0 ? 'alert-err' : 'alert-warn'}"><b>Có ${list.length} lỗi khi đọc / kiểm tra file:</b><ul>${list.map((e) => `<li>${esc(e)}</li>`).join('')}</ul></div>`
      : '';
  };

  function resetImportPreview(summaryText = 'Chưa chọn file.') {
    importBlocks = [];
    importFilter = 'ALL';
    document.querySelectorAll('#imp-filters .chip').forEach((c) => c.classList.toggle('is-active', c.dataset.filter === 'ALL'));
    $('imp-errors').innerHTML = '';
    $('imp-tbody').innerHTML = '';
    $('imp-summary').textContent = summaryText;
    $('imp-selected-count').textContent = 'Đã chọn: 0 câu';
    $('imp-preview').classList.add('is-hidden');
  }

  function renderImportBlockRows(b) {
    if (!b.isGroup) {
      const it = b.childItems[0];
      return `<tr data-block-id="${b.blockId}" data-child-idx="0"><td><input type="checkbox" data-block-check="${b.blockId}" ${b.selected ? 'checked' : ''} /></td><td>${esc(it.thu_tu)}</td><td class="cell-text">${esc(it.cau_hoi.noi_dung)}</td><td>${esc(b.groupKindLabel)}</td><td>${renderBadge(getStsStatus(it), it.kiem_tra_sts?.diem_cao_nhat)}</td></tr>`;
    }
    const pText = b.parentItem?.cau_hoi?.noi_dung || b.childItems[0]?.cau_hoi?.noi_dung_cha || '';
    const pBadge = b.status
      ? `<span class="badge ${STATUS_META[b.status].cls}">${isBlockAllNew(b) ? 'Mới cả khối' : STATUS_META[b.status].short}</span>`
      : renderBadge(null);
    const isChum = Boolean(b.isChum);
    const parentRow = `<tr class="row-group-parent" data-block-id="${b.blockId}" data-role="parent"><td><input type="checkbox" data-block-check="${b.blockId}" ${b.selected ? 'checked' : ''} /></td><td>${esc(b.parentItem?.thu_tu ?? b.maNhom)}</td><td class="cell-text">[${esc(b.maNhom)}] ${esc(pText)}</td><td><span class="badge badge-neutral">${esc(b.groupKindLabel)}</span></td><td>${pBadge}</td></tr>`;
    const childRows = b.childItems.map((it, idx) => `<tr class="row-group-child" data-block-id="${b.blockId}" data-child-idx="${idx}"><td></td><td class="muted">${esc(it.thu_tu)}</td><td class="cell-child-content cell-text"><span class="child-indent-tag">&#8627; ${esc(isChum ? `Câu ${idx + 1}:` : `${partLetter(idx)})`)}</span>${esc(it.cau_hoi.noi_dung)}</td><td class="muted">${esc(resolveKindLabel(it.cau_hoi))}</td><td>${renderBadge(getStsStatus(it), it.kiem_tra_sts?.diem_cao_nhat)}</td></tr>`).join('');
    return parentRow + childRows;
  }

  function renderImportTable() {
    const visible = importBlocks.filter((b) => blockMatchesFilter(b, importFilter));
    $('imp-tbody').innerHTML = visible.map(renderImportBlockRows).join('')
      || '<tr><td colspan="5" class="muted">Không có câu nào trong bộ lọc này.</td></tr>';

    const totalQ = importBlocks.reduce((s, b) => s + b.childItems.length, 0);
    const selBlocks = importBlocks.filter((b) => b.selected);
    const selQ = selBlocks.reduce((s, b) => s + b.childItems.length, 0);
    $('imp-selected-count').textContent = importBlocks.some((b) => b.isGroup)
      ? `Đã chọn: ${selBlocks.length} khối (${selQ} / ${totalQ} câu/ý)`
      : `Đã chọn: ${selQ} / ${totalQ} câu`;
  }

  function showFirstImportSts() {
    for (const b of importBlocks) {
      const hit = b.childItems.find((c) => c.kiem_tra_sts);
      if (hit) return renderStsResult(hit.kiem_tra_sts, b.isGroup ? `Nhóm ${b.maNhom} · #${hit.thu_tu}` : '');
    }
    renderStsEmpty();
  }

  async function handleReadImport() {
    cancelAutoSts();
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
      importBlocks = groupImportBlocks(res.danh_sach || []);
      importFilter = 'ALL';
      document.querySelectorAll('#imp-filters .chip').forEach((c) => c.classList.toggle('is-active', c.dataset.filter === 'ALL'));
      const totalQ = importBlocks.reduce((s, b) => s + b.childItems.length, 0);
      const grpCount = importBlocks.filter((b) => b.isGroup).length;
      const errCount = res.loi_doc_file?.length || 0;
      $('imp-summary').textContent = `Đọc được ${totalQ} câu/ý${grpCount ? ` (${grpCount} khối nhóm)` : ''} từ "${res.ten_file}"${errCount ? ` · ${errCount} dòng lỗi định dạng` : ''}.`;
      renderImportErrors(res.loi_doc_file, res.tong_doc_duoc);
      $('imp-preview').classList.remove('is-hidden');
      renderImportTable();
      showFirstImportSts();
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setBusy(btn, false);
    }
  }

  async function handleSaveImport() {
    if (!state.selectedCourse) return toast('Hãy chọn một học phần trước.', 'err');
    const selBlocks = importBlocks.filter((b) => b.selected);
    const danh_sach = selBlocks.flatMap((b) => [...(b.isGroup && b.parentItem ? [b.parentItem.cau_hoi] : []), ...b.childItems.map((c) => c.cau_hoi)]);
    if (!danh_sach.length) return toast('Chưa chọn câu hỏi nào để lưu.', 'err');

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
          danh_sach,
        }),
      });
      const loiList = Array.isArray(res.loi) ? res.loi : [];
      toast(`Đã lưu ${res.da_luu}/${res.tong} câu (bỏ qua trùng hash: ${res.trung_hash}${loiList.length ? `, lỗi: ${loiList.length}` : ''}).`, res.da_luu > 0 ? 'ok' : 'warn');
      if (loiList.length) toast(loiList.slice(0, 2).join(' | '), 'err');

      if (state.selectedCourse === targetCourse) {
        if (res.da_luu > 0 || res.trung_hash > 0) {
          resetAutoStsCache();
          const savedIds = new Set(selBlocks.filter((b) => !didBlockFail(b, loiList)).map((b) => b.blockId));
          importBlocks = importBlocks.filter((b) => !savedIds.has(b.blockId));
        }
        if (!importBlocks.length && !loiList.length) {
          resetImportPreview('Đã lưu xong các câu hỏi đã chọn.');
          renderStsEmpty();
        } else {
          renderImportErrors(loiList, res.da_luu);
          if (res.da_luu > 0 || res.trung_hash > 0) {
            const remQ = importBlocks.reduce((s, b) => s + b.childItems.length, 0);
            $('imp-summary').textContent = `Còn lại ${remQ} câu/ý chưa lưu trong bảng xem trước.`;
          }
          renderImportTable();
          showFirstImportSts();
        }
      }
      await refreshCatalog();
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setBusy(btn, false);
    }
  }

  /* ---- Khởi tạo & Event delegation ---- */

  function syncChildField(e) {
    const card = e.target.closest('.child-card[data-child-uid]');
    const child = card && manualState.children.find((c) => c.uid === Number(card.dataset.childUid));
    const field = e.target.dataset.field;
    if (!child || !field) return;
    if (field.startsWith('opt_')) {
      const k = field.slice(4);
      if (OPTS.includes(k)) {
        child.lua_chon[k] = e.target.value;
        if (e.type === 'input' && manualState.baseType === 'MCQ' && (child.dap_an_mcq || 'A') === k) {
          invalidateChildSts(child);
          autoStsLastActiveChildUid = child.uid;
          scheduleAutoSts(child.uid, AUTO_STS_DEBOUNCE_MS);
        }
      }
    } else if (field === 'bloom') {
      child.bloom = Number(e.target.value) || 1;
    } else {
      child[field] = e.target.value;
      if (field === 'noi_dung' && e.type === 'input') {
        invalidateChildSts(child);
        autoStsLastActiveChildUid = child.uid;
        scheduleAutoSts(child.uid, AUTO_STS_DEBOUNCE_MS);
      } else if (field === 'dap_an_mcq' && e.type === 'change' && manualState.baseType === 'MCQ') {
        invalidateChildSts(child);
        autoStsLastActiveChildUid = child.uid;
        scheduleAutoSts(child.uid, AUTO_STS_DEBOUNCE_MS);
      }
    }
  }

  function initM1() {
    renderManualMode();

    onCatalogChange(() => {
      if (state.selectedCourse === lastCourse) return;
      lastCourse = state.selectedCourse;
      cancelAutoSts();
      resetAutoStsCache();
      clearChildStsResults();
      resetImportPreview();
      renderStsEmpty();
    });

    window.addEventListener('sqb:question-mutated', () => {
      cancelAutoSts();
      resetAutoStsCache();
      clearChildStsResults();
      renderStsEmpty();
    });

    document.addEventListener('sqb:view', (e) => {
      if (e.detail?.view !== 'm1') cancelAutoSts();
    });

    document.querySelectorAll('[data-m1tab]').forEach((b) => b.addEventListener('click', () => {
      const t = b.dataset.m1tab;
      if (t === 'manual' && !$('m1-manual').classList.contains('is-hidden')) return;
      if (t === 'import' && !$('m1-import').classList.contains('is-hidden')) return;
      cancelAutoSts();
      closeSymbolPopover();
      document.querySelectorAll('[data-m1tab]').forEach((x) => x.classList.toggle('is-active', x.dataset.m1tab === t));
      $('m1-manual').classList.toggle('is-hidden', t !== 'manual');
      $('m1-import').classList.toggle('is-hidden', t !== 'import');
      if (t === 'import' && importBlocks.length) showFirstImportSts();
      else renderStsEmpty();
    }));

    document.querySelectorAll('input[name="q-base-type"]').forEach((r) => r.addEventListener('change', (e) => {
      if (manualState.baseType === e.target.value) return;
      manualState.baseType = e.target.value;
      manualState.children.forEach((c) => { c.stsResult = null; });
      renderManualMode();
    }));

    $('q-structure-group').addEventListener('click', (e) => {
      const btn = e.target.closest('.chip[data-structure]');
      if (!btn || manualState.structure === btn.dataset.structure) return;
      manualState.structure = btn.dataset.structure;
      renderManualMode();
    });

    $('q-content').addEventListener('input', (e) => {
      $('q-counter').textContent = `${e.target.value.length} / ${MAX_LEN}`;
      if (getMode().isGroup) {
        cancelAutoSts();
        autoStsSigMap.clear();
        clearChildStsResults();
        renderStsEmpty();
        if (autoStsLastActiveChildUid != null) {
          scheduleAutoSts(autoStsLastActiveChildUid, AUTO_STS_DEBOUNCE_MS);
        }
      } else {
        autoStsSigMap.delete('single');
        scheduleAutoSts(null, AUTO_STS_DEBOUNCE_MS);
      }
    });

    $('q-content').addEventListener('blur', () => {
      if (!getMode().isGroup) {
        scheduleAutoSts(null, 0);
      } else if (autoStsLastActiveChildUid != null) {
        scheduleAutoSts(autoStsLastActiveChildUid, 0);
      }
    });

    document.querySelectorAll('input[name="q-correct"]').forEach((r) => r.addEventListener('change', () => {
      const mode = getMode();
      if (!mode.isGroup && mode.loai_cau === 'MCQ') {
        autoStsSigMap.delete('single');
        scheduleAutoSts(null, AUTO_STS_DEBOUNCE_MS);
      }
    }));

    OPTS.forEach((k) => {
      $(`opt-${k}`).addEventListener('input', () => {
        const mode = getMode();
        if (mode.isGroup || mode.loai_cau !== 'MCQ') return;
        const checked = document.querySelector('input[name="q-correct"]:checked')?.value || 'A';
        if (checked === k) {
          autoStsSigMap.delete('single');
          scheduleAutoSts(null, AUTO_STS_DEBOUNCE_MS);
        }
      });
    });

    $('btn-add-child').addEventListener('click', () => {
      if (manualState.children.length >= MAX_CHILDREN) return toast(`Mỗi nhóm hỗ trợ tối đa ${MAX_CHILDREN} ý con khi nhập tay.`, 'warn');
      manualState.children.push(createEmptyChild(manualState.nextChildUid++));
      renderChildrenList();
    });

    $('m1-manual').addEventListener('click', (e) => {
      const symBtn = e.target.closest('.sym-btn');
      if (symBtn) {
        const target = symBtn.dataset.symTarget
          ? $(symBtn.dataset.symTarget)
          : $('q-children-list').querySelector(`.child-card[data-child-uid="${CSS.escape(symBtn.dataset.symChildUid || '')}"] [data-field="${CSS.escape(symBtn.dataset.symField || '')}"]`);
        if (target) toggleSymbolPopover(symBtn, target);
        return;
      }
      const actionBtn = e.target.closest('[data-action]');
      if (!actionBtn) return;
      const uid = Number(actionBtn.dataset.childUid);
      if (actionBtn.dataset.action === 'remove-child') {
        if (manualState.children.length <= MIN_CHILDREN) return;
        cancelAutoSts();
        autoStsSigMap.delete(`child:${uid}`);
        if (autoStsLastActiveChildUid === uid) autoStsLastActiveChildUid = null;
        closeSymbolPopover();
        manualState.children = manualState.children.filter((c) => c.uid !== uid);
        renderChildrenList();
      } else if (actionBtn.dataset.action === 'check-child-sts') {
        handleCheckSts(uid, actionBtn);
      }
    });

    $('q-children-list').addEventListener('input', syncChildField);
    $('q-children-list').addEventListener('change', syncChildField);
    $('q-children-list').addEventListener('focusout', (e) => {
      if (!e.target?.matches?.('textarea[data-field="noi_dung"]')) return;
      const card = e.target.closest('.child-card[data-child-uid]');
      if (!card) return;
      const uid = Number(card.dataset.childUid);
      autoStsLastActiveChildUid = uid;
      scheduleAutoSts(uid, 0);
    });
    $('btn-clear-q').addEventListener('click', clearDraft);
    $('btn-check-sts').addEventListener('click', () => handleCheckSts());
    $('btn-save-q').addEventListener('click', handleSaveQuestion);

    $('btn-read-import').addEventListener('click', handleReadImport);
    $('btn-save-import').addEventListener('click', handleSaveImport);
    $('btn-select-new').addEventListener('click', () => {
      importBlocks.forEach((b) => { b.selected = isBlockAllNew(b); });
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
      const cb = e.target.closest('input[type="checkbox"][data-block-check]');
      if (cb) {
        e.stopPropagation();
        const b = importBlocks.find((x) => x.blockId === Number(cb.dataset.blockCheck));
        if (b) { b.selected = cb.checked; renderImportTable(); }
        return;
      }
      const tr = e.target.closest('tr[data-block-id]');
      const b = tr && importBlocks.find((x) => x.blockId === Number(tr.dataset.blockId));
      if (!b) return;
      const item = tr.dataset.role === 'parent'
        ? (b.childItems.find((c) => getStsStatus(c) === b.status && c.kiem_tra_sts) || b.childItems.find((c) => c.kiem_tra_sts))
        : b.childItems[Number(tr.dataset.childIdx)];
      if (item?.kiem_tra_sts) renderStsResult(item.kiem_tra_sts, b.isGroup ? `Nhóm ${b.maNhom} · #${item.thu_tu}` : '');
      else renderStsEmpty();
    });
  }

  document.addEventListener('DOMContentLoaded', initM1);
})();
