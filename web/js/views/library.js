import { state, on, emit } from '../store.js';
import {
  $, $$, api, esc, fmt, icon, langBadge, langLabel, meter, coverHtml, ensureClassifyIdle,
  emptyState, debounce, openDrawer, closeDrawer, toast, sourceLabel, chooseFolder, modal,
  addLibraryFolder,
} from '../util.js';

const PAGE_SIZE = 60;
const view = { query: '', language: '', sort: 'recent', offset: 0, total: 0, items: [] };

const LANG_FILTERS = [
  ['', '全部'], ['zh', '中文'], ['ja', '日语'], ['ko', '韩语'], ['en', '英语'],
  ['instrumental', '纯音乐'], ['other', '其他语种'], ['unknown', '未识别'],
  ['unanalyzed', '未分析'], ['lowconf', '待复核'], ['corrected', '已修正'],
];

const SORTS = [
  ['recent', '最近入库'], ['title', '标题'], ['artist', '歌手'], ['duration', '时长'],
  ['confidence', '置信度从高到低'], ['confidence_asc', '置信度从低到高'],
  ['language', '语种'], ['analyzed', '最近分析'], ['path', '文件路径'],
];

function toolbar() {
  return `
    <div class="toolbar">
      <div class="searchbox">
        ${icon('search')}
        <input id="track-search" type="search" placeholder="搜索标题、歌手" value="${esc(view.query)}" autocomplete="off" />
        <kbd>Ctrl K</kbd>
      </div>
      <div class="filter-chips" id="lang-chips">
        ${LANG_FILTERS.map(([value, label]) => `<button data-lang="${value}" class="${view.language === value ? 'on' : ''}">${label}</button>`).join('')}
      </div>
      <div class="spacer"></div>
      <select class="select" id="sort-select" title="排序方式">
        ${SORTS.map(([value, label]) => `<option value="${value}" ${view.sort === value ? 'selected' : ''}>${label}</option>`).join('')}
      </select>
    </div>`;
}

function pathsHtml() {
  const paths = state.settings?.library?.paths || [];
  if (!paths.length) {
    const total = state.boot?.stats?.total || 0;
    return `<div class="row" style="flex-wrap:wrap;margin-top:8px"><span class="chip chip-warn">尚未添加音乐目录</span><span class="small muted">${total ? `索引里还有 ${total} 首旧记录，但目录配置为空；重新添加目录并扫描即可更新。` : '点“添加目录”选择存放音乐的本地文件夹。'}</span></div>`;
  }
  return `<div class="row" style="flex-wrap:wrap;gap:6px;margin-top:8px">
    ${paths.map((folder) => `<span class="path-pill" title="${esc(folder)}">${icon('folder')}${esc(folder)}</span>`).join('')}
  </div>`;
}

function batchBar() {
  const count = state.selected.size;
  return `<div class="inset" id="batch-bar" style="display:${count ? '' : 'none'};margin-bottom:14px;border-color:rgba(110,231,255,.3);background:linear-gradient(100deg,rgba(110,231,255,.09),rgba(167,139,250,.08))">
    <div class="row" style="flex-wrap:wrap">
      <strong id="batch-count" style="font-size:13px">已选择 ${count} 首</strong>
      <span class="small muted">跨页保留；分类只分析勾选，分拣按语种复制，转换走 FFmpeg，清空只取消勾选</span>
      <div class="spacer"></div>
      <button class="btn btn-tone-cyan btn-sm" id="batch-classify" title="跳到智能分类页，只分析勾选的曲目">${icon('wand')}分类选中</button>
      <a class="btn btn-tone-mint btn-sm" href="#/playlist?tab=organize&scope=selected" data-act="nav" data-route="playlist" title="按语种/歌手整理到输出目录">${icon('folder')}分拣</a>
      <a class="btn btn-tone-amber btn-sm" href="#/convert?scope=selected" data-act="nav" data-route="convert" title="把勾选曲目转成 MP3/FLAC 等格式">${icon('swap')}转换</a>
      <button class="btn btn-ghost btn-sm" id="batch-clear" title="取消当前所有勾选，不删除文件">${icon('close')}清空选择</button>
    </div>
  </div>`;
}

