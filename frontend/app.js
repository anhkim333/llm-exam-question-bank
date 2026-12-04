const API_BASE = "http://127.0.0.1:8000";
const TOP_K = 5;

const state = {
  apiAvailable: false,
  currentType: "MCQ",
  currentSource: "manual",
  currentCourse: "",
  courses: [],
  chapters: [],
  importRows: [],
  importFilter: "ALL",
  selectedImport: new Set(),
};

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

function setText(el, value) {
  if (el) el.textContent = value == null ? "" : String(value);
}

function makeElement(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) setText(node, text);
  return node;
}

function normalizeSearch(str) {
  return String(str || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/g, "d")
    .replace(/Đ/g, "D")
    .toLowerCase()
    .trim();
}

function formatCosine(value) {
  return typeof value === "number" && !Number.isNaN(value) ? value.toFixed(4) : "—";
}

function mapStatusLabel(raw) {
  const key = String(raw || "").toUpperCase();
  if (key === "TRUNG" || key === "TRÙNG") return "TRÙNG";
  if (key === "NGHI_TRUNG" || key === "NGHI TRÙNG") return "NGHI TRÙNG";
  if (key === "LOI" || key === "LỖI") return "LỖI";
  return "MỚI";
}

function statusClass(label) {
  if (label === "MỚI") return "status-new";
  if (label === "TRÙNG") return "status-duplicate";
  return "status-suspect";
}

function makeBadge(rawStatus) {
  const label = mapStatusLabel(rawStatus);
  const badge = makeElement("span", `status-badge ${statusClass(label)}`, label);
  return badge;
}

function showToast(message, tone = "") {
  const region = $("#toast-region");
  const toast = makeElement("div", `toast ${tone ? `is-${tone}` : ""}`, message);
  region.append(toast);
  window.setTimeout(() => toast.remove(), 3800);
}

async function apiRequest(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = typeof data.detail === "string" ? data.detail : `Lỗi máy chủ (${response.status})`;
    throw new Error(detail);
  }
  return data;
}

function updateConnection(isLive) {
  state.apiAvailable = isLive;
  const badge = $("#connection-status");
  badge.classList.toggle("is-live", isLive);
  badge.classList.toggle("is-offline", !isLive);
  setText($("#connection-label"), isLive ? "API đã kết nối" : "Chưa kết nối API");
}

/* ==================== COMBOBOX HỌC PHẦN ==================== */
function renderCourseTrigger() {
  const current = state.courses.find((c) => c.ma_mon_hoc === state.currentCourse);
  if (!current) {
    setText($("#course-trigger-code"), "—");
    setText($("#course-trigger-name"), state.apiAvailable ? "Chưa có học phần" : "Chưa kết nối API");
    return;
  }
  setText($("#course-trigger-code"), current.ma_mon_hoc);
  setText($("#course-trigger-name"), current.ten_mon_hoc);
}

function renderCourseList(filterText = "") {
  const list = $("#course-list");
  list.replaceChildren();
  const keyword = normalizeSearch(filterText);
  const matched = state.courses.filter((c) => {
    if (!keyword) return true;
    return (
      normalizeSearch(c.ma_mon_hoc).includes(keyword) ||
      normalizeSearch(c.ten_mon_hoc).includes(keyword)
    );
  });

  if (matched.length === 0) {
    list.append(makeElement("div", "course-empty", state.courses.length === 0 ? "Chưa có học phần nào trong cơ sở dữ liệu." : "Không tìm thấy học phần phù hợp."));
    return;
  }

  matched.forEach((course) => {
    const isSelected = course.ma_mon_hoc === state.currentCourse;
    const btn = makeElement("button", `course-option ${isSelected ? "is-selected" : ""}`);
    btn.type = "button";
    btn.setAttribute("role", "option");
    btn.setAttribute("aria-selected", isSelected ? "true" : "false");

    btn.append(
      makeElement("span", "course-check", isSelected ? "✓" : ""),
      makeElement("span", "course-badge", course.ma_mon_hoc),
      makeElement("span", "course-option-name", course.ten_mon_hoc),
      makeElement("span", "course-option-count", `${course.so_cau ?? 0} câu`)
    );

    btn.addEventListener("click", async () => {
      state.currentCourse = course.ma_mon_hoc;
      renderCourseTrigger();
      closeCoursePopover();
      await loadChapters(state.currentCourse);
      showToast(`Đang làm việc với học phần ${course.ma_mon_hoc}.`);
    });
    list.append(btn);
  });
}

