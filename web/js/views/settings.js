import { state, on, emit } from '../store.js';
import { $, $$, api, esc, fmt, icon, toast, chooseFolder, addLibraryFolder, removeLibraryFolder, modal, copyText, ensureClassifyIdle } from '../util.js';

const view = {
  saving: false,
  active: 'library',
};

const SECTIONS = [
  ['library', '音乐库', 'library'],
  ['output', '输出与分拣', 'folder'],
  ['model', '模型与识别', 'cpu'],
  ['classify', '分类与阈值', 'wand'],
  ['rules', '语种与规则', 'tag'],
  ['ui', '外观与关于', 'spark'],
];

function sectionNav() {
  return `<div class="card card-pad" style="position:sticky;top:0">
    <div class="nav-label">设置分区</div>
    ${SECTIONS.map(([key, label, iconName]) => `<button class="nav-item ${view.active === key ? 'active' : ''}" data-section="${key}" style="width:100%;margin-bottom:2px">${icon(iconName)}<span>${label}</span></button>`).join('')}
    <div class="hr"></div>
    <div class="row" style="justify-content:space-between"><span class="small muted">签名</span><span class="mono small" style="font-size:10px">${esc(state.boot?.app?.signature || '—')}</span></div>
    <button class="btn btn-primary" id="st-save" style="width:100%;margin-top:12px">${icon('check')}保存设置</button>
    <button class="btn btn-ghost" id="st-reset" style="width:100%;margin-top:6px">${icon('refresh')}恢复默认</button>
  </div>`;
}

function pathsList(settings) {
  const paths = settings.library?.paths || [];
  return `<div class="list" id="path-list">
    ${paths.length ? paths.map((folder) => `<div class="stat-line"><span class="path-pill" style="max-width:78%">${esc(folder)}</span><button class="ghost-btn" data-remove-folder="${esc(folder)}" title="移除">${icon('trash')}</button></div>`).join('') : '<span class="small muted">还没有添加音乐目录。</span>'}
  </div>
  <button class="btn btn-soft btn-sm" id="st-add-folder" style="margin-top:10px">${icon('plus')}选择目录…</button>
  <div class="row" style="margin-top:8px;gap:8px">
    <input class="input" id="st-path-input" placeholder="或直接粘贴路径，如 D:\\Music" style="flex:1" />
    <button class="btn btn-ghost btn-sm" id="st-add-path">${icon('plus')}添加</button>
  </div>`;
}

function switchField(id, checked, label, hint = '') {
  return `<label class="switch"><input type="checkbox" id="${id}" ${checked ? 'checked' : ''} /><i></i><span>${label}${hint ? `<br><small class="muted">${hint}</small>` : ''}</span></label>`;
}

function thresholdSlider(key, label, value, min = 0, max = 1, step = 0.01) {
  return `<div class="field"><label>${label}<span class="slider-val" data-for="${key}">${fmt.pct(value, 0)}</span></label>
    <div class="slider-row"><input type="range" data-threshold="${key}" min="${min}" max="${max}" step="${step}" value="${value}" /><span class="mono small">${Number(value).toFixed(2)}</span></div></div>`;
}

function librarySection(settings) {
  return `<div class="card card-pad">
    <div class="card-title">${icon('library')}音乐库目录</div>
    <div class="card-sub">扫描时只读取元数据，不改动原文件。支持子目录递归。</div>
    <div style="margin-top:12px">${pathsList(settings)}</div>
    <div class="form-grid" style="margin-top:16px">
      <div class="field">${switchField('st-recursive', settings.library?.recursive !== false, '递归扫描子目录')}</div>
      <div class="field"><label>扫描扩展名</label><input class="input" id="st-extensions" value="${esc((settings.library?.extensions || []).join(', '))}" /><span class="hint">逗号分隔，留空使用内置列表</span></div>
    </div>
    <div class="row" style="justify-content:flex-end"><button class="btn btn-soft" id="st-scan" data-act="scan">${icon('refresh')}立即扫描音乐库</button></div>
  </div>`;
}

