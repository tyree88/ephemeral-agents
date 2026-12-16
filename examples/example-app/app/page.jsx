'use client'

import { useEffect, useRef, useState } from 'react'
import { ArrowRight, BookOpen, CircleHelp, CodeXml, GitFork, History, Play, RotateCcw, X } from 'lucide-react'
import Map, { Agent } from './map'
import { useRun } from './use-run'

const steps = {
  idle: ['Can you revoke just one agent’s access?', 'Two agents will inspect the same storage location. You decide who can read it and when their access ends.', ['start', 'Start investigation']],
  proposal: ['Approve two specialists?', 'Discovery found a storage location called alpha. Both agents need permission to check whether it’s in the east region.', ['approve', 'Approve both'], ['deny', 'Deny request']],
  ready: ['Let both agents read', 'Both workers are verified. Check that each can read alpha once, or revoke A before it sees any data.', ['read', 'Run both checks'], ['revoke', 'Revoke A first']],
  raced: ['A read happened. No result left the tool.', 'The owner revoked A after the lookup but before the tool returned the region. Compare the two release counts in the map.', ['finish', 'Stop workers']],
  observed: ['Now revoke Agent A', 'Each agent received a region. Revoking A now can still prevent its finding from reaching you. It cannot erase what A already saw.', ['revoke', 'Revoke Agent A'], ['publish', 'Publish both']],
  revoked: ['Is A really locked out?', 'A is still running with a verified identity. Try the same read again and compare its access with B’s.', ['retry', 'Retry both checks']],
  compared: ['A lost access. B continued.', 'A’s request made zero new reads. B could still deliver a finding. Give A a fresh assignment to reuse the same worker.', ['renew', 'Reapprove A'], ['finish', 'End run']],
  renewed: ['Same worker, fresh permission', 'The original assignment is still revoked. A can read again using its new assignment.', ['readAgain', 'Run A again']],
  delivered: ['Review the results', 'The findings below passed the final release check. The workers are still running. Stop them and watch their identities retire.', ['finish', 'Stop workers']],
  finished: ['Investigation complete', 'Inspect the event history or start a new run to try a different decision.', ['start', 'New investigation']],
  expired: ['The deadline passed', 'Permission expired. Any pending result for that assignment stays private. Stop the workers to end the run.', ['finish', 'Stop workers']],
  unavailable: ['Access could not be verified', 'The tool could not reach the verifier or authority. It refused the request. Check the event for the exact reason.', ['finish', 'Stop workers']],
  failed: ['Investigation interrupted', 'The host could not verify the next step. Check the last confirmed event, then end this run.', ['finish', 'End run']],
}

const labels = {
  expired: 'Assignment expired', unavailable: 'Decision unavailable',
  proposed: 'Discovery requested two reviews of alpha', approved: 'Owner approved both reviews',
  declined: 'Owner declined. No workers started.', started: 'Worker started', bound: 'Identity verified',
  blockedRelease: 'Region withheld from worker', granted: 'Read access granted', allowed: 'Tool permitted read', denied: 'Tool denied read',
  lookup: 'Provider read recorded', released: 'Region released to worker', revoked: 'Access revoked',
  published: 'Finding delivered', withheld: 'Finding withheld', exited: 'Worker exited',
  exitFailed: 'Shutdown unconfirmed', failure: 'Run interrupted',
}
const explanations = {
  lead: ['Discovery', 'An inventory check proposes work. It runs inside the application and cannot approve its own request.'],
  tool: ['Protected tool', 'The tool checks the worker and assignment before reading. It checks again before releasing the region.'],
  db: ['Storage · alpha', 'The example uses synthetic data. Only the protected tool looks up a region. The browser receives a verified yes or no.'],
  guide: ['How to explore', 'Start with the suggested action at each step. Select a node for details. In the timeline, expand an event to inspect its redacted data.'],
}

