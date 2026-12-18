'use client'

import { useEffect, useState } from 'react'
import { ArrowLeft, ArrowRight, History, ShieldCheck } from 'lucide-react'
import './recovery.css'

const steps = [
  ['initial', 'Approve one read and revoke', 'Read the synthetic region once. Revoke the assignment before the worker can publish a finding.', 'Read once, then revoked'],
  ['retry', 'Restart and retry', 'Start a replacement worker. Retry the old approval key and present the receipt to the protected tool.', 'Old key and receipt denied'],
  ['conflict', 'Test conflicting history', 'Open a separate copy where the current row disagrees with the cancellation. The original store stays unchanged.', 'Conflicting copy blocked'],
  ['fresh', 'Approve a new read and publish', 'Return to the original store. Verify a new worker and give it a separate assignment. The host checks the finding before publication.', 'Fresh assignment completed'],
]

async function post(path, body) {
  const response = await fetch('/play/' + path, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
  if (!response.ok) throw new Error()
  return response.json()
}

export default function Recovery() {
  const [state, setState] = useState({ rows: [] })
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState(false)
  useEffect(() => {
    let current = true
    post('session', {}).then(() => post('recovery', { action: 'status' }))
      .then(data => { if (current) setState(data) })
      .catch(() => { if (current) setError(true) })
      .finally(() => { if (current) setBusy(false) })
    return () => { current = false }
  }, [])
  const { rows, failed } = state
  const step = steps[rows.length]
  async function advance() {
    setBusy(true)
    try { setState(await post('recovery', { action: step[0] })) }
    catch { setError(true) }
    finally { setBusy(false) }
  }
  return <main className="recovery">
    <a href="/"><ArrowLeft size={16}/> Playground</a>
    <div className="heading"><h1>What survives a restart?</h1><span className="badge">SQLite · Synthetic</span></div>
    <p>Each step starts a local host and worker, then stops both. Only the assignment history persists between steps.</p>
    <div className="ledger" aria-live="polite">
      <section><h3><History size={18}/> Original assignment</h3>
        {rows.length ? <><strong>Approved, then revoked</strong><code>{rows[0].reference}</code></> : <strong>No receipt yet</strong>}
      </section>
      <section><h3><ShieldCheck size={18}/> Current permission</h3>
        <strong>{busy ? 'Checking…' : failed || error ? 'Unconfirmed' : 'No active access'}</strong>
        <p>{rows.length === 4 ? 'The new assignment is complete.' : 'A receipt cannot grant a read.'}</p>
      </section>
    </div>
    <div className="record">
      <table><caption>Owner history</caption>
        <thead><tr><th>Host run</th><th>Reads</th><th>Published</th></tr></thead>
        <tbody>{rows.map((row, i) => <tr key={row.action}>
          <th scope="row">{steps[i][3]}</th><td>{row.reads}</td><td>{Number(row.published)}</td>
        </tr>)}</tbody>
      </table>
      <div className="next" role="status">
        {failed || error ? <p role="alert">The last step could not be confirmed. Check the session before continuing.</p>
          : step ? <><p>{step[2]}</p><div className="actions">
            <button className="primary" disabled={busy} onClick={advance}>{step[1]} <ArrowRight size={16}/></button>
          </div></> : <><h2>Verified finding</h2><p>The new worker confirmed that the region matches East. The original assignment remains revoked.</p></>}
      </div>
    </div>
  </main>
}
