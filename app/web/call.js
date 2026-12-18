'use strict'
const byId = id => document.getElementById(id)
const start = byId('start'), mute = byId('mute'), play = byId('play')
const sound = byId('sound'), clock = byId('clock')
const code = location.hash.slice(1)
history.replaceState(null, '', location.pathname)
const message = (status, hint) => {
  byId('status').textContent = status
  byId('hint').textContent = hint || ''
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
  wakeStatus.textContent = ''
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
// Recorded desk-phone ring (app/web/ring.mp3). Five and a half rings fit the ring window.
// The file is fetched when the page opens so it starts the instant Ring is tapped.
const RING_SECONDS = 12.9
let ringFile = new Audio('/ring.mp3')
ringFile.preload = 'auto'
ringFile.addEventListener('error', () => { ringFile = null })
// Synthesized fallback bell, used when the recording is missing or the browser refuses it.
const RING_PARTIALS = [1400, 2050]
const RING_STRIKES_PER_SECOND = 20
const RING_BURSTS = [[0, .8], [1.2, .8]]  // [start, length] in seconds within one cycle
const RING_CYCLE = 4
const RING_CYCLES = 3
function silenceRing() {
  clearTimeout(ringTimeout)
  ringtone?.close().catch(()=>{})
  ringtone = null
  if (ringFile) { ringFile.pause(); ringFile.currentTime = 0 }
}
function ring() {
  wantScreen = true
  void keepAwake()
  start.querySelector('span').textContent = 'Answer'
  start.onclick = () => { silenceRing(); dial() }
  message('Incoming call')
  if (!isFull()) void toggleScreen()
  ringTimeout = setTimeout(()=>{ silenceRing(); if (!active) allowSleep() }, RING_SECONDS * 1000)
  if (ringFile) {
    ringFile.volume = 1
    ringFile.play().catch(() => { ringFile = null; ringBell() })
  } else ringBell()
}
function ringBell() {
  try {
    ringtone = new (window.AudioContext || window.webkitAudioContext)()
    ringtone.resume().catch(()=>{})
    // Classic desk-phone bell: two bell partials struck about 20 times a second, in a
    // double ring (two bursts, a short gap, then a pause).
    const base = ringtone.currentTime + .05
    for (let i=0;i<RING_CYCLES;i++) {
      for (const [offset,length] of RING_BURSTS) {
        const at = base + i*RING_CYCLE + offset
        const env = ringtone.createGain(), strike = ringtone.createGain()
        env.gain.setValueAtTime(0,at)
        env.gain.linearRampToValueAtTime(1,at+.01)
        env.gain.setValueAtTime(1,at+length-.02)
        env.gain.linearRampToValueAtTime(0,at+length)
        strike.gain.value = .5
        const lfo = ringtone.createOscillator(), depth = ringtone.createGain()
        lfo.frequency.value = RING_STRIKES_PER_SECOND
        depth.gain.value = .5
        lfo.connect(depth).connect(strike.gain)
        strike.connect(env).connect(ringtone.destination)
        lfo.start(at)
        lfo.stop(at+length)
        for (const hz of RING_PARTIALS) {
          const osc = ringtone.createOscillator(), level = ringtone.createGain()
          osc.frequency.value = hz
          level.gain.value = .22
          osc.connect(level).connect(strike)
          osc.start(at)
          osc.stop(at+length)
        }
      }
    }
  } catch { ringtone?.close().catch(()=>{}); ringtone = null }
}
window.addEventListener('pagehide',silenceRing)
const expand = byId('expand')
const audioToggle = byId('audioToggle')
const canExpand = !!(root.requestFullscreen || root.webkitRequestFullscreen) &&
  document.fullscreenEnabled !== false
const isFull = () => !!(document.fullscreenElement || document.webkitFullscreenElement)
function syncScreen() {
  const full = isFull()
  expand.hidden = !canExpand
  expand.setAttribute('aria-pressed', String(full))
  expand.setAttribute('aria-label', full ? 'Exit full screen' : 'Enter full screen')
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
expand.onclick = toggleScreen
document.addEventListener('fullscreenchange', syncScreen)
document.addEventListener('webkitfullscreenchange', syncScreen)
syncScreen()
function setSound(enabled) {
  sound.muted = !enabled
  // Pressed (highlighted) means incoming audio is off, like Mute for the microphone.
  audioToggle.setAttribute('aria-pressed', String(!enabled))
  audioToggle.setAttribute('aria-label', enabled ? 'Speaker on' : 'Speaker off')
}
audioToggle.onclick = () => setSound(sound.muted)

const canvas = document.querySelector('canvas'), ctx = canvas.getContext('2d')
let phase = 0
function draw() {
  const room = active?.room
  const levels = room ? [room.localParticipant, ...room.remoteParticipants.values()] : []
  const level = Math.min(1, Math.max(0,...levels.map(p => p.audioLevel || 0)) * 2.5)
  ctx.clearRect(0,0,440,220)
  ctx.fillStyle = '#ffffff'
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
  release(s, status, status === 'Call ended' ? '' : 'Scan the latest QR code on your Mac for a new call.')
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
    message('')
    clock.hidden = false
    s.timer = setInterval(()=>{
      const elapsed = Math.floor((performance.now()-s.started)/1000)
      clock.textContent = [Math.floor(elapsed/60),elapsed%60].map(n=>String(n).padStart(2,'0')).join(':')
    }, 500)
  } catch {
    if (active === s) {
      message('')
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
  message('Connecting…')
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
  message('Connecting…')
  s.deadline = setTimeout(()=>ended(s,'Connection timed out'),50000)
  const ws = s.ws = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/call')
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
      message('Connecting…')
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
