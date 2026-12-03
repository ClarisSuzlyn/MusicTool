import { state, on, emit } from '../store.js';
import {
  $, $$, api, esc, fmt, icon, langBadge, statusChip, meter, toast, emptyState,
  modal, openDrawer, closeDrawer,
} from '../util.js';

const view = {
  mode: 'standard',
  preset: 'balanced',
  scope: 'unanalyzed',
  limit: '',
  recheck: false,
  skip: true,
  monitored: '',
};

const PRESET_LABELS = { balanced: '均衡', precision: '高精度', recall: '高召回', legacy: '旧版兼容' };
const PRESET_HINTS = {
  balanced: '误判与漏判折中，适合日常整理',
  precision: '宁可漏判也不误判，适合最终归档',
  recall: '尽可能给出语种，适合先粗分再复核',
  legacy: '尽量贴近 MusicTool 旧版判定手感',
};

const SCOPE_OPTIONS = [
  ['unanalyzed', '未分析的曲目'],
  ['all', '全部曲目（强制重跑）'],
  ['instrumental', '纯音乐复核'],
  ['lowconf', '低置信度补跑'],
  ['selected', '音乐库中选中的曲目'],
];

function modeCards() {
  const modes = state.boot?.modes || {};
  return `<div class="mode-grid">${Object.entries(modes).map(([key, meta], index) => `
    <button class="mode-card ${view.mode === key ? 'on' : ''}" data-mode="${key}">
      <span class="num">${String(index + 1).padStart(2, '0')}</span>
      <strong>${esc(meta.label)}</strong>
      <span>${esc(meta.hint)}</span>
    </button>`).join('')}</div>`;
}

function presetSeg() {
  return `<div class="seg" id="preset-seg">${Object.entries(PRESET_LABELS).map(([key, label]) => `
    <button data-preset="${key}" class="${view.preset === key ? 'on' : ''}">${label}</button>`).join('')}</div>`;
}

async function ensureModelCatalog() {
  if (state.boot?.model_catalog?.length) return state.boot.model_catalog;
  try {
    const boot = await api('/api/bootstrap');
    state.boot = { ...(state.boot || {}), ...boot };
    return state.boot.model_catalog || [];
  } catch {
    return [];
  }
}

async function promptModelDownload(name, meta) {
  const size = meta?.size_mb ? `约 ${meta.size_mb} MB` : '模型文件';
  const ok = await modal({
    title: `模型 ${name} 尚未下载`,
    body: `当前模型 <b>${esc(name)}</b>（${size}）没有缓存，现在下载后才能开始音频分析。<br><br>下载在后台进行，完成后可以直接开始分类。`,
    confirmText: '立即下载',
    cancelText: '先不下载',
  });
  if (!ok) return false;
  try {
    await api('/api/models/download', { method: 'POST', body: { name } });
    toast(`已开始下载 ${name}，可在分类进度里查看；完成后再次点击开始分类`, { kind: 'ok', title: '模型下载中' });
  } catch (error) {
    toast(error.message, { kind: 'err', title: '无法开始下载' });
  }
  return false;
}

async function ensureModelReady() {
  const catalog = await ensureModelCatalog();
  const name = state.settings?.model?.name || state.engine?.model || 'small';
  const meta = catalog.find((item) => item.name === name);
  if (meta?.downloaded) return true;
  if (!meta) {
    // Catalog didn't load; don't silently start with a model that may be missing.
    return promptModelDownload(name, null);
  }
  return promptModelDownload(name, meta);
}

