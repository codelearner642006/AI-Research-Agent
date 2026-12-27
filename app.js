/* AI Research Agent Studio - Interactive Application Engine */

document.addEventListener('DOMContentLoaded', () => {
  // Initialize Lucide Icons safely
  try {
    if (window.lucide && typeof lucide.createIcons === 'function') {
      lucide.createIcons();
    }
  } catch (e) {
    console.warn("Lucide icon init bypassed:", e);
  }

  // State Management
  const state = {
    currentTab: 'studio',
    isSearching: false,
    query: '',
    papers: [],
    chunks: [],
    claims: [],
    logs: [],
    graphNodes: [],
    graphLinks: []
  };

  // --- Remove demo claims from the page ---
  const acc = document.getElementById('statAccuracy');
  if (acc) acc.innerText = 'N/A';
  const audit = document.getElementById('reportDateText');
  if (audit) {
    const label = audit.closest('span').nextElementSibling;
    if (label) label.innerText = 'Audit: not automated yet';
  }

  // --- TAB NAVIGATION ---
  const navBtns = document.querySelectorAll('.nav-btn');
  const tabContents = document.querySelectorAll('.tab-content');

  navBtns.forEach(btn => {
    btn.addEventListener('click', () => {
      const targetTab = btn.dataset.tab;
      state.currentTab = targetTab;

      navBtns.forEach(b => b.classList.remove('active'));
      tabContents.forEach(tc => tc.classList.remove('active'));

      btn.classList.add('active');
      const activeContent = document.getElementById(targetTab);
      if (activeContent) activeContent.classList.add('active');

      if (targetTab === 'graph') {
        renderKnowledgeGraph();
      } else if (targetTab === 'codelab') {
        loadCodeLabFile('agent_backend.py');
      }
    });
  });

  // --- GLOBAL CHIP SELECTION HANDLER ---
  window.selectChipTopic = function(chipElement) {
    const searchInput = document.getElementById('researchQueryInput');
    if (searchInput && chipElement) {
      const topic = chipElement.dataset.topic || chipElement.innerText;
      searchInput.value = topic;
      window.launchResearchPipeline();
    }
  };

  // --- QUICK TOPIC CHIPS ---
  const chips = document.querySelectorAll('.chip');
  const searchInput = document.getElementById('researchQueryInput');
  chips.forEach(chip => {
    // click handled by onclick in index.html
  });

  // --- ENTER KEY SUPPORT ---
  if (searchInput) {
    searchInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        window.launchResearchPipeline();
      }
    });
  }

  // --- REAL BACKEND PIPELINE ---
  window.launchResearchPipeline = async function() {
    const searchInput = document.getElementById('researchQueryInput');
    const query = searchInput ? searchInput.value.trim() : '';
    if (!query || state.isSearching) return;

    state.isSearching = true;
    state.query = query;
    state.logs = [];
    state.papers = [];
    state.chunks = [];
    state.claims = [];

    const logsEl = document.getElementById('liveAgentLogs');
    if (logsEl) logsEl.innerHTML = '';
    const progressEl = document.getElementById('pipelineProgressBar');
    if (progressEl) progressEl.style.width = '5%';
    const reportSec = document.getElementById('reportPreviewSection');
    if (reportSec) reportSec.style.display = 'none';
    ['node-planner','node-search','node-rag','node-verifier','node-writer'].forEach(id => {
      const node = document.getElementById(id);
      if (node) node.className = 'agent-node';
    });
    updateStatusBadge('Processing', 'var(--accent-amber)');

    try {
      setAgentNodeState('node-planner', 'active');
      logMessage('Orchestrator', 'Sending your question to the Python research backend...');
      const pdfInput = document.getElementById('researchPdfInput');
      const pdfFile = pdfInput && pdfInput.files ? pdfInput.files[0] : null;
      const pdfStatus = document.getElementById('pdfUploadStatus');
      const requestPayload = { query };
      if (pdfFile) {
        if (pdfFile.size > 10 * 1024 * 1024) throw new Error('PDF must be 10 MB or smaller.');
        if (pdfFile.type !== 'application/pdf' && !pdfFile.name.toLowerCase().endsWith('.pdf')) {
          throw new Error('Please select a PDF file.');
        }
        if (pdfStatus) pdfStatus.textContent = 'Reading PDF…';
        const dataUrl = await new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(String(reader.result || '').split(',')[1] || '');
          reader.onerror = () => reject(new Error('Could not read the selected PDF.'));
          reader.readAsDataURL(pdfFile);
        });
        requestPayload.pdf_name = pdfFile.name;
        requestPayload.pdf_base64 = dataUrl;
      }
      const response = await fetch('/api/research', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(requestPayload)
      });
      if (pdfStatus) pdfStatus.textContent = pdfFile ? 'PDF included in evidence retrieval.' : 'No PDF selected.';
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || `Request failed (${response.status})`);
      state.result = result;
      state.papers = result.documents || [];
      state.chunks = result.chunks || [];
      state.claims = result.claims || [];

      const stages = [
        ['node-planner', 'Planner Agent'],
        ['node-search', 'Search Agent'],
        ['node-rag', 'RAG Synthesizer'],
        ['node-verifier', 'Evidence Linker'],
        ['node-writer', 'Report Writer']
      ];
      stages.forEach((stage, index) => {
        if (index > 0) setAgentNodeState(stages[index - 1][0], 'completed');
        setAgentNodeState(stage[0], 'active');
        if (progressEl) progressEl.style.width = `${20 + index * 18}%`;
      });
      (result.logs || []).forEach(item => logMessage(item.agent, item.message));
      if (result.errors && result.errors.length) result.errors.forEach(err => logMessage('Notice', err));

      const metrics = result.metrics || {};
      const setText = (id, value) => { const el = document.getElementById(id); if (el) el.innerText = value; };
      setText('statPapersCount', metrics.sources ?? state.papers.length);
      setText('statChunksCount', metrics.chunks_retrieved ?? state.chunks.length);
      setText('statCitationsCount', metrics.linked_excerpts ?? state.claims.length);
      setText('statAccuracy', 'N/A');
      renderSynthesisReport();
      renderMatrixTable();
      stages.forEach(stage => setAgentNodeState(stage[0], 'completed'));
      if (progressEl) progressEl.style.width = '100%';
      updateStatusBadge('Completed', 'var(--accent-emerald)');
      if (reportSec) {
        reportSec.style.display = 'block';
        reportSec.scrollIntoView({ behavior: 'smooth' });
      }
    } catch (error) {
      console.error(error);
      logMessage('Error', error.message || 'The research request failed.');
      updateStatusBadge('Failed', 'var(--accent-rose)');
    } finally {
      state.isSearching = false;
    }
  };

  function setAgentNodeState(nodeId, stateClass) {
    const node = document.getElementById(nodeId);
    if (!node) return;
    if (stateClass === 'active') {
      node.className = 'agent-node active';
    } else if (stateClass === 'completed') {
      node.className = 'agent-node completed';
    }
  }

  function updateStatusBadge(text, color) {
    const badge = document.getElementById('pipelineStatusBadge');
    if (badge) {
      badge.querySelector('span').innerText = text;
      badge.querySelector('.status-dot').style.background = color;
      badge.querySelector('.status-dot').style.boxShadow = `0 0 8px ${color}`;
    }
  }

  function logMessage(agent, text) {
    const container = document.getElementById('liveAgentLogs');
    if (!container) return;
    const timeStr = new Date().toLocaleTimeString().split(' ')[0];
    const div = document.createElement('div');
    div.className = 'log-entry';
    div.innerHTML = `<span class="log-time">[${timeStr}]</span> <span class="log-agent">${agent}:</span> ${escapeHtml(text)}`;
    container.appendChild(div);
    container.scrollTop = container.scrollHeight;
  }

  // --- ACADEMIC SEARCH API ---
  async function fetchPapersForQuery(query) {
    const response = await fetch(`/api/arxiv?search_query=${encodeURIComponent(query)}&max_results=8`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Academic search failed');
    return data.papers || [];
  }

  // --- REPORT & MATRIX RENDERING ---
  function renderSynthesisReport() {
    const body = document.getElementById('reportMarkdownBody');
    if (!body) return;
    const result = state.result || {};
    const metrics = result.metrics || {};
    const dateEl = document.getElementById('reportDateText');
    const titleEl = document.getElementById('reportTitleText');
    if (dateEl) dateEl.innerText = new Date().toISOString().slice(0, 10);
    if (titleEl) titleEl.innerText = `Research Report: ${state.query}`;

    let html = `<p><strong>Question type:</strong> ${escapeHtml(result.query_type || 'general')} · <strong>Synthesis:</strong> ${escapeHtml(result.llm_provider || 'Not specified')} · <strong>Retrieval:</strong> ${escapeHtml(result.retrieval_method || 'Not specified')}</p>`;
    html += `<div class="notice-card" style="padding:12px;margin:12px 0;border:1px solid var(--border-color);border-radius:10px;"><strong>Evidence note:</strong> Sources are linked to excerpts. This version does not claim that every statement has been independently fact-checked. Grounding score: Not calculated.</div>`;
    html += `<h2>Research synthesis</h2><div class="research-answer">${markdownToSafeHtml(result.answer_markdown || 'No answer was generated.')}</div>`;
    html += `<h2>Cited excerpts (${(result.chunks || []).length})</h2><ol style="margin-left:20px;">`;
    (result.chunks || []).forEach(doc => {
      const url = safeUrl(doc.url);
      html += `<li style="margin-bottom:10px;"><strong>${escapeHtml(doc.title || 'Untitled source')}</strong> <span class="citation-badge">${escapeHtml(doc.source || 'Source')}</span><br><small>${escapeHtml((doc.authors || []).slice(0,4).join(', '))}</small><br>${url ? `<a href="${url}" target="_blank" rel="noopener noreferrer">Open source</a>` : ''}</li>`;
    });
    html += '</ol>';
    if (result.errors && result.errors.length) {
      html += `<h2>Retrieval notices</h2><ul>${result.errors.map(e => `<li>${escapeHtml(e)}</li>`).join('')}</ul>`;
    }
    body.innerHTML = html;
  }

  function markdownToSafeHtml(markdown) {
    // Escape first, then apply a deliberately small Markdown subset.
    let html = escapeHtml(markdown || '');
    html = html.replace(/^### (.+)$/gm, '<h3>$1</h3>')
      .replace(/^## (.+)$/gm, '<h2>$1</h2>')
      .replace(/^# (.+)$/gm, '<h2>$1</h2>')
      .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
      .replace(/\*(.+?)\*/g, '<em>$1</em>')
      .replace(/\[(\d+)\]/g, '<span class="citation-badge">[$1]</span>')
      .replace(/\n/g, '<br>');
    return html;
  }

  function safeUrl(value) {
    try {
      const url = new URL(value);
      return ['http:', 'https:'].includes(url.protocol) ? url.href : '';
    } catch (_) { return ''; }
  }

  function renderMatrixTable() {
    const tbody = document.getElementById('matrixTableBody');
    if (!tbody) return;

    let html = '';
    state.papers.forEach(p => {
      html += `
        <tr>
          <td><strong>${escapeHtml(p.title.slice(0, 70))}</strong><br><small style="color: var(--text-dim);">${escapeHtml(p.source || 'Source')} · ${escapeHtml(p.id || '')}</small></td>
          <td>${escapeHtml(p.source || 'Unknown')}</td>
          <td>${escapeHtml(p.published || 'Not provided')}</td>
          <td>${p.url ? `<a href="${safeUrl(p.url)}" target="_blank" rel="noopener noreferrer">Open source</a>` : 'Not available'}</td>
          <td>${escapeHtml((p.summary || '').slice(0, 180))}${(p.summary || '').length > 180 ? '…' : ''}</td>
        </tr>
      `;
    });
    tbody.innerHTML = html;
  }

  // --- CITATION INSPECTOR MODAL ---
  function openCitationModal(claim) {
    const modal = document.getElementById('citationModal');
    const title = document.getElementById('modalCitationTitle');
    const body = document.getElementById('modalCitationBody');

    title.innerText = `Source Audit Inspector ${claim.citation_id}`;
    body.innerHTML = `
      <div style="margin-bottom: 14px;">
        <span class="pill" style="background: rgba(16, 185, 129, 0.2); color: var(--accent-emerald);">Abstract excerpt (not verified)</span>
      </div>
      <h4 style="font-size: 1.1rem; margin-bottom: 8px; color: #a5b4fc;">${escapeHtml(claim.paper_title)}</h4>
      <div style="font-size: 0.85rem; color: var(--text-muted); margin-bottom: 16px;">
        <strong>Authors:</strong> ${escapeHtml(claim.authors)} | <strong>arXiv ID:</strong> ${claim.paper_id}
      </div>
      <div style="background: rgba(10, 13, 20, 0.8); border: 1px solid var(--border-accent); padding: 16px; border-radius: 8px; font-style: italic; margin-bottom: 16px;">
        "${escapeHtml(claim.claim)}"
      </div>
      <a href="https://arxiv.org/abs/${claim.paper_id}" target="_blank" class="btn-primary" style="display: inline-flex; text-decoration: none; padding: 10px 18px; font-size: 0.85rem;">
        View Primary Paper on arXiv.org
      </a>
    `;
    modal.classList.add('active');
  }

  const closeModalBtn = document.getElementById('closeModalBtn');
  if (closeModalBtn) {
    closeModalBtn.addEventListener('click', () => {
      document.getElementById('citationModal').classList.remove('active');
    });
  }

  // --- KNOWLEDGE GRAPH CANVAS RENDERING ---
  function renderKnowledgeGraph() {
    const canvas = document.getElementById('knowledgeGraphCanvas');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    
    // Set canvas dimensions
    canvas.width = canvas.parentElement.clientWidth - 48;
    canvas.height = 480;

    const width = canvas.width;
    const height = canvas.height;

    // Nodes setup
    const nodes = [
      { id: 'root', label: state.query || 'AI Research Agent', color: '#6366f1', radius: 24, x: width/2, y: height/2 }
    ];

    const papers = state.papers.length > 0 ? state.papers : []; 
    papers.forEach((p, idx) => {
      const angle = (idx / papers.length) * Math.PI * 2;
      const px = width/2 + Math.cos(angle) * 160;
      const py = height/2 + Math.sin(angle) * 140;
      nodes.push({
        id: `paper_${idx}`,
        label: p.title.slice(0, 22) + '...',
        color: '#8b5cf6',
        radius: 16,
        x: px,
        y: py
      });
    });

    // Draw lines & nodes
    ctx.clearRect(0, 0, width, height);

    // Draw connecting edges
    ctx.strokeStyle = 'rgba(99, 102, 241, 0.25)';
    ctx.lineWidth = 2;
    for (let i = 1; i < nodes.length; i++) {
      ctx.beginPath();
      ctx.moveTo(nodes[0].x, nodes[0].y);
      ctx.lineTo(nodes[i].x, nodes[i].y);
      ctx.stroke();
    }

    // Draw nodes
    nodes.forEach(node => {
      ctx.beginPath();
      ctx.arc(node.x, node.y, node.radius, 0, Math.PI * 2);
      ctx.fillStyle = node.color;
      ctx.fill();
      ctx.strokeStyle = '#ffffff';
      ctx.lineWidth = 2;
      ctx.stroke();

      // Node labels
      ctx.fillStyle = '#f3f4f6';
      ctx.font = '12px Inter, sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText(node.label, node.x, node.y + node.radius + 16);
    });
  }

  // --- CODE LAB FILE VIEWER ---
  const codeFiles = {
    'agent_backend.py': `"""CLI entry point for AI Research Agent 3.0."""
from server import load_env, run_research

load_env()
question = input("Enter a research question: ").strip()
result = run_research(question)
print(result["report_markdown"])`,
    'server.py': `def run_research(query: str):
    query_type = classify_query(query)
    sub_questions = plan_query(query, query_type)

    if query_type == "academic":
        documents = search_arxiv(query)
    else:
        documents = search_wikipedia(query)

    chunks = split_chunks(documents)
    relevant, method = retrieve_chunks(query, chunks)
    answer, provider = call_llm(query, query_type, relevant)
    return { query, query_type, documents, chunks: relevant, answer_markdown: answer, llm_provider: provider }`,
    'app.js': `const response = await fetch('/api/research', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ query })
});
const result = await response.json();
renderResearchReport(result);`
  };

  function loadCodeLabFile(filename) {
    const codeEl = document.getElementById('codeViewerContent');
    if (codeEl && codeFiles[filename]) {
      codeEl.innerText = codeFiles[filename];
    }
  }

  document.querySelectorAll('.file-item').forEach(item => {
    item.addEventListener('click', () => {
      document.querySelectorAll('.file-item').forEach(f => f.classList.remove('active'));
      item.classList.add('active');
      loadCodeLabFile(item.dataset.file);
    });
  });

  // --- EXPORT FUNCTIONALITY ---
  const exportBibBtn = document.getElementById('exportBibtexBtn');
  if (exportBibBtn) {
    exportBibBtn.addEventListener('click', () => {
      const entries = (state.papers || []).map((p, index) => {
        const key = String(p.id || `source${index + 1}`).replace(/[^A-Za-z0-9]/g, '');
        const authors = (p.authors || []).join(' and ');
        const year = (p.published || '').slice(0, 4);
        return `@misc{${key || `source${index + 1}`},\n  title = {${p.title || 'Untitled source'}},\n  author = {${authors}},\n  year = {${year}},\n  howpublished = {${p.source || 'Web source'}},\n  url = {${p.url || ''}}\n}`;
      });
      const url = URL.createObjectURL(new Blob([entries.join('\n\n')], { type: 'text/plain' }));
      const a = document.createElement('a');
      a.href = url;
      a.download = 'references.bib';
      a.click();
      URL.revokeObjectURL(url);
    });
  }

  const exportMdBtn = document.getElementById('exportMarkdownBtn');
  if (exportMdBtn) {
    exportMdBtn.addEventListener('click', () => {
      const content = document.getElementById('reportMarkdownBody').innerText;
      const blob = new Blob([content], { type: 'text/markdown' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `AI_Research_Report_${Date.now()}.md`;
      a.click();
    });
  }

  // --- INITIALIZE DEFAULT ARXIV SEARCH TAB ---
  const searchArxivBtn = document.getElementById('searchArxivExplorerBtn');
  if (searchArxivBtn) {
    searchArxivBtn.addEventListener('click', async () => {
      const query = document.getElementById('arxivExplorerInput').value;
      const papers = await fetchPapersForQuery(query);
      const grid = document.getElementById('arxivResultsGrid');
      grid.innerHTML = '';

      papers.forEach(p => {
        const card = document.createElement('div');
        card.className = 'guide-card';
        card.innerHTML = `
          <div class="guide-step-badge">arXiv:${p.id}</div>
          <h3>${escapeHtml(p.title)}</h3>
          <p style="font-size: 0.85rem; color: var(--text-muted); margin-bottom: 12px;">${escapeHtml(p.authors.join(', '))}</p>
          <p>${escapeHtml(p.summary.slice(0, 200))}...</p>
          <a href="${p.pdf_url}" target="_blank" class="btn-secondary" style="display: inline-flex; font-size: 0.8rem; text-decoration: none; margin-top: 10px;">
            Download PDF
          </a>
        `;
        grid.appendChild(card);
      });
    });
  }

  function escapeHtml(str) {
    return str.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  // --- OPTIONAL BROWSER VOICE INPUT / OUTPUT ---
  const voiceButton = document.getElementById('voiceInputBtn');
  if (voiceButton) {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      voiceButton.disabled = true;
      voiceButton.title = 'Voice input is not supported in this browser. Try Chrome or Edge.';
    } else {
      voiceButton.addEventListener('click', () => {
        const recognition = new SpeechRecognition();
        recognition.lang = 'en-IN';
        recognition.interimResults = false;
        recognition.maxAlternatives = 1;
        voiceButton.innerText = 'Listening…';
        recognition.onresult = event => {
          const transcript = event.results[0][0].transcript;
          const input = document.getElementById('researchQueryInput');
          if (input) input.value = transcript;
          voiceButton.innerText = '🎙 Voice input';
        };
        recognition.onerror = () => { voiceButton.innerText = '🎙 Voice input'; };
        recognition.onend = () => { voiceButton.innerText = '🎙 Voice input'; };
        recognition.start();
      });
    }
  }
  const speakButton = document.getElementById('speakAnswerBtn');
  if (speakButton) {
    speakButton.addEventListener('click', () => {
      if (!('speechSynthesis' in window) || !state.result) return;
      window.speechSynthesis.cancel();
      const text = (state.result.answer_markdown || '').replace(/[#*_`]/g, '').slice(0, 7000);
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.lang = 'en-IN';
      window.speechSynthesis.speak(utterance);
    });
  }
});
