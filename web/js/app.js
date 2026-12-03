// Application shell: boot, routing, chrome, job polling, global shortcuts.
import { state, emit, on } from './store.js';
import { $, $$, api, icon, fmt, toast, parseQuery, navigate, closeDrawer, esc, debounce, modal, ensureClassifyIdle } from './util.js';
import * as dashboard from './views/dashboard.js';
import * as library from './views/library.js';
import * as classify from './views/classify.js';
import * as review from './views/review.js';
import * as manual from './views/manual.js';
import * as playlist from './views/playlist.js';
import * as convert from './views/convert.js';
import * as tools from './views/tools.js';
import * as reports from './views/reports.js';
import * as settings from './views/settings.js';

const VIEWS = { dashboard, library, classify, review, manual, playlist, convert, tools, reports, settings };

const NAV_SECTIONS = [
  {
    label: '总览',
    items: [
      { route: 'dashboard', label: '概览', icon: 'home' },
      { route: 'library', label: '音乐库', icon: 'library', count: 'total' },
    ],
  },
  {
    label: '智能分类',
    items: [
      { route: 'classify', label: '开始分类', icon: 'wand', dot: true },
      { route: 'review', label: '人工审核', icon: 'check', count: 'pending' },
      { route: 'manual', label: '人工分类库', icon: 'tag', count: 'manual' },
    ],
  },
  {
    label: '工具',
    items: [
      { route: 'playlist', label: '歌单与分拣', icon: 'list' },
      { route: 'convert', label: '格式转换', icon: 'swap' },
      { route: 'tools', label: '解码工具', icon: 'shield' },
      { route: 'reports', label: '数据报告', icon: 'chart' },
    ],
  },
  {
    label: '系统',
    items: [{ route: 'settings', label: '设置', icon: 'settings' }],
  },
];

let cleanup = null;
let lastJobStates = new Map();
let lastJobsHash = '';
let pollTimer = 0;
let pollBusy = false;
const THEME_KEY = 'musictool.theme';

// ------------------------------------------------------------------ theme
function currentTheme() {
  return document.documentElement.dataset.theme === 'light' ? 'light' : 'dark';
}

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  try { localStorage.setItem(THEME_KEY, theme); } catch (error) { /* private mode */ }
  const button = $('#theme-toggle');
  if (button) {
    const dark = theme !== 'light';
    button.innerHTML = `<svg class="ic"><use href="#${dark ? 'i-sun' : 'i-moon'}"/></svg>`;
    button.title = dark ? '切换到浅色模式' : '切换到深色模式';
  }
}

function initTheme() {
  const saved = document.documentElement.dataset.theme;
  applyTheme(saved === 'light' ? 'light' : 'dark');
}

// ------------------------------------------------------------------ chrome
function navHtml() {
  return NAV_SECTIONS.map((section) => `
    <div class="nav-label">${esc(section.label)}</div>
    ${section.items.map((item) => {
      const badge = item.count === 'total'
        ? `<em class="nav-count" id="nav-total">${fmt.num(state.boot?.stats?.total || 0)}</em>`
        : item.count === 'pending'
          ? '<em class="nav-count" id="nav-lowconf" style="display:none">0</em>'
          : item.count === 'manual'
            ? '<em class="nav-count" id="nav-manual" style="display:none">0</em>'
            : item.dot ? '<i class="nav-dot" id="nav-running"></i>' : '';
      return `<a class="nav-item" href="#/${item.route}" data-act="nav" data-route="${item.route}">
        ${icon(item.icon)}<span>${esc(item.label)}</span>${badge}</a>`;
    }).join('')}
  `).join('');
}

function paintNav() {
  const root = $('#nav');
  if (!root) return;
  root.innerHTML = navHtml();
  markActive(state.route);
}

function markActive(route) {
  $$('.nav-item').forEach((el) => el.classList.toggle('active', el.dataset.route === route));
}