function runSettings() {
  const engine = state.engine || {};
  const gpu = engine.gpu || {};
  const settings = state.settings || {};
  const model = settings.model || {};
  const current = model.name || engine.model || 'small';
  const catalog = state.boot?.model_catalog || [];
  const models = catalog.length ? catalog : [
    { name: 'tiny', size_mb: 75, downloaded: false }, { name: 'base', size_mb: 145, downloaded: false },
    { name: 'small', size_mb: 466, downloaded: false }, { name: 'medium', size_mb: 1500, downloaded: false },
    { name: 'large-v3', size_mb: 3100, downloaded: false },
  ];
  const modelOptions = models.map((item) => `<option value="${esc(item.name)}" ${current === item.name ? 'selected' : ''}>${esc(item.name)} · ${item.downloaded ? '已缓存' : `需下载 ${item.size_mb} MB`}</option>`).join('');
  const selectedMeta = models.find((item) => item.name === current);
  const backend = model.backend || 'auto';
  const device = model.device || 'auto';
  const modelLine = `<div class="run-model-status" id="run-model-status">${modelStatusHtml(current, selectedMeta)}</div>`;
  return `<div class="card card-pad" id="run-config">
    <div class="row" style="justify-content:space-between;margin-bottom:2px">
      <div class="card-title">${icon('cpu')}执行设置</div>
      ${engine.available ? '<span class="chip chip-ok">引擎就绪</span>' : '<span class="chip chip-warn">仅文件名规则</span>'}
    </div>

    <div class="run-fields">
      <div class="field"><label>识别后端</label>
        <select class="select" id="run-backend" ${engine.available ? '' : 'disabled'}>
          <option value="auto" ${backend === 'auto' ? 'selected' : ''}>自动选择</option>
          <option value="whisper" ${backend === 'whisper' ? 'selected' : ''}>OpenAI Whisper</option>
          <option value="faster-whisper" ${backend === 'faster-whisper' ? 'selected' : ''}>faster-whisper</option>
        </select>
      </div>
      <div class="field"><label>模型</label>
        <select class="select" id="run-model">${modelOptions}</select>
      </div>
      <div class="field"><label>计算设备</label>
        <select class="select" id="run-device" ${engine.available ? '' : 'disabled'}>
          <option value="auto" ${device === 'auto' ? 'selected' : ''}>自动（优先 GPU）</option>
          <option value="cuda" ${device === 'cuda' ? 'selected' : ''}>GPU · CUDA</option>
          <option value="cpu" ${device === 'cpu' ? 'selected' : ''}>CPU</option>
        </select>
      </div>
    </div>
    ${modelLine}
    <div class="run-meta">
      <span>${icon('cpu')}${esc(engine.backend_label || '尚未加载识别后端')}</span>
      <span>${gpu.available ? `${esc(gpu.name)} · ${esc(gpu.memory || '')}` : '未检测到显卡'}</span>
      <span>FFmpeg ${engine.ffmpeg?.available ? '可用' : '未找到'}</span>
      <a class="ghost-btn" href="#/settings?section=model">${icon('settings')}完整模型设置</a>
      <span class="mono small muted" title="分类签名">${esc(state.boot?.app?.signature || '—')}</span>
    </div>
  </div>`;
}

function activeModelJob() {
  return (state.jobs || []).find((job) => job.kind === 'model' && ['queued', 'running'].includes(job.status));
}

function modelStatusHtml(current, selectedMeta) {
  const name = current || state.settings?.model?.name || state.engine?.model || 'small';
  const catalog = state.boot?.model_catalog || [];
  const meta = selectedMeta || catalog.find((item) => item.name === name);
  const job = activeModelJob();
  if (job) {
    const percent = Math.max(0, Math.min(100, Number(job.percent) || 0));
    const detail = job.paused
      ? `已暂停 · ${String(job.current || '').split(' · ').slice(0, 2).join(' · ') || '临时文件已保留'}`
      : (job.current || job.message || '正在连接模型服务器…');
    const label = String(job.title || '').replace(/^下载模型\s*/, '') || name;
    return `<span class="run-model-text warn">${icon('download')}下载 <strong>${esc(label)}</strong> ${percent}%${job.paused ? ' · 已暂停' : ''}</span>
      <span class="mini-progress ${percent <= 0 && !job.paused ? 'indeterminate' : ''}"><i style="width:${percent}%"></i></span>
      <span class="run-model-text muted">${esc(detail)}</span>
      <button class="ghost-btn" type="button" data-model-pause="${esc(job.id)}">${job.paused ? '继续' : '暂停'}</button>
      <button class="ghost-btn danger-text" type="button" data-model-cancel="${esc(job.id)}">取消</button>`;
  }
  if (meta?.downloaded) return '';
  if (!meta) return '';
  return `<span class="run-model-text warn">${icon('download')}当前模型 <strong>${esc(name)}</strong> 未缓存 · 约 ${fmt.num(meta.size_mb)} MB</span>
    <button class="ghost-btn" type="button" id="run-model-download">${icon('download')}立即下载</button>`;
}

function paintModelProgress() {
  const host = $('#run-model-status');
  if (host) host.innerHTML = modelStatusHtml();
  const job = (state.jobs || []).find((item) => item.kind === 'model');
  if (job && job.status === 'done') {
    const match = String(job.title || '').match(/下载模型\s+([\w.-]+)/);
    const name = match ? match[1] : '';
    const meta = (state.boot?.model_catalog || []).find((item) => item.name === name);
    if (meta) meta.downloaded = true;
    if (name === (state.settings?.model?.name || state.engine?.model)) {
      const option = [...($('#run-model')?.options || [])].find((item) => item.value === name);
      if (option) option.textContent = `${name} · 已缓存`;
    }
    const hostStatus = $('#run-model-status');
    if (hostStatus) hostStatus.innerHTML = modelStatusHtml();
  }
}

