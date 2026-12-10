/* kith. Workspace Controller */

const state = {
  view: "library",
  tree: { total_notes: 0, total_categories: 0, folders: [] },
  notesById: new Map(),
  collapsedFolders: new Set(),
  selectedNoteId: null,
  drawerNoteId: null,
  sort: "updated_desc",
  categoryFilter: "",
  searchQuery: "",
  searchMode: "semantic",
  searchResults: null,
  chatScope: "all",
  chatHistory: [],
  isChatMaximized: false,
  isSearching: false,
  isChatting: false,
  authEnabled: false,
  authMode: "signin",
  accessToken: null,
  userEmail: null,
  supabaseClient: null,
};

const els = {
  authView: document.getElementById("auth-view"),
  appShell: document.getElementById("app-shell"),
  googleAuthBtn: document.getElementById("google-auth-btn"),
  authTabSignin: document.getElementById("auth-tab-signin"),
  authTabSignup: document.getElementById("auth-tab-signup"),
  authForm: document.getElementById("auth-form"),
  authEmailInput: document.getElementById("auth-email-input"),
  authPasswordInput: document.getElementById("auth-password-input"),
  authSubmitBtn: document.getElementById("auth-submit-btn"),
  authFeedback: document.getElementById("auth-feedback"),
  userAccountBar: document.getElementById("user-account-bar"),
  userEmailBadge: document.getElementById("user-email-badge"),
  signOutBtn: document.getElementById("sign-out-btn"),
  seedSamplesBtn: document.getElementById("seed-samples-btn"),
  tabLibrary: document.getElementById("tab-library"),
  tabIngest: document.getElementById("tab-ingest"),
  viewLibrary: document.getElementById("view-library"),
  viewIngest: document.getElementById("view-ingest"),
  searchInput: document.getElementById("search-input"),
  searchKbd: document.getElementById("search-kbd"),
  searchClearBtn: document.getElementById("search-clear-btn"),
  searchModeToggle: document.getElementById("search-mode-toggle"),
  notesTotalCount: document.getElementById("notes-total-count"),
  categoryFilterSelect: document.getElementById("category-filter-select"),
  sortSelect: document.getElementById("sort-select"),
  newNoteBtn: document.getElementById("new-note-btn"),
  searchBanner: document.getElementById("search-banner"),
  searchBannerText: document.getElementById("search-banner-text"),
  searchResetLink: document.getElementById("search-reset-link"),
  treeBody: document.getElementById("note-tree-body"),
  treeEmpty: document.getElementById("tree-empty-state"),
  stripMeta: document.getElementById("strip-meta"),
  stripDivider: document.getElementById("strip-divider"),
  stripSummary: document.getElementById("strip-summary"),
  stripFilename: document.getElementById("strip-filename"),
  stripOpenBtn: document.getElementById("strip-open-btn"),
  chatScopeSelect: document.getElementById("chat-scope-select"),
  chatIndexedCount: document.getElementById("chat-indexed-count"),
  chatMaximizeBtn: document.getElementById("chat-maximize-btn"),
  chatMaxIcon: document.getElementById("chat-max-icon"),
  chatThread: document.getElementById("chat-thread"),
  chatEmpty: document.getElementById("chat-empty"),
  chatForm: document.getElementById("chat-form"),
  chatInput: document.getElementById("chat-input"),
  chatSendBtn: document.getElementById("chat-send-btn"),
  composerAttachBtn: document.getElementById("composer-attach-btn"),
  ingestBackBtn: document.getElementById("ingest-back-btn"),
  fileDropzone: document.getElementById("file-dropzone"),
  fileInput: document.getElementById("file-input"),
  uploadFeedback: document.getElementById("upload-feedback"),
  createNoteForm: document.getElementById("create-note-form"),
  noteTitleInput: document.getElementById("note-title-input"),
  noteCategoryInput: document.getElementById("note-category-input"),
  noteContentInput: document.getElementById("note-content-input"),
  createNoteSubmit: document.getElementById("create-note-submit"),
  createFeedback: document.getElementById("create-feedback"),
  pipelineCard: document.getElementById("pipeline-card"),
  ingestResultCard: document.getElementById("ingest-result-card"),
  resultTitle: document.getElementById("result-title"),
  resultSummary: document.getElementById("result-summary"),
  resultMeta: document.getElementById("result-meta"),
  resultViewBtn: document.getElementById("result-view-btn"),
  drawerBackdrop: document.getElementById("drawer-backdrop"),
  readerDrawer: document.getElementById("reader-drawer"),
  drawerCloseBtn: document.getElementById("drawer-close-btn"),
  drawerFilename: document.getElementById("drawer-filename"),
  drawerTitle: document.getElementById("drawer-title"),
  drawerCategory: document.getElementById("drawer-category"),
  drawerTopic: document.getElementById("drawer-topic"),
  drawerChunks: document.getElementById("drawer-chunks"),
  drawerSummary: document.getElementById("drawer-summary"),
  drawerKeywords: document.getElementById("drawer-keywords"),
  drawerContent: document.getElementById("drawer-content"),
  drawerAskBtn: document.getElementById("drawer-ask-btn"),
  drawerReindexBtn: document.getElementById("drawer-reindex-btn"),
  drawerDeleteBtn: document.getElementById("drawer-delete-btn"),
  drawerDeleteConfirm: document.getElementById("drawer-delete-confirm"),
  drawerDeleteCancel: document.getElementById("drawer-delete-cancel"),
  drawerDeleteYes: document.getElementById("drawer-delete-yes"),
};

const ICONS = {
  chevron: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="m6 9 6 6 6-6"/></svg>`,
  folder: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/></svg>`,
  file: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/></svg>`,
  open: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7Z"/><circle cx="12" cy="12" r="3"/></svg>`,
  maximize: `<polyline points="15 3 21 3 21 9" /><polyline points="9 21 3 21 3 15" /><line x1="21" y1="3" x2="14" y2="10" /><line x1="3" y1="21" x2="10" y2="14" />`,
  minimize: `<polyline points="4 14 10 14 10 20" /><polyline points="20 10 14 10 14 4" /><line x1="14" y1="10" x2="21" y2="3" /><line x1="3" y1="21" x2="10" y2="14" />`,
};