function outputSection(settings) {
  const output = settings.output || {};
  const layouts = state.boot?.layouts || {};
  return `<div class="card card-pad">
    <div class="card-title">${icon('folder')}输出与分拣</div>
    <div class="card-sub">歌单工具中的分拣计划默认使用这些值。</div>
    <div class="form-grid" style="margin-top:12px">
      <div class="field full"><label>默认输出根目录</label><div class="row"><input class="input" id="st-output-root" style="flex:1;min-width:0" value="${esc(output.root || '')}" placeholder="留空使用 %APPDATA%\\MusicTool\\library" /><button class="btn btn-soft" id="st-output-pick">${icon('folder')}选择</button></div><span class="hint">分拣/导出默认写到这里；留空时由程序自动选择</span></div>
      <div class="field"><label>目录结构</label><select class="select" id="st-layout">${Object.entries(layouts).map(([key, meta]) => `<option value="${key}" ${output.layout === key ? 'selected' : ''}>${esc(meta.label || key)}</option>`).join('')}</select></div>
      <div class="field"><label>默认动作</label><select class="select" id="st-action">
        <option value="copy" ${output.action === 'copy' ? 'selected' : ''}>复制</option>
        <option value="move" ${output.action === 'move' ? 'selected' : ''}>移动</option>
      </select></div>
      <div class="field"><label>每批数量</label><input class="input" id="st-split" type="number" min="0" value="${esc(output.split_limit || 0)}" /><span class="hint">0 表示不分批</span></div>
      <div class="field"><label>文件名模板</label><input class="input" id="st-template" value="${esc(output.filename_template || '{artist} - {title}')}" /><span class="hint">{artist} {title} {language} {lang} {album}</span></div>
    </div>
  </div>`;
}

function modelSection(settings) {
  const model = settings.model || {};
  const engine = state.engine || {};
  const catalog = state.boot?.model_catalog || [];
  const current = catalog.find((item) => item.name === (model.name || 'small'));
  return `<div class="card card-pad">
    <div class="row" style="justify-content:space-between"><div class="card-title">${icon('cpu')}模型与识别</div>${engine.available ? '<span class="chip chip-ok">引擎就绪</span>' : '<span class="chip chip-warn">未安装识别依赖</span>'}</div>
    <div class="card-sub">${engine.available ? `当前：${esc(engine.backend_label)} · ${esc(engine.device === 'cuda' ? 'GPU' : engine.device || '')}` : '安装 openai-whisper 或 faster-whisper 后可使用音频语种检测；未安装时仍可正常使用文件名规则、诊断与分拣。'}</div>
    <div class="form-grid" style="margin-top:12px">
      <div class="field"><label>识别后端</label><select class="select" id="st-backend">
        <option value="auto" ${model.backend === 'auto' ? 'selected' : ''}>自动（优先 openai-whisper）</option>
        <option value="whisper" ${model.backend === 'whisper' ? 'selected' : ''}>openai-whisper</option>
        <option value="faster-whisper" ${model.backend === 'faster-whisper' ? 'selected' : ''}>faster-whisper（更快）</option>
      </select></div>
      <div class="field"><label>模型大小</label><select class="select" id="st-model-name">
        ${catalog.map((item) => `<option value="${item.name}" ${model.name === item.name ? 'selected' : ''}>${esc(item.label)}${item.downloaded ? ' · 已缓存' : ` · 需下载 ~${item.size_mb}MB`}</option>`).join('')}
      </select><span class="hint">6GB 显存推荐 small / medium；未下载的模型会在开始分类时提示</span></div>
      <div class="field"><label>计算设备</label><select class="select" id="st-device">
        <option value="auto" ${model.device === 'auto' ? 'selected' : ''}>自动</option>
        <option value="cuda" ${model.device === 'cuda' ? 'selected' : ''}>GPU (CUDA)</option>
        <option value="cpu" ${model.device === 'cpu' ? 'selected' : ''}>CPU</option>
      </select></div>
      <div class="field"><label>模型目录</label><div class="row"><input class="input" id="st-models-dir" value="${esc(model.models_dir || '')}" placeholder="默认 ~/.cache/whisper" /><button class="btn btn-soft" id="st-models-pick">${icon('folder')}</button></div></div>
    </div>
    <div class="inset" style="margin-top:12px">
      <div class="stat-line"><span>当前模型</span><strong>${current ? `${esc(current.name)} · ${current.downloaded ? '已缓存' : '未下载'}` : '—'}</strong></div>
      <div class="stat-line"><span>已缓存模型</span><strong>${engine.models?.length ? esc(engine.models.join(' / ')) : '无'}</strong></div>
      <div class="stat-line"><span>显卡</span><strong>${engine.gpu?.available ? `${esc(engine.gpu.name)} · ${esc(engine.gpu.memory)}` : '未检测到'}</strong></div>
      <div class="stat-line"><span>FFmpeg</span><strong>${engine.ffmpeg?.available ? esc(engine.ffmpeg.version || '可用') : '未找到'}</strong></div>
    </div>
    ${current && !current.downloaded ? `<div class="inset" style="margin-top:10px;border-color:rgba(251,191,36,.3)"><div class="row" style="flex-wrap:wrap"><span class="small">模型 <b>${esc(current.name)}</b> 尚未下载，约 ${current.size_mb} MB。</span><div class="spacer"></div><button class="btn btn-primary btn-sm" id="st-model-download">${icon('download')}下载此模型</button></div></div>` : ''}
    ${engine.available ? '' : `<div class="inset" style="margin-top:10px;border-color:rgba(251,191,36,.25)"><p class="small muted" style="margin:0 0 8px">在项目目录执行：</p><div class="row"><code class="mono small" style="flex:1">pip install -r requirements-ml.txt</code><button class="btn btn-soft btn-sm" data-act="copy" data-copy="pip install -r requirements-ml.txt">${icon('copy')}复制</button></div></div>`}
  </div>`;
}

