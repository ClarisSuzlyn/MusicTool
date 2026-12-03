// Decryption toolbox: launches the upstream open-source desktop tools.
import { $, api, esc, icon, fmt, toast, chooseFolder } from '../util.js';
import { state, on } from '../store.js';

let data = null;
let scan = null;
let cleanup = null;
let jobsOff = null;

function openExternal(url) {
  if (!url) return;
  if (window.pywebview?.api?.open_external) {
    window.pywebview.api.open_external(url);
    return;
  }
  window.open(url, '_blank', 'noopener');
}

function openPath(path) {
  if (!path) return;
  if (window.pywebview?.api?.open_path) {
    window.pywebview.api.open_path(path);
    return;
  }
  navigator.clipboard?.writeText(path);
  toast('已复制路径，可直接粘贴到资源管理器');
}

function sizeText(bytes) {
  return bytes ? `${(bytes / 1024 / 1024).toFixed(1)} MB` : '';
}

function activeToolJob(tool) {
  return (state.jobs || []).find((job) => job.kind === 'tool'
    && job.status !== 'done' && job.status !== 'cancelled' && job.status !== 'error'
    && String(job.title || '').endsWith(tool.label));
}

function toolProgressHtml(tool) {
  const job = activeToolJob(tool);
  if (!job) {
    if (tool.can_download && !tool.installed && tool.partial_bytes > 0) {
      return `<div class="tool-progress"><span class="dim">已下载 ${fmt.bytes(tool.partial_bytes)} / ${fmt.bytes(tool.download_size)}</span></div>`;
    }
    return '';
  }
  const percent = job.paused ? Math.max(1, job.percent || 1) : (job.percent || 0);
  return `<div class="tool-progress">
    <div class="row" style="justify-content:space-between;gap:8px">
      <span class="small">${icon('download')} ${esc(job.paused ? '已暂停' : job.status === 'queued' ? '排队中' : '正在下载')} ${percent}%</span>
      <span class="small dim">${esc(job.current || job.message || '')}</span>
    </div>
    <div class="progress-line ${percent <= 0 && !job.paused ? 'indeterminate' : ''}" style="margin:6px 0"><i style="width:${percent}%"></i></div>
    <div class="row" style="gap:6px">
      <button class="btn btn-ghost btn-sm" data-act="tool-pause" data-id="${job.id}" data-paused="${job.paused ? '1' : '0'}">${job.paused ? '继续' : '暂停'}</button>
      <button class="btn btn-ghost btn-sm" data-act="tool-cancel" data-id="${job.id}">取消</button>
    </div>
  </div>`;
}

function toolCard(tool) {
  const ready = tool.installed;
  const kindLabel = tool.kind === 'link' ? '在线' : tool.kind === 'web' ? '本地 Web' : '桌面程序';
  const version = tool.kind === 'link' ? '官方在线版' : (tool.version || tool.pinned || '未安装');
  const actions = [];
  if (tool.kind === 'link') {
    actions.push(`<button class="btn btn-primary btn-sm" data-act="tool-launch" data-key="${tool.key}">${icon('spark')}打开在线版</button>`);
  } else if (ready) {
    if (tool.running) {
      actions.push(`<button class="btn btn-soft btn-sm" data-act="tool-launch" data-key="${tool.key}">${icon('open')}打开</button>`);
      actions.push(`<button class="btn btn-danger btn-sm" data-act="tool-stop" data-key="${tool.key}">${icon('close')}停止</button>`);
    } else {
      actions.push(`<button class="btn btn-primary btn-sm" data-act="tool-launch" data-key="${tool.key}">${icon('play')}启动</button>`);
    }
    actions.push(`<button class="btn btn-ghost btn-sm" data-act="tool-folder" data-path="${esc(tool.path)}">${icon('folder')}打开目录</button>`);
  } else {
    if (tool.can_download) {
      actions.push(`<button class="btn btn-primary btn-sm" data-act="tool-download" data-key="${tool.key}">${icon('download')}${tool.partial_bytes > 0 ? '继续下载' : '下载'}</button>`);
    }
    actions.push(`<button class="btn btn-soft btn-sm" data-act="tool-repo" data-url="${esc(tool.repo)}">${icon('open')}下载页</button>`);
  }
  actions.push(`<button class="btn btn-ghost btn-sm" data-act="tool-repo" data-url="${esc(tool.repo)}">${icon('open')}GitHub</button>`);

  return `<article class="card tool-card ${ready ? '' : 'is-missing'}">
    <div class="tool-head">
      <div class="tool-icon">${icon(tool.key === 'kugo_converter' ? 'shield' : tool.key === 'kugou_exporter' ? 'list' : 'spark')}</div>
      <div class="tool-title">
        <strong>${esc(tool.name)}</strong>
        <span>${esc(tool.label)}</span>
      </div>
      <span class="chip ${tool.running ? 'chip-ok' : ready ? 'chip-ghost' : 'chip-ghost'}">${tool.running ? '运行中' : ready ? '已安装' : '未安装'}</span>
    </div>
    <div class="tool-meta">${esc(version)} · ${esc(tool.license)} · ${esc(kindLabel)}${tool.size ? ` · ${sizeText(tool.size)}` : ''}</div>
    <p class="tool-desc">${esc(tool.description)}</p>
    <div class="tool-chips">${tool.formats.map((f) => `<span class="chip chip-ghost">${esc(f)}</span>`).join('')}</div>
    <p class="tool-notes">${esc(tool.notes)}</p>
    ${toolProgressHtml(tool)}
    <div class="tool-actions">${actions.join('')}</div>
  </article>`;
}

