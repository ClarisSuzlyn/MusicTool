import { state, on, emit } from '../store.js';
import { $, $$, api, esc, fmt, icon, langBadge, langLabel, meter, coverHtml, emptyState, toast, openDrawer, closeDrawer, sourceLabel } from '../util.js';

const LANGS = [
  ['zh', '中文'],
  ['ja', '日语'],
  ['ko', '韩语'],
  ['en', '英语'],
  ['other', '其他'],
  ['instrumental', '纯音乐'],
];

const FILTERS = [
  ['lowconf', '低置信度'],
  ['unanalyzed', '未分析'],
  ['instrumental', '纯音乐'],
  ['corrected', '已修正'],
];

const view = {
  filter: 'lowconf',
  offset: 0,
  items: [],
  total: 0,
  counts: {},
};

const PAGE_SIZE = 80;

function head() {
  const stats = state.stats || {};
  return `<div class="page-head">
    <div><h1>人工审核</h1><p>聚焦置信度最低、最容易误判的曲目。点一下就是最终结论，会覆盖自动判定。</p></div>
    <div class="page-actions">
      <a class="btn btn-ghost" href="#/manual" data-act="nav" data-route="manual">${icon('tag')}人工分类库</a>
      <a class="btn btn-soft" href="#/classify" data-act="nav" data-route="classify">${icon('wand')}返回分类</a>
    </div>
  </div>
  <div class="grid grid-4">
    <div class="card kpi"><div class="kpi-top"><span class="kpi-icon">${icon('check')}</span><span class="kpi-foot">本页待审核</span></div><div class="kpi-value">${fmt.num(view.total)}</div><div class="kpi-foot">${FILTERS.find(([key]) => key === view.filter)?.[1] || ''}</div></div>
    <div class="card kpi"><div class="kpi-top"><span class="kpi-icon">${icon('shield')}</span><span class="kpi-foot">人工修正</span></div><div class="kpi-value">${fmt.num(stats.manual)}</div><div class="kpi-foot">永久覆盖自动结果</div></div>
    <div class="card kpi"><div class="kpi-top"><span class="kpi-icon">${icon('spark')}</span><span class="kpi-foot">已分析</span></div><div class="kpi-value">${fmt.num(stats.analyzed)}</div><div class="kpi-foot">共 ${fmt.num(stats.total)} 首</div></div>
    <div class="card kpi"><div class="kpi-top"><span class="kpi-icon">${icon('bolt')}</span><span class="kpi-foot">纯音乐</span></div><div class="kpi-value">${fmt.num(stats.instrumental)}</div><div class="kpi-foot">自动判定为无人声</div></div>
  </div>
  ${toolbar()}`;
}

function toolbar() {
  return `<div class="toolbar" style="margin-top:16px">
    <div class="filter-chips">${FILTERS.map(([key, label]) => `<button class="${view.filter === key ? 'on' : ''}" data-filter="${key}">${label}${view.counts[key] != null ? ` · ${fmt.num(view.counts[key])}` : ''}</button>`).join('')}</div>
    <div class="spacer"></div>
    <span class="small muted">按置信度从低到高排列</span>
    <button class="btn btn-soft btn-sm" data-act="refresh">${icon('refresh')}刷新</button>
  </div>`;
}

function row(track) {
  const analysis = track.analysis || {};
  const language = track.language || analysis.language || 'unknown';
  const confidence = Number(track.confidence ?? analysis.confidence ?? 0);
  const corrected = Boolean(track.corrected);
  return `<tr data-id="${esc(track.id)}">
    <td><div class="cell-title">${coverHtml(track)}<div class="txt"><strong title="${esc(track.title)}">${esc(track.title)}</strong><span>${esc(track.artist || '未知歌手')} · ${esc((track.ext || '').toUpperCase())}</span></div></div></td>
    <td>${langBadge(language)}</td>
    <td style="width:150px">${meter(confidence)}</td>
    <td>${corrected ? `<span class="chip chip-ok">${icon('shield')}人工</span>` : `<span class="chip chip-ghost">${esc(sourceLabel(track.source || analysis.source))}</span>`}</td>
    <td><div class="row" style="gap:5px;flex-wrap:wrap">${LANGS.map(([code, label]) => `<button class="chip ${language === code ? 'chip-ok' : 'chip-ghost'}" data-corr="${code}" data-track="${esc(track.id)}" title="标记为${label}">${label}</button>`).join('')}</div></td>
    <td style="text-align:right"><button class="btn btn-outline btn-sm" data-detail="${esc(track.id)}">${icon('arrow')}详情</button></td>
  </tr>`;
}

