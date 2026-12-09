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

function kbBase(kbId) {
	return kbId ? `/api/kbs/${encodeURIComponent(kbId)}` : '/api/kb';
}

export async function listKbs() {
	return parse(await fetch('/api/kbs'));
}

export async function createKb(params) {
	return parse(await fetch('/api/kbs', {
		method: 'POST',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify(params),
	}));
}

export async function patchKb(id, params) {
	return parse(await fetch(`/api/kbs/${encodeURIComponent(id)}`, {
		method: 'PATCH',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify(params),
	}));
}

export async function deleteKb(id) {
	return parse(await fetch(`/api/kbs/${encodeURIComponent(id)}`, { method: 'DELETE' }));
}

export async function listKbDocs(kbId) {
	const base = kbBase(kbId);
	return parse(await fetch(`${base}/docs`));
}

export async function uploadKbDocs(files, kbId) {
	const base = kbBase(kbId);
	const body = new FormData();
	for (const f of files) body.append('files', f, f.name);
	return parse(await fetch(`${base}/docs`, { method: 'POST', body }));
}

export async function getKbDoc(name, kbId) {
	const base = kbBase(kbId);
	return parse(await fetch(`${base}/docs/${encodeURIComponent(name)}`));
}

export async function saveKbDoc(name, markdown, kbId) {
	const base = kbBase(kbId);
	return parse(await fetch(`${base}/docs/${encodeURIComponent(name)}`, {
		method: 'PUT',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify({ markdown }),
	}));
}

export async function deleteKbDoc(name, kbId) {
	const base = kbBase(kbId);
	return parse(await fetch(`${base}/docs/${encodeURIComponent(name)}`, { method: 'DELETE' }));
}

export async function getKbWatch(kbId) {
	const base = kbBase(kbId);
	const resp = await fetch(`${base}/watch`);
	if (resp.status === 404) return null;
	return parse(resp);
}

export async function scanKbWatch(kbId) {
	const base = kbBase(kbId);
	return parse(await fetch(`${base}/watch/scan`, { method: 'POST' }));
}

export async function listChats(runId) {
	const url = runId ? `/api/chats?run_id=${encodeURIComponent(runId)}` : '/api/chats';
	return parse(await fetch(url));
}

export async function createChat(body = {}) {
	return parse(await fetch('/api/chats', {
		method: 'POST',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify(body),
	}));
}

export async function getChat(id) {
	return parse(await fetch(`/api/chats/${encodeURIComponent(id)}`));
}

export async function patchChat(id, body = {}) {
	return parse(await fetch(`/api/chats/${encodeURIComponent(id)}`, {
		method: 'PATCH',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify(body),
	}));
}

export async function deleteChat(id) {
	return parse(await fetch(`/api/chats/${encodeURIComponent(id)}`, { method: 'DELETE' }));
}

async function send(url, method, body) {
	return parse(await fetch(url, {
		method,
		headers: { 'Content-Type': 'application/json' },
		body: body === undefined ? undefined : JSON.stringify(body),
	}));
}

// --- Settings ---
export async function getSettings() {
	return send('/api/settings', 'GET');
}
export async function patchSettings(changes) {
	return send('/api/settings', 'PATCH', changes);
}
export async function resetSettings(keys) {
	return send('/api/settings/reset', 'POST', { keys });
}

// --- System ---
export async function getSystem() {
	return send('/api/system', 'GET');
}

// --- Providers ---
export async function getProviders() {
	return send('/api/providers', 'GET');
}
export async function putProvider(role, cfg) {
	return send(`/api/providers/${encodeURIComponent(role)}`, 'PUT', cfg);
}
export async function putProviderKey(role, apiKey) {
	return send(`/api/providers/${encodeURIComponent(role)}/key`, 'PUT', { api_key: apiKey });
}
export async function deleteProviderKey(role) {
	return send(`/api/providers/${encodeURIComponent(role)}/key`, 'DELETE');
}
export async function testProvider(role, body = {}) {
	return send(`/api/providers/${encodeURIComponent(role)}/test`, 'POST', body);
}
export async function startReindex() {
	return send('/api/providers/reindex', 'POST');
}

// --- Channels ---
export async function getChannels() {
	return send('/api/channels', 'GET');
}
export async function putTelegramToken(token) {
	return send('/api/channels/telegram/token', 'PUT', { token });
}
export async function deleteTelegramToken() {
	return send('/api/channels/telegram/token', 'DELETE');
}
export async function newPairingCode() {
	return send('/api/channels/telegram/pairing-code', 'POST');
}
export async function unpairTelegram(chatId) {
	return send(`/api/channels/telegram/paired/${encodeURIComponent(chatId)}`, 'DELETE');
}
