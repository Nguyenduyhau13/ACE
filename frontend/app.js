const API = window.location.protocol === 'file:' ? 'http://localhost:5000/api' : '/api';
let currentDataset = 'all';
let isLoading = false;

// ── DOM refs ──────────────────────────────────────────────────
const problemInput = document.getElementById('problemInput');
const groundTruth = document.getElementById('groundTruth');
const btnSend = document.getElementById('btnSend');
const btnRandom = document.getElementById('btnRandom');
const btnRefresh = document.getElementById('btnRefresh');
const btnClearChat = document.getElementById('btnClearChat');
const btnPipeline = document.getElementById('btnPipeline');
const btnViewPlaybook = document.getElementById('btnViewPlaybook');
const chatArea = document.getElementById('chatArea');
const messagesContainer = document.getElementById('messagesContainer');
const welcomeScreen = document.getElementById('welcomeScreen');
const charCount = document.getElementById('charCount');
const sampleList = document.getElementById('sampleList');
const sidebarToggle = document.getElementById('sidebarToggle');
const mobileMenuBtn = document.getElementById('mobileMenuBtn');
const sidebar = document.querySelector('.sidebar');

// Pipeline nodes
const pipeGEN = document.getElementById('pipeGEN');
const pipeREF = document.getElementById('pipeREF');
const pipeCUR = document.getElementById('pipeCUR');

// ── Init ──────────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  initMathCanvas();
  loadSamples();
  loadStats();
  setupEventListeners();
  loadChatHistory();
});

function setupEventListeners() {
  problemInput.addEventListener('input', onInputChange);
  problemInput.addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendProblem(); }
  });
  btnSend.addEventListener('click', sendProblem);
  btnRandom.addEventListener('click', loadRandom);
  btnRefresh.addEventListener('click', () => loadSamples(currentDataset));
  btnClearChat.addEventListener('click', clearChat);
  btnPipeline.addEventListener('click', showPipelineModal);
  btnViewPlaybook.addEventListener('click', showPlaybookModal);
  sidebarToggle.addEventListener('click', toggleSidebar);
  mobileMenuBtn.addEventListener('click', () => {
    if (window.innerWidth <= 768) {
      sidebar.classList.toggle('mobile-open');
    } else {
      toggleSidebar();
    }
  });
  document.getElementById('closePipelineModal').addEventListener('click', () => {
    document.getElementById('pipelineModal').style.display = 'none';
  });
  document.getElementById('closePlaybookModal').addEventListener('click', () => {
    document.getElementById('playbookModal').style.display = 'none';
  });

  // Dataset tabs
  document.querySelectorAll('.ds-tab').forEach(tab => {
    tab.addEventListener('click', () => {
      document.querySelectorAll('.ds-tab').forEach(t => t.classList.remove('active'));
      tab.classList.add('active');
      currentDataset = tab.dataset.ds;
      loadSamples(currentDataset === 'all' ? null : currentDataset);
    });
  });

  // Example chips
  document.querySelectorAll('.example-chip').forEach(chip => {
    chip.addEventListener('click', () => {
      problemInput.value = chip.dataset.problem;
      groundTruth.value = chip.dataset.gt || '';
      onInputChange();
      problemInput.focus();
    });
  });
}

function onInputChange() {
  const val = problemInput.value.trim();
  charCount.textContent = `${problemInput.value.length} ký tự`;
  btnSend.disabled = val.length === 0 || isLoading;
}

function toggleSidebar() {
  sidebar.classList.toggle('collapsed');
}

// ── Data Loading ──────────────────────────────────────────────
async function loadSamples(dataset = null) {
  sampleList.innerHTML = '<div class="loading-samples"><div class="spinner-sm"></div> Đang tải...</div>';
  try {
    const url = dataset ? `${API}/problems?dataset=${dataset}&limit=8` : `${API}/problems?limit=8`;
    const r = await fetch(url);
    const data = await r.json();
    renderSamples(data.problems || []);
  } catch {
    sampleList.innerHTML = '<div class="loading-samples">❌ Không kết nối được server</div>';
  }
}

