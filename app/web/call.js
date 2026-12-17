'use strict'
const byId = id => document.getElementById(id)
const start = byId('start'), mute = byId('mute'), play = byId('play')
const sound = byId('sound'), clock = byId('clock')
const code = location.hash.slice(1)
history.replaceState(null, '', location.pathname)
const message = (status, hint) => {
  byId('status').textContent = status
  if (hint) byId('hint').textContent = hint
}
let active = null
const root = document.documentElement
let wakeLock = null, requestingLock = false, wantScreen = false
const wakeStatus = byId('wakeStatus')
async function keepAwake() {
  if (!wantScreen || document.hidden || requestingLock || (wakeLock && !wakeLock.released)) return
  requestingLock = true
  try {
    const lock = await navigator.wakeLock.request('screen')
    if (!wantScreen || document.hidden) {
      await lock.release()
      return
    }
    wakeLock = lock
    wakeStatus.textContent = 'Screen stays on'
    lock.addEventListener('release', () => {
      if (wakeLock !== lock) return
      wakeLock = null
      if (wantScreen && !document.hidden) wakeStatus.textContent = 'Screen may sleep'
    }, {once:true})
  } catch {
    if (wantScreen) wakeStatus.textContent = 'Screen may sleep'
  } finally {
    requestingLock = false
  }
}
function allowSleep() {
  wantScreen = false
  wakeStatus.textContent = 'Internet call'
  const lock = wakeLock
  wakeLock = null
  if (lock && !lock.released) lock.release().catch(()=>{})
}
document.addEventListener('visibilitychange', () => {
  if (!document.hidden) void keepAwake()
})
window.addEventListener('pagehide', allowSleep)

async function reportPlayback(s) {
  if (s.sampling || active !== s || s.ws.readyState !== 1) return
  s.sampling = true
  try {
    const report = await s.remote.getRTCStatsReport()
    if (!report || active !== s || s.ws.readyState !== 1) return
    for (const row of report.values()) {
      if (row.type !== 'inbound-rtp' || !Number.isFinite(row.packetsReceived)) continue
      const jitter = Number.isFinite(row.jitter) ? Math.round(row.jitter * 1000) : 'na'
      const screen = document.hidden ? 'hidden' : wakeLock && !wakeLock.released ? 'on' : 'off'
      s.ws.send(['stats',row.packetsReceived,row.packetsLost ?? 'na',row.concealedSamples ?? 'na',jitter,screen].join(':'))
      break
    }
  } catch { /* Missing browser metrics must never stop a call. */ }
  finally { s.sampling = false }
}
let ringtone, ringTimeout
function silenceRing() {
  clearTimeout(ringTimeout)
  ringtone?.close().catch(()=>{})
  ringtone = null
}
function ring() {
  wantScreen = true
  void keepAwake()
  start.querySelector('span').textContent = 'Answer'
  start.onclick = () => { silenceRing(); dial() }
  message('Incoming call', 'IT support · Tap Answer to connect.')
  if (!isFull()) void toggleScreen()
  ringTimeout = setTimeout(()=>{ silenceRing(); if (!active) allowSleep() }, 12000)
  try {
    ringtone = new (window.AudioContext || window.webkitAudioContext)()
    ringtone.resume().catch(()=>{})
    for (let i=0;i<5;i++) {
      for (const [delay,hz] of [[0,660],[.18,880],[.42,990],[.63,880]]) {
        const osc = ringtone.createOscillator(), gain = ringtone.createGain()
        const at = ringtone.currentTime + .05 + i*2.4 + delay
        osc.frequency.value = hz
        gain.gain.setValueAtTime(0,at)
        gain.gain.linearRampToValueAtTime(.14,at+.015)
        gain.gain.exponentialRampToValueAtTime(.0001,at+.31)
        osc.connect(gain).connect(ringtone.destination)
        osc.start(at)
        osc.stop(at+.32)
      }
    }
  } catch { ringtone?.close().catch(()=>{}); ringtone = null }
}
window.addEventListener('pagehide',silenceRing)
const expand = byId('expand'), fullscreen = byId('fullscreen')
const audioToggle = byId('audioToggle')
const canExpand = !!(root.requestFullscreen || root.webkitRequestFullscreen) &&
  document.fullscreenEnabled !== false
const isFull = () => !!(document.fullscreenElement || document.webkitFullscreenElement)
function syncScreen() {
  const full = isFull()
  expand.hidden = !canExpand || !!active
  fullscreen.hidden = !canExpand
  for (const key of [expand, fullscreen]) key.setAttribute('aria-pressed', String(full))
  expand.setAttribute('aria-label', full ? 'Exit full screen' : 'Enter full screen')
  fullscreen.querySelector('span').textContent = full ? 'Exit full screen' : 'Full screen'
}
async function toggleScreen() {
  if (!canExpand) return
  try {
    if (isFull()) await (document.exitFullscreen || document.webkitExitFullscreen).call(document)
    else if (root.requestFullscreen) await root.requestFullscreen({navigationUI:'hide'})
    else await root.webkitRequestFullscreen()
  } catch {
    // Some mobile browsers only allow the normal viewport. Audio must still work.
  }
  syncScreen()
}
expand.onclick = fullscreen.onclick = toggleScreen
document.addEventListener('fullscreenchange', syncScreen)
document.addEventListener('webkitfullscreenchange', syncScreen)
syncScreen()
function setSound(enabled) {
  sound.muted = !enabled
  audioToggle.setAttribute('aria-pressed', String(!enabled))
  audioToggle.querySelector('span').textContent = enabled ? 'Sound on' : 'Sound off'
}
audioToggle.onclick = () => setSound(sound.muted)

