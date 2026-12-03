import { state, on, emit } from '../store.js';
import { $, $$, api, esc, fmt, icon, emptyState, toast, chooseFolder, modal } from '../util.js';

const view = {
  source: 'library',
  folder: '',
  recursive: true,
  format: 'mp3',
  bitrate: 320,
  outputDir: '',
  keepStructure: true,
  plan: null,
  building: false,
  quality: null,
  qualityLoading: false,
};

const RATING = {
  lossless: ['无损', 'chip-ok'],
  high: ['高', 'chip-ok'],
  medium: ['中', ''],
  low: ['低', 'chip-bad'],
};

function settingsCard() {
  const settings = state.settings || {};
  const root = view.outputDir || '';
  const formats = state.boot?.formats || {};
  return `<div class="card card-pad" style="overflow:visible">
    <div class="row" style="justify-content:space-between">
      <div><div class="card-title">${icon('swap')}转换设置</div><div class="card-sub">由 FFmpeg 本地转码，不上传任何文件</div></div>
      <span class="chip chip-ghost">${view.source === 'folder' ? (view.folder ? '自选文件夹' : '未选择文件夹') : (state.selected.size ? `已选 ${state.selected.size} 首` : '未选择 → 全部')}</span>
    </div>
    <div class="seg" style="margin-top:12px" id="cv-source">
      <button type="button" data-source="library" class="${view.source === 'library' ? 'on' : ''}">${icon('library')}音乐库</button>
      <button type="button" data-source="folder" class="${view.source === 'folder' ? 'on' : ''}">${icon('folder')}自选文件夹</button>
    </div>
    ${view.source === 'folder' ? `
      <div class="field full" style="margin-top:10px"><label>源文件夹</label><div class="row">
        <input class="input" id="cv-folder" placeholder="选择任意包含音频的本地文件夹" value="${esc(view.folder)}" />
        <button class="btn btn-soft" id="cv-folder-pick">${icon('folder')}选择</button>
      </div><label class="switch" style="margin-top:10px"><input type="checkbox" id="cv-recursive" ${view.recursive ? 'checked' : ''} /><i></i>递归子目录</label></div>` : ''}
    <div class="form-grid" style="margin-top:12px">
      <div class="field"><label>目标格式</label><select class="select" id="cv-format">
        ${Object.entries(formats).map(([key, meta]) => `<option value="${key}" ${view.format === key ? 'selected' : ''}>${esc(meta.label || key.toUpperCase())}${meta.lossless ? ' · 无损' : ''}</option>`).join('')}
      </select></div>
      <div class="field"><label>码率</label><select class="select" id="cv-bitrate">
        ${(state.boot?.bitrates || [128, 192, 256, 320]).map((rate) => `<option value="${rate}" ${Number(view.bitrate) === Number(rate) ? 'selected' : ''}>${rate} kbps</option>`).join('')}
      </select><span class="hint">无损格式会忽略码率</span></div>
      <div class="field full"><label>输出目录</label><div class="row"><input class="input" id="cv-output" placeholder="${esc(settings.output?.root || '默认输出目录/转换')}" value="${esc(root)}" /><button class="btn btn-soft" id="cv-pick">${icon('folder')}选择</button></div></div>
    </div>
    <label class="switch" style="margin-top:10px"><input type="checkbox" id="cv-structure" ${view.keepStructure ? 'checked' : ''} /><i></i>保留原目录层级</label>
    <div class="row" style="justify-content:flex-end;margin-top:6px"><button class="btn btn-primary" id="cv-plan">${icon('swap')}生成转换计划</button></div>
  </div>`;
}