function scanHtml() {
  if (!scan) {
    return `<div class="empty" style="min-height:180px"><div class="orb">${icon('search')}</div><strong>还没有扫描过加密文件</strong>
      <span>选择存放 .kgm / .kgg / .ncm / .mflac 等文件的目录，先盘点数量和格式。</span></div>`;
  }
  const byExt = Object.entries(scan.by_ext || {}).sort((a, b) => b[1] - a[1]);
  const rows = (scan.items || []).slice(0, 8).map((item) => `
    <div class="list-item">
      <div class="txt"><strong>${esc(item.name)}</strong><span>${esc(item.ext)} · ${fmt.bytes(item.size)}</span></div>
      <button class="ghost-btn" data-act="copy" data-copy="${esc(item.path)}">复制</button>
    </div>`).join('');
  return `<div class="scan-summary">
      <div class="scan-total"><strong>${fmt.num(scan.total)}</strong><span>个加密文件</span></div>
      <div class="scan-exts">${byExt.map(([ext, count]) => `<span class="chip chip-ghost">${esc(ext)} × ${count}</span>`).join('') || '<span class="muted">没有匹配的加密扩展名</span>'}</div>
    </div>
    ${rows ? `<div class="list">${rows}</div>` : ''}
    ${scan.truncated ? '<p class="hint">仅显示前 200 个文件，实际数量见上方统计。</p>' : ''}
    <div class="row" style="gap:8px;margin-top:12px">
      <button class="btn btn-soft btn-sm" data-act="scan-copy">复制目录路径</button>
      <button class="btn btn-ghost btn-sm" data-act="scan-open">${icon('folder')}打开目录</button>
    </div>`;
}

function body() {
  if (!data) return `<div class="loader"><span class="loader-ring"></span>正在检查本地工具…</div>`;
  const db = data.kgm_db;
  return `
    <div class="page-head">
      <div>
        <h1>解码工具箱</h1>
        <p class="muted">调用开源桌面工具处理加密音频与歌单导出，全部在本机完成，不上传文件。</p>
      </div>
      <div class="page-actions">
        <button class="btn btn-ghost" data-act="tools-refresh">${icon('refresh')}重新检测</button>
      </div>
    </div>

    <div class="notice warn">
      ${icon('download')}
      <div>
        <strong>工具需要时可在线下载</strong>
        <span>GitHub 下载慢或失败时，请开启代理/VPN 后重试；也可以手动下载后放到 <code>tools/kugo-converter/</code> 或 <code>tools/kugou-exporter/</code>。下载器支持暂停和断点续传。</span>
      </div>
    </div>

    <div class="notice ${db ? 'ok' : 'warn'}">
      ${icon(db ? 'shield' : 'alert')}
      <div>
        <strong>${db ? '酷狗数据库已找到（不代表 VIP 仍有效）' : '未找到酷狗数据库'}</strong>
        <span>${db ? esc(db) : '%APPDATA%\\KuGou8\\KGMusicV3.db'} · KGG/KGM/KGMA 能否解密取决于酷狗账号当前权限；数据库只是必要条件。权限不足时工具会报错，本项目不会绕过。</span>
      </div>
    </div>

    <div class="tool-grid">${data.items.map(toolCard).join('')}</div>

    <section class="card card-pad" style="margin-top:18px">
      <div class="row" style="align-items:flex-start;justify-content:space-between;gap:16px">
        <div>
          <h2 class="card-title">${icon('search')}盘点加密文件</h2>
          <p class="card-sub">选择目录后会列出 .kgm / .kgg / .kgma / .ncm / .kwm / .mflac / .mgg / .qmc 文件，方便一次性拖进转换器。</p>
        </div>
        <button class="btn btn-primary" data-act="scan-pick">${icon('folder')}选择目录</button>
      </div>
      <div id="scan-body" style="margin-top:14px">${scanHtml()}</div>
    </section>

    <p class="footer-note">工具来自各自上游项目；本页只负责检测、启动与盘点，不修改它们的源码。版本核对时间：${esc(data.checked_at)}。</p>`;
}