function escapeHtml(text) {
  return String(text)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function splitFilename(filename) {
  const dotIdx = filename.lastIndexOf(".");
  if (dotIdx <= 0) {
    return { stem: filename, ext: "" };
  }
  return {
    stem: filename.slice(0, dotIdx),
    ext: filename.slice(dotIdx),
  };
}

function parseUtcDate(isoString) {
  if (!isoString) return null;
  const raw = String(isoString).trim();
  const hasTz = /(?:Z|[+-]\d{2}:\d{2})$/i.test(raw);
  const parsed = new Date(hasTz ? raw : `${raw}Z`);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
}

function formatRelativeTime(isoString) {
  const date = parseUtcDate(isoString);
  if (!date) return "just now";
  const diffSec = Math.max(0, Math.floor((Date.now() - date.getTime()) / 1000));
  if (diffSec < 60) return "just now";
  const mins = Math.floor(diffSec / 60);
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  const days = Math.floor(hrs / 24);
  if (days < 30) return `${days}d ago`;
  return date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

function formatExactTime(isoString) {
  const date = parseUtcDate(isoString);
  if (!date) return "";
  return date.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function renderSimpleMarkdown(raw) {
  const escaped = escapeHtml(raw).replace(/&lt;br\s*\/?&gt;/gi, "<br>");
  const lines = escaped.split("\n");
  const html = [];
  let inList = false;
  let inCode = false;
  let codeLines = [];

  const flushList = () => {
    if (inList) {
      html.push("</ul>");
      inList = false;
    }
  };

  const formatInline = (text) =>
    text
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");

  const formatTableCell = (rawCell) => {
    const segments = rawCell
      .trim()
      .split(/<br>/i)
      .map((s) => s.trim())
      .filter(Boolean);
    if (segments.length === 0) return "";
    const bulletRegex = /^(?:•|[-*+])\s+/;
    if (segments.some((s) => bulletRegex.test(s))) {
      const parts = [];
      let bulletItems = [];
      const flushBullets = () => {
        if (bulletItems.length) {
          parts.push(`<ul class="table-bullets">${bulletItems.map((b) => `<li>${b}</li>`).join("")}</ul>`);
          bulletItems = [];
        }
      };
      for (const seg of segments) {
        if (bulletRegex.test(seg)) {
          bulletItems.push(formatInline(seg.replace(bulletRegex, "")));
        } else {
          flushBullets();
          parts.push(`<span class="cell-line">${formatInline(seg)}</span>`);
        }
      }
      flushBullets();
      return parts.join("");
    }
    return segments.map((s) => formatInline(s)).join("<br>");
  };

  const isTableRow = (ln) => ln.trim().startsWith("|") && ln.trim().endsWith("|");
  const isTableSep = (ln) => /^\|[\s:-]+(\|[\s:-]+)+\|?$/.test(ln.trim());
  const parseCells = (ln) =>
    ln
      .trim()
      .replace(/^\|/, "")
      .replace(/\|$/, "")
      .split("|")
      .map((c) => formatTableCell(c));

  for (let i = 0; i < lines.length; i += 1) {
    const line = lines[i];
    if (line.startsWith("```")) {
      flushList();
      if (!inCode) {
        inCode = true;
        codeLines = [];
      } else {
        html.push(`<pre><code>${codeLines.join("\n")}</code></pre>`);
        inCode = false;
      }
      continue;
    }

    if (inCode) {
      codeLines.push(line);
      continue;
    }

    const trimmed = line.trim();
    if (!trimmed) {
      flushList();
      continue;
    }

    // Markdown table block
    if (isTableRow(trimmed) && i + 1 < lines.length && isTableSep(lines[i + 1])) {
      flushList();
      const headers = parseCells(trimmed);
      i += 1; // skip separator
      const rows = [];
      while (i + 1 < lines.length && isTableRow(lines[i + 1])) {
        i += 1;
        rows.push(parseCells(lines[i]));
      }
      const thead = `<thead><tr>${headers.map((h) => `<th>${h}</th>`).join("")}</tr></thead>`;
      const tbody = `<tbody>${rows
        .map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join("")}</tr>`)
        .join("")}</tbody>`;
      html.push(`<div class="table-wrap"><table>${thead}${tbody}</table></div>`);
      continue;
    }

    const formatted = formatInline(trimmed);

    if (trimmed.startsWith("### ")) {
      flushList();
      html.push(`<h3>${formatted.slice(4)}</h3>`);
    } else if (trimmed.startsWith("## ")) {
      flushList();
      html.push(`<h2>${formatted.slice(3)}</h2>`);
    } else if (trimmed.startsWith("# ")) {
      flushList();
      html.push(`<h1>${formatted.slice(2)}</h1>`);
    } else if (/^(?:[-*+•]|\d+\.)\s+/.test(trimmed)) {
      if (!inList) {
        html.push("<ul>");
        inList = true;
      }
      const itemText = formatted.replace(/^(?:[-*+•]|\d+\.)\s+/, "");
      html.push(`<li>${itemText}</li>`);
    } else {
      flushList();
      html.push(`<p>${formatted}</p>`);
    }
  }

  flushList();
  if (inCode && codeLines.length) {
    html.push(`<pre><code>${codeLines.join("\n")}</code></pre>`);
  }
  return html.join("");
}

function switchView(viewName) {
  state.view = viewName;
  const isLibrary = viewName === "library";
  if (els.appShell) {
    els.appShell.setAttribute("data-view", viewName);
  }
  const mobileTabBar = document.getElementById("mobile-tab-bar");
  if (mobileTabBar) {
    mobileTabBar.classList.toggle("hidden", !isLibrary);
  }
  els.viewLibrary.classList.toggle("hidden", !isLibrary);
  els.viewIngest.classList.toggle("hidden", isLibrary);
  els.tabLibrary.classList.toggle("is-active", isLibrary);
  els.tabIngest.classList.toggle("is-active", !isLibrary);
  els.tabLibrary.setAttribute("aria-selected", String(isLibrary));
  els.tabIngest.setAttribute("aria-selected", String(!isLibrary));
}

function setChatMaximized(maximized) {
  state.isChatMaximized = Boolean(maximized);
  els.viewLibrary.classList.toggle("is-chat-maximized", state.isChatMaximized);
  if (els.appShell) {
    els.appShell.classList.toggle("is-chat-fullscreen", state.isChatMaximized);
  }
  els.chatMaximizeBtn.classList.toggle("is-active", state.isChatMaximized);
  els.chatMaximizeBtn.setAttribute("aria-pressed", String(state.isChatMaximized));
  els.chatMaximizeBtn.setAttribute(
    "aria-label",
    state.isChatMaximized ? "Restore split view" : "Maximize chat"
  );
  els.chatMaximizeBtn.setAttribute(
    "title",
    state.isChatMaximized ? "Restore split view" : "Maximize chat"
  );
  els.chatMaxIcon.innerHTML = state.isChatMaximized ? ICONS.minimize : ICONS.maximize;
}

function apiFetch(url, options = {}) {
  const headers = new Headers(options.headers || {});
  if (state.accessToken) {
    headers.set("Authorization", `Bearer ${state.accessToken}`);
  }
  return fetch(url, { ...options, headers });
}

async function fetchTree() {
  const res = await apiFetch(`/api/notes/tree?sort=${encodeURIComponent(state.sort)}`);
  if (!res.ok) throw new Error("Failed to load notes tree.");
  const data = await res.json();
  state.tree = data;
  state.notesById.clear();

  for (const folder of data.folders) {
    for (const note of folder.notes) {
      state.notesById.set(note.id, note);
    }
  }

  els.notesTotalCount.textContent = String(data.total_notes);
  els.chatIndexedCount.textContent = `${data.total_notes} indexed`;
  populateFilterAndScopeSelects();

  if (state.selectedNoteId && state.notesById.has(state.selectedNoteId)) {
    updateMetadataStrip(state.notesById.get(state.selectedNoteId));
  } else if (data.folders.length > 0 && data.folders[0].notes.length > 0) {
    selectNote(data.folders[0].notes[0].id, false);
  } else {
    updateMetadataStrip(null);
  }

  renderTree();
}

function populateFilterAndScopeSelects() {
  const currentCat = state.categoryFilter;
  const currentScope = state.chatScope;

  els.categoryFilterSelect.innerHTML = `<option value="">All folders</option>`;
  els.chatScopeSelect.innerHTML = `<option value="all">All notes</option>`;

  const folderNames = state.tree.folders.map((f) => f.name);
  for (const folder of state.tree.folders) {
    const optFilter = document.createElement("option");
    optFilter.value = folder.name;
    optFilter.textContent = `${folder.name} (${folder.note_count})`;
    els.categoryFilterSelect.appendChild(optFilter);

    const optScope = document.createElement("option");
    optScope.value = `cat:${folder.name}`;
    optScope.textContent = `Folder: ${folder.name}`;
    els.chatScopeSelect.appendChild(optScope);
  }

  if (state.notesById.size > 0) {
    const noteGroup = document.createElement("optgroup");
    noteGroup.label = "Notes";
    for (const note of state.notesById.values()) {
      const optNote = document.createElement("option");
      optNote.value = `note:${note.id}`;
      optNote.textContent = note.filename;
      noteGroup.appendChild(optNote);
    }
    els.chatScopeSelect.appendChild(noteGroup);
  }

  els.categoryFilterSelect.value = folderNames.includes(currentCat) ? currentCat : "";
  state.categoryFilter = els.categoryFilterSelect.value;

  const hasScopeOption = Array.from(els.chatScopeSelect.options).some((o) => o.value === currentScope);
  els.chatScopeSelect.value = hasScopeOption ? currentScope : "all";
  state.chatScope = els.chatScopeSelect.value;
}

function renderTree() {
  els.treeBody.innerHTML = "";

  if (state.searchResults !== null) {
    renderSearchResults();
    return;
  }

  els.searchBanner.classList.add("hidden");
  const visibleFolders = state.tree.folders.filter(
    (f) => !state.categoryFilter || f.name === state.categoryFilter
  );

  if (visibleFolders.length === 0) {
    els.treeEmpty.classList.remove("hidden");
    return;
  }
  els.treeEmpty.classList.add("hidden");

  for (const folder of visibleFolders) {
    const isCollapsed = state.collapsedFolders.has(folder.name);
    const folderTr = document.createElement("tr");
    folderTr.className = "folder-row";
    folderTr.innerHTML = `
      <td>
        <div class="folder-cell">
          <span class="folder-chevron ${isCollapsed ? "is-collapsed" : ""}">${ICONS.chevron}</span>
          <span class="row-icon">${ICONS.folder}</span>
          <span>${escapeHtml(folder.name)}</span>
          <span class="folder-count">${folder.note_count}</span>
        </div>
      </td>
      <td><span class="muted-text mono">—</span></td>
      <td><span class="muted-text mono" title="${escapeHtml(formatExactTime(folder.updated_at))}">${escapeHtml(formatRelativeTime(folder.updated_at))}</span></td>
      <td><span class="muted-text mono">—</span></td>
    `;
    folderTr.addEventListener("click", () => {
      if (state.collapsedFolders.has(folder.name)) {
        state.collapsedFolders.delete(folder.name);
      } else {
        state.collapsedFolders.add(folder.name);
      }
      renderTree();
    });
    els.treeBody.appendChild(folderTr);

    if (!isCollapsed) {
      for (const note of folder.notes) {
        els.treeBody.appendChild(buildNoteRow(note, { flat: false }));
      }
    }
  }
}

function renderSearchResults() {
  const results = state.searchResults || [];
  els.searchBanner.classList.remove("hidden");
  const modeLabel = state.searchMode === "semantic" ? "Semantic" : "Keyword";
  els.searchBannerText.textContent = `${modeLabel} · "${state.searchQuery}" (${results.length})`;

  if (results.length === 0) {
    els.treeEmpty.classList.remove("hidden");
    return;
  }
  els.treeEmpty.classList.add("hidden");

  for (const item of results) {
    if (state.categoryFilter && item.note.category !== state.categoryFilter) {
      continue;
    }
    els.treeBody.appendChild(
      buildNoteRow(item.note, {
        flat: true,
        similarity: item.similarity,
        snippet: item.snippet,
        matchedSection: item.matched_section,
      })
    );
  }

  if (els.treeBody.children.length === 0) {
    els.treeEmpty.classList.remove("hidden");
  }
}

function buildNoteRow(note, opts = {}) {
  const tr = document.createElement("tr");
  tr.className = "note-row";
  tr.dataset.noteId = note.id;
  if (state.selectedNoteId === note.id) {
    tr.classList.add("is-selected");
  }

  const { stem, ext } = splitFilename(note.filename);
  const snippetHtml = opts.snippet
    ? `<span class="search-snippet-line">${opts.matchedSection ? `[${escapeHtml(opts.matchedSection)}] ` : ""}${escapeHtml(opts.snippet)}</span>`
    : "";

  const statusHtml =
    typeof opts.similarity === "number"
      ? `<span class="similarity-pill">${opts.similarity.toFixed(2)}</span>`
      : `<span class="status-pill"><span class="status-dot"></span><span>${escapeHtml(note.status)}</span></span>`;

  tr.innerHTML = `
    <td>
      <div class="note-name-cell ${opts.flat ? "is-flat" : ""}">
        <span class="row-icon">${ICONS.file}</span>
        <div class="note-filename-wrap">
          <div class="note-title-line">
            <span class="note-stem">${escapeHtml(stem)}</span><span class="note-ext">${escapeHtml(ext)}</span>
          </div>
          ${snippetHtml}
        </div>
        <button type="button" class="row-inspect-btn" title="Read" aria-label="Read ${escapeHtml(note.filename)}">
          ${ICONS.open}
        </button>
      </div>
    </td>
    <td><span class="topic-pill">${escapeHtml(note.topic_tag)}</span></td>
    <td><span class="muted-text mono" title="${escapeHtml(formatExactTime(note.updated_at))}">${escapeHtml(formatRelativeTime(note.updated_at))}</span></td>
    <td>${statusHtml}</td>
  `;

  tr.addEventListener("click", (e) => {
    if (e.target.closest(".row-inspect-btn") || window.innerWidth <= 768) {
      openNoteDrawer(note.id);
      return;
    }
    selectNote(note.id, false);
  });

  tr.addEventListener("dblclick", () => {
    openNoteDrawer(note.id);
  });

  return tr;
}

function selectNote(noteId, scrollIntoView = false) {
  state.selectedNoteId = noteId;
  const note = state.notesById.get(noteId) || null;
  updateMetadataStrip(note);

  for (const row of els.treeBody.querySelectorAll(".note-row")) {
    const match = row.dataset.noteId === noteId;
    row.classList.toggle("is-selected", match);
    if (match && scrollIntoView) {
      row.scrollIntoView({ block: "nearest", behavior: "smooth" });
    }
  }
}

function updateMetadataStrip(note) {
  if (!note) {
    els.stripMeta.textContent = "Select a note";
    els.stripDivider.classList.add("hidden");
    els.stripSummary.textContent = "";
    els.stripFilename.textContent = "";
    els.stripOpenBtn.classList.add("hidden");
    return;
  }

  els.stripMeta.textContent = `${note.chunk_count} ${note.chunk_count === 1 ? "chunk" : "chunks"}`;
  els.stripDivider.classList.remove("hidden");
  els.stripSummary.textContent = note.summary || "";
  els.stripFilename.textContent = note.filename;
  els.stripOpenBtn.classList.remove("hidden");
}

async function openNoteDrawer(noteId) {
  selectNote(noteId, true);
  const res = await apiFetch(`/api/notes/${encodeURIComponent(noteId)}`);
  if (!res.ok) return;
  const note = await res.json();
  state.drawerNoteId = note.id;

  els.drawerFilename.textContent = note.filename;
  els.drawerTitle.textContent = note.title;
  els.drawerCategory.textContent = note.category;
  els.drawerTopic.textContent = note.topic_tag;
  els.drawerChunks.textContent = `${note.chunk_count} chunks · Updated ${formatRelativeTime(note.updated_at)}`;
  els.drawerChunks.title = `Created ${formatExactTime(note.created_at)} · Updated ${formatExactTime(note.updated_at)}`;
  els.drawerSummary.textContent = note.summary;
  els.drawerKeywords.innerHTML = note.keywords
    .map((kw) => `<span class="kw-chip">${escapeHtml(kw)}</span>`)
    .join("");
  els.drawerContent.innerHTML = renderSimpleMarkdown(note.content);
  els.drawerDeleteConfirm.classList.add("hidden");

  els.drawerBackdrop.classList.remove("hidden");
  els.readerDrawer.classList.add("is-open");
  els.readerDrawer.setAttribute("aria-hidden", "false");
}

function closeNoteDrawer() {
  state.drawerNoteId = null;
  els.drawerBackdrop.classList.add("hidden");
  els.readerDrawer.classList.remove("is-open");
  els.readerDrawer.setAttribute("aria-hidden", "true");
  els.drawerDeleteConfirm.classList.add("hidden");
}

let searchDebounceTimer = null;

async function runSearch(query) {
  const trimmed = query.trim();
  state.searchQuery = trimmed;
  els.searchClearBtn.classList.toggle("hidden", !trimmed);
  els.searchKbd.classList.toggle("hidden", Boolean(trimmed));

  if (!trimmed) {
    state.searchResults = null;
    renderTree();
    return;
  }

  state.isSearching = true;
  try {
    const params = new URLSearchParams({
      q: trimmed,
      mode: state.searchMode,
      limit: "20",
    });
    const res = await apiFetch(`/api/search?${params.toString()}`);
    if (!res.ok) throw new Error("Search failed");
    const data = await res.json();
    state.searchResults = data.results;
    if (window.innerWidth <= 1024) {
      switchView("library");
      setMobileTab("notes");
    }
    renderTree();
  } catch (err) {
    console.error(err);
  } finally {
    state.isSearching = false;
  }
}

function parseChatScope() {
  const val = state.chatScope;
  if (val.startsWith("cat:")) {
    return { category_filter: val.slice(4), note_id_filter: null };
  }
  if (val.startsWith("note:")) {
    return { category_filter: null, note_id_filter: val.slice(5) };
  }
  return { category_filter: null, note_id_filter: null };
}

function renderFormattedAnswer(answerText, sources) {
  const renderedHtml = renderSimpleMarkdown(answerText);
  return renderedHtml.replace(/\[(\d+)\]([.,;:?!]?)/g, (_match, numStr, punct) => {
    const idx = Number(numStr);
    const matchingSource = sources.find((s) => s.index === idx);
    if (!matchingSource) return `[${numStr}]${punct || ""}`;
    const btn = `<button type="button" class="cite-badge" data-note-id="${escapeHtml(matchingSource.note_id)}" title="${escapeHtml(matchingSource.note_filename)} — ${escapeHtml(matchingSource.section)}">[${numStr}]</button>`;
    return punct ? `<span class="cite-wrap">${btn}${punct}</span>` : btn;
  });
}

function appendChatMessage(role, content, extra = {}) {
  els.chatEmpty.classList.add("hidden");

  if (role === "user") {
    const div = document.createElement("div");
    div.className = "msg-user";
    div.textContent = content;
    els.chatThread.appendChild(div);
    els.chatThread.scrollTop = els.chatThread.scrollHeight;
    return div;
  }

  const card = document.createElement("div");
  card.className = "msg-assistant";
  const sources = extra.sources || [];
  const answerHtml = renderFormattedAnswer(content, sources);

  const referencesBody = sources.length
    ? sources
        .map(
          (s) => `
          <button type="button" class="source-item" data-note-id="${escapeHtml(s.note_id)}">
            <span class="source-left">
              <span class="source-idx">${String(s.index).padStart(2, "0")}</span>
              <span class="source-meta">${escapeHtml(s.section)} · ${escapeHtml(s.note_filename)}</span>
            </span>
            <span class="source-score">${s.similarity.toFixed(2)} ↗</span>
          </button>
        `
        )
        .join("")
    : `<div class="sources-empty">No matching references in selected scope.</div>`;

  const cachePillHtml = extra.cacheHit ? `<span class="cache-hit-badge">Cached</span>` : "";

  card.innerHTML = `
    <div class="msg-assistant-head">
      <span class="msg-brand">kith<span class="wordmark-dot">.</span></span>
      <span class="msg-head-meta">
        ${cachePillHtml}
        <span class="mono">${escapeHtml(extra.scopeLabel || "All notes")}</span>
      </span>
    </div>
    <div class="msg-prose">${answerHtml}</div>
    <div class="sources-box">
      <div class="sources-label">References</div>
      ${referencesBody}
    </div>
    <div class="msg-footer">
      <button type="button" class="copy-btn">Copy</button>
    </div>
  `;

  card.querySelectorAll(".cite-badge, .source-item").forEach((btn) => {
    btn.addEventListener("click", () => {
      const targetNoteId = btn.dataset.noteId;
      if (targetNoteId) {
        switchView("library");
        openNoteDrawer(targetNoteId);
      }
    });
  });

  const copyBtn = card.querySelector(".copy-btn");
  copyBtn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(content);
      copyBtn.textContent = "Copied";
      setTimeout(() => {
        copyBtn.textContent = "Copy";
      }, 1500);
    } catch {
      copyBtn.textContent = "Failed";
    }
  });

  els.chatThread.appendChild(card);
  els.chatThread.scrollTop = els.chatThread.scrollHeight;
  return card;
}

async function submitChat(queryText) {
  const query = queryText.trim();
  if (!query || state.isChatting) return;

  state.isChatting = true;
  els.chatSendBtn.disabled = true;
  els.chatInput.value = "";
  autoSizeComposer();

  appendChatMessage("user", query);
  const loadingCard = document.createElement("div");
  loadingCard.className = "msg-assistant";
  loadingCard.innerHTML = `<div class="msg-prose muted-text">Searching notes...</div>`;
  els.chatThread.appendChild(loadingCard);
  els.chatThread.scrollTop = els.chatThread.scrollHeight;

  try {
    const scope = parseChatScope();
    const res = await apiFetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        query,
        category_filter: scope.category_filter,
        note_id_filter: scope.note_id_filter,
        session_id: state.activeSessionId || null,
        history: state.chatHistory.slice(-8),
      }),
    });
    loadingCard.remove();
    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      appendChatMessage("assistant", errData.detail || "Unable to complete RAG query.", {
        sources: [],
        scopeLabel: "Error",
      });
      return;
    }
    const data = await res.json();
    if (data.session_id) {
      state.activeSessionId = data.session_id;
      const titleEl = document.getElementById("chat-thread-title");
      if (titleEl) titleEl.textContent = data.session_title || "New chat";
      if (typeof loadChatSessions === "function") loadChatSessions(false);
    }
    state.chatHistory.push({ role: "user", content: query });
    state.chatHistory.push({ role: "assistant", content: data.answer });
    if (state.chatHistory.length > 16) {
      state.chatHistory = state.chatHistory.slice(-16);
    }
    appendChatMessage("assistant", data.answer, {
      sources: data.sources,
      scopeLabel: data.scope_label,
      cacheHit: Boolean(data.cache_hit),
    });
  } catch (err) {
    loadingCard.remove();
    appendChatMessage("assistant", "Network error while querying notes.", {
      sources: [],
      scopeLabel: "Error",
    });
  } finally {
    state.isChatting = false;
    els.chatSendBtn.disabled = false;
  }
}

function autoSizeComposer() {
  els.chatInput.style.height = "auto";
  els.chatInput.style.height = `${Math.min(120, els.chatInput.scrollHeight)}px`;
}

function setPipelineStage(activeStage) {
  const stages = ["extract", "classify", "embed", "indexed"];
  const activeIdx = stages.indexOf(activeStage);
  els.pipelineCard.querySelectorAll(".pipeline-step").forEach((stepEl) => {
    const idx = stages.indexOf(stepEl.dataset.stage);
    stepEl.classList.remove("is-active", "is-done");
    if (activeIdx === -1) return;
    if (activeStage === "indexed") {
      stepEl.classList.add("is-done");
    } else if (idx < activeIdx) {
      stepEl.classList.add("is-done");
    } else if (idx === activeIdx) {
      stepEl.classList.add("is-active");
    }
  });
}

function showIngestResult(note) {
  els.resultTitle.textContent = `${note.title} (${note.filename})`;
  els.resultSummary.textContent = note.summary;
  els.resultMeta.textContent = `${note.category} · ${note.topic_tag} · ${note.chunk_count} chunks · ${note.keywords.join(", ")}`;
  els.ingestResultCard.classList.remove("hidden");
  els.resultViewBtn.onclick = async () => {
    switchView("library");
    await fetchTree();
    openNoteDrawer(note.id);
  };
}

function showFeedback(el, message, isError = false) {
  el.textContent = message;
  el.classList.toggle("is-error", isError);
  el.classList.remove("hidden");
}

async function handleFileUpload(file) {
  if (!file) return;
  els.uploadFeedback.classList.add("hidden");
  els.ingestResultCard.classList.add("hidden");

  setPipelineStage("extract");
  const timerClassify = setTimeout(() => setPipelineStage("classify"), 250);
  const timerEmbed = setTimeout(() => setPipelineStage("embed"), 650);

  const formData = new FormData();
  formData.append("file", file);

  try {
    const res = await apiFetch("/api/notes/upload", { method: "POST", body: formData });
    clearTimeout(timerClassify);
    clearTimeout(timerEmbed);
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      setPipelineStage("");
      showFeedback(els.uploadFeedback, err.detail || "Upload failed.", true);
      return;
    }
    const note = await res.json();
    setPipelineStage("indexed");
    showIngestResult(note);
    await fetchTree();
  } catch {
    clearTimeout(timerClassify);
    clearTimeout(timerEmbed);
    setPipelineStage("");
    showFeedback(els.uploadFeedback, "Network error during upload.", true);
  } finally {
    els.fileInput.value = "";
  }
}

function bindEvents() {
  els.tabLibrary.addEventListener("click", () => switchView("library"));
  els.tabIngest.addEventListener("click", () => switchView("ingest"));
  els.newNoteBtn.addEventListener("click", () => {
    switchView("ingest");
    els.noteTitleInput.focus();
  });
  els.composerAttachBtn.addEventListener("click", () => switchView("ingest"));
  els.ingestBackBtn.addEventListener("click", () => switchView("library"));

  els.chatMaximizeBtn.addEventListener("click", () => {
    setChatMaximized(!state.isChatMaximized);
  });

  // Global ⌘K / Ctrl+K shortcut and Escape handling
  document.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      if (state.isChatMaximized) setChatMaximized(false);
      switchView("library");
      els.searchInput.focus();
      els.searchInput.select();
    } else if (e.key === "Escape") {
      if (els.readerDrawer.classList.contains("is-open")) {
        closeNoteDrawer();
      } else if (state.isChatMaximized) {
        setChatMaximized(false);
      } else if (document.activeElement === els.searchInput && els.searchInput.value) {
        els.searchInput.value = "";
        runSearch("");
      }
    }
  });

  els.searchInput.addEventListener("input", () => {
    clearTimeout(searchDebounceTimer);
    searchDebounceTimer = setTimeout(() => runSearch(els.searchInput.value), 180);
  });

  els.searchClearBtn.addEventListener("click", () => {
    els.searchInput.value = "";
    runSearch("");
    els.searchInput.focus();
  });

  els.searchResetLink.addEventListener("click", () => {
    els.searchInput.value = "";
    runSearch("");
  });

  els.searchModeToggle.addEventListener("click", () => {
    state.searchMode = state.searchMode === "semantic" ? "keyword" : "semantic";
    const isSemantic = state.searchMode === "semantic";
    els.searchModeToggle.textContent = isSemantic ? "Semantic" : "Keyword";
    els.searchModeToggle.classList.toggle("is-semantic", isSemantic);
    els.searchModeToggle.setAttribute("aria-pressed", String(isSemantic));
    if (els.searchInput.value.trim()) {
      runSearch(els.searchInput.value);
    }
  });

  els.categoryFilterSelect.addEventListener("change", () => {
    state.categoryFilter = els.categoryFilterSelect.value;
    renderTree();
  });

  els.sortSelect.addEventListener("change", () => {
    state.sort = els.sortSelect.value;
    fetchTree();
  });

  els.stripOpenBtn.addEventListener("click", () => {
    if (state.selectedNoteId) openNoteDrawer(state.selectedNoteId);
  });

  els.chatScopeSelect.addEventListener("change", () => {
    state.chatScope = els.chatScopeSelect.value;
    state.chatHistory = [];
  });

  els.chatInput.addEventListener("input", autoSizeComposer);
  els.chatInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submitChat(els.chatInput.value);
    }
  });

  els.chatForm.addEventListener("submit", (e) => {
    e.preventDefault();
    submitChat(els.chatInput.value);
  });

  document.querySelectorAll(".suggestion-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      submitChat(chip.dataset.prompt || "");
    });
  });

  // Dropzone & file input
  els.fileDropzone.addEventListener("click", () => els.fileInput.click());
  els.fileDropzone.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      els.fileInput.click();
    }
  });
  els.fileInput.addEventListener("change", () => {
    if (els.fileInput.files && els.fileInput.files[0]) {
      handleFileUpload(els.fileInput.files[0]);
    }
  });
  els.fileDropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    els.fileDropzone.classList.add("is-dragover");
  });
  els.fileDropzone.addEventListener("dragleave", () => {
    els.fileDropzone.classList.remove("is-dragover");
  });
  els.fileDropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    els.fileDropzone.classList.remove("is-dragover");
    const file = e.dataTransfer?.files?.[0];
    if (file) handleFileUpload(file);
  });

  // Create raw Markdown note
  els.createNoteForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    els.createFeedback.classList.add("hidden");
    els.ingestResultCard.classList.add("hidden");

    const title = els.noteTitleInput.value.trim();
    const category = els.noteCategoryInput.value.trim() || null;
    const content = els.noteContentInput.value.trim();
    if (!title || !content) return;

    els.createNoteSubmit.disabled = true;
    setPipelineStage("classify");
    const timerEmbed = setTimeout(() => setPipelineStage("embed"), 350);

    try {
      const res = await apiFetch("/api/notes/create", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title, content, category }),
      });
      clearTimeout(timerEmbed);
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        setPipelineStage("");
        showFeedback(els.createFeedback, err.detail || "Failed to create note.", true);
        return;
      }
      const note = await res.json();
      setPipelineStage("indexed");
      showIngestResult(note);
      els.createNoteForm.reset();
      await fetchTree();
    } catch {
      clearTimeout(timerEmbed);
      setPipelineStage("");
      showFeedback(els.createFeedback, "Network error while saving note.", true);
    } finally {
      els.createNoteSubmit.disabled = false;
    }
  });

  // Reader drawer actions
  els.drawerCloseBtn.addEventListener("click", closeNoteDrawer);
  els.drawerBackdrop.addEventListener("click", closeNoteDrawer);

  els.drawerAskBtn.addEventListener("click", () => {
    if (!state.drawerNoteId) return;
    const scopeVal = `note:${state.drawerNoteId}`;
    state.chatScope = scopeVal;
    els.chatScopeSelect.value = scopeVal;
    closeNoteDrawer();
    switchView("library");
    els.chatInput.focus();
  });

  els.drawerReindexBtn.addEventListener("click", async () => {
    if (!state.drawerNoteId) return;
    els.drawerReindexBtn.disabled = true;
    els.drawerReindexBtn.textContent = "Re-indexing...";
    try {
      const res = await apiFetch(`/api/notes/${encodeURIComponent(state.drawerNoteId)}/reindex`, {
        method: "POST",
      });
      if (res.ok) {
        await fetchTree();
        await openNoteDrawer(state.drawerNoteId);
      }
    } finally {
      els.drawerReindexBtn.disabled = false;
      els.drawerReindexBtn.textContent = "Re-index";
    }
  });

  els.drawerDeleteBtn.addEventListener("click", () => {
    els.drawerDeleteConfirm.classList.remove("hidden");
  });
  els.drawerDeleteCancel.addEventListener("click", () => {
    els.drawerDeleteConfirm.classList.add("hidden");
  });
  els.drawerDeleteYes.addEventListener("click", async () => {
    if (!state.drawerNoteId) return;
    const targetId = state.drawerNoteId;
    const res = await apiFetch(`/api/notes/${encodeURIComponent(targetId)}`, { method: "DELETE" });
    if (res.ok) {
      closeNoteDrawer();
      if (state.selectedNoteId === targetId) state.selectedNoteId = null;
      await fetchTree();
      if (state.searchQuery) await runSearch(state.searchQuery);
    }
  });
}

function setAuthMode(mode) {
  state.authMode = mode;
  const isSignin = mode === "signin";
  els.authTabSignin.classList.toggle("is-active", isSignin);
  els.authTabSignup.classList.toggle("is-active", !isSignin);
  els.authTabSignin.setAttribute("aria-selected", String(isSignin));
  els.authTabSignup.setAttribute("aria-selected", String(!isSignin));
  els.authSubmitBtn.textContent = isSignin ? "Sign in" : "Create account";
  els.authFeedback.classList.add("hidden");
}

function showWorkspaceForSession(session) {
  state.accessToken = session?.access_token || null;
  state.userEmail = session?.user?.email || null;
  els.authView.classList.add("hidden");
  els.appShell.classList.remove("hidden");
  if (state.authEnabled && state.userEmail) {
    els.userEmailBadge.textContent = state.userEmail;
    els.userAccountBar.classList.remove("hidden");
    const mobileUserWrap = document.getElementById("mobile-user-wrap");
    const mobileUserInitial = document.getElementById("mobile-user-initial");
    const mobileUserEmail = document.getElementById("mobile-user-email");
    if (mobileUserWrap && mobileUserInitial && mobileUserEmail) {
      mobileUserInitial.textContent = state.userEmail.charAt(0).toUpperCase();
      mobileUserEmail.textContent = state.userEmail;
      mobileUserWrap.classList.remove("hidden");
    }
  } else {
    els.userAccountBar.classList.add("hidden");
    const mobileUserWrap = document.getElementById("mobile-user-wrap");
    if (mobileUserWrap) mobileUserWrap.classList.add("hidden");
  }
}

function showAuthView() {
  state.accessToken = null;
  state.userEmail = null;
  els.appShell.classList.add("hidden");
  els.authView.classList.remove("hidden");
}

function bindAuthEvents() {
  els.authTabSignin.addEventListener("click", () => setAuthMode("signin"));
  els.authTabSignup.addEventListener("click", () => setAuthMode("signup"));

  els.googleAuthBtn.addEventListener("click", async () => {
    if (!state.supabaseClient) return;
    els.authFeedback.classList.add("hidden");
    const { error } = await state.supabaseClient.auth.signInWithOAuth({
      provider: "google",
      options: { redirectTo: window.location.origin },
    });
    if (error) showFeedback(els.authFeedback, error.message, true);
  });

  els.authForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!state.supabaseClient) return;
    els.authFeedback.classList.add("hidden");
    const email = els.authEmailInput.value.trim();
    const password = els.authPasswordInput.value;
    if (!email || !password) return;

    els.authSubmitBtn.disabled = true;
    try {
      const fn =
        state.authMode === "signin"
          ? state.supabaseClient.auth.signInWithPassword({ email, password })
          : state.supabaseClient.auth.signUp({ email, password });
      const { data, error } = await fn;
      if (error) {
        showFeedback(els.authFeedback, error.message, true);
        return;
      }
      if (state.authMode === "signup" && !data.session) {
        showFeedback(els.authFeedback, "Account created. Check your email to confirm, then sign in.", false);
        setAuthMode("signin");
        return;
      }
      if (data.session) {
        showWorkspaceForSession(data.session);
        await fetchTree();
      }
    } finally {
      els.authSubmitBtn.disabled = false;
    }
  });

  els.signOutBtn.addEventListener("click", async () => {
    if (state.supabaseClient) {
      await state.supabaseClient.auth.signOut();
    }
    state.chatHistory = [];
    showAuthView();
  });

  if (els.seedSamplesBtn) {
    els.seedSamplesBtn.addEventListener("click", async () => {
      els.seedSamplesBtn.disabled = true;
      els.seedSamplesBtn.textContent = "Loading...";
      try {
        const res = await apiFetch("/api/notes/seed-samples", { method: "POST" });
        if (res.ok) await fetchTree();
      } finally {
        els.seedSamplesBtn.disabled = false;
        els.seedSamplesBtn.textContent = "Load sample notes";
      }
    });
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  bindEvents();
  bindAuthEvents();
  try {
    const cfgRes = await fetch("/api/auth/config");
    const cfg = cfgRes.ok ? await cfgRes.json() : { auth_enabled: false };
    state.authEnabled = Boolean(cfg.auth_enabled);

    if (state.authEnabled && window.supabase && cfg.supabase_url && cfg.supabase_anon_key) {
      state.supabaseClient = window.supabase.createClient(cfg.supabase_url, cfg.supabase_anon_key);
      const { data } = await state.supabaseClient.auth.getSession();
      state.supabaseClient.auth.onAuthStateChange(async (event, session) => {
        if (event === "SIGNED_IN" && session) {
          showWorkspaceForSession(session);
          await fetchTree();
        } else if (event === "SIGNED_OUT") {
          showAuthView();
        }
      });
      if (data?.session) {
        showWorkspaceForSession(data.session);
        await fetchTree();
      } else {
        showAuthView();
      }
    } else {
      showWorkspaceForSession(null);
      await fetchTree();
    }
  } catch (err) {
    console.error("Failed to initialize kith. workspace:", err);
  }
});


function setMobileTab(tab) {
  const shell = document.getElementById("app-shell");
  if (!shell) return;
  shell.setAttribute("data-mobile-tab", tab);
  document.querySelectorAll(".mobile-tab-btn").forEach((btn) => {
    btn.classList.toggle("is-active", btn.dataset.mobileTab === tab);
  });
}

document.addEventListener("DOMContentLoaded", () => {
  setMobileTab("notes");

  document.querySelectorAll(".mobile-tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      setMobileTab(btn.dataset.mobileTab || "notes");
    });
  });

  const topbar = document.querySelector(".topbar");
  const mobileSearchBtn = document.getElementById("mobile-search-btn");
  const mobileSearchCloseBtn = document.getElementById("mobile-search-close-btn");
  if (mobileSearchBtn && topbar) {
    mobileSearchBtn.addEventListener("click", () => {
      topbar.classList.add("is-mobile-search-open");
      if (els.searchInput) els.searchInput.focus();
    });
  }

  if (mobileSearchCloseBtn && topbar) {
    mobileSearchCloseBtn.addEventListener("click", () => {
      topbar.classList.remove("is-mobile-search-open");
      if (els.searchInput && els.searchInput.value) {
        els.searchInput.value = "";
        runSearch("");
      }
    });
  }

  if (els.searchInput && topbar) {
    els.searchInput.addEventListener("blur", (e) => {
      const nextTarget = e.relatedTarget;
      if (nextTarget && topbar.contains(nextTarget)) return;
      if (!els.searchInput.value.trim()) {
        topbar.classList.remove("is-mobile-search-open");
      }
    });
  }

  const mobileUserBtn = document.getElementById("mobile-user-btn");
  const userDropdown = document.getElementById("user-dropdown");
  if (mobileUserBtn && userDropdown) {
    mobileUserBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      const isHidden = userDropdown.classList.toggle("hidden");
      mobileUserBtn.setAttribute("aria-expanded", String(!isHidden));
    });
    document.addEventListener("click", () => {
      userDropdown.classList.add("hidden");
      mobileUserBtn.setAttribute("aria-expanded", "false");
    });
  }

  const mobileSignOutBtn = document.getElementById("mobile-sign-out-btn");
  if (mobileSignOutBtn && els.signOutBtn) {
    mobileSignOutBtn.addEventListener("click", () => els.signOutBtn.click());
  }
});


function renderChatThreadList(sessions) {
  const list = document.getElementById("chat-thread-list");
  if (!list) return;
  if (!sessions.length) {
    list.innerHTML = `<div class="thread-item"><span class="thread-item-time">No saved chats yet</span></div>`;
    return;
  }
  list.innerHTML = "";
  sessions.forEach((s) => {
    const item = document.createElement("div");
    item.className = `thread-item${s.id === state.activeSessionId ? " is-active" : ""}`;
    item.innerHTML = `
      <div class="thread-item-main">
        <div class="thread-item-title">${escapeHtml(s.title)}</div>
        <div class="thread-item-time">${formatRelativeTime(s.updated_at)}</div>
      </div>
      <div class="thread-item-actions">
        <button type="button" class="thread-action-btn" data-action="rename" title="Rename">✎</button>
        <button type="button" class="thread-action-btn" data-action="delete" title="Delete">🗑</button>
      </div>
    `;
    item.querySelector(".thread-item-main").addEventListener("click", () => {
      selectChatSession(s.id);
      document.getElementById("chat-thread-popover")?.classList.add("hidden");
    });
    item.querySelector('[data-action="rename"]').addEventListener("click", async (e) => {
      e.stopPropagation();
      const next = window.prompt("Rename chat:", s.title);
      if (!next || !next.trim()) return;
      const res = await apiFetch(`/api/chats/${encodeURIComponent(s.id)}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: next.trim() }),
      });
      if (res.ok) {
        if (s.id === state.activeSessionId) {
          const titleEl = document.getElementById("chat-thread-title");
          if (titleEl) titleEl.textContent = next.trim();
        }
        await loadChatSessions(false);
      }
    });
    item.querySelector('[data-action="delete"]').addEventListener("click", async (e) => {
      e.stopPropagation();
      if (!window.confirm(`Delete "${s.title}"?`)) return;
      const res = await apiFetch(`/api/chats/${encodeURIComponent(s.id)}`, { method: "DELETE" });
      if (res.ok) {
        if (s.id === state.activeSessionId) startNewChat();
        await loadChatSessions(false);
      }
    });
    list.appendChild(item);
  });
}