function paintEngine() {
  const info = state.boot?.engine;
  const chip = $('#engine-chip');
  const name = $('#engine-name');
  const desc = $('#engine-desc');
  const orb = $('#engine-orb');
  if (!info || !chip) return;
  const gpu = info.gpu || {};
  const ready = !!info.available;
  chip.innerHTML = ready
    ? `<span class="chip chip-ok">${icon('cpu')}${esc(info.backend_label || info.backend)}</span>`
    : `<span class="chip chip-warn">${icon('cpu')}引擎未启用</span>`;
  if (name) {
    name.textContent = ready ? `${info.backend_label || info.backend} · ${info.model || ''}` : '尚未安装分析引擎';
  }
  if (desc) {
    desc.textContent = ready
      ? `${info.device === 'cuda' ? 'GPU' : 'CPU'} · ${gpu.name || info.device || ''}`
      : '文件名规则仍可用，安装依赖后解锁音频分析';
  }
  orb?.classList.toggle('warn', !ready);
  chip.title = ready ? `分析引擎已就绪：${info.model}` : (info.hint || '');
}

function paintCounts() {
  const stats = state.boot?.stats || {};
  const total = $('#nav-total');
  if (total) total.textContent = fmt.num(stats.total || 0);
  const pending = $('#nav-lowconf');
  if (pending) {
    const value = Math.max(0, Number(stats.lowconf ?? ((stats.total || 0) - (stats.analyzed || 0))));
    pending.textContent = fmt.num(value);
    pending.style.display = value ? '' : 'none';
  }
  const manual = $('#nav-manual');
  if (manual) {
    const value = Number(stats.manual_entries || 0);
    manual.textContent = fmt.num(value);
    manual.style.display = value ? '' : 'none';
  }
}

function setRunning(running) {
  const dot = $('#nav-running');
  if (dot) dot.classList.toggle('on', running > 0);
  document.title = running > 0 ? `(${running}) MusicTool · 极光音乐工坊` : 'MusicTool · 极光音乐工坊';
}

// -------------------------------------------------------------------- boot
async function loadBoot({ quiet = false } = {}) {
  const data = await api('/api/bootstrap');
  state.boot = data;
  state.settings = data.settings;
  state.stats = data.stats;
  state.engine = data.engine;
  if (state.engine) {
    // engine.ffmpeg may be a raw version string from older servers.
    const ff = state.engine.ffmpeg;
    const ffObj = typeof ff === 'string'
      ? { available: Boolean(ff), version: ff }
      : (ff && typeof ff === 'object' ? { ...ff } : { available: false, version: '' });
    ffObj.available = Boolean(ffObj.available || ffObj.version);
    ffObj.version = (ffObj.version || '').replace(/^ffmpeg version\s*/i, '').split(' Copyright')[0];
    state.engine.ffmpeg = ffObj;
  }
  state.languages = data.languages;
  paintEngine();
  paintCounts();
  if (!quiet) emit('boot', data);
  return data;
}

async function refreshBoot() {
  try {
    await loadBoot({ quiet: true });
    paintEngine();
    paintCounts();
    emit('boot', state.boot);
  } catch (error) {
    console.error(error);
  }
}

// ----------------------------------------------------------------- routing
async function route() {
  const { route: name, params } = parseQuery();
  const view = VIEWS[name] || VIEWS.dashboard;
  state.route = name;
  state.params = params;
  markActive(name);
  if (typeof cleanup === 'function') {
    try { cleanup(); } catch (error) { console.error(error); }
  }
  cleanup = null;
  let host = $('#view');
  if (!host) return;
  // Recreate the view root on every navigation so page-level listeners cannot pile up.
  const fresh = host.cloneNode(false);
  host.replaceWith(fresh);
  host = fresh;
  host.innerHTML = view.render(params);
  $('.main')?.scrollTo({ top: 0 });
  try {
    const result = view.mount?.(host, params);
    if (typeof result === 'function') cleanup = result;
    else if (result && typeof result.then === 'function') cleanup = await result;
  } catch (error) {
    console.error(error);
    toast(error.message, { kind: 'err', title: '页面加载失败' });
  }
}