function renderSamples(problems) {
  if (!problems.length) { sampleList.innerHTML = '<div class="loading-samples">Không có bài toán</div>'; return; }
  sampleList.innerHTML = problems.map(p => `
    <div class="sample-item" onclick="useSample('${escHtml(p.problem)}','${escHtml(p.answer || '')}')">
      <div class="sample-ds">${p.dataset} · ${p.difficulty}</div>
      <div class="sample-text">${p.problem.substring(0, 70)}...</div>
    </div>`).join('');
}

function useSample(problem, answer) {
  problemInput.value = problem;
  groundTruth.value = answer;
  onInputChange();
  if (window.innerWidth < 768) sidebar.classList.remove('mobile-open');
}

async function loadRandom() {
  try {
    const ds = currentDataset === 'all' ? '' : `?dataset=${currentDataset}`;
    const r = await fetch(`${API}/random-problem${ds}`);
    const data = await r.json();
    if (data.problem) {
      problemInput.value = data.problem.problem;
      groundTruth.value = data.problem.answer || '';
      onInputChange();
    }
  } catch { alert('Không thể tải bài ngẫu nhiên'); }
}

async function loadStats() {
  try {
    const r = await fetch(`${API}/stats`);
    const data = await r.json();
    const ds = data.dataset_stats || {};
    document.getElementById('stat-gsm8k').textContent = ds.GSM8K || 0;
    document.getElementById('stat-math').textContent = ds.MATH || 0;
    document.getElementById('stat-olympiad').textContent = ds.Olympiad || 0;
    document.getElementById('stat-vietnamese').textContent = ds.Vietnamese || 0;
    const ps = data.playbook_stats || {};
    document.getElementById('pb-total').textContent = ps.total_problems || 0;
    document.getElementById('pb-approved').textContent = ps.total_approved || 0;
    document.getElementById('pb-rules').textContent = data.total_rules || 0;
    if (data.mode === 'api') {
      document.querySelector('.badge-dot').className = 'badge-dot api';
      document.querySelector('.system-badge span').textContent = 'API Mode';
    }
  } catch { }
}

// ── Send Problem ──────────────────────────────────────────────
let lastPipelineLog = [];

async function sendProblem() {
  const problem = problemInput.value.trim();
  if (!problem || isLoading) return;
  const gt = groundTruth.value.trim();

  showMessages();
  appendUserMsg(problem, gt);
  problemInput.value = '';
  groundTruth.value = '';
  charCount.textContent = '0 ký tự';
  btnSend.disabled = true;
  isLoading = true;

  const thinkId = appendThinking();
  animatePipeline('gen');

  try {
    const r = await fetch(`${API}/solve`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ problem, ground_truth: gt || null })
    });

    if (!r.ok) {
      if (r.status === 503) {
        // May be an error JSON
        const data = await r.json();
        removeElement(thinkId);
        animatePipeline('reset');
        appendError(`❌ ${data.error || 'Pipeline failed. Check backend logs.'}`);
        return;
      }
      throw new Error(`HTTP Error ${r.status}`);
    }

    const reader = r.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');

      buffer = lines.pop(); // keep the last partial line in buffer

      for (const line of lines) {
        if (!line.trim()) continue;

        try {
          const event = JSON.parse(line);

          if (event.type === 'progress') {
            updateThinkingProgress(thinkId, event.module, event.status);
          } else if (event.type === 'error') {
            removeElement(thinkId);
            animatePipeline('reset');
            appendError(`❌ ${event.error || 'Pipeline error.'}`);
            isLoading = false;
            btnSend.disabled = false;
            return;
          } else if (event.type === 'result') {
            const data = event.data;
            removeElement(thinkId);
            lastPipelineLog = data.pipeline_log || [];
            animatePipeline('done');
            appendResult(data);
            saveToChatHistory(problem, gt, data);
            loadStats();
            isLoading = false;
            btnSend.disabled = false;
            return;
          }
        } catch (e) {
          console.error('Error parsing stream JSON:', e, line);
        }
      }
    }
  } catch (err) {
    removeElement(thinkId);
    animatePipeline('reset');
    appendError('Cannot connect to backend. Run: python backend/app.py');
  }

  isLoading = false;
  btnSend.disabled = false;
}

// ── Message Rendering ─────────────────────────────────────────
function showMessages() {
  welcomeScreen.style.display = 'none';
  messagesContainer.style.display = 'flex';
}