export function render(params = {}) {
  view.language = params.language || '';
  view.query = params.query || '';
  return `
    <div class="page-head">
      <div>
        <h1>音乐库</h1>
        <p>所有已索引的音频文件。点击任意一行查看判定依据、采样窗口与人工修正。</p>
        ${pathsHtml()}
      </div>
      <div class="page-actions">
        <button class="btn btn-soft" id="select-all-results" title="选中当前筛选条件下的全部曲目，而不只是当前页">${icon('check')}全选筛选结果</button>
        <button class="btn btn-soft" id="add-folder">${icon('plus')}添加目录</button>
        <button class="btn btn-ghost" id="clear-library" title="只清空索引，不删除磁盘文件">${icon('trash')}清空库</button>
        <button class="btn btn-primary" data-act="scan">${icon('refresh')}扫描音乐库</button>
      </div>
    </div>
    ${toolbar()}
    ${batchBar()}
    <div id="library-body">
      <div class="loader" style="min-height:320px"><div class="loader-ring"></div><p>正在读取音乐库…</p></div>
    </div>
    <div id="library-pager"></div>`;
}

function rowsHtml() {
  if (!view.items.length) {
    return emptyState('search', '没有匹配的曲目', view.query || view.language ? '换个关键词或清除筛选条件试试。' : '先添加音乐目录并扫描一次。',
      view.query || view.language ? '<button class="btn btn-soft btn-sm" id="clear-filters">清除筛选</button>' : '');
  }
  return `<div class="table-wrap">
    <table class="table tracks-table">
      <thead><tr>
        <th style="width:34px"><input class="check" type="checkbox" id="select-page" /></th>
        <th>曲目</th><th style="width:110px">语种</th><th style="width:150px">置信度</th>
        <th style="width:78px">时长</th><th style="width:92px">品质</th>
        <th style="width:92px">来源</th><th style="width:88px">状态</th>
      </tr></thead>
      <tbody>${view.items.map((track) => {
        const picked = state.selected.has(track.id);
        const quality = track.bitrate ? `${Math.round(track.bitrate / 1000)}k` : '—';
        return `<tr data-track="${esc(track.id)}" class="${picked ? 'selected' : ''}">
          <td><input class="check" type="checkbox" data-pick="${esc(track.id)}" ${picked ? 'checked' : ''} /></td>
          <td>
            <div class="cell-title">${coverHtml(track)}
              <div class="txt"><strong>${esc(track.title || track.filename)}</strong>
              <span>${esc(track.artist || '未知歌手')}${track.album ? ` · ${esc(track.album)}` : ''} · ${esc(track.ext?.toUpperCase() || '')}</span></div>
            </div>
          </td>
          <td>${track.analysis ? langBadge(track.language) : '<span class="chip chip-ghost">未分析</span>'}</td>
          <td>${track.analysis ? meter(track.confidence) : '<span class="small muted">—</span>'}</td>
          <td class="mono">${fmt.dur(track.duration)}</td>
          <td class="small dim">${esc(track.ext?.toUpperCase() || '')} · ${quality}</td>
          <td class="small dim">${esc(track.analysis ? sourceLabel(track.source) : '—')}</td>
          <td>${track.missing ? '<span class="chip chip-bad">缺失</span>' : track.corrected ? '<span class="chip chip-ok">已修正</span>' : '<span class="chip chip-ghost">正常</span>'}</td>
        </tr>`;
      }).join('')}</tbody>
    </table>
  </div>`;
}

function pagerHtml() {
  const pages = Math.max(1, Math.ceil(view.total / PAGE_SIZE));
  const page = Math.floor(view.offset / PAGE_SIZE) + 1;
  return `<div class="pager" style="border:0;padding:12px 2px">
    <span>共 ${fmt.num(view.total)} 首 · 第 ${page} / ${pages} 页</span>
    <div class="row">
      <button class="btn btn-soft btn-sm" data-page="prev" ${page <= 1 ? 'disabled' : ''}>${icon('chev')}上一页</button>
      <button class="btn btn-soft btn-sm" data-page="next" ${page >= pages ? 'disabled' : ''}>下一页${icon('chev')}</button>
    </div>
  </div>`;
}

async function load(offset = view.offset) {
  view.offset = Math.max(0, offset);
  const body = $('#library-body');
  if (body) body.style.opacity = '0.55';
  const query = new URLSearchParams({
    query: view.query, language: view.language, sort: view.sort,
    offset: String(view.offset), limit: String(PAGE_SIZE),
  });
  try {
    const data = await api(`/api/tracks?${query}`);
    view.items = data.items || [];
    view.total = data.total || 0;
    if (!view.items.length && view.offset > 0) return load(Math.max(0, view.offset - PAGE_SIZE));
    if (body) { body.style.opacity = '1'; body.innerHTML = rowsHtml(); }
    const pager = $('#library-pager');
    if (pager) pager.innerHTML = pagerHtml();
    syncPageCheckbox();
    bindEmptyFilters();
  } catch (error) {
    if (body) { body.style.opacity = '1'; body.innerHTML = `<div class="card card-pad"><p class="small" style="color:var(--rose)">${esc(error.message)}</p></div>`; }
  }
}

