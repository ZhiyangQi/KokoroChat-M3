/* Online session room (LiveKit). Each person publishes a camera track and a microphone track.
   Recording is decided by the server: whenever someone joins or leaves (and every 20 s) this page calls
   /api/room/<sid>/sync, and the server records only while the client and the counselor are both in the room.
   The server also writes {"recording": true|false} into the room metadata so both pages show the same state. */
(function () {
  const LK = window.LivekitClient;
  const {Room, RoomEvent, Track, createLocalTracks, VideoPresets, ConnectionState} = LK;
  const $ = id => document.getElementById(id);
  const LEFT_MSG = $('left-msg').textContent;  // role-specific text from the template (client: wait ~10 min, do ② first)
  let tracks = [], room = null, meterStop = null, timerId = null, leaving = false;
  let clockStart = null, clockSkew = 0, dismissed = {};  // session clock (shared, from the server) and closed reminders
  let recOn = false, wasRec = false, syncTimer = null, syncing = false, syncAgain = false, pollId = null, cueTimer = null;

  // ---------------------------------------------------------------- preview & devices
  async function listDevices() {
    for (const [kind, sel] of [['videoinput', $('cam')], ['audioinput', $('mic')]]) {
      const cur = sel.value;
      const devs = await Room.getLocalDevices(kind, true);
      sel.innerHTML = devs.map(d => `<option value="${d.deviceId}">${d.label || (kind === 'videoinput' ? 'カメラ' : 'マイク')}</option>`).join('');
      if (cur && devs.some(d => d.deviceId === cur)) sel.value = cur;
    }
  }
  function stopTracks() { tracks.forEach(t => t.stop()); tracks = []; if (meterStop) meterStop(); }
  function meter(track) {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const src = ctx.createMediaStreamSource(new MediaStream([track.mediaStreamTrack]));
    const an = ctx.createAnalyser(); an.fftSize = 512; src.connect(an);
    const buf = new Uint8Array(an.fftSize); let run = true;
    (function loop() {
      if (!run) return;
      an.getByteTimeDomainData(buf);
      let peak = 0; for (const v of buf) peak = Math.max(peak, Math.abs(v - 128));
      $('level').style.width = Math.min(100, peak / 64 * 100) + '%';
      requestAnimationFrame(loop);
    })();
    return () => { run = false; ctx.close(); };
  }
  // 「前回のふりかえり」 (sessions 2 and 3, first entry): 入室する stays disabled for RECAP_WAIT seconds, counted down
  let camReady = false, gateLeft = (typeof RECAP_WAIT !== 'undefined' && RECAP_WAIT) || 0;
  const JOIN_LABEL = $('join').textContent;
  // Entry checks for session rooms (2026-12-10, researcher's request; a session was lost to a phone on a weak line):
  // no phone/tablet, no portrait camera, and (switch NETGATE) a line that can send the session's 720p picture.
  // The call test (REC false) shows the result without blocking.
  const RUNNET = typeof NETGATE !== 'undefined' && !!NETGATE;   // the switch netgate_enabled (on unless 研究者 turn it off)
  const BLOCK = !!REC, NETBLOCK = !!REC && RUNNET;
  const UA = navigator.userAgent || '';
  const MOBILE = /Android|iPhone|iPad|iPod|Mobile/i.test(UA) || !!(navigator.userAgentData && navigator.userAgentData.mobile)
    || (/Macintosh/.test(UA) && navigator.maxTouchPoints > 1);   // iPadOS reports itself as a Mac
  let portrait = false, net = {state: 'idle', res: null};
  function gateMsg() {
    const box = $('netgate'); if (!box) return;
    const NP = window.NetProbe, m = NP ? NP.mbps : (x => x);
    let html = '', cls = 'note';
    const NOT = BLOCK ? '入室できません' : '本番のセッションでは入室できません';
    if (MOBILE) { cls = 'flash err'; html = `<b>スマートフォン・タブレットからは${NOT}。</b>パソコン（Chrome・Edge・Safari の最新版）からご参加ください。`; }
    else if (portrait) { cls = 'flash err'; html = `<b>カメラの映像が縦長のため、${NOT}。</b>パソコンのカメラなど、横長の映像になるカメラを選んでください。`; }
    else if (net.state === 'run') html = `通信状態を確認しています…${net.left != null ? `（あと ${net.left} 秒）` : ''}<br><span class="small muted">入室の前に毎回、通信の速さを確かめます（約15秒。録画はされません）。</span>`;
    else if (net.state === 'ok') {
      const n = net.res && net.res.n;
      html = '<b>通信状態：問題ありません。</b>' + (n ? `<span class="small muted">（上り ${m(n.up_kbps)}・遅延 ${n.rtt_ms == null ? '—' : n.rtt_ms + ' ms'}）</span>` : '');
    } else if (net.state === 'ng' || net.state === 'err') {
      cls = NETBLOCK ? 'flash err' : 'note';
      const why = net.state === 'err' ? ['通話サーバーに接続できませんでした'] : (net.res.why || []);
      html = `<b>${NETBLOCK ? '通信状態が不十分なため、入室できません。' : '通信状態が不十分です（本番のセッションでは入室できません）。'}</b>${why.join('。')}。<br>`
        + (NP ? NP.ADVICE : '') + '<br><button class="btn sm" type="button" id="netretry">もう一度確認する</button>'
        + (NETBLOCK ? '<span class="small muted" style="margin-left:6px">改善しない場合は、チャットツールで運営にご連絡ください。</span>' : '');
    }
    box.className = cls; box.hidden = !html; box.innerHTML = html;
    const b = $('netretry'); if (b) b.onclick = () => netCheck();
  }
  async function netCheck() {
    if (MOBILE || !window.NetProbe || !RUNNET) { gateMsg(); updateJoin(); return; }
    net = {state: 'run', res: null, left: null}; gateMsg(); updateJoin();
    try {
      const r = await window.NetProbe.run(s => { net.left = s; gateMsg(); });
      net = {state: r.pass ? 'ok' : 'ng', res: r};
    } catch (e) { console.error(e); net = {state: 'err', res: null}; }
    gateMsg(); updateJoin();
  }
  function blocked() {
    if (!BLOCK) return false;
    return MOBILE || portrait || (NETBLOCK && net.state !== 'ok');
  }
  function updateJoin() {
    $('join').disabled = !camReady || gateLeft > 0 || blocked();
    $('join').textContent = gateLeft > 0 ? `${JOIN_LABEL}（あと ${gateLeft} 秒）` : JOIN_LABEL;
  }
  if (gateLeft > 0) {
    const until = Date.now() + gateLeft * 1000;
    const tick = setInterval(() => {
      gateLeft = Math.max(0, Math.ceil((until - Date.now()) / 1000));
      updateJoin();
      if (!gateLeft) clearInterval(tick);
    }, 250);
    updateJoin();
  }
  async function preview() {
    stopTracks();
    camReady = false; updateJoin();
    try {
      tracks = await createLocalTracks({
        audio: {deviceId: $('mic').value || undefined, echoCancellation: true, noiseSuppression: true},
        video: {deviceId: $('cam').value || undefined, resolution: VideoPresets.h720.resolution},
      });
      $('permerr').hidden = true;
      const v = tracks.find(t => t.kind === Track.Kind.Video), a = tracks.find(t => t.kind === Track.Kind.Audio);
      if (v) v.attach($('preview'));
      if (a) meterStop = meter(a);
      await listDevices();
      const st = v && v.mediaStreamTrack && v.mediaStreamTrack.getSettings ? v.mediaStreamTrack.getSettings() : {};
      portrait = !!(st.width && st.height && st.height > st.width);   // a phone held upright, or a rotated camera
      camReady = true; gateMsg(); updateJoin();
    } catch (e) {
      console.error(e);
      $('permerr').hidden = false;
    }
  }
  $('cam').onchange = preview;
  $('mic').onchange = preview;

  // ---------------------------------------------------------------- call
  function setConn(text, warn) { $('conn').textContent = text; $('conn').style.color = warn ? 'var(--accent)' : 'var(--muted)'; }
  function updateRemote() {
    const others = room ? Array.from(room.remoteParticipants.values()) : [];
    if (!REC && others.length && !clockStart) clockStart = Date.now();  // no recording: the clock starts on this page
    $('wait').hidden = others.length > 0;
    $('rlabel').textContent = others.length ? (others[0].name || OTHER) : OTHER;
  }
  // ---------------------------------------------------------------- recording state (decided by the server)
  function othersHere() { return room ? room.remoteParticipants.size > 0 : false; }
  function showRec(on) {
    if (!REC) { $('rec').hidden = true; $('recwait').hidden = true; return; }
    if (on && !recOn) roleCue();
    if (recOn && !on) wasRec = true;
    if (on) wasRec = false;
    recOn = !!on;
    $('rec').hidden = !recOn;
    const w = $('recwait');
    w.hidden = recOn;
    w.classList.toggle('alert', !recOn && wasRec);
    w.textContent = othersHere() ? '録画の準備をしています…'
      : wasRec ? `${OTHER}が退出したため、録画を止めました（戻ると録画が再開します）`
      : `${OTHER}が入室すると、録画が始まります`;
  }
  function requestSync(delay = 600) { clearTimeout(syncTimer); syncTimer = setTimeout(doSync, delay); }
  async function doSync() {
    if (!REC || !room) return;
    if (syncing) { syncAgain = true; return; }
    syncing = true;
    try {
      const j = await api('/api/room/' + SID + '/sync');
      if (j.busy) { requestSync(2500); return; }
      if ('since' in j) {
        clockStart = j.since ? Date.parse(j.since) : null;
        if (j.now) clockSkew = Date.parse(j.now) - Date.now();
        tick();
      }
      showRec(j.recording);
      if (j.error && !j.recording) {  // e.g. the recording service refused: keep the call, retry with the 20 s poll
        $('recwait').classList.add('alert');
        $('recwait').textContent = '録画を開始できませんでした。このまま少しお待ちください（続く場合は運営にご連絡ください）';
      } else if (othersHere() && !j.recording) requestSync(2500);  // the other person is still connecting
    } catch (e) { console.warn(e); requestSync(5000); }
    finally { syncing = false; if (syncAgain) { syncAgain = false; requestSync(200); } }
  }
  // ---------------------------------------------------------------- picture quality log (2026-11-29)
  // While recording: every 15 s, the camera's real resolution and the widest layer this browser is sending (the most the
  // recording can get), with the browser's reason when it holds the picture back; a summary goes to the server every
  // minute (/api/room/<sid>/video, staff only). Never affects the call: every error is ignored.
  let vq = null, vqTimer = null, vqTicks = 0;
  const vqReset = () => { vq = {n: 0, n720: 0, nlow: 0, lim_bw: 0, lim_cpu: 0, min_w: 0, cam: null}; };
  async function vqSample() {
    const v = tracks.find(t => t.kind === Track.Kind.Video);
    if (!room || !recOn || !v || !v.mediaStreamTrack || !v.sender) return;
    const st = v.mediaStreamTrack.getSettings();
    vq.cam = {w: st.width || 0, h: st.height || 0, fps: Math.round(st.frameRate || 0)};
    let top = 0, lim = '';
    (await v.sender.getStats()).forEach(s => {
      if (s.type !== 'outbound-rtp' || s.kind !== 'video' || s.active === false) return;
      if ((s.frameWidth || 0) > top) { top = s.frameWidth; lim = s.qualityLimitationReason || ''; }
    });
    vq.n++;
    if (top >= 1280) vq.n720++;
    if (top && top < 640) vq.nlow++;
    if (lim === 'bandwidth') vq.lim_bw++;
    if (lim === 'cpu') vq.lim_cpu++;
    if (top) vq.min_w = vq.min_w ? Math.min(vq.min_w, top) : top;
  }
  function vqSend() {
    if (!vq || !vq.n) return;
    const body = vq; vqReset();
    api('/api/room/' + SID + '/video', body).catch(() => {});
  }
  function vqStart() {
    if (!REC) return;
    vqReset(); vqTicks = 0; clearInterval(vqTimer);
    vqTimer = setInterval(() => {
      vqSample().catch(() => {}).finally(() => { if (++vqTicks % 4 === 0) vqSend(); });
    }, 15000);
  }
  function vqStop() { clearInterval(vqTimer); vqTimer = null; vqSend(); }

  function onMetadata(md) {
    try { const m = JSON.parse(md || '{}'); if ('recording' in m) showRec(m.recording); } catch (e) {}
  }

  // ---------------------------------------------------------------- session clock & time reminders
  const REMIND = {
    start: '● 録画が始まりました。ここからは役として話してください。',
    soon: ROLE === 'counselor' ? `開始から${REMIND_MIN}分が経ちました。${TARGET_MIN}分までに終えられるよう、まとめに入ってください。`
                               : `開始から${REMIND_MIN}分が経ちました。セッションは${TARGET_MIN}分までが目安です。`,
    over: ROLE === 'counselor' ? `${TARGET_MIN}分になりました。区切りのよいところで、セッションを終えてください。`
                               : `${TARGET_MIN}分になりました。まもなくセッションを終えます。`,
  };
  function remind(kind) {
    if (dismissed[kind]) return;
    const b = $('remind');
    if (b.dataset.kind === kind && !b.hidden) return;
    b.dataset.kind = kind; b.className = 'remind' + (kind === 'over' ? ' over' : '');
    $('remind-msg').textContent = REMIND[kind]; b.hidden = false;
  }
  function roleCue() {  // recording just started: remind both people to stay in role; hides itself after 10 s
    const b = $('remind');
    if (!b.hidden && b.dataset.kind !== 'start') return;  // a time reminder is showing
    remind('start');
    clearTimeout(cueTimer);
    cueTimer = setTimeout(() => { if (b.dataset.kind === 'start') b.hidden = true; }, 10000);
  }
  $('remind-x').onclick = () => { dismissed[$('remind').dataset.kind] = true; $('remind').hidden = true; };
  function tick() {
    const el = $('timer');
    if (!clockStart) { el.textContent = ''; el.className = 'calltime'; return; }
    const s = Math.max(0, Math.floor((Date.now() + clockSkew - clockStart) / 1000)), m = Math.floor(s / 60);
    el.textContent = `経過 ${m}:${String(s % 60).padStart(2, '0')}`;
    el.className = 'calltime' + (m >= TARGET_MIN ? ' over' : m >= REMIND_MIN ? ' soon' : '');
    if (m >= TARGET_MIN) remind('over');
    else if (m >= REMIND_MIN) remind('soon');
  }

  async function join() {
    $('join').disabled = true;
    let tok;
    if (blocked()) { $('join').disabled = true; gateMsg(); return; }
    const n = net.res && net.res.n, netInfo = net.res ? {grade: net.res.grade, pass: net.res.pass, up_kbps: n && n.up_kbps,
      down_kbps: n && n.down_kbps, rtt_ms: n && n.rtt_ms, loss_pct: n && n.loss_pct} : {grade: net.state};
    try { tok = await api((typeof TOKEN_URL !== 'undefined' && TOKEN_URL) || '/api/room/' + SID + '/token', {net: netInfo, portrait}); }
    catch (e) { toast(e.message, true); $('join').disabled = false; return; }
    if (!tracks.length) await preview();
    room = new Room({adaptiveStream: true, dynacast: true,
      publishDefaults: {videoSimulcastLayers: [VideoPresets.h180, VideoPresets.h360]}});
    room
      .on(RoomEvent.TrackSubscribed, (track, pub, p) => {
        if (track.kind === Track.Kind.Video) track.attach($('rv'));
        if (track.kind === Track.Kind.Audio) track.attach($('ra'));
        updateRemote();
      })
      .on(RoomEvent.TrackUnsubscribed, track => { track.detach(); })
      .on(RoomEvent.ParticipantConnected, () => { updateRemote(); showRec(recOn); requestSync(); })
      .on(RoomEvent.ParticipantDisconnected, () => { $('rv').srcObject = null; updateRemote(); showRec(recOn); requestSync(200); })
      .on(RoomEvent.RoomMetadataChanged, onMetadata)
      .on(RoomEvent.AudioPlaybackStatusChanged, () => { $('audio-unlock').hidden = room.canPlaybackAudio; })
      .on(RoomEvent.Reconnecting, () => setConn('接続が不安定です。再接続しています…', true))
      .on(RoomEvent.Reconnected, () => { setConn(''); requestSync(); })
      .on(RoomEvent.ConnectionQualityChanged, (q, p) => {
        if (p === room.localParticipant) setConn(q === 'poor' ? '通信状態が良くありません' : '', q === 'poor');
      })
      .on(RoomEvent.Disconnected, () => ended(leaving ? null : '接続が切れました。「もう一度入室する」を押してください。'));
    try {
      await room.connect(tok.url, tok.token);
      for (const t of tracks) await room.localParticipant.publishTrack(t);
      const v = tracks.find(t => t.kind === Track.Kind.Video);
      if (v) v.attach($('lv'));
      await room.startAudio();
    } catch (e) {
      console.error(e);
      toast('通話に接続できませんでした：' + (e.message || e), true);
      $('join').disabled = false;
      return;
    }
    $('prejoin').hidden = true; $('left').hidden = true; $('call').hidden = false;
    updateRemote();
    recOn = false; wasRec = false; showRec(false);
    requestSync(0);
    clearInterval(pollId); pollId = setInterval(() => requestSync(0), 20000);
    vqStart();
    clearInterval(timerId); timerId = setInterval(tick, 1000); tick();
    try { await navigator.wakeLock?.request('screen'); } catch (e) {}
  }

  function ended(msg) {
    clearInterval(timerId); clearInterval(pollId); clearTimeout(syncTimer);
    vqStop();
    recOn = false; $('rec').hidden = true; $('recwait').hidden = true; $('remind').hidden = true;
    // tell the server right away so the other person's recording stops too
    if (REC) setTimeout(() => api('/api/room/' + SID + '/sync').catch(() => {}), 1500);
    stopTracks();
    $('call').hidden = true; $('left').hidden = false;
    $('left-title').textContent = msg ? '通話が切れました' : '退出しました';
    $('left-msg').textContent = msg || LEFT_MSG;
    room = null;
  }

  $('join').onclick = join;
  $('rejoin').onclick = async () => { leaving = false; $('left').hidden = true; $('prejoin').hidden = false; await preview(); netCheck(); };
  $('leave').onclick = async () => {
    if (!confirm('退出しますか？')) return;
    leaving = true;
    await room.disconnect();
  };
  $('mic-t').onclick = async () => {
    const a = tracks.find(t => t.kind === Track.Kind.Audio); if (!a) return;
    a.isMuted ? await a.unmute() : await a.mute();
    $('mic-t').textContent = a.isMuted ? 'マイクをオン' : 'マイクをオフ';
    $('mic-t').classList.toggle('warn', a.isMuted);
  };
  $('cam-t').onclick = async () => {
    const v = tracks.find(t => t.kind === Track.Kind.Video); if (!v) return;
    v.isMuted ? await v.unmute() : await v.mute();
    $('cam-t').textContent = v.isMuted ? 'カメラをオン' : 'カメラをオフ';
    $('cam-t').classList.toggle('warn', v.isMuted);
  };
  $('audio-unlock').onclick = () => room && room.startAudio();
  window.addEventListener('beforeunload', e => { if (room && room.state === ConnectionState.Connected) { e.preventDefault(); e.returnValue = ''; } });

  preview();
  netCheck();
})();
