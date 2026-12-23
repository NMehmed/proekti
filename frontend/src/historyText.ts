import type { Action, ActionVerb } from './api/types'
import { formatDate, formatMoney } from './format'
import { fill, messages } from './messages'

// How a status is said depends on what has it.
const statusesOf: Partial<Record<ActionVerb, Readonly<Record<string, string>>>> = {
  project_edited: messages.projectStatuses,
  member_edited: messages.members.statuses,
  task_edited: messages.statuses,
  checkpoint_edited: messages.checkpoints.statuses,
}

// How one value of a change is said.
function valueOf(verb: ActionVerb, field: string, value: string | null): string {
  if (!value) return messages.history.nothing
  if (field === 'due_date') return formatDate(value)
  if (field === 'planned_budget' || field === 'amount') return formatMoney(value)
  const statuses = statusesOf[verb]
  if (field === 'status' && statuses && value in statuses) return statuses[value]
  return value
}

// One entry of the history: what was done, and under it every field that changed.
export function describeAction(action: Action): { what: string; changes: string[] } {
  const fields = messages.history.fields
  return {
    what: fill(messages.history.verbs[action.verb], {
      target: action.target_title,
    }),
    changes: action.changes.map((change) =>
      fill(messages.history.change, {
        field: fields[change.field as keyof typeof fields] ?? change.field,
        old: valueOf(action.verb, change.field, change.old),
        new: valueOf(action.verb, change.field, change.new),
      }),
    ),
  }
}