function planCard() {
  const plan = view.plan;
  const job = (state.jobs || []).find((item) => item.kind === 'convert' && (item.status === 'running' || item.status === 'queued'));
  if (!plan) return `<div class="card card-pad">${emptyState('swap', '还没有转换计划', '选择目标格式与输出目录，先生成计划。计划会列出每个文件的目标路径与预计大小。')}</div>`;
  const s = plan.summary || {};
  return `<div class="card card-pad">
    <div class="row" style="justify-content:space-between">
      <div><div class="card-title">${icon('list')}计划预览</div><div class="card-sub">${esc(plan.format_label)} · ${plan.format === 'flac' || plan.format === 'wav' ? '无损输出' : `${plan.bitrate} kbps`}</div></div>
      <span class="chip">${fmt.num(s.tracks ?? (plan.items || []).length)} 个文件 · ${fmt.bytes(s.bytes)}</span>
    </div>
    <div class="queue" style="margin-top:10px;max-height:330px;overflow:auto">
      ${(plan.items || []).slice(0, 80).map((item) => `<div class="queue-item"><span class="idx">${icon('music')}</span><div class="txt"><strong>${esc(item.title || item.source?.split(/[\\/]/).pop())}</strong><span>${esc(item.destination)}</span></div></div>`).join('')}
    </div>
    ${job ? `<div class="inset" style="margin-top:10px"><div class="row"><span class="small">${esc(job.message || job.title)}</span><span class="spacer"></span><span class="small mono">${job.percent || 0}%</span></div><div class="progress-line"><i style="width:${job.percent || 0}%"></i></div></div>` : ''}
    <div class="row" style="justify-content:flex-end;margin-top:10px"><button class="btn btn-primary" id="cv-execute" ${job ? 'disabled' : ''}>${icon('play')}开始转换</button></div>
  </div>`;
}

function qualityCard() {
  return `<div class="card card-pad">
    <div class="row" style="justify-content:space-between">
      <div><div class="card-title">${icon('chart')}品质分布</div><div class="card-sub">按码率粗略评估，不重新解码</div></div>
      <button class="btn btn-soft btn-sm" id="cq-refresh">${icon('refresh')}分析</button>
    </div>
    <div id="cq-body" style="margin-top:12px">${qualityHtml()}</div>
  </div>`;
}

function qualityHtml() {
  if (view.qualityLoading) return '<div class="loader" style="min-height:120px"><span class="loader-ring"></span></div>';
  const items = view.quality;
  if (!items) return emptyState('chart', '还没有品质数据', '点击“分析”，查看当前选择（未选择则全部曲目）的格式、码率与无损占比。');
  const total = items.length || 1;
  const buckets = { lossless: 0, high: 0, medium: 0, low: 0 };
  (items || []).forEach((item) => { buckets[item.rating] = (buckets[item.rating] || 0) + 1; });
  return `<div class="grid grid-2">
      ${Object.entries(buckets).map(([key, count]) => `<div class="inset"><div class="row"><span class="small muted">${RATING[key]?.[0] || key}</span><span class="spacer"></span><strong>${Math.round((count / total) * 100)}%</strong></div><div class="bar-mini" style="margin-top:8px"><i style="width:${(count / total) * 100}%;background:${key === 'low' ? 'var(--rose)' : key === 'medium' ? 'var(--amber)' : 'var(--mint)'}"></i></div><div class="small muted" style="margin-top:4px">${fmt.num(count)} 首</div></div>`).join('')}
    </div>
    <div class="table-wrap" style="margin-top:12px;max-height:300px;overflow:auto"><table class="table"><thead><tr><th>曲目</th><th>格式</th><th>码率</th><th>品质</th></tr></thead><tbody>
      ${(items || []).slice(0, 120).map((item) => `<tr><td><div class="cell-title"><div class="txt"><strong>${esc(item.title || item.filename || '')}</strong><span>${esc(item.artist || '')}</span></div></div></td><td>${esc((item.ext || '').toUpperCase())}</td><td class="mono">${item.bitrate ? `${Math.round(item.bitrate / 1000)}k` : '—'}</td><td><span class="chip ${RATING[item.rating]?.[1] || ''}">${RATING[item.rating]?.[0] || item.rating}</span></td></tr>`).join('')}
    </tbody></table></div>`;
}

export function render(params = {}) {
  if (params.source === 'folder' || params.source === 'library') view.source = params.source;
  if (params.folder) view.folder = params.folder;
  return `<div class="page-head">
    <div><h1>格式转换与品质</h1><p>批量转码、保留目录结构，并快速了解曲库的码率与无损占比。</p></div>
    <div class="page-actions"><a class="btn btn-soft" href="#/library" data-act="nav" data-route="library">${icon('library')}去音乐库勾选</a></div>
  </div>
  <div class="two-col"><div id="cv-settings-host">${settingsCard()}</div><div id="cv-plan-host">${planCard()}</div></div>
  <div style="margin-top:16px">${qualityCard()}</div>
  <p class="footer-note">转换任务在后台线程执行；开始转换前请确认目标目录空间充足。原文件不会被覆盖。</p>`;
}