function jobRing(job) {  const percent = job.percent || 0;
  return `<div class="job-ring" style="--p:${percent}"><span>${Math.round(percent)}%</span></div>`;
}

function logHtml(job) {
  const logs = job?.logs || [];
  if (!logs.length) return '<div class="small muted">暂无日志。</div>';
  return `<div class="logbox">${logs.map((line) => `<div class="logline ${esc(line.level || '')}"><time>${new Date((line.t || 0) * 1000).toLocaleTimeString('zh-CN', { hour12: false })}</time><span>${esc(line.message)}</span></div>`).join('')}</div>`;
}

function monitorHtml() {
  const jobs = state.jobs || [];
  const runningJob = jobs.find((job) => job.kind === 'classify' && (job.status === 'running' || job.status === 'queued'));
  const active = runningJob || jobs.find((job) => job.kind === 'classify');
  if (!active) {
    return `<div class="card card-pad job-empty job-empty-quiet" id="job-card">
      <div class="row" style="justify-content:space-between;margin-bottom:4px">
        <div class="card-title">${icon('bolt')}分类进度</div>
        <span class="small muted">等待开始</span>
      </div>
      <div class="job-quiet-hint">开始分类后，这里会实时显示当前文件、进度、耗时和语言分布。</div>
    </div>`;
  }
  const running = active.status === 'running' || active.status === 'queued';
  const paused = Boolean(active.paused) && running;
  const result = active.result || {};
  const percent = Math.max(0, Math.min(100, Number(active.percent) || 0));
  const total = Number(active.total) || 0;
  const done = Number(active.done) || 0;
  const elapsed = Number(active.elapsed) || 0;
  const rate = elapsed > 0 && done > 0 ? done / elapsed : 0;
  const eta = running && !paused && rate > 0 && total > done ? Math.round((total - done) / rate) : 0;
  const complete = !running && percent >= 100 && !active.error && active.status !== 'cancelled';
  return `<div class="card card-pad job-card" id="job-card">
    <div class="row" style="justify-content:space-between;margin-bottom:2px">
      <div class="card-title">${icon('bolt')}分类进度</div>
      ${paused ? '<span class="chip chip-warn">已暂停</span>' : statusChip(active.status)}
    </div>
    <div class="job-head">
      ${jobRing({ percent })}
      <div class="job-meta">
        <div class="row"><strong>${esc(active.title || '智能分类')}${paused ? ' · 已暂停' : ''}</strong>${running ? `<span class="chip chip-ghost">${done} / ${total || '?'}</span>` : ''}</div>
        <span class="small">${esc(active.message || (running ? '正在准备任务…' : '任务已结束'))}</span>
        <span class="small">${running ? `已处理 ${done} 首` : `已处理 ${fmt.num(result.processed ?? done)} 首`} · 用时 ${elapsed || 0}s${eta ? ` · 预计剩余 ${fmt.dur(eta)}` : ''}</span>
      </div>
      ${running ? `<div class="row" style="gap:6px"><button class="btn btn-soft btn-sm" data-pause="${esc(active.id)}">${paused ? icon('play') + '继续分类' : icon('pause') + '暂停'}</button><button class="btn btn-danger btn-sm" data-cancel="${esc(active.id)}">${icon('stop')}取消</button></div>` : ''}
    </div>
    <div class="progress-line ${running && !paused && percent <= 0 ? 'indeterminate' : ''} ${complete ? 'complete' : ''}"><i style="width:${percent}%"></i></div>
    ${active.current ? `<div class="job-current"><span class="small muted">${paused ? '已暂停' : running ? '正在处理' : '最后处理'}</span><strong title="${esc(active.current)}">${esc(active.current)}</strong></div>` : ''}
    <div class="job-foot">
      <span>成功 ${fmt.num(result.processed ?? done)} · 失败 ${fmt.num(result.errors ?? 0)} ${result.cancelled ? '· 已取消' : ''}</span>
      ${result.by_language ? Object.entries(result.by_language).map(([code, count]) => `<span class="chip">${esc(code)} · ${fmt.num(count)}</span>`).join('') : ''}
    </div>
    ${active.error ? `<div class="inset" style="border-color:rgba(251,113,133,.35);margin-top:2px"><p class="small" style="color:var(--rose);margin:0">${esc(active.error)}</p></div>` : ''}
    <details class="job-logs">
      <summary class="small muted" style="cursor:pointer">实时日志（${(active.logs || []).length} 条）</summary>
      <div style="margin-top:8px">${logHtml(active)}</div>
    </details>
  </div>`;
}

