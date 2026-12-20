/* ① time-point evaluation: watch the recording once, rate fixed check points when playback stops there,
   and pick + rate impressive moments on the spot. Shared by the web app (tp.js adapter) and the demo page.

   mountTP({root, video, utts, duration, points, items, nSelf, minHalf, minGap, dueText, api, toast, ask, onDone, laterHTML,
            minSec, activeSec, sameWarn, who, helpHTML})
     minSec    : submit only after this many seconds on the page (counted by the server from api.tick heartbeats; optional)
     sameWarn  : ask before submitting when at least this many points have all six ratings equal (optional)
     who       : 'client' (default, ①) or 'counselor' (④, 2026-12-09: the counsellor rates the client's state at the
                 fixed points of their own session; nSelf 0, A items only, same player, stop points and navigation)
     helpHTML  : the <li> items of 「評価のしかた」 (optional; replaces the client's text)
     jumpLead  : seconds; adds 「次の確認ポイントへ」 (plays from this long before the next unrated check point, which then
                 stops as usual) and makes 「評価して…」 jump there too (optional; ④, 2026-12-09)
     utts   : [{idx, speaker: 'client'|'counselor', start, end, text, is_bc}]
     points : [{id, kind: 'fixed'|'self', utt_idx, t, rating: {a1..b3, reasons, reason_other, comment}}]
     api    : {add(utt_idx) -> Promise<point>, remove(id) -> Promise, rate(id, patch) -> Promise, submit() -> Promise,
               tick({start}) -> Promise<{active_sec}> (optional)}
*/
function mountTP(o) {
  const DUR = o.duration, NS = o.nSelf, MH = o.minHalf, MG = o.minGap;
  const KEYS = o.items.tp.map(i => i.key);
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const fmt = x => { x = Math.round(x || 0); return Math.floor(x / 60) + ':' + String(x % 60).padStart(2, '0'); };
  const isCo = u => u.speaker === 'counselor' || u.speaker === 'co';
  const TURNS = o.utts.filter(u => !u.is_bc);
  const POS = new Map(TURNS.map((u, i) => [u.idx, i]));
  let P = o.points.map(p => Object.assign({}, p, {rating: p.rating || {reasons: []}}));
  P.forEach(p => { p.rating.reasons = p.rating.reasons || []; });
  let active = null, mode = null, returnTo = 0, stopAt = null, lastT = 0, nowIdx = -1;
  const timers = {}, pending = {};
  const MIN_SEC = o.minSec || 0, SAME_WARN = o.sameWarn || 0;
  const CO = o.who === 'counselor';
  const L = CO ? {coLine: 'あなた（カウンセラー）', clLine: 'クライエント', target: '▲ この発言を聞き終えた時点（クライエントが話し始める前）について評価してください', tagA: 'クライエントの状態'}
               : {coLine: 'カウンセラー', clLine: 'あなた（クライエント）', target: '▲ この発言を聞き終えた時点（あなたが話し始める前）について評価してください', tagA: 'あなたの状態'};
  const HAS_B = o.items.tp.some(i => i.group === 'B');
  const LEAD = o.jumpLead || 0;
  let activeSec = o.activeSec || 0, shownAt = performance.now();   // time on the page; corrected by every heartbeat
  const spent = () => activeSec + (document.visibilityState === 'visible' ? (performance.now() - shownAt) / 1000 : 0);
  const sameAll = p => KEYS.every(k => p.rating[k] !== null && p.rating[k] !== undefined && p.rating[k] === p.rating[KEYS[0]]);

  const complete = p => KEYS.every(k => p.rating[k] !== null && p.rating[k] !== undefined) && (p.kind !== 'self' || p.rating.reasons.length > 0);
  const missingN = p => KEYS.filter(k => p.rating[k] === null || p.rating[k] === undefined).length + (p.kind === 'self' && !p.rating.reasons.length ? 1 : 0);
  const byId = id => P.find(p => String(p.id) === String(id));  // ids may be numbers (local) or strings (Firestore)
  function ctx(p) {
    const i = POS.get(p.utt_idx), cur = TURNS[i], prev = TURNS[i - 1] || null, next = TURNS[i + 1] || null;
    return {cur, prev, next, from: Math.max(prev ? prev.start : cur.start, cur.start - 45, 0), to: next ? Math.min(next.end, cur.end + 20) : cur.end + 3};
  }
  function status() {
    const self = P.filter(p => p.kind === 'self'), fixed = P.filter(p => p.kind === 'fixed');
    const first = self.filter(p => p.t < DUR / 2).length, second = self.length - first;
    const done = P.filter(complete).length;
    return {self: self.length, first, second, fixed: fixed.length, fixedDone: fixed.filter(complete).length, done, total: P.length,
      ok: self.length === NS && first >= MH && second >= MH && done === P.length};
  }
  const fixedSet = () => new Set(P.filter(p => p.kind === 'fixed').map(p => p.utt_idx));

  // ---------------------------------------------------------------- markup
  const bip = it => `<div class="ritem"><div class="lab">${it.key.toUpperCase()}　${esc(it.label)}</div><div class="bip">
    <div class="ends"><span class="l">← ${esc(it.neg)}</span><span class="r">${esc(it.pos)} →</span></div>
    <div class="seg">${o.items.scale7.map(([v, l]) => `<input type="radio" class="${v < 0 ? 'n' : v > 0 ? 'p' : 'z'}" id="tp-${it.key}_${v}" name="tp-${it.key}" value="${v}">
      <label for="tp-${it.key}_${v}"><b>${v > 0 ? '+' : ''}${v}</b>${v === 0 ? 'どちらでも<br>ない' : l}</label>`).join('')}</div></div></div>`;
  const anyDone = P.some(complete);
  o.root.innerHTML = `
  <details class="card help" id="tp-help" ${anyDone ? '' : 'open'}><summary><b>評価のしかた</b>（はじめにお読みください）</summary>
    <ul style="margin:8px 0 0;padding-left:20px">${o.helpHTML || `
      <li>録画を最初から再生してください。<b>確認ポイント（${P.filter(p => p.kind === 'fixed').length}か所）</b>に来ると自動で止まるので、その時点について評価してください。</li>
      <li>それとは別に、<b>印象に残った場面</b>があったら「＋ この場面を選んで評価」を押して、<b>その場で</b>評価してください。合計 ${NS} か所、良かった場面・そうでなかった場面の両方から${MH ? `、前半・後半それぞれ ${MH} か所以上` : ''}選んでください（選んだ場面どうしは ${MG} 秒以上離してください）。</li>
      <li>評価するのは、<b>カウンセラーの発言を聞き終えた時点（あなたが話し始める前）</b>です。役として感じたことでお答えください。<br>
        <b>A は、その言葉を聞いたあとの「あなた自身の状態」</b>（気持ち・緊張・もっと話したいか）、<b>B は「その言葉そのもの」への評価</b>です。
        たとえば「言葉は気持ちに合っていた（B は＋）けれど、まだ緊張していて話しにくい（A は−）」のように、A と B が違うこともあります。項目ごとに考えてお答えください。</li>
      <li>セッションの中で気持ちがどう変わっていったかがわかるように、<b>場面ごとの違い</b>を数字に表してください。</li>
      <li><b>少しでもどちらかに傾いていれば ±1 以上を選んでください。0 は本当にどちらでもない時だけ選んでください。</b></li>
      <li>録画を見ながら、ていねいに評価してください（約40〜50分）。${MIN_SEC ? `<b>評価には${Math.round(MIN_SEC / 60)}分以上かけていただくようお願いしており、${Math.round(MIN_SEC / 60)}分たつと提出できます</b>（このページを開いている時間です。途中で閉じても、それまでの時間は記録されます）。` : ''}</li>
      <li>入力は自動で保存されます。途中でやめても続きから再開できます。期限：${esc(o.dueText)}</li>`}</ul></details>
  <div class="chips" id="tp-chips"></div>
  <div class="tp"><div class="left">
    <div id="tp-vslot"></div>
    <div class="tl" id="tp-tl"><div class="tl-track"></div><div class="tl-half"></div><div class="tl-now" id="tp-now"></div><div id="tp-marks"></div></div>
    <div class="tl-legend"><span><i class="lg fx"></i>確認ポイント</span>${NS ? '<span><i class="lg sf"></i>自分で選んだ場面</span>' : ''}<span><i class="lg dn"></i>塗りつぶし＝評価済み</span><span class="tl-tip">印をクリックすると、その場面の評価を開きます</span></div>
    ${LEAD ? `<div class="row" style="margin:12px 0"><button class="btn big" type="button" id="tp-next">▶ 次の確認ポイントへ</button><span class="muted small">まだ評価していない次の確認ポイントの${Math.round(LEAD / 60) >= 1 ? Math.round(LEAD / 60) + '分' : LEAD + '秒'}前から再生し、確認ポイントで自動で止まります</span></div>` : ''}
    <div class="row" style="margin:12px 0"${NS ? '' : ' hidden'}><button class="btn big" type="button" id="tp-pick">＋ この場面を選んで評価</button><span class="muted small" id="tp-pickhint">再生位置の直前のカウンセラー発言を選びます</span></div>
  </div><div style="min-width:0">
    <div id="tp-trwrap">
      <div class="row" style="justify-content:space-between;margin-bottom:6px"><b>文字起こし</b><label class="small"><input type="checkbox" id="tp-follow" checked> 再生位置に合わせてスクロール</label></div>
      <div class="transcript" id="tp-tr"></div>
      <p class="muted small">時刻をクリックすると、その位置から再生します。カウンセラーの発言の「選ぶ」から場面を選ぶこともできます。文字起こしは自動作成のため、誤りを含むことがあります。</p>
    </div>
    <div class="card rcard" id="tp-card" hidden>
      <div class="row" style="justify-content:space-between;align-items:flex-start"><h2 style="margin:0" id="tp-phead"></h2><span id="tp-ptag"></span></div>
      <div class="ctx" id="tp-ctx"></div>
      <div class="row" style="margin:10px 0 2px"><button class="btn sm" type="button" id="tp-replay">▶ この場面をもう一度再生</button><span class="muted small" id="tp-range"></span></div>
      <h3>A．<span class="tag-ab">${L.tagA}</span> ${esc(o.items.titles.A)}</h3>${o.items.tp.filter(i => i.group === 'A').map(bip).join('')}
      ${HAS_B ? `<h3>B．<span class="tag-ab">言葉への評価</span> ${esc(o.items.titles.B)}</h3>${o.items.tp.filter(i => i.group === 'B').map(bip).join('')}` : ''}
      <div id="tp-self" hidden><h3>この場面を選んだ理由（あてはまるものすべて）</h3>
        <div class="reasons">${o.items.reasons.map(([k, l]) => `<label><input type="checkbox" name="tp-reason" value="${k}"> ${esc(l)}</label>`).join('')}</div>
        <input type="text" id="tp-reason_other" placeholder="「その他」の内容" style="width:100%;margin-top:6px" maxlength="200" hidden>
        <input type="text" id="tp-comment" placeholder="ひとこと（任意）：この場面でどう感じたか" style="width:100%;margin-top:8px" maxlength="300">
        <p class="small muted" style="margin:4px 0 0">ひとことは任意ですが、研究にとても役立つので、できればお書きください。</p>
        <p style="margin:10px 0 0"><button class="btn sm ghost" type="button" id="tp-unpick">この場面の選択を取り消す</button></p></div>
      <div class="row" style="justify-content:flex-end;margin-top:16px"><span class="small muted" id="tp-left"></span><button class="btn" type="button" id="tp-close"></button></div>
    </div>
  </div></div>
  <div class="formbar static"><span class="saved" id="tp-progress"></span>
    <span class="small muted" id="tp-waitnote" hidden style="max-width:300px;line-height:1.4">ていねいに評価していただくため、このページを開いてから${Math.round(MIN_SEC / 60)}分たつと提出できます。</span>
    <button class="btn big" type="button" id="tp-submit" disabled>すべて提出する</button>${o.laterHTML || ''}</div>`;
  const $ = id => o.root.querySelector('#' + id);
  const v = o.video;
  $('tp-vslot').replaceWith(v);
  v.insertAdjacentHTML('afterend', o.vidmsgHTML || '');

  // ---------------------------------------------------------------- transcript
  function renderTranscript() {
    const fx = fixedSet(), self = new Map(P.filter(p => p.kind === 'self').map(p => [p.utt_idx, p]));
    const fxMap = new Map(P.filter(p => p.kind === 'fixed').map(p => [p.utt_idx, p]));
    let half = false, html = '';
    for (const u of o.utts) {
      if (!half && !u.is_bc && u.start >= DUR / 2) { html += '<div class="half">ここから後半</div>'; half = true; }
      const co = isCo(u), s = self.get(u.idx), f = fxMap.get(u.idx);
      let act = '';
      if (co && !u.is_bc) {
        if (f) act = `<button type="button" class="ptag fx ${complete(f) ? 'dn' : ''}" data-open="${f.id}">確認ポイント</button>`;
        else if (s) act = `<button type="button" class="ptag sf ${complete(s) ? 'dn' : ''}" data-open="${s.id}">選んだ場面</button>`;
        else if (NS) act = `<button class="btn sm ghost pick" type="button" data-pick="${u.idx}">選ぶ</button>`;
      }
      html += `<div class="utt ${co ? 'co' : 'cl'}${u.is_bc ? ' bc' : ''}${s ? ' chosen' : ''}" data-idx="${u.idx}">
        <button type="button" class="t" data-seek="${u.start}">${fmt(u.start)}</button>
        <span class="x" data-seek="${u.start}"><span class="sp">${co ? 'カウンセラー' : 'クライエント'}</span>${esc(u.text)}</span><span>${act}</span></div>`;
    }
    $('tp-tr').innerHTML = html;
    nowIdx = -1;
  }

  // ---------------------------------------------------------------- status, timeline
  function paint() {
    const st = status();
    $('tp-chips').innerHTML =
      `<span class="chip ${st.fixedDone === st.fixed ? 'ok' : ''}">確認ポイント 評価済み ${st.fixedDone} / ${st.fixed}</span>` + (!NS ? '' :
      `<span class="chip ${st.self === NS ? 'ok' : ''}">自分で選んだ場面 ${st.self} / ${NS}</span>` +
      (!MH ? '' : `<span class="chip ${st.first >= MH ? 'ok' : 'ng'}">前半 ${st.first}（${MH}以上）</span>` +
      `<span class="chip ${st.second >= MH ? 'ok' : 'ng'}">後半 ${st.second}（${MH}以上）</span>`));
    $('tp-marks').innerHTML = P.slice().sort((a, b) => a.t - b.t).map(p =>
      `<button type="button" class="mk ${p.kind === 'self' ? 'sf' : 'fx'} ${complete(p) ? 'dn' : ''} ${active !== null && String(p.id) === String(active) ? 'on' : ''}" style="left:${(100 * p.t / DUR).toFixed(2)}%"
        data-open="${p.id}" title="${fmt(p.t)} ${p.kind === 'self' ? '自分で選んだ場面' : '確認ポイント'}${complete(p) ? '（評価済み）' : ''}" aria-label="${fmt(p.t)} ${p.kind === 'self' ? '自分で選んだ場面' : '確認ポイント'}"></button>`).join('');
    const need = [];
    if (st.self < NS) need.push(`場面をあと ${NS - st.self} か所選ぶ`);
    if (st.first < MH) need.push(`前半からあと ${MH - st.first} か所`);
    if (st.second < MH) need.push(`後半からあと ${MH - st.second} か所`);
    if (st.done < st.total) need.push(`未評価 ${st.total - st.done} か所`);
    // the time left is shown only on the submit button (not in the to-do list, so nobody hurries the ratings)
    const left = Math.max(0, MIN_SEC - spent());
    $('tp-progress').textContent = need.length ? '提出まで：' + need.join('、') : left > 0 ? 'すべて評価しました' : 'すべて評価しました。提出してください';
    $('tp-submit').disabled = !st.ok || left > 0;
    $('tp-submit').textContent = left > 0 ? `あと約${Math.ceil(left / 60)}分で提出できます` : 'すべて提出する';
    $('tp-waitnote').hidden = !(left > 0);
    $('tp-pick').disabled = st.self >= NS;
    $('tp-pickhint').textContent = st.self >= NS ? `${NS} か所選びました。入れ替える場合は、選んだ場面を開いて取り消してください` : '再生位置の直前のカウンセラー発言を選びます';
  }

  // ---------------------------------------------------------------- rating card
  function line(u, cls, note) {
    if (!u) return '';
    const co = isCo(u);
    return `<div class="line ${co ? 'co' : 'cl'} ${cls}"><span class="sp">${co ? L.coLine : L.clLine}</span><span class="muted small">${fmt(u.start)}</span>　${esc(u.text)}${note ? `<div class="small muted" style="margin-top:4px">${note}</div>` : ''}</div>`;
  }
  function refreshCard() {
    const p = byId(active); if (!p) return;
    const n = missingN(p);
    $('tp-left').textContent = n ? `未回答 ${n} 項目` : '';
    $('tp-close').textContent = mode === 'browse' ? '閉じる' : LEAD ? (n ? 'あとで評価して次の確認ポイントへ ▶' : '評価して次の確認ポイントへ ▶')
      : (n ? 'あとで評価して再生を続ける ▶' : '評価して再生を続ける ▶');
    $('tp-close').classList.toggle('ghost', mode !== 'browse' && n > 0);
  }
  function open(id, how) {
    flush();
    const p = byId(id); if (!p) return;
    if (!active) returnTo = v.currentTime;
    active = id; mode = how;
    const c = ctx(p), idx = P.filter(x => x.kind === p.kind).sort((a, b) => a.t - b.t).indexOf(p) + 1;
    $('tp-phead').textContent = `${p.kind === 'self' ? '自分で選んだ場面' : '確認ポイント'} ${idx}　（${fmt(p.t)}）`;
    $('tp-ptag').innerHTML = p.kind === 'self' ? '<span class="tag-self">あなたが選んだ場面</span>' : '';
    $('tp-ctx').innerHTML = line(c.prev, 'dim') + line(c.cur, 'target', L.target) + line(c.next, 'dim');
    $('tp-range').textContent = `${fmt(c.from)} 〜 ${fmt(c.to)}`;
    KEYS.forEach(k => o.root.querySelectorAll(`input[name="tp-${k}"]`).forEach(el => { el.checked = p.rating[k] !== null && p.rating[k] !== undefined && +el.value === p.rating[k]; }));
    $('tp-self').hidden = p.kind !== 'self';
    o.root.querySelectorAll('input[name="tp-reason"]').forEach(el => { el.checked = p.rating.reasons.includes(el.value); });
    $('tp-reason_other').value = p.rating.reason_other || ''; $('tp-comment').value = p.rating.comment || '';
    $('tp-reason_other').hidden = !p.rating.reasons.includes('other');
    $('tp-trwrap').hidden = true; $('tp-card').hidden = false;
    stopAt = null;
    if (how === 'browse') { v.pause(); try { v.currentTime = c.from; } catch (e) {} }
    refreshCard(); paint();
    if (window.innerWidth < 980) $('tp-card').scrollIntoView({behavior: 'smooth', block: 'start'});
  }
  function close(resume) {
    flush();
    const p = byId(active), wasMode = mode;
    active = null; mode = null; stopAt = null;
    $('tp-card').hidden = true; $('tp-trwrap').hidden = false;
    renderTranscript(); paint();
    if (p) { try { v.currentTime = wasMode === 'browse' ? returnTo : Math.max(returnTo, p.t); } catch (e) {} }
    lastT = v.currentTime;
    if (resume && wasMode !== 'browse') v.play().catch(() => {});
  }

  // ---------------------------------------------------------------- saving
  function save(p, patch) {
    return Promise.resolve(o.api.rate(p.id, patch)).then(() => { refreshCard(); paint(); },
      e => o.toast('保存できませんでした：' + (e && e.message || ''), true));
  }
  function queueText(p, key, val) {
    const k = p.id + ':' + key;
    pending[k] = [p, key, val];
    clearTimeout(timers[k]);
    timers[k] = setTimeout(() => { delete pending[k]; save(p, {[key]: val}); }, 500);
  }
  function flush() {
    Object.keys(pending).forEach(k => { clearTimeout(timers[k]); const [p, key, val] = pending[k]; delete pending[k]; save(p, {[key]: val}); });
  }
  o.root.querySelectorAll('.ritem input[type=radio]').forEach(el => el.addEventListener('change', () => {
    const p = byId(active); if (!p) return; const key = el.name.slice(3);
    p.rating[key] = +el.value; save(p, {[key]: +el.value});
  }));
  o.root.querySelectorAll('input[name="tp-reason"]').forEach(el => el.addEventListener('change', () => {
    const p = byId(active); if (!p) return;
    p.rating.reasons = Array.from(o.root.querySelectorAll('input[name="tp-reason"]:checked')).map(c => c.value);
    $('tp-reason_other').hidden = !p.rating.reasons.includes('other');
    save(p, {reasons: p.rating.reasons});
  }));
  ['reason_other', 'comment'].forEach(key => $('tp-' + key).addEventListener('input', e => {
    const p = byId(active); if (!p) return; p.rating[key] = e.target.value; queueText(p, key, e.target.value);
  }));
  window.addEventListener('beforeunload', flush);

  // ---------------------------------------------------------------- picking
  async function pick(idx) {
    const u = o.utts.find(x => x.idx === idx), st = status();
    if (!u || !isCo(u) || u.is_bc) return o.toast('カウンセラーの発言を選んでください', true);
    if (fixedSet().has(idx)) { o.toast('この場面は確認ポイントです。そのまま評価してください'); const f = P.find(p => p.kind === 'fixed' && p.utt_idx === idx); return open(f.id, 'browse'); }
    const dup = P.find(p => p.kind === 'self' && p.utt_idx === idx);
    if (dup) return open(dup.id, 'browse');
    if (st.self >= NS) return o.toast(`選べるのは ${NS} か所までです。入れ替える場合は、選んだ場面を開いて取り消してください`, true);
    const near = P.find(p => p.kind === 'self' && Math.abs(p.t - u.end) < MG);
    if (near) return o.toast(`すでに選んだ場面（${fmt(near.t)}）に近すぎます。${MG}秒以上離してください`, true);
    try {
      const np = await o.api.add(idx);
      np.rating = np.rating || {reasons: []}; np.rating.reasons = np.rating.reasons || [];
      P.push(np);
      v.pause(); renderTranscript(); open(np.id, 'pick');
      o.toast(`場面を選びました（${status().self} / ${NS}）。この場面を評価してください`);
    } catch (e) { o.toast(e.message || '選べませんでした', true); }
  }
  $('tp-pick').addEventListener('click', () => {
    const c = TURNS.filter(u => isCo(u) && u.start <= v.currentTime + 0.3);
    if (!c.length) return o.toast('まだカウンセラーの発言がありません。少し再生してから選んでください', true);
    pick(c[c.length - 1].idx);
  });
  $('tp-unpick').addEventListener('click', async () => {
    const p = byId(active); if (!p || p.kind !== 'self') return;
    if (!(await o.ask('この場面の選択を取り消しますか？\nこの場面の評価も削除されます。', '取り消す', true))) return;
    try { await o.api.remove(p.id); P = P.filter(x => String(x.id) !== String(p.id)); active = null; mode = null;
      $('tp-card').hidden = true; $('tp-trwrap').hidden = false; renderTranscript(); paint(); o.toast('選択を取り消しました');
    } catch (e) { o.toast(e.message, true); }
  });
  // 「次の確認ポイントへ」: the first unrated check point after the current position (else the first unrated one)
  function jumpNext() {
    const todo = P.filter(p => p.kind === 'fixed' && !complete(p)).sort((a, b) => a.t - b.t);
    if (!todo.length) { o.toast('すべての確認ポイントを評価しました'); return; }
    const p = todo.find(x => x.t > v.currentTime + 0.5) || todo[0];
    if (active) close(false);
    try { v.currentTime = Math.max(0, p.t - LEAD); } catch (e) {}
    lastT = v.currentTime;
    v.play().catch(() => {});
  }
  if (LEAD) $('tp-next').addEventListener('click', jumpNext);
  $('tp-close').addEventListener('click', () => { if (LEAD && mode !== 'browse') { close(false); jumpNext(); } else close(true); });
  $('tp-replay').addEventListener('click', () => { const p = byId(active); if (!p) return; const c = ctx(p); v.currentTime = c.from; stopAt = c.to; v.play().catch(() => {}); });

  o.root.addEventListener('click', e => {
    const t = e.target.closest('[data-seek],[data-pick],[data-open]');
    if (!t || !o.root.contains(t)) return;
    if (t.dataset.pick !== undefined) pick(+t.dataset.pick);
    else if (t.dataset.open !== undefined) open(t.dataset.open, 'browse');
    else { v.currentTime = +t.dataset.seek; v.play().catch(() => {}); }
  });

  // ---------------------------------------------------------------- playback: follow transcript, stop at check points
  v.addEventListener('timeupdate', () => {
    const t = v.currentTime;
    $('tp-now').style.left = (100 * Math.min(t, DUR) / DUR).toFixed(2) + '%';
    if (stopAt !== null && t >= stopAt) { v.pause(); stopAt = null; }
    if (!active && !v.paused && t > lastT && t - lastT < 3) {
      const hit = P.find(p => p.kind === 'fixed' && !complete(p) && lastT < p.t + 0.4 && t >= p.t + 0.4);
      if (hit) { v.pause(); returnTo = hit.t + 0.5; open(hit.id, 'auto'); o.toast('確認ポイントです。この時点について評価してください'); }
    }
    lastT = t;
    if (!$('tp-trwrap').hidden) {
      let i = -1; for (const u of TURNS) { if (u.start > t) break; i = u.idx; }
      if (i !== nowIdx) {
        const tr = $('tp-tr'); tr.querySelector('.utt.now')?.classList.remove('now'); nowIdx = i;
        const el = tr.querySelector(`.utt[data-idx="${i}"]`);
        if (el) { el.classList.add('now'); if ($('tp-follow').checked) tr.scrollTo({top: el.offsetTop - tr.clientHeight / 2 + el.offsetHeight / 2, behavior: 'smooth'}); }
      }
    }
  });
  v.addEventListener('seeked', () => { lastT = v.currentTime; });
  v.addEventListener('seeking', () => { if (stopAt !== null && active) { const c = ctx(byId(active)); if (v.currentTime < c.from - 1 || v.currentTime > stopAt) stopAt = null; } });

  $('tp-submit').addEventListener('click', async () => {
    flush();
    const same = P.filter(sameAll).sort((a, b) => a.t - b.t);
    if (SAME_WARN && same.length >= SAME_WARN && !(await o.ask(
        `6項目がすべて同じ値の場面が ${same.length} か所あります（${same.slice(0, 8).map(p => fmt(p.t)).join('、')}${same.length > 8 ? ' など' : ''}）。\n` +
        'A（あなたの状態）と B（言葉への評価）は、別のことをお聞きしています。\n\n' +
        'このまま提出する場合は「OK」、見直す場合は「キャンセル」を押してください。', 'このまま提出'))) {
      o.toast('タイムラインの印をクリックすると、その場面の評価を見直せます');
      return;
    }
    if (!(await o.ask('すべての場面の評価を提出しますか？\n提出後は修正できません。', '提出する'))) return;
    try { await o.api.submit(); o.onDone(); } catch (e) { o.toast(e.message, true); }
  });

  async function tick(start) {
    if (!o.api.tick) return;
    try { const r = await o.api.tick({start: !!start}); activeSec = r.active_sec; shownAt = performance.now(); paint(); } catch (e) { /* retried */ }
  }
  if (o.api.tick && MIN_SEC) {
    tick(true);
    setInterval(() => { if (document.visibilityState === 'visible') tick(false); }, 30000);
    setInterval(() => { if (MIN_SEC - spent() > -60) paint(); }, 15000);
    document.addEventListener('visibilitychange', () => {
      tick(document.visibilityState === 'visible');   // shown again: new baseline; hidden: credit the time up to now
    });
  }

  renderTranscript(); paint();
  return {flush};
}
