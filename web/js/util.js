// Small UI toolkit: DOM helpers, formatting, API client, toasts, modals.
import { state } from './store.js';

export const $ = (selector, root = document) => root.querySelector(selector);
export const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

const ENTITIES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
export const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (char) => ENTITIES[char]);

export const icon = (name, cls = 'ic') => `<svg class="${cls}" aria-hidden="true"><use href="#i-${name}"></use></svg>`;

export const fmt = {
  num(value) {
    const n = Number(value) || 0;
    return n.toLocaleString('zh-CN');
  },
  pct(value, digits = 0) {
    const n = Number(value) || 0;
    return `${(n * 100).toFixed(digits)}%`;
  },
  dur(seconds) {
    const total = Math.round(Number(seconds) || 0);
    if (!total) return '—';
    const h = Math.floor(total / 3600);
    const m = Math.floor((total % 3600) / 60);
    const s = total % 60;
    return h ? `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}` : `${m}:${String(s).padStart(2, '0')}`;
  },
  bytes(value) {
    const n = Number(value) || 0;
    if (n < 1024) return `${n} B`;
    const units = ['KB', 'MB', 'GB', 'TB'];
    let v = n / 1024;
    let i = 0;
    while (v >= 1024 && i < units.length - 1) { v /= 1024; i += 1; }
    return `${v >= 100 ? v.toFixed(0) : v.toFixed(1)} ${units[i]}`;
  },
  date(ts) {
    const seconds = Number(ts) || 0;
    if (!seconds) return '—';
    const d = new Date(seconds * 1000);
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
  },
  ago(ts) {
    const seconds = Number(ts) || 0;
    if (!seconds) return '从未';
    const diff = Date.now() / 1000 - seconds;
    if (diff < 60) return '刚刚';
    if (diff < 3600) return `${Math.floor(diff / 60)} 分钟前`;
    if (diff < 86400) return `${Math.floor(diff / 3600)} 小时前`;
    if (diff < 86400 * 30) return `${Math.floor(diff / 86400)} 天前`;
    return fmt.date(seconds).slice(0, 10);
  },
  hours(seconds) {
    const h = (Number(seconds) || 0) / 3600;
    return h >= 100 ? `${h.toFixed(0)}` : h.toFixed(1);
  },
};

export const LANGS = {
  zh: '中文', ja: '日语', ko: '韩语', en: '英语',
  other: '其他语种', instrumental: '纯音乐', unknown: '未识别',
};

export const langLabel = (code) => LANGS[code] || state.boot?.languages?.[code] || code || '未识别';
export const langBadge = (code) => `<span class="lang-badge" data-lang="${esc(code || 'unknown')}">${esc(langLabel(code))}</span>`;
export const langDot = (code) => `<span class="lang-dot" style="background:var(--${code === 'zh' ? 'pink' : 'cyan'})"></span>`;

const LANG_COLORS = { zh: '#ff9e7a', ja: '#ff8fb1', ko: '#b79bff', en: '#6ee7ff', other: '#5eead4', instrumental: '#fbbf24', unknown: '#8b96b2' };
export const langColor = (code) => LANG_COLORS[code] || '#8b96b2';

export function meter(value, { low = 0.55 } = {}) {
  const v = Math.max(0, Math.min(1, Number(value) || 0));
  return `<div class="meter"><div class="bar"><i class="${v < low ? 'low' : ''}" style="width:${(v * 100).toFixed(1)}%"></i></div><span>${(v * 100).toFixed(0)}%</span></div>`;
}

export function coverHtml(track, cls = 'mini-cover') {
  if (track?.has_cover) {
    return `<span class="${cls}" style="display:grid;place-items:center;overflow:hidden"><img src="/api/cover/${encodeURIComponent(track.id)}?v=${Math.round(Number(track.mtime) || 0)}" alt="" loading="lazy" style="width:100%;height:100%;object-fit:cover" onerror="this.remove()"></span>`;
  }
  return `<span class="${cls}" style="display:grid;place-items:center;color:var(--text-mute)">${icon('music')}</span>`;
}

export function emptyState(iconName, title, text, action = '') {
  return `<div class="empty"><div class="orb">${icon(iconName)}</div><h3>${esc(title)}</h3><p>${esc(text)}</p>${action}</div>`;
}

export function debounce(fn, ms = 260) {
  let timer = 0;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), ms);
  };
}

