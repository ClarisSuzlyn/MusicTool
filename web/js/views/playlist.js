import { state, on, emit } from '../store.js';
import { $, api, esc, fmt, icon, langBadge, emptyState, toast, chooseFolder, chooseFile, modal } from '../util.js';

const view = {
  tab: 'generate',
  // playlist generator
  gFolder: '',
  gRecursive: true,
  gMetadata: true,
  gTemplate: '{title} - {artist}',
  gCustom: '',
  gExt: false,
  gNumbered: false,
  gDedupe: true,
  gSort: 'filename',
  gFormat: 'txt',
  gPreview: null,
  gExported: null,
  gBusy: false,
  // compare
  scope: 'selected',
  referenceFolder: '',
  referenceText: '',
  comparing: false,
  compareResult: null,
  // two-playlist compare
  lFolder: '',
  lText: '',
  rFolder: '',
  rText: '',
  listResult: null,
  listComparing: false,
  // organize
  orgScope: 'auto',
  action: 'copy',
  layout: 'language',
  splitLimit: '',
  template: '{title} - {artist}',
  targetRoot: '',
  plan: null,
  planning: false,
  running: '',
  resultJob: null,
};

const TABS = [['generate', '歌单生成'], ['compare', '歌单比对'], ['lists', '双歌单互比'], ['organize', '文件分拣']];

function tabBar() {
  return `<div class="tabs">${TABS.map(([key, label]) => `<button class="tab ${view.tab === key ? 'on' : ''}" data-tab="${key}">${label}</button>`).join('')}</div>`;
}

// ------------------------------------------------------------- generator
function generatorPanel() {
  const formats = state.boot?.playlist_formats || { txt: '纯文本', csv: 'CSV', xlsx: 'Excel', docx: 'Word', markdown: 'Markdown' };
  const preset = ['{artist} - {title}', '{title} - {artist}', '{title}'].includes(view.gTemplate) ? view.gTemplate : 'custom';
  return `<div class="grid grid-2">
    <div class="card card-pad">
      <div class="card-title">${icon('list')}从文件夹生成歌单</div>
      <div class="card-sub" style="margin-bottom:12px">不依赖音乐库，直接读取一个文件夹里的音频标签/文件名，生成干净的播放列表。</div>
      <div class="field"><label>音乐文件夹</label>
        <div class="row"><input class="input" id="pl-folder" placeholder="选择包含音乐的文件夹" value="${esc(view.gFolder)}" /><button class="btn btn-soft" id="pl-pick">${icon('folder')}选择</button></div>
        <span class="hint">支持 mp3 / flac / wav / m4a / ogg 等；只读取信息，不改动文件。</span>
      </div>
      <div class="form-grid" style="margin-top:14px">
        <div class="field"><label>排序方式</label><select class="select" id="pl-sort">
          <option value="filename" ${view.gSort === 'filename' ? 'selected' : ''}>按文件名</option>
          <option value="title" ${view.gSort === 'title' ? 'selected' : ''}>按歌名</option>
          <option value="artist" ${view.gSort === 'artist' ? 'selected' : ''}>按歌手</option>
        </select></div>
        <div class="field"><label>导出格式</label><select class="select" id="pl-format">
          ${Object.entries(formats).map(([key, label]) => `<option value="${key}" ${view.gFormat === key ? 'selected' : ''}>${esc(label)}</option>`).join('')}
        </select></div>
        <div class="field"><label>歌单行格式</label><select class="select" id="pl-preset">
          <option value="{title} - {artist}" ${preset === '{title} - {artist}' ? 'selected' : ''}>歌名 - 歌手</option>
          <option value="{artist} - {title}" ${preset === '{artist} - {title}' ? 'selected' : ''}>歌手 - 歌名</option>
          <option value="{title}" ${preset === '{title}' ? 'selected' : ''}>只要歌名</option>
          <option value="custom" ${preset === 'custom' ? 'selected' : ''}>自定义</option>
        </select></div>
        <div class="field"><label>自定义模板</label><input class="input" id="pl-template" value="${esc(view.gTemplate)}" placeholder="{artist} - {title}" /><span class="hint">只影响 txt/文档里的文字，可用 {artist} {title} {album} {index} {ext}；不会改动音乐文件名</span></div>
      </div>
      <div class="row" style="gap:18px;flex-wrap:wrap;margin-top:14px">
        <label class="switch"><input type="checkbox" id="pl-recursive" ${view.gRecursive ? 'checked' : ''}><i></i>包含子目录</label>
        <label class="switch"><input type="checkbox" id="pl-meta" ${view.gMetadata ? 'checked' : ''}><i></i>优先读取标签</label>
        <label class="switch"><input type="checkbox" id="pl-ext" ${view.gExt ? 'checked' : ''}><i></i>保留扩展名</label>
        <label class="switch"><input type="checkbox" id="pl-numbered" ${view.gNumbered ? 'checked' : ''}><i></i>添加序号 1. 2.</label>
        <label class="switch"><input type="checkbox" id="pl-dedupe" ${view.gDedupe ? 'checked' : ''}><i></i>去重</label>
      </div>
      <div class="row" style="justify-content:flex-end;margin-top:16px">
        <button class="btn btn-ghost" id="pl-preview">${icon('search')}预览</button>
        <button class="btn btn-primary" id="pl-export">${icon('download')}导出歌单</button>
      </div>
    </div>
    <div class="card card-pad">
      <div class="row" style="justify-content:space-between">
        <div class="card-title">${icon('list')}预览与导出</div>
        <button class="btn btn-ghost btn-sm" id="pl-back">返回设置</button>
      </div>
      <div id="pl-result" style="margin-top:12px">${generatorResultHtml()}</div>
    </div>
  </div>`;
}

