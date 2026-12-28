// Exporta el historial de Prime Video a CSV. Pegar en la consola de
// https://www.primevideo.com/settings/watch-history (recién recargada, sin hacer scroll).
// Basado en watch-history-exporter-for-amazon-prime-video, de John Goodliff.
// No envía nada fuera: lee los datos de la página y descarga un fichero.
(async () => {
	const QUIET_MS = 10000; // termina tras este tiempo sin novedades
	const items = new Map();
	const diag = { url: location.origin + location.pathname, plantillas: 0, noJson: 0, widgets: 0, respuestas: 0, errores: [] };
	const log = (...a) => console.log('[Prime]', ...a);
	const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

	const decode = (s) => new DOMParser().parseFromString(String(s ?? ''), 'text/html').documentElement.textContent;
	const fecha = (t) => {
		const d = new Date(typeof t === 'string' && /^\d+$/.test(t) ? Number(t) : t ?? NaN);
		return Number.isNaN(d.getTime()) ? '' : d.toISOString().replace('T', ' ').slice(0, 19);
	};

	const add = (dia, tipo, serie, ep) => {
		const row = {
			fecha_utc: fecha(ep.time), dia: dia ?? '', tipo,
			titulo: decode(serie?.title?.text),
			episodio: tipo === 'Serie' ? decode(ep.title?.text) : '',
			id: serie?.gti ?? '', id_episodio: tipo === 'Serie' ? ep.gti ?? '' : '',
			ruta: serie?.title?.href ?? '',
		};
		items.set([row.fecha_utc || row.dia, row.id || row.titulo, row.id_episodio || row.episodio].join('|'), row);
	};

	// Busca los widgets de historial a cualquier profundidad
	const scan = (o) => {
		if (!o || typeof o !== 'object') return;
		if (o.widgetType === 'watch-history') {
			diag.widgets++;
			const dias = o.content?.content?.titles ?? o.content?.titles;
			for (const d of Array.isArray(dias) ? dias : []) {
				for (const t of Array.isArray(d?.titles) ? d.titles : []) {
					if (Array.isArray(t.children) && t.children.length) t.children.forEach((e) => add(d.date, 'Serie', t, e));
					else add(d.date, 'Película', t, t);
				}
			}
			return;
		}
		Object.values(o).forEach(scan);
	};
	const scanText = (txt) => {
		let obj;
		try { obj = JSON.parse(txt); } catch { return false; }
		try { scan(obj); } catch (e) { diag.errores.push(String(e)); }
		return true;
	};

	// Intercepta fetch y XHR antes de provocar ninguna carga
	const fetchOrig = window.fetch;
	const sendOrig = XMLHttpRequest.prototype.send;
	window.fetch = async function (...args) {
		const r = await fetchOrig.apply(this, args);
		r.clone().text().then((t) => { if (scanText(t)) diag.respuestas++; }).catch(() => {});
		return r;
	};
	XMLHttpRequest.prototype.send = function (...args) {
		this.addEventListener('load', () => {
			if (this.responseType === '' || this.responseType === 'text') { if (scanText(this.responseText)) diag.respuestas++; }
			else if (this.responseType === 'json') { diag.respuestas++; scan(this.response); }
		});
		return sendOrig.apply(this, args);
	};

	try {
		for (const s of document.querySelectorAll('script[type="text/template"], script[type="application/json"]')) {
			diag.plantillas++;
			if (!scanText(s.textContent.trim())) diag.noJson++;
		}
		log(`${items.size} elementos en la página inicial. Cargando el resto; deja esta pestaña visible...`);

		let n = items.size, h = document.documentElement.scrollHeight, last = Date.now();
		while (Date.now() - last < QUIET_MS) {
			window.scrollTo(0, document.documentElement.scrollHeight - window.innerHeight - 300);
			await sleep(250);
			window.scrollTo(0, document.documentElement.scrollHeight);
			await sleep(750);
			if (items.size !== n || document.documentElement.scrollHeight !== h) {
				if (items.size !== n) log(`${items.size} elementos...`);
				n = items.size; h = document.documentElement.scrollHeight; last = Date.now();
			}
		}
	} finally {
		window.fetch = fetchOrig;
		XMLHttpRequest.prototype.send = sendOrig;
	}

	diag.elementos = items.size;
	diag.diasEnPantalla = document.querySelectorAll('[data-automation-id^="wh-date"]').length;
	log('Diagnóstico (sin títulos):', JSON.stringify(diag));
	if (!items.size) return log('No se ha encontrado historial. Copia la línea de diagnóstico.');

	const rows = [...items.values()];
	const esc = (v) => `"${String(v).replaceAll('"', '""')}"`;
	const csv = [Object.keys(rows[0]), ...rows.map(Object.values)].map((r) => r.map(esc).join(',')).join('\n');
	const a = document.createElement('a');
	a.href = URL.createObjectURL(new Blob(['\ufeff' + csv], { type: 'text/csv' }));
	a.download = `prime-historial-${Date.now()}.csv`;
	document.body.append(a);
	a.click();
	a.remove();
	setTimeout(() => URL.revokeObjectURL(a.href), 60000);
	log(`Listo: ${rows.length} elementos en ${a.download}`);
})().catch((e) => console.error('[Prime] Error:', e));