function classifySection(settings) {
  const classify = settings.classify || {};
  const thresholds = classify.thresholds || {};
  const langNames = state.boot?.languages || {};
  return `<div class="card card-pad">
    <div class="card-title">${icon('wand')}分类行为</div>
    <div class="card-sub">默认模式与采样参数。修改阈值后会自动生成新的分类签名。</div>
    <div class="form-grid" style="margin-top:12px">
      <div class="field"><label>默认模式</label><select class="select" id="st-mode">
        ${Object.entries(state.boot?.modes || {}).map(([key, meta]) => `<option value="${key}" ${classify.mode === key ? 'selected' : ''}>${esc(meta.label)}</option>`).join('')}
      </select></div>
      <div class="field"><label>默认预设</label><select class="select" id="st-preset">
        ${Object.keys(state.boot?.presets || { balanced: 1 }).map((key) => `<option value="${key}" ${classify.preset === key ? 'selected' : ''}>${esc(key)}</option>`).join('')}
      </select></div>
      <div class="field"><label>窗口长度（秒）</label><input class="input" id="st-window" type="number" min="5" max="120" value="${esc(classify.window_seconds || 30)}" /></div>
      <div class="field"><label>标准模式窗口数</label><input class="input" id="st-windows" type="number" min="1" max="30" value="${esc(classify.max_windows || 4)}" /><span class="hint">按设置执行，不再强制截断</span></div>
      <div class="field"><label>严格模式窗口数</label><input class="input" id="st-windows-strict" type="number" min="1" max="30" value="${esc(classify.max_windows_strict || 6)}" /></div>
      <div class="field"><label>深度模式窗口数</label><input class="input" id="st-windows-deep" type="number" min="1" max="60" value="${esc(classify.max_windows_deep || 10)}" /></div>
      <div class="field"><label>静音阈值</label><input class="input" id="st-energy" type="number" min="0" max="0.5" step="0.001" value="${esc(classify.energy_threshold ?? 0.005)}" /></div>
      <div class="field"><label>有效片段占比</label><input class="input" id="st-active" type="number" min="0" max="1" step="0.01" value="${esc(classify.active_ratio_min ?? 0.15)}" /></div>
      <div class="field"><label>转录校验</label>${switchField('st-transcribe', classify.transcribe_check !== false, '对低置信度片段做转录')}</div>
      <div class="field"><label>重复分析</label>${switchField('st-skip', classify.skip_analyzed !== false, '默认跳过同签名已分析曲目')}</div>
      <div class="field"><label>纯音乐</label>${switchField('st-recheck', Boolean(classify.recheck_instrumental), '默认复核已判为纯音乐的曲目')}</div>
    </div>
    <div class="hr"></div>
    <div class="card-title" style="font-size:13px">判定阈值</div>
    <div class="grid grid-2" style="margin-top:8px">
      ${thresholdSlider('instrumental', '纯音乐判定', thresholds.instrumental ?? 0.55)}
      ${thresholdSlider('language_confidence', '语种最低置信度', thresholds.language_confidence ?? 0.50)}
      ${thresholdSlider('agreement', '窗口一致率', thresholds.agreement ?? 0.50)}
      ${thresholdSlider('margin', '主次语言差距', thresholds.margin ?? 0.06)}
      ${thresholdSlider('vocal_no_speech', '有人声的语音概率上限', thresholds.vocal_no_speech ?? 0.60)}
      ${thresholdSlider('blacklist_trust', '黑名单可信度', thresholds.blacklist_trust ?? 0.80)}
    </div>
  </div>`;
}