function openCoursePopover() {
  const popover = $("#course-popover");
  const trigger = $("#course-trigger");
  popover.classList.remove("is-hidden");
  trigger.setAttribute("aria-expanded", "true");
  const search = $("#course-search");
  search.value = "";
  renderCourseList("");
  search.focus();
}

function closeCoursePopover() {
  $("#course-popover").classList.add("is-hidden");
  $("#course-trigger").setAttribute("aria-expanded", "false");
}

function openAddCourseModal() {
  closeCoursePopover();
  $("#add-course-form").reset();
  $("#add-course-modal").classList.remove("is-hidden");
  $("#new-course-code").focus();
}

function closeAddCourseModal() {
  $("#add-course-modal").classList.add("is-hidden");
}

async function handleAddCourseSubmit(event) {
  event.preventDefault();
  if (!state.apiAvailable) {
    showToast("Chưa kết nối máy chủ FastAPI.", "error");
    return;
  }
  const ma_mon_hoc = $("#new-course-code").value.trim().toUpperCase().replace(/\s+/g, "");
  const ten_mon_hoc = $("#new-course-name").value.trim();
  const mo_ta = $("#new-course-desc").value.trim();
  if (!ma_mon_hoc || !ten_mon_hoc) {
    showToast("Vui lòng nhập đầy đủ mã và tên học phần.", "warning");
    return;
  }
  try {
    await apiRequest("/api/mon-hoc", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ma_mon_hoc, ten_mon_hoc, mo_ta }),
    });
    closeAddCourseModal();
    state.currentCourse = ma_mon_hoc;
    await loadCatalog();
    showToast(`Đã thêm học phần ${ma_mon_hoc}.`, "success");
  } catch (err) {
    showToast(err.message, "error");
  }
}

/* ==================== TẢI DỮ LIỆU TỪ FASTAPI ==================== */
async function loadOverview() {
  const data = await apiRequest("/api/tong-quan");
  const count = data.tong_cau_hoi ?? 0;
  setText($("#question-count"), `${count} câu`);
}

function renderChapterSuggestions() {
  const datalist = $("#chapter-suggestions");
  datalist.replaceChildren();
  state.chapters.forEach((ch) => {
    const option = document.createElement("option");
    option.value = ch.ten_chuong;
    datalist.append(option);
  });
}

async function loadChapters(maMonHoc) {
  if (!maMonHoc) {
    state.chapters = [];
    renderChapterSuggestions();
    return;
  }
  const data = await apiRequest(`/api/danh-muc?ma_mon_hoc=${encodeURIComponent(maMonHoc)}`);
  state.chapters = Array.isArray(data.chuong) ? data.chuong : [];
  renderChapterSuggestions();
}

async function loadCatalog() {
  const query = state.currentCourse ? `?ma_mon_hoc=${encodeURIComponent(state.currentCourse)}` : "";
  const data = await apiRequest(`/api/danh-muc${query}`);
  state.courses = Array.isArray(data.mon_hoc) ? data.mon_hoc : [];
  if (!state.courses.some((c) => c.ma_mon_hoc === state.currentCourse)) {
    state.currentCourse = state.courses[0]?.ma_mon_hoc || "";
  }
  renderCourseTrigger();
  renderCourseList($("#course-search").value);
  await loadChapters(state.currentCourse);
}

async function checkHealth() {
  try {
    await apiRequest("/api/health", { signal: AbortSignal.timeout(2000) });
    updateConnection(true);
    await Promise.all([loadOverview(), loadCatalog()]);
  } catch {
    updateConnection(false);
    renderCourseTrigger();
  }
}

/* ==================== FORM NHẬP THỦ CÔNG ==================== */
function setQuestionCounter() {
  const len = $("#question-content").value.length;
  setText($("#question-counter"), `${len.toLocaleString("vi-VN")} / 2.000`);
}