function historyHtml() {
  const jobs = (state.jobs || []).filter((job) => job.kind === 'classify').slice(0, 6);
  if (!jobs.length) return '';
  return `<div class="card card-pad" id="classify-history">
    <div class="row" style="justify-content:space-between;margin-bottom:10px">
      <div class="card-title">${icon('list')}分类历史</div>
      <button class="btn btn-sm btn-ghost" id="clear-history">${icon('trash')}清空历史</button>
    </div>
    <div class="queue">${jobs.map((job) => `
      <div class="queue-item" data-monitor="${esc(job.id)}">
        <span class="idx">${icon('bolt')}</span>
        <div class="txt"><strong>${esc(job.title)}</strong><span>${fmt.ago(job.created_at)} · ${esc(job.message || '')}</span></div>
        ${statusChip(job.status)}
      </div>`).join('')}</div>
  </div>`;
}

function rulesHtml() {
  const steps = [
    ['01', '文件名速判', '白名单、语言标记、假名/谚文/汉字比例先给出可信结果，明显纯音乐直接归档。'],
    ['02', '音频解码', 'FFmpeg 统一解码为 16 kHz 单声道，支持 MP3/FLAC/WAV/APE/M4A 等格式。'],
    ['03', '能量选窗', '按语音活动挑出能量最高的多个 30 秒片段，跳过前奏、间奏与静音。'],
    ['04', '语种检测', '对每个窗口取全语言概率分布，必要时转写片段并过滤幻听文本。'],
    ['05', '纯音乐评分', '综合语音占比、置信度、窗口一致性与无语音概率，判断是否无人声。'],
    ['06', '聚合决策', '加权投票 + 黑名单惩罚 + 主/次语种占比复核，输出语种与置信度。'],
  ];
  return `<div class="card card-pad">
    <div class="row" style="justify-content:space-between;margin-bottom:14px">
      <div><div class="card-title">${icon('spark')}分类流水线</div><div class="card-sub">比旧版更快、更稳，也更愿意说“我不确定”</div></div>
      <a class="ghost-btn" href="#/settings" data-act="nav" data-route="settings">${icon('settings')}调整阈值</a>
    </div>
    <div class="three-col">
      ${steps.map(([num, title, text]) => `<div class="inset" style="min-height:104px">
        <span class="mono" style="color:var(--cyan);font-size:11px">${num}</span>
        <strong style="display:block;font-size:12.5px;margin:5px 0 4px">${esc(title)}</strong>
        <p class="small muted" style="margin:0;line-height:1.55">${esc(text)}</p>
      </div>`).join('')}
    </div>
  </div>`;
}

function previewHtml() {
  return `<div class="card card-pad">
    <div class="card-title">${icon('tag')}文件名规则预览</div>
    <div class="card-sub" style="margin-bottom:12px">不加载模型，立刻看看规则会怎么判断。适合先验证命名习惯。</div>
    <div class="form-grid">
      <div class="field"><label>标题</label><input class="input" id="pv-title" placeholder="例如：夜空中最亮的星" /></div>
      <div class="field"><label>歌手</label><input class="input" id="pv-artist" placeholder="例如：逃跑计划" /></div>
      <div class="field full"><label>文件名</label><input class="input" id="pv-file" placeholder="例如：逃跑计划 - 夜空中最亮的星.flac" /></div>
    </div>
    <div class="row" style="margin-top:12px"><button class="btn btn-soft" id="pv-run">${icon('wand')}运行预览</button><span class="small muted">结果仅代表文件名规则，不等于音频分析结论。</span></div>
    <div id="pv-result" style="margin-top:14px"></div>
  </div>`;
}

function renderResult(result) {
  return `<div class="inset">
    <div class="row" style="flex-wrap:wrap">
      ${langBadge(result.language)}
      <span class="chip">${fmt.pct(result.confidence, 1)}</span>
      <span class="chip chip-ghost">来源：${esc(result.source)}</span>
      ${result.need_audio ? '<span class="chip chip-warn">需要音频确认</span>' : '<span class="chip chip-ok">规则可直接采信</span>'}
    </div>
    ${result.matched ? `<p class="small muted" style="margin:10px 0 0">命中：${esc(result.matched)}</p>` : ''}
    <div class="reason-list" style="margin-top:10px">${(result.reasons || []).map((reason) => `<div class="reason">${esc(reason)}</div>`).join('')}</div>
  </div>`;
}

