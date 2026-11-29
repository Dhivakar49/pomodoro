function escapeHtml(value) {
  if (value === null || value === undefined) return '';
  return String(value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function getCsrfToken() {
  const cookies = document.cookie ? document.cookie.split(';') : [];
  for (let i = 0; i < cookies.length; i++) {
    const cookie = cookies[i].trim();
    if (cookie.startsWith('csrftoken=')) {
      return decodeURIComponent(cookie.substring('csrftoken='.length));
    }
  }
  return '';
}

/* =========================================================
   Two-Step Document Selection & Upload Workflow
   ========================================================= */
const SUPPORTED_EXTENSIONS = ['pdf', 'docx', 'txt'];
const MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024; // 10 MB

let selectedUploadFile = null;
let isUploadingDocument = false;

function formatFileSize(bytes) {
  const size = Number(bytes) || 0;
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / (1024 * 1024)).toFixed(2)} MB`;
}

function getFileExtension(filename) {
  if (!filename || typeof filename !== 'string') return '';
  const parts = filename.trim().split('.');
  return parts.length > 1 ? parts.pop().toLowerCase() : '';
}

function showUploadBanner(message, type = 'info') {
  const banner = document.getElementById('uploadStatusBanner');
  const textEl = document.getElementById('uploadStatusText');
  if (!banner || !textEl) return;

  banner.className = `status-banner ${type}`;
  textEl.textContent = message;
  banner.style.display = 'flex';
}

function hideUploadBanner() {
  const banner = document.getElementById('uploadStatusBanner');
  if (banner) banner.style.display = 'none';
}

function validateSelectedFile(file) {
  if (!file) {
    return { valid: false, error: 'Please select a file to upload.' };
  }
  const ext = getFileExtension(file.name);
  if (!SUPPORTED_EXTENSIONS.includes(ext)) {
    const shownExt = ext ? `.${ext}` : 'unknown';
    return {
      valid: false,
      error: `Unsupported file type (${shownExt}). Please select a PDF (.pdf), Word (.docx), or Text (.txt) document.`
    };
  }
  if (file.size === 0) {
    return {
      valid: false,
      error: `"${file.name}" is empty (0 bytes). Please choose a file with extractable text.`
    };
  }
  if (file.size > MAX_FILE_SIZE_BYTES) {
    return {
      valid: false,
      error: `"${file.name}" (${formatFileSize(file.size)}) exceeds the 10 MB upload limit. Please select a smaller document.`
    };
  }
  return { valid: true, ext: ext.toUpperCase() };
}

function renderSelectedFileState() {
  const card = document.getElementById('selectedFileCard');
  const nameEl = document.getElementById('selectedFileName');
  const metaEl = document.getElementById('selectedFileMeta');
  const iconEl = document.getElementById('selectedFileIcon');
  const submitBtn = document.getElementById('uploadSubmitBtn');
  const hintEl = document.getElementById('uploadActionHint');
  const progressWrap = document.getElementById('uploadProgressWrap');

  if (!selectedUploadFile) {
    if (card) card.style.display = 'none';
    if (progressWrap) progressWrap.style.display = 'none';
    if (submitBtn) submitBtn.disabled = true;
    if (hintEl) hintEl.textContent = 'Select a file above to enable upload.';
    return;
  }

  const ext = getFileExtension(selectedUploadFile.name).toUpperCase() || 'FILE';
  const sizeFormatted = formatFileSize(selectedUploadFile.size);

  if (nameEl) {
    nameEl.textContent = selectedUploadFile.name;
    nameEl.title = selectedUploadFile.name;
  }
  if (metaEl) {
    metaEl.textContent = `${ext} · ${sizeFormatted}`;
  }
  if (iconEl) {
    iconEl.innerHTML = `
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path>
        <polyline points="14 2 14 8 20 8"></polyline>
      </svg>
    `;
  }
  if (card) card.style.display = 'flex';
  if (submitBtn) submitBtn.disabled = isUploadingDocument;
  if (hintEl) {
    hintEl.textContent = isUploadingDocument
      ? 'Analyzing document with local AI…'
      : `Ready to upload "${selectedUploadFile.name}". Click Upload & Analyze to begin.`;
  }
}

function handleFileCandidate(file) {
  if (isUploadingDocument) return;
  const fileInput = document.getElementById('fileInput');

  if (!file) {
    selectedUploadFile = null;
    if (fileInput) fileInput.value = '';
    renderSelectedFileState();
    return;
  }

  const validation = validateSelectedFile(file);
  if (!validation.valid) {
    selectedUploadFile = null;
    if (fileInput) fileInput.value = '';
    renderSelectedFileState();
    showUploadBanner(validation.error, 'error');
    return;
  }

  hideUploadBanner();
  selectedUploadFile = file;
  renderSelectedFileState();
}

function clearSelectedFile() {
  if (isUploadingDocument) return;
  selectedUploadFile = null;
  const fileInput = document.getElementById('fileInput');
  if (fileInput) fileInput.value = '';
  renderSelectedFileState();
}

function setUploadingUIState(uploading) {
  isUploadingDocument = uploading;
  const submitBtn = document.getElementById('uploadSubmitBtn');
  const submitBtnText = document.getElementById('uploadSubmitBtnText');
  const changeBtn = document.getElementById('changeFileBtn');
  const removeBtn = document.getElementById('removeFileBtn');
  const fileInput = document.getElementById('fileInput');
  const progressWrap = document.getElementById('uploadProgressWrap');
  const hintEl = document.getElementById('uploadActionHint');

  if (submitBtn) submitBtn.disabled = uploading || !selectedUploadFile;
  if (submitBtnText) {
    submitBtnText.textContent = uploading ? 'Uploading & Analyzing…' : 'Upload & Analyze';
  }
  if (changeBtn) changeBtn.disabled = uploading;
  if (removeBtn) removeBtn.disabled = uploading;
  if (fileInput) fileInput.disabled = uploading;
  if (progressWrap) {
    progressWrap.style.display = uploading ? 'flex' : 'none';
  }
  if (hintEl) {
    hintEl.textContent = uploading
      ? 'Please wait while FocusAI extracts text, builds embeddings, and generates your summary & quiz…'
      : (selectedUploadFile ? `Ready to upload "${selectedUploadFile.name}".` : 'Select a file above to enable upload.');
  }
}

function initUploadWorkflow() {
  const uploadForm = document.getElementById('uploadForm');
  const fileInput = document.getElementById('fileInput');
  const dropzoneArea = document.getElementById('dropzoneArea');
  const changeFileBtn = document.getElementById('changeFileBtn');
  const removeFileBtn = document.getElementById('removeFileBtn');

  if (fileInput) {
    fileInput.addEventListener('change', (e) => {
      const file = e.target.files && e.target.files[0] ? e.target.files[0] : null;
      if (file) {
        handleFileCandidate(file);
      }
    });
  }

  if (changeFileBtn && fileInput) {
    changeFileBtn.addEventListener('click', (e) => {
      e.preventDefault();
      if (!isUploadingDocument) {
        fileInput.click();
      }
    });
  }

  if (removeFileBtn) {
    removeFileBtn.addEventListener('click', (e) => {
      e.preventDefault();
      clearSelectedFile();
    });
  }

  if (dropzoneArea) {
    ['dragenter', 'dragover'].forEach(eventName => {
      dropzoneArea.addEventListener(eventName, (e) => {
        e.preventDefault();
        e.stopPropagation();
        if (!isUploadingDocument) {
          dropzoneArea.classList.add('drag-over');
        }
      });
    });

    ['dragleave', 'dragend', 'drop'].forEach(eventName => {
      dropzoneArea.addEventListener(eventName, (e) => {
        e.preventDefault();
        e.stopPropagation();
        dropzoneArea.classList.remove('drag-over');
      });
    });

    dropzoneArea.addEventListener('drop', (e) => {
      if (isUploadingDocument) return;
      const dt = e.dataTransfer;
      if (dt && dt.files && dt.files.length > 0) {
        handleFileCandidate(dt.files[0]);
      }
    });
  }

  if (uploadForm) {
    uploadForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      if (isUploadingDocument) return;

      const fileToUpload = selectedUploadFile || (fileInput && fileInput.files ? fileInput.files[0] : null);
      if (!fileToUpload) {
        showUploadBanner('Please select a PDF, DOCX, or TXT file before clicking Upload & Analyze.', 'warning');
        return;
      }

      const validation = validateSelectedFile(fileToUpload);
      if (!validation.valid) {
        showUploadBanner(validation.error, 'error');
        return;
      }

      hideUploadBanner();
      const uploadedName = fileToUpload.name;
      const formData = new FormData();
      formData.append('file', fileToUpload);

      setUploadingUIState(true);

      try {
        const headers = {};
        const csrfToken = getCsrfToken();
        if (csrfToken) {
          headers['X-CSRFToken'] = csrfToken;
        }

        const response = await fetch('/api/documents/upload/', {
          method: 'POST',
          headers: headers,
          body: formData
        });

        let data = null;
        try {
          data = await response.json();
        } catch (parseErr) {
          showUploadBanner('Upload failed: Received an unexpected server response.', 'error');
          return;
        }

        if (response.ok) {
          const chars = Number(data.extracted_text_length || 0).toLocaleString();
          const chunks = Number(data.chunks_indexed || 0);
          const idxNote = data.indexed
            ? `indexed ${chunks} chunk${chunks === 1 ? '' : 's'} in ChromaDB`
            : 'saved to library';

          setUploadingUIState(false);
          clearSelectedFile();

          showUploadBanner(
            `Successfully uploaded "${uploadedName}" — extracted ${chars} characters and ${idxNote}.`,
            'success'
          );
          displayResults(data);
          await loadDocuments();
        } else {
          showUploadBanner('Upload failed: ' + (data.error || 'Unknown error'), 'error');
        }
      } catch (error) {
        console.error('Upload error:', error);
        showUploadBanner('Upload error: ' + error.message, 'error');
      } finally {
        if (isUploadingDocument) {
          setUploadingUIState(false);
        }
      }
    });
  }
}

/* =========================================================
   Document Library & Scope Selector
   ========================================================= */
function updateRagDocumentSelect(documents) {
  const selectEl = document.getElementById('ragDocumentSelect');
  if (!selectEl) return;

  const previousValue = selectEl.value;
  selectEl.innerHTML = '<option value="">All My Documents</option>';

  if (Array.isArray(documents)) {
    documents.forEach(doc => {
      const option = document.createElement('option');
      option.value = String(doc.id);
      option.textContent = doc.title || `Document #${doc.id}`;
      selectEl.appendChild(option);
    });
  }

  if (previousValue && Array.from(selectEl.options).some(opt => opt.value === previousValue)) {
    selectEl.value = previousValue;
  } else {
    selectEl.value = '';
  }
}