function selectType(type) {
  state.currentType = type;
  $$(".segment").forEach((btn) => {
    const active = btn.dataset.type === type;
    btn.classList.toggle("is-active", active);
    btn.setAttribute("aria-checked", active ? "true" : "false");
  });
  $("#mcq-answer-group").classList.toggle("is-hidden", type !== "MCQ");
  $("#essay-answer-group").classList.toggle("is-hidden", type !== "ESSAY");
}

function setSource(source) {
  state.currentSource = source;
  $$(".source-tab").forEach((btn) => {
    const active = btn.dataset.source === source;
    btn.classList.toggle("is-active", active);
    btn.setAttribute("aria-selected", active ? "true" : "false");
  });
  $("#manual-pane").classList.toggle("is-hidden", source !== "manual");
  $("#import-pane").classList.toggle("is-hidden", source !== "import");
}

function clearDraft() {
  $("#question-content").value = "";
  $$(".answer-input").forEach((input) => { input.value = ""; });
  $("#essay-guidance").value = "";
  $("#chapter-input").value = "";
  $("#bloom-select").value = "";
  $("#clo-select").value = "";
  $("input[name=correct-answer][value=A]").checked = true;
  setQuestionCounter();
  renderEmptySTS();
  showToast("Đã xóa nội dung nháp.");
}

function collectQuestionPayload() {
  const luaChon = {};
  if (state.currentType === "MCQ") {
    $$(".answer-input").forEach((input) => {
      luaChon[input.dataset.answer] = input.value.trim();
    });
  }
  return {
    ma_mon_hoc: state.currentCourse,
    noi_dung: $("#question-content").value.trim(),
    chuong: $("#chapter-input").value.trim(),
    bloom: $("#bloom-select").value,
    clo: $("#clo-select").value,
    loai_cau: state.currentType,
    lua_chon: luaChon,
    dap_an:
      state.currentType === "MCQ"
        ? $("input[name=correct-answer]:checked")?.value || ""
        : $("#essay-guidance").value.trim(),
  };
}

