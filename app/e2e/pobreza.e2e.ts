// F6.7a (#484, AC-PB26, AC-PB28): la pobreza en el mapa. El fixture del CI no la trae (las fuentes están en preparación):
// se suma con los valores reales que exporta web.py (`mapa-pobreza.json`).
import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from './base.ts';
import { readFileSync } from 'node:fs';
import { mapaCon, sumarAlCatalogo, sumarDatos } from './sumar.ts';

const P = JSON.parse(readFileSync('e2e/fixtures/mapa-pobreza.json', 'utf-8'));
const ETIQUETA = 'calculado por el observatorio a partir de los microdatos de la ECH (INE)';

async function conPobreza(page: Page) {
	for (const nivel of ['pais', 'region', 'departamento'])
		await sumarDatos(page, `valores/${nivel}.json`, (j) => ({
			...j,
			indicadores: { ...(j.indicadores as object), ...P.valores[nivel].indicadores },
			margenes: { ...(j.margenes as object), ...P.valores[nivel].margenes }
		}));
	for (const [codigo, extra] of [['01', P.montevideo], ['02', P.artigas]] as const)
		await sumarDatos(page, `fichas/departamento/${codigo}.json`, (f) => ({
			...f,
			observaciones: [
				...(f.observaciones as { indicador: string }[]).filter((o) => !(o.indicador in extra.indicadores)),
				...extra.observaciones
			],
			indicadores: { ...(f.indicadores as object), ...extra.indicadores },
			capturas: { ...(f.capturas as object), ...extra.capturas },
			fuentes: { ...(f.fuentes as object), ...extra.fuentes }
		}));
	await sumarAlCatalogo(page, P.indicadores, P.montevideo.fuentes);
}

const panelDe = (page: Page) => page.getByRole('complementary', { name: 'Territorio seleccionado' });
const enMapa = (page: Page, indicador: string, territorio: string, nombre: string) =>
	mapaCon(page, `./?indicador=${indicador}&nivel=departamento&periodo=2025&territorio=departamento/${territorio}`, async () => {
		await expect(panelDe(page).getByRole('heading', { name: nombre, exact: true })).toBeVisible({ timeout: 5_000 });
	});

