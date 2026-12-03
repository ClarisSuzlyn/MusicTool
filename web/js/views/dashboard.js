import { state, on } from '../store.js';
import {
  $, api, esc, fmt, icon, langBadge, langLabel, langColor, meter,
  coverHtml, emptyState, statusChip, sourceLabel,
} from '../util.js';

function greeting() {
  const hour = new Date().getHours();
  if (hour < 6) return '夜深了';
  if (hour < 11) return '早上好';
  if (hour < 14) return '中午好';
  if (hour < 19) return '下午好';
  return '晚上好';
}

function languageBars(stats) {
  const entries = Object.entries(stats?.by_language || {}).sort((a, b) => b[1] - a[1]);
  if (!entries.length) return emptyState('music', '还没有语种分布', '扫描音乐库并运行一次智能分类，这里会出现分布图。');
  const max = Math.max(...entries.map(([, count]) => count), 1);
  return `<div class="lang-bars">${entries.map(([code, count]) => `
    <a class="lang-bar" href="#/library?language=${encodeURIComponent(code)}" title="查看${esc(langLabel(code))}歌曲">
      <span><i class="dot" style="background:${langColor(code)}"></i>${esc(langLabel(code))}</span>
      <span class="track"><i class="fill" style="width:${((count / max) * 100).toFixed(1)}%;background:linear-gradient(90deg,${langColor(code)},${langColor(code)}99)"></i></span>
      <strong>${fmt.num(count)}</strong>
    </a>`).join('')}</div>`;
}

function confidenceBars(stats) {
  const buckets = stats?.confidence_buckets || {};
  const total = Object.values(buckets).reduce((sum, value) => sum + value, 0) || 1;
  const labels = { '0-0.5': '低于 50%', '0.5-0.7': '50–70%', '0.7-0.85': '70–85%', '0.85-1.0': '85% 以上' };
  return `<div class="lang-bars">${Object.entries(labels).map(([key, label]) => {
    const count = buckets[key] || 0;
    const ratio = count / total;
    const color = key === '0-0.5' ? '#fb7185' : key === '0.5-0.7' ? '#fbbf24' : key === '0.7-0.85' ? '#5eead4' : '#6ee7ff';
    return `<div class="lang-bar" style="grid-template-columns:96px minmax(0,1fr) 46px">
      <span class="dim">${label}</span>
      <span class="track"><i class="fill" style="width:${(ratio * 100).toFixed(1)}%;background:linear-gradient(90deg,${color},${color}88)"></i></span>
      <strong>${fmt.num(count)}</strong>
    </div>`;
  }).join('')}</div>`;
}

function enginePanel() {
  const engine = state.engine || {};
  const gpu = engine.gpu || {};
  const ffmpeg = engine.ffmpeg || {};
  return `
    <div class="card card-pad">
      <div class="row" style="justify-content:space-between">
        <div class="card-title">${icon('cpu')}分析引擎</div>
        ${engine.available ? '<span class="chip chip-ok">已就绪</span>' : '<span class="chip chip-warn">未启用</span>'}
      </div>
      <div class="list" style="margin-top:10px">
        <div class="stat-line"><span>识别后端</span><strong>${esc(engine.backend_label || engine.backend || '—')}</strong></div>
        <div class="stat-line"><span>模型 / 设备</span><strong>${esc(engine.model || '—')} · ${esc(engine.device || '—')}</strong></div>
        <div class="stat-line"><span>GPU</span><strong>${gpu.available ? esc(gpu.name || 'GPU') : '未检测到'}</strong></div>
        <div class="stat-line"><span>FFmpeg</span><strong>${ffmpeg.available ? esc(ffmpeg.version || '可用') : '未找到'}</strong></div>
        <div class="stat-line"><span>分类签名</span><strong class="mono">${esc(state.boot?.app?.signature || '—')}</strong></div>
      </div>
      ${engine.available ? '' : `
        <div class="inset" style="margin-top:14px">
          <div class="small dim" style="margin-bottom:8px">当前只能使用文件名规则。安装语音识别依赖后可启用音频分析：</div>
          <div class="row">
            <code class="mono" style="flex:1;overflow:hidden;text-overflow:ellipsis">pip install -r requirements-ml.txt</code>
            <button class="btn btn-soft btn-sm" data-act="copy" data-copy="pip install -r requirements-ml.txt">${icon('open')}复制</button>
          </div>
        </div>`}
    </div>`;
}

