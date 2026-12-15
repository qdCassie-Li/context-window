/* Context Window — 纯静态前端，hash 路由，无构建步骤 */
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const app = $('#app');
  const S = { meta: null, today: null, archive: null, papers: null, catalog: null, favorites: null };

  const esc = (s) => String(s ?? '').replace(/[&<>"']/g,
    c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  const getJSON = async (p) => {
    try {
      const r = await fetch(p + '?t=' + Date.now());
      if (!r.ok) throw new Error(r.status);
      return await r.json();
    } catch { return null; }
  };

  const dimName = (id) => {
    const d = (S.meta?.dimensions || []).find(x => x.id === id);
    return d ? d.name : id;
  };

  const chipDims = (dims = []) => dims
    .map(d => `<span class="chip dim-${esc(d)}">${esc(dimName(d))}</span>`).join('');

  const confLabel = { high: '高可信', medium: '中', low: '存疑' };

  function paperCard(it) {
    const conf = it.confidence
      ? `<span class="chip conf-${esc(it.confidence)}">${confLabel[it.confidence] || it.confidence}</span>` : '';
    const up = it.upvotes ? `<span class="chip up">▲ ${it.upvotes}</span>` : '';
    const ins = it.insight
      ? `<div class="insight"><b>点睛</b>${esc(it.insight)}</div>` : '';
    const repo = it.github_repo
      ? ` · <a href="${esc(it.github_repo)}" target="_blank" rel="noopener">code</a>` : '';
    return `<article class="card">
      <div class="card-top">${conf}<span class="chip src">${esc(it.source_name)}</span>${up}</div>
      <h3><a href="${esc(it.url)}" target="_blank" rel="noopener">${esc(it.title)}</a></h3>
      ${ins || `<p class="card-abs">${esc(it.abstract).slice(0, 220)}</p>`}
      <div class="card-foot">${chipDims(it.dims)}${favBtn(it)}<span style="margin-left:auto">${esc(it.date)}${repo}</span></div>
    </article>`;
  }

  function paperRow(it, i) {
    const conf = it.confidence
      ? `<span class="chip conf-${esc(it.confidence)}">${confLabel[it.confidence] || it.confidence}</span>` : '';
    const up = it.upvotes ? `<span class="chip up">▲ ${it.upvotes}</span>` : '';
    return `<div class="row">
      <span class="row-n">${i}</span>
      <div class="row-b">
        <div class="row-t"><a href="${esc(it.url)}" target="_blank" rel="noopener">${esc(it.title)}</a></div>
        <div class="row-m">${conf}${chipDims(it.dims)}${up}
          <span class="chip src">${esc(it.source_name)}</span><span>${esc(it.date)}</span></div>
      </div>
    </div>`;
  }

  /* ---------- 首页 ---------- */
  function viewHome() {
    const m = S.meta, t = S.today;
    if (!m) return `<div class="empty">尚无数据。等待首次流水线运行。</div>`;
    const st = m.stats || {};
    const digest = t?.digest
      ? `<div class="digest"><div class="digest-h">今日札记 · ${esc(t.date)}</div><p>${esc(t.digest).replace(/\n+/g, '</p><p>')}</p></div>` : '';
    const dims = (t?.dim_stats || []).map(d => `
      <a class="dim" href="#/dims?d=${esc(d.id)}">
        <div class="dim-h"><span class="dim-n">${esc(d.name)}</span></div>
        <div class="dim-c">${d.count}<small>篇 / 今日</small></div>
        <div class="dim-d">${esc(d.desc)}</div>
        ${d.top?.length ? `<div class="dim-top">${d.top.map(x =>
          `<a href="${esc(x.url)}" target="_blank" rel="noopener" title="${esc(x.title)}">▸ ${esc(x.title)}</a>`).join('')}</div>` : ''}
      </a>`).join('');
    const top = (t?.items || []).slice(0, 6).map(paperCard).join('');

    return `
    <section class="hero">
      <div>
        <h1>研究追踪：<em>LLM · 智能体记忆 · 智能体检索</em></h1>
        <p>${esc(m.tagline || '')}每日汇总 arXiv / HuggingFace Daily / 官方技术博客，按 ${(m.dimensions || []).length} 个维度归类，AI 逐篇点睛。</p>
        <div class="hero-actions">
          <a class="btn primary" href="#/papers">浏览论文 →</a>
          <a class="btn" href="#/daily">每日快报</a>
          <a class="btn" href="#/dims">维度总览</a>
          <a class="btn" href="#/archive">历史归档</a>
        </div>
      </div>
      <div class="statgrid">
        <div class="stat"><b>${st.total ?? 0}</b><span>累计收录</span><i>${(m.dimensions || []).length} 个维度</i></div>
        <div class="stat"><b>${t?.count ?? 0}</b><span>今日命中</span><i>${esc(t?.date || '—')}</i></div>
        <div class="stat"><b>${m.archive_days ?? 0}</b><span>归档天数</span><i>持续累积</i></div>
        <div class="stat"><b>04:30</b><span>每日更新</span><i>${esc(st.updated_at || '')}</i></div>
      </div>
    </section>
    ${digest}
    <section class="sec">
      <div class="sec-head"><h2>趋势维度</h2><a href="#/dims">全部维度 →</a></div>
      <div class="dims">${dims || '<div class="empty">暂无</div>'}</div>
    </section>
    <section class="sec">
      <div class="sec-head"><h2>今日精读</h2><a href="#/daily">全部 →</a></div>
      <div class="cards">${top || '<div class="empty">暂无</div>'}</div>
    </section>`;
  }

  /* ---------- Papers（可筛选） ---------- */
  let flt = { dim: '', q: '' };
  function viewPapers() {
    const all = S.papers?.items || [];
    if (!all.length) return `<div class="empty">论文池为空。</div>`;
    const counts = {};
    all.forEach(p => (p.dims || []).forEach(d => counts[d] = (counts[d] || 0) + 1));
    const chips = (S.meta?.dimensions || []).map(d =>
      `<span class="fchip${flt.dim === d.id ? ' on' : ''}" data-dim="${esc(d.id)}">${esc(d.name)}<b>${counts[d.id] || 0}</b></span>`).join('');

    let list = all;
    if (flt.dim) list = list.filter(p => (p.dims || []).includes(flt.dim));
    if (flt.q) {
      const q = flt.q.toLowerCase();
      list = list.filter(p => (p.title + ' ' + p.abstract).toLowerCase().includes(q));
    }
    const rows = list.slice(0, 300).map((p, i) => paperRow(p, i + 1)).join('');

    return `
    <div class="sec-head"><h2>Papers · 共 ${all.length} 篇</h2>
      <a href="#/">← 首页</a></div>
    <div class="filters">
      <span class="fchip${flt.dim ? '' : ' on'}" data-dim="">全部<b>${all.length}</b></span>
      ${chips}
      <input class="search" id="q" placeholder="搜索标题或摘要…" value="${esc(flt.q)}">
    </div>
    ${rows ? `<div class="rows">${rows}</div>` : '<div class="empty">无匹配结果</div>'}
    ${list.length > 300 ? `<p style="color:var(--ink-3);font-size:12.5px;margin-top:12px">仅显示前 300 条，共 ${list.length} 条匹配。</p>` : ''}`;
  }

  /* ---------- Daily ---------- */
  function viewDaily() {
    const t = S.today;
    if (!t) return `<div class="empty">今日暂无数据。</div>`;
    const digest = t.digest
      ? `<div class="digest"><div class="digest-h">今日札记</div><p>${esc(t.digest).replace(/\n+/g, '</p><p>')}</p></div>` : '';
    return `
    <div class="sec-head"><h2>每日快报 · ${esc(t.date)}</h2><a href="#/archive">历史归档 →</a></div>
    ${digest}
    <p style="color:var(--ink-3);font-size:13px;margin:0 0 14px">
      今日命中 ${t.count} 篇，其中 ${t.items.filter(i => i.insight).length} 篇已 AI 点睛。</p>
    <div class="cards">${t.items.slice(0, 40).map(paperCard).join('')}</div>`;
  }

  /* ---------- 维度 ---------- */
  function viewDims() {
    const want = new URLSearchParams(location.hash.split('?')[1] || '').get('d');
    const all = S.papers?.items || [];
    const dims = S.meta?.dimensions || [];
    if (want) {
      const d = dims.find(x => x.id === want);
      const list = all.filter(p => (p.dims || []).includes(want));
      return `<div class="sec-head"><h2>${esc(d?.name || want)} · ${list.length} 篇</h2>
        <a href="#/dims">← 全部维度</a></div>
        <p style="color:var(--ink-3);font-size:13px;margin:0 0 14px">${esc(d?.desc || '')}</p>
        <div class="rows">${list.slice(0, 200).map((p, i) => paperRow(p, i + 1)).join('')}</div>`;
    }
    const cards = dims.map(d => {
      const n = all.filter(p => (p.dims || []).includes(d.id)).length;
      return `<a class="dim" href="#/dims?d=${esc(d.id)}">
        <div class="dim-h"><span class="dim-n">${esc(d.name)}</span></div>
        <div class="dim-c">${n}<small>篇 / 累计</small></div>
        <div class="dim-d">${esc(d.name_cn)} · ${esc(d.desc)}</div></a>`;
    }).join('');
    return `<div class="sec-head"><h2>维度总览</h2><a href="#/">← 首页</a></div>
      <div class="dims">${cards}</div>`;
  }

  /* ---------- 归档 ---------- */
  function viewArchive() {
    const days = S.archive?.days || [];
    if (!days.length) return `<div class="empty">暂无归档。</div>`;
    const cards = days.map(d => `
      <a class="arch-d" href="#/daily">
        <div class="arch-date">${esc(d.date)}</div>
        <div class="arch-meta">${d.count} 篇${d.has_digest ? ' · 有札记' : ''}</div>
        <div class="arch-top">${(d.top || []).map(t => esc(t.title)).join(' / ') || '—'}</div>
      </a>`).join('');
    return `<div class="sec-head"><h2>归档 · ${days.length} 天</h2><a href="#/">← 首页</a></div>
      <div class="arch">${cards}</div>`;
  }

  /* ---------- Data（人工 curated 数据集） ---------- */
  const trackLabel = { rlvr: '可直训', both: '两者皆可', sft: '仅 SFT', profile: '画像' };
  const trackCls = { rlvr: 'conf-high', both: 'conf-medium', sft: '', profile: '' };
  const kindLabel = { memory: '记忆', search: '检索', tool: '工具', env: '环境', code: '代码' };

  let dflt = { track: '' };
  function viewData() {
    const c = S.catalog;
    if (!c) return `<div class="empty">目录数据尚未生成。</div>`;
    const all = c.datasets || [];
    const counts = {};
    all.forEach(d => { const t = d.track || 'sft'; counts[t] = (counts[t] || 0) + 1; });
    const chips = ['rlvr', 'both', 'sft'].map(t =>
      `<span class="fchip${dflt.track === t ? ' on' : ''}" data-track="${t}">${trackLabel[t]}<b>${counts[t] || 0}</b></span>`
    ).join('');

    let list = all;
    if (dflt.track) list = all.filter(d => (d.track || 'sft') === dflt.track);

    const cards = list.map(d => {
      const tagss = (d.tags || []).map(t => `<span class="chip">${esc(t)}</span>`).join('');
      const links = Object.entries(d.links || {}).map(([k, v]) =>
        `<a class="dl" href="${esc(v)}" target="_blank" rel="noopener">${esc(k)}</a>`).join('');
      return `<article class="card">
        <div class="card-top">
          <span class="chip ${trackCls[d.track] || ''}">${trackLabel[d.track] || d.track || '—'}</span>
          <span class="chip src">${esc(d.license || '')}</span>
          <span class="chip up">${esc(d.org || '')}${d.year ? ' · ' + d.year : ''}</span>
        </div>
        <h3>${esc(d.name)}</h3>
        <p class="card-abs" style="-webkit-line-clamp:6">${esc(d.desc)}</p>
        <div class="card-foot">${tagss}
          <span style="margin-left:auto">${esc(d.scale || '')}</span></div>
        ${links ? `<div class="dlrow">${links}</div>` : ''}
      </article>`;
    }).join('');

    return `
    <div class="sec-head"><h2>Data · 训练数据集</h2><a href="#/">← 首页</a></div>
    <p class="lede">人工 curated，只收文本 / 智能体任务，不含多模态。
      优先「可验证奖励」——<b>${c.stats.rlvr}</b> 个可以直接上 RL，
      <b>${c.stats.commercial_ok}</b> 个 license 允许商用。
      更新于 ${esc(c.updated_at)}。</p>
    <div class="filters">
      <span class="fchip${dflt.track ? '' : ' on'}" data-track="">全部<b>${all.length}</b></span>
      ${chips}
    </div>
    <div class="cards">${cards || '<div class="empty">无匹配</div>'}</div>`;
  }

  /* ---------- Benchmarks ---------- */
  let bflt = { kind: '' };
  function viewBench() {
    const c = S.catalog;
    if (!c) return `<div class="empty">目录数据尚未生成。</div>`;
    const all = c.benchmarks || [];
    const counts = {};
    all.forEach(b => counts[b.kind] = (counts[b.kind] || 0) + 1);
    const chips = ['memory', 'search', 'tool', 'env', 'code'].map(k =>
      `<span class="fchip${bflt.kind === k ? ' on' : ''}" data-kind="${k}">${kindLabel[k]}<b>${counts[k] || 0}</b></span>`
    ).join('');

    let list = all;
    if (bflt.kind) list = all.filter(b => b.kind === bflt.kind);

    const rows = list.map(b => {
      const tagss = (b.tags || []).map(t => `<span class="chip">${esc(t)}</span>`).join('');
      const links = Object.entries(b.links || {}).map(([k, v]) =>
        `<a class="dl" href="${esc(v)}" target="_blank" rel="noopener">${esc(k)}</a>`).join('');
      return `<div class="bk">
        <div class="bk-h">
          <span class="chip dim-memory">${kindLabel[b.kind] || b.kind}</span>
          <h3>${esc(b.name)}</h3>
          <span class="bk-meta">${esc(b.org || '')}${b.year ? ' · ' + b.year : ''}</span>
        </div>
        <div class="bk-grid">
          <div><span class="bk-k">规模</span>${esc(b.scale || '—')}</div>
          <div><span class="bk-k">验收</span>${esc(b.metric || '—')}</div>
        </div>
        <p class="bk-d">${esc(b.desc)}</p>
        <div class="card-foot">${tagss}${links ? `<span style="margin-left:auto">${links}</span>` : ''}</div>
      </div>`;
    }).join('');

    return `
    <div class="sec-head"><h2>Benchmarks · 评测基准</h2><a href="#/">← 首页</a></div>
    <p class="lede">选基准看三条：验收是否可复现、有没有确定性 verifier、有没有成熟 harness。
      跨家横评时缺一条数字就没意义。已收 <b>${all.length}</b> 个。</p>
    <div class="filters">
      <span class="fchip${bflt.kind ? '' : ' on'}" data-kind="">全部<b>${all.length}</b></span>
      ${chips}
    </div>
    <div class="bklist">${rows || '<div class="empty">无匹配</div>'}</div>`;
  }


  /* ---------- 收藏（仅本人可写：GitHub 仓库写权限即权限边界） ---------- */
  const GH = {
    owner: 'qdCassie-Li', repo: 'context-window',
    branch: 'main', path: 'data/favorites.json',
  };
  const TOKEN_KEY = 'cw_gh_token';
  const favReg = {};   // key -> 卡片原始 item，点击收藏时取用
  const getToken = () => localStorage.getItem(TOKEN_KEY) || '';
  const setToken = (t) => t
    ? localStorage.setItem(TOKEN_KEY, t)
    : localStorage.removeItem(TOKEN_KEY);
  const favKey = (it) => String(it?.url || it?.pdf_url || it?.title || '')
    .replace(/^https?:\/\//, '').replace(/\/+$/, '').toLowerCase();

  const b64encode = (str) => {
    const bytes = new TextEncoder().encode(str);
    let bin = '';
    for (const b of bytes) bin += String.fromCharCode(b);
    return btoa(bin);
  };
  const b64decode = (b64) => {
    const bin = atob(String(b64 || '').replace(/\s/g, ''));
    return new TextDecoder('utf-8').decode(Uint8Array.from(bin, c => c.charCodeAt(0)));
  };
  const apiURL = () =>
    `https://api.github.com/repos/${GH.owner}/${GH.repo}/contents/${GH.path}?ref=${GH.branch}&t=${Date.now()}`;

  async function favReadRemote(token) {
    const headers = { 'Accept': 'application/vnd.github+json' };
    if (token) headers.Authorization = `Bearer ${token}`;
    const r = await fetch(apiURL(), { headers });
    if (r.status === 404) return { data: { items: [], updated_at: null }, sha: null };
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const j = await r.json();
    return { data: JSON.parse(b64decode(j.content)), sha: j.sha };
  }

  async function favWriteRemote(token, data, sha) {
    const body = {
      message: `fav: ${data.items.length} favorites (${new Date().toISOString()})`,
      content: b64encode(JSON.stringify(data, null, 2) + '\n'),
      branch: GH.branch,
    };
    if (sha) body.sha = sha;
    const r = await fetch(apiURL(), {
      method: 'PUT',
      headers: {
        'Accept': 'application/vnd.github+json',
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(body),
    });
    if (!r.ok) {
      let msg = '';
      try { msg = (await r.json()).message || ''; } catch { /* ignore */ }
      throw new Error(`HTTP ${r.status}${msg ? ' · ' + msg : ''}`);
    }
  }

  async function loadFavorites() {
    // 优先读 Contents API：写入后即时可见，无 GitHub Pages 部署延迟
    try {
      const { data } = await favReadRemote(getToken());
      S.favorites = (data && Array.isArray(data.items))
        ? data : { items: [], updated_at: null };
    } catch {
      const j = await getJSON('./data/favorites.json');
      S.favorites = (j && Array.isArray(j.items)) ? j : { items: [], updated_at: null };
    }
  }

  function normalizeFav(it) {
    const b = it.brief || {};
    return {
      key: favKey(it),
      id: it.id || b.id || '',
      url: it.url || b.url || '',
      pdf_url: it.pdf_url || (it.id ? `https://arxiv.org/pdf/${it.id}` : ''),
      title: it.title || '',
      title_cn: b.title_cn || it.title_cn || '',
      summary_cn: b.summary_cn || it.summary_cn || '',
      abstract: it.abstract || '',
      insight: it.insight || '',
      why: b.why || '',
      verdict: b.verdict || '',
      dims: it.dims || [],
      source_name: it.source_name || '',
      date: it.date || '',
      added_at: new Date().toISOString(),
    };
  }

  function favBtn(it) {
    const key = favKey(it);
    if (key) favReg[key] = it;
    const on = (S.favorites?.items || []).some(x => favKey(x) === key);
    return `<button class="fav-btn${on ? ' on' : ''}" data-fav="${esc(key)}"
      title="${on ? '取消收藏' : '收藏（仅本人可操作）'}">${on ? '★ 已收藏' : '☆ 收藏'}</button>`;
  }

  let toastTimer;
  function toast(msg, bad) {
    let el = $('#toast');
    if (!el) {
      el = document.createElement('div');
      el.id = 'toast';
      el.className = 'toast';
      document.body.appendChild(el);
    }
    el.textContent = msg;
    el.className = 'toast show' + (bad ? ' bad' : '');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.className = 'toast'; }, 2400);
  }

  async function toggleFavorite(it, btn) {
    const token = getToken();
    if (!token) {
      openTokenModal(() => toggleFavorite(it, btn));
      return;
    }
    btn.disabled = true;
    try {
      const { data, sha } = await favReadRemote(token);
      const items = Array.isArray(data.items) ? data.items : [];
      const key = favKey(it);
      const idx = items.findIndex(x => favKey(x) === key);
      let action;
      if (idx >= 0) { items.splice(idx, 1); action = '已取消收藏'; }
      else { items.unshift(normalizeFav(it)); action = '已收藏'; }
      data.items = items;
      data.updated_at = new Date().toISOString();
      await favWriteRemote(token, data, sha);
      S.favorites = data;
      toast(action);
      render();
    } catch (e) {
      toast('收藏失败：' + e.message, true);
      if (btn.isConnected) btn.disabled = false;
    }
  }

  let pendingFavAction = null;
  function ensureTokenModal() {
    let el = $('#fav-modal');
    if (el) return el;
    el = document.createElement('div');
    el.id = 'fav-modal';
    el.className = 'fav-modal hidden';
    el.innerHTML = `
      <div class="fav-modal-bd"></div>
      <div class="fav-modal-box" role="dialog" aria-modal="true">
        <h3>配置收藏权限</h3>
        <p>收藏需要你本人的 GitHub token，对该仓库有 Contents 写权限：classic token 勾 <code>public_repo</code>，或 fine-grained token 给 Contents: write。token 只保存在这台浏览器，不会上传第三方。</p>
        <input type="password" id="fav-token-input" placeholder="ghp_… 或 github_pat_…" autocomplete="off" spellcheck="false">
        <div class="fav-modal-err" id="fav-modal-err"></div>
        <div class="fav-modal-act">
          <button class="btn" id="fav-modal-cancel">取消</button>
          <button class="btn primary" id="fav-modal-save">保存</button>
        </div>
      </div>`;
    document.body.appendChild(el);
    $('.fav-modal-bd', el).onclick = closeTokenModal;
    $('#fav-modal-cancel', el).onclick = closeTokenModal;
    $('#fav-modal-save', el).onclick = saveToken;
    $('#fav-token-input', el).onkeydown = (e) => { if (e.key === 'Enter') saveToken(); };
    return el;
  }
  function openTokenModal(after) {
    pendingFavAction = after || null;
    const el = ensureTokenModal();
    el.classList.remove('hidden');
    const inp = $('#fav-token-input', el);
    inp.value = getToken();
    $('#fav-modal-err', el).textContent = '';
    setTimeout(() => inp.focus(), 0);
  }
  function closeTokenModal() {
    $('#fav-modal')?.classList.add('hidden');
    pendingFavAction = null;
  }
  async function saveToken() {
    const inp = $('#fav-token-input');
    const t = inp.value.trim();
    if (!t) { $('#fav-modal-err').textContent = '请输入 token'; return; }
    const after = pendingFavAction;
    setToken(t);
    closeTokenModal();
    toast('token 已保存到本机浏览器');
    await loadFavorites();
    render();
    if (after) await after();
  }

  function viewFavorites() {
    const token = getToken();
    const items = S.favorites?.items || [];
    const cfg = token
      ? `<div class="fav-cfg ok"><span>✓ 已配置本人 token（仅存本机浏览器；写权限由 GitHub 仓库校验）</span>
           <button class="btn" id="fav-logout">移除 token</button></div>`
      : `<div class="fav-cfg"><span>收藏只有你能增删：需你本人的 GitHub token 才能写入仓库。</span>
           <button class="btn primary" id="fav-login">配置 token</button></div>`;
    const cards = items.map(f => {
      const key = favKey(f);
      favReg[key] = f;
      const v = f.verdict || '';
      const au = String(f.authors || '').split(',').slice(0, 3).join(',');
      return `<article class="brief">
        <div class="brief-h">
          ${v ? `<span class="vtag ${vCls[v] || 'v-inc'}">${esc(v)}</span>` : ''}
          <h3><a href="${esc(f.url)}" target="_blank" rel="noopener">${esc(f.title_cn || f.title)}</a></h3>
          <span class="chip src">${esc(f.source_name || '')}</span>
        </div>
        <div class="brief-orig">${esc(f.title)}${au ? ' · ' + esc(au) : ''} · ${esc(f.date)}</div>
        <p class="brief-s">${esc(f.summary_cn || f.abstract || '')}</p>
        ${f.why ? `<div class="brief-why ${vCls[v] || 'v-inc'}"><b>判断</b>${esc(f.why)}</div>` : ''}
        <div class="card-foot">${chipDims(f.dims)}${favBtn(f)}
          <span style="margin-left:auto">收藏于 ${esc((f.added_at || '').slice(0, 10))}</span></div>
      </article>`;
    }).join('');
    return `<div class="sec-head"><h2>收藏 · ${items.length} 篇</h2><a href="#/">← 首页</a></div>
      <p class="lede">收藏夹只你一人可增删：写入经由 GitHub 仓库权限校验；列表对所有访客只读可见。
        在「中文速递 / Daily」卡片上点 ☆ 收藏，再从这里找回。</p>
      ${cfg}
      ${cards ? `<div class="brieflist">${cards}</div>`
        : '<div class="empty">还没有收藏。去「中文速递」或「Daily」点 ☆ 收藏一篇试试。</div>'}`;
  }

  /* ---------- 学习路径（轻量 Markdown 渲染） ---------- */
  function md2html(md) {
    const lines = md.split('\n');
    let out = [], inList = false, inTable = false, tblRows = [];
    const inline = (t) => esc(t)
      .replace(/`([^`]+)`/g, '<code>$1</code>')
      .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
      .replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
    const flush = () => {
      if (inList) { out.push('</ul>'); inList = false; }
      if (inTable) {
        const head = tblRows[0] || [];
        const body = tblRows.slice(2);
        out.push('<div class="tblwrap"><table><thead><tr>' +
          head.map(c => `<th>${inline(c)}</th>`).join('') + '</tr></thead><tbody>' +
          body.map(r => '<tr>' + r.map(c => `<td>${inline(c)}</td>`).join('') + '</tr>').join('') +
          '</tbody></table></div>');
        inTable = false; tblRows = [];
      }
    };
    for (const raw of lines) {
      const line = raw.trimEnd();
      if (/^\|/.test(line)) {
        if (inList) { flush(); }
        inTable = true; tblRows.push(line.replace(/^\||\|$/g, '').split('|').map(c => c.trim()));
        continue;
      }
      if (inTable && !/^\|/.test(line)) flush();
      if (!line.trim()) { flush(); continue; }
      if (/^---+\s*$/.test(line)) { flush(); out.push('<hr>'); continue; }
      const h = line.match(/^(#{1,4})\s+(.*)$/);
      if (h) { flush(); const n = h[1].length; out.push(`<h${n}>${inline(h[2])}</h${n}>`); continue; }
      const li = line.match(/^[-*]\s+(.*)$/);
      if (li) { if (!inList) { out.push('<ul>'); inList = true; } out.push(`<li>${inline(li[1])}</li>`); continue; }
      const ol = line.match(/^\d+\.\s+(.*)$/);
      if (ol) { if (!inList) { out.push('<ul class="ord">'); inList = true; } out.push(`<li>${inline(ol[1])}</li>`); continue; }
      flush();
      out.push(`<p>${inline(line)}</p>`);
    }
    flush();
    return out.join('\n');
  }

  const vCls = { '新范式': 'v-new', '增量': 'v-inc', '存疑': 'v-doubt' };

  function viewLearn() {
    const pin = S.catalog?.pinned;
    const pinSec = (pin?.items || []).length ? `
      <section class="sec">
        <div class="sec-head"><h2>精读清单 · 常驻 ${pin.items.length} 篇</h2>
          <span style="font-size:12.5px;color:var(--ink-3)">手工维护，不随每日轮换</span></div>
        <p class="lede">${esc(pin.note || '')}</p>
        <div class="brieflist">${pin.items.map(p => {
          const v = p.verdict || '增量';
          const au = (p.authors || []).slice(0, 3).join(', ')
            + ((p.authors || []).length > 3 ? ' et al.' : '');
          return `<article class="brief">
            <div class="brief-h">
              <span class="vtag ${vCls[v] || 'v-inc'}">${esc(v)}</span>
              <h3><a href="${esc(p.url)}" target="_blank" rel="noopener">${esc(p.title_cn || p.title)}</a></h3>
              <span class="chip src">${esc(p.venue || '')}</span>
            </div>
            <div class="brief-orig">${esc(p.title)} · ${esc(au)} · ${esc(p.date)}</div>
            <p class="brief-s">${esc(p.summary_cn)}</p>
            ${p.why ? `<div class="brief-why ${vCls[v] || 'v-inc'}"><b>判断</b>${esc(p.why)}</div>` : ''}
            ${p.note ? `<div class="pin-note">${esc(p.note)}</div>` : ''}
            <div class="card-foot"><span class="chip">常驻精读</span>
              <a class="dl" href="${esc(p.pdf_url)}" target="_blank" rel="noopener">PDF</a>
              <span style="margin-left:auto">${esc(p.added_at || '')}</span></div>
          </article>`;
        }).join('')}</div>
      </section>` : '';
    const md = S.pathMd;
    if (!md && !pinSec) return `<div class="empty">学习路径尚未生成。</div>`;
    return `<div class="sec-head"><h2>Agentic RL 学习路径</h2><a href="#/">← 首页</a></div>
      ${pinSec}
      ${md ? `<section class="sec"><div class="sec-head"><h2>路径正文</h2></div>
        <article class="prose">${md2html(md)}</article></section>` : ''}`;
  }


  /* ---------- 中文速递 ---------- */
  function viewBrief() {
    const t = S.today;
    if (!t) return `<div class="empty">今日暂无数据。</div>`;
    const list = (t.items || []).filter(i => i.brief);
    if (!list.length) {
      return `<div class="sec-head"><h2>中文速递</h2><a href="#/">← 首页</a></div>
        <div class="empty">今日尚未生成速递。可能是未配置 LLM，或今日无 memory 维度论文。</div>`;
    }
    const vCls = { '新范式': 'v-new', '增量': 'v-inc', '存疑': 'v-doubt' };
    const order = { '新范式': 0, '存疑': 1, '增量': 2 };
    const sorted = [...list].sort((a, b) =>
      (order[a.brief.verdict] ?? 3) - (order[b.brief.verdict] ?? 3));
    const vCount = {};
    list.forEach(i => { const v = i.brief.verdict || '增量'; vCount[v] = (vCount[v] || 0) + 1; });

    const cards = sorted.map(it => {
      const b = it.brief;
      const dims = chipDims(it.dims);
      const v = b.verdict || '增量';
      return `<article class="brief">
        <div class="brief-h">
          <span class="vtag ${vCls[v] || 'v-inc'}">${esc(v)}</span>
          <h3><a href="${esc(it.url)}" target="_blank" rel="noopener">${esc(b.title_cn)}</a></h3>
          <span class="chip src">${esc(it.source_name)}</span>
        </div>
        <div class="brief-orig">${esc(it.title)}</div>
        <p class="brief-s">${esc(b.summary_cn)}</p>
        ${b.why ? `<div class="brief-why ${vCls[v] || 'v-inc'}"><b>判断</b>${esc(b.why)}</div>` : ''}
        <div class="card-foot">${dims}${favBtn(it)}<span style="margin-left:auto">${esc(it.date)}</span></div>
      </article>`;
    }).join('');
    const vSummary = ['新范式', '存疑', '增量']
      .filter(v => vCount[v]).map(v => `${v} ${vCount[v]}`).join(' · ');
    return `
    <div class="sec-head"><h2>中文速递 · ${esc(t.date)}</h2><a href="#/">← 首页</a></div>
    <p class="lede">聚焦 memory 方向的 ${list.length} 篇，中文标题 + 摘要转述。
      与「点睛」的分工：速递回答<b>这篇讲了什么</b>，点睛回答<b>这篇值不值得信</b>。
      按判断排序：<b>${vSummary}</b>。新范式与存疑排在前面，增量沉底。</p>
    <div class="brieflist">${cards}</div>`;
  }

  /* ---------- 路由 ---------- */
  const routes = {
    '': viewHome, '/': viewHome, '/papers': viewPapers,
    '/daily': viewDaily, '/dims': viewDims, '/archive': viewArchive,
    '/data': viewData, '/benchmarks': viewBench, '/learn': viewLearn, '/brief': viewBrief,
    '/favorites': viewFavorites,
  };

  function render() {
    const raw = location.hash.replace(/^#/, '') || '/';
    const path = raw.split('?')[0];
    const fn = routes[path] || viewHome;
    app.innerHTML = fn();
    document.querySelectorAll('.nav-links a').forEach(a => {
      const h = a.getAttribute('href') || '';
      a.classList.toggle('active', h === '#' + path || (path === '/' && h === '#/'));
    });
    window.scrollTo(0, 0);

    app.querySelectorAll('[data-dim]').forEach(el => {
      el.onclick = () => { flt.dim = el.dataset.dim; render(); };
    });
    app.querySelectorAll('[data-track]').forEach(el => {
      el.onclick = () => { dflt.track = el.dataset.track; render(); };
    });
    app.querySelectorAll('[data-kind]').forEach(el => {
      el.onclick = () => { bflt.kind = el.dataset.kind; render(); };
    });
    app.querySelectorAll('[data-fav]').forEach(el => {
      el.onclick = () => toggleFavorite(favReg[el.dataset.fav] || { url: el.dataset.fav }, el);
    });
    const login = $('#fav-login');
    if (login) login.onclick = () => openTokenModal(async () => { await loadFavorites(); render(); });
    const logout = $('#fav-logout');
    if (logout) logout.onclick = () => {
      setToken('');
      toast('已移除本机 token（收藏列表仍可公开查看）');
      render();
    };
    const q = $('#q');
    if (q) {
      q.oninput = (e) => {
        flt.q = e.target.value;
        clearTimeout(q._t);
        q._t = setTimeout(() => { render(); $('#q')?.focus(); }, 220);
      };
    }
  }

  async function boot() {
    S.meta = await getJSON('./data/meta.json');
    S.archive = await getJSON('./data/archive.json');
    S.papers = await getJSON('./data/papers.json');
    S.catalog = await getJSON('./data/catalog.json');
    await loadFavorites();
    try { const r = await fetch('./config/agentic-rl-path.md'); S.pathMd = r.ok ? await r.text() : ''; }
    catch { S.pathMd = ''; }
    const latest = S.archive?.days?.[0]?.date;
    if (latest) S.today = await getJSON(`./data/daily/${latest}.json`);

    if (S.meta?.repo_url) $('#repo-link').href = S.meta.repo_url;
    $('#foot-meta').textContent =
      `${S.meta?.title || 'Context Window'} · 累计 ${S.meta?.stats?.total ?? 0} 篇 · 更新于 ${S.meta?.stats?.updated_at || '—'}`;
    render();
  }

  window.addEventListener('hashchange', render);
  boot();
})();
