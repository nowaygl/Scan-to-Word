(() => {
  const state = {
    files: [],
    selectedIndex: -1,
    orientation: "auto",
    outputDir: "",
    lastOutputs: [],
    pollTimer: null,
    nativeDropAt: 0,
  };

  const $ = (id) => document.getElementById(id);

  function getAPI() {
    return window.pywebview && window.pywebview.api ? window.pywebview.api : null;
  }

  function appendInspectedItems(items) {
    if (!items || !items.length) return;
    const existing = new Set(state.files.map((x) => x.path));
    items.forEach((item) => {
      if (item && item.path && !existing.has(item.path)) {
        state.files.push(item);
        existing.add(item.path);
      }
    });
    renderFileList();
  }

  // Called directly from Python native PyWebView drag-and-drop hook
  window.__onNativeFilesDropped = (items) => {
    state.nativeDropAt = Date.now();
    appendInspectedItems(items);
  };

  async function initApp() {
    const api = getAPI();
    if (!api) return;
    try {
      const info = await api.get_init_info();
      state.outputDir = info.default_output_dir || "";
      $("outputDir").value = state.outputDir;

      const caps = info.capabilities || {};
      const pill = $("ocrStatusPill");
      const txt = $("ocrStatusText");
      if (caps.ocr_ready) {
        pill.classList.remove("warn");
        txt.textContent = caps.ocr_message || "OCR Offline sẵn sàng";
      } else {
        pill.classList.add("warn");
        txt.textContent = caps.ocr_message || "Chế độ PDF chữ sẵn sàng (chưa cài Tesseract OCR)";
      }
    } catch (err) {
      $("ocrStatusText").textContent = "Đã sẵn sàng";
    }
  }

  function renderFileList() {
    const listEl = $("fileList");
    const dropEl = $("emptyDropzone");
    if (state.files.length === 0) {
      listEl.classList.add("hidden");
      dropEl.classList.remove("hidden");
      state.selectedIndex = -1;
      renderPreview();
      return;
    }

    dropEl.classList.add("hidden");
    listEl.classList.remove("hidden");
    listEl.innerHTML = "";

    if (state.selectedIndex < 0 || state.selectedIndex >= state.files.length) {
      state.selectedIndex = 0;
    }

    state.files.forEach((f, idx) => {
      const li = document.createElement("li");
      li.className = "file-item" + (idx === state.selectedIndex ? " selected" : "");
      const isPdf = f.kind === "pdf";
      const badgeCls = isPdf ? "pdf" : "img";
      const badgeTxt = isPdf ? "PDF" : "ẢNH";
      const layerTag = isPdf
        ? (f.has_text_layer
            ? '<span class="tag-pill">PDF chữ gốc</span>'
            : '<span class="tag-pill scan">PDF Scan</span>')
        : '<span class="tag-pill scan">Ảnh tài liệu</span>';

      li.innerHTML = `
        <div class="file-badge ${badgeCls}">${badgeTxt}</div>
        <div class="file-meta">
          <div class="file-name" title="${escapeHtml(f.name)}">${escapeHtml(f.name)}</div>
          <div class="file-sub">${f.pages} trang • ${f.width_mm}×${f.height_mm} mm • ${f.size_kb} KB ${layerTag}</div>
        </div>
        <div class="file-actions">
          <button type="button" class="mini-btn up" title="Lên">↑</button>
          <button type="button" class="mini-btn down" title="Xuống">↓</button>
          <button type="button" class="mini-btn del" title="Xóa">✕</button>
        </div>
      `;

      li.addEventListener("click", (e) => {
        if (e.target.closest(".mini-btn")) return;
        state.selectedIndex = idx;
        renderFileList();
      });

      li.querySelector(".up").addEventListener("click", () => moveFile(idx, -1));
      li.querySelector(".down").addEventListener("click", () => moveFile(idx, 1));
      li.querySelector(".del").addEventListener("click", () => removeFile(idx));
      listEl.appendChild(li);
    });

    renderPreview();
  }

  function renderPreview() {
    const emptyEl = $("previewEmpty");
    const imgEl = $("previewImg");
    const metaEl = $("previewMeta");

    if (state.selectedIndex < 0 || !state.files[state.selectedIndex]) {
      emptyEl.classList.remove("hidden");
      imgEl.classList.add("hidden");
      metaEl.textContent = "Chọn một tệp trong danh sách để xem khổ giấy & chi tiết";
      return;
    }

    const f = state.files[state.selectedIndex];
    metaEl.textContent = `${f.name} — ${f.pages} trang (${f.width_mm} × ${f.height_mm} mm)`;
    if (f.preview_b64) {
      imgEl.src = f.preview_b64;
      imgEl.classList.remove("hidden");
      emptyEl.classList.add("hidden");
    } else {
      imgEl.classList.add("hidden");
      emptyEl.classList.remove("hidden");
    }
  }

  function moveFile(idx, delta) {
    const target = idx + delta;
    if (target < 0 || target >= state.files.length) return;
    const tmp = state.files[idx];
    state.files[idx] = state.files[target];
    state.files[target] = tmp;
    state.selectedIndex = target;
    renderFileList();
  }

  function removeFile(idx) {
    state.files.splice(idx, 1);
    if (state.selectedIndex >= state.files.length) {
      state.selectedIndex = state.files.length - 1;
    }
    renderFileList();
  }

  function readFileAsDataURL(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve({ name: file.name, data_b64: reader.result });
      reader.onerror = () => reject(reader.error);
      reader.readAsDataURL(file);
    });
  }

  async function uploadBrowserFiles(fileList) {
    const api = getAPI();
    if (!api || !fileList || !fileList.length) return;
    $("progressMsg").textContent = `Đang nạp ${fileList.length} tệp...`;
    try {
      const payload = [];
      for (let i = 0; i < fileList.length; i++) {
        payload.push(await readFileAsDataURL(fileList[i]));
      }
      const res = await api.save_uploaded_files(payload);
      if (res && res.items) {
        appendInspectedItems(res.items);
      }
      $("progressMsg").textContent = "Sẵn sàng quét & chuyển đổi";
    } catch (err) {
      $("progressMsg").textContent = "Không thể đọc tệp vừa chọn.";
    }
  }

  async function addFiles() {
    const api = getAPI();
    if (!api) {
      $("fallbackFileInput").click();
      return;
    }
    try {
      const res = await api.pick_files();
      if (res && res.ok) {
        appendInspectedItems(res.items || []);
        return;
      }
      // Fallback to native HTML5 file picker if pywebview dialog ever errors
      $("fallbackFileInput").click();
    } catch (err) {
      $("fallbackFileInput").click();
    }
  }

  async function chooseFolder() {
    const api = getAPI();
    if (!api) return;
    try {
      const res = await api.pick_output_folder();
      if (res && res.ok && res.folder) {
        state.outputDir = res.folder;
        $("outputDir").value = res.folder;
      } else if (res && !res.ok && res.error) {
        alert("Không mở được hộp thoại chọn thư mục: " + res.error);
      }
    } catch (err) {
      alert("Lỗi chọn thư mục: " + err);
    }
  }

  function collectOptions() {
    const modeInput = document.querySelector('input[name="mode"]:checked');
    return {
      mode: modeInput ? modeInput.value : "auto",
      paper_size: $("paperSize").value,
      orientation: state.orientation,
      custom_w_mm: parseFloat($("customW").value) || 210,
      custom_h_mm: parseFloat($("customH").value) || 297,
      margin_preset: $("marginPreset").value,
      margin_top: parseFloat($("mTop").value) || 20,
      margin_bottom: parseFloat($("mBottom").value) || 20,
      margin_left: parseFloat($("mLeft").value) || 30,
      margin_right: parseFloat($("mRight").value) || 15,
      font_family: $("fontFamily").value,
      force_font_pt: parseFloat($("forceFontPt").value) || 0,
      fix_vn_fonts: $("fixVnFonts").checked,
      normalize_font: $("normalizeFont").checked,
      detect_tables: $("detectTables").checked,
      deskew: $("deskew").checked,
      denoise: $("denoise").checked,
      merge_output: $("mergeOutput").checked,
      output_name: $("outputName").value.trim(),
    };
  }

  async function startConvert() {
    const api = getAPI();
    if (!api) return;
    if (state.files.length === 0) {
      alert("Bạn hãy chọn hoặc kéo thả ít nhất một tệp PDF hoặc ảnh văn bản trước nhé!");
      return;
    }

    $("resultBox").classList.add("hidden");
    $("btnConvert").disabled = true;
    $("progressFill").style.width = "5%";
    $("progressPct").textContent = "5%";
    $("progressMsg").textContent = "Đang bắt đầu chuyển đổi...";

    const paths = state.files.map((f) => f.path);
    const res = await api.start_conversion(paths, state.outputDir, collectOptions());
    if (!res || !res.started) {
      $("btnConvert").disabled = false;
      alert((res && res.error) || "Không thể bắt đầu tiến trình.");
      return;
    }

    if (state.pollTimer) clearInterval(state.pollTimer);
    state.pollTimer = setInterval(async () => {
      const p = await api.get_progress();
      if (!p) return;
      $("progressFill").style.width = `${p.percent || 0}%`;
      $("progressPct").textContent = `${p.percent || 0}%`;
      $("progressMsg").textContent = p.message || "";

      if (!p.running && p.done) {
        clearInterval(state.pollTimer);
        state.pollTimer = null;
        $("btnConvert").disabled = false;
        if (p.error) {
          alert("Lỗi chuyển đổi:\n" + p.error);
        } else if (p.outputs && p.outputs.length > 0) {
          state.lastOutputs = p.outputs;
          $("resultFiles").textContent = p.outputs.join("\n");
          $("resultBox").classList.remove("hidden");
        }
      }
    }, 250);
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  // Drag & Drop handlers on the whole window & queue card
  const dropArea = $("dropTargetArea");
  let dragDepth = 0;

  window.addEventListener("dragenter", (e) => {
    e.preventDefault();
    dragDepth++;
    if (dropArea) dropArea.classList.add("drag-over");
  });

  window.addEventListener("dragover", (e) => {
    e.preventDefault();
    if (e.dataTransfer) e.dataTransfer.dropEffect = "copy";
  });

  window.addEventListener("dragleave", (e) => {
    e.preventDefault();
    dragDepth = Math.max(0, dragDepth - 1);
    if (dragDepth === 0 && dropArea) dropArea.classList.remove("drag-over");
  });

  window.addEventListener("drop", (e) => {
    e.preventDefault();
    dragDepth = 0;
    if (dropArea) dropArea.classList.remove("drag-over");

    const droppedFiles = e.dataTransfer ? Array.from(e.dataTransfer.files || []) : [];
    if (!droppedFiles.length) return;

    // Give PyWebView native drop hook 140ms to handle full paths directly;
    // if it didn't fire, fall back to HTML5 FileReader upload seamlessly.
    const beforeTs = state.nativeDropAt;
    setTimeout(() => {
      if (state.nativeDropAt > beforeTs) return;
      uploadBrowserFiles(droppedFiles);
    }, 140);
  });

  // Fallback <input type="file"> handler
  $("fallbackFileInput").addEventListener("change", (e) => {
    const list = e.target.files ? Array.from(e.target.files) : [];
    if (list.length) uploadBrowserFiles(list);
    e.target.value = "";
  });

  // Bind UI controls
  document.querySelectorAll('#modeGroup .radio-card').forEach((card) => {
    card.addEventListener("click", () => {
      document.querySelectorAll('#modeGroup .radio-card').forEach((c) => c.classList.remove("active"));
      card.classList.add("active");
    });
  });

  $("paperSize").addEventListener("change", (e) => {
    $("customPaperRow").classList.toggle("hidden", e.target.value !== "custom");
  });

  $("marginPreset").addEventListener("change", (e) => {
    $("customMarginGrid").classList.toggle("hidden", e.target.value !== "custom");
  });

  document.querySelectorAll("#orientationGroup .seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#orientationGroup .seg-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.orientation = btn.dataset.value;
    });
  });

  $("btnAddFiles").addEventListener("click", addFiles);
  $("btnAddFilesBig").addEventListener("click", addFiles);
  $("btnClearFiles").addEventListener("click", () => {
    state.files = [];
    renderFileList();
  });
  $("btnChooseFolder").addEventListener("click", chooseFolder);
  $("btnConvert").addEventListener("click", startConvert);

  $("btnOpenDocx").addEventListener("click", () => {
    const api = getAPI();
    if (api && state.lastOutputs.length > 0) api.open_path(state.lastOutputs[0]);
  });
  $("btnOpenFolder").addEventListener("click", () => {
    const api = getAPI();
    if (api && state.outputDir) api.open_path(state.outputDir);
  });

  $("btnTheme").addEventListener("click", () => {
    const root = document.documentElement;
    const isLight = root.getAttribute("data-theme") === "light";
    root.setAttribute("data-theme", isLight ? "dark" : "light");
    $("btnTheme").textContent = isLight ? "☀️" : "🌙";
  });

  $("btnAbout").addEventListener("click", () => $("aboutModal").classList.remove("hidden"));
  $("btnCloseAbout").addEventListener("click", () => $("aboutModal").classList.add("hidden"));
  $("aboutModal").addEventListener("click", (e) => {
    if (e.target === $("aboutModal")) $("aboutModal").classList.add("hidden");
  });

  window.addEventListener("pywebviewready", initApp);
  if (getAPI()) initApp();
})();
