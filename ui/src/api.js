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