const canvas = document.querySelector('canvas'), ctx = canvas.getContext('2d')
let phase = 0
function draw() {
  const room = active?.room
  const levels = room ? [room.localParticipant, ...room.remoteParticipants.values()] : []
  const level = Math.min(1, Math.max(0,...levels.map(p => p.audioLevel || 0)) * 2.5)
  ctx.clearRect(0,0,440,220)
  ctx.fillStyle = '#f5ffff'
  phase += level * .2
  for (let i=0; i<31; i++) {
    const height = 10 + Math.sin(i*Math.PI/30)**2 * (30 + level*153) *
      (.35 + .65*Math.cos(i*1.87+phase)**2)
    ctx.beginPath()
    ctx.roundRect(5+14*i,110-height/2,8,height,4)
    ctx.fill()
  }
  if (room) requestAnimationFrame(draw)
}
draw()
function release(s, status, hint) {
  if (s !== active) return
  active = null
  s.probe?.close()
  syncScreen()
  audioToggle.disabled = true
  allowSleep()
  clearInterval(s.statsTimer)
  clearInterval(s.timer)
  clearTimeout(s.deadline)
  s.mic?.stop()
  s.ws?.close()
  s.room.disconnect().catch(()=>{})
  sound.pause()
  sound.srcObject = null
  byId('controls').hidden = play.hidden = true
  clock.hidden = !s.started
  start.hidden = s.used
  start.disabled = false
  message(status, hint)
}
function ended(s, status='Call ended') {
  release(s, status, 'Scan the latest QR code on your Mac for a new call.')
}
async function listen(s) {
  if (active !== s || !s.remote || s.started) return
  try {
    await Promise.all([s.room.startAudio(),sound.play()])
    if (active !== s || s.started) return
    s.ws.send('audio')
    play.hidden = true
    s.started = performance.now()
    s.probe?.start(s)
    if (root.dataset.diagnostics === 'on') {
      s.statsTimer = setInterval(()=>void reportPlayback(s), 2000)
    }
    clearTimeout(s.deadline)
    audioToggle.disabled = false
    message('Connected', 'You can interrupt at any time.')
    clock.hidden = false
    s.timer = setInterval(()=>{
      const elapsed = Math.floor((performance.now()-s.started)/1000)
      clock.textContent = [Math.floor(elapsed/60),elapsed%60].map(n=>String(n).padStart(2,'0')).join(':')
    }, 500)
  } catch {
    if (active === s) {
      message('Enable playback', 'Tap below to hear the AI disclosure.')
      play.hidden = false
    }
  }
}
async function dial() {
  if (active) return
  wantScreen = true
  void keepAwake()
  if (!isFull()) void toggleScreen()
  const {Room, RoomEvent, Track, createLocalAudioTrack} = window.LivekitClient
  const room = new Room()
  const s = active = {room,used:false}
  if (typeof createTrialProbe === "function") s.probe = createTrialProbe()
  syncScreen()
  setSound(true)
  start.hidden = true
  byId('controls').hidden = false
  mute.disabled = true
  mute.setAttribute('aria-pressed','false')
  mute.querySelector('span').textContent='Mute'
  draw()
  message('Preparing microphone', 'Allow microphone access to start the call.')
  room.startAudio().catch(()=>{})
  room.on(RoomEvent.Disconnected,()=>ended(s,'Disconnected'))
  room.on(RoomEvent.TrackSubscribed,(track, publication, participant)=>{
    if (active !== s || participant.identity !== 'twin' || track.kind !== Track.Kind.Audio) return
    s.remote = track
    track.attach(sound)
    listen(s)
  })
  try {
    const mic = await createLocalAudioTrack({echoCancellation:true,noiseSuppression:true,channelCount:1})
    if (active !== s) { mic.stop(); return }
    s.mic = mic
  } catch {
    release(s,'Microphone unavailable','Allow microphone access in browser settings and try again.')
    return
  }
  message('Connecting', 'Joining your private room…')
  s.deadline = setTimeout(()=>ended(s,'Connection timed out'),50000)
  const ws = s.ws = new WebSocket('wss://' + location.host + '/call')
  ws.onopen = ()=>{if(active===s){s.used=true;ws.send(code)}}
  ws.onclose = e=>ended(s,({1008:'Invite expired or busy',1011:'AI unavailable',1013:'Connection timed out'})[e.code] || 'Call ended')
  ws.onmessage = async e=>{
    if (active !== s) return
    try {
      const {url,token} = JSON.parse(e.data)
      await room.connect(url,token)
      if (active !== s) { await room.disconnect(); return }
      await room.localParticipant.publishTrack(s.mic,{source:Track.Source.Microphone})
      if (active !== s) return
      mute.disabled = false
      message('Connecting to IT', 'Waiting for the AI to answer…')
      ws.send('joined')
    } catch { ended(s,'Could not join room') }
  }
}
mute.onclick = async ()=>{
  const s = active
  if (!s?.mic) return
  mute.disabled = true
  try {
    if (s.mic.isMuted) await s.mic.unmute()
    else await s.mic.mute()
    mute.setAttribute('aria-pressed', String(s.mic.isMuted))
    mute.querySelector('span').textContent = s.mic.isMuted ? 'Unmute' : 'Mute'
  } catch {ended(s,'Microphone error')}
  finally {mute.disabled = false}
}
byId('end').onclick = ()=>{if(active) ended(active)}
play.onclick = ()=>{if(active) listen(active)}
window.addEventListener('pagehide',()=>{if(active) ended(active)})
if (!code) message('Invite required','Scan the private QR code on your Mac.')
else if (!window.LivekitClient || !navigator.mediaDevices?.getUserMedia)
  message('Browser unavailable','Open this invite in Safari or Chrome using HTTPS.')
else { start.disabled = false; start.onclick = ring }