async function addQuestion() {
  if (!state.apiAvailable) {
    showToast("Chưa kết nối máy chủ FastAPI.", "error");
    return;
  }
  const payload = collectQuestionPayload();
  if (!payload.ma_mon_hoc) {
    showToast("Vui lòng chọn hoặc thêm một học phần trước khi lưu.", "warning");
    return;
  }
  if (!payload.noi_dung || !payload.chuong || !payload.bloom) {
    showToast("Vui lòng điền Nội dung, Chương / Chủ đề và Mức độ Bloom.", "warning");
    return;
  }
  if (payload.loai_cau === "MCQ" && Object.values(payload.lua_chon).some((v) => !v)) {
    showToast("Hãy điền đủ 4 phương án A, B, C, D trước khi lưu.", "warning");
    return;
  }

  try {
    const res = await apiRequest("/api/cau-hoi", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (res.trang_thai === "TRUNG_HASH") {
      showToast(`Câu hỏi đã tồn tại y nguyên trong kho (mã #${res.ma_cau_hoi}).`, "warning");
      return;
    }
    showToast(`Đã lưu câu hỏi vào ngân hàng (mã #${res.ma_cau_hoi}).`, "success");
    await Promise.all([loadOverview(), loadCatalog()]);
  } catch (err) {
    showToast(err.message, "error");
  }
}

/* ==================== STS PANEL (CỘT PHẢI) ==================== */
function makeSearchSvg() {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 20 20");
  svg.setAttribute("fill", "none");
  svg.setAttribute("aria-hidden", "true");
  const circle = document.createElementNS("http://www.w3.org/2000/svg", "circle");
  circle.setAttribute("cx", "9");
  circle.setAttribute("cy", "9");
  circle.setAttribute("r", "5.5");
  circle.setAttribute("stroke", "currentColor");
  circle.setAttribute("stroke-width", "1.8");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", "M13.5 13.5L17 17");
  path.setAttribute("stroke", "currentColor");
  path.setAttribute("stroke-width", "1.8");
  path.setAttribute("stroke-linecap", "round");
  svg.append(circle, path);
  return svg;
}

function renderEmptySTS() {
  const root = $("#sts-content");
  root.replaceChildren();
  const section = makeElement("div", "sts-empty");
  const iconWrap = makeElement("div", "empty-icon");
  iconWrap.append(makeSearchSvg());
  section.append(iconWrap);
  section.append(makeElement("h3", "", "Chưa có kết quả đối chiếu"));
  section.append(
    makeElement(
      "p",
      "",
      "Nhập nội dung câu hỏi ở bên trái rồi chọn “Kiểm tra trùng lặp”. Hệ thống sẽ đối chiếu với các câu đã có trong kho của học phần đang chọn."
    )
  );

  const legend = makeElement("div", "status-legend");
  [
    ["MOI", "Chưa tìm thấy câu tương tự đáng kể"],
    ["NGHI_TRUNG", "Có nét tương đồng hoặc bẫy ngữ nghĩa cần xem lại"],
    ["TRUNG", "Tương đồng cao với câu đã có trong kho"],
  ].forEach(([code, desc]) => {
    const row = makeElement("div", "legend-row");
    row.append(makeBadge(code), makeElement("span", "", desc));
    legend.append(row);
  });
  section.append(legend);
  root.append(section);
}

function renderLoadingSTS() {
  const root = $("#sts-content");
  root.replaceChildren();
  const loading = makeElement("div", "sts-loading");
  loading.append(
    makeElement("div", "skeleton wide"),
    makeElement("div", "skeleton medium"),
    makeElement("div", "skeleton"),
    makeElement("div", "skeleton short"),
    makeElement("div", "skeleton")
  );
  root.append(loading);
}

function renderTrapBox(reasons, compact = false) {
  if (!Array.isArray(reasons) || reasons.length === 0) return null;
  if (compact) {
    return makeElement("div", "card-trap", `Bẫy: ${reasons.join(" · ")}`);
  }
  const box = makeElement("div", "trap-warning");
  const title = makeElement("div", "trap-title");
  title.append(makeElement("span", "", "⚠"), makeElement("span", "", "Cảnh báo bẫy ngữ nghĩa"));
  box.append(title);
  box.append(makeElement("p", "", "Hệ thống đã hạ mức xuống NGHI TRÙNG để giảng viên tự xem xét trước khi lưu."));
  const ul = document.createElement("ul");
  reasons.forEach((r) => ul.append(makeElement("li", "", r)));
  box.append(ul);
  return box;
}

function normalizeStsResponse(data) {
  const candidates = Array.isArray(data.ung_vien) ? data.ung_vien : [];
  const traps = [...new Set(candidates.flatMap((u) => (Array.isArray(u.ly_do_bay) ? u.ly_do_bay : [])))];
  return {
    status: mapStatusLabel(data.ket_luan),
    cosine: data.diem_cao_nhat == null ? null : Number(data.diem_cao_nhat),
    algorithm: data.thuat_toan || "COSINE",
    traps,
    candidates: candidates.map((u) => ({
      code: `#${u.ma_cau_hoi}`,
      noi_dung: u.noi_dung || "",
      cosine: Number(u.diem_cosine ?? 0),
      status: mapStatusLabel(u.ket_luan),
      traps: Array.isArray(u.ly_do_bay) ? u.ly_do_bay : [],
    })),
  };
}

function renderSTSResult(result) {
  const root = $("#sts-content");
  root.replaceChildren();

  const summary = makeElement("div", "result-summary");
  const topLine = makeElement("div", "result-topline");
  topLine.append(makeBadge(result.status));
  const score = makeElement("div", "cosine-score", `Cosine: ${formatCosine(result.cosine)}`);
  topLine.append(score);
  summary.append(topLine);

  const meta = makeElement("div", "result-meta");
  const algo = makeElement("span");
  algo.append(makeElement("span", "meta-key", "Thuật toán: "), document.createTextNode(result.algorithm));
  const course = makeElement("span");
  course.append(makeElement("span", "meta-key", "Học phần: "), document.createTextNode(state.currentCourse || "—"));
  meta.append(algo, course);
  summary.append(meta);

  const trapBox = renderTrapBox(result.traps);
  if (trapBox) summary.append(trapBox);
  root.append(summary);

  const list = makeElement("div", "similar-list");
  const heading = makeElement("div", "similar-heading");
  heading.append(
    makeElement("h3", "", "Câu tương đồng nhất trong kho"),
    makeElement("span", "", `Top-${result.candidates.length}`)
  );
  list.append(heading);

  if (result.candidates.length === 0) {
    list.append(makeElement("div", "similar-card", "Chưa có câu hỏi nào trong kho của học phần này để so sánh."));
  } else {
    result.candidates.slice(0, TOP_K).forEach((item) => {
      const card = makeElement("article", "similar-card");
      const cardTop = makeElement("div", "similar-card-top");
      cardTop.append(
        makeElement("span", "similar-code", item.code),
        makeElement("span", "similar-cosine", `Cosine ${formatCosine(item.cosine)}`)
      );
      card.append(cardTop, makeElement("p", "similar-question", item.noi_dung));
      const cardTrap = renderTrapBox(item.traps, true);
      if (cardTrap) card.append(cardTrap);
      list.append(card);
    });
  }

  root.append(
    list,
    makeElement("p", "sts-footnote", "Điểm Cosine là thước đo tương đồng ngữ nghĩa, không phải phần trăm trùng lặp.")
  );
}

async function runDuplicateCheck() {
  if (!state.apiAvailable) {
    showToast("Chưa kết nối máy chủ FastAPI.", "error");
    return;
  }
  if (!state.currentCourse) {
    showToast("Vui lòng chọn học phần trước khi kiểm tra.", "warning");
    return;
  }
  const content = $("#question-content").value.trim();
  if (!content) {
    showToast("Hãy nhập nội dung câu hỏi trước khi kiểm tra.", "warning");
    return;
  }

  renderLoadingSTS();
  try {
    const data = await apiRequest("/api/cau-hoi/kiem-tra-trung", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ma_mon_hoc: state.currentCourse,
        noi_dung: content,
        top_k: TOP_K,
        ghi_log: true,
      }),
    });
    renderSTSResult(normalizeStsResponse(data));
  } catch (err) {
    renderEmptySTS();
    showToast(err.message, "error");
  }
}

