import { state, on, emit } from '../store.js';
import {
  $, api, esc, fmt, icon, langBadge, langLabel, LANGS, emptyState, toast, modal,
  confirmDanger, debounce, openDrawer, closeDrawer, drawerBody,
} from '../util.js';

const view = { query: '', items: [], total: 0, offset: 0, limit: 200 };

const LANG_OPTIONS = ['zh', 'ja', 'ko', 'en', 'other', 'instrumental', 'unknown'];

function rowHtml(rule) {
  const lang = rule.instrumental ? 'instrumental' : rule.language;
  return `<tr>
    <td><div class="cell-title"><div class="txt"><strong>${esc(rule.title || '—')}</strong>
      <small>${esc(rule.artist || '未知歌手')}</small></div></div></td>
    <td>${langBadge(lang)}</td>
    <td><span class="muted small">${esc(rule.note || '—')}</span></td>
    <td class="mono small dim">${fmt.date(rule.updated_at)}</td>
    <td><div class="row" style="gap:6px;justify-content:flex-end">
      <button class="btn btn-sm btn-ghost" data-edit="${esc(rule.id)}">${icon('edit')}编辑</button>
      <button class="btn btn-sm btn-ghost" data-del="${esc(rule.id)}">${icon('trash')}删除</button>
    </div></td>
  </tr>`;
}

function tableHtml() {
  if (!view.items.length) {
    return emptyState('tag', view.query ? '没有匹配的人工记录' : '人工分类库还是空的',
      view.query ? '换个关键词，或新增一条记录。' : '在人工审核里确认过的歌曲会自动记录到这里，也可以手动新增。',
      `<button class="btn btn-primary" data-new>${icon('plus')}新增记录</button>`);
  }
  return `<div class="table-wrap"><table class="table">
    <thead><tr><th>歌名 / 歌手</th><th>人工判定</th><th>备注</th><th>更新时间</th><th style="text-align:right">操作</th></tr></thead>
    <tbody>${view.items.map(rowHtml).join('')}</tbody>
  </table></div>
  <div class="pager"><span class="muted small">共 ${fmt.num(view.total)} 条记录</span></div>`;
}

export function render() {
  const stats = state.boot?.stats || {};
  return `
  <div class="page-head">
    <div>
      <h1>人工分类库</h1>
      <p>按“歌名 + 歌手”精确匹配的独立判定库。清空音乐库不会删除它，下次分类会先查这里，避免重复分析。</p>
    </div>
    <div class="page-actions">
      <button class="btn btn-ghost" data-apply>${icon('shield')}应用到我库</button>
      <button class="btn btn-primary" data-new>${icon('plus')}新增记录</button>
    </div>
  </div>
  <div class="notice">
    <span class="notice-icon">${icon('tag')}</span>
    <div><strong>${fmt.num(stats.manual_entries || view.total)} 条人工记录</strong>
      <p>自动分类遇到相同歌名与歌手时直接采用这里的判定；也可以在审核页先手动过一遍，再批量应用。</p></div>
  </div>
  <div class="card card-pad" style="margin-top:14px">
    <div class="toolbar" style="margin:0 0 12px">
      <div class="searchbox" style="max-width:360px">${icon('search')}
        <input id="manual-search" placeholder="搜索歌名、歌手或备注" value="${esc(view.query)}" autocomplete="off" />
      </div>
      <span class="muted small">精确匹配不区分大小写与全半角</span>
      <div class="spacer"></div>
      <button class="btn btn-ghost btn-sm" data-clear>${icon('trash')}清空人工库</button>
    </div>
    <div id="manual-body">${tableHtml()}</div>
  </div>`;
}

async function load() {
  const params = new URLSearchParams({ query: view.query, offset: '0', limit: String(view.limit) });
  const data = await api(`/api/manual-library?${params}`);
  view.items = data.items || [];
  view.total = data.total || 0;
  const body = $('#manual-body');
  if (body) body.innerHTML = tableHtml();
}