function appendUserMsg(problem, gt) {
  const id = 'msg_' + Date.now();
  const gtBadge = gt ? `<div style="font-size:11px;opacity:0.7;margin-top:4px">GT: ${escHtml(gt)}</div>` : '';
  messagesContainer.innerHTML += `
    <div class="msg msg-user" id="${id}">
      <div class="msg-bubble">${escHtml(problem)}${gtBadge}</div>
    </div>`;
  scrollBottom();
  if (window.MathJax) {
    MathJax.typesetPromise([document.getElementById(id)]).catch((err) => console.log(err));
  }
  return id;
}

function appendThinking() {
  const id = 'think_' + Date.now();
  messagesContainer.innerHTML += `
    <div class="msg msg-ai" id="${id}">
      <div class="thinking-bubble">
        <div class="thinking-steps">
          <div class="thinking-step active" id="${id}_s1"><div class="t-loader"></div> <span><b>GEN:</b> Phân tích và lập luận...</span></div>
          <div class="thinking-step" id="${id}_s2"><div class="t-loader"></div> <span><b>REFLECTOR:</b> Kiểm chứng ...</span></div>
          <div class="thinking-step" id="${id}_s3"><div class="t-loader"></div> <span><b>CURATOR:</b> Lưu trữ Playbook...</span></div>
        </div>
      </div>
    </div>`;
  scrollBottom();
  return id;
}

function updateThinkingProgress(id, module, status) {
  const s1 = document.getElementById(`${id}_s1`);
  const s2 = document.getElementById(`${id}_s2`);
  const s3 = document.getElementById(`${id}_s3`);
  if (!s1 || !s2 || !s3) return;

  // Map module string to element
  const elMap = { 'GEN': s1, 'REFLECTOR': s2, 'CURATOR': s3 };
  const targetEl = elMap[module];
  if (!targetEl) return;

  if (status === 'running') {
    // If returning to GEN (looping), reset REF and CURATOR
    if (module === 'GEN') {
      s2.classList.remove('active', 'done');
      s3.classList.remove('active', 'done');
    }

    // Mark target as active, remove done
    targetEl.classList.remove('done');
    targetEl.classList.add('active');
  } else if (status === 'done') {
    targetEl.classList.remove('active');
    targetEl.classList.add('done');
  }
}