function actionCard() {
  return `<div class="card card-pad" id="classify-action">
    <div class="row" style="justify-content:space-between;margin-bottom:8px">
      <div class="card-title">${icon('play')}分类参数与开始</div>
      <span class="chip chip-ghost">${state.selected.size ? `已选 ${state.selected.size} 首` : '按范围执行'}</span>
    </div>
    <div class="action-grid">
      <div class="field"><label>判定预设</label>${presetSeg()}<span class="hint">${esc(PRESET_HINTS[view.preset] || '')}</span></div>
      <div class="field"><label>处理范围</label>
        <select class="select" id="scope-select">${SCOPE_OPTIONS.map(([value, label]) => `<option value="${value}" ${view.scope === value ? 'selected' : ''}>${label}</option>`).join('')}</select>
        <span class="hint">${state.selected.size ? `音乐库当前选中 ${state.selected.size} 首` : '可在音乐库勾选后选择“选中的曲目”'}</span>
      </div>
      <div class="field"><label>数量上限</label><input class="input" id="limit-input" type="number" min="1" placeholder="不限制" value="${esc(view.limit)}" /><span class="hint">留空 = 全部</span></div>
      <div class="action-submit"><span class="field-label">&nbsp;</span><button class="btn btn-primary" id="start-classify">${icon('play')}开始分类</button></div>
      <div class="action-toggles">
        <label class="switch"><input type="checkbox" id="skip-switch" ${view.skip ? 'checked' : ''} /><i></i>跳过已分析曲目</label>
        <label class="switch"><input type="checkbox" id="recheck-switch" ${view.recheck ? 'checked' : ''} /><i></i>纯音乐复核（可能受旧结论影响）</label>
        <span class="small muted">进度会显示在下方</span>
      </div>
      <div class="estimate-line" id="classify-estimate">${estimateText()}</div>
    </div>
  </div>`;
}

function scopeCount() {
  const stats = state.stats || {};
  const total = Number(stats.total || 0);
  const analyzed = Number(stats.analyzed || 0);
  let count = total - analyzed;
  if (view.scope === 'selected') count = state.selected.size;
  else if (view.scope === 'all') count = total;
  else if (view.scope === 'instrumental') count = Number(stats.instrumental || 0);
  else if (view.scope === 'lowconf') count = Number(stats.lowconf || 0);
  const limit = Number(view.limit || 0);
  return limit > 0 ? Math.min(count, limit) : count;
}

const SECONDS_PER_TRACK = { name: 0.05, fast: 2.2, standard: 15, strict: 20, deep: 35 };
const MODEL_TIME_FACTOR = { tiny: 0.45, base: 0.65, small: 1, medium: 2.4, 'large-v3': 4.2 };

function estimateText() {
  const count = scopeCount();
  if (!count) return '当前范围没有待处理曲目；可换范围或先扫描音乐库。';
  const modelName = state.settings?.model?.name || 'small';
  const factor = MODEL_TIME_FACTOR[modelName] || 1;
  const seconds = count * (SECONDS_PER_TRACK[view.mode] || 20) * factor;
  if (seconds < 90) return `约 ${Math.max(1, Math.round(seconds))} 秒（当前范围 ${count} 首）`;
  const minutes = Math.round(seconds / 60);
  if (minutes < 90) return `预计约 ${minutes} 分钟（${count} 首）`;
  return `预计约 ${(minutes / 60).toFixed(1)} 小时（${count} 首；按 RTX 1660 Ti + ${modelName} 估算）`;
}

function updateEstimate() {
  const el = $('#classify-estimate');
  if (el) el.textContent = estimateText();
}

export function render(params = {}) {
  if (params.scope && SCOPE_OPTIONS.some(([value]) => value === params.scope)) view.scope = params.scope;
  else if (!params.focus) view.scope = 'unanalyzed';
  return `
    <div class="page-head">
      <div><h1>智能分类</h1><p>五种模式，从纯文件名速判到深度多窗口复核。GPU 可用时会自动启用半精度推理。</p></div>
      <div class="page-actions"><a class="btn btn-soft" href="#/review" data-act="nav" data-route="review">${icon('check')}去人工审核</a></div>
    </div>

    <div class="classify-stack">
      <div class="card card-pad">
        <div class="row" style="justify-content:space-between;margin-bottom:10px">
          <div class="card-title">${icon('wand')}选择分类模式</div>
          <span class="small muted">决定模型、采样窗口与是否转录校验</span>
        </div>
        ${modeCards()}
      </div>
      ${runSettings()}
      ${actionCard()}
      <div id="job-monitor"></div>
    </div>

    <div style="margin-top:16px">${historyHtml()}</div>
    <details class="inset" style="margin-top:16px">
      <summary class="small muted" style="cursor:pointer">分类规则与预览工具</summary>
      <div style="margin-top:12px">${rulesHtml()}${previewHtml()}</div>
    </details>
    <p class="footer-note">判定规则与阈值均可在设置页调整，保存后会自动生成新的分类签名。</p>`;
}

