/* Network probe for the call page (2026-12-10, researcher's request): before entering a session room the page measures
   the connection the same way as the equipment check (check.js, copied here so that page stays untouched): a 720p
   test picture is sent with the session's settings to a short-lived room of one's own and received by a second
   connection (~12 s, nothing is recorded). room.js refuses to enter when the line cannot carry the session's video.
   NetProbe.run(onLeft) -> {n, grade, why, pass} ; throws if the call server cannot be reached. */
(function () {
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

  // Entry rule (stricter than the equipment check's ✕): the line must be able to send the 720p picture.
  function pass(n) {
    if (!n) return true;   // the measurement cannot run in this browser: being able to connect is enough
    return n.up_kbps >= NET.upOk && n.loss_pct <= NET.lossWarn && (n.rtt_ms == null || n.rtt_ms <= NET.rttWarn)
      && (n.down_kbps == null || n.down_kbps >= NET.downMin);
  }
  function why(n) {
    const w = [];
    if (n.up_kbps < NET.upOk) w.push(`送信（上り）が遅いです（${mbps(n.up_kbps)}。${mbps(NET.upOk)}以上が必要です）`);
    if (n.loss_pct > NET.lossWarn) w.push(`データの欠け（パケットロス）が多いです（${n.loss_pct}%）`);
    if (n.rtt_ms != null && n.rtt_ms > NET.rttWarn) w.push(`応答の遅れ（遅延）が大きいです（${n.rtt_ms} ms）`);
    if (n.down_kbps != null && n.down_kbps < NET.downMin) w.push('受信（下り）がほとんどできませんでした');
    return w;
  }
  async function run(onLeft) {
    const LK = window.LivekitClient, cleanup = [];
    try {
      const tok = await api('/api/check/token');
      const tx = new LK.Room({adaptiveStream: false, dynacast: false});
      cleanup.push(() => tx.disconnect());
      await Promise.race([tx.connect(tok.url, tok.token), timeout(20000)]);
      let n = null;
      try { n = await measure(LK, tok, tx, cleanup, onLeft || (() => {})); } catch (e) { console.error(e); }
      return {n, grade: n ? grade(n).grade : 'na', pass: pass(n), why: n ? why(n) : []};
    } finally {
      for (const f of cleanup.reverse()) { try { await f(); } catch (e) { /* ignore */ } }
    }
  }
  window.NetProbe = {run, pass, why, NET, mbps, ADVICE};
})();