export async function api(path, { method = 'GET', body } = {}) {
  const base = window.__MUSICTOOL_BASE__ || '';
  const options = { method, headers: {} };
  if (body !== undefined) {
    options.headers['Content-Type'] = 'application/json';
    options.body = JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch(`${base}${path}`, options);
  } catch (error) {
    throw new Error(`无法连接本地服务：${error.message}`);
  }
  const text = await response.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = null; }
  if (!response.ok) {
    if (/Unsupported method|Error response/i.test(text)) {
      throw new Error(`请求发到了静态文件服务器（不是 MusicTool 后端）。\n页面来源：${location.origin}\n请求地址：${base}${path}\n请关闭所有 MusicTool 窗口/残留 python.exe 后重新启动。`);
    }
    const message = (data && (data.error || data.message)) || text || `请求失败（${response.status}）`;
    throw new Error(String(message).replace(/^Exception:\s*/, ''));
  }
  return data;
}

export function toast(message, { title = '', kind = '' } = {}) {
  const host = $('#toasts');
  if (!host) return;
  const el = document.createElement('div');
  el.className = `toast ${kind}`;
  const iconName = kind === 'err' ? 'shield' : kind === 'ok' ? 'check' : 'spark';
  el.innerHTML = `${icon(iconName)}<div style="min-width:0"><strong>${esc(title || (kind === 'err' ? '出错了' : kind === 'ok' ? '完成' : '提示'))}</strong><span>${esc(message)}</span></div>`;
  host.appendChild(el);
  setTimeout(() => {
    el.style.transition = 'opacity .25s, transform .25s';
    el.style.opacity = '0';
    el.style.transform = 'translateY(6px)';
    setTimeout(() => el.remove(), 260);
  }, 3600);
}

export function modal({ title, body = '', confirmText = '确定', cancelText = '取消', danger = false, hideCancel = false }) {
  return new Promise((resolve) => {
    const root = $('#modal-root');
    root.innerHTML = `
      <div class="modal-backdrop">
        <div class="modal" role="dialog" aria-modal="true">
          <h3>${esc(title)}</h3>
          <p>${body}</p>
          <div class="modal-actions">
            ${hideCancel ? '' : `<button class="btn btn-ghost" data-modal="cancel">${esc(cancelText)}</button>`}
            <button class="btn ${danger ? 'btn-danger' : 'btn-primary'}" data-modal="ok">${esc(confirmText)}</button>
          </div>
        </div>
      </div>`;
    const close = (value) => {
      root.innerHTML = '';
      document.removeEventListener('keydown', onKey);
      resolve(value);
    };
    const onKey = (event) => {
      if (event.key === 'Escape') close(false);
      if (event.key === 'Enter') close(true);
    };
    root.querySelector('[data-modal="ok"]').onclick = () => close(true);
    const cancel = root.querySelector('[data-modal="cancel"]');
    if (cancel) cancel.onclick = () => close(false);
    root.querySelector('.modal-backdrop').addEventListener('mousedown', (event) => {
      if (event.target.classList.contains('modal-backdrop')) close(false);
    });
    document.addEventListener('keydown', onKey);
  });
}

export async function confirmDanger(title, body, confirmText = '确认执行') {
  return modal({ title, body, confirmText, danger: true });
}

export function statusChip(status) {
  const map = {
    queued: ['chip-ghost', '排队中'], running: ['chip-warn', '运行中'],
    done: ['chip-ok', '已完成'], cancelled: ['chip', '已取消'], error: ['chip-bad', '失败'],
  };
  const [cls, label] = map[status] || ['chip', status || '未知'];
  return `<span class="chip ${cls}">${esc(label)}</span>`;
}

export function sourceLabel(source) {
  return ({ name: '文件名', audio: '音频分析', manual: '人工', whitelist: '白名单', instrumental: '标记', 'manual-library': '人工库' })[source] || source || '—';
}

export function jobSummary(job) {
  if (!job) return '';
  if (job.status === 'running' || job.status === 'queued') {
    return `${job.done}/${job.total || '?'}${job.current ? ` · ${job.current}` : ''}`;
  }
  return job.message || statusChip(job.status);
}

