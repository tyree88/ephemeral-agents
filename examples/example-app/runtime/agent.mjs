import { tool } from 'ai'
import { z } from 'zod'

const inputSchema = z.strictObject({ resource: z.enum(['alpha', 'beta']) })

// The model-facing tool has no way to supply identity, SQL, or an assignment.
export function registerRegionTool(lookup) {
  return tool({
    description: 'Read the region of one storage resource.',
    inputSchema,
    execute: lookup,
  })
}

export function discover(inventory) {
  return inventory.filter(row => row.status === 'unknown').map(row => row.resource)
}

export async function turn(regionTool, selection, assess = region => ({ matchesEast: region === 'east' })) {
  const input = inputSchema.parse(selection)
  const reply = await regionTool.execute(input, { toolCallId: crypto.randomUUID(), messages: [] })
  if (reply.denied === true) return { denied: true }
  if (typeof reply.region !== 'string') throw new Error('Missing region')
  return assess(reply.region)
}