function rulesSection(settings) {
  const classify = settings.classify || {};
  const languages = state.boot?.languages || {};
  const main = classify.main_langs || ['zh', 'ja', 'ko', 'en'];
  const blacklist = (classify.blacklist || []).join(', ');
  const other = (classify.other_langs || []).join(', ');
  const whitelist = (classify.whitelist || []).join('\n');
  const fuzzy = (classify.fuzzy_keywords || []).join(', ');
  const instrumental = (classify.instrumental_keywords || []).join(', ');
  const mainOptions = ['zh', 'ja', 'ko', 'en'];
  return `<div class="card card-pad">
    <div class="card-title">${icon('tag')}语种与规则</div>
    <div class="card-sub">规则先于音频分析，命中白名单或明确文字特征时可以直接定论。</div>
    <div style="margin-top:12px">
      <label class="small muted">主要判定语种</label>
      <div class="filter-chips" style="margin-top:8px">${mainOptions.map((code) => `<button class="chip ${main.includes(code) ? 'chip-ok' : 'chip-ghost'}" data-main-lang="${code}">${esc(languages[code] || code)}</button>`).join('')}</div>
      <input type="hidden" id="st-main-langs" value="${esc(main.join(','))}" />
    </div>
    <div class="form-grid" style="margin-top:14px">
      <div class="field"><label>其他语种</label><input class="input" id="st-other-langs" value="${esc(other)}" /><span class="hint">映射为“其他语种”，逗号分隔</span></div>
      <div class="field"><label>惩罚语种（黑名单）</label><input class="input" id="st-blacklist" value="${esc(blacklist)}" /><span class="hint">模型容易误判的小语种</span></div>
      <div class="field full"><label>纯音乐关键词</label><input class="input" id="st-instrumental-words" value="${esc(instrumental)}" /><span class="hint">文件名 / 标题命中即判为纯音乐</span></div>
      <div class="field full"><label>模糊白名单关键词</label><input class="input" id="st-fuzzy" value="${esc(fuzzy)}" /><span class="hint">包含即视为中文，例如红歌、军歌</span></div>
    </div>
    <details style="margin-top:12px"><summary class="small muted" style="cursor:pointer">精确白名单（${(classify.whitelist || []).length} 首）</summary>
      <textarea class="input" id="st-whitelist" rows="8" style="margin-top:8px">${esc(whitelist)}</textarea>
      <span class="hint">每行一首，标题或文件名完全匹配时置信度最高。</span>
    </details>
  </div>`;
}