async function loadChatSessions(autoLoadLatest = true) {
  try {
    const res = await apiFetch("/api/chats");
    if (!res.ok) return;
    const sessions = await res.json();
    state.chatSessions = sessions;
    renderChatThreadList(sessions);
    if (autoLoadLatest && sessions.length > 0 && !state.activeSessionId) {
      await selectChatSession(sessions[0].id);
    }
  } catch (err) {
    console.warn("Unable to load chat sessions:", err);
  }
}

async function selectChatSession(sessionId) {
  const res = await apiFetch(`/api/chats/${encodeURIComponent(sessionId)}`);
  if (!res.ok) return;
  const detail = await res.json();
  state.activeSessionId = detail.id;
  state.chatHistory = [];
  const titleEl = document.getElementById("chat-thread-title");
  if (titleEl) titleEl.textContent = detail.title;

  els.chatThread.innerHTML = "";
  if (!detail.messages.length) {
    if (els.chatEmpty) els.chatThread.appendChild(els.chatEmpty);
  } else {
    detail.messages.forEach((msg) => {
      state.chatHistory.push({ role: msg.role, content: msg.content });
      appendChatMessage(msg.role, msg.content, {
        sources: msg.sources || [],
        scopeLabel: detail.scope_category || "All notes",
      });
    });
  }
  renderChatThreadList(state.chatSessions || []);
}

