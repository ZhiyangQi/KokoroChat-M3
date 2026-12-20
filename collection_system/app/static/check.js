/* Equipment check: browser support, camera, microphone, speaker (the person confirms a test sound) and the network
   (connects to the call server in a short-lived room of one's own and measures upload, download, delay and packet
   loss with a test picture; nothing is recorded). The result is saved once every step has an answer. */
(function () {
  const $ = id => document.getElementById(id);
  const R = {browser: null, camera: null, mic: null, speaker: null, network: null};
  const LABEL = {browser: 'ブラウザ', camera: 'カメラ', mic: 'マイク', speaker: 'スピーカー（イヤホン）', network: '通信'};
  let stream = null, meterStop = null, saved = false, NETR = null, CAM = null;   // NETR: measured network values; CAM: camera {w, h, fps}; saved with the result

  const netWarn = k => k === 'network' && R.network === 'ok' && !!NETR && NETR.grade === 'warn';   // passes, with advice
  function mark(key, val, msg, stepId) {
    R[key] = val;
    document.querySelectorAll(`[data-res="${key}"]`).forEach(el => {
      el.className = 'ck-res ' + (val === 'ok' ? 'ok' : val === 'ng' ? 'ng' : '');
      el.textContent = val === 'ok' ? `✓ ${LABEL[key]}` : val === 'ng' ? `✕ ${LABEL[key]}` : '';
      if (netWarn(key)) { el.className = 'ck-res warn'; el.textContent = `△ ${LABEL[key]}`; }
    });
    if (msg !== undefined && stepId) { const m = $(stepId).querySelector('[data-msg]'); if (m) m.innerHTML = msg; }
    summary();
  }

  // 1. browser ------------------------------------------------------------------------------------------
  (function () {
    const ua = navigator.userAgent, problems = [];
    if (!window.isSecureContext) problems.push('安全な接続（https）で開かれていません');
    if (!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia)) problems.push('カメラ・マイクを使えないブラウザです');
    if (!window.RTCPeerConnection) problems.push('ビデオ通話（WebRTC）に対応していないブラウザです');
    if (!(window.AudioContext || window.webkitAudioContext)) problems.push('音声の再生に対応していないブラウザです');
    const name = /Edg\//.test(ua) ? 'Microsoft Edge' : /Chrome\//.test(ua) ? 'Google Chrome' : /Firefox\//.test(ua) ? 'Firefox'
      : /Safari\//.test(ua) ? 'Safari' : 'ブラウザ';
    const mobile = /Android|iPhone|iPad|Mobile/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1);  // iPadOS reports a Mac
    if (mobile) problems.unshift('スマートフォン・タブレットでは参加できません');
    if (problems.length) {
      mark('browser', 'ng', problems.join('。') + '。<b>パソコン</b>の最新の Google Chrome、Microsoft Edge、または Safari でもう一度開いてください。', 'st-browser');
    } else {
      mark('browser', 'ok', `${name} で開いています。`, 'st-browser');
    }
  })();

  // 2. camera & microphone --------------------------------------------------------------------------------
  async function listDevices() {
    const devs = await navigator.mediaDevices.enumerateDevices();
    for (const [kind, sel, def] of [['videoinput', $('ck-cam'), 'カメラ'], ['audioinput', $('ck-mic'), 'マイク'], ['audiooutput', $('ck-out'), 'スピーカー']]) {
      const cur = sel.value, list = devs.filter(d => d.kind === kind);
      sel.innerHTML = list.map((d, i) => `<option value="${d.deviceId}">${d.label || def + ' ' + (i + 1)}</option>`).join('');
      if (cur && list.some(d => d.deviceId === cur)) sel.value = cur;
      sel.disabled = !list.length;
    }
    $('ck-out-wrap').hidden = !(HTMLMediaElement.prototype.setSinkId && $('ck-out').options.length > 1);
  }
  function stop() { if (stream) stream.getTracks().forEach(t => t.stop()); stream = null; if (meterStop) meterStop(); meterStop = null; }
  function meter(track) {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const an = ctx.createAnalyser(); an.fftSize = 512;
    ctx.createMediaStreamSource(new MediaStream([track])).connect(an);
    const buf = new Uint8Array(an.fftSize); let run = true, loud = 0;
    $('ck-micmsg').innerHTML = '<b>何か話してみてください。</b>話したときにバーが動けば、マイクは使えています。';
    (function loop() {
      if (!run) return;
      an.getByteTimeDomainData(buf);
      let peak = 0; for (const v of buf) peak = Math.max(peak, Math.abs(v - 128));
      $('ck-level').style.width = Math.min(100, peak / 64 * 100) + '%';
      if (peak > 10) loud++;
      if (loud > 25 && R.mic !== 'ok') { mark('mic', 'ok'); $('ck-micmsg').textContent = 'マイクの音を確認できました。'; }
      requestAnimationFrame(loop);
    })();
    setTimeout(() => { if (run && R.mic !== 'ok') { mark('mic', 'ng'); $('ck-micmsg').innerHTML = '<b>マイクの音が届いていません。</b>マイクを選び直すか、ミュートになっていないか確認して、もう一度「カメラとマイクを確認する」を押してください。'; } }, 15000);
    return () => { run = false; ctx.close(); };
  }
  async function media() {
    stop(); $('ck-perm').hidden = true;
    if (R.mic === 'ng') R.mic = null;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        // the same size the call asks for, so the saved resolution is what the call gets (2026-11-29; was the browser default)
        video: Object.assign({width: {ideal: 1280}, height: {ideal: 720}}, $('ck-cam').value ? {deviceId: {exact: $('ck-cam').value}} : {}),
        audio: $('ck-mic').value ? {deviceId: {exact: $('ck-mic').value}, echoCancellation: true} : {echoCancellation: true},
      });
      const v = $('ck-video'); v.srcObject = stream;
      await listDevices();
      const vt = stream.getVideoTracks()[0], at = stream.getAudioTracks()[0];
      if (vt) {
        try { const cs = vt.getSettings(); CAM = {w: cs.width || 0, h: cs.height || 0, fps: Math.round(cs.frameRate || 0)}; } catch (e) {}
        const done = () => mark('camera', v.videoWidth > 0 ? 'ok' : 'ng');
        if (v.readyState >= 2) done(); else v.onloadeddata = done;
        setTimeout(() => { if (!R.camera) mark('camera', 'ng'); }, 8000);
      } else mark('camera', 'ng');
      if (at) meterStop = meter(at); else mark('mic', 'ng');
      $('ck-media-go').textContent = 'もう一度確認する';
    } catch (e) {
      console.error(e); $('ck-perm').hidden = false; mark('camera', 'ng'); mark('mic', 'ng');
    }
  }
  $('ck-media-go').onclick = media;
  $('ck-cam').onchange = media;
  $('ck-mic').onchange = media;

  // 3. speaker -------------------------------------------------------------------------------------------------
  function chime() {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const dest = ctx.createMediaStreamDestination ? ctx.createMediaStreamDestination() : null;
    const out = HTMLMediaElement.prototype.setSinkId && dest ? dest : ctx.destination;
    [523.25, 659.25, 783.99].forEach((f, i) => {
      const o = ctx.createOscillator(), g = ctx.createGain(), t = ctx.currentTime + i * 0.35;
      o.frequency.value = f; o.type = 'sine';
      g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(0.25, t + 0.03); g.gain.exponentialRampToValueAtTime(0.001, t + 0.6);
      o.connect(g).connect(out); o.start(t); o.stop(t + 0.65);
    });
    if (out === dest) {
      const a = new Audio(); a.srcObject = dest.stream;
      (($('ck-out').value && a.setSinkId) ? a.setSinkId($('ck-out').value) : Promise.resolve()).then(() => a.play()).catch(() => {});
      setTimeout(() => { a.pause(); ctx.close(); }, 1800);
    } else setTimeout(() => ctx.close(), 1800);
  }
  $('ck-beep').onclick = () => { chime(); $('ck-heard').disabled = $('ck-notheard').disabled = false; };
  $('ck-heard').onclick = () => mark('speaker', 'ok', 'テスト音を確認できました。', 'st-speaker');
  $('ck-notheard').onclick = () => mark('speaker', 'ng', '<b>音が聞こえませんでした。</b>パソコンの音量、ミュート、イヤホンの接続（Bluetooth の場合はペアリング）を確認して、もう一度鳴らしてください。', 'st-speaker');
  navigator.mediaDevices && navigator.mediaDevices.enumerateDevices && listDevices().catch(() => {});

  // 4. network ---------------------------------------------------------------------------------------------------
  // Connects to the call server, then measures the connection the way a session uses it: a 720p test picture (noise,
  // not the camera) is sent with the session's settings while a second connection of one's own receives it (~12 s,
  // nothing is recorded). Upload, download, delay (RTT) and packet loss are graded ok / warn (passes, with advice) /
  // ng. If the measurement itself cannot run in this browser, being able to connect is enough to pass.
  // downOk was 1000 until 2026-11-29: 'down' is what the call server sends back, and it starts on a lower layer and raises it
  // slowly, so even fast lines often showed 0.75-0.9 Mbps (360p) in 12 s and got a false 注意. 500 = the 360p layer arrives.
  const NET = {secs: 12, upOk: 1200, upMin: 300, downOk: 500, downMin: 150, lossWarn: 3, lossNg: 10, rttWarn: 300, rttNg: 1000};
  const ADVICE = 'Wi‑Fi のルーターの近くに移動する、できれば有線 LAN を使う、VPN を切る、同じ回線で動画の視聴や大きなダウンロードをしていないか確かめる、などを試してから、もう一度確認してください。';
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const timeout = ms => new Promise((_, rej) => setTimeout(() => rej(new Error('timeout')), ms));
  const med = a => { const b = a.slice().sort((x, y) => x - y); return b.length ? b[b.length >> 1] : null; };
  const mbps = k => k == null ? '—' : (k / 1000).toFixed(1) + ' Mbps';

  function noiseTrack() {   // 1280x720, 15 fps of coarse random noise: the encoder has to use its full bitrate
    const big = document.createElement('canvas'), small = document.createElement('canvas');
    big.width = 1280; big.height = 720; small.width = 320; small.height = 180;
    const g = big.getContext('2d'), sg = small.getContext('2d'), img = sg.createImageData(320, 180);
    const px = new Uint32Array(img.data.buffer);
    const draw = () => {
      for (let i = 0; i < px.length; i++) px[i] = 0xff000000 | (Math.random() * 0xffffff);
      sg.putImageData(img, 0, 0); g.imageSmoothingEnabled = false; g.drawImage(small, 0, 0, 1280, 720);
    };
    draw();
    const timer = setInterval(draw, 66), track = big.captureStream(15).getVideoTracks()[0];
    return {track, stop: () => { clearInterval(timer); track.stop(); }};
  }
  async function txStats(sender) {
    const rep = await sender.getStats(), r = {bytes: 0, sent: 0, lost: 0, rtt: null, rrtt: null, bwe: null};
    let pair = null;
    rep.forEach(s => { if (s.type === 'transport' && s.selectedCandidatePairId) pair = s.selectedCandidatePairId; });
    rep.forEach(s => {
      if (s.type === 'outbound-rtp') { r.bytes += s.bytesSent || 0; r.sent += s.packetsSent || 0; }
      else if (s.type === 'remote-inbound-rtp') { r.lost += Math.max(0, s.packetsLost || 0); if (s.roundTripTime != null) r.rrtt = s.roundTripTime; }
      else if (s.type === 'candidate-pair' && (pair ? s.id === pair : (s.nominated || s.selected) && s.state === 'succeeded')) {
        if (s.currentRoundTripTime != null) r.rtt = s.currentRoundTripTime;
        if (s.availableOutgoingBitrate) r.bwe = s.availableOutgoingBitrate;
      }
    });
    if (r.rtt == null) r.rtt = r.rrtt;
    return r;
  }
  async function rxStats(receiver) {
    const r = {bytes: 0, recv: 0, lost: 0, w: 0, jitter: null};
    (await receiver.getStats()).forEach(s => {
      if (s.type !== 'inbound-rtp' || s.kind === 'audio') return;
      r.bytes += s.bytesReceived || 0; r.recv += s.packetsReceived || 0; r.lost += Math.max(0, s.packetsLost || 0);
      r.w = Math.max(r.w, s.frameWidth || 0); if (s.jitter != null) r.jitter = s.jitter;
    });
    return r;
  }
  function peak(S, k) {   // best 3-second average, in kbit/s (the first seconds are the encoder ramping up)
    let m = 0;
    for (let i = 3; i < S.length; i++) m = Math.max(m, (S[i][k] - S[i - 3][k]) * 8 / (S[i].t - S[i - 3].t));
    return Math.round(m);
  }
  async function measure(LK, tok, tx, cleanup, left) {
    if (!tok.token_rx || !HTMLCanvasElement.prototype.captureStream) throw new Error('unsupported');
    const rx = new LK.Room({adaptiveStream: false, dynacast: false});
    cleanup.push(() => rx.disconnect());
    let onTrack;
    const got = new Promise(res => { onTrack = res; });
    rx.on(LK.RoomEvent.TrackSubscribed, (track, pub) => {
      if (track.kind !== 'video') return;
      try { pub.setVideoQuality(LK.VideoQuality.HIGH); } catch (e) { /* the default is already high */ }
      onTrack(track);
    });
    await Promise.race([rx.connect(tok.url, tok.token_rx), timeout(20000)]);
    const noise = noiseTrack(); cleanup.push(noise.stop);
    const lt = new LK.LocalVideoTrack(noise.track, undefined, true);
    await tx.localParticipant.publishTrack(lt, {name: 'nettest', source: LK.Track.Source.Camera, simulcast: true,
      videoEncoding: LK.VideoPresets.h720.encoding, videoSimulcastLayers: [LK.VideoPresets.h180, LK.VideoPresets.h360]});
    const rt = await Promise.race([got, sleep(10000).then(() => null)]);
    if (rt) {   // keep it playing (hidden) so the browser decodes it like a real call
      const v = document.createElement('video'); v.muted = true; v.playsInline = true;
      v.style.cssText = 'position:fixed;left:0;bottom:0;width:2px;height:2px;opacity:0;pointer-events:none';
      document.body.appendChild(v); rt.attach(v); cleanup.push(() => { rt.detach(v); v.remove(); });
    }
    if (!lt.sender) throw new Error('no sender');
    const S = [];
    for (let i = 0; i <= NET.secs; i++) {
      if (i) await sleep(1000);
      const a = await txStats(lt.sender), b = rt && rt.receiver ? await rxStats(rt.receiver) : null;
      S.push({t: performance.now(), up: a.bytes, sent: a.sent, ulost: a.lost, rtt: a.rtt, bwe: a.bwe,
              down: b ? b.bytes : 0, recv: b ? b.recv : 0, dlost: b ? b.lost : 0, w: b ? b.w : 0, jit: b ? b.jitter : null});
      left(NET.secs - i);
    }
    const z = S[S.length - 1], bwe = med(S.slice(-4).map(s => s.bwe).filter(x => x)), rtt = med(S.map(s => s.rtt).filter(x => x != null));
    const uLoss = z.sent ? z.ulost / z.sent * 100 : 0, dLoss = z.recv + z.dlost ? z.dlost / (z.recv + z.dlost) * 100 : 0;
    return {
      up_kbps: Math.max(peak(S, 'up'), bwe ? Math.round(bwe / 1000) : 0), down_kbps: rt ? peak(S, 'down') : null,
      rtt_ms: rtt == null ? null : Math.round(rtt * 1000), loss_pct: Math.round(Math.max(uLoss, dLoss) * 10) / 10,
      jitter_ms: z.jit == null ? null : Math.round(z.jit * 1000), bwe_kbps: bwe ? Math.round(bwe / 1000) : null, fw: z.w || null,
    };
  }
  function grade(n) {
    const ng = [], warn = [];
    if (n.up_kbps < NET.upMin) ng.push(`送信（上り）がとても遅いです（${mbps(n.up_kbps)}）`);
    else if (n.up_kbps < NET.upOk) warn.push(`送信（上り）がやや遅めです（${mbps(n.up_kbps)}）`);
    if (n.down_kbps != null) {
      if (n.down_kbps < NET.downMin) ng.push('受信（下り）がほとんどできませんでした');
      else if (n.down_kbps < NET.downOk && !(n.fw >= 1280)) warn.push(`受信（下り）がやや遅めです（${mbps(n.down_kbps)}）`);
    }
    if (n.loss_pct > NET.lossNg) ng.push(`データの欠け（パケットロス）が多いです（${n.loss_pct}%）`);
    else if (n.loss_pct > NET.lossWarn) warn.push(`データの欠け（パケットロス）がやや多めです（${n.loss_pct}%）`);
    if (n.rtt_ms != null && n.rtt_ms > NET.rttNg) ng.push(`応答の遅れ（遅延）が大きいです（${n.rtt_ms} ms）`);
    else if (n.rtt_ms != null && n.rtt_ms > NET.rttWarn) warn.push(`応答の遅れ（遅延）がやや大きめです（${n.rtt_ms} ms）`);
    return {grade: ng.length ? 'ng' : warn.length ? 'warn' : 'ok', why: ng.concat(warn)};
  }
  window.CK_NET = {grade, peak, NET};   // for tests

  $('ck-net').onclick = async () => {
    const btn = $('ck-net'); btn.disabled = true;
    const msg = t => { $('st-network').querySelector('[data-msg]').innerHTML = t; };
    msg('通話サーバーに接続しています…');
    const LK = window.LivekitClient, cleanup = [];
    try {
      const tok = await api('/api/check/token');
      const tx = new LK.Room({adaptiveStream: false, dynacast: false});
      cleanup.push(() => tx.disconnect());
      const t0 = performance.now();
      await Promise.race([tx.connect(tok.url, tok.token), timeout(20000)]);
      const conn = ((performance.now() - t0) / 1000).toFixed(1);
      msg('通話サーバーに接続できました。続けて、通信の速さを測っています…');
      let n = null;
      try { n = await measure(LK, tok, tx, cleanup, s => msg(`通話サーバーに接続できました。続けて、通信の速さを測っています…（あと ${s} 秒）`)); }
      catch (e) { console.error(e); }
      if (!n) {
        NETR = {grade: 'na', conn_ms: Math.round(conn * 1000)};
        mark('network', 'ok', `通話サーバーに接続できました（${conn} 秒）。このブラウザでは通信の速さを測れませんでした。`, 'st-network');
        return;
      }
      const g = grade(n);
      NETR = {...n, grade: g.grade, conn_ms: Math.round(conn * 1000)};
      const line = `<span class="small">上り ${mbps(n.up_kbps)}・下り ${mbps(n.down_kbps)}・遅延 ${n.rtt_ms == null ? '—' : n.rtt_ms + ' ms'}・パケットロス ${n.loss_pct}%</span>`;
      if (g.grade === 'ok') mark('network', 'ok', `<b>通信は問題ありません。</b><br>${line}`, 'st-network');
      else if (g.grade === 'warn') mark('network', 'ok', `<b>通話はできますが、通信がやや不安定です。</b>${g.why.join('。')}。<br>${line}<br>${ADVICE}`, 'st-network');
      else mark('network', 'ng', `<b>通信が不安定で、ビデオ通話が途切れるおそれがあります。</b>${g.why.join('。')}。<br>${line}<br>${ADVICE}改善しない場合は運営にご連絡ください。`, 'st-network');
    } catch (e) {
      console.error(e);
      NETR = null;
      mark('network', 'ng', '<b>通話サーバーに接続できませんでした。</b>別のネットワーク（自宅の Wi‑Fi など）で試すか、会社・学校のネットワークや VPN を使っている場合は、それを使わずにお試しください。', 'st-network');
    } finally {
      cleanup.reverse().forEach(f => { try { f(); } catch (e) { /* already closed */ } });
      btn.disabled = false; btn.textContent = 'もう一度確認する';
    }
  };
  if (!window.CK.live) R.network = 'skip';

  // summary & save ------------------------------------------------------------------------------------------------
  function summary() {
    const keys = Object.keys(R);
    if (keys.some(k => R[k] === null)) return;
    const warn = netWarn;
    $('ck-summary').hidden = false;
    $('ck-list').innerHTML = keys.map(k => `<div class="ck-line ${R[k] === 'ng' ? 'ng' : warn(k) ? 'warn' : 'ok'}">${R[k] === 'ng' ? '✕' : warn(k) ? '△' : '✓'} ${LABEL[k]}${R[k] === 'skip' ? '（確認なし）' : warn(k) ? '（やや不安定）' : ''}</div>`).join('') +
      (keys.some(k => R[k] === 'ng') ? '<p class="small">✕ の項目は、上の案内に沿って直してから、もう一度確認してください。解決しない場合は運営にご連絡ください。</p>'
        : '<p class="small"><b>問題ありません。</b>セッションの当日も、このパソコン・場所・イヤホンで参加してください。' +
          (warn('network') ? '通信がやや不安定なので、できれば上の案内を参考に通信の環境を整えてください。' : '') + '</p>');
    api('/api/check/result', {...R, net: NETR, cam: CAM}).then(() => { $('ck-saved').textContent = '結果を保存しました（運営も確認できます）。'; saved = true; }).catch(() => {});
  }
  window.addEventListener('pagehide', stop);
})();
