async function parse(resp) {
	if (!resp.ok) {
		let detail = resp.statusText;
		try { const j = await resp.json(); detail = j.detail || detail; } catch {}
		throw new Error(detail);
	}
	return resp.json();
}

export async function runDemo() {
	return parse(await fetch('/api/demo', { method: 'POST' }));
}

export async function uploadFiles(files) {
	const body = new FormData();
	for (const f of files) body.append('files', f, f.name);
	return parse(await fetch('/api/reconcile', { method: 'POST', body }));
}

export async function indexFiles(files) {
	const body = new FormData();
	for (const f of files) body.append('files', f, f.name);
	return parse(await fetch('/api/index', { method: 'POST', body }));
}

export function csvUrl(runId) {
	return `/api/runs/${runId}/csv`;
}

export async function listKbDocs() {
	return parse(await fetch('/api/kb/docs'));
}

export async function uploadKbDocs(files) {
	const body = new FormData();
	for (const f of files) body.append('files', f, f.name);
	return parse(await fetch('/api/kb/docs', { method: 'POST', body }));
}

export async function getKbDoc(name) {
	return parse(await fetch(`/api/kb/docs/${encodeURIComponent(name)}`));
}

export async function saveKbDoc(name, markdown) {
	return parse(await fetch(`/api/kb/docs/${encodeURIComponent(name)}`, {
		method: 'PUT',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify({ markdown }),
	}));
}

export async function deleteKbDoc(name) {
	return parse(await fetch(`/api/kb/docs/${encodeURIComponent(name)}`, { method: 'DELETE' }));
}

export async function getKbWatch() {
	const resp = await fetch('/api/kb/watch');
	if (resp.status === 404) return null;
	return parse(resp);
}

export async function scanKbWatch() {
	return parse(await fetch('/api/kb/watch/scan', { method: 'POST' }));
}
