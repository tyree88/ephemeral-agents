'use client'

import { useEffect, useRef, useState } from 'react'
import { ArrowRight, BookOpen, Cpu, CircleHelp, CodeXml, GitFork, History, Play, RotateCcw, X } from 'lucide-react'
import Map, { Agent } from './map'
import { examples, outcome, role, presets, taskFor } from '../runtime/examples.mjs'
import { useRun } from './use-run'

function steps(example) {
  return {
    idle: [example.question, example.task, ['start', 'Start investigation']],
    proposal: ['Approve two specialists?', example.task + ' Approval starts both workers with separate five-minute permissions.', ['approve', 'Approve both'], ['deny', 'Deny request']],
    ready: ['Let both agents read', 'Both workers are verified. Let each check its assigned data, or revoke A before it sees any data.', ['read', 'Run both checks'], ['revoke', 'Revoke A first']],
    raced: ['A’s read finished. Its result stayed private.', 'The owner revoked A after the lookup but before the tool returned data. Select each worker to compare release counts.', ['finish', 'Stop workers']],
    partial: ['One finding is ready', 'The other specialist could not provide a verified answer. You can still publish the verified finding or stop both workers.', ['publishPeer', 'Publish verified finding'], ['finish', 'End run']],
    observed: ['Now revoke Agent A', 'Each agent received its data. Revoking A now can still prevent its finding from reaching you. It cannot erase what A already saw.', ['revoke', 'Revoke Agent A'], ['publish', 'Publish both']],
    revoked: ['Is A really locked out?', 'A is still running with a verified identity. Try the same read again and compare its access with B’s.', ['retry', 'Retry both checks']],
    compared: ['A lost access. B continued.', 'A’s retry made zero new reads. B could still deliver a finding. Give A a fresh assignment to reuse the same worker.', ['renew', 'Reapprove A'], ['finish', 'End run']],
    renewed: ['Same worker, fresh permission', 'The original assignment is still revoked. A can read again using its new assignment.', ['readAgain', 'Run A again']],
    delivered: ['Review the results', 'Both findings were verified. A negative finding still counts as a result. The workers are still running. Stop them and watch their identities retire.', ['finish', 'Stop workers']],
    finished: ['Investigation complete', 'Inspect the event history or start a new run to try a different decision.', ['start', 'New investigation']],
    expired: ['The deadline passed', 'Permission expired. Any pending result for that assignment stays private. Stop the workers to end the run.', ['finish', 'Stop workers']],
    unavailable: ['Access could not be verified', 'The tool could not reach the verifier or authority. It refused the request. Check the event for the exact reason.', ['finish', 'Stop workers']],
    inconclusive: ['Review inconclusive', 'A required answer is missing. Any published finding still stands. End the run to retire the workers.', ['finish', 'End run']],
    failed: ['Investigation interrupted', 'The host could not verify the next step. Check the last confirmed event, then end this run.', ['finish', 'End run']],
  }
}

const labels = {
  disconnected: 'Worker disconnected', selected: 'Qwen selected the region tool', assessed: 'Qwen assessed the released region', inconclusive: 'Model decision unavailable',
  expired: 'Assignment expired', unavailable: 'Decision unavailable',
  proposed: 'Discovery proposed two checks', approved: 'Owner approved both reviews',
  declined: 'Owner declined. No workers started.', started: 'Worker started', bound: 'Identity verified',
  blockedRelease: 'Region withheld from worker', granted: 'Read access granted', allowed: 'Tool permitted read', denied: 'Tool denied read',
  lookup: 'Provider read recorded', released: 'Region released to worker', revoked: 'Access revoked',
  published: 'Finding delivered', withheld: 'Finding withheld', exited: 'Worker exited',
  cleanupFailed: 'Fixture cleanup unconfirmed', exitFailed: 'Shutdown unconfirmed', failure: 'Run interrupted',
}
const modelErrors = {
  missing_weights: 'The local Qwen file is missing. Follow the model setup in the example README.',
  invalid_weights: 'The model file did not match the pinned checksum.',
  model_unavailable: 'The host could not start llama-server. Check the local model setup.',
  no_proposal: 'Qwen did not propose the required checks.',
  contradiction: 'The model’s answer conflicted with the authorized evidence. The host withheld it.',
  timeout: 'Inference timed out.',
  invalid_selection: 'Qwen did not select the expected tool and resource.',
  invalid_reply: 'Qwen returned an invalid or unsupported answer.',
}