function generatorResultHtml() {
  if (view.gExported) {
    const data = view.gExported;
    return `<div class="notice ok">${icon('check')}<div><strong>已生成 ${esc(String(data.format).toUpperCase())} 歌单</strong><span>${esc(data.path)}</span></div></div>
      <div class="grid grid-2">
        <div class="inset"><div class="small muted">曲目数</div><strong style="font-size:22px">${fmt.num(data.rows)}</strong></div>
        <div class="inset"><div class="small muted">重复跳过</div><strong style="font-size:22px">${fmt.num(data.duplicates)}</strong></div>
      </div>
      <div class="row" style="margin-top:12px;justify-content:flex-end">
        <button class="btn btn-soft btn-sm" data-act="copy" data-copy="${esc(data.path)}">${icon('copy')}复制路径</button>
        <button class="btn btn-ghost btn-sm" data-act="open-path" data-path="${esc(data.path)}">${icon('open')}打开文件</button>
      </div>`;
  }
  const data = view.gPreview;
  if (!data) {
    return emptyState('list', '还没有生成预览', '选择文件夹后点“预览”，可以先核对格式，再导出 TXT / CSV / Excel / Word。');
  }
  const rows = (data.items || []).slice(0, 80);
  return `<div class="scan-summary">
      <div class="scan-total"><strong>${fmt.num(data.total)}</strong><span>首曲目</span></div>
      <div class="scan-exts"><span class="chip chip-ghost">重复 ${fmt.num(data.duplicates)}</span><span class="chip chip-ghost">${esc(data.template)}${data.include_ext ? ' + 扩展名' : ''}${data.numbered ? ' · 带序号' : ''}</span></div>
    </div>
    <div class="queue" style="max-height:430px;overflow:auto">
      ${rows.map((item) => `<div class="queue-item" style="cursor:default"><span class="idx">${item.index}</span><div class="txt"><strong>${esc(item.line)}</strong><span>${esc(item.filename)}${item.duration ? ` · ${fmt.dur(item.duration)}` : ''}</span></div>${item.artist ? `<span class="small muted">${esc(item.artist)}</span>` : ''}</div>`).join('')}
    </div>
    ${data.total > rows.length ? `<p class="hint">仅预览前 ${rows.length} 首，导出会包含全部 ${fmt.num(data.total)} 首。</p>` : ''}`;
}

function paintGenerator() {
  const host = $('#pl-result');
  if (host) host.innerHTML = generatorResultHtml();
}

// ---------------------------------------------------------------- compare
function scopeField() {
  const selected = state.selected.size;
  return `<div class="field" style="min-width:200px"><label>比对范围</label>
    <select class="select" id="cmp-scope">
      <option value="selected" ${view.scope === 'selected' ? 'selected' : ''} ${selected ? '' : 'disabled'}>音乐库中选中（${selected} 首）</option>
      <option value="all" ${view.scope === 'all' ? 'selected' : ''}>音乐库全部已分析</option>
    </select></div>`;
}