function uiSection(settings) {
  const ui = settings.ui || {};
  const app = state.boot?.app || {};
  return `<div class="card card-pad">
    <div class="card-title">${icon('spark')}外观与关于</div>
    <div class="form-grid" style="margin-top:12px">
      <div class="field"><label>主题</label><select class="select" id="st-theme">
        <option value="aurora" ${ui.theme === 'aurora' ? 'selected' : ''}>极光玻璃（默认）</option>
      </select><span class="hint">后续版本会加入更多主题</span></div>
      <div class="field"><label>动效</label>${switchField('st-motion', !ui.reduce_motion, '启用背景光晕与过渡动画')}</div>
      <div class="field full"><label>设置文件</label><div class="row"><input class="input" readonly value="${esc(app.settings_path || '')}" /><button class="btn btn-soft" data-act="copy" data-copy="${esc(app.settings_path || '')}">${icon('copy')}复制</button></div></div>
      <div class="field full"><label>数据库</label><div class="row"><input class="input" readonly value="${esc(app.database || '')}" /><button class="btn btn-soft" data-act="copy" data-copy="${esc(app.database || '')}">${icon('copy')}复制</button></div></div>
    </div>
    <div class="inset" style="margin-top:12px">
      <div class="row"><strong>MusicTool ${esc(app.version || '')}</strong><span class="chip chip-ghost">重构版</span></div>
      <p class="small muted" style="margin:6px 0 0">本地优先的音乐语种分类与整理工具。所有音频分析都在本机完成，不上传任何文件。原项目：<a href="https://github.com/ClarisSuzlyn/MusicTool" data-act="open-external" data-url="https://github.com/ClarisSuzlyn/MusicTool">ClarisSuzlyn/MusicTool</a></p>
    </div>
  </div>`;
}

export function render(params = {}) {
  if (params.section && SECTIONS.some(([key]) => key === params.section)) view.active = params.section;
  const settings = state.settings || {};
  const map = { library: librarySection, output: outputSection, model: modelSection, classify: classifySection, rules: rulesSection, ui: uiSection };
  const body = map[view.active]?.(settings) || '';
  return `<div class="page-head">
    <div><h1>设置</h1><p>调整目录、模型、阈值与规则。保存后立即生效，并在下一次分类时生成新签名。</p></div>
  </div>
  <div class="settings-tabs" role="tablist">
    ${SECTIONS.map(([key, label, iconName]) => `<button class="settings-tab ${view.active === key ? 'on' : ''}" data-section="${key}" role="tab">${icon(iconName)}<span>${label}</span></button>`).join('')}
  </div>
  <div class="settings-bar">
    <span class="small muted">签名 <span class="mono" style="font-size:10px">${esc(state.boot?.app?.signature || '—')}</span></span>
    <div class="row" style="gap:8px">
      <button class="btn btn-ghost btn-sm" id="st-reset">${icon('refresh')}恢复默认</button>
      <button class="btn btn-primary btn-sm" id="st-save">${icon('check')}保存设置</button>
    </div>
  </div>
  <div id="st-section" class="settings-section">${body}</div>`;
}

function updateThresholdLabel(input) {
  const key = input.dataset.threshold;
  const label = document.querySelector(`.slider-val[data-for="${key}"]`);
  if (label) label.textContent = fmt.pct(Number(input.value), 0);
  const holder = input.parentElement?.querySelector('.mono');
  if (holder) holder.textContent = Number(input.value).toFixed(2);
}

