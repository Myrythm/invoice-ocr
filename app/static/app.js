const fileInput = document.querySelector("#fileInput");
const refreshButton = document.querySelector("#refreshButton");
const copyButton = document.querySelector("#copyButton");
const documentList = document.querySelector("#documentList");
const activeTitle = document.querySelector("#activeTitle");
const activeStatus = document.querySelector("#activeStatus");
const processingTime = document.querySelector("#processingTime");
const fieldsContainer = document.querySelector("#fields");
const findingsContainer = document.querySelector("#findings");
const rawText = document.querySelector("#rawText");
const engineStatus = document.querySelector("#engineStatus");

const viewerContainer = document.querySelector("#viewerContainer");
const dragOverlay = document.querySelector("#dragOverlay");
const toastContainer = document.querySelector("#toastContainer");

// Toolbar controls
const zoomInBtn = document.querySelector("#zoomIn");
const zoomOutBtn = document.querySelector("#zoomOut");
const zoomFitBtn = document.querySelector("#zoomFit");
const rotateLeftBtn = document.querySelector("#rotateLeft");
const rotateRightBtn = document.querySelector("#rotateRight");

const zoomLevelSpan = document.querySelector("#zoomLevel");

// Action buttons
const saveFieldsButton = document.querySelector("#saveFieldsButton");
const verifyButton = document.querySelector("#verifyButton");

let activeDocumentId = null;
let activeDoc = null;
let pollTimer = null;
let dragCounter = 0;

// Transform states
let zoomScale = 1.0;
let rotateAngle = 0;
let panX = 0;
let panY = 0;
let isPanning = false;
let startX = 0;
let startY = 0;

// Pagination
let currentPage = 1;
let totalPages = 1;

const fieldLabels = [
  ["vendor_name", "Vendor"],
  ["invoice_number", "Invoice Number"],
  ["invoice_date", "Invoice Date"],
  ["due_date", "Due Date"],
  ["purchase_order", "Purchase Order"],
  ["tax_id", "Tax ID"],
  ["currency", "Currency"],
  ["subtotal", "Subtotal"],
  ["tax", "Tax"],
  ["total", "Total"],
];

// Theme Switcher Logic
const themeToggle = document.getElementById("themeToggle");
const themeIcon = document.getElementById("themeIcon");

function initTheme() {
  const savedTheme = localStorage.getItem("theme") || "dark";
  if (savedTheme === "light") {
    document.body.classList.add("light-theme");
    updateThemeIcon("light");
  } else {
    document.body.classList.remove("light-theme");
    updateThemeIcon("dark");
  }
}

function toggleTheme() {
  const isLight = document.body.classList.toggle("light-theme");
  const currentTheme = isLight ? "light" : "dark";
  localStorage.setItem("theme", currentTheme);
  updateThemeIcon(currentTheme);
}

function updateThemeIcon(theme) {
  if (theme === "light") {
    themeIcon.innerHTML = `<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>`;
    themeToggle.title = "Switch to Dark Theme";
  } else {
    themeIcon.innerHTML = `<circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/>`;
    themeToggle.title = "Switch to Light Theme";
  }
}

themeToggle.addEventListener("click", toggleTheme);
initTheme();

// Tab switching logic
const tabButtons = document.querySelectorAll(".tab-btn");
const tabContents = document.querySelectorAll(".tab-content");

tabButtons.forEach(btn => {
  btn.addEventListener("click", () => {
    const targetTab = btn.dataset.tab;
    
    tabButtons.forEach(b => b.classList.remove("active"));
    tabContents.forEach(c => c.classList.remove("active"));
    
    btn.classList.add("active");
    document.getElementById(targetTab).classList.add("active");
  });
});

function showToast(message, type = "info") {
  const toast = document.createElement("div");
  toast.className = `toast ${type}`;
  
  let icon = "";
  if (type === "success") icon = '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>';
  else if (type === "error") icon = '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="15" y1="9" x2="9" y2="15"/><line x1="9" y1="9" x2="15" y2="15"/></svg>';
  else icon = '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>';
  
  toast.innerHTML = `${icon} <span>${escapeHtml(message)}</span>`;
  toastContainer.appendChild(toast);
  
  toast.offsetHeight;
  toast.classList.add("show");
  
  setTimeout(() => {
    toast.classList.remove("show");
    setTimeout(() => toast.remove(), 300);
  }, 3000);
}