function paintPlan() {
  const host = $('#cv-plan-host');
  if (host) host.innerHTML = planCard();
}

function paintSettings() {
  const host = $('#cv-settings-host');
  if (host) host.innerHTML = settingsCard();
}

function planPayload() {
  return view.source === 'folder'
    ? { folder: view.folder, recursive: view.recursive }
    : { ids: [...state.selected] };
}

export async function mount() {
  const host = $('#view');

  host.addEventListener('click', async (event) => {
    const sourceTab = event.target.closest('[data-source]');
    if (sourceTab) {
      view.source = sourceTab.dataset.source;
      view.plan = null;
      paintSettings();
      bindFields();
      paintPlan();
      return;
    }
    const folderPick = event.target.closest('#cv-folder-pick');
    if (folderPick) {
      const folder = await chooseFolder();
      if (folder) { view.folder = folder; view.plan = null; paintSettings(); bindFields(); paintPlan(); }
      return;
    }
    const pick = event.target.closest('#cv-pick');
    if (pick) {
      const folder = await chooseFolder();
      if (folder) { view.outputDir = folder; const input = $('#cv-output'); if (input) input.value = folder; }
      return;
    }
    const planButton = event.target.closest('#cv-plan');
    if (planButton) {
      if (view.source === 'folder' && !view.folder) { toast('请先选择源文件夹', { kind: 'err' }); return; }
      planButton.disabled = true;
      planButton.innerHTML = `${icon('refresh', 'ic spin')}生成中…`;
      try {
        view.plan = await api('/api/convert/plan', {
          method: 'POST',
          body: {
            ...planPayload(),
            format: view.format,
            bitrate: Number(view.bitrate),
            output_dir: view.outputDir,
            keep_structure: view.keepStructure,
          },
        });
        paintPlan();
      } catch (error) { toast(error.message, { kind: 'err' }); planButton.disabled = false; planButton.innerHTML = `${icon('swap')}生成转换计划`; }
      return;
    }
    const execute = event.target.closest('#cv-execute');
    if (execute) {
      if (!view.plan) return;
      const ok = await modal({ title: '开始转换', body: `将转换 ${view.plan.summary?.count || view.plan.items?.length || 0} 个文件到 <code>${esc(view.plan.root)}</code>。确定继续？`, confirmText: '开始转换' });
      if (!ok) return;
      try {
        await api('/api/convert/execute', {
          method: 'POST',
          body: {
            ...planPayload(),
            ids: (view.plan.items || []).map((item) => item.id).filter(Boolean),
            format: view.plan.format,
            bitrate: view.plan.bitrate,
            output_dir: view.plan.root,
            keep_structure: true,
          },
        });
        toast('转换任务已开始', { kind: 'ok' });
        paintPlan();
      } catch (error) { toast(error.message, { kind: 'err' }); }
      return;
    }
    const quality = event.target.closest('#cq-refresh');
    if (quality) {
      view.qualityLoading = true;
      const body = $('#cq-body');
      if (body) body.innerHTML = qualityHtml();
      try {
        const result = await api('/api/quality', { method: 'POST', body: { ids: [...state.selected] } });
        view.quality = result.items || [];
      } catch (error) { toast(error.message, { kind: 'err' }); }
      finally {
        view.qualityLoading = false;
        if (body) body.innerHTML = qualityHtml();
      }
    }
  });

  function bindFields() {
    $('#cv-format')?.addEventListener('change', (event) => { view.format = event.target.value; });
    $('#cv-bitrate')?.addEventListener('change', (event) => { view.bitrate = event.target.value; });
    $('#cv-output')?.addEventListener('input', (event) => { view.outputDir = event.target.value; });
    $('#cv-structure')?.addEventListener('change', (event) => { view.keepStructure = event.target.checked; });
    $('#cv-folder')?.addEventListener('input', (event) => { view.folder = event.target.value; });
    $('#cv-recursive')?.addEventListener('change', (event) => { view.recursive = event.target.checked; });
  }
  bindFields();

  // Re-render plan area when a convert job starts/finishes.
  const offFinish = on('job-finished', (event) => {
    if (event.detail?.kind === 'convert') {
      toast(`转换完成：成功 ${event.detail.result?.converted || 0} 首`, { kind: 'ok' });
      paintPlan();
      emit('refresh-request');
    }
  });
  return () => offFinish();
}