function openEditor(rule = null) {
  const isEdit = !!rule;
  const language = rule?.instrumental ? 'instrumental' : (rule?.language || 'zh');
  openDrawer(`
    <div class="drawer-head">
      <div><h3>${isEdit ? '编辑人工记录' : '新增人工记录'}</h3>
        <p class="muted small">歌名 + 歌手一致时生效；音乐库清空后仍保留。</p></div>
      <button class="btn btn-icon btn-ghost" data-close>${icon('close')}</button>
    </div>
    <div class="drawer-body">
      <div class="field"><label>歌名 <span class="req">*</span></label>
        <input class="input" id="mr-title" value="${esc(rule?.title || '')}" placeholder="例如：晴天" /></div>
      <div class="field"><label>歌手</label>
        <input class="input" id="mr-artist" value="${esc(rule?.artist || '')}" placeholder="例如：周杰伦" /></div>
      <div class="field"><label>人工判定</label>
        <select class="select" id="mr-language">${LANG_OPTIONS.map((code) =>
          `<option value="${code}" ${code === language ? 'selected' : ''}>${esc(langLabel(code))}</option>`).join('')}</select></div>
      <div class="field"><label>备注 / 笔记</label>
        <textarea class="input" id="mr-note" rows="3" placeholder="为什么这样判定、专辑版本、容易混淆的点…">${esc(rule?.note || '')}</textarea></div>
      <div class="hint">保存后，本曲库中歌名和歌手都一致的曲目会在下次分类时直接采用该判定。</div>
      <div class="row" style="margin-top:18px">
        <button class="btn btn-ghost" data-close>取消</button>
        <div class="spacer"></div>
        <button class="btn btn-primary" id="mr-save">${icon('check')}${isEdit ? '保存修改' : '加入人工库'}</button>
      </div>
    </div>`);
  const drawer = drawerBody();
  drawer.querySelectorAll('[data-close]').forEach((btn) => { btn.onclick = closeDrawer; });
  drawer.querySelector('#mr-save').onclick = async () => {
    const title = drawer.querySelector('#mr-title').value.trim();
    const artist = drawer.querySelector('#mr-artist').value.trim();
    const lang = drawer.querySelector('#mr-language').value;
    const note = drawer.querySelector('#mr-note').value.trim();
    if (!title) { toast('歌名不能为空', { kind: 'err' }); return; }
    try {
      await api('/api/manual-library', {
        method: 'POST',
        body: { id: rule?.id || undefined, artist, title, language: lang,
                instrumental: lang === 'instrumental', note },
      });
      closeDrawer();
      toast(isEdit ? '人工记录已更新' : '已加入人工分类库', { kind: 'ok' });
      await load();
      emit('refresh-request');
    } catch (error) { toast(error.message, { kind: 'err' }); }
  };
}

async function applyRules() {
  const ok = await modal({
    title: '应用人工库到我库',
    body: `会把人工库里的判定写成当前音乐库中歌名、歌手完全一致曲目的逐曲修正，可在「已修正」里再次复核或撤销；不会重新分析音频，也不会删除任何文件。`,
    confirmText: '开始应用',
  });
  if (!ok) return;
  try {
    const result = await api('/api/manual-library/apply', { method: 'POST' });
    toast(`已应用：匹配 ${result.matched} 首，更新 ${result.updated} 首`, { kind: 'ok' });
    emit('refresh-request');
    await load();
  } catch (error) { toast(error.message, { kind: 'err' }); }
}

async function clearRules() {
  const ok = await confirmDanger('清空人工分类库', '会删除全部人工记录，包括备注。此操作不可撤销，但不会影响音乐库里的音频文件。', '清空人工库');
  if (!ok) return;
  try {
    const result = await api('/api/manual-library/clear', { method: 'POST' });
    toast(`已清空 ${result.deleted} 条人工记录`, { kind: 'ok' });
    await load();
    emit('refresh-request');
  } catch (error) { toast(error.message, { kind: 'err' }); }
}

async function deleteRule(id) {
  const rule = view.items.find((item) => item.id === id);
  const ok = await confirmDanger('删除这条人工记录', `「${esc(rule?.title || '')}」将不再参与精确匹配。音频文件不受影响。`, '删除');
  if (!ok) return;
  try {
    await api(`/api/manual-library/${encodeURIComponent(id)}`, { method: 'DELETE' });
    toast('记录已删除', { kind: 'ok' });
    await load();
    emit('refresh-request');
  } catch (error) { toast(error.message, { kind: 'err' }); }
}

export async function mount(host) {
  await load();
  host.onclick = (event) => {
    const el = event.target.closest('[data-new],[data-apply],[data-clear],[data-edit],[data-del]');
    if (!el) return;
    if (el.hasAttribute('data-new')) openEditor(null);
    else if (el.hasAttribute('data-apply')) applyRules();
    else if (el.hasAttribute('data-clear')) clearRules();
    else if (el.dataset.edit) openEditor(view.items.find((item) => item.id === el.dataset.edit));
    else if (el.dataset.del) deleteRule(el.dataset.del);
  };
  const search = $('#manual-search');
  if (search) {
    search.oninput = debounce(() => {
      view.query = search.value.trim();
      load().catch((error) => toast(error.message, { kind: 'err' }));
    }, 260);
  }
  const off = on('data-changed', () => load().catch(() => {}));
  return () => { off(); host.onclick = null; };
}