function paint() {
  const host = $('#view');
  if (host) host.innerHTML = body();
}

async function load() {
  try {
    data = await api('/api/tools');
  } catch (err) {
    toast(err.message, { kind: 'err' });
    return;
  }
  paint();
}

async function launch(key) {
  try {
    const res = await api('/api/tools/launch', { method: 'POST', body: { key } });
    toast(res.message || '已启动');
    if (res.url) openExternal(res.url);
  } catch (err) {
    toast(err.message, { kind: 'err' });
  }
}

async function stop(key) {
  try {
    const res = await api('/api/tools/stop', { method: 'POST', body: { key } });
    toast(res.message || '已停止');
    await load();
  } catch (err) {
    toast(err.message, { kind: 'err' });
  }
}

async function pickScan() {
  const folder = await chooseFolder();
  if (!folder) return;
  const btn = $('[data-act="scan-pick"]');
  if (btn) btn.disabled = true;
  try {
    scan = await api('/api/tools/scan', { method: 'POST', body: { folder } });
    const host = $('#scan-body');
    if (host) host.innerHTML = scanHtml();
    toast(`找到 ${fmt.num(scan.total)} 个加密文件`);
  } catch (err) {
    toast(err.message, { kind: 'err' });
  } finally {
    if (btn) btn.disabled = false;
  }
}


async function downloadTool(key) {
  try {
    await api('/api/tools/download', { method: 'POST', body: { key } });
    toast('已开始下载，可在卡片里查看进度');
    await load();
  } catch (err) {
    toast(err.message, { kind: 'err' });
  }
}

async function toggleToolJob(id, paused) {
  try {
    await api(`/api/jobs/${id}/${paused ? 'resume' : 'pause'}`, { method: 'POST', body: {} });
    toast(paused ? '继续下载' : '已暂停，当前分片会保留');
  } catch (err) {
    toast(err.message, { kind: 'err' });
  }
}

async function cancelToolJob(id) {
  try {
    await api(`/api/jobs/${id}/cancel`, { method: 'POST', body: {} });
    toast('已取消下载，临时文件已清理');
  } catch (err) {
    toast(err.message, { kind: 'err' });
  }
}


export function render() {
  return body();
}

export async function mount(host) {
  cleanup?.();
  host.addEventListener('click', onClick);
  cleanup = () => host.removeEventListener('click', onClick);
  jobsOff = on('jobs', () => { if (data) paint(); });
  await load();
  return () => {
    cleanup?.();
    jobsOff?.();
    cleanup = null;
    jobsOff = null;
  };
}

function onClick(event) {
  const target = event.target.closest('[data-act]');
  if (!target) return;
  const act = target.dataset.act;
  if (act === 'tool-launch') launch(target.dataset.key);
  else if (act === 'tool-stop') stop(target.dataset.key);
  else if (act === 'tool-folder') openPath(target.dataset.path);
  else if (act === 'tool-repo') openExternal(target.dataset.url);
  else if (act === 'tools-refresh') load();
  else if (act === 'tool-download') downloadTool(target.dataset.key);
  else if (act === 'tool-pause') toggleToolJob(target.dataset.id, target.dataset.paused === '1');
  else if (act === 'tool-cancel') cancelToolJob(target.dataset.id);
  else if (act === 'scan-pick') pickScan();
  else if (act === 'scan-copy' && scan) navigator.clipboard?.writeText(scan.folder).then(() => toast('已复制目录路径'));
  else if (act === 'scan-open' && scan) openPath(scan.folder);
  else if (act === 'copy' && target.dataset.copy) navigator.clipboard?.writeText(target.dataset.copy).then(() => toast('已复制路径'));
}