function table() {
  if (!view.items.length) {
    return `<div class="card" style="margin-top:14px">${emptyState('check', view.filter === 'lowconf' ? '没有需要审核的低置信度曲目' : '这个筛选下暂时没有曲目', '可以换一个筛选条件，或先去智能分类跑一批。', '<a class="btn btn-primary" href="#/classify" data-act="nav" data-route="classify">去分类</a>')}</div>`;
  }
  return `<div class="card" style="margin-top:14px">
    <div class="table-wrap"><table class="table">
      <thead><tr><th>曲目</th><th>当前判定</th><th>置信度</th><th>来源</th><th>一键修正</th><th style="text-align:right">操作</th></tr></thead>
      <tbody>${view.items.map(row).join('')}</tbody>
    </table></div>
    <div class="pager"><span class="small muted">共 ${fmt.num(view.total)} 首 · 当前第 ${Math.floor(view.offset / PAGE_SIZE) + 1} 页</span><div class="row"><button class="btn btn-outline btn-sm" data-page="prev" ${view.offset <= 0 ? 'disabled' : ''}>上一页</button><button class="btn btn-outline btn-sm" data-page="next" ${view.offset + PAGE_SIZE >= view.total ? 'disabled' : ''}>下一页</button></div></div>
  </div>`;
}

function reasonsHtml(analysis) {
  const reasons = analysis?.reasons || [];
  if (!reasons.length) return '<p class="small muted">没有记录判定理由。</p>';
  return `<div class="reason-list">${reasons.map((reason) => `<div class="reason">${esc(reason)}</div>`).join('')}</div>`;
}

function windowsHtml(analysis) {
  const windows = analysis?.windows || [];
  if (!windows.length) return '';
  return `<div class="timeline">${windows.map((win) => `
    <div class="win"><span class="time">${esc(win.start != null ? fmt.dur(win.start) : '—')}</span><span class="txt">${esc(win.text || '（无转写文本）')}</span>${langBadge(win.language || 'unknown')}<span class="mono small">${fmt.pct(win.confidence, 0)}</span></div>`).join('')}</div>`;
}

async function openDetail(id) {
  const track = await api(`/api/tracks/${encodeURIComponent(id)}`);
  const analysis = track.analysis || {};
  const language = track.language || analysis.language || 'unknown';
  const confidence = Number(track.confidence ?? analysis.confidence ?? 0);
  openDrawer(`
    <div class="drawer-head">
      <div class="drawer-cover">${track.cover ? `<img src="${esc(track.cover.url)}" alt="" />` : `<div class="ph">${icon('music')}</div>`}</div>
      <div class="col" style="gap:6px;min-width:0">
        <div class="row"><span class="small muted mono">${esc(track.id)}</span>${track.missing ? '<span class="chip chip-bad">文件缺失</span>' : ''}</div>
        <h2 style="margin:0;font-size:19px">${esc(track.title)}</h2>
        <span class="muted">${esc(track.artist || '未知歌手')}${track.album ? ` · ${esc(track.album)}` : ''}</span>
        <div class="row" style="flex-wrap:wrap;margin-top:4px">${langBadge(language)}<span class="chip">${fmt.pct(confidence, 1)}</span>${track.corrected ? '<span class="chip chip-ok">人工已修正</span>' : `<span class="chip chip-ghost">${esc(sourceLabel(track.source || analysis.source))}</span>`}</div>
      </div>
    </div>
    <div class="drawer-body">
      <div class="grid grid-2">
        <div class="inset"><div class="small muted">纯音乐评分</div><strong style="font-size:16px">${fmt.pct(analysis.instrumental != null ? Number(analysis.instrumental) : (language === 'instrumental' ? 1 : 0), 0)}</strong></div>
        <div class="inset"><div class="small muted">分析耗时</div><strong style="font-size:16px">${analysis.elapsed ? `${analysis.elapsed}s` : '—'}</strong></div>
        <div class="inset"><div class="small muted">引擎 / 模型</div><strong style="font-size:13px">${esc(analysis.engine || '—')} / ${esc(analysis.model || '—')}</strong></div>
        <div class="inset"><div class="small muted">分析时间</div><strong style="font-size:13px">${analysis.analyzed_at ? fmt.date(analysis.analyzed_at) : '—'}</strong></div>
      </div>
      <div>
        <div class="card-title" style="font-size:13px;margin-bottom:8px">${icon('check')}修正为</div>
        <div class="corr-grid">${LANGS.map(([code, label]) => `<button data-corr="${code}" data-track="${esc(track.id)}" class="${language === code ? 'on' : ''}">${label}</button>`).join('')}</div>
        <p class="hint" style="margin-top:8px">修正会自动写入<a href="#/manual" data-act="nav" data-route="manual">人工分类库</a>（按歌名+歌手精确匹配），音乐库清空后仍保留。</p>
        ${track.corrected ? `<button class="btn btn-ghost btn-sm" data-uncorr="${esc(track.id)}" style="margin-top:8px">${icon('trash')}撤销人工修正</button>` : ''}
      </div>
      <div><div class="card-title" style="font-size:13px;margin-bottom:8px">判定理由</div>${reasonsHtml(analysis)}</div>
      ${windowsHtml(analysis)}
      <div class="inset">
        <div class="small muted">文件位置</div>
        <div class="row" style="margin-top:6px"><span class="path-pill" style="flex:1">${esc(track.path)}</span><button class="btn btn-outline btn-sm" data-act="copy" data-copy="${esc(track.path)}">${icon('copy')}复制</button></div>
      </div>
    </div>`, { title: '曲目审核' });
  const drawer = $('#drawer');
  if (drawer) drawer.dataset.trackId = id;
}

