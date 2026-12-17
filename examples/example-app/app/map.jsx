import { useEffect, useRef, useState } from 'react'
import { Background, Handle, Position, ReactFlow, ReactFlowProvider, useNodesState, useReactFlow } from '@xyflow/react'
import { role } from '../runtime/examples.mjs'
import { Database, ShieldCheck, ZoomIn, ZoomOut, Scan } from 'lucide-react'

export function Agent({ id }) {
  const lead = id === 'lead'
  return <svg aria-hidden="true" width="46" height="46" viewBox="0 0 48 48" fill="none">
    <g stroke="#193137" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round">
      <path d="M24 13V7" /><circle cx="24" cy="6" r="3" fill="#fff" />
      <rect x="3" y="23" rx="3" width="42" height="9" fill="#193137" />
      <path d="M9 20q0-7 7-7h16q7 0 7 7v13q0 6-6 6H15q-6 0-6-6Z" fill={lead ? '#b9a7ff' : id === 'a' ? '#ffbe70' : '#67dfc1'} />
      <rect x="14" y="19" width="20" height="12" rx="6" fill="#193137"/>
      <path d="M20 24v2m8-2v2" stroke="#fff" strokeWidth="3"/>
      {lead ? <path d="M21 35h6"/> : <path d="M19 40v3m10-3v3"/>}
    </g>
  </svg>
}

function MapNode({ data }) {
  const { id, title, subtitle, muted, choose } = data
  return <>
    <Handle type="target" position={Position.Top} />
    <button data-state={subtitle} className={'mapNode ' + id + (muted ? ' muted' : '')} onClick={() => choose(id)}>
      {id === 'tool' ? <ShieldCheck size={28}/> : id === 'db' ? <Database size={26}/> : <Agent id={id}/>}
      <span><strong>{title}</strong><small>{subtitle}</small></span>
    </button>
    <Handle type="source" position={Position.Bottom} />
  </>
}
const nodeTypes = { role: MapNode }
const fit = { padding: '22px', maxZoom: 1.18 }

function toolSubtitle(event) {
  if (event?.kind === 'denied') return 'Denied · ' + (event.reason === 'cancelled' ? 'revoked' : event.reason)
  if (event?.kind === 'blockedRelease') return 'Withheld before release'
  if (['allowed', 'lookup', 'released', 'published'].includes(event?.kind)) return 'metadata.read · checked'
  return 'metadata.read'
}

function buildNodes(example, event, choose, gap) {
  const workers = event?.workers || {}
  const node = (id, title, subtitle, x, y, muted = false) => ({
    id, type: 'role', width: 198, height: id === 'db' ? 66 : 76, position: { x, y }, data: { id, title, subtitle, muted, choose },
  })
  return [
    node('lead', 'Discovery', event?.proposed ? 'Checks proposed' : 'Inventory check', 0, 0),
    ...['a', 'b'].map((id, i) => {
      const w = workers[id]
      const label = w ? (w.execution === 'Running' ? w.permission : w.execution) : 'Not started'
      return node(id, role(example, id), label, i ? gap : -gap, 139, !w)
    }),
    node('tool', 'Protected tool', toolSubtitle(event), 0, 282),
    node('db', event?.provider === 'PostgreSQL' ? 'PostgreSQL' : example.source, example.target, 0, 403),
  ]
}

function Canvas({ example, event, choose, narrow }) {
  const workers = event?.workers || {}
  const { fitView, zoomIn, zoomOut } = useReactFlow()
  const gap = narrow ? 110 : 151
  const [nodes, setNodes, onNodesChange] = useNodesState(() => buildNodes(example, event, choose, gap))
  useEffect(() => {
    const next = buildNodes(example, event, choose, gap)
    setNodes(prev => next.map(item => {
      const existing = prev.find(n => n.id === item.id)
      return existing ? { ...existing, ...item } : item
    }))
  }, [example, event, choose, gap, setNodes])
  const edges = ['lead:a', 'lead:b', 'a:tool', 'b:tool', 'tool:db'].map(id => {
    const [source, target] = id.split(':')
    const active = source === 'lead' ? workers[target] : source === 'tool'
      ? Object.values(workers).some(w => w.reads) : workers[source]?.reads
    const blocked = ['Revoked', 'Expired', 'Unconfirmed'].includes(workers[source]?.permission)
    return { id, source, target, type: 'smoothstep', style: {
      stroke: blocked ? '#b63853' : active ? '#197c69' : '#8faba8', strokeDasharray: active && !blocked ? '' : '5 5', strokeWidth: 2,
    } }
  })
  return <>
    <ReactFlow nodes={nodes} edges={edges} onNodesChange={onNodesChange} nodeTypes={nodeTypes} fitView fitViewOptions={fit}
      nodesDraggable={false} nodesConnectable={false} elementsSelectable={false}
      zoomOnScroll={false} preventScrolling={false} panOnDrag={!narrow} minZoom={0.35}>
      <Background color="#bcd2cd" gap={19} size={1.25}/>
    </ReactFlow>
    <div className="zoom">
      <button aria-label="Zoom out" onClick={() => zoomOut()}><ZoomOut size={17}/></button>
      <button aria-label="Fit map" onClick={() => fitView(fit)}><Scan size={17}/></button>
      <button aria-label="Zoom in" onClick={() => zoomIn()}><ZoomIn size={17}/></button>
    </div>
  </>
}

export default function Map(props) {
  const wrapper = useRef(null)
  const [size, setSize] = useState(null)
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect
      setSize({ width, height })
    })
    observer.observe(wrapper.current)
    return () => observer.disconnect()
  }, [])
  return <div ref={wrapper} className="canvas">
    {size && <ReactFlowProvider key={size.width + ':' + size.height}>
      <Canvas {...props} narrow={size.width < 510}/>
    </ReactFlowProvider>}
  </div>
}