async function collect() {
  const settings = JSON.parse(JSON.stringify(state.settings || {}));
  const value = (id) => $(id)?.value ?? '';
  if (view.active === 'library') {
    settings.library = settings.library || {};
    settings.library.recursive = Boolean($('#st-recursive')?.checked);
    const extensions = value('#st-extensions').split(',').map((item) => item.trim()).filter(Boolean);
    settings.library.extensions = extensions;
  }
  if (view.active === 'output') {
    settings.output = settings.output || {};
    settings.output.root = value('#st-output-root').trim();
    settings.output.layout = value('#st-layout');
    settings.output.action = value('#st-action');
    settings.output.split_limit = Number(value('#st-split') || 0);
    settings.output.filename_template = value('#st-template').trim();
  }
  if (view.active === 'model') {
    settings.model = settings.model || {};
    settings.model.backend = value('#st-backend');
    settings.model.name = value('#st-model-name');
    settings.model.device = value('#st-device');
    settings.model.models_dir = value('#st-models-dir').trim();
  }
  if (view.active === 'classify') {
    settings.classify = settings.classify || {};
    settings.classify.mode = value('#st-mode');
    settings.classify.preset = value('#st-preset');
    settings.classify.window_seconds = Number(value('#st-window') || 30);
    settings.classify.max_windows = Number(value('#st-windows') || 4);
    settings.classify.max_windows_strict = Number(value('#st-windows-strict') || 6);
    settings.classify.max_windows_deep = Number(value('#st-windows-deep') || 10);
    settings.classify.energy_threshold = Number(value('#st-energy') || 0.005);
    settings.classify.active_ratio_min = Number(value('#st-active') || 0.15);
    settings.classify.transcribe_check = Boolean($('#st-transcribe')?.checked);
    settings.classify.skip_analyzed = Boolean($('#st-skip')?.checked);
    settings.classify.recheck_instrumental = Boolean($('#st-recheck')?.checked);
    settings.classify.thresholds = settings.classify.thresholds || {};
    $$('[data-threshold]').forEach((input) => { settings.classify.thresholds[input.dataset.threshold] = Number(input.value); });
  }
  if (view.active === 'rules') {
    settings.classify = settings.classify || {};
    settings.classify.main_langs = (value('#st-main-langs') || 'zh,ja,ko,en').split(',').filter(Boolean);
    settings.classify.other_langs = value('#st-other-langs').split(',').map((item) => item.trim()).filter(Boolean);
    settings.classify.blacklist = value('#st-blacklist').split(',').map((item) => item.trim()).filter(Boolean);
    settings.classify.instrumental_keywords = value('#st-instrumental-words').split(',').map((item) => item.trim()).filter(Boolean);
    settings.classify.fuzzy_keywords = value('#st-fuzzy').split(',').map((item) => item.trim()).filter(Boolean);
    settings.classify.whitelist = value('#st-whitelist').split('\n').map((item) => item.trim()).filter(Boolean);
  }
  if (view.active === 'ui') {
    settings.ui = settings.ui || {};
    settings.ui.theme = value('#st-theme');
    settings.ui.reduce_motion = !$('#st-motion')?.checked;
  }
  return settings;
}

