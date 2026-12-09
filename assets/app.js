/* Context Window — 纯静态前端，hash 路由，无构建步骤 */
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const app = $('#app');
  const S = { meta: null, today: null, archive: null, papers: null };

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
      <div class="card-foot">${chipDims(it.dims)}<span style="margin-left:auto">${esc(it.date)}${repo}</span></div>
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

  /* ---------- 路由 ---------- */
  const routes = {
    '': viewHome, '/': viewHome, '/papers': viewPapers,
    '/daily': viewDaily, '/dims': viewDims, '/archive': viewArchive,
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
