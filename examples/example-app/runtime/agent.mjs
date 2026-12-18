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

const checks = {
  build: status => z.enum(['passed', 'failed']).parse(status) === 'passed',
  backup: hours => z.number().nonnegative().parse(hours) <= 24,
  stock: (units, quantity) => z.int().nonnegative().parse(units) >= quantity,
  pickup: slots => z.int().nonnegative().parse(slots) > 0,
}

export async function checkStatus(lookup, selection, assess, quantity = 3) {
  const schema = z.strictObject({ resource: z.enum(Object.keys(checks)) })
  const statusTool = tool({ description: 'Read one operational status.', inputSchema: schema, execute: lookup })
  const input = schema.parse(selection)
  const reply = await statusTool.execute(input, { toolCallId: crypto.randomUUID(), messages: [] })
  if (reply.denied === true) return { denied: true }
  if (assess) return assess(reply.status)
  return { finding: checks[input.resource](reply.status, quantity) }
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