/* ==================== TAB IMPORT EXCEL / WORD ==================== */
function renderImportFilters() {
  const root = $("#import-filters");
  root.replaceChildren();
  [
    ["ALL", "Tất cả"],
    ["MỚI", "Mới"],
    ["NGHI TRÙNG", "Nghi trùng"],
    ["TRÙNG", "Trùng"],
    ["LỖI", "Lỗi"],
  ].forEach(([value, label]) => {
    const btn = makeElement("button", `filter-button ${state.importFilter === value ? "is-active" : ""}`, label);
    btn.type = "button";
    btn.dataset.filter = value;
    root.append(btn);
  });
}

function renderImportSummary() {
  const counts = state.importRows.reduce((acc, r) => {
    acc[r.status] = (acc[r.status] || 0) + 1;
    return acc;
  }, {});
  const summary = $("#preview-summary");
  summary.replaceChildren();
  [
    ["Tổng", state.importRows.length],
    ["Mới", counts["MỚI"] || 0],
    ["Nghi trùng", counts["NGHI TRÙNG"] || 0],
    ["Trùng", counts["TRÙNG"] || 0],
    ["Lỗi", counts["LỖI"] || 0],
  ].forEach(([label, val]) => {
    const item = makeElement("span", "summary-item");
    item.append(document.createTextNode(`${label}: `), makeElement("strong", "", val));
    summary.append(item);
  });
  setText($("#preview-total"), `${state.importRows.length} câu`);
}