function paintMonitor() {
  const host = $('#job-monitor');
  if (host) host.innerHTML = monitorHtml();
  lockRunConfig();
}

function isClassifyRunning() {
  return (state.jobs || []).some((job) => job.kind === 'classify' && (job.status === 'running' || job.status === 'queued'));
}

function lockRunConfig() {
  const running = isClassifyRunning();
  const available = Boolean(state.engine?.available);
  $$('#run-config select').forEach((el) => {
    el.disabled = running || (!available && el.id !== 'run-model');
  });
  const note = $('#run-config .card-sub');
  if (note && running) note.textContent = '任务运行中，执行设置会锁定；等当前任务结束后再修改。';
}

async function saveRunModel(patch) {
  if (isClassifyRunning()) return;
  try {
    const result = await api('/api/settings', { method: 'POST', body: { model: patch } });
    state.settings = result.settings || state.settings;
    toast('执行设置已更新，对下一次分类生效', { kind: 'ok' });
    emit('refresh-request');
  } catch (error) {
    toast(error.message, { kind: 'err', title: '保存执行设置失败' });
  }
}

function historyDetail(job) {
  const result = job.result || {};
  return `<div class="row" style="justify-content:space-between">${statusChip(job.status)}<span class="small muted">${esc(job.id)}</span></div>
    <div class="stat-line"><span>模式</span><strong>${esc(job.message || '—')}</strong></div>
    <div class="stat-line"><span>进度</span><strong>${job.done || 0} / ${job.total || '?'}</strong></div>
    <div class="stat-line"><span>耗时</span><strong>${job.elapsed || 0}s</strong></div>
    ${result.processed != null ? `<div class="stat-line"><span>结果</span><strong>成功 ${result.processed} · 失败 ${result.errors || 0}</strong></div>` : ''}
    ${job.error ? `<div class="inset" style="border-color:rgba(251,113,133,.35)"><p class="small" style="color:var(--rose);margin:0">${esc(job.error)}</p></div>` : ''}
    <div style="margin-top:10px">${logHtml(job)}</div>`;
}

async function showHistory(job) {
  await modal({ title: `分类任务 ${fmt.ago(job.created_at)}`, body: historyDetail(job), confirmText: '关闭', hideCancel: true });
}