export async function mount() {
  const host = $('#view');

  const rerender = async () => {
    host.innerHTML = render();
    await mount();
  };

  // 用 onclick 覆盖而不是 addEventListener：rerender() 会再次 mount，
  // 追加监听会导致一次点击弹出多个目录对话框。
  host.onclick = async (event) => {
    const section = event.target.closest('[data-section]');
    if (section) { view.active = section.dataset.section; await rerender(); return; }

    const mainLang = event.target.closest('[data-main-lang]');
    if (mainLang) {
      const input = $('#st-main-langs');
      if (!input) return;
      const current = new Set((input.value || '').split(',').filter(Boolean));
      const code = mainLang.dataset.mainLang;
      if (current.has(code)) current.delete(code); else current.add(code);
      if (!current.size) { toast('至少保留一个主要语种', { kind: 'err' }); return; }
      input.value = [...current].join(',');
      mainLang.classList.toggle('chip-ok', current.has(code));
      mainLang.classList.toggle('chip-ghost', !current.has(code));
      return;
    }

    const remove = event.target.closest('[data-remove-folder]');
    if (remove) {
      try {
        const result = await removeLibraryFolder(remove.dataset.removeFolder);
        state.settings.library.paths = result.paths || [];
        await rerender();
        emit('refresh-request');
      } catch (error) { toast(error.message, { kind: 'err' }); }
      return;
    }
    if (event.target.closest('#st-add-folder')) {
      const folder = await chooseFolder();
      if (!folder) return;
      try {
        const result = await addLibraryFolder(folder);
        state.settings.library.paths = result.paths || [];
        toast('目录已添加，正在扫描音乐库', { kind: 'ok' });
        try { await api('/api/library/scan', { method: 'POST', body: {} }); } catch (error) { /* 已有扫描任务时忽略 */ }
        await rerender();
        emit('refresh-request');
      } catch (error) { toast(error.message, { kind: 'err' }); }
      return;
    }
    if (event.target.closest('#st-add-path')) {
      const input = $('#st-path-input');
      const folder = input?.value.trim();
      if (!folder) { toast('先粘贴一个文件夹路径', { kind: 'err' }); return; }
      try {
        const result = await addLibraryFolder(folder);
        state.settings.library.paths = result.paths || [];
        toast('目录已添加，正在扫描音乐库', { kind: 'ok' });
        try { await api('/api/library/scan', { method: 'POST', body: {} }); } catch (error) { /* 已有扫描任务时忽略 */ }
        await rerender();
        emit('refresh-request');
      } catch (error) { toast(error.message, { kind: 'err' }); }
      return;
    }
    if (event.target.closest('#st-output-pick')) {
      const folder = await chooseFolder();
      if (folder) { const input = $('#st-output-root'); if (input) input.value = folder; }
      return;
    }
    if (event.target.closest('#st-model-download')) {
      const select = $('#st-model-name');
      const name = select?.value || state.settings?.model?.name || 'small';
      const meta = (state.boot?.model_catalog || []).find((item) => item.name === name);
      const ok = await modal({
        title: `下载模型 ${name}`,
        body: `该模型尚未缓存，将下载约 ${meta?.size_mb || '?'} MB 到模型目录。下载期间可以继续使用其他功能，完成后状态会自动更新。`,
        confirmText: '开始下载',
      });
      if (!ok) return;
      try {
        const job = await api('/api/models/download', { method: 'POST', body: { name } });
        toast(`已开始下载 ${name}（任务 ${job.id}）`, { kind: 'ok', title: '模型下载' });
      } catch (error) { toast(error.message, { kind: 'err' }); }
      return;
    }
    if (event.target.closest('#st-models-pick')) {
      const folder = await chooseFolder();
      if (folder) { const input = $('#st-models-dir'); if (input) input.value = folder; }
      return;
    }
    if (event.target.closest('#st-save')) await save();
    if (event.target.closest('#st-reset')) {
      if (!(await ensureClassifyIdle('恢复默认设置'))) return;
      const ok = await modal({ title: '恢复默认设置', body: '目录、输出、模型、阈值与规则都会恢复默认值。曲库与人工修正不会被删除。确定继续？', confirmText: '恢复默认', danger: true });
      if (!ok) return;
      try {
        const result = await api('/api/settings/reset', { method: 'POST', body: {} });
        state.settings = result.settings;
        toast('已恢复默认设置', { kind: 'ok' });
        await rerender();
        emit('refresh-request');
      } catch (error) { toast(error.message, { kind: 'err' }); }
    }
  };

  async function save() {
    if (view.saving) return;
    if (!(await ensureClassifyIdle('保存设置'))) return;
    view.saving = true;
    const button = $('#st-save');
    if (button) { button.disabled = true; button.innerHTML = `${icon('refresh', 'ic spin')}保存中…`; }
    try {
      const settings = await collect();
      const result = await api('/api/settings', { method: 'POST', body: settings });
      state.settings = result.settings || settings;
      state.boot = state.boot || {};
      state.boot.settings = state.settings;
      state.boot.app = { ...(state.boot.app || {}), signature: result.signature };
      toast('设置已保存，新签名已生效', { kind: 'ok', title: '保存成功' });
      const chosen = state.settings?.model?.name;
      const meta = (state.boot.model_catalog || []).find((item) => item.name === chosen);
      if (meta && !meta.downloaded && state.engine?.available) {
        const ok = await modal({
          title: `模型 ${chosen} 尚未下载`,
          body: `当前选择的是 <b>${esc(chosen)}</b>，本机还没有缓存，约 ${meta.size_mb} MB。现在下载吗？不下载则开始分类时会失败。`,
          confirmText: '立即下载',
          cancelText: '稍后再说',
        });
        if (ok) {
          try {
            await api('/api/models/download', { method: 'POST', body: { name: chosen } });
            toast('模型下载任务已加入队列', { kind: 'ok', title: '开始下载' });
          } catch (error) { toast(error.message, { kind: 'err' }); }
        }
      }
      emit('refresh-request');
      if (view.active === 'ui' || view.active === 'model') await rerender();
    } catch (error) { toast(error.message, { kind: 'err', title: '保存失败' }); }
    finally {
      view.saving = false;
      if (button) { button.disabled = false; button.innerHTML = `${icon('check')}保存设置`; }
    }
  }

  $$('[data-threshold]').forEach((input) => input.addEventListener('input', () => updateThresholdLabel(input)));
  $('#st-model-name')?.addEventListener('change', async (event) => {
    state.settings.model = state.settings.model || {};
    state.settings.model.name = event.target.value;
    await rerender();
  });

  const off = on('refresh-request', () => {});
  return () => off();
}