const explanations = {
  lead: ['Discovery', 'An inventory check proposes work. It runs inside the application and cannot approve its own request.'],
  tool: ['Protected tool', 'The tool checks the worker and assignment before reading. It checks again before releasing data.'],
  guide: ['How to explore', 'Start with the suggested action at each step. Select a node for details. In the timeline, expand an event to inspect its redacted data.'],
}

function Inspect({ id, event, close, example }) {
  const dialog = useRef()
  useEffect(() => { dialog.current.showModal() }, [])
  const w = event?.workers[id]
  const [title, description] = id === 'db'
    ? [example.source + ' · ' + example.target, 'Only the protected tool reads the sample data. The browser receives verified findings.']
    : explanations[id] || [role(example, id), example.task + ' This worker’s assignment covers only ' + example[id].resource + '.']
  return <dialog ref={dialog} onClose={close} aria-labelledby="title">
    <button className="close" onClick={() => dialog.current.close()} aria-label="Close details"><X size={20}/></button>
    {example[id]?.resource && <Agent id={id}/>}
    <h2 id="title">{title}</h2><p>{description}</p>
    {w && <dl>{Object.entries({
      Execution: w.execution, Identity: w.identity, Permission: w.permission, Assignment: w.version,
      Scope: 'metadata.read / ' + example[id].resource, Deadline: w.deadline ? new Date(w.deadline).toLocaleTimeString() : 'Pending',
      'Reads · worker lifetime': w.reads, 'Releases · worker lifetime': w.releases, Finding: w.finding === undefined ? 'None delivered' : w.finding ? example[id].yes : example[id].no,
    }).map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>}
    {id === 'guide' && <dl><div><dt>Worker</dt><dd>The running agent process</dd></div><div><dt>Identity</dt><dd>Which worker called the tool</dd></div><div><dt>Assignment</dt><dd>What it may do and for how long</dd></div></dl>}
  </dialog>
}

function workerLabel(worker, task) {
  if (worker.finding !== undefined) return worker.finding ? task.yes : task.no
  if (worker.permission !== 'Active' || !worker.assessment) return worker.permission
  return worker.assessment === 'Verified' ? 'Answer verified' : worker.assessment
}

function eventLabel(event) {
  if (event.kind === 'denied' && event.reason === 'cancelled') return 'Tool denied read · access revoked'
  if (event.mode === 'Qwen') {
    if (event.kind === 'proposed') return 'Qwen proposed the review'
    if (event.kind === 'assessed') return 'Host verified the model assessment'
    if (event.kind === 'selected' && event.example !== 'storage') return 'Qwen selected the status tool'
    if (event.reason === 'contradiction') return 'Host withheld conflicting assessment'
  }
  const label = labels[event.kind]
  return event.example === 'storage' ? label : label.replace('Region', 'Status')
}

function Timeline({ events }) {
  return <section className="history">
    <h3><History size={18}/> Event history</h3>
    <div className="log">
      {!events.length && <p>As you run the investigation, each decision and read will appear here.</p>}
      {events.toReversed().map(e => <details key={e.seq}>
        <summary><span className={'marker ' + e.kind}/><span>{e.alias && <b>{e.alias.toUpperCase()} · </b>}{eventLabel(e)}</span>
          <time>{new Date(e.at).toLocaleTimeString('en-GB')}</time><CodeXml size={15}/></summary>
        <pre>{JSON.stringify(e, null, 2)}</pre>
      </details>)}
    </div>
  </section>
}

export default function Home() {
  const { events, latest, act, busy, pending, error } = useRun()
  const [provider, setProvider] = useState('Synthetic')
  const [selected, choose] = useState('')
  const phase = latest?.phase || 'idle'
  const [selection, setChoice] = useState()
  const choice = selection ?? latest?.example ?? 'storage'
  const [preset, setPreset] = useState('standard')
  const example = taskFor(latest?.example || choice, latest?.quantity ?? (preset === 'standard' ? 3 : 2))
  const [title, text, primary, secondary] = steps(example)[phase]
  const answer = outcome(latest)
  const upcoming = primary[0] === 'start'
  const live = upcoming ? provider.startsWith('Qwen') : latest?.mode === 'Qwen'
  const interruptedRead = phase === 'finished' && events.some(e =>
    e.kind === 'blockedRelease' && e.alias === 'a' && e.reason === 'cancelled')
  const issues = events.filter(e => e.kind === 'inconclusive')
  const unresolved = phase === 'finished' && events.some(e => ['exitFailed', 'cleanupFailed'].includes(e.kind))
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
      <div className="heading">
        <h1>{example.title}</h1>
        {upcoming ? <div className="modes" role="group" aria-label="Next investigation">
          <button aria-pressed={!live} disabled={pending} onClick={() => setProvider('Synthetic')}><BookOpen size={16}/> Guided</button>
          <button aria-pressed={live} disabled={pending} onClick={() => setProvider('Qwen')}><Cpu size={16}/> Live Qwen</button>
        </div> : <span className="badge">{live ? <Cpu size={16}/> : <BookOpen size={16}/>} {live ? 'Live · Qwen' : 'Guided mode'}</span>}
      </div>
      <div className="workspace">
        <section className="graph">
          <div className="statbar"><h3>Agent map</h3>{counts.map(([k, v]) => <span key={k}>{k} <b>{v}</b></span>)}</div>
          <Map example={example} event={latest} choose={choose}/>
          <div className="foot">
            {latest ? <>{latest.mode} · {latest.provider} · Last observed state</> : 'Select a node to see what it does.'}
          </div>
        </section>
        <aside>
          <section className="guide">
            <div aria-live="polite"><h2>{unresolved ? 'Shutdown unconfirmed' : title}</h2><p>{unresolved ? 'The host could not confirm a clean shutdown. Review the event history.' : answer && phase === 'delivered' ? 'Stop the workers to retire their identities.' : text}</p>
              {interruptedRead && <p>Review incomplete. The lookup ran, but A received no data because you revoked access before release.</p>}
              {answer && <p className="outcome">{answer}</p>}</div>
            {issues.map(issue => <p role="status" key={issue.seq}>
              {issue.alias && <strong>{role(example, issue.alias)} · </strong>}{modelErrors[issue.reason]}
            </p>)}
            {workers.map(([id, w]) => <button className="worker" onClick={() => choose(id)} key={id}>
              <Agent id={id}/><strong>{role(example, id)}</strong>
              <span>{workerLabel(w, example[id])} · {w.reads} {w.reads === 1 ? 'read' : 'reads'}</span>
            </button>)}
            {error && <p role="alert">{error}</p>}
            {upcoming && <label className="source">{latest ? 'Next example' : 'Example'}
              <select disabled={pending} value={choice} onChange={e => { setChoice(e.target.value); setPreset('standard'); setProvider(live ? 'Qwen' : 'Synthetic') }}>
                {Object.entries(examples).map(([id, item]) => <option key={id} value={id}>{item.title}</option>)}
              </select>
            </label>}
            {upcoming && presets[choice] && <label className="source">Test data
              <select disabled={pending} value={preset} onChange={e => setPreset(e.target.value)}>
                {Object.entries(presets[choice]).map(([key, label]) => <option value={key} key={key}>{label}</option>)}
              </select>
            </label>}
            {upcoming && choice === 'storage' && <label className="source">{live ? 'Test data' : 'Data source'}
              <select disabled={pending} value={provider} onChange={e => setProvider(e.target.value)}>
                {live ? <>
                  <option value="Qwen">Original row</option>
                  <option value="QwenChanged">Changed row</option>
                </> : <>
                  <option value="Synthetic">In memory</option>
                  <option value="PostgreSQL">PostgreSQL · Docker</option>
                </>}
              </select>
            </label>}
            <div className="actions"><button className="primary" disabled={busy} onClick={() => act(primary[0], provider, choice, preset)}>
              {phase === 'idle' ? <Play size={16} fill="currentColor"/> : phase === 'finished' ? <RotateCcw size={16}/> : <ArrowRight size={18}/>}
              {pending && !error ? 'Waiting for host…' : primary[1]}</button>
              {secondary && <button disabled={busy} onClick={() => act(secondary[0])}>{secondary[1]}</button>}
            </div>
            {upcoming && !live && <p className="hint">Real workers follow a fixed script. No model or API key needed.</p>}
            {upcoming && <a className="race" style={{ display: "inline-block" }} href="/recovery">Explore SQLite recovery →</a>}
            {upcoming && live && <p className="hint">Requires local Qwen and llama-server. {choice !== 'storage' ? 'Uses in-memory data. The host checks each answer against the evidence.' : 'Storage also requires PostgreSQL in Docker.'} You control approval.</p>}
            {phase === 'ready' && <button className="race" disabled={busy} onClick={() => act('race')}>Try revoking A during the lookup</button>}
          </section>
          <Timeline events={log}/>
        </aside>
      </div>
    </main>
    {selected && <Inspect example={example} event={latest} id={selected} close={() => choose('')}/>}
  </>
}