function appendResult(data) {
  const id = 'res_' + Date.now();
  const approved = data.approved;
  const score = data.quality_score || 0;
  const grade = data.grade || '';
  const iters = data.iterations_used || 1;
  const mode = '🌐 ACE-MATH AI';
  const elapsed = data.elapsed_seconds || 0;

  const ci = data.ci_results || {};
  const cj = data.cj_results || {};
  const ciChecks = Object.entries(ci.checks || {}).map(([k, v]) => checkHtml(k, v)).join('');
  const cjChecks = Object.entries(cj.checks || {}).map(([k, v]) => checkHtml(k, v)).join('');

  let steps = data.trajectory?.reasoning_steps || [];
  let solutionText = data.solution || '';

  // --- RAW JSON BEAUTIFIER FALLBACK ---
  if (steps.length === 0 && (solutionText.trim().startsWith('{') || solutionText.trim().startsWith('['))) {
    const raw = solutionText;
    const stepBlocks = raw.split(/"step"\s*:\s*\d+,?/);
    let extractedSteps = [];
    if (stepBlocks.length > 1) {
      for (let b = 1; b < stepBlocks.length; b++) {
        const block = stepBlocks[b];
        const phaseMatch = block.match(/"phase"\s*:\s*"(.*?)"/);
        const thoughtMatch = block.match(/"thought"\s*:\s*"(.*?)"/);
        const actionMatch = block.match(/"action"\s*:\s*"(.*?)"/);
        const obsMatch = block.match(/"observation"\s*:\s*"(.*?)"/);
        if (phaseMatch || thoughtMatch || actionMatch || obsMatch) {
          extractedSteps.push({
            phase: phaseMatch ? phaseMatch[1].replace(/\\\\/g, '\\') : 'Bước ' + b,
            thought: thoughtMatch ? thoughtMatch[1].replace(/\\\\/g, '\\') : '',
            action: actionMatch ? actionMatch[1].replace(/\\\\/g, '\\') : '',
            observation: obsMatch ? obsMatch[1].replace(/\\\\/g, '\\') : ''
          });
        }
      }
    }
    if (extractedSteps.length > 0) {
      steps = extractedSteps;
    }
    const solMatch = raw.match(/"solution"\s*:\s*"(.*?)"/);
    if (solMatch) {
      solutionText = solMatch[1].replace(/\\\\/g, '\\');
    } else {
      solutionText = `<div style="background:var(--bg-card-hover);padding:12px;border-radius:12px;font-family:monospace;font-size:12px;white-space:pre-wrap;color:var(--text-secondary);border:1px dashed var(--border);margin-bottom:10px;"><strong style="color:var(--primary);font-family:var(--font-family);">⚠️ Lời giải đang được tạo dở dang (Bị ngắt do quá dài):</strong>\n\n${escHtml(raw)}</div>`;
    }
  }
  // ------------------------------------

  const stepsHtml = steps.map((s, i) => `
    <div class="reasoning-step">
      <div class="step-num">${i + 1}</div>
      <div class="step-body">
        <div class="step-phase">${s.phase || 'Bước ' + (i + 1)}</div>
        <div class="step-detail">💭 ${escHtml(s.thought || '')}<br>⚡ ${escHtml(s.action || '')}<br>👁️ ${escHtml(s.observation || '')}</div>
      </div>
    </div>`).join('');

  const bd = data.scoring_breakdown || {};
  const bdHtml = Object.entries(bd).map(([k, v]) => `
    <div class="breakdown-item">
      <div class="breakdown-val">${(v * 100).toFixed(0)}%</div>
      <div class="breakdown-key">${k}</div>
    </div>`).join('');

  const barPct = Math.min((score / 5) * 100, 100);
  const approvedClass = approved ? 'approved' : 'rejected';

  messagesContainer.innerHTML += `
    <div class="msg msg-ai" id="${id}">
      <div class="result-card">
        <div class="result-header">
          <span class="result-title">Kết quả phân tích · ${mode} · ${elapsed}s · Vòng lặp: ${iters}</span>
          <span class="result-badge badge-${approvedClass}">${approved ? '✅ APPROVED' : '⚠️ NEEDS REVIEW'}</span>
        </div>
        <div class="ai-tabs">
          <button class="ai-tab active" onclick="switchTab('${id}','solution',this)">💡 Lời giải</button>
          <button class="ai-tab" onclick="switchTab('${id}','reasoning',this)">🗺️ Lộ trình</button>
          <button class="ai-tab" onclick="switchTab('${id}','analysis',this)">🧠 Phân tích & Luật</button>
          <button class="ai-tab" onclick="switchTab('${id}','checks',this)">✔️ Kiểm tra</button>
          <button class="ai-tab" onclick="switchTab('${id}','score',this)">⭐ Điểm số</button>
        </div>
        <div id="${id}_solution" class="tab-pane active">
          <div class="solution-text">${formatSolution(solutionText)}</div>
        </div>
        <div id="${id}_analysis" class="tab-pane">
          <!-- Phân tích đề bài -->
          <div style="margin-bottom: 20px;">
             <h3 style="font-size:14px; font-weight:700; color:var(--text); margin-bottom:12px;">🔍 Phân tích đề bài</h3>
             <div style="background:var(--bg-card); padding:16px; border-radius:12px; border:1px solid var(--border);">
                <div style="margin-bottom:8px"><strong>Mục tiêu:</strong> ${escHtml(data.trajectory?.deconstruction?.goal || 'Không có')}</div>
                <div style="margin-bottom:8px"><strong>Giả thiết:</strong> ${escHtml(data.trajectory?.deconstruction?.givens || 'Không có')}</div>
                <div><strong>Chiến lược:</strong> ${escHtml(data.trajectory?.deconstruction?.strategy || 'Không có')}</div>
             </div>
          </div>
          
          <!-- Luật tư duy rút ra từ bài này -->
          <div style="margin-bottom: 20px;">
             <h3 style="font-size:14px; font-weight:700; color:var(--text); margin-bottom:12px;">📌 Luật tư duy rút ra (Cho bài này)</h3>
             ${data.lesson_data?.extracted_rules?.length ?
      data.lesson_data.extracted_rules.map(r => `<div class="rule-item"><span class="rule-priority ${r.priority}">${r.priority}</span><span class="rule-text">${escHtml(r.rule)}</span></div>`).join('')
      : '<div class="empty-state" style="padding:10px; font-size:13px; color:var(--text-muted); border:1px dashed var(--border); border-radius:8px;">Không rút ra được luật mới nào</div>'}
          </div>

          <!-- Toàn bộ Playbook hiện có -->
          <div>
             <h3 style="font-size:14px; font-weight:700; color:var(--text); margin-bottom:12px;">📚 Toàn bộ Playbook (Đã áp dụng)</h3>
             ${data.used_rules?.length ?
      data.used_rules.map(r => `<div class="rule-item"><span class="rule-priority ${r.priority || 'medium'}">${r.priority || 'medium'}</span><span class="rule-text">${escHtml(r.rule)}</span></div>`).join('')
      : '<div class="empty-state" style="padding:10px; font-size:13px; color:var(--text-muted); border:1px dashed var(--border); border-radius:8px;">Không có luật nào trong Playbook được dùng</div>'}
             
             <!-- Nút xem full playbook -->
             <button class="btn-outline" style="margin-top:12px; width:100%" onclick="document.getElementById('btnViewPlaybook').click()">Xem toàn bộ Playbook của hệ thống</button>
          </div>
        </div>
        <div id="${id}_reasoning" class="tab-pane">${stepsHtml || '<div class="empty-state">Không có lộ trình chi tiết</div>'}</div>
        <div id="${id}_checks" class="tab-pane">
          <div style="font-size:11px;font-weight:700;color:var(--text-muted);margin-bottom:8px">Điều kiện Logic (Logical Checks)</div>
          <div class="checks-grid">${ciChecks}</div>
          <div style="font-size:11px;font-weight:700;color:var(--text-muted);margin:14px 0 8px">Kiểm tra Từng bước (Step Checks)</div>
          <div class="checks-grid">${cjChecks}</div>
        </div>
        <div id="${id}_score" class="tab-pane">
          <div class="score-display">
            <div class="score-big ${approvedClass}">${score.toFixed(1)}<span style="font-size:24px">/5</span></div>
            <div class="score-grade">${grade}</div>
            <div class="score-bar-wrap"><div class="score-bar ${approvedClass}" style="width:${barPct}%"></div></div>
            <div style="font-size:12px;color:var(--text-muted);margin-bottom:12px">${data.curation_message || ''}</div>
            <div class="score-breakdown">${bdHtml}</div>
          </div>
        </div>
      </div>
    </div>`;
  scrollBottom();
  if (window.MathJax) {
    MathJax.typesetPromise([document.getElementById(id)]).catch((err) => console.log(err));
  }
}

