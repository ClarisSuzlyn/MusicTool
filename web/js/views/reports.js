import { state, on } from '../store.js';
import { $, api, esc, fmt, icon, langBadge, langColor, langLabel, emptyState, toast } from '../util.js';

const view = {
  loading: false,
  diagnosing: false,
  diagnosis: null,
  exporting: '',
};

function kpi(label, value, foot, iconName) {
  return `<div class="card kpi"><div class="kpi-top"><span class="kpi-icon">${icon(iconName)}</span><span class="kpi-foot">${esc(foot)}</span></div><div class="kpi-value">${value}</div><div class="kpi-foot">${esc(label)}</div></div>`;
}

function bars(entries, total, clickable = false) {
  if (!entries.length) return '<p class="small muted">暂无数据。</p>';
  const max = Math.max(...entries.map(([, value]) => Number(value) || 0), 1);
  return `<div class="lang-bars">${entries.map(([key, value]) => {
    const isBucket = /^[\d.]+-/.test(String(key));
    const label = isBucket ? `${key}` : langLabel(String(key));
    const color = isBucket ? 'var(--violet)' : langColor(String(key));
    return `
    <div class="lang-bar" title="${esc(label)} · ${fmt.num(value)}${total ? `（${fmt.pct(Number(value) / total, 1)}）` : ''}">
      <span class="name"><span class="dot" style="background:${color}"></span>${esc(label)}</span>
      <span class="track"><i style="width:${(Number(value) / max) * 100}%;background:${color}"></i></span>
      <strong>${fmt.num(value)}</strong>
    </div>`;
  }).join('')}</div>`;
}

function summarySection() {
  const stats = state.stats || {};
  const total = stats.total || 0;
  const analyzed = stats.analyzed || 0;
  const coverage = total ? analyzed / total : 0;
  const languages = Object.entries(stats.by_language || {}).sort((a, b) => b[1] - a[1]);
  const buckets = stats.confidence_buckets || {};
  return `<div class="grid grid-4">
      ${kpi('曲库总数', fmt.num(total), `覆盖 ${fmt.pct(coverage, 1)}`, 'library')}
      ${kpi('已分析', fmt.num(analyzed), `未分析 ${fmt.num(Math.max(0, total - analyzed))}`, 'wand')}
      ${kpi('平均置信度', fmt.pct(stats.avg_confidence || 0, 1), '仅统计已分析', 'spark')}
      ${kpi('人工修正', fmt.num(stats.manual), '覆盖自动判定', 'shield')}
    </div>
    <div class="two-col" style="margin-top:16px">
      <div class="card card-pad">
        <div class="row" style="justify-content:space-between"><div class="card-title">${icon('chart')}语种分布</div><span class="small muted">共 ${fmt.num(analyzed)} 首</span></div>
        <div style="margin-top:14px">${bars(languages, analyzed)}</div>
      </div>
      <div class="card card-pad">
        <div class="card-title">${icon('bolt')}置信度分段</div>
        <div style="margin-top:14px">${bars(Object.entries(buckets), analyzed)}</div>
        <div class="hr"></div>
        <div class="col" style="gap:8px">
          ${(stats.by_source || []).map((item) => `<div class="stat-line"><span>${esc({ name: '文件名规则', audio: '音频分析', manual: '人工修正', whitelist: '白名单', instrumental: '纯音乐标记' }[item.source] || item.source)}</span><strong>${fmt.num(item.count)}</strong></div>`).join('')}
        </div>
      </div>
    </div>`;
}

function diagnosisSection() {
  return `<div class="card card-pad">
    <div class="row" style="justify-content:space-between">
      <div><div class="card-title">${icon('shield')}修正准确率</div><div class="card-sub">以人工修正为真值，回看自动判定当时的表现</div></div>
      <button class="btn btn-soft btn-sm" id="rp-diagnose">${icon('refresh')}重新计算</button>
    </div>
    <div id="rp-diagnosis" style="margin-top:12px">${diagnosisHtml()}</div>
  </div>`;
}

