// F3.9c2 (#343, #344, AC-I32): los ingresos por departamento calculados con microdatos, en el mapa y en las fichas.
// El fixture del CI no los trae (la fuente sale omitida: tiene 4 departamentos y el archivo, 19), así que se suman
// los que exporta web.py (#339), tomados de los datos reales (`mapa-ingresos-calculados.json`).
import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { stringify, unflatten } from 'devalue';

const CALC = JSON.parse(readFileSync('e2e/fixtures/mapa-ingresos-calculados.json', 'utf-8'));
const HOGAR = 'ing_hogar_medio_sagu_svl_calc';
const ETIQUETA = 'calculado por el observatorio a partir de los microdatos de la ECH (INE)';

type Obs = { indicador: string; periodo: string };
const mismo = (a: Obs, b: Obs) => a.indicador === b.indicador && a.periodo === b.periodo;

async function conCalculados(page: Page) {
	const sumar = (archivo: string, agregar: (j: Record<string, never>) => object) =>
		page.route(`**/datos-web/${archivo}`, async (route) => {
			const r = await route.fetch();
			await route.fulfill({ response: r, json: agregar(await r.json()) });
		});
	await sumar('valores/departamento.json', (j) => ({
		...j,
		indicadores: { ...(j.indicadores as object), ...CALC.departamento.indicadores },
		margenes: CALC.departamento.margenes
	}));
	const mvd = CALC.montevideo;
	await sumar('fichas/departamento/01.json', (f) => {
		const obs = f.observaciones as Obs[];
		// la cifra del INE del mismo año y variante: la trae el fixture si tiene los ingresos de 2025; si no, se suma
		const ref = (mvd.referencia as Obs[]).filter((r) => !obs.some((o) => mismo(o, r)));
		return {
			...f,
			observaciones: [...obs, ...ref, ...mvd.observaciones],
			indicadores: { ...mvd.indicadores, ...(f.indicadores as object) },
			capturas: { ...(f.capturas as object), ...mvd.capturas },
			fuentes: { ...(f.fuentes as object), ...mvd.fuentes }
		};
	});
	// Flores: los calculados, sin cifra del INE (no publica la variante por departamento) y con la región del Interior,
	// cuyas series del INE siguen siendo la referencia
	await sumar('fichas/departamento/07.json', (f) => ({
		...f,
		observaciones: [...(f.observaciones as Obs[]), ...CALC.flores.observaciones],
		indicadores: { ...mvd.indicadores, ...(f.indicadores as object) },
		capturas: { ...(f.capturas as object), ...mvd.capturas },
		fuentes: { ...(f.fuentes as object), ...mvd.fuentes },
		// como en los datos publicados: la región trae Ingresos (el fixture del CI no carga las series del INE)
		region: { id: 'INE-2023/region/interior', nivel: 'region', codigo: 'interior', ...(f.region as object), nombre: 'Interior del país', temas: ['Ingresos'] }
	}));
	// La lista del mapa viene en los datos de la página (`+page.server.ts`): se suma al pedir `__data.json`.
	await page.route(/\/__data\.json/, async (route) => {
		const r = await route.fetch();
		if (!(r.headers()['content-type'] ?? '').includes('json')) return route.fulfill({ response: r });
		const cuerpo = await r.json();
		for (const nodo of cuerpo.nodes ?? []) {
			if (nodo?.type !== 'data') continue;
			const datos = unflatten(nodo.data) as { indicadores?: { codigo: string }[]; fuentes?: { id: string }[] };
			if (!datos.indicadores) continue;
			datos.indicadores = [...datos.indicadores.filter((i) => !(i.codigo in CALC.departamento.indicadores)), ...CALC.indicadores];
			// la leyenda nombra la fuente: `fuentes.json` solo trae las activas
			const id = Object.keys(CALC.montevideo.fuentes)[0];
			datos.fuentes = [...(datos.fuentes ?? []).filter((f) => f.id !== id), { id, ...CALC.montevideo.fuentes[id] }];
			nodo.data = JSON.parse(stringify(datos));
		}
		await route.fulfill({ response: r, json: cuerpo });
	});
}