function renderImportTable() {
  renderImportFilters();
  renderImportSummary();
  const body = $("#import-table-body");
  body.replaceChildren();

  const rows = state.importRows.filter((r) => state.importFilter === "ALL" || r.status === state.importFilter);
  if (rows.length === 0) {
    const tr = document.createElement("tr");
    const td = makeElement("td", "", "Không có câu hỏi phù hợp với bộ lọc.");
    td.colSpan = 6;
    tr.append(td);
    body.append(tr);
    return;
  }

  rows.forEach((row) => {
    const tr = document.createElement("tr");
    tr.classList.toggle("is-selected", state.selectedImport.has(row.id));

    const cbCell = document.createElement("td");
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.disabled = row.status === "LỖI";
    cb.checked = state.selectedImport.has(row.id);
    cb.setAttribute("aria-label", `Chọn câu ${row.stt}`);
    cb.addEventListener("click", (e) => e.stopPropagation());
    cb.addEventListener("change", () => {
      if (cb.checked) state.selectedImport.add(row.id);
      else state.selectedImport.delete(row.id);
      tr.classList.toggle("is-selected", cb.checked);
    });
    cbCell.append(cb);

    const summaryCell = makeElement("td", "summary-cell");
    summaryCell.append(
      makeElement("span", "", row.noi_dung),
      makeElement("span", "table-subtext", row.error || "Bấm để xem đối chiếu STS bên phải")
    );

    const metaParts = [row.chuong || "Chưa có chương", row.bloom || "Chưa có Bloom"];
    if (row.clo) metaParts.push(row.clo);

    const stsCell = document.createElement("td");
    stsCell.append(makeBadge(row.status));
    if (row.status !== "LỖI") {
      stsCell.append(makeElement("span", "table-subtext", `Cosine ${formatCosine(row.cosine)}`));
    }

    tr.append(
      cbCell,
      makeElement("td", "", row.stt),
      summaryCell,
      makeElement("td", "type-label", row.loai_cau),
      makeElement("td", "meta-cell", metaParts.join(" · ")),
      stsCell
    );

    tr.addEventListener("click", () => {
      if (row.status === "LỖI") {
        showToast(row.error || "Dòng dữ liệu có lỗi.", "warning");
        return;
      }
      if (row.stsResult) renderSTSResult(row.stsResult);
    });
    body.append(tr);
  });
}

async function readImport() {
  if (!state.apiAvailable) {
    showToast("Chưa kết nối máy chủ FastAPI.", "error");
    return;
  }
  if (!state.currentCourse) {
    showToast("Vui lòng chọn học phần trước khi đọc file.", "warning");
    return;
  }
  const file = $("#file-input").files[0];
  if (!file) {
    showToast("Hãy chọn file .xlsx hoặc .docx trước.", "warning");
    return;
  }

  const formData = new FormData();
  formData.append("file", file);
  formData.append("ma_mon_hoc", state.currentCourse);
  formData.append("kiem_tra_sts", "true");

  renderLoadingSTS();
  try {
    const data = await apiRequest("/api/cau-hoi/import/xem-truoc", { method: "POST", body: formData });
    const rows = (data.danh_sach || []).map((item) => {
      const cau = item.cau_hoi || {};
      const sts = item.kiem_tra_sts ? normalizeStsResponse(item.kiem_tra_sts) : null;
      return {
        id: `row-${item.thu_tu}`,
        stt: item.thu_tu,
        cau_hoi: cau,
        noi_dung: cau.noi_dung || "",
        loai_cau: cau.loai_cau || "ESSAY",
        chuong: cau.chuong || "",
        bloom: cau.bloom || "",
        clo: cau.clo || "",
        status: sts ? sts.status : "MỚI",
        cosine: sts ? sts.cosine : null,
        stsResult: sts,
        error: "",
      };
    });

    (data.loi_doc_file || []).forEach((msg, i) => {
      rows.push({
        id: `err-${i + 1}`,
        stt: "!",
        cau_hoi: null,
        noi_dung: msg,
        loai_cau: "—",
        chuong: "—",
        bloom: "—",
        clo: "",
        status: "LỖI",
        cosine: null,
        stsResult: null,
        error: msg,
      });
    });

    state.importRows = rows;
    state.importFilter = "ALL";
    state.selectedImport = new Set(rows.filter((r) => r.status === "MỚI").map((r) => r.id));
    $("#import-preview").classList.remove("is-hidden");
    renderImportTable();
    renderEmptySTS();
    showToast(`Đã đọc ${data.tong_doc_duoc ?? rows.length} câu từ ${data.ten_file || file.name}.`, "success");
  } catch (err) {
    renderEmptySTS();
    showToast(err.message, "error");
  }
}

async function saveImport() {
  if (!state.apiAvailable) {
    showToast("Chưa kết nối máy chủ FastAPI.", "error");
    return;
  }
  const selected = state.importRows.filter((r) => state.selectedImport.has(r.id) && r.cau_hoi);
  if (selected.length === 0) {
    showToast("Chọn ít nhất một câu hợp lệ để lưu.", "warning");
    return;
  }

  try {
    const res = await apiRequest("/api/cau-hoi/import/luu", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ma_mon_hoc: state.currentCourse,
        chuong_mac_dinh: $("#default-chapter").value.trim() || null,
        bloom_mac_dinh: $("#default-bloom").value || null,
        clo_mac_dinh: $("#default-clo").value || "",
        danh_sach: selected.map((r) => r.cau_hoi),
      }),
    });
    const msg = `Đã lưu ${res.da_luu} câu (bỏ qua ${res.trung_hash} câu trùng hash, ${res.loi?.length || 0} lỗi).`;
    showToast(msg, res.da_luu > 0 ? "success" : "warning");
    await Promise.all([loadOverview(), loadCatalog()]);
  } catch (err) {
    showToast(err.message, "error");
  }
}