async function load(offset = view.offset) {
  const body = $('#review-body');
  if (!body) return;
  body.innerHTML = '<div class="loader" style="min-height:180px"><span class="loader-ring"></span></div>';
  try {
    const [data, corrected] = await Promise.all([
      api(`/api/tracks?language=${encodeURIComponent(view.filter)}&sort=confidence_asc&offset=${offset}&limit=${PAGE_SIZE}`),
      api('/api/tracks?language=corrected&limit=1'),
    ]);
    view.items = data.items || [];
    view.total = data.total || 0;
    view.offset = data.offset || 0;
    view.counts[view.filter] = view.total;
    view.counts.corrected = corrected.total || 0;
    const headHost = $('#review-head');
    if (headHost) headHost.innerHTML = head();
    body.innerHTML = table();
  } catch (error) {
    body.innerHTML = `<div class="card" style="margin-top:14px">${emptyState('bolt', '加载失败', error.message)}</div>`;
  }
}

export function render() {
  return `<div id="review-head">${head()}</div><div id="review-body"><div class="loader" style="min-height:220px"><span class="loader-ring"></span></div></div>`;
}

export async function mount() {
  const host = $('#view');
  await load(0);

  host.addEventListener('click', async (event) => {
    const filter = event.target.closest('[data-filter]');
    if (filter) {
      view.filter = filter.dataset.filter;
      view.counts = {};
      $('#review-head') && ($('#review-head').innerHTML = head());
      await load(0);
      return;
    }
    const page = event.target.closest('[data-page]');
    if (page) {
      const next = page.dataset.page === 'next' ? view.offset + PAGE_SIZE : Math.max(0, view.offset - PAGE_SIZE);
      await load(next);
      return;
    }
    const detail = event.target.closest('[data-detail]');
    if (detail) { await openDetail(detail.dataset.detail); return; }
    const corr = event.target.closest('[data-corr]');
    if (corr) {
      const trackId = corr.dataset.track;
      if (!trackId) return;
      try {
        await api('/api/corrections', { method: 'POST', body: { track_id: trackId, language: corr.dataset.corr } });
        toast(`已修正为${langLabel(corr.dataset.corr)}`, { kind: 'ok' });
        closeDrawer();
        await load(view.offset);
        emit('refresh-request');
      } catch (error) { toast(error.message, { kind: 'err' }); }
      return;
    }
    const uncorr = event.target.closest('[data-uncorr]');
    if (uncorr) {
      try {
        await api(`/api/corrections/${encodeURIComponent(uncorr.dataset.uncorr)}`, { method: 'DELETE' });
        toast('已撤销人工修正', { kind: 'ok' });
        closeDrawer();
        await load(view.offset);
        emit('refresh-request');
      } catch (error) { toast(error.message, { kind: 'err' }); }
    }
  });

  const drawer = $('#drawer');
  const onDrawerClick = async (event) => {
    if (!event.target.closest('#drawer')) return;
    const trackId = drawer?.dataset.trackId;
    const corr = event.target.closest('[data-corr]');
    if (corr && trackId) {
      try {
        await api('/api/corrections', { method: 'POST', body: { track_id: trackId, language: corr.dataset.corr } });
        toast(`已修正为${langLabel(corr.dataset.corr)}`, { kind: 'ok' });
        closeDrawer();
        await load(view.offset);
        emit('refresh-request');
      } catch (error) { toast(error.message, { kind: 'err' }); }
      return;
    }
    const uncorr = event.target.closest('[data-uncorr]');
    if (uncorr) {
      try {
        await api(`/api/corrections/${encodeURIComponent(uncorr.dataset.uncorr)}`, { method: 'DELETE' });
        toast('已撤销人工修正', { kind: 'ok' });
        closeDrawer();
        await load(view.offset);
        emit('refresh-request');
      } catch (error) { toast(error.message, { kind: 'err' }); }
    }
  };
  drawer?.addEventListener('click', onDrawerClick);

  const off = on('job-finished', () => load(view.offset));
  const offRefresh = on('refresh-request', () => load(view.offset));
  return () => { off(); offRefresh(); drawer?.removeEventListener('click', onDrawerClick); };
}