function startNewChat() {
  state.activeSessionId = null;
  state.chatHistory = [];
  const titleEl = document.getElementById("chat-thread-title");
  if (titleEl) titleEl.textContent = "New chat";
  els.chatThread.innerHTML = "";
  if (els.chatEmpty) {
    els.chatEmpty.classList.remove("hidden");
    els.chatThread.appendChild(els.chatEmpty);
  }
  renderChatThreadList(state.chatSessions || []);
}

document.addEventListener("DOMContentLoaded", () => {
  const threadBtn = document.getElementById("chat-thread-btn");
  const popover = document.getElementById("chat-thread-popover");
  const newBtn = document.getElementById("chat-new-btn");

  if (threadBtn && popover) {
    threadBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      const hidden = popover.classList.toggle("hidden");
      threadBtn.setAttribute("aria-expanded", String(!hidden));
      if (!hidden) loadChatSessions(false);
    });
    document.addEventListener("click", () => {
      popover.classList.add("hidden");
      threadBtn.setAttribute("aria-expanded", "false");
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        popover.classList.add("hidden");
        threadBtn.setAttribute("aria-expanded", "false");
      }
    });
  }

  if (newBtn) {
    newBtn.addEventListener("click", () => startNewChat());
  }

  const telemetryOpenBtn = document.getElementById("telemetry-open-btn");
  const telemetryCloseBtn = document.getElementById("telemetry-close-btn");
  const telemetryBackdrop = document.getElementById("telemetry-backdrop");
  const telemetryModal = document.getElementById("telemetry-modal");
  const telemetryRefreshBtn = document.getElementById("telemetry-refresh-btn");

  async function refreshTelemetryModal() {
    const res = await apiFetch("/api/metrics/observability");
    if (!res.ok) return;
    const m = await res.json();
    const set = (id, txt) => {
      const el = document.getElementById(id);
      if (el) el.textContent = txt;
    };
    set("telemetry-guard-status", m.guard_status || "Active");
    set("tm-hit-rate", `${Number(m.cache_hit_rate_pct || 0).toFixed(1)}%`);
    set("tm-hit-counts", `${m.cache_hits || 0} hits · ${m.cache_misses || 0} misses`);
    set("tm-cached-latency", `${Number(m.avg_cached_latency_ms || 0).toFixed(1)} ms`);
    set("tm-uncached-latency", `vs ${Number(m.avg_uncached_latency_ms || 0).toFixed(1)} ms uncached`);
    set("tm-tokens-saved", String(m.estimated_tokens_saved || 0));
    set("tm-injections-blocked", `${m.injections_blocked || 0} blocked`);
    set("tm-guard-scans", `${m.chunks_quarantined || 0} quarantined · ${m.security_scans_total || 0} scans`);
  }

  function closeTelemetryModal() {
    telemetryModal?.classList.add("hidden");
    telemetryBackdrop?.classList.add("hidden");
  }

  if (telemetryOpenBtn && telemetryModal) {
    telemetryOpenBtn.addEventListener("click", async () => {
      telemetryBackdrop?.classList.remove("hidden");
      telemetryModal.classList.remove("hidden");
      await refreshTelemetryModal();
    });
    telemetryCloseBtn?.addEventListener("click", closeTelemetryModal);
    telemetryBackdrop?.addEventListener("click", closeTelemetryModal);
    telemetryRefreshBtn?.addEventListener("click", refreshTelemetryModal);
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !telemetryModal.classList.contains("hidden")) {
        closeTelemetryModal();
      }
    });
  }

  setTimeout(() => loadChatSessions(true), 400);
});
