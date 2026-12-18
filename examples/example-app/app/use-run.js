import { useEffect, useState } from 'react'

async function send(path, body) {
  const reply = await fetch('/play/' + path, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
  if (!reply.ok) throw new Error('Command rejected')
  return reply.json()
}

export function useRun() {
  const [run, setRun] = useState()
  const [events, setEvents] = useState([])
  const [reconnect, setReconnect] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const latest = events.at(-1)
  useEffect(() => {
    let active = true
    send('session', {}).then(result => {
      if (active) setRun(result.run)
    }).catch(() => setError('Could not reach the local host. Reload to reconnect.'))
    return () => { active = false }
  }, [])
  useEffect(() => {
    if (!run) return
    const connection = new EventSource('/play/events/' + run)
    let count = 0
    connection.onopen = () => setError('')
    connection.onerror = () => setError('Connection interrupted. Waiting for the host to reconnect…')
    function offline() {
      connection.close()
      setError('Connection interrupted. Waiting for the host to reconnect…')
    }
    function online() { setReconnect(value => value + 1) }
    window.addEventListener('offline', offline)
    window.addEventListener('online', online)
    connection.onmessage = ({ data }) => {
      if (data === '[DONE]') return connection.close()
      const event = JSON.parse(data).data
      if (event.run !== run || event.seq <= count) return
      if (event.seq !== count + 1) {
        setError('Incomplete timeline. Reload to recover the run.')
        return connection.close()
      }
      count = event.seq
      setEvents(list => list.length >= event.seq ? list : [...list, event])
    }
    return () => {
      connection.close()
      window.removeEventListener('offline', offline)
      window.removeEventListener('online', online)
    }
  }, [run, reconnect])
  async function act(action, provider, example, preset) {
    setBusy(true)
    try {
      if (action === 'start') {
        const result = await send('start', { run, provider, example, preset })
        setEvents([])
        setRun(result.run)
      } else {
        await send('action', { run, seq: latest.seq, action })
      }
    } catch {
      setError('The host rejected that action. Reload to check the current run.')
    } finally {
      setBusy(false)
    }
  }
  const waiting = run === undefined || (run && !['checkpoint', 'proposed'].includes(latest?.kind))
  return { events, latest, act, error, pending: busy, busy: busy || waiting || Boolean(error) }
}