// -------------------------------------------------------------------- jobs
async function pollJobs() {
  if (pollBusy) return;
  pollBusy = true;
  try {
    const data = await api('/api/jobs');
    const jobs = data.items || [];
    state.jobs = jobs;
    let running = 0;
    let changed = jobs.length !== lastJobStates.size;
    for (const job of jobs) {
      const previous = lastJobStates.get(job.id);
      if (job.status === 'running' || job.status === 'queued') running += 1;
      if (previous !== job.status) changed = true;
      if (previous && previous !== job.status && job.status === 'done') {
        emit('job-finished', job);
        refreshBoot();
        if (state.route === 'library' || state.route === 'reports') {
          emit('data-changed', job);
        }
      }
      if (previous && previous !== job.status && job.status === 'error') {
        toast(job.error || '任务失败', { kind: 'err', title: job.title || '任务失败' });
        refreshBoot();
      }
      lastJobStates.set(job.id, job.status);
    }
    setRunning(running);
    // Only redraw when the visible progress actually changed. Job logs grow every
    // second; hashing them would repaint the whole page for nothing.
    const hash = JSON.stringify(jobs.map((job) => [job.id, job.status, job.done, job.total, job.current, job.message, job.logs?.length]));
    if (changed || hash !== lastJobsHash) {
      lastJobsHash = hash;
      emit('jobs', jobs);
    }
    schedulePoll(running > 0 ? 1200 : 5000);
  } catch (error) {
    schedulePoll(4000);
  } finally {
    pollBusy = false;
  }
}

function schedulePoll(delay) {
  window.clearTimeout(pollTimer);
  pollTimer = window.setTimeout(async () => {
    if (document.hidden) {
      schedulePoll(4000);
      return;
    }
    await pollJobs();
  }, delay);
}

// ----------------------------------------------------------------- handlers
function bridgeCall(method, ...args) {
  if (!window.pywebview?.api?.[method]) {
    toast('该操作只在桌面窗口可用', { kind: 'err' });
    return null;
  }
  return window.pywebview.api[method](...args);
}

async function quitApp() {
  const modelJob = (state.jobs || []).find((job) => job.kind === 'model' && ['queued', 'running'].includes(job.status));
  if (modelJob) {
    const percent = Math.round(Number(modelJob.percent) || 0);
    const defaultBody = `正在下载模型，当前 ${percent}%。<br><br>关闭程序会取消下载并删除未完成的临时文件，下次需要重新下载。<br>建议等下载完成，或点“继续下载”留在应用里。`;
    const leave = await modal({
      title: '模型正在下载',
      body: defaultBody,
      confirmText: '退出并清理未完成文件',
      cancelText: '继续下载',
      danger: true,
    });
    if (!leave) return;
    try {
      await api(`/api/jobs/${encodeURIComponent(modelJob.id)}/cancel`, { method: 'POST', body: {} });
      const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
      for (let i = 0; i < 20; i += 1) {
        await sleep(300);
        const listing = await api('/api/jobs');
        const current = (listing.items || []).find((job) => job.id === modelJob.id);
        if (!current || !['queued', 'running'].includes(current.status)) break;
      }
    } catch (error) { /* closing still proceeds; the server kills the job */ }
  }
  if (window.pywebview?.api?.window) {
    try { window.pywebview.api.window('close'); return; } catch (error) { /* fall through */ }
  }
  const ok = await modal({
    title: '退出 MusicTool？',
    body: '本地服务会一并停止，浏览器里的页面将无法继续使用。下次启动双击「启动.bat」即可。',
    confirmText: '退出应用',
    danger: true,
  });
  if (!ok) return;
  try { await api('/api/app/quit', { method: 'POST' }); } catch (error) { /* server may close first */ }
  document.body.innerHTML = `
    <div style="min-height:100vh;display:grid;place-items:center;background:var(--bg);color:var(--text)">
      <div style="text-align:center">
        <div style="width:64px;height:64px;margin:0 auto 18px;border-radius:20px;display:grid;place-items:center;background:var(--panel);border:1px solid var(--line)">${icon('check')}</div>
        <h2 style="margin:0 0 8px">MusicTool 已退出</h2>
        <p style="color:var(--text-dim);margin:0">本地服务已停止，现在可以关闭这个页面。</p>
      </div>
    </div>`;
}