function syncPageCheckbox() {
  const all = $('#select-page');
  if (!all) return;
  const ids = view.items.map((track) => track.id);
  all.checked = ids.length > 0 && ids.every((id) => state.selected.has(id));
}

function updateBatch() {
  const bar = $('#batch-bar');
  if (!bar) return;
  bar.style.display = state.selected.size ? '' : 'none';
  const count = $('#batch-count');
  if (count) count.textContent = `已选择 ${state.selected.size} 首`;
}

function bindEmptyFilters() {
  const clear = $('#clear-filters');
  if (clear) clear.onclick = () => {
    view.query = ''; view.language = '';
    $$('#lang-chips button').forEach((button) => button.classList.toggle('on', button.dataset.lang === ''));
    const input = $('#track-search');
    if (input) input.value = '';
    load(0);
  };
}

function drawerHtml(track) {
  const analysis = track.analysis || {};
  const reasons = Array.isArray(analysis.reasons) ? analysis.reasons : [];
  const windows = Array.isArray(analysis.windows) ? analysis.windows : [];
  const cover = track.cover?.url
    ? `<img src="${track.cover.url}" alt="" />`
    : `<span class="ph">${icon('music', 'ic')}</span>`;
  const corrLangs = ['zh', 'ja', 'ko', 'en', 'other', 'instrumental'];
  return `
    <div class="drawer-head">
      <div class="card-title">${icon('music')}曲目详情</div>
      <button class="winbtn" data-act="close-drawer" title="关闭">${icon('close')}</button>
    </div>
    <div class="drawer-body">
      <div class="drawer-cover">
        ${cover}
        <div style="min-width:0">
          <h2>${esc(track.title || track.filename)}</h2>
          <div class="dim">${esc(track.artist || '未知歌手')}</div>
          <div class="small muted">${esc(track.album || '')}${track.album ? ' · ' : ''}${esc(track.ext?.toUpperCase() || '')} · ${fmt.dur(track.duration)}</div>
          <div class="row" style="margin-top:10px;flex-wrap:wrap">
            ${langBadge(track.language)}
            ${track.corrected ? '<span class="chip chip-ok">人工已修正</span>' : ''}
            ${track.missing ? '<span class="chip chip-bad">文件缺失</span>' : ''}
          </div>
        </div>
      </div>

      <div class="inset">
        <div class="row" style="justify-content:space-between;margin-bottom:8px"><span class="small muted">最终置信度</span><strong>${fmt.pct(track.confidence, 1)}</strong></div>
        ${meter(track.confidence)}
        <div class="stat-line"><span>判定来源</span><strong>${esc(sourceLabel(track.source))}</strong></div>
        <div class="stat-line"><span>纯音乐评分</span><strong>${fmt.pct(analysis.score || 0, 1)}</strong></div>
        <div class="stat-line"><span>引擎 / 模型</span><strong>${esc(analysis.engine || '—')} ${esc(analysis.model || '')}</strong></div>
        <div class="stat-line"><span>分析耗时</span><strong>${analysis.elapsed ? `${Number(analysis.elapsed).toFixed(2)}s` : '—'}</strong></div>
        <div class="stat-line"><span>分析时间</span><strong>${fmt.date(analysis.analyzed_at)}</strong></div>
      </div>

      <div>
        <h3>人工修正</h3>
        <div class="corr-grid">
          ${corrLangs.map((code) => `<button data-corr="${code}" class="${track.language === code && track.corrected ? 'on' : ''}">${esc(langLabel(code))}</button>`).join('')}
        </div>
        <div class="row" style="margin-top:9px">
          <span class="small muted">修正会覆盖模型结果并计入准确率诊断。</span>
          <div class="spacer"></div>
          <button class="ghost-btn" data-clear-corr ${track.corrected ? '' : 'disabled'}>${icon('refresh')}撤销修正</button>
        </div>
      </div>

      <div>
        <h3>判定依据</h3>
        ${reasons.length ? `<div class="reason-list">${reasons.map((reason) => `<div class="reason">${esc(typeof reason === 'string' ? reason : JSON.stringify(reason))}</div>`).join('')}</div>` : '<p class="small muted">该结果来自文件名规则或没有记录详细理由。</p>'}
      </div>

      <div>
        <h3>采样窗口 ${windows.length ? `· ${windows.length}` : ''}</h3>
        ${windows.length ? `<div class="timeline">${windows.map((win) => {
          const start = Number(win.start) || 0;
          const lang = win.language || win.detected || '';
          return `<div class="win">
            <time>${fmt.dur(start)}</time>
            <span class="txt">${esc(win.text || (win.no_speech > 0.6 ? '未检测到人声' : '语音片段'))}</span>
            <span class="row" style="gap:6px">${lang ? langBadge(lang) : ''}<span class="mono small">${win.confidence ? fmt.pct(win.confidence, 0) : ''}</span></span>
          </div>`;
        }).join('')}</div>` : '<p class="small muted">没有保存窗口数据（文件名判定或旧版本结果）。</p>'}
      </div>

      <div>
        <h3>文件信息</h3>
        <div class="stat-line"><span>格式</span><strong>${esc(track.ext?.toUpperCase() || '—')}</strong></div>
        <div class="stat-line"><span>码率 / 采样率</span><strong>${track.bitrate ? `${Math.round(track.bitrate / 1000)} kbps` : '—'} / ${track.sample_rate ? `${track.sample_rate} Hz` : '—'}</strong></div>
        <div class="stat-line"><span>声道 / 大小</span><strong>${track.channels || '—'} / ${fmt.bytes(track.size)}</strong></div>
        <div class="stat-line"><span>入库时间</span><strong>${fmt.date(track.added_at)}</strong></div>
        <div class="row" style="margin-top:10px">
          <span class="path-pill" title="${esc(track.path)}" style="flex:1">${icon('folder')}${esc(track.path)}</span>
          <button class="btn btn-soft btn-sm" data-act="copy" data-copy="${esc(track.path)}">${icon('open')}复制</button>
        </div>
      </div>

      <div class="row" style="margin-top:2px">
        <button class="btn btn-soft" data-act="open-path" data-path="${esc(track.folder)}">${icon('folder')}打开所在文件夹</button>
        <div class="spacer"></div>
        <button class="btn btn-primary" data-reanalyze="${esc(track.id)}">${icon('wand')}重新分析这首</button>
      </div>
    </div>`;
}