function onboarding() {
  const steps = [
    ['1', '添加音乐目录', '把存放歌曲的文件夹加入音乐库，支持递归扫描。', '去设置', '#/settings'],
    ['2', '扫描并建立索引', '读取标签、封面、时长，几万首也能很快完成。', '扫描音乐库', '#/classify'],
    ['3', '运行智能分类', '文件名规则先行，再用语音识别确认语种与纯音乐。', '开始分类', '#/classify'],
  ];
  return `<div class="card card-pad">
    <div class="row" style="justify-content:space-between;margin-bottom:6px">
      <div class="card-title">${icon('spark')}三步开始</div>
      <span class="chip chip-ghost">音乐库还是空的</span>
    </div>
    <div class="three-col" style="margin-top:14px">
      ${steps.map(([num, title, text, action, href]) => `
        <div class="inset" style="display:flex;flex-direction:column;gap:8px;min-height:150px">
          <span class="mono" style="color:var(--cyan);font-size:20px">${num.padStart(2, '0')}</span>
          <strong style="font-size:13px">${esc(title)}</strong>
          <p class="small muted" style="margin:0;flex:1">${esc(text)}</p>
          <a class="btn btn-soft btn-sm" href="${href}" data-act="nav" data-route="${href.slice(2)}" style="align-self:flex-start">${esc(action)}${icon('arrow')}</a>
        </div>`).join('')}
    </div>
  </div>`;
}

function jobsList(jobs) {
  const items = (jobs || []).slice(0, 4);
  if (!items.length) return `<div class="empty" style="padding:26px"><p>还没有运行过任务。</p></div>`;
  return `<div class="queue">${items.map((job) => `
    <div class="queue-item" data-job="${esc(job.id)}" style="cursor:default">
      <span class="idx">${job.status === 'running' ? icon('bolt') : ''}</span>
      <div class="txt"><strong>${esc(job.title || job.kind)}</strong><span>${esc(job.message || `${job.done}/${job.total || '?'}`)}</span></div>
      ${statusChip(job.status)}
      <span class="small mono">${Math.round(job.percent || 0)}%</span>
    </div>`).join('')}</div>`;
}

function trackRows(items) {
  return `<table class="table">
    <thead><tr><th>曲目</th><th>语种</th><th>置信度</th><th>时长</th><th>来源</th></tr></thead>
    <tbody>${items.map((track) => `
      <tr data-track="${esc(track.id)}">
        <td><div class="cell-title">${coverHtml(track)}<div class="txt"><strong>${esc(track.title || track.filename)}</strong><span>${esc(track.artist || '未知歌手')} · ${esc(track.ext?.toUpperCase() || '')}</span></div></div></td>
        <td>${langBadge(track.language)}</td>
        <td>${track.analysis ? meter(track.confidence) : '<span class="muted small">未分析</span>'}</td>
        <td class="mono">${fmt.dur(track.duration)}</td>
        <td class="small dim">${esc(track.analysis ? sourceLabel(track.source) : '—')}</td>
      </tr>`).join('')}</tbody>
  </table>`;
}

