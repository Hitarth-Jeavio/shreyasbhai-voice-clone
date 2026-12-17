
// Lab only. Compare both decoded tracks on the phone's clock. No PCM leaves this probe.
function createTrialProbe() {
  let ctx, timer
  try {
    ctx = new AudioContext()
    ctx.resume().catch(()=>{})
  } catch { /* reported once the call control channel is ready */ }
  function meter(track) {
    const source = ctx.createMediaStreamSource(new MediaStream([track.mediaStreamTrack]))
    const node = ctx.createAnalyser()
    node.fftSize = 1024
    source.connect(node)
    const samples = new Float32Array(node.fftSize)
    return () => {
      node.getFloatTimeDomainData(samples)
      let power = 0
      for (const x of samples) power += x*x
      return Math.sqrt(power/samples.length)
    }
  }
  return {
    close() {
      clearInterval(timer)
      if (ctx) ctx.close().catch(()=>{})
    },
    start(s) {
      const report = value => {
        if (s.ws.readyState === 1) s.ws.send('probe:'+value)
      }
      try {
        if (!ctx || ctx.state !== 'running') return report('unavailable')
        const local = meter(s.mic), remote = meter(s.remote)
        let overlap, quiet, confirmed=false, last=0
        report('ready')
        timer=setInterval(()=>{
          const now=performance.now()
          if (now-last>100 || document.hidden || sound.muted || sound.paused || s.mic.isMuted || ctx.state!=='running') {
            overlap=quiet=undefined
            confirmed=false
            last=now
            return
          }
          last=now
          const talking=local()>0.018, playing=remote()>0.008
          if (overlap===undefined && talking && playing) overlap=now
          if (overlap===undefined) return
          if (!confirmed && !talking) {overlap=undefined;return}
          if (now-overlap>=100) confirmed=true
          if (!playing) quiet ??= now
          else quiet=undefined
          if (confirmed && quiet!==undefined && now-quiet>=180) {
            report(Math.round(quiet-overlap))
            overlap=quiet=undefined
            confirmed=false
          } else if (now-overlap>4000) {
            overlap=quiet=undefined
            confirmed=false
          }
        },20)
      } catch { report('unavailable') }
    }
  }
}