function comparePanel() {
  return `<div class="grid grid-2">
    <div class="card card-pad">
      <div class="card-title">${icon('list')}选择参考歌单</div>
      <div class="card-sub" style="margin-bottom:12px">支持从文件夹读取音频，或直接粘贴歌单文本。顺序无关，按标题与歌手匹配。</div>
      ${scopeField()}
      <div class="field" style="margin-top:14px"><label>歌单文件夹</label>
        <div class="row"><input class="input" id="cmp-folder" placeholder="选择按语种分好类的文件夹" value="${esc(view.referenceFolder)}" /><button class="btn btn-soft" id="cmp-pick">${icon('folder')}选择</button></div>
        <span class="hint">文件夹若按「中文 / 日语 / 英语」等子目录组织，会一并记录参考语种，用于对比。</span>
      </div>
      <div class="field" style="margin-top:14px"><label>或粘贴歌单文本</label><textarea class="input" id="cmp-text" rows="8" placeholder="每行一首，支持：&#10;1. 周杰伦 - 晴天&#10;晴天 - 周杰伦&#10;[00:12] 夜空中最亮的星">${esc(view.referenceText)}</textarea></div>
      <div class="row" style="justify-content:flex-end"><button class="btn btn-primary" id="cmp-run">${icon('list')}开始比对</button></div>
    </div>
    <div class="card card-pad">
      <div class="card-title">${icon('chart')}比对结果</div>
      <div id="cmp-result" style="margin-top:12px">${compareResultHtml()}</div>
    </div>
  </div>`;
}

function compareResultHtml() {
  const data = view.compareResult;
  if (!data) return emptyState('list', '还没有比对结果', '选好参考歌单后点击“开始比对”，这里会显示匹配、缺失与多余曲目。');
  const s = data.summary || {};
  const matched = data.matched || [];
  return `<div class="grid grid-2">
      <div class="inset"><div class="small muted">参考曲目</div><strong style="font-size:20px">${fmt.num(s.references)}</strong></div>
      <div class="inset"><div class="small muted">已匹配</div><strong style="font-size:20px">${fmt.num(s.matched)}</strong></div>
      <div class="inset"><div class="small muted">缺失</div><strong style="font-size:20px;color:var(--rose)">${fmt.num(s.unmatched)}</strong></div>
      <div class="inset"><div class="small muted">匹配率</div><strong style="font-size:20px;color:var(--mint)">${fmt.pct(s.match_rate, 1)}</strong></div>
    </div>
    ${matched.length ? `<div class="hr"></div>
      <strong class="small">匹配明细（${matched.length}）</strong>
      <div class="queue" style="margin-top:8px;max-height:190px;overflow:auto">${matched.slice(0, 30).map((item) => `<div class="queue-item" style="cursor:default"><span class="idx">${icon('check')}</span><div class="txt"><strong>${esc(item.title)}</strong><span>${esc(item.artist || '未知歌手')} · ${esc(item.level || '匹配')} ${item.score ? `· ${Math.round(item.score * 100)}%` : ''}</span></div></div>`).join('')}</div>
      <div class="row" style="margin-top:10px;flex-wrap:wrap">
        <input class="input" id="cmp-target" style="flex:1;min-width:180px" placeholder="提取到哪个文件夹（可点右侧选择）" />
        <button class="btn btn-soft btn-sm" id="cmp-target-pick">${icon('folder')}选择</button>
      </div>
      <div class="row" style="margin-top:8px;flex-wrap:wrap">
        <input class="input" id="cmp-naming" style="flex:1;min-width:180px" value="{artist} - {title}" placeholder="提取后的文件名模板" />
        <button class="btn btn-primary btn-sm" id="cmp-extract">${icon('download')}提取匹配文件</button>
      </div>
      <p class="hint" style="margin-top:4px">提取时会按上面的模板重命名文件，可用 {artist} {title} {album} {language} {lang}；原文件不动。</p>` : ''}
    <div class="hr"></div>
    <strong class="small">缺失曲目（${(data.unmatched || []).length}）</strong>
    <div class="queue" style="margin-top:8px">${(data.unmatched || []).slice(0, 60).map((item) => `<div class="queue-item"><span class="idx">${icon('music')}</span><div class="txt"><strong>${esc(item.title)}</strong><span>${esc(item.artist || '未知歌手')}</span></div></div>`).join('') || '<span class="small muted">没有缺失，歌单完整。</span>'}</div>
    ${(data.unused || []).length ? `<div class="hr"></div><strong class="small">参考歌单中库内没有的曲目（${data.unused.length}）</strong><div class="queue" style="margin-top:8px">${data.unused.slice(0, 40).map((item) => `<div class="queue-item"><span class="idx">${icon('arrow')}</span><div class="txt"><strong>${esc(item.title)}</strong><span>${esc(item.language || '')}</span></div></div>`).join('')}</div>` : ''}`;
}