async function openTrack(id) {
  try {
    const track = await api(`/api/tracks/${encodeURIComponent(id)}`);
    openDrawer(drawerHtml(track));
    const drawer = $('#drawer');
    if (drawer) drawer.dataset.trackId = id;
  } catch (error) {
    toast(error.message, { kind: 'err' });
  }
}

async function applyCorrection(language) {
  const drawer = $('#drawer');
  const id = drawer?.dataset.trackId;
  if (!id) return;
  try {
    await api('/api/corrections', { method: 'POST', body: { track_id: id, language } });
    toast(`已标记为${langLabel(language)}`, { kind: 'ok', title: '修正已保存' });
    await openTrack(id);
    await load();
    emit('refresh-request');
  } catch (error) {
    toast(error.message, { kind: 'err' });
  }
}

export async function mount(host, params = {}) {
  const input = $('#track-search');
  if (input) {
    input.addEventListener('input', debounce(() => { view.query = input.value.trim(); load(0); }, 280));
  }
  $('#sort-select')?.addEventListener('change', (event) => { view.sort = event.target.value; load(0); });

  $('#lang-chips')?.addEventListener('click', (event) => {
    const button = event.target.closest('button[data-lang]');
    if (!button) return;
    view.language = button.dataset.lang;
    $$('#lang-chips button').forEach((item) => item.classList.toggle('on', item === button));
    load(0);
  });

  host.addEventListener('click', (event) => {
    const pick = event.target.closest('[data-pick]');
    if (pick) return; // handled by change
    const page = event.target.closest('[data-page]');
    if (page) {
      load(view.offset + (page.dataset.page === 'next' ? PAGE_SIZE : -PAGE_SIZE));
      return;
    }
    const row = event.target.closest('tr[data-track]');
    if (row && !event.target.closest('a,button,input')) openTrack(row.dataset.track);
  });

  host.addEventListener('change', (event) => {
    const pick = event.target.closest('[data-pick]');
    if (pick) {
      const id = pick.dataset.pick;
      if (pick.checked) state.selected.add(id); else state.selected.delete(id);
      pick.closest('tr')?.classList.toggle('selected', pick.checked);
      updateBatch();
      syncPageCheckbox();
      return;
    }
    if (event.target.id === 'select-page') {
      const checked = event.target.checked;
      view.items.forEach((track) => {
        if (checked) state.selected.add(track.id); else state.selected.delete(track.id);
      });
      $$('#library-body [data-pick]').forEach((box) => {
        box.checked = checked;
        box.closest('tr')?.classList.toggle('selected', checked);
      });
      updateBatch();
    }
  });

  $('#select-page')?.addEventListener('change', () => {});
  updateBatch();
  $('#batch-clear')?.addEventListener('click', () => {
    state.selected.clear();
    $$('#library-body [data-pick]').forEach((box) => { box.checked = false; box.closest('tr')?.classList.remove('selected'); });
    syncPageCheckbox();
    updateBatch();
  });
  $('#batch-classify')?.addEventListener('click', () => {
    if (!state.selected.size) return;
    location.hash = '#/classify?scope=selected&focus=1';
  });
  $('#add-folder')?.addEventListener('click', async () => {
    if (!(await ensureClassifyIdle('添加音乐目录'))) return;
    const path = await chooseFolder();
    if (!path) return;
    try {
      await addLibraryFolder(path);
      state.settings.library = state.settings.library || {};
      state.settings.library.paths = [...(state.settings.library.paths || []), path];
      toast(path, { kind: 'ok', title: '目录已添加，正在扫描' });
      try { await api('/api/library/scan', { method: 'POST', body: {} }); } catch (error) { /* 已有扫描任务时忽略 */ }
      emit('refresh-request');
      window.dispatchEvent(new Event('hashchange'));
    } catch (error) { toast(error.message, { kind: 'err' }); }
  });

  $('#select-all-results')?.addEventListener('click', async () => {
    try {
      const params = new URLSearchParams({ query: view.query || '', language: view.language || '' });
      const result = await api(`/api/tracks/ids?${params}`);
      state.selected.clear();
      (result.ids || []).forEach((id) => state.selected.add(id));
      $$('#library-body [data-pick]').forEach((box) => {
        box.checked = state.selected.has(box.dataset.pick);
        box.closest('tr')?.classList.toggle('selected', box.checked);
      });
      syncPageCheckbox();
      updateBatch();
      toast(`已选中当前筛选下的 ${result.total || 0} 首`, { kind: 'ok', title: '全选完成' });
    } catch (error) { toast(error.message, { kind: 'err' }); }
  });

  $('#clear-library')?.addEventListener('click', async () => {
    if (!(await ensureClassifyIdle('清空音乐库'))) return;
    const ok = await modal({
      title: '清空音乐库索引',
      body: '只会删除数据库里的曲目、分析结果和逐曲修正，<b>不会删除磁盘上的音乐文件</b>，也<b>不会删除独立的人工分类库</b>。清空后需要重新扫描才能恢复列表。确定继续？',
      confirmText: '清空索引',
      danger: true,
    });
    if (!ok) return;
    try {
      const result = await api('/api/library/clear', { method: 'POST', body: {} });
      state.selected.clear();
      toast(`已清空 ${result.tracks || 0} 首索引`, { kind: 'ok' });
      emit('refresh-request');
      window.dispatchEvent(new Event('hashchange'));
    } catch (error) { toast(error.message, { kind: 'err' }); }
  });

  const drawer = $('#drawer');
  const onDrawerClick = async (event) => {
    const corr = event.target.closest('[data-corr]');
    if (corr) { applyCorrection(corr.dataset.corr); return; }
    if (event.target.closest('[data-clear-corr]')) {
      const id = drawer.dataset.trackId;
      if (!id) return;
      try {
        await api(`/api/corrections/${encodeURIComponent(id)}`, { method: 'DELETE' });
        toast('已撤销人工修正', { kind: 'ok' });
        await openTrack(id); await load();
        emit('refresh-request');
      } catch (error) { toast(error.message, { kind: 'err' }); }
      return;
    }
    const re = event.target.closest('[data-reanalyze]');
    if (re) {
      try {
        await api('/api/classify', { method: 'POST', body: { scope: 'selected', ids: [re.dataset.reanalyze], mode: 'standard', skip_analyzed: false } });
        toast('已提交单曲重新分析', { kind: 'ok' });
        closeDrawer();
      } catch (error) { toast(error.message, { kind: 'err' }); }
    }
  };
  drawer?.addEventListener('click', onDrawerClick);

  const offFinished = on('job-finished', () => load());
  await load(0);
  return () => { offFinished(); drawer?.removeEventListener('click', onDrawerClick); };
}