function bindGlobalEvents() {
  document.addEventListener('click', (event) => {
    const actionEl = event.target.closest('[data-act]');
    if (!actionEl) return;
    const act = actionEl.dataset.act;
    if (act === 'nav') {
      event.preventDefault();
      navigate(actionEl.dataset.route);
      return;
    }
    if (act === 'win') {
      event.preventDefault();
      if (actionEl.dataset.value === 'maximize') {
        bridgeCall('toggle_maximize');
      } else if (actionEl.dataset.value === 'close') {
        quitApp();
      } else {
        bridgeCall('window', actionEl.dataset.value);
      }
      return;
    }
    if (act === 'close-drawer') {
      closeDrawer();
      return;
    }
    if (act === 'quit') {
      event.preventDefault();
      quitApp();
      return;
    }
    if (act === 'copy') {
      event.preventDefault();
      import('./util.js').then(({ copyText }) => copyText(actionEl.dataset.copy || ''));
      return;
    }
    if (act === 'open-path') {
      event.preventDefault();
      const open = window.pywebview?.api?.open_path;
      if (open) open(actionEl.dataset.path);
      else toast('桌面窗口外无法打开资源管理器', { kind: 'err' });
      return;
    }
    if (act === 'open-external') {
      event.preventDefault();
      const open = window.pywebview?.api?.open_external;
      if (open) open(actionEl.dataset.url);
      return;
    }
    if (act === 'scan') {
      event.preventDefault();
      startScan(actionEl.dataset.path || '');
    }
  });

  $('#drawer-backdrop')?.addEventListener('click', closeDrawer);

  document.addEventListener('keydown', (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
      event.preventDefault();
      if (state.route !== 'library') navigate('library');
      setTimeout(() => $('#track-search')?.focus(), 60);
    }
    if (event.key === 'Escape') closeDrawer();
  });

  on('boot', () => { paintEngine(); paintCounts(); });
}

export async function startScan(path = '') {
  if (!(await ensureClassifyIdle('扫描音乐库'))) return;
  try {
    toast('正在启动扫描任务…', { title: '音乐库扫描' });
    const job = await api('/api/library/scan', { method: 'POST', body: path ? { paths: [path] } : {} });
    state.lastJob = job;
    emit('job-started', job);
    schedulePoll(300);
    navigate('classify');
    refreshBoot();
  } catch (error) {
    toast(error.message, { kind: 'err', title: '无法扫描' });
  }
}

on('refresh-request', refreshBoot);

// --------------------------------------------------------------------- init
async function main() {
  initTheme();
  bindGlobalEvents();
  $('#theme-toggle')?.addEventListener('click', () => {
    applyTheme(currentTheme() === 'light' ? 'dark' : 'light');
  });
  document.querySelector('.titlebar-drag')?.addEventListener('dblclick', () => {
    bridgeCall('window', 'maximize');
  });
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) schedulePoll(200);
  });
  try {
    await loadBoot();
  } catch (error) {
    $('#view').innerHTML = `
      <div class="empty" style="min-height:70vh">
        <div class="orb" style="color:var(--rose);background:rgba(251,113,133,.1)">${icon('shield')}</div>
        <h3>无法连接 MusicTool 本地服务</h3>
        <p>${esc(error.message)}<br>请确认启动窗口仍然开着，然后点击重试。</p>
        <button class="btn btn-primary" onclick="location.reload()">${icon('refresh')}重新加载</button>
      </div>`;
    return;
  }
  paintNav();
  paintEngine();
  paintCounts();
  window.addEventListener('hashchange', route);
  await route();
  if (!location.hash) history.replaceState(null, '', '#/dashboard');
  await pollJobs();
  schedulePoll(4000);
}

main();