export function parseQuery() {
  const hash = location.hash.replace(/^#\/?/, '');
  const [path, query = ''] = hash.split('?');
  const params = {};
  for (const [key, value] of new URLSearchParams(query)) params[key] = value;
  return { route: path || 'dashboard', params };
}

export function navigate(route, params = {}) {
  const query = new URLSearchParams(params).toString();
  location.hash = `#/${route}${query ? `?${query}` : ''}`;
}

export function copyText(text) {
  navigator.clipboard?.writeText(text).then(
    () => toast('已复制到剪贴板', { kind: 'ok', title: '复制成功' }),
    () => toast('浏览器拒绝了剪贴板访问', { kind: 'err' }),
  );
}

export async function chooseFolder() {
  const bridge = window.pywebview?.api;
  if (bridge?.pick_folder) {
    try {
      const result = await bridge.pick_folder();
      if (result?.path) return result.path;
      return '';
    } catch (error) {
      toast(error.message || String(error), { kind: 'err' });
      return '';
    }
  }
  try {
    const result = await api('/api/library/pick', { method: 'POST', body: {} });
    if (result?.path) return result.path;
    return await promptFolderPath();
  } catch (error) {
    toast(error.message, { kind: 'err' });
    return '';
  }
}

export async function addLibraryFolder(path) {
  const bridge = window.pywebview?.api;
  if (bridge?.add_folder) return bridge.add_folder(path);
  return api('/api/library/folders', { method: 'POST', body: { action: 'add', path } });
}

export async function removeLibraryFolder(path) {
  const bridge = window.pywebview?.api;
  if (bridge?.remove_folder) return bridge.remove_folder(path);
  return api('/api/library/folders', { method: 'POST', body: { action: 'remove', path } });
}

export function promptFolderPath() {
  return new Promise((resolve) => {
    const root = $('#modal-root');
    root.innerHTML = `
      <div class="modal-backdrop">
        <div class="modal" role="dialog" aria-modal="true">
          <h3>手动输入文件夹路径</h3>
          <p class="small muted">浏览器安全限制不允许网页直接读取本地路径。如果系统对话框没有弹出，可以把文件夹路径粘贴到这里，例如 <span class="mono">D:\\Music</span>。</p>
          <div class="field"><input class="input" id="manual-folder-path" placeholder="D:\\Music\\我的歌单" autocomplete="off" /></div>
          <div class="modal-actions">
            <button class="btn btn-ghost" data-modal="cancel">取消</button>
            <button class="btn btn-primary" data-modal="ok">添加此路径</button>
          </div>
        </div>
      </div>`;
    const input = root.querySelector('#manual-folder-path');
    const close = (value) => {
      root.innerHTML = '';
      document.removeEventListener('keydown', onKey);
      resolve(value);
    };
    const onKey = (event) => {
      if (event.key === 'Escape') close('');
      if (event.key === 'Enter') close(input.value.trim());
    };
    root.querySelector('[data-modal="ok"]').onclick = () => close(input.value.trim());
    root.querySelector('[data-modal="cancel"]').onclick = () => close('');
    root.querySelector('.modal-backdrop').addEventListener('mousedown', (event) => {
      if (event.target.classList.contains('modal-backdrop')) close('');
    });
    document.addEventListener('keydown', onKey);
    setTimeout(() => input.focus(), 50);
  });
}

export async function chooseFile() {
  const bridge = window.pywebview?.api;
  if (bridge?.pick_file) {
    try {
      const result = await bridge.pick_file();
      return result?.path || '';
    } catch (error) {
      toast(error.message || String(error), { kind: 'err' });
      return '';
    }
  }
  try {
    const result = await api('/api/library/pick-file', { method: 'POST', body: {} });
    if (!result?.path) toast('未选择文本文件（文件选择仅在桌面窗口可用，可直接粘贴歌单）', { kind: 'err' });
    return result?.path || '';
  } catch (error) {
    toast(error.message, { kind: 'err' });
    return '';
  }
}

// ---------------------------------------------------------------- drawer
export function openDrawer(html, { title = '', width = '' } = {}) {
  const drawer = $('#drawer');
  const backdrop = $('#drawer-backdrop');
  drawer.style.width = width || '';
  drawer.innerHTML = html;
  drawer.classList.add('on');
  backdrop.classList.add('on');
  drawer.dataset.title = title;
}

export function closeDrawer() {
  $('#drawer')?.classList.remove('on');
  $('#drawer-backdrop')?.classList.remove('on');
}

export function drawerBody() {
  return $('#drawer');
}

export function activeClassifyJob() {
  return (state.jobs || []).find((job) => job.kind === 'classify' && ['queued', 'running'].includes(job.status));
}

export async function ensureClassifyIdle(action = '修改设置') {
  const job = activeClassifyJob();
  if (!job) return true;
  const stateLabel = job.paused ? '已暂停' : '正在运行';
  const go = await modal({
    title: '分类任务进行中',
    body: `当前分类任务${stateLabel}（${Math.round(job.percent || 0)}%）。此时${action}可能影响正在处理的结果。<br><br>要${action}，请先在「开始分类」里取消这个任务；取消后已完成的结果会保留。`,
    confirmText: '去分类任务',
    cancelText: '知道了',
  });
  if (go) location.hash = '#/classify';
  return false;
}
