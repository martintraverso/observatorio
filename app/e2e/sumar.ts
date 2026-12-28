// Sumar a los datos servidos los de una fuente que el fixture del CI no trae (ingresos y pobreza calculados, F3.9 y F6.7).
import { expect, type Page } from './base.ts';
import { stringify, unflatten } from 'devalue';

export type Json = Record<string, never>;

/** Cambia la respuesta de un archivo de `datos-web/`; si no existe (el fixture del CI no tiene regiones con datos), lo crea. */
export const sumarDatos = (page: Page, archivo: string, agregar: (j: Json) => object) =>
	page.route(`**/datos-web/${archivo}`, async (route) => {
		// si el test termina con un pedido en vuelo, Playwright descarta la respuesta: no es una falla
		const r = await route.fetch();
		const cuerpo = r.ok() ? await r.json().catch((e: Error) => { if (!e.message.includes('disposed')) throw e; }) : {};
		if (!cuerpo) return;
		await route.fulfill(r.ok() ? { response: r, json: agregar(cuerpo) } : { status: 200, json: agregar(cuerpo) });
	});

/** La lista del mapa viene en los datos de la página (`+page.server.ts`): se suma al pedir `__data.json`. */
export async function sumarAlCatalogo(page: Page, indicadores: { codigo: string }[], fuentes: Record<string, object>) {
	const codigos = new Set(indicadores.map((i) => i.codigo));
	await page.route(/\/__data\.json/, async (route) => {
		const r = await route.fetch();
		if (!(r.headers()['content-type'] ?? '').includes('json')) return route.fulfill({ response: r });
		const cuerpo = await r.json();
		for (const nodo of cuerpo.nodes ?? []) {
			if (nodo?.type !== 'data') continue;
			const datos = unflatten(nodo.data) as { indicadores?: { codigo: string }[]; fuentes?: { id: string }[] };
			if (!datos.indicadores) continue;
			datos.indicadores = [...datos.indicadores.filter((i) => !codigos.has(i.codigo)), ...indicadores];
			// la leyenda nombra la fuente: `fuentes.json` solo trae las activas
			datos.fuentes = [
				...(datos.fuentes ?? []).filter((f) => !(f.id in fuentes)),
				...Object.entries(fuentes).map(([id, f]) => ({ id, ...f }))
			];
			nodo.data = JSON.parse(stringify(datos));
		}
		await route.fulfill({ response: r, json: cuerpo });
	});
}

/** Se llega al mapa con un enlace de la app (pide `__data.json`); si todavía no hidrató, se reintenta. */
export async function mapaCon(page: Page, ruta: string, listo: (p: Page) => Promise<void>) {
	await expect(async () => {
		await page.goto('fichas');
		await page.evaluate((destino) => {
			const a = document.createElement('a');
			a.href = destino;
			document.body.append(a);
			a.click();
		}, new URL(ruta, page.url()).href);
		await listo(page);
	}).toPass({ timeout: 45_000 });
}