function checkHtml(id, data) {
  const icon = data.passed ? '✅' : '❌';
  const statusClass = data.passed ? 'passed' : 'failed';
  return `<div class="check-item ${statusClass}">
    <div class="check-header"><span class="check-icon">${icon}</span><span class="check-name">${escHtml(data.name || id)}</span></div>
    <div class="check-note">${escHtml(data.note || '')}</div>
  </div>`;
}

function switchTab(resId, tab, btn) {
  document.querySelectorAll(`#${resId}_solution, #${resId}_reasoning, #${resId}_analysis, #${resId}_checks, #${resId}_score`)
    .forEach(el => el.classList.remove('active'));
  document.getElementById(`${resId}_${tab}`).classList.add('active');
  const card = btn.closest('.result-card');
  card.querySelectorAll('.ai-tab').forEach(t => t.classList.remove('active'));
  btn.classList.add('active');
}

function appendError(msg) {
  messagesContainer.innerHTML += `
    <div class="msg msg-ai">
      <div class="msg-bubble" style="border-color:rgba(239,68,68,0.4);background:rgba(239,68,68,0.06)">
        ❌ ${escHtml(msg)}
      </div>
    </div>`;
  scrollBottom();
}

// ── Pipeline Animation ────────────────────────────────────────
function animatePipeline(phase) {
  pipeGEN.className = 'pipe-node'; pipeREF.className = 'pipe-node'; pipeCUR.className = 'pipe-node';
  if (phase === 'gen') { pipeGEN.classList.add('running'); }
  else if (phase === 'ref') { pipeGEN.classList.add('done'); pipeREF.classList.add('running'); }
  else if (phase === 'cur') { pipeGEN.classList.add('done'); pipeREF.classList.add('done'); pipeCUR.classList.add('running'); }
  else if (phase === 'done') { pipeGEN.classList.add('done'); pipeREF.classList.add('done'); pipeCUR.classList.add('done'); }
  else { pipeGEN.classList.add('active'); }
}