// ---------------------------------------------------------- lists compare
function listSide(side, title) {
  const folder = side === 'left' ? view.lFolder : view.rFolder;
  const text = side === 'left' ? view.lText : view.rText;
  return `<div class="card card-pad">
    <div class="card-title">${icon('list')}${esc(title)}</div>
    <div class="field" style="margin-top:10px"><label>歌单文件夹（可选）</label>
      <div class="row"><input class="input" id="cmp-${side}-folder" placeholder="从文件夹读取歌单" value="${esc(folder)}" /><button class="btn btn-soft" id="cmp-${side}-pick">${icon('folder')}选择</button></div>
    </div>
    <div class="field" style="margin-top:10px"><label>或导入文本歌单</label>
      <div class="row" style="margin-bottom:6px"><button class="btn btn-soft btn-sm" id="cmp-${side}-file">${icon('open')}选择 txt / m3u 文件</button><span class="hint" style="margin-left:8px">也可以直接粘贴到下面</span></div>
      <textarea class="input" id="cmp-${side}-text" rows="7" placeholder="每行一首，例如：&#10;周杰伦 - 晴天&#10;Lemon - 米津玄師">${esc(text)}</textarea></div>
  </div>`;
}

function listsPanel() {
  return `<div class="grid grid-2">
    ${listSide('left', '歌单 A')}
    ${listSide('right', '歌单 B')}
  </div>
  <div class="row" style="justify-content:flex-end;margin-top:12px"><button class="btn btn-primary" id="cmp-lists-run">${icon('list')}开始互比</button></div>
  <div class="card card-pad" style="margin-top:16px">
    <div class="card-title">${icon('chart')}互比结果</div>
    <div id="cmp-lists-result" style="margin-top:12px">${listsResultHtml()}</div>
  </div>`;
}

function listsResultHtml() {
  const data = view.listResult;
  if (!data) return emptyState('list', '还没有互比结果', '两边各提供歌单文件夹或文本，按标题与歌手做模糊匹配，找出交集与各自独有曲目。');
  const s = data.summary || {};
  const block = (title, items, color) => `<div class="hr"></div><strong class="small">${esc(title)}（${items.length}）</strong>
    <div class="queue" style="margin-top:8px;max-height:220px;overflow:auto">${items.slice(0, 80).map((item) => `<div class="queue-item" style="cursor:default"><span class="idx" style="color:${color}">${icon('music')}</span><div class="txt"><strong>${esc(item.title || item.left || item.raw || '')}</strong><span>${esc(item.artist || item.right || '')}</span></div></div>`).join('') || '<span class="small muted">没有。</span>'}</div>`;
  return `<div class="grid grid-4">
      <div class="inset"><div class="small muted">歌单 A</div><strong style="font-size:20px">${fmt.num(s.left)}</strong></div>
      <div class="inset"><div class="small muted">歌单 B</div><strong style="font-size:20px">${fmt.num(s.right)}</strong></div>
      <div class="inset"><div class="small muted">匹配</div><strong style="font-size:20px;color:var(--mint)">${fmt.num(s.matched)}</strong></div>
      <div class="inset"><div class="small muted">重合率</div><strong style="font-size:20px">${fmt.pct(s.match_rate, 1)}</strong></div>
    </div>
    ${(data.matched || []).length ? `<div class="hr"></div><strong class="small">匹配明细（${data.matched.length}）</strong><div class="queue" style="margin-top:8px;max-height:240px;overflow:auto">${data.matched.slice(0, 80).map((item) => `<div class="queue-item" style="cursor:default"><span class="idx" style="color:var(--mint)">${icon('check')}</span><div class="txt"><strong>${esc(item.left_title || item.left)} ↔ ${esc(item.right_title || item.right)}</strong><span>${esc(item.left_artist || '')} · ${esc(item.level || '')} ${item.score ? `· ${Math.round(item.score * 100)}%` : ''}</span></div></div>`).join('')}</div>` : ''}
    ${block('只在歌单 A', data.only_left || [], 'var(--cyan)')}
    ${block('只在歌单 B', data.only_right || [], 'var(--violet)')}`;
}