async function api(path, options = {}) {
  const response = await fetch(path, options);
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed: ${response.status}`);
  }
  return response.json();
}

function setStatus(element, status, isVerified = false) {
  if (isVerified) {
    element.className = `status-pill completed`;
    element.textContent = "Verified";
  } else {
    element.className = `status-pill ${status || "muted"}`;
    element.textContent = status || "Idle";
  }
}

function formatDate(value) {
  if (!value) return "";
  return new Intl.DateTimeFormat("en", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

function renderDocuments(documents) {
  if (!documents.length) {
    documentList.innerHTML = '<div class="empty">No documents yet.</div>';
    return;
  }

  documentList.innerHTML = documents
    .map(
      (doc) => {
        const isDocVerified = !!(doc.metadata && doc.metadata.verified);
        const statusLabel = isDocVerified ? "verified" : doc.status;
        return `
          <button class="document-row ${doc.id === activeDocumentId ? "active" : ""}" data-id="${doc.id}">
            <strong>${escapeHtml(doc.filename)}</strong>
            <small>${escapeHtml(statusLabel)} · ${formatDate(doc.updated_at)}</small>
          </button>
        `;
      },
    )
    .join("");
}

function renderDocument(doc) {
  activeDocumentId = doc.id;
  activeDoc = doc;
  activeTitle.textContent = doc.filename;
  
  const isVerified = !!(doc.metadata && doc.metadata.verified);
  setStatus(activeStatus, doc.status, isVerified);
  rawText.textContent = doc.raw_text || "";

  // Render processing time badge if exists
  if (doc.metadata && doc.metadata.processing_time_seconds !== undefined) {
    const elapsed = doc.metadata.processing_time_seconds;
    const uploadSec = doc.metadata.upload_time_seconds || 0;
    processingTime.textContent = `• Processed in ${elapsed}s (upload: ${uploadSec}s)`;
  } else {
    processingTime.textContent = "";
  }

  // Render document preview
  currentPage = 1;
  totalPages = Math.max(1, doc.metadata?.raw_pages || 1);
  renderDocumentPreview(doc);
  renderPagination();

  // Render Key Fields Form
  const extraction = doc.extraction || {};
  fieldsContainer.innerHTML = fieldLabels
    .map(([key, label]) => {
      const field = extraction[key] || {};
      const value = field.value || "";
      const confVal = field.confidence || 0.0;
      const confPct = Math.round(confVal * 100);
      
      let confClass = "high";
      if (confVal < 0.5) confClass = "low";
      else if (confVal < 0.8) confClass = "medium";
      
      return `
        <div class="field-group" data-key="${key}">
          <div class="field-header">
            <label for="field_${key}">${label}</label>
            <span class="field-conf-badge ${confClass}">${confPct}%</span>
          </div>
          <input type="text" id="field_${key}" name="${key}" class="field-input" value="${escapeHtml(value)}" />
        </div>
      `;
    })
    .join("");

  // Render Line Items Table
  renderLineItems(doc);

  // Render Findings Tab
  const findingsCountBadge = document.getElementById("findingsCount");
  if (doc.findings?.length) {
    findingsCountBadge.textContent = doc.findings.length;
    findingsCountBadge.classList.remove("hidden");
    findingsContainer.innerHTML = doc.findings
      .map((finding) => `<div class="finding ${finding.severity}">${escapeHtml(finding.message)}</div>`)
      .join("");
  } else {
    findingsCountBadge.classList.add("hidden");
    findingsContainer.innerHTML = '<div class="empty">No findings.</div>';
  }

  // Set action buttons visibility
  if (doc.status === "completed") {
    saveFieldsButton.removeAttribute("disabled");
    verifyButton.removeAttribute("disabled");
    if (isVerified) {
      verifyButton.textContent = "Verified";
      verifyButton.style.opacity = "0.7";
      verifyButton.style.pointerEvents = "none";
    } else {
      verifyButton.textContent = "Verify Document";
      verifyButton.style.opacity = "1";
      verifyButton.style.pointerEvents = "auto";
    }
  } else {
    saveFieldsButton.setAttribute("disabled", "true");
    verifyButton.setAttribute("disabled", "true");
  }

  if (doc.status === "queued" || doc.status === "processing") {
    startPolling();
  } else {
    stopPolling();
  }
}

function renderDocumentPreview(doc) {
  const ext = doc.filename.split('.').pop().toLowerCase();
  
  viewerContainer.style.cursor = "default";
  
  const imageExts = ['png', 'jpg', 'jpeg', 'tif', 'tiff', 'bmp'];
  const isImage = imageExts.includes(ext);
  const isPdf = ext === 'pdf';
  
  if (isImage || isPdf) {
    const imgUrl = isPdf
      ? `/api/documents/${doc.id}/preview?page=${currentPage}`
      : `/api/documents/${doc.id}/file`;

    viewerContainer.innerHTML = `
      <div class="canvas-wrapper" id="canvasWrapper">
        <img src="${imgUrl}" class="canvas-image" id="canvasImage" alt="Document Preview" />
      </div>
    `;
    zoomScale = 1.0;
    rotateAngle = 0;
    panX = 0;
    panY = 0;
    updateTransform();
  } else {
    viewerContainer.innerHTML = `<div class="empty-state"><p>Preview not available for ${escapeHtml(ext)}</p></div>`;
  }
}

function goToPage(page) {
  if (page < 1 || page > totalPages || page === currentPage) return;
  currentPage = page;
  renderDocumentPreview(activeDoc);
  renderPagination();
}

function renderPagination() {
  const pagination = document.getElementById("pagination");
  if (!pagination) return;

  const isPdf = activeDoc && activeDoc.filename.toLowerCase().endsWith(".pdf");
  if (!isPdf || totalPages <= 1) {
    pagination.innerHTML = "";
    pagination.style.display = "none";
    return;
  }
  pagination.style.display = "inline-flex";

  pagination.innerHTML = `
    <button class="page-nav" data-page="${currentPage - 1}" ${currentPage <= 1 ? "disabled" : ""}>◀</button>
    <span class="page-label" id="pageLabel">${currentPage} / ${totalPages}</span>
    <button class="page-nav" data-page="${currentPage + 1}" ${currentPage >= totalPages ? "disabled" : ""}>▶</button>
  `;

  pagination.querySelectorAll("[data-page]").forEach(btn => {
    btn.addEventListener("click", () => goToPage(parseInt(btn.dataset.page)));
  });

  const pageLabel = document.getElementById("pageLabel");
  if (!pageLabel) return;

  const onClickLabel = () => {
    const input = document.createElement("input");
    input.type = "number";
    input.min = 1;
    input.max = totalPages;
    input.value = currentPage;
    input.className = "page-input";
    pageLabel.replaceWith(input);
    input.focus();
    input.select();

    const finish = () => {
      const val = parseInt(input.value);
      const span = document.createElement("span");
      span.className = "page-label";
      span.id = "pageLabel";
      span.textContent = `${currentPage} / ${totalPages}`;
      input.replaceWith(span);
      span.addEventListener("click", onClickLabel);
      if (val >= 1 && val <= totalPages && val !== currentPage) {
        goToPage(val);
      }
    };

    input.addEventListener("blur", finish);
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        input.blur();
      }
      if (e.key === "Escape") {
        finish();
      }
    });
  };

  pageLabel.addEventListener("click", onClickLabel);
}

function renderLineItems(doc) {
  const lineItemsBody = document.getElementById("lineItemsBody");
  const lineItems = doc.extraction?.line_items || [];
  
  if (!lineItems.length) {
    lineItemsBody.innerHTML = `<tr><td colspan="5" class="empty">No line items extracted.</td></tr>`;
    return;
  }
  
  lineItemsBody.innerHTML = lineItems
    .map(item => {
      const desc = item.description || "";
      const qty = item.quantity || "";
      const price = item.unit_price || "";
      const amt = item.amount || "";
      const conf = item.confidence ? `${Math.round(item.confidence * 100)}%` : "n/a";
      return `
        <tr>
          <td>${escapeHtml(desc)}</td>
          <td>${escapeHtml(qty)}</td>
          <td>${escapeHtml(price)}</td>
          <td>${escapeHtml(amt)}</td>
          <td>${conf}</td>
        </tr>
      `;
    })
    .join("");
}

// Zoom and transformation engine
function updateTransform() {
  const canvasWrapper = document.getElementById("canvasWrapper");
  if (!canvasWrapper) return;
  canvasWrapper.style.transform = `translate(${panX}px, ${panY}px) scale(${zoomScale}) rotate(${rotateAngle}deg)`;
  zoomLevelSpan.textContent = `${Math.round(zoomScale * 100)}%`;
}

// Zoom / rotate buttons event listeners
zoomInBtn.addEventListener("click", () => {
  zoomScale = Math.min(4.0, zoomScale + 0.15);
  updateTransform();
});

zoomOutBtn.addEventListener("click", () => {
  zoomScale = Math.max(0.3, zoomScale - 0.15);
  updateTransform();
});

zoomFitBtn.addEventListener("click", () => {
  zoomScale = 1.0;
  rotateAngle = 0;
  panX = 0;
  panY = 0;
  updateTransform();
});

rotateLeftBtn.addEventListener("click", () => {
  rotateAngle = (rotateAngle - 90) % 360;
  updateTransform();
});

rotateRightBtn.addEventListener("click", () => {
  rotateAngle = (rotateAngle + 90) % 360;
  updateTransform();
});

// Panning inside the viewer
viewerContainer.addEventListener("mousedown", (e) => {
  const wrapper = document.getElementById("canvasWrapper");
  if (!wrapper) return;
  isPanning = true;
  startX = e.clientX - panX;
  startY = e.clientY - panY;
  viewerContainer.style.cursor = "grabbing";
  e.preventDefault();
});

window.addEventListener("mousemove", (e) => {
  if (!isPanning) return;
  panX = e.clientX - startX;
  panY = e.clientY - startY;
  updateTransform();
});

window.addEventListener("mouseup", () => {
  if (isPanning) {
    isPanning = false;
    viewerContainer.style.cursor = "default";
  }
});

async function refreshDocuments() {
  const documents = await api("/api/documents");
  renderDocuments(documents);
  if (!activeDocumentId && documents.length) {
    renderDocument(await api(`/api/documents/${documents[0].id}`));
  }
}

async function refreshActiveDocument() {
  if (!activeDocumentId) return;
  const doc = await api(`/api/documents/${activeDocumentId}`);
  renderDocument(doc);
  await refreshDocuments();
}

function startPolling() {
  if (pollTimer) return;
  pollTimer = window.setInterval(refreshActiveDocument, 1500);
}

function stopPolling() {
  if (!pollTimer) return;
  window.clearInterval(pollTimer);
  pollTimer = null;
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

async function handleFileUpload(file) {
  if (!file) return;
  showToast("Uploading document...", "info");
  try {
    const form = new FormData();
    form.append("file", file);
    const doc = await api("/api/documents", { method: "POST", body: form });
    renderDocument(doc);
    await refreshDocuments();
    startPolling();
    showToast("Document uploaded successfully!", "success");
  } catch (err) {
    showToast("Upload failed: " + err.message, "error");
  }
}

fileInput.addEventListener("change", () => {
  handleFileUpload(fileInput.files[0]);
  fileInput.value = "";
});

// Global Drag and Drop
window.addEventListener("dragenter", (e) => {
  e.preventDefault();
  dragCounter++;
  dragOverlay.classList.remove("hidden");
});

window.addEventListener("dragleave", (e) => {
  e.preventDefault();
  dragCounter--;
  if (dragCounter === 0) {
    dragOverlay.classList.add("hidden");
  }
});

window.addEventListener("dragover", (e) => e.preventDefault());

window.addEventListener("drop", (e) => {
  e.preventDefault();
  dragCounter = 0;
  dragOverlay.classList.add("hidden");
  if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
    handleFileUpload(e.dataTransfer.files[0]);
  }
});

documentList.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-id]");
  if (!button) return;
  renderDocument(await api(`/api/documents/${button.dataset.id}`));
  await refreshDocuments();
});

refreshButton.addEventListener("click", refreshDocuments);

copyButton.addEventListener("click", async () => {
  await navigator.clipboard.writeText(rawText.textContent || "");
  showToast("Transcription copied to clipboard!", "success");
});

// Manual save and verification flows
async function getFieldsPayload(isVerify = false) {
  const payload = { extraction: {} };
  fieldLabels.forEach(([key]) => {
    const input = document.getElementById(`field_${key}`);
    if (input) {
      const originalValue = (activeDoc.extraction && activeDoc.extraction[key] && activeDoc.extraction[key].value) || "";
      if (input.value !== originalValue || isVerify) {
        payload.extraction[key] = {
          value: input.value,
          confidence: 1.0 // user-defined verified confidence
        };
      }
    }
  });
  return payload;
}

saveFieldsButton.addEventListener("click", async () => {
  if (!activeDocumentId) return;
  try {
    const payload = await getFieldsPayload(false);
    const updated = await api(`/api/documents/${activeDocumentId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    showToast("Changes saved successfully!", "success");
    activeDoc = updated;
    renderDocument(updated);
    await refreshDocuments();
  } catch (err) {
    showToast("Failed to save changes: " + err.message, "error");
  }
});

verifyButton.addEventListener("click", async () => {
  if (!activeDocumentId) return;
  try {
    const payload = await getFieldsPayload(true);
    payload.metadata = { verified: true };
    const updated = await api(`/api/documents/${activeDocumentId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    showToast("Document verified successfully!", "success");
    activeDoc = updated;
    renderDocument(updated);
    await refreshDocuments();
  } catch (err) {
    showToast("Verification failed: " + err.message, "error");
  }
});

// API health checks and status checks
api("/api/health")
  .then((health) => {
    engineStatus.textContent = health.ocr_engine + " Engine Ready";
    engineStatus.classList.remove("pulse-text");
  })
  .catch(() => {
    engineStatus.textContent = "API offline";
    engineStatus.classList.remove("pulse-text");
    engineStatus.style.color = "var(--danger)";
    showToast("Warning: Backend API is offline.", "error");
  });

refreshDocuments().catch((error) => {
  documentList.innerHTML = `<div class="empty">${escapeHtml(error.message)}</div>`;
});
