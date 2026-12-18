// Public tasks only. The host owns the sample values and checks each answer.
const region = { name: 'Agent', resource: 'alpha', yes: 'Matches east', no: 'Outside east' }
export const examples = {
  storage: {
    title: 'Storage region review', source: 'Storage', target: 'alpha',
    question: 'Can you revoke just one agent’s access?',
    task: 'Two agents check whether storage location alpha is in the east region.',
    a: region, b: region,
  },
  release: {
    title: 'Release readiness', source: 'Deployment', target: 'build + backup',
    question: 'Is this release ready to deploy?',
    task: 'A checks if the build passed. B checks if the last backup is at most 24 hours old.',
    a: { name: 'Build', resource: 'build', yes: 'Build passed', no: 'Build failed' },
    b: { name: 'Backup', resource: 'backup', yes: 'Backup fresh', no: 'Backup stale' },
  },
  order: {
    title: 'Order fulfillment', source: 'Warehouse', target: 'stock + pickup',
    question: 'Can this order ship today?',
    task: 'A checks stock. B checks if a pickup slot is open today.',
    a: { name: 'Stock', resource: 'stock', yes: 'Enough stock', no: 'Low stock' },
    b: { name: 'Pickup', resource: 'pickup', yes: 'Slot open', no: 'No slots' },
  },
}

// Public fixture selectors only. The host owns the corresponding observations.
export const presets = {
  release: { standard: '32-hour backup', fresh: '24-hour backup', late: '25-hour backup', failed: 'Failed build · 24-hour backup' },
  order: { standard: 'Request 3 units', two: 'Request 2 units', closed: 'Request 2 units · pickup closed' },
}

export function taskFor(example, quantity) {
  return example === 'order' ? { ...examples.order,
    task: 'A checks for at least ' + quantity + ' units in stock. B checks if a pickup slot is open today.',
  } : examples[example]
}

export function role(example, id) {
  return example[id].name === 'Agent' ? 'Agent ' + id.toUpperCase() : id.toUpperCase() + ' · ' + example[id].name
}

// A withheld or missing answer is not a failed check.
export function outcome(event) {
  const a = event?.workers.a?.finding
  const b = event?.workers.b?.finding
  if (a === undefined || b === undefined) return
  if (event.example === 'order') {
    if (!a) return 'This order cannot ship today. Fewer than ' + event.quantity + ' units are available.'
    return b ? 'This order can ship today.' : 'This order cannot ship today. No pickup slots remain.'
  }
  if (event.example === 'release') {
    if (!a) return 'Hold the release. The build failed.'
    return b ? 'Both release checks passed.' : 'Hold the release. The latest backup is over 24 hours old.'
  }
}