// --------------------------------------------------------------- organize
function organizePanel() {
  const settings = state.settings || {};
  const root = view.targetRoot || settings.output?.root || '';
  return `<div class="grid grid-2">
    <div class="card card-pad">
      <div class="card-title">${icon('folder')}分拣设置</div>
      <div class="card-sub" style="margin-bottom:12px">按语种建立目录，或复制 / 移动到你指定的位置。分拣前可先预览完整计划。</div>
      <div class="form-grid">
        <div class="field"><label>分拣范围</label><select class="select" id="org-scope">
          <option value="auto" ${view.orgScope === 'auto' ? 'selected' : ''}>自动（有勾选用勾选，否则全部已分析）</option>
          <option value="all" ${view.orgScope === 'all' ? 'selected' : ''}>全部已分析</option>
        </select></div>
        <div class="field"><label>动作</label><select class="select" id="org-action">
          <option value="copy" ${view.action === 'copy' ? 'selected' : ''}>复制（保留原文件）</option>
          <option value="move" ${view.action === 'move' ? 'selected' : ''}>移动（原位置删除）</option>
        </select></div>
        <div class="field"><label>目录结构</label><select class="select" id="org-layout">
          ${Object.entries(state.boot?.layouts || { language: { label: '按语种' } }).map(([key, meta]) => `<option value="${key}" ${view.layout === key ? 'selected' : ''}>${esc(meta.label || key)}</option>`).join('')}
        </select></div>
        <div class="field"><label>每批数量</label><input class="input" id="org-split" type="number" min="0" placeholder="不分批" value="${esc(view.splitLimit)}" /><span class="hint">例如 300，会生成“第 001 批”目录</span></div>
        <div class="field full"><label>文件重命名模板</label><input class="input" id="org-template" value="${esc(view.template)}" /><span class="hint">分拣时真正写入磁盘的文件名，可用 {artist} {title} {language} {lang} {album}；扩展名自动保留</span></div>
        <div class="field full"><label>目标根目录</label><div class="row"><input class="input" id="org-target" placeholder="${esc(settings.output?.root || '默认输出目录')}" value="${esc(root)}" /><button class="btn btn-soft" id="org-pick">${icon('folder')}选择</button></div></div>
      </div>
      <div class="row" style="justify-content:flex-end;margin-top:6px"><button class="btn btn-primary" id="org-plan">${icon('folder')}生成分拣计划</button></div>
    </div>
    <div class="card card-pad">
      <div class="card-title">${icon('chart')}计划预览</div>
      <div id="org-result" style="margin-top:12px">${planHtml()}</div>
    </div>
  </div>`;
}

function planHtml() {
  const plan = view.plan;
  const job = (state.jobs || []).find((item) => item.kind === 'organize' && (item.status === 'running' || (item.status === 'done' && item.result)));
  if (!plan) return emptyState('folder', '还没有分拣计划', '设置好目标目录与结构后生成计划，确认无误再执行。');
  const s = plan.summary || {};
  return `<div class="grid grid-2">
      <div class="inset"><div class="small muted">计划处理</div><strong style="font-size:20px">${fmt.num(s.planned)}</strong></div>
      <div class="inset"><div class="small muted">跳过</div><strong style="font-size:20px">${fmt.num(s.skipped)}</strong></div>
      <div class="inset"><div class="small muted">总大小</div><strong style="font-size:16px">${fmt.bytes(s.bytes)}</strong></div>
      <div class="inset"><div class="small muted">目标目录</div><strong style="font-size:12px;word-break:break-all">${esc(plan.root)}</strong></div>
    </div>
    <div class="hr"></div>
    <strong class="small">预览前 80 项</strong>
    <div class="queue" style="margin-top:8px;max-height:320px;overflow:auto">${(plan.items || []).slice(0, 80).map((item) => `<div class="queue-item"><span class="idx">${icon('music')}</span><div class="txt"><strong>${esc(item.title)}</strong><span>${esc(item.destination)}</span></div>${langBadge(item.language)}</div>`).join('') || '<span class="small muted">没有可处理曲目。</span>'}</div>
    ${(plan.skipped || []).length ? `<p class="small muted" style="margin-top:10px">跳过 ${plan.skipped.length} 首：${esc(plan.skipped.slice(0, 3).map((item) => `${item.title}（${item.reason}）`).join('、'))}…</p>` : ''}
    <div class="row" style="justify-content:flex-end;margin-top:6px"><button class="btn btn-primary" id="org-execute" ${s.planned ? '' : 'disabled'}>${icon('play')}执行分拣</button></div>
    ${job ? `<div class="inset" style="margin-top:10px"><div class="row"><span class="small">${esc(job.message || job.title)}</span><span class="spacer"></span><span class="small mono">${job.percent || 0}%</span></div><div class="progress-line"><i style="width:${job.percent || 0}%"></i></div></div>` : ''}
    ${view.resultJob ? `<p class="small" style="color:var(--mint);margin-top:8px">已完成：复制 ${view.resultJob.copied || 0} 首，移动 ${view.resultJob.moved || 0} 首，失败 ${view.resultJob.failed || 0} 首。</p>` : ''}`;
}