function diagnosisHtml() {
  if (view.diagnosing) return '<div class="loader" style="min-height:120px"><span class="loader-ring"></span></div>';
  if (!view.diagnosis) return emptyState('shield', '还没有人工修正样本', '在人工审核页修正几首曲目后，这里会显示自动判定与人工结论的一致率。');
  const summary = view.diagnosis.summary || {};
  const rows = view.diagnosis.rows || [];
  return `<div class="grid grid-3">
      <div class="inset"><div class="small muted">样本数</div><strong style="font-size:22px">${fmt.num(summary.checked)}</strong></div>
      <div class="inset"><div class="small muted">一致</div><strong style="font-size:22px">${fmt.num(summary.correct)}</strong></div>
      <div class="inset"><div class="small muted">准确率</div><strong style="font-size:22px;color:var(--mint)">${fmt.pct(summary.accuracy, 1)}</strong></div>
    </div>
    ${rows.length ? `<div class="table-wrap" style="margin-top:12px;max-height:280px;overflow:auto"><table class="table"><thead><tr><th>曲目</th><th>自动判定</th><th>人工结论</th><th>置信度</th></tr></thead><tbody>${rows.slice(0, 80).map((row) => `<tr><td><div class="cell-title"><div class="txt"><strong>${esc(row.title)}</strong><span>${esc(row.artist || '')}</span></div></div></td><td>${langBadge(row.actual)}</td><td>${langBadge(row.expected)}</td><td class="mono">${fmt.pct(row.confidence, 0)}</td></tr>`).join('')}</tbody></table></div>` : ''}`;
}

function metaSection() {
  const meta = state.report?.meta || {};
  const app = state.report?.app || state.boot?.app || {};
  const engine = state.engine || {};
  const library = (meta.library || '').split('|').filter(Boolean);
  return `<div class="two-col" style="margin-top:16px">
    <div class="card card-pad">
      <div class="card-title">${icon('cpu')}分析与引擎</div>
      <div class="list" style="margin-top:8px">
        <div class="stat-line"><span>版本</span><strong class="mono">${esc(app.version || '')}</strong></div>
        <div class="stat-line"><span>分类签名</span><strong class="mono" style="font-size:11px">${esc(app.signature || '—')}</strong></div>
        <div class="stat-line"><span>识别后端</span><strong>${esc(engine.backend_label || '未安装')}</strong></div>
        <div class="stat-line"><span>最近分析</span><strong>${meta.analysis ? fmt.date(Number(meta.analysis)) : '—'}</strong></div>
        <div class="stat-line"><span>最近扫描</span><strong>${meta.scan ? fmt.date(Number(meta.scan)) : '—'}</strong></div>
      </div>
    </div>
    <div class="card card-pad">
      <div class="card-title">${icon('library')}音乐目录</div>
      <div class="list" style="margin-top:8px">
        ${library.length ? library.map((folder) => `<div class="stat-line"><span class="path-pill" style="max-width:70%">${esc(folder)}</span><button class="ghost-btn" data-act="copy" data-copy="${esc(folder)}">${icon('copy')}</button></div>`).join('') : '<span class="small muted">还没有扫描过音乐目录。</span>'}
      </div>
    </div>
  </div>`;
}

export function render() {
  return `<div class="page-head">
    <div><h1>数据报告</h1><p>曲库构成、判定质量与人工修正准确率。报告可导出 CSV / JSON / Markdown。</p></div>
    <div class="page-actions">
      <button class="btn btn-soft btn-sm" data-export="csv">${icon('download')}CSV</button>
      <button class="btn btn-soft btn-sm" data-export="json">${icon('download')}JSON</button>
      <button class="btn btn-soft btn-sm" data-export="markdown">${icon('download')}Markdown</button>
    </div>
  </div>
  <div id="rp-body"><div class="loader" style="min-height:200px"><span class="loader-ring"></span></div></div>`;
}

export async function mount() {
  const host = $('#view');
  const body = $('#rp-body');

  const load = async () => {
    try {
      state.report = await api('/api/report/summary');
      if (body) body.innerHTML = summarySection() + diagnosisSection() + metaSection();
      await diagnose();
    } catch (error) {
      if (body) body.innerHTML = `<div class="card">${emptyState('bolt', '无法生成报告', error.message)}</div>`;
    }
  };

  const diagnose = async () => {
    view.diagnosing = true;
    const target = $('#rp-diagnosis');
    if (target) target.innerHTML = diagnosisHtml();
    try { view.diagnosis = await api('/api/diagnose', { method: 'POST', body: {} }); }
    catch (error) { view.diagnosis = null; }
    finally {
      view.diagnosing = false;
      const hostEl = $('#rp-diagnosis');
      if (hostEl) hostEl.innerHTML = diagnosisHtml();
    }
  };

  host.addEventListener('click', async (event) => {
    const exportButton = event.target.closest('[data-export]');
    if (exportButton) {
      const format = exportButton.dataset.export;
      exportButton.disabled = true;
      try {
        const result = await api('/api/report/export', { method: 'POST', body: { format } });
        toast(`已导出 ${result.rows} 行到 ${result.path}`, { kind: 'ok', title: '报告已生成' });
      } catch (error) { toast(error.message, { kind: 'err' }); }
      finally { exportButton.disabled = false; }
      return;
    }
    if (event.target.closest('#rp-diagnose')) { await diagnose(); }
  });

  await load();
  const off = on('refresh-request', () => load());
  return () => off();
}