/** Se llega al mapa con un enlace de la app (pide `__data.json`); si todavía no hidrató, se reintenta. */
async function mapaCon(page: Page, ruta: string, listo: (p: Page) => Promise<void>) {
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

test('AC-I32 (mapa): etiqueta y método en la leyenda; margen y referencia del INE en el panel de Montevideo', async ({ page }) => {
	await conCalculados(page);
	const panel = page.getByRole('complementary', { name: 'Territorio seleccionado' });
	await mapaCon(page, `./?indicador=${HOGAR}&nivel=departamento&periodo=2025&territorio=departamento/01`, async () => {
		await expect(panel.getByText('Ingreso por hogar por departamento (calculado) · 2025')).toBeVisible({ timeout: 5_000 });
	});
	await expect(panel.getByRole('heading', { name: 'Montevideo', exact: true })).toBeVisible();

	// Panel: el valor calculado, su margen (2.197,18 → «± 2.197»), la etiqueta, el método y la cifra del INE
	await expect(panel.locator('.valor')).toContainText('109.986');
	await expect(panel.getByText('± 2.197 de margen de error (95 %)')).toBeVisible();
	await expect(panel.getByText(`Valor ${ETIQUETA}. Cómo se calcula`)).toBeVisible();
	const metodo = panel.getByRole('link', { name: 'Cómo se calcula' });
	await expect(metodo).toHaveAttribute('href', /\/fuentes\/ine_ech_microdatos$/);
	await expect(panel.getByText('Referencia: el INE publica 110.868,5 pesos corrientes por mes para Montevideo en 2025.')).toBeVisible();

	// Leyenda: la etiqueta y el enlace al método (en celular, la de abajo del mapa)
	const leyenda = page.getByRole('region', { name: 'Leyenda' }).locator('visible=true');
	await expect(leyenda).toContainText(`Valor ${ETIQUETA}, con margen de error. Cómo se calcula`);
	await expect(leyenda).toContainText('Fuente: INE, Ingresos por departamento calculados');
	await expect(leyenda.getByRole('link', { name: 'Cómo se calcula' })).toHaveAttribute('href', /\/fuentes\/ine_ech_microdatos$/);

	const { violations } = await new AxeBuilder({ page }).include('aside.territorio').analyze();
	const graves = violations.filter((v) => v.impact === 'serious' || v.impact === 'critical');
	expect(graves.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([]);
});

test('AC-I32 (mapa): un indicador del INE no lleva margen, etiqueta de cálculo ni referencia', async ({ page }) => {
	await conCalculados(page);
	const panel = page.getByRole('complementary', { name: 'Territorio seleccionado' });
	await mapaCon(page, './?indicador=pob_total&nivel=departamento&territorio=departamento/01', async () => {
		await expect(panel.getByRole('heading', { name: 'Montevideo', exact: true })).toBeVisible({ timeout: 5_000 });
	});
	await expect(panel.locator('.valor')).toBeVisible();
	await expect(panel.getByText('de margen de error')).toHaveCount(0);
	await expect(panel.getByText(ETIQUETA)).toHaveCount(0);
	await expect(panel.getByText(/^Referencia: el INE publica/)).toHaveCount(0);
});

/** La ficha prerenderizada no pide su JSON: se llega desde /fichas con un enlace de la app (como en Educación). */
async function fichaCon(page: Page, codigo: string, nombre: string) {
	await expect(async () => {
		await page.goto('fichas');
		await page.evaluate((destino) => {
			const a = document.createElement('a');
			a.href = destino;
			document.body.append(a);
			a.click();
		}, new URL(`territorio/departamento/${codigo}`, page.url()).href);
		await expect(page.getByRole('heading', { name: `Ingreso medio de ${nombre}, calculado · 2025` })).toBeVisible({ timeout: 5_000 });
	}).toPass({ timeout: 45_000 });
	return page.locator('section#trabajo');
}

test('AC-I32 (fichas): Montevideo, con margen, etiqueta, método y la cifra del INE de referencia', async ({ page }) => {
	await conCalculados(page);
	const s = await fichaCon(page, '01', 'Montevideo');
	const bloque = s.locator('.calculados');
	await expect(bloque.locator('.tarjeta-cifra')).toHaveCount(2);
	const hogar = bloque.locator('.tarjeta-cifra').first();
	await expect(hogar).toContainText('Por hogar');
	await expect(hogar.locator('.cifra')).toHaveText('109.986');
	await expect(hogar).toContainText('± 2.197 de margen de error (95 %)');
	await expect(hogar).toContainText('Referencia: el INE publica 110.868,5 para Montevideo en 2025.');
	await expect(bloque.locator('.tarjeta-cifra').nth(1)).toContainText('Per cápita');
	await expect(bloque.locator('.pie')).toContainText('Calculado por el observatorio a partir de los microdatos de la ECH (INE). Sin aguinaldo ni valor locativo. Cómo se calcula');
	await expect(bloque.getByRole('link', { name: 'Cómo se calcula' })).toHaveAttribute('href', /\/fuentes\/ine_ech_microdatos$/);

	const { violations } = await new AxeBuilder({ page }).include('section#trabajo').analyze();
	const graves = violations.filter((v) => v.impact === 'serious' || v.impact === 'critical');
	expect(graves.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([]);
	expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBe(0);
});

test('AC-I32 (fichas): Flores, sin referencia propia; el Interior sigue como referencia del INE', async ({ page }) => {
	await conCalculados(page);
	const s = await fichaCon(page, '07', 'Flores');
	const bloque = s.locator('.calculados');
	await expect(bloque.locator('.tarjeta-cifra').first()).toContainText('± 7.831 de margen de error (95 %)');
	await expect(bloque.getByText(/^Referencia:/)).toHaveCount(0);
	await expect(s.getByText(/Ingresos: se publican para el Interior del país/)).toBeVisible();
	// sin series del INE propias, no hay selector vacío
	await expect(s.getByRole('group', { name: 'Elegir la serie' })).toHaveCount(0);
});