// ------------------------------------------------------------------ shell
export function render(params = {}) {
  if (params.tab && TABS.some(([key]) => key === params.tab)) view.tab = params.tab;
  return `<div class="page-head">
    <div><h1>歌单与分拣</h1><p>从文件夹生成歌单、用歌单模糊匹配音乐库并提取文件，或按语种整理目录。</p></div>
    <div class="page-actions"><a class="btn btn-soft" href="#/library" data-act="nav" data-route="library">${icon('library')}去音乐库勾选</a></div>
  </div>
  ${tabBar()}
  <div style="margin-top:16px">${view.tab === 'generate' ? generatorPanel() : view.tab === 'compare' ? comparePanel() : view.tab === 'lists' ? listsPanel() : organizePanel()}</div>`;
}

function paintCompare() {
  const host = $('#cmp-result');
  if (host) host.innerHTML = compareResultHtml();
}

function paintLists() {
  const host = $('#cmp-lists-result');
  if (host) host.innerHTML = listsResultHtml();
}

function paintPlan() {
  const host = $('#org-result');
  if (host) host.innerHTML = planHtml();
}

export async function mount() {
  const host = $('#view');
  let innerCleanup = null;

  const openTab = async (tab) => {
    if (innerCleanup) { innerCleanup(); innerCleanup = null; }
    view.tab = tab;
    host.innerHTML = render();
    innerCleanup = await mountInner(host);
  };

  host.addEventListener('click', async (event) => {
    const tab = event.target.closest('[data-tab]');
    if (tab) { await openTab(tab.dataset.tab); return; }
  });

  innerCleanup = await mountInner(host);
  const offJobs = on('jobs', () => { if (view.tab === 'organize') paintPlan(); });
  const offRefresh = on('refresh-request', () => { if (view.tab === 'organize') paintPlan(); });
  return () => {
    if (innerCleanup) innerCleanup();
    offJobs();
    offRefresh();
  };
}