/* ==================== SỰ KIỆN ==================== */
function updateSelectedFile(file) {
  const accepted = /\.(xlsx|docx)$/i.test(file.name);
  setText(
    $("#selected-file"),
    accepted
      ? `${file.name} · ${(file.size / 1024).toFixed(0)} KB`
      : "Định dạng không hỗ trợ — chỉ nhận .xlsx hoặc .docx"
  );
  if (!accepted) showToast("File không đúng định dạng hỗ trợ.", "warning");
}

function bindFilePicker() {
  const dropzone = $("#dropzone");
  const input = $("#file-input");
  $("#browse-file").addEventListener("click", (e) => {
    e.stopPropagation();
    input.click();
  });
  dropzone.addEventListener("click", () => input.click());
  dropzone.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      input.click();
    }
  });
  ["dragenter", "dragover"].forEach((ev) =>
    dropzone.addEventListener(ev, (e) => {
      e.preventDefault();
      dropzone.classList.add("is-dragover");
    })
  );
  ["dragleave", "drop"].forEach((ev) =>
    dropzone.addEventListener(ev, (e) => {
      e.preventDefault();
      dropzone.classList.remove("is-dragover");
    })
  );
  dropzone.addEventListener("drop", (e) => {
    const file = e.dataTransfer.files[0];
    if (file) {
      input.files = e.dataTransfer.files;
      updateSelectedFile(file);
    }
  });
  input.addEventListener("change", () => {
    if (input.files[0]) updateSelectedFile(input.files[0]);
  });
}

function bindEvents() {
  $$(".source-tab").forEach((btn) => btn.addEventListener("click", () => setSource(btn.dataset.source)));
  $$(".segment").forEach((btn) => btn.addEventListener("click", () => selectType(btn.dataset.type)));
  $("#question-content").addEventListener("input", setQuestionCounter);
  $("#clear-draft").addEventListener("click", clearDraft);
  $("#check-duplicate").addEventListener("click", runDuplicateCheck);
  $("#add-question").addEventListener("click", addQuestion);
  $("#read-import").addEventListener("click", readImport);
  $("#save-import").addEventListener("click", saveImport);

  $("#select-new").addEventListener("click", () => {
    state.importRows.filter((r) => r.status === "MỚI").forEach((r) => state.selectedImport.add(r.id));
    renderImportTable();
    showToast("Đã chọn tất cả câu MỚI.");
  });

  $("#import-filters").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-filter]");
    if (!btn) return;
    state.importFilter = btn.dataset.filter;
    renderImportTable();
  });

  // Combobox học phần
  $("#course-trigger").addEventListener("click", () => {
    const isHidden = $("#course-popover").classList.contains("is-hidden");
    if (isHidden) openCoursePopover();
    else closeCoursePopover();
  });
  $("#course-search").addEventListener("input", (e) => renderCourseList(e.target.value));
  document.addEventListener("click", (e) => {
    if (!$("#course-combobox").contains(e.target)) closeCoursePopover();
  });

  // Modal thêm học phần
  $("#open-add-course").addEventListener("click", openAddCourseModal);
  $("#close-add-course").addEventListener("click", closeAddCourseModal);
  $("#cancel-add-course").addEventListener("click", closeAddCourseModal);
  $("#add-course-modal").addEventListener("click", (e) => {
    if (e.target === $("#add-course-modal")) closeAddCourseModal();
  });
  $("#add-course-form").addEventListener("submit", handleAddCourseSubmit);

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      closeCoursePopover();
      closeAddCourseModal();
    }
  });

  bindFilePicker();
}

document.addEventListener("DOMContentLoaded", () => {
  bindEvents();
  setQuestionCounter();
  renderEmptySTS();
  checkHealth();
});