export function render() {
  const stats = state.stats || {};
  const total = stats.total || 0;
  const analyzed = stats.analyzed || 0;
  const coverage = total ? analyzed / total : 0;
  const app = state.boot?.app || {};

  return `
    <div class="hero">
      <div class="hero-inner">
        <div>
          <div class="row" style="margin-bottom:14px">
            <span class="chip chip-ghost">${icon('spark')}${greeting()}，${esc(state.settings?.ui?.theme === 'aurora' ? '欢迎回到极光工坊' : '欢迎回来')}</span>
            <span class="chip chip-ghost">v${esc(app.version || '3.0')}</span>
          </div>
          <h1>把一整个音乐库<br><span class="grad-text">按语种与纯音乐梳理清楚</span></h1>
          <p>文件名规则先做快速分拣，语音识别再逐窗确认；低置信度会自动进入人工审核。支持中文、日语、韩语、英语与纯音乐判定。</p>
          <div class="hero-actions">
            <button class="btn btn-primary" data-act="scan">${icon('refresh')}扫描音乐库</button>
            <a class="btn btn-soft" href="#/classify" data-act="nav" data-route="classify">${icon('wand')}开始智能分类</a>
            <a class="btn btn-ghost" href="#/reports" data-act="nav" data-route="reports">${icon('chart')}查看报告</a>
          </div>
          <div class="hero-meta">
            <div><strong>${fmt.num(total)}</strong><span>曲目总数</span></div>
            <div><strong>${fmt.pct(coverage, 1)}</strong><span>已分析覆盖率</span></div>
            <div><strong>${stats.duration >= 3600 ? fmt.hours(stats.duration) : fmt.dur(stats.duration)}</strong><span title="库内所有音频的总时长，不是分类耗时">${stats.duration >= 3600 ? '曲库总时长（小时）' : '曲库总时长'}</span></div>
            <div><strong>${fmt.num(stats.manual)}</strong><span>人工修正</span></div>
          </div>
        </div>
        <div class="vinyl" aria-hidden="true"></div>
      </div>
    </div>

    ${total === 0 ? `<div style="margin-top:18px">${onboarding()}</div>` : `
      <div class="grid grid-4" style="margin-top:18px">
        <div class="card kpi"><div class="kpi-top"><span class="kpi-label">曲目总数</span><span class="kpi-icon">${icon('library')}</span></div><div class="kpi-value">${fmt.num(total)}<small>首</small></div><div class="kpi-foot">已入库并建立索引</div></div>
        <div class="card kpi"><div class="kpi-top"><span class="kpi-label">已分析</span><span class="kpi-icon">${icon('wand')}</span></div><div class="kpi-value">${fmt.num(analyzed)}<small>首</small></div><div class="kpi-foot"><span class="chip chip-ghost">${fmt.pct(coverage, 1)} 覆盖</span></div></div>
        <div class="card kpi"><div class="kpi-top"><span class="kpi-label">平均置信度</span><span class="kpi-icon">${icon('shield')}</span></div><div class="kpi-value">${fmt.pct(stats.avg_confidence || 0, 0)}</div><div class="kpi-foot">人工修正按 100% 计</div></div>
        <div class="card kpi"><div class="kpi-top"><span class="kpi-label">纯音乐</span><span class="kpi-icon">${icon('music')}</span></div><div class="kpi-value">${fmt.num(stats.instrumental)}<small>首</small></div><div class="kpi-foot">BGM / 伴奏 / 无人声</div></div>
      </div>`}

    <div class="two-col" style="margin-top:16px">
      <div class="card card-pad">
        <div class="row" style="justify-content:space-between;margin-bottom:14px">
          <div><div class="card-title">${icon('tag')}语种分布</div><div class="card-sub">点击任意语种跳转到音乐库筛选</div></div>
          <a class="ghost-btn" href="#/review" data-act="nav" data-route="review">${icon('check')}待复核 ${fmt.num(stats.lowconf ?? Math.max(0, total - analyzed))}</a>
        </div>
        ${languageBars(stats)}
        <div class="hr" style="margin:16px 0"></div>
        <div class="card-title" style="margin-bottom:10px">${icon('chart')}置信度分布</div>
        ${confidenceBars(stats)}
      </div>
      <div class="col">
        ${enginePanel()}
        <div class="card card-pad">
          <div class="card-title" style="margin-bottom:10px">${icon('folder')}音乐目录</div>
          ${(state.settings?.library?.paths || []).length ? `
            <div class="list">${state.settings.library.paths.map((path) => `<div class="list-item"><span class="path-pill" title="${esc(path)}">${icon('folder')}${esc(path)}</span></div>`).join('')}</div>` :
            `<p class="small muted" style="margin:0">还没有添加目录。<a href="#/settings" data-act="nav" data-route="settings" style="color:var(--cyan)">去设置里添加 →</a></p>`}
        </div>
      </div>
    </div>

    <div class="grid grid-2" style="margin-top:16px">
      <div class="card card-pad">
        <div class="row" style="justify-content:space-between;margin-bottom:12px">
          <div class="card-title">${icon('bolt')}最近任务</div>
          <a class="ghost-btn" href="#/classify" data-act="nav" data-route="classify">任务中心${icon('chev')}</a>
        </div>
        <div id="dash-jobs">${jobsList(state.jobs)}</div>
      </div>
      <div class="card card-pad">
        <div class="row" style="justify-content:space-between;margin-bottom:12px">
          <div class="card-title">${icon('music')}最近入库</div>
          <a class="ghost-btn" href="#/library" data-act="nav" data-route="library">全部曲目${icon('chev')}</a>
        </div>
        <div id="dash-recent"><div class="loader" style="min-height:80px"><div class="loader-ring"></div></div></div>
      </div>
    </div>

    <p class="footer-note">MusicTool 3.0 · 本地离线运行 · 所有音频与结果都留在你的电脑上</p>`;
}

export async function mount() {
  const offJobs = on('jobs', (jobs) => {
    const host = $('#dash-jobs');
    if (host) host.innerHTML = jobsList(jobs);
  });
  const offFinished = on('job-finished', () => {
    const host = $('#dash-jobs');
    if (host) host.innerHTML = jobsList(state.jobs);
  });
  try {
    const data = await api('/api/tracks?limit=6&sort=recent');
    const host = $('#dash-recent');
    if (host) {
      host.innerHTML = data.items?.length
        ? `<div class="table-wrap" style="border:0;background:transparent">${trackRows(data.items)}</div>`
        : emptyState('music', '还没有曲目', '扫描音乐库之后，最近入库的歌曲会显示在这里。');
    }
  } catch (error) {
    const host = $('#dash-recent');
    if (host) host.innerHTML = `<p class="small muted">${esc(error.message)}</p>`;
  }
  return () => { offJobs(); offFinished(); };
}