function formatUploadDate(isoStr) {
  if (!isoStr) return '';
  const d = new Date(isoStr);
  if (Number.isNaN(d.getTime())) return '';
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

function selectDocumentForRagChat(docId) {
  const selectEl = document.getElementById('ragDocumentSelect');
  const questionInput = document.getElementById('ragQuestionInput');
  const ragCard = document.getElementById('ragChatCard');

  if (selectEl) {
    selectEl.value = String(docId);
  }
  if (ragCard) {
    ragCard.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }
  if (questionInput) {
    setTimeout(() => questionInput.focus(), 250);
  }
}

async function loadDocuments() {
  try {
    const response = await fetch('/api/documents/');
    const documents = await response.json();
    const docArray = Array.isArray(documents) ? documents : [];

    const countBadge = document.getElementById('docLibraryCountBadge');
    if (countBadge) {
      countBadge.textContent = `${docArray.length} file${docArray.length === 1 ? '' : 's'}`;
    }

    const documentList = document.getElementById('documentList');
    if (documentList) {
      documentList.innerHTML = '';

      if (docArray.length === 0) {
        documentList.innerHTML = `
          <div class="empty-state" style="grid-column: 1 / -1;">
            <div class="empty-state-ico">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline></svg>
            </div>
            <div class="empty-state-title">Your document library is empty</div>
            <p class="empty-state-sub">Upload a PDF, DOCX, or TXT file above to generate summaries, interactive quizzes, and unlock RAG document Q&amp;A.</p>
          </div>
        `;
      } else {
        docArray.forEach(doc => {
          const div = document.createElement('div');
          div.className = 'document-item';
          const title = doc.title || `Document #${doc.id}`;
          const ext = getFileExtension(title) || getFileExtension(doc.file_name || '') || 'doc';
          const extUpper = ext.toUpperCase().slice(0, 4);
          const dateLabel = formatUploadDate(doc.uploaded_at);
          const safeTitle = escapeHtml(title);

          div.innerHTML = `
            <div class="doc-item-left">
              <div class="doc-ext-badge ${escapeHtml(ext)}">${escapeHtml(extUpper)}</div>
              <div class="doc-item-meta">
                <span class="doc-item-title" title="${safeTitle}">${safeTitle}</span>
                ${dateLabel ? `<div class="doc-item-date">Uploaded ${escapeHtml(dateLabel)}</div>` : ''}
              </div>
            </div>
            <div class="doc-item-actions">
              <button type="button" class="btn btn-secondary btn-xs" onclick="selectDocumentForRagChat(${Number(doc.id)})" title="Ask AI about this document">
                Ask AI
              </button>
              <button type="button" class="btn btn-danger btn-xs" onclick="confirmDeleteDocument(${Number(doc.id)}, '${safeTitle.replace(/&#39;/g, "\\'")}')">
                Delete
              </button>
            </div>
          `;
          documentList.appendChild(div);
        });
      }
    }

    updateRagDocumentSelect(docArray);
  } catch (error) {
    console.error('Load documents error:', error);
  }
}

function confirmDeleteDocument(id, title) {
  if (typeof window.confirmAction === 'function') {
    window.confirmAction({
      title: 'Delete document?',
      message: `Are you sure you want to delete "${title || 'this document'}"? Its file and indexed ChromaDB vectors will be permanently removed.`,
      confirmLabel: 'Delete document',
      onConfirm: () => deleteDocument(id)
    });
  } else {
    deleteDocument(id);
  }
}

async function deleteDocument(id) {
  try {
    const headers = {};
    const csrfToken = getCsrfToken();
    if (csrfToken) headers['X-CSRFToken'] = csrfToken;

    const response = await fetch(`/api/documents/${id}/`, {
      method: 'DELETE',
      headers: headers
    });
    if (response.ok) {
      await loadDocuments();
    }
  } catch (error) {
    console.error('Delete error:', error);
  }
}

/* =========================================================
   AI Summary & Interactive Quiz
   ========================================================= */
function displayResults(data) {
  let resultsDiv = document.getElementById('analysisResults');
  if (!resultsDiv) {
    resultsDiv = document.createElement('div');
    resultsDiv.id = 'analysisResults';
    resultsDiv.className = 'analysis-results';
    const form = document.getElementById('uploadForm');
    form.parentNode.insertBefore(resultsDiv, form.nextSibling);
  }

  window.currentQuizData = data.quiz;
  const formattedSummary = escapeHtml(data.summary || '').replace(/\n/g, '<br>');
  const chunksInfo = typeof data.chunks_indexed === 'number'
    ? ` · Indexed ${data.chunks_indexed} chunk${data.chunks_indexed === 1 ? '' : 's'} in ChromaDB`
    : '';

  resultsDiv.innerHTML = `
    <div class="result-section summary-section">
      <h3>📚 AI Document Summary</h3>
      <div class="summary-content">${formattedSummary}</div>
      <button type="button" class="next-btn" onclick="showQuiz(); return false;">Take Interactive Quiz →</button>
    </div>
    <div class="result-section quiz-section" id="quizSection" style="display: none;">
      <h3>📝 Interactive Knowledge Quiz</h3>
      <div id="quizContent"></div>
    </div>
    <div class="result-info">
      <small>Extracted ${Number(data.extracted_text_length || 0).toLocaleString()} characters · Provider: ${escapeHtml(data.ai_provider || 'ollama')}${escapeHtml(chunksInfo)}</small>
    </div>
  `;
  resultsDiv.style.display = 'flex';
}

function showQuiz() {
  const quizSection = document.getElementById('quizSection');
  const summarySection = document.querySelector('.summary-section');
  const quizContent = document.getElementById('quizContent');

  summarySection.style.display = 'none';
  quizSection.style.display = 'block';
  quizSection.scrollIntoView({ behavior: 'smooth', block: 'start' });

  const data = { quiz: window.currentQuizData };
  let quizHTML = '';

  if (Array.isArray(data.quiz)) {
    quizHTML = '<form id="quizForm">';
    data.quiz.forEach((q, index) => {
      quizHTML += `
        <div class="quiz-question">
          <h4>${index + 1}. ${escapeHtml(q.question)}</h4>
          <div class="quiz-options">
            ${q.options.map((option, optIndex) => `
              <label class="quiz-option">
                <input type="radio" name="question${index}" value="${optIndex}" data-text="${escapeHtml(option)}" data-correct="${escapeHtml(q.correct)}">
                <span>${escapeHtml(option)}</span>
              </label>
            `).join('')}
          </div>
        </div>
      `;
    });
    quizHTML += '<div class="quiz-actions">';
    quizHTML += '<button type="button" class="submit-quiz" onclick="checkAnswers()">Submit Answers</button>';
    quizHTML += '<button type="button" class="back-btn" onclick="backToSummary(); return false;">← Back to Summary</button>';
    quizHTML += '</div>';
    quizHTML += '</form>';
    quizHTML += '<div id="quizResults"></div>';
  } else {
    quizHTML = `<pre>${escapeHtml(data.quiz || '')}</pre>`;
    quizHTML += '<div class="quiz-actions">';
    quizHTML += '<button type="button" class="back-btn" onclick="backToSummary(); return false;">← Back to Summary</button>';
    quizHTML += '</div>';
  }

  quizContent.innerHTML = quizHTML;

  const quizForm = document.getElementById('quizForm');
  if (quizForm) {
    quizForm.addEventListener('change', (event) => {
      if (event.target && event.target.type === 'radio') {
        const questionDiv = event.target.closest('.quiz-question');
        if (questionDiv) {
          questionDiv.querySelectorAll('.quiz-option').forEach(lbl => lbl.classList.remove('selected'));
        }
        const selectedLabel = event.target.closest('.quiz-option');
        if (selectedLabel) {
          selectedLabel.classList.add('selected');
        }
      }
    });
  }
}

function backToSummary() {
  const quizSection = document.getElementById('quizSection');
  const summarySection = document.querySelector('.summary-section');

  quizSection.style.display = 'none';
  summarySection.style.display = 'block';
  summarySection.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

function checkAnswers() {
  const form = document.getElementById('quizForm');
  const questions = form.querySelectorAll('.quiz-question');
  let score = 0;
  let total = questions.length;

  questions.forEach((questionDiv, index) => {
    const selectedRadio = form.querySelector(`input[name="question${index}"]:checked`);
    const allOptions = questionDiv.querySelectorAll('.quiz-option');

    if (selectedRadio) {
      const userAnswer = selectedRadio.value;
      const correctAnswer = selectedRadio.dataset.correct;

      allOptions.forEach(label => {
        const radio = label.querySelector('input');
        label.classList.remove('correct', 'incorrect');

        const isCorrect = String(radio.value) === String(correctAnswer) || radio.dataset.text === correctAnswer;
        if (isCorrect) {
          label.classList.add('correct');
        }

        if (radio.checked && !isCorrect) {
          label.classList.add('incorrect');
        }
      });

      const userIsCorrect = String(userAnswer) === String(correctAnswer) || (selectedRadio && selectedRadio.dataset.text === correctAnswer);
      if (userIsCorrect) {
        score++;
      }
    }
  });

  const resultsDiv = document.getElementById('quizResults');
  const percentage = total > 0 ? Math.round((score / total) * 100) : 0;
  resultsDiv.innerHTML = `
    <div class="quiz-score ${percentage >= 60 ? 'pass' : 'fail'}">
      <h3>Your Score: ${score}/${total} (${percentage}%)</h3>
      <p>${percentage >= 80 ? '🌟 Excellent mastery of the material!' : percentage >= 60 ? '✅ Good job! Review any highlighted questions above.' : '📚 Keep studying your summary notes and try again!'}</p>
    </div>
  `;

  form.querySelectorAll('input').forEach(input => input.disabled = true);
  const submitQuizBtn = document.querySelector('.submit-quiz');
  if (submitQuizBtn) submitQuizBtn.disabled = true;
}

/* =========================================================
   RAG Chat Interface ("Ask Your Documents")
   ========================================================= */
let isRagAsking = false;
const MAX_RAG_HISTORY_MESSAGES = 6;
const ragConversationHistory = [];

function getRecentRagHistory() {
  return ragConversationHistory.slice(-MAX_RAG_HISTORY_MESSAGES).map(item => ({
    role: item.role,
    content: item.content
  }));
}

function recordRagTurn(userQuestion, assistantAnswer) {
  if (typeof userQuestion === 'string' && userQuestion.trim()) {
    ragConversationHistory.push({
      role: 'user',
      content: userQuestion.trim()
    });
  }
  if (typeof assistantAnswer === 'string' && assistantAnswer.trim()) {
    ragConversationHistory.push({
      role: 'assistant',
      content: assistantAnswer.trim()
    });
  }
  if (ragConversationHistory.length > MAX_RAG_HISTORY_MESSAGES) {
    ragConversationHistory.splice(0, ragConversationHistory.length - MAX_RAG_HISTORY_MESSAGES);
  }
}

function updateClearChatButtonState() {
  const clearBtn = document.getElementById('ragClearChatBtn');
  const container = document.getElementById('ragChatMessages');
  if (!clearBtn || !container) return;
  const hasMessages = container.querySelectorAll('.rag-msg-row').length > 0;
  clearBtn.disabled = !hasMessages || isRagAsking;
}

function clearRagChat() {
  if (isRagAsking) return;
  ragConversationHistory.length = 0;
  const container = document.getElementById('ragChatMessages');
  const emptyState = document.getElementById('ragEmptyState');
  if (container) {
    container.querySelectorAll('.rag-msg-row').forEach(row => row.remove());
  }
  if (emptyState) {
    emptyState.style.display = 'flex';
  }
  updateClearChatButtonState();
}

function scrollChatToBottom() {
  const container = document.getElementById('ragChatMessages');
  if (container) {
    container.scrollTop = container.scrollHeight;
  }
}

function hideRagEmptyState() {
  const emptyState = document.getElementById('ragEmptyState');
  if (emptyState) {
    emptyState.style.display = 'none';
  }
}

function appendUserMessage(questionText, scopeLabel) {
  const container = document.getElementById('ragChatMessages');
  if (!container) return;

  hideRagEmptyState();

  const row = document.createElement('div');
  row.className = 'rag-msg-row user';
  row.innerHTML = `
    <div class="rag-msg-meta">
      <span class="rag-scope-badge" title="${escapeHtml(scopeLabel)}">${escapeHtml(scopeLabel)}</span>
      <span>You</span>
      <span class="rag-role-avatar" aria-hidden="true">U</span>
    </div>
    <div class="rag-bubble">${escapeHtml(questionText)}</div>
  `;
  container.appendChild(row);
  updateClearChatButtonState();
  scrollChatToBottom();
}

function appendLoadingMessage() {
  const container = document.getElementById('ragChatMessages');
  if (!container) return null;

  hideRagEmptyState();

  const row = document.createElement('div');
  row.className = 'rag-msg-row ai loading';
  row.innerHTML = `
    <div class="rag-msg-meta">
      <span class="rag-role-avatar" aria-hidden="true">AI</span>
      <span>FocusAI</span>
    </div>
    <div class="rag-bubble">
      <div class="rag-loading-dots">
        <span>Searching your notes &amp; generating grounded answer</span>
        <span class="rag-dots"><span></span><span></span><span></span></span>
      </div>
    </div>
  `;
  container.appendChild(row);
  scrollChatToBottom();
  return row;
}

function removeLoadingMessage(loadingRow) {
  if (loadingRow && loadingRow.parentNode) {
    loadingRow.parentNode.removeChild(loadingRow);
  }
}

function buildSourcesHtml(sources) {
  if (!Array.isArray(sources) || sources.length === 0) {
    return '';
  }

  const itemsHtml = sources.map(src => {
    const filename = escapeHtml(src.filename || 'Untitled document');
    const chunkIdx = (src.chunk_index !== null && src.chunk_index !== undefined)
      ? `Chunk #${Number(src.chunk_index)}`
      : null;

    let scoreBadge = '';
    if (typeof src.similarity === 'number') {
      const pct = Math.round(src.similarity * 100);
      scoreBadge = `<span class="rag-source-badge score">Match: ${pct}%</span>`;
    } else if (typeof src.distance === 'number') {
      scoreBadge = `<span class="rag-source-badge score">Distance: ${src.distance.toFixed(3)}</span>`;
    }

    return `
      <div class="rag-source-item">
        <span class="rag-source-name">📄 ${filename}</span>
        <div class="rag-source-badges">
          ${chunkIdx ? `<span class="rag-source-badge">${escapeHtml(chunkIdx)}</span>` : ''}
          ${scoreBadge}
        </div>
      </div>
    `;
  }).join('');

  return `
    <details class="rag-sources">
      <summary class="rag-sources-toggle">
        <span>📚 Sources cited (${sources.length})</span>
      </summary>
      <div class="rag-sources-list">
        ${itemsHtml}
      </div>
    </details>
  `;
}

function appendAiMessage(data) {
  const container = document.getElementById('ragChatMessages');
  if (!container) return;

  hideRagEmptyState();

  const hasAnswer = data.has_answer !== false;
  const answerText = data.answer || 'No answer returned.';
  const sources = Array.isArray(data.sources) ? data.sources : [];

  const row = document.createElement('div');
  row.className = `rag-msg-row ai ${hasAnswer ? '' : 'no-answer'}`.trim();

  const sourcesHtml = hasAnswer ? buildSourcesHtml(sources) : '';

  row.innerHTML = `
    <div class="rag-msg-meta">
      <span class="rag-role-avatar" aria-hidden="true">AI</span>
      <span>FocusAI</span>
      ${!hasAnswer ? '<span class="rag-scope-badge">Not found in uploaded notes</span>' : ''}
    </div>
    <div class="rag-bubble">${escapeHtml(answerText)}</div>
    ${sourcesHtml}
  `;

  container.appendChild(row);
  updateClearChatButtonState();
  scrollChatToBottom();
}

function appendErrorMessage(message) {
  const container = document.getElementById('ragChatMessages');
  if (!container) return;

  hideRagEmptyState();

  const row = document.createElement('div');
  row.className = 'rag-msg-row ai error';
  row.innerHTML = `
    <div class="rag-msg-meta">
      <span class="rag-role-avatar" aria-hidden="true">!</span>
      <span>FocusAI · Notice</span>
    </div>
    <div class="rag-bubble">${escapeHtml(message)}</div>
  `;
  container.appendChild(row);
  updateClearChatButtonState();
  scrollChatToBottom();
}

function resolveFriendlyErrorMessage(status, data) {
  const serverError = data && typeof data.error === 'string' ? data.error.trim() : '';
  if (status === 400) {
    return serverError || 'Invalid question. Please enter a valid question (up to 1000 characters).';
  }
  if (status === 403) {
    return serverError || 'You do not have permission to access the selected document.';
  }
  if (status === 405) {
    return 'Request method not allowed.';
  }
  if (status >= 500) {
    return serverError || 'The local AI service encountered an error while answering your question. Please verify Ollama is running.';
  }
  return serverError || 'An unexpected error occurred while processing your question.';
}

async function handleRagQuestionSubmit() {
  if (isRagAsking) return;

  const questionInput = document.getElementById('ragQuestionInput');
  const sendBtn = document.getElementById('ragSendBtn');
  const selectEl = document.getElementById('ragDocumentSelect');

  if (!questionInput || !sendBtn) return;

  const question = questionInput.value.trim();
  if (!question) {
    questionInput.focus();
    return;
  }

  const rawDocVal = selectEl ? selectEl.value.trim() : '';
  const documentId = rawDocVal !== '' ? parseInt(rawDocVal, 10) : null;
  const scopeLabel = (selectEl && rawDocVal !== '' && selectEl.options[selectEl.selectedIndex])
    ? selectEl.options[selectEl.selectedIndex].text
    : 'All My Documents';

  isRagAsking = true;
  questionInput.disabled = true;
  sendBtn.disabled = true;
  updateClearChatButtonState();

  const recentHistory = getRecentRagHistory();

  appendUserMessage(question, scopeLabel);
  const loadingRow = appendLoadingMessage();

  try {
    const headers = {
      'Content-Type': 'application/json'
    };
    const csrfToken = getCsrfToken();
    if (csrfToken) {
      headers['X-CSRFToken'] = csrfToken;
    }

    const response = await fetch('/api/rag/ask/', {
      method: 'POST',
      headers: headers,
      body: JSON.stringify({
        question: question,
        document_id: documentId,
        history: recentHistory
      })
    });

    let data = null;
    try {
      data = await response.json();
    } catch (jsonErr) {
      removeLoadingMessage(loadingRow);
      appendErrorMessage('Received an invalid response from the server. Please try again.');
      return;
    }

    removeLoadingMessage(loadingRow);

    if (response.ok && data && data.success !== false) {
      questionInput.value = '';
      appendAiMessage(data);
      recordRagTurn(question, data.answer || '');
    } else {
      const errorMsg = resolveFriendlyErrorMessage(response.status, data);
      appendErrorMessage(errorMsg);
    }
  } catch (networkErr) {
    removeLoadingMessage(loadingRow);
    appendErrorMessage('Unable to reach the server. Please check your connection and try again.');
  } finally {
    isRagAsking = false;
    questionInput.disabled = false;
    sendBtn.disabled = false;
    updateClearChatButtonState();
    questionInput.focus();
  }
}

function initRagChat() {
  const chatForm = document.getElementById('ragChatForm');
  const questionInput = document.getElementById('ragQuestionInput');
  const clearBtn = document.getElementById('ragClearChatBtn');

  if (chatForm) {
    chatForm.addEventListener('submit', (e) => {
      e.preventDefault();
      handleRagQuestionSubmit();
    });
  }

  if (questionInput) {
    questionInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        handleRagQuestionSubmit();
      }
    });
  }

  if (clearBtn) {
    clearBtn.addEventListener('click', clearRagChat);
  }

  document.querySelectorAll('.rag-starter-chip').forEach(chip => {
    chip.addEventListener('click', () => {
      const promptText = chip.getAttribute('data-prompt') || '';
      if (questionInput && promptText) {
        questionInput.value = promptText;
        questionInput.focus();
      }
    });
  });
}

initUploadWorkflow();
initRagChat();
loadDocuments();