export async function mount(_host, params = {}) {
  const host = $('#view');

  host.addEventListener('click', async (event) => {
    const pauseBtn = event.target.closest('[data-model-pause]');
    if (pauseBtn) {
      const job = (state.jobs || []).find((item) => item.id === pauseBtn.dataset.modelPause);
      if (!job) return;
      try {
        const action = job.paused ? 'resume' : 'pause';
        await api(`/api/jobs/${encodeURIComponent(job.id)}/${action}`, { method: 'POST', body: {} });
        job.paused = action === 'pause';
        paintModelProgress();
        toast(job.paused ? '下载已暂停，临时文件会保留' : '继续下载', { kind: 'ok' });
      } catch (error) { toast(error.message, { kind: 'err' }); }
      return;
    }
    const cancelDownload = event.target.closest('[data-model-cancel]');
    if (cancelDownload) {
      const job = (state.jobs || []).find((item) => item.id === cancelDownload.dataset.modelCancel);
      if (!job) return;
      const ok = await modal({
        title: '取消模型下载？',
        body: `将停止下载并删除已下载的临时文件${job.current ? `（${esc(job.current)}）` : ''}。下次需要重新下载，已完成的模型不会被影响。`,
        confirmText: '取消并删除临时文件',
        cancelText: '继续下载',
        danger: true,
      });
      if (!ok) return;
      try {
        await api(`/api/jobs/${encodeURIComponent(job.id)}/cancel`, { method: 'POST', body: {} });
        toast('正在取消并清理临时文件…', { kind: 'ok' });
        for (let i = 0; i < 20; i += 1) {
          await new Promise((resolve) => setTimeout(resolve, 300));
          const listing = await api('/api/jobs');
          const current = (listing.items || []).find((item) => item.id === job.id);
          if (!current || !['queued', 'running'].includes(current.status)) {
            toast('已取消下载，临时文件已清理', { kind: 'ok' });
            emit('refresh-request');
            break;
          }
        }
      } catch (error) { toast(error.message, { kind: 'err' }); }
      paintModelProgress();
      return;
    }
    const mode = event.target.closest('[data-mode]');
    if (mode) {
      view.mode = mode.dataset.mode;
      $$('[data-mode]').forEach((el) => el.classList.toggle('on', el === mode));
      updateEstimate();
      return;
    }
    const preset = event.target.closest('[data-preset]');
    if (preset) {
      view.preset = preset.dataset.preset;
      $$('[data-preset]').forEach((el) => el.classList.toggle('on', el === preset));
      const hint = document.querySelector('#preset-seg')?.parentElement?.querySelector('.hint');
      if (hint) hint.textContent = PRESET_HINTS[view.preset] || '';
      return;
    }
    const monitor = event.target.closest('[data-monitor]');
    if (monitor) {
      const job = (state.jobs || []).find((item) => item.id === monitor.dataset.monitor);
      if (job) await showHistory(job);
      return;
    }
    const clearHistory = event.target.closest('#clear-history');
    if (clearHistory) {
      const ok = await modal({
        title: '清空分类历史',
        body: '只删除已经结束的历史记录，正在运行的任务和它的进度不受影响。确定清空？',
        confirmText: '清空历史',
        danger: true,
      });
      if (!ok) return;
      try {
        const result = await api('/api/jobs/clear', { method: 'POST', body: {} });
        state.jobs = (state.jobs || []).filter((job) => ['queued', 'running'].includes(job.status));
        toast(`已清空 ${result.removed || 0} 条历史记录`, { kind: 'ok' });
        window.dispatchEvent(new HashChangeEvent('hashchange'));
      } catch (error) { toast(error.message, { kind: 'err' }); }
      return;
    }
    const pauseJob = event.target.closest('[data-pause]');
    if (pauseJob) {
      const jobId = pauseJob.dataset.pause;
      const job = (state.jobs || []).find((item) => item.id === jobId);
      if (!job) return;
      try {
        const action = job.paused ? 'resume' : 'pause';
        await api(`/api/jobs/${encodeURIComponent(jobId)}/${action}`, { method: 'POST', body: {} });
        job.paused = action === 'pause';
        if (job.paused) {
          job.message = '已暂停：当前曲目处理完后停下';
          toast('已暂停；当前正在处理的曲目会先完成，再停下来。', { kind: 'ok', title: '分类已暂停' });
        } else {
          job.message = '正在继续任务…';
          toast('继续分类', { kind: 'ok' });
        }
        paintMonitor();
      } catch (error) { toast(error.message, { kind: 'err' }); }
      return;
    }
    const cancel = event.target.closest('[data-cancel]');
    if (cancel) {
      const jobId = cancel.dataset.cancel;
      const ok = await modal({
        title: '取消分类任务',
        body: '会停止后续曲目分析，并等待当前正在处理的窗口结束。已经写入的结果会保留。确定取消？',
        confirmText: '取消任务',
        cancelText: '继续运行',
        danger: true,
      });
      if (!ok) return;
      try {
        await api(`/api/jobs/${encodeURIComponent(jobId)}/cancel`, { method: 'POST', body: {} });
        toast('已请求取消，正在等待当前窗口结束…', { kind: 'ok', title: '正在取消' });
        for (let i = 0; i < 30; i += 1) {
          await new Promise((resolve) => setTimeout(resolve, 500));
          const jobs = await api('/api/jobs');
          const job = (jobs.items || []).find((item) => item.id === jobId);
          if (!job) break;
          if (['cancelled', 'done', 'error'].includes(job.status)) {
            toast(`任务已${job.status === 'cancelled' ? '取消' : '结束'}`, { kind: job.status === 'error' ? 'err' : 'ok', title: '分类任务' });
            break;
          }
        }
        paintMonitor();
        emit('refresh-request');
      } catch (error) { toast(error.message, { kind: 'err' }); }
      return;
    }
  });

  $('#scope-select')?.addEventListener('change', (event) => { view.scope = event.target.value; updateEstimate(); });
  $('#limit-input')?.addEventListener('input', (event) => { view.limit = event.target.value; updateEstimate(); });
  $('#skip-switch')?.addEventListener('change', (event) => { view.skip = event.target.checked; });
  $('#recheck-switch')?.addEventListener('change', (event) => { view.recheck = event.target.checked; });
  $('#run-backend')?.addEventListener('change', (event) => saveRunModel({ backend: event.target.value }));
  $('#run-model')?.addEventListener('change', async (event) => {
    await saveRunModel({ name: event.target.value });
    const meta = (await ensureModelCatalog()).find((item) => item.name === event.target.value);
    if (meta && !meta.downloaded) {
      toast(`模型 ${event.target.value} 尚未缓存，点击“开始分类”会提示下载`, { kind: 'ok', title: '需要先下载模型' });
    }
  });
  $('#run-device')?.addEventListener('change', (event) => saveRunModel({ device: event.target.value }));
  $('#run-model-download')?.addEventListener('click', async () => {
    const name = state.settings?.model?.name || state.engine?.model || 'small';
    const meta = (await ensureModelCatalog()).find((item) => item.name === name);
    await promptModelDownload(name, meta);
  });

  $('#start-classify')?.addEventListener('click', async () => {
    const ids = [...state.selected];
    if (view.scope === 'selected' && !ids.length) {
      toast('请先在音乐库勾选要分类的曲目', { kind: 'err' });
      return;
    }
    const button = $('#start-classify');
    const engine = state.engine || {};
    const total = state.stats?.total || 0;
    if (!total) {
      toast('音乐库还是空的。先到「音乐库」添加目录并扫描，再回来分类。', { kind: 'err', title: '没有可分析的曲目' });
      return;
    }
    if (view.scope === 'selected' && !state.selected.size) {
      toast('还没有勾选曲目。到「音乐库」勾选，或把处理范围改为「全部/未分析」。', { kind: 'err', title: '没有选中曲目' });
      return;
    }
    if (view.scope === 'unanalyzed' && total <= (state.stats?.analyzed || 0)) {
      toast('没有未分析的曲目了。可以把处理范围改成「全部曲目」，或取消「跳过已分析曲目」。', { kind: 'err', title: '范围内 0 首' });
      return;
    }
    if (view.mode !== 'name' && !engine.available) {
      toast('识别引擎未安装，无法做音频分析。请改用「文件名速判」，或先安装 requirements-ml.txt。', { kind: 'err', title: '缺少识别引擎' });
      return;
    }
    const runningModel = activeModelJob();
    if (runningModel && view.mode !== 'name') {
      await modal({
        title: '模型正在下载',
        body: `当前模型仍在下载（${Math.round(runningModel.percent || 0)}%）。下载完成前无法开始音频分析；可以先让它在后台继续，或取消下载后再开始。`,
        confirmText: '知道了',
        hideCancel: true,
      });
      return;
    }
    if (view.mode !== 'name') {
      const ready = await ensureModelReady();
      if (!ready) return;
    }
    if (button) { button.disabled = true; button.innerHTML = `${icon('refresh', 'ic spin')}正在提交…`; }
    try {
      const job = await api('/api/classify', {
        method: 'POST',
        body: {
          mode: view.mode,
          preset: view.preset,
          scope: view.scope,
          ids: view.scope === 'selected' ? ids : [],
          limit: view.limit ? Number(view.limit) : null,
          skip_analyzed: view.skip,
          recheck_instrumental: view.recheck,
        },
      });
      toast('任务已加入队列，进度会实时刷新', { kind: 'ok', title: '开始分类' });
      paintMonitor();
      emit('refresh-request');
    } catch (error) {
      toast(error.message, { kind: 'err', title: '无法开始分类' });
    } finally {
      if (button) { button.disabled = false; button.innerHTML = `${icon('play')}开始分类`; }
    }
  });

  $('#pv-run')?.addEventListener('click', async () => {
    const host = $('#pv-result');
    if (host) host.innerHTML = '<div class="small muted">正在运行规则…</div>';
    try {
      const result = await api('/api/classify/preview', {
        method: 'POST',
        body: {
          title: $('#pv-title')?.value || '',
          artist: $('#pv-artist')?.value || '',
          filename: $('#pv-file')?.value || '',
        },
      });
      if (host) host.innerHTML = renderResult(result);
    } catch (error) {
      if (host) host.innerHTML = `<p class="small" style="color:var(--rose)">${esc(error.message)}</p>`;
    }
  });

  if (params.focus) {
    setTimeout(() => {
      // 不要 scrollIntoView：那会把顶部的模式选择滚出视口。
      // 路由切换本身已回到页面顶部，这里只做高亮。
      document.querySelector('.main')?.scrollTo({ top: 0 });
      const target = $('#classify-action');
      if (!target) return;
      target.classList.add('focus-pulse');
      setTimeout(() => target.classList.remove('focus-pulse'), 1600);
      toast(`已带入 ${state.selected.size} 首选中曲目，确认参数后开始分类`, { kind: 'ok' });
    }, 80);
  }

  paintMonitor();
  const offJobs = on('jobs', () => { paintMonitor(); paintModelProgress(); });
  const offFinished = on('job-finished', () => { paintMonitor(); paintModelProgress(); emit('refresh-request'); });
  return () => { offJobs(); offFinished(); };
}