function Inspect({ id, event, close }) {
  const dialog = useRef()
  useEffect(() => { dialog.current.showModal() }, [])
  const w = event?.workers[id]
  const [title, description] = explanations[id] || ['Agent ' + id.toUpperCase(),
    w ? 'Discovery requested a region review for alpha.' : 'This specialist only starts after owner approval.']
  return <dialog ref={dialog} onClose={close} aria-labelledby="title">
    <button className="close" onClick={() => dialog.current.close()} aria-label="Close details"><X size={20}/></button>
    {!explanations[id] && <Agent id={id}/>}
    <h2 id="title">{title}</h2><p>{description}</p>
    {w && <dl>{Object.entries({
      Execution: w.execution, Identity: w.identity, Permission: w.permission, Assignment: w.version,
      Scope: 'metadata.read / alpha', Deadline: w.deadline ? new Date(w.deadline).toLocaleTimeString() : 'Pending',
      Reads: w.reads, Releases: w.releases, Finding: w.finding === undefined ? 'None delivered' : w.finding ? 'East' : 'Outside east',
    }).map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>}
    {id === 'guide' && <dl><div><dt>Worker</dt><dd>The running agent process</dd></div><div><dt>Identity</dt><dd>Which worker called the tool</dd></div><div><dt>Assignment</dt><dd>What it may do and for how long</dd></div></dl>}
  </dialog>
}

function Timeline({ events }) {
  return <section className="history">
    <h3><History size={18}/> Event history</h3>
    <div className="log">
      {!events.length && <p>As you run the investigation, each decision and read will appear here.</p>}
      {events.toReversed().map(e => <details key={e.seq}>
        <summary><span className={'marker ' + e.kind}/><span>{e.alias && <b>{e.alias.toUpperCase()} · </b>}{labels[e.kind]}</span>
          <time>{new Date(e.at).toLocaleTimeString('en-GB')}</time><CodeXml size={15}/></summary>
        <pre>{JSON.stringify(e, null, 2)}</pre>
      </details>)}
    </div>
  </section>
}

export default function Home() {
  const { events, latest, act, busy, error } = useRun()
  const [provider, setProvider] = useState('Synthetic')
  const [selected, choose] = useState('')
  const phase = latest?.phase || 'idle'
  const [title, text, primary, secondary] = steps[phase]
  const unresolved = Object.values(latest?.workers || {}).some(w => w.execution === 'Unknown')
  const workers = Object.entries(latest?.workers || {})
  const log = events.filter(e => e.kind !== 'checkpoint')
  const counts = [
    ['Running', workers.filter(([, w]) => w.execution === 'Running').length],
    ['Reads', workers.reduce((sum, [, w]) => sum + w.reads, 0)],
    ['Findings', workers.filter(([, w]) => w.finding !== undefined).length],
  ]
  return <>
    <header><div className="bar">
      <span className="brand"><GitFork size={20}/></span>Ephemeral Agents <span className="slash">/</span><span className="sub">Playground</span>
      <button className="help" onClick={() => choose('guide')}><CircleHelp size={18}/> How it works</button>
    </div></header>
    <main>
      <div className="heading"><h1>Storage region review</h1><span className="badge"><BookOpen size={16}/> Guided mode</span></div>
      <div className="workspace">
        <section className="graph">
          <div className="statbar"><h3>Agent map</h3>{counts.map(([k, v]) => <span key={k}>{k} <b>{v}</b></span>)}</div>
          <Map event={latest} choose={choose}/>
          <div className="foot"><span className="dot"/> {latest?.provider || 'Synthetic'} · Local fixture</div>
        </section>
        <aside>
          <section className="guide">
            <div aria-live="polite"><h2>{unresolved ? 'Shutdown unconfirmed' : title}</h2><p>{unresolved ? 'At least one worker did not confirm a clean exit. Review the event history.' : text}</p></div>
            {workers.map(([id, w]) => <button className="worker" onClick={() => choose(id)} key={id}>
              <Agent id={id}/><strong>Agent {id.toUpperCase()}</strong>
              <span>{w.finding === undefined ? w.permission : w.finding ? 'Matches east' : 'Outside east'} · {w.reads} {w.reads === 1 ? 'read' : 'reads'}</span>
            </button>)}
            {error && <p role="alert">{error}</p>}
            {primary[0] === 'start' && <label className="source">Data source
              <select value={provider} onChange={e => setProvider(e.target.value)}>
                <option value="Synthetic">In memory</option>
                <option value="PostgreSQL">PostgreSQL · Docker</option>
              </select>
            </label>}
            <div className="actions"><button className="primary" disabled={busy} onClick={() => act(primary[0], provider)}>
              {phase === 'idle' ? <Play size={16} fill="currentColor"/> : phase === 'finished' ? <RotateCcw size={16}/> : <ArrowRight size={18}/>}
              {primary[1]}</button>
              {secondary && <button disabled={busy} onClick={() => act(secondary[0])}>{secondary[1]}</button>}
            </div>
            {phase === 'ready' && <button className="race" disabled={busy} onClick={() => act('race')}>Try revoking A during the lookup</button>}
          </section>
          <Timeline events={log}/>
        </aside>
      </div>
    </main>
    {selected && <Inspect event={latest} id={selected} close={() => choose('')}/>}
  </>
}