// ── Modals ────────────────────────────────────────────────────
function showPipelineModal() {
  const modal = document.getElementById('pipelineModal');
  const body = document.getElementById('pipelineModalBody');
  if (!lastPipelineLog.length) {
    body.innerHTML = '<div class="empty-state">Chưa có pipeline nào được thực thi. Hãy giải một bài toán trước.</div>';
  } else {
    body.innerHTML = lastPipelineLog.map(p => `
      <div class="pipeline-phase">
        <div class="phase-icon ${p.phase.toLowerCase()}">${p.phase === 'GEN' ? '🧠' : p.phase === 'REFLECTOR' ? '🔍' : '📚'}</div>
        <div class="phase-info">
          <div class="phase-name">${p.phase} · Vòng ${p.iteration || 1}</div>
          <div class="phase-detail">${JSON.stringify(Object.fromEntries(Object.entries(p).filter(([k]) => !['phase', 'iteration'].includes(k))))}</div>
        </div>
      </div>`).join('');
  }
  modal.style.display = 'flex';
}

async function showPlaybookModal() {
  const modal = document.getElementById('playbookModal');
  const body = document.getElementById('playbookModalBody');
  modal.style.display = 'flex';
  body.innerHTML = '<div class="loading-state"><div class="spinner"></div><p>Đang tải...</p></div>';
  try {
    const r = await fetch(`${API}/playbook`);
    const data = await r.json();
    const entries = data.recent_entries || [];
    const rules = data.top_rules || [];
    const stats = data.stats || {};
    body.innerHTML = `
      <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-bottom:20px">
        <div class="pb-stat"><span class="pb-num">${stats.total_problems || 0}</span><span class="pb-label">Tổng bài</span></div>
        <div class="pb-stat"><span class="pb-num">${stats.total_approved || 0}</span><span class="pb-label">Đã duyệt</span></div>
        <div class="pb-stat"><span class="pb-num" style="color:var(--accent2)">${data.total_rules || 0}</span><span class="pb-label">Luật tư duy</span></div>
      </div>
      <div style="font-size:12px;font-weight:700;color:var(--primary-light);margin-bottom:10px">📌 Luật tư duy gần nhất</div>
      ${rules.length ? rules.map(r => `<div class="rule-item"><span class="rule-priority ${r.priority || 'medium'}">${r.priority || 'medium'}</span><span class="rule-text">${escHtml(r.rule || '')}</span></div>`).join('') : '<div class="empty-state">Chưa có luật nào</div>'}
      <div style="font-size:12px;font-weight:700;color:var(--primary-light);margin:16px 0 10px">📝 Bài toán gần nhất (Click để xem lại)</div>
      ${entries.length ? entries.map(e => `
        <div class="pb-entry" style="cursor:pointer; transition: all 0.2s;" onmouseover="this.style.borderColor='var(--primary)'" onmouseout="this.style.borderColor='var(--border)'" data-entry="${escHtml(JSON.stringify(e))}">
          <div class="pb-entry-header"><span class="pb-entry-id">${e.id}</span><span class="result-badge badge-${e.approved ? 'approved' : 'rejected'}">${e.quality_score}/5</span></div>
          <div class="pb-entry-problem">${escHtml((e.problem || '').substring(0, 120))}...</div>
          <div class="pb-entry-meta"><span class="meta-tag">${e.problem_type || ''}</span><span class="meta-tag">${e.dataset || ''}</span></div>
        </div>`).join('') : '<div class="empty-state">Chưa có bài nào trong Playbook</div>'}`;

    // Add click event for playbook entries
    body.querySelectorAll('.pb-entry').forEach(el => {
      el.addEventListener('click', function () {
        const entryDataStr = this.getAttribute('data-entry');
        if (entryDataStr) {
          try {
            const entry = JSON.parse(entryDataStr);
            document.getElementById('playbookModal').style.display = 'none';

            showMessages();
            appendUserMsg(entry.problem, '');

            const fakeData = {
              approved: entry.approved,
              quality_score: entry.quality_score,
              grade: entry.grade,
              iterations_used: entry.iterations_needed || 1,
              elapsed_seconds: 0,
              ci_results: entry.full_reflect_result?.ci_results || {},
              cj_results: entry.full_reflect_result?.cj_results || {},
              trajectory: entry.full_gen_result?.trajectory || {},
              scoring_breakdown: entry.full_scoring?.breakdown || {},
              solution: entry.full_gen_result?.solution || entry.solution_summary,
              lesson_data: entry.full_reflect_result?.lesson_data || {},
              curation_message: entry.full_scoring?.message || '',
              used_rules: entry.full_gen_result?.used_rules || []
            };

            appendResult(fakeData);
            window.scrollTo(0, document.body.scrollHeight);
          } catch (e) {
            console.error(e);
          }
        }
      });
    });
  } catch (err) {
    body.innerHTML = '<div class="empty-state">❌ Không tải được Playbook</div>';
  }
}