async function sinFallasNiDesborde(page: Page, zona: string) {
	const { violations } = await new AxeBuilder({ page }).include(zona).analyze();
	const graves = violations.filter((v) => v.impact === 'serious' || v.impact === 'critical');
	expect(graves.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([]);
	expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBe(0);
}

test('AC-PB26: lo que publica el INE va con la comparación por región, con su margen', async ({ page }) => {
	await conPobreza(page);
	await mapaCon(page, './?indicador=pobreza_personas&periodo=2025', async () => {
		await expect(page.getByText('La pobreza se publica por región: País · Montevideo · Interior.')).toBeVisible({ timeout: 5_000 });
	});
	const filas = page.locator('.comparacion li');
	await expect(filas).toHaveCount(5);
	await expect(filas.nth(0)).toContainText(/Total país\s*16,6 ± 0,7/);
	await expect(filas.nth(1)).toContainText(/Montevideo\s*18,7 ± 1,3/);
	await expect(filas.nth(2)).toContainText(/Interior\s*15,3 ± 0,9/);
	await expect(page.locator('.comparacion')).toContainText('±: margen de error (95 %).');
	await expect(page.locator('.comparacion')).not.toContainText('calculado');
	await sinFallasNiDesborde(page, '.comparacion');
});

test('AC-PB26: un año sin margen publicado no lo nombra', async ({ page }) => {
	await conPobreza(page);
	await mapaCon(page, './?indicador=pobreza_personas&periodo=2023', async () => {
		await expect(page.locator('.comparacion li').first()).toContainText(/Total país\s*19,7/, { timeout: 5_000 });
	});
	await expect(page.locator('.comparacion')).not.toContainText('±');
});

test('AC-PB26, AC-PB28: por departamento, el valor calculado con su etiqueta, su margen, el método y la cifra del INE', async ({ page }) => {
	await conPobreza(page);
	await enMapa(page, 'pobreza_personas_calc', '01', 'Montevideo');
	const panel = panelDe(page);
	await expect(panel.locator('.valor')).toContainText(/^\s*18,7\s*%/);
	await expect(panel.getByText('± 1,0 de margen de error (95 %)')).toBeVisible();
	await expect(panel.getByText(`Valor ${ETIQUETA}. Cómo se calcula`)).toBeVisible();
	await expect(panel.getByRole('link', { name: 'Cómo se calcula' })).toHaveAttribute('href', /\/fuentes\/ine_ech_microdatos_pobreza$/);
	await expect(panel.getByText('Referencia: el INE publica 18,7 % para Montevideo en 2025.')).toBeVisible();
	await expect(panel.getByText(/Total del país: no publicado/)).toHaveCount(0); // el INE sí lo publica (16,6)
	// «Más de»: solo el otro calculado, con su nombre que lo dice y un decimal; nunca los del INE
	const mas = panel.locator('.mas .fila');
	await expect(mas).toHaveCount(1);
	await expect(mas).toContainText(/Hogares en pobreza por departamento \(calculado\)\s*14,1\s*%/);
	const leyenda = page.getByRole('region', { name: 'Leyenda' }).locator('visible=true');
	await expect(leyenda).toContainText(`Valor ${ETIQUETA}, con margen de error. Cómo se calcula`);
	await sinFallasNiDesborde(page, 'aside.territorio');
});

test('AC-PB28: un departamento sin cifra del INE no muestra referencia', async ({ page }) => {
	await conPobreza(page);
	await enMapa(page, 'pobreza_personas_calc', '02', 'Artigas');
	await expect(panelDe(page).locator('.valor')).toContainText(/^\s*23,1\s*%/);
	await expect(panelDe(page).getByText(/^Referencia:/)).toHaveCount(0);
});

test('AC-PB26: un departamento sin valor calculado dice por qué, y no se completa con el Interior', async ({ page }) => {
	await conPobreza(page);
	await enMapa(page, 'pobreza_personas_calc', '07', 'Flores');
	const panel = panelDe(page);
	await expect(panel.getByText(/Sin valor para Flores en 2025: con los hogares encuestados ahí, el margen de error sería demasiado grande/)).toBeVisible();
	await expect(panel.locator('.valor')).toHaveCount(0);
	await expect(panel).not.toContainText('15,3');
});

test('sin la fuente activa, el mapa no ofrece un tema vacío', async ({ page }) => {
	const activos = await (await page.request.get('datos-web/indicadores.json')).text();
	test.skip(activos.includes('"tema":"Pobreza"'), 'la fuente ya está activa en estos datos');
	await page.goto('./');
	await expect(page.locator('input[name=tema][value=Ingresos]')).toHaveCount(1);
	await expect(page.locator('input[name=tema][value=Pobreza]')).toHaveCount(0);
});

test('AC-PB26: el tema ofrece cuatro ítems, los del INE primero', async ({ page }) => {
	await conPobreza(page);
	await mapaCon(page, './?indicador=pobreza_personas&periodo=2025', async () => {
		await expect(page.locator('.comparacion')).toBeVisible({ timeout: 5_000 });
	});
	const cambiar = page.getByRole('button', { name: /Cambiar/ });
	if (await cambiar.isVisible()) await cambiar.click(); // en celular, la hoja de controles
	for (const n of ['Personas bajo la línea de pobreza', 'Hogares bajo la línea de pobreza', 'Personas en pobreza por departamento (calculado)', 'Hogares en pobreza por departamento (calculado)'])
		await expect(page.getByText(n, { exact: true }).locator('visible=true').first()).toBeVisible();
});
