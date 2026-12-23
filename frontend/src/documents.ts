import * as api from './api/endpoints'
import { formatSize } from './format'
import { fill, messages } from './messages'

// The ending of a file's name, with its dot and in small letters; '' without one.
export function endingOf(name: string): string {
  const dot = name.lastIndexOf('.')
  return dot > 0 ? name.slice(dot).toLowerCase() : ''
}

// What the server says of a file it does not take, in Bulgarian; anything
// else is said as the server said it.
export function saidOfFile(text: string): string {
  if (text === 'The file is too big.') {
    return fill(messages.documents.tooBig, { size: formatSize(api.DOCUMENT_MAX_BYTES) })
  }
  if (text === 'This kind of file is not taken.') return messages.documents.refusedKind
  return text
}