// ── Utilities ─────────────────────────────────────────────────
function clearChat() {
  messagesContainer.innerHTML = '';
  messagesContainer.style.display = 'none';
  welcomeScreen.style.display = 'flex';
  animatePipeline('reset');
  lastPipelineLog = [];
  localStorage.removeItem('ace_math_history');
}

function scrollBottom() {
  setTimeout(() => chatArea.scrollTo({ top: chatArea.scrollHeight, behavior: 'smooth' }), 50);
}

function removeElement(id) {
  const el = document.getElementById(id);
  if (el) el.remove();
}

function escHtml(str) {
  return String(str).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function formatSolution(text) {
  if (text.trim().startsWith('<div')) return text;
  return escHtml(text)
    .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
    .replace(/\*(.*?)\*/g, '<em>$1</em>')
    .replace(/\n/g, '<br>');
}

// ── Math Canvas Background ────────────────────────────────────
function initMathCanvas() {
  const canvas = document.getElementById('math-canvas');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  canvas.width = window.innerWidth;
  canvas.height = window.innerHeight;

  const symbols = ['∑', '∫', 'π', '∞', '√', '∂', 'α', 'β', 'γ', '∈', '∀', '∃', '≤', '≥', '±', '×', '÷', '≠', '≈', '∆'];
  const particles = Array.from({ length: 30 }, () => ({
    x: Math.random() * canvas.width,
    y: Math.random() * canvas.height,
    vx: (Math.random() - 0.5) * 0.3,
    vy: (Math.random() - 0.5) * 0.3,
    sym: symbols[Math.floor(Math.random() * symbols.length)],
    size: 12 + Math.random() * 14,
    alpha: 0.3 + Math.random() * 0.4
  }));

  function draw() {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = '#6366f1';
    particles.forEach(p => {
      ctx.globalAlpha = p.alpha;
      ctx.font = `${p.size}px JetBrains Mono, monospace`;
      ctx.fillText(p.sym, p.x, p.y);
      p.x += p.vx; p.y += p.vy;
      if (p.x < -20) p.x = canvas.width + 20;
      if (p.x > canvas.width + 20) p.x = -20;
      if (p.y < -20) p.y = canvas.height + 20;
      if (p.y > canvas.height + 20) p.y = -20;
    });
    ctx.globalAlpha = 1;
    requestAnimationFrame(draw);
  }
  draw();
  window.addEventListener('resize', () => {
    canvas.width = window.innerWidth;
    canvas.height = window.innerHeight;
  });
}

// ── Chat History ──────────────────────────────────────────────
function saveToChatHistory(problem, gt, data) {
  try {
    let history = JSON.parse(localStorage.getItem('ace_math_history') || '[]');
    history.push({
      id: Date.now(),
      problem: problem,
      groundTruth: gt,
      resultData: data
    });
    if (history.length > 50) history = history.slice(history.length - 50);
    localStorage.setItem('ace_math_history', JSON.stringify(history));
  } catch (e) { console.error('Error saving history', e); }
}

function loadChatHistory() {
  try {
    const history = JSON.parse(localStorage.getItem('ace_math_history') || '[]');
    if (history.length > 0) {
      showMessages();
      history.forEach(item => {
        appendUserMsg(item.problem, item.groundTruth);
        appendResult(item.resultData);
      });
    }
  } catch (e) { console.error('Error loading history', e); }
}
