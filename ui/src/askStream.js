/**
 * parseSseBlocks — split a text buffer on '\n\n' and parse complete SSE blocks.
 *
 * Returns { events: [{ event, data }], rest }
 *   `rest` is the trailing incomplete piece (last split segment).
 */
export function parseSseBlocks(buffer) {
  const parts = buffer.split('\n\n');
  const rest = parts.pop(); // may be '' if buffer ends with '\n\n'
  const events = [];

  for (const block of parts) {
    let eventName = 'message';
    let dataLines = [];

    for (const line of block.split('\n')) {
      if (line.startsWith('event: ')) {
        eventName = line.slice(7);
      } else if (line.startsWith('data: ')) {
        dataLines.push(line.slice(6));
      }
    }

    if (dataLines.length === 0) {
      continue; // skip blocks with no data
    }

    const raw = dataLines.join('\n');
    let data;
    try {
      data = JSON.parse(raw);
    } catch {
      data = raw;
    }

    events.push({ event: eventName, data });
  }

  return { events, rest };
}

/**
 * askStream — POST to /api/ask and dispatch SSE events.
 *
 * @param {{
 *   question: string,
 *   runId?: string|null,
 *   lang?: string,
 *   onProgress?: (data: any) => void,
 *   onSources?: (data: any) => void,
 *   onToken?: (data: any) => void,
 *   onError?: (data: any) => void,
 *   signal?: AbortSignal
 * }} opts
 */
export async function askStream({ question, runId = null, lang, onProgress, onSources, onToken, onError, signal }) {
  const body = { question, run_id: runId };
  if (lang) body.lang = lang;
  const resp = await fetch('/api/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  });

  if (!resp.ok) {
    try {
      const body = await resp.json();
      throw new Error(body.detail || resp.statusText);
    } catch (e) {
      if (e instanceof Error && e.message) {
        throw e;
      }
      throw new Error(resp.statusText);
    }
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let done = false;

  while (!done) {
    const { value, done: streamDone } = await reader.read();
    done = streamDone;
    buffer += decoder.decode(value, { stream: true });

    const { events, rest } = parseSseBlocks(buffer);
    buffer = rest;

    for (const { event, data } of events) {
      if (event === 'progress') {
        onProgress?.(data);
      } else if (event === 'sources') {
        onSources?.(data);
      } else if (event === 'token') {
        onToken?.(data);
      } else if (event === 'error') {
        onError?.(data);
      } else if (event === 'done') {
        return;
      }
    }
  }

  // Flush remaining buffer
  const { events } = parseSseBlocks(buffer + '\n\n');
  for (const { event, data } of events) {
    if (event === 'progress') {
      onProgress?.(data);
    } else if (event === 'sources') {
      onSources?.(data);
    } else if (event === 'token') {
      onToken?.(data);
    } else if (event === 'error') {
      onError?.(data);
    }
  }
}
