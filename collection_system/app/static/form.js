(function () {
  const f = document.getElementById('f');
  if (!f) return;
  const sid = f.dataset.sid, home = f.dataset.home;
  const saved = document.getElementById('saved');
  const btn = document.getElementById('submitBtn');
  let timer = null;

  function collect() {
    const data = {};
    f.querySelectorAll('.q').forEach(q => {
      const k = q.dataset.key;
      if (q.dataset.type === 'scale') {
        const c = q.querySelector('input:checked');
        if (c) data[k] = parseInt(c.value, 10);
      } else {
        data[k] = q.querySelector('textarea').value;
      }
    });
    return data;
  }
  async function save() {
    try {
      const r = await api('/api/form/' + sid, {data: collect()});
      saved.textContent = '保存しました ' + new Date().toLocaleTimeString('ja-JP', {hour: '2-digit', minute: '2-digit'});
    } catch (e) { saved.textContent = '保存できませんでした：' + e.message; }
  }
  function later() { clearTimeout(timer); saved.textContent = '保存中…'; timer = setTimeout(save, 700); }
  // Time on the page (2026-12-06): a heartbeat every 30 s while the page is visible, like ①. The server counts the
  // real time between heartbeats; every error is ignored, so this never gets in the way of answering.
  if (!f.dataset.submitted) {
    const tick = start => {
      try {
        fetch('/api/form/' + sid + '/tick', {method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({start: !!start}), credentials: 'same-origin', keepalive: true}).catch(() => {});
      } catch (e) { /* ignore */ }
    };
    tick(true);
    setInterval(() => { if (document.visibilityState === 'visible') tick(false); }, 30000);
    // shown again: new baseline; hidden: credit the time up to now
    document.addEventListener('visibilitychange', () => tick(document.visibilityState === 'visible'));
  }

  f.addEventListener('change', e => { e.target.closest('.q')?.classList.remove('missing'); later(); });
  f.addEventListener('input', e => { if (e.target.tagName === 'TEXTAREA') later(); });

  if (btn) btn.addEventListener('click', async () => {
    clearTimeout(timer);
    try {
      await api('/api/form/' + sid, {data: collect(), submit: true});
      location.href = home + '?msg=' + encodeURIComponent('提出しました。ありがとうございました。');
    } catch (e) {
      const missing = (e.data && e.data.missing) || [];
      if (missing.length) {
        f.querySelectorAll('.q').forEach(q => {
          const lab = q.querySelector('.label').textContent;
          if (missing.some(m => lab.includes(m))) q.classList.add('missing');
        });
        const first = f.querySelector('.q.missing');
        if (first) first.scrollIntoView({behavior: 'smooth', block: 'center'});
        toast('未回答の項目があります（' + missing.length + '件）', true);
      } else toast(e.message, true);
    }
  });
})();