async function mountInner(host) {
  if (view.tab === 'generate') {
    $('#pl-folder')?.addEventListener('input', (event) => { view.gFolder = event.target.value; });
    $('#pl-pick')?.addEventListener('click', async () => {
      const folder = await chooseFolder();
      if (folder) {
        view.gFolder = folder;
        const input = $('#pl-folder');
        if (input) input.value = folder;
      }
    });
    $('#pl-recursive')?.addEventListener('change', (event) => { view.gRecursive = event.target.checked; });
    $('#pl-meta')?.addEventListener('change', (event) => { view.gMetadata = event.target.checked; });
    $('#pl-ext')?.addEventListener('change', (event) => { view.gExt = event.target.checked; });
    $('#pl-numbered')?.addEventListener('change', (event) => { view.gNumbered = event.target.checked; });
    $('#pl-dedupe')?.addEventListener('change', (event) => { view.gDedupe = event.target.checked; });
    $('#pl-sort')?.addEventListener('change', (event) => { view.gSort = event.target.value; });
    $('#pl-format')?.addEventListener('change', (event) => { view.gFormat = event.target.value; });
    $('#pl-preset')?.addEventListener('change', (event) => {
      const value = event.target.value;
      const input = $('#pl-template');
      if (value === 'custom') {
        // 切到自定义时，显示用户之前自定义过的内容，而不是停留在上一个预设值
        if (input) input.value = view.gCustom || '';
        return;
      }
      view.gTemplate = value;
      view.gCustom = value;
      if (input) input.value = value;
    });
    $('#pl-template')?.addEventListener('input', (event) => {
      view.gTemplate = event.target.value || '{artist} - {title}';
      view.gCustom = view.gTemplate;
      // 输入内容正好等于某个预设时，下拉框同步跳过去；否则落到“自定义”
      const select = $('#pl-preset');
      if (select) {
        const presets = ['{artist} - {title}', '{title} - {artist}', '{title}'];
        select.value = presets.includes(view.gTemplate) ? view.gTemplate : 'custom';
      }
    });

    $('#pl-back')?.addEventListener('click', () => {
      view.gPreview = null;
      view.gExported = null;
      paintGenerator();
    });

    const payload = () => ({
      folder: view.gFolder,
      recursive: view.gRecursive,
      use_metadata: view.gMetadata,
      template: view.gTemplate,
      include_ext: view.gExt,
      numbered: view.gNumbered,
      dedupe: view.gDedupe,
      sort: view.gSort,
      format: view.gFormat,
    });

    $('#pl-preview')?.addEventListener('click', async () => {
      if (!view.gFolder) { toast('请先选择音乐文件夹', { kind: 'err' }); return; }
      const button = $('#pl-preview');
      if (button) { button.disabled = true; button.innerHTML = `${icon('refresh', 'ic spin')}读取中…`; }
      try {
        view.gPreview = await api('/api/playlist/preview', { method: 'POST', body: payload() });
        view.gExported = null;
        paintGenerator();
      } catch (error) { toast(error.message, { kind: 'err' }); }
      finally { if (button) { button.disabled = false; button.innerHTML = `${icon('search')}预览`; } }
    });

    $('#pl-export')?.addEventListener('click', async () => {
      if (!view.gFolder) { toast('请先选择音乐文件夹', { kind: 'err' }); return; }
      const button = $('#pl-export');
      if (button) { button.disabled = true; button.innerHTML = `${icon('refresh', 'ic spin')}生成中…`; }
      try {
        view.gExported = await api('/api/playlist/export', { method: 'POST', body: payload() });
        paintGenerator();
        toast(`已生成 ${view.gExported.rows} 首歌单`, { kind: 'ok' });
      } catch (error) { toast(error.message, { kind: 'err' }); }
      finally { if (button) { button.disabled = false; button.innerHTML = `${icon('download')}导出歌单`; } }
    });
    return () => {};
  }

  if (view.tab === 'compare') {
    $('#cmp-scope')?.addEventListener('change', (event) => { view.scope = event.target.value; });
    $('#cmp-folder')?.addEventListener('input', (event) => { view.referenceFolder = event.target.value; });
    $('#cmp-text')?.addEventListener('input', (event) => { view.referenceText = event.target.value; });
    $('#cmp-pick')?.addEventListener('click', async () => {
      const folder = await chooseFolder();
      if (folder) {
        view.referenceFolder = folder;
        const input = $('#cmp-folder');
        if (input) input.value = folder;
      }
    });
    $('#cmp-target-pick')?.addEventListener('click', async () => {
      const folder = await chooseFolder();
      const input = $('#cmp-target');
      if (folder && input) input.value = folder;
    });
    $('#cmp-extract')?.addEventListener('click', async () => {
      const ids = (view.compareResult?.matched || []).map((item) => item.id).filter(Boolean);
      const target = $('#cmp-target')?.value?.trim() || '';
      const naming = $('#cmp-naming')?.value?.trim() || '{artist} - {title}';
      if (!ids.length) { toast('没有匹配到可提取的曲目', { kind: 'err' }); return; }
      if (!target) { toast('请选择提取目标文件夹', { kind: 'err' }); return; }
      const ok = await modal({ title: '提取匹配文件', body: `将把 ${ids.length} 首匹配曲目复制到<br><code>${esc(target)}</code>，原文件保留。`, confirmText: '开始提取' });
      if (!ok) return;
      try {
        await api('/api/playlist/copy', { method: 'POST', body: { ids, target_root: target, action: 'copy', template: naming } });
        toast('提取任务已开始，进度见任务列表', { kind: 'ok' });
      } catch (error) { toast(error.message, { kind: 'err' }); }
    });
    $('#cmp-run')?.addEventListener('click', async () => {
      const ids = [...state.selected];
      if (view.scope === 'selected' && !ids.length) { toast('请先在音乐库勾选曲目，或改用全部已分析', { kind: 'err' }); return; }
      if (!view.referenceFolder && !view.referenceText.trim()) { toast('请选择参考文件夹或粘贴歌单文本', { kind: 'err' }); return; }
      const button = $('#cmp-run');
      if (button) button.disabled = true;
      try {
        view.compareResult = await api('/api/compare', {
          method: 'POST',
          body: {
            scope: view.scope === 'all' ? 'all' : 'selected',
            ids,
            reference_folder: view.referenceFolder,
            reference_text: view.referenceText,
          },
        });
        paintCompare();
      } catch (error) { toast(error.message, { kind: 'err' }); }
      finally { if (button) button.disabled = false; }
    });
    return () => {};
  }

  if (view.tab === 'lists') {
    for (const side of ['left', 'right']) {
      $(`#cmp-${side}-folder`)?.addEventListener('input', (event) => {
        if (side === 'left') view.lFolder = event.target.value; else view.rFolder = event.target.value;
      });
      $(`#cmp-${side}-text`)?.addEventListener('input', (event) => {
        if (side === 'left') view.lText = event.target.value; else view.rText = event.target.value;
      });
      $(`#cmp-${side}-pick`)?.addEventListener('click', async () => {
        const folder = await chooseFolder();
        if (!folder) return;
        if (side === 'left') view.lFolder = folder; else view.rFolder = folder;
        const input = $(`#cmp-${side}-folder`);
        if (input) input.value = folder;
      });
      $(`#cmp-${side}-file`)?.addEventListener('click', async () => {
        const file = await chooseFile();
        if (!file) return;
        try {
          const data = await api('/api/playlist/read-text', { method: 'POST', body: { path: file } });
          if (side === 'left') view.lText = data.text; else view.rText = data.text;
          const area = $(`#cmp-${side}-text`);
          if (area) area.value = data.text;
          toast(`已导入 ${data.lines} 行`, { kind: 'ok' });
        } catch (error) { toast(error.message, { kind: 'err' }); }
      });
    }
    $('#cmp-lists-run')?.addEventListener('click', async () => {
      if (!(view.lFolder || view.lText.trim()) || !(view.rFolder || view.rText.trim())) {
        toast('请为歌单 A 和 B 都提供文件夹或文本', { kind: 'err' });
        return;
      }
      const button = $('#cmp-lists-run');
      if (button) button.disabled = true;
      try {
        view.listResult = await api('/api/compare/lists', {
          method: 'POST',
          body: {
            left_folder: view.lFolder, left_text: view.lText,
            right_folder: view.rFolder, right_text: view.rText,
          },
        });
        paintLists();
      } catch (error) { toast(error.message, { kind: 'err' }); }
      finally { if (button) button.disabled = false; }
    });
    return () => {};
  }

  $('#org-scope')?.addEventListener('change', (event) => { view.orgScope = event.target.value; });
  $('#org-action')?.addEventListener('change', (event) => { view.action = event.target.value; });
  $('#org-layout')?.addEventListener('change', (event) => { view.layout = event.target.value; });
  $('#org-split')?.addEventListener('input', (event) => { view.splitLimit = event.target.value; });
  $('#org-template')?.addEventListener('input', (event) => { view.template = event.target.value; });
  $('#org-target')?.addEventListener('input', (event) => { view.targetRoot = event.target.value; });
  $('#org-pick')?.addEventListener('click', async () => {
    const folder = await chooseFolder();
    if (folder) {
      view.targetRoot = folder;
      const input = $('#org-target');
      if (input) input.value = folder;
    }
  });
  $('#org-plan')?.addEventListener('click', async () => {
    const ids = [...state.selected];
    if (!view.targetRoot) { toast('请先选择目标根目录', { kind: 'err' }); return; }
    view.planning = true;
    const button = $('#org-plan');
    if (button) { button.disabled = true; button.innerHTML = `${icon('refresh', 'ic spin')}生成中…`; }
    try {
      view.plan = await api('/api/organize/plan', {
        method: 'POST',
        body: {
          scope: view.orgScope === 'auto' ? (ids.length ? 'selected' : 'all') : view.orgScope,
          ids,
          only_analyzed: true,
          action: view.action,
          layout: view.layout,
          split_limit: view.splitLimit ? Number(view.splitLimit) : 0,
          template: view.template,
          target_root: view.targetRoot,
        },
      });
      paintPlan();
    } catch (error) { toast(error.message, { kind: 'err' }); }
    finally { if (button) { button.disabled = false; button.innerHTML = `${icon('folder')}生成分拣计划`; } }
  });
  $('#org-execute')?.addEventListener('click', async () => {
    if (!view.plan) return;
    const ok = await modal({ title: '执行分拣', body: `将按计划处理 ${view.plan.summary?.planned || 0} 个文件到 <code>${esc(view.plan.root)}</code>。确定继续？`, confirmText: '开始执行' });
    if (!ok) return;
    try {
      await api('/api/organize/execute', { method: 'POST', body: { plan: view.plan } });
      toast('分拣任务已开始，进度可在任务列表查看', { kind: 'ok' });
      view.resultJob = null;
      paintPlan();
    } catch (error) { toast(error.message, { kind: 'err' }); }
  });
  const offFinished = on('job-finished', (event) => {
    const job = event.detail;
    if (job?.kind === 'organize') { view.resultJob = job.result || {}; paintPlan(); emit('refresh-request'); }
    if (job?.kind === 'playlist') { toast(`提取完成：${(job.result?.copied || 0) + (job.result?.moved || 0)} 首`, { kind: 'ok' }); }
  });
  return offFinished;
}
