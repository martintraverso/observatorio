// F6.7b (#485, AC-PB27, AC-PB28): la sección Pobreza de las fichas. El fixture del CI no trae la pobreza: se suma con las
// fichas reales que exporta web.py (`fichas-pobreza.json`).
import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from './base.ts';
import { readFileSync } from 'node:fs';
import { mapaCon, sumarDatos } from './sumar.ts';

const P = JSON.parse(readFileSync('e2e/fixtures/fichas-pobreza.json', 'utf-8'));
type Obs = { indicador: string };

/** La ficha con su pobreza; se llega con un enlace de la app, que pide el JSON (la prerenderizada no lo pide). */
async function seccion(page: Page, id: string) {
	for (const [otra, x] of Object.entries<Record<string, object>>(P))
		await sumarDatos(page, `fichas/${otra}.json`, (f) => ({
			...f,
			...(x.region ? { region: x.region } : {}),
			observaciones: [...((f.observaciones ?? []) as Obs[]).filter((o) => !(o.indicador in x.indicadores)), ...(x.observaciones as Obs[])],
			...Object.fromEntries(['indicadores', 'capturas', 'fuentes'].map((k) => [k, { ...((f[k] ?? {}) as object), ...x[k] }]))
		}));
	const s = page.locator('section#pobreza');
	await mapaCon(page, `territorio/${id}`, async () => {
		await expect(s.getByRole('heading', { name: 'Pobreza', exact: true })).toBeVisible({ timeout: 5_000 });
	});
	return s;
}

async function sinFallasNiDesborde(page: Page) {
	const { violations } = await new AxeBuilder({ page }).include('section#pobreza').analyze();
	const graves = violations.filter((v) => v.impact === 'serious' || v.impact === 'critical');
	expect(graves.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([]);
	expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBe(0);
}

test('AC-PB27: Uruguay, las cuatro incidencias con su margen y las aperturas', async ({ page }) => {
	const s = await seccion(page, 'pais/UY');
	await expect(s.locator('.cifra')).toHaveText(['16,6 %', '13,2 %', '1,7 %', '1,3 %']);
	await expect(s.getByText('Personas bajo la línea de pobreza, por grupo de edad · 2025')).toBeVisible();
	await expect(s.locator('.tarjeta-cifra').first()).toContainText('± 0,7 de margen de error (95 %)');
	await expect(s.getByRole('table')).toHaveCount(3);
	await expect(s.getByRole('row', { name: /Menores de 6 años/ })).toContainText('29,1 % ± 1,8');
	await expect(s).not.toContainText('calculado');
	await sinFallasNiDesborde(page);
	await s.getByText('Evolución de la pobreza y la indigencia').click();
	await expect(s.locator('select option').first()).toHaveText('Personas bajo la línea de pobreza');
	await sinFallasNiDesborde(page);
});

test('AC-PB27: Montevideo muestra la cifra del INE, no la calculada, y las líneas', async ({ page }) => {
	const s = await seccion(page, 'departamento/01');
	await expect(s.locator('.cifra')).toHaveText(['18,7 %', '14,1 %', '2,3 %', '1,7 %']);
	await expect(s.locator('.tarjeta-cifra').first()).toContainText('± 1,3'); // el margen del INE; el del cálculo es 1,0
	await expect(s).toContainText('Líneas por persona, en pesos corrientes por mes · nov 2026');
	await expect(s.getByRole('row', { name: /Línea de pobreza, hogares que alquilan/ })).toContainText('$ 25.705');
	await expect(s).not.toContainText(/calculad/i);
	await sinFallasNiDesborde(page);
});

test('AC-PB27: una parte del Interior dice dónde están las líneas y no dibuja una evolución de dos años', async ({ page }) => {
	const s = await seccion(page, 'region/interior-5000');
	await expect(s.locator('.cifra')).toHaveText(['14,9 %', '12,3 %', '1,4 %', '1,1 %']);
	await expect(s).toContainText('Las líneas de pobreza se publican para todo el Interior del país.');
	await expect(s.locator('details')).toHaveCount(0);
	await sinFallasNiDesborde(page);
});

test('AC-PB27, AC-PB28: un departamento, los calculados con su etiqueta y el Interior como referencia', async ({ page }) => {
	const s = await seccion(page, 'departamento/02');
	await expect(s.locator('.cifra')).toHaveText(['23,1 %', '19,6 %']);
	await expect(s.locator('.tarjeta-cifra').first()).toContainText('± 5,1 de margen de error (95 %)');
	await expect(s.locator('.tarjeta-cifra').first()).toContainText('Referencia: el INE publica 15,3 % (± 0,9) para el Interior del país.');
	await expect(s).toContainText('Calculado por el observatorio a partir de los microdatos de la ECH (INE).');
	await expect(s.getByRole('link', { name: 'Cómo se calcula' })).toHaveAttribute('href', /\/fuentes\/ine_ech_microdatos_pobreza$/);
	// la pobreza no aparece como un ingreso calculado
	await expect(page.locator('section#trabajo')).not.toContainText('línea de pobreza');
	await sinFallasNiDesborde(page);
});

test('AC-PB27: un departamento sin valor dice por qué y nombra al Interior, sin tomar su cifra', async ({ page }) => {
	const s = await seccion(page, 'departamento/07');
	await expect(s.locator('.cifra')).toHaveCount(0);
	await expect(s).toContainText('Sin valor calculado para Flores');
	await expect(s).toContainText('el INE publica para el Interior del país: 15,3 % (± 0,9) de personas bajo la línea de pobreza y 12,5 % (± 0,7) de hogares bajo la línea de pobreza (2025).');
	await sinFallasNiDesborde(page);
});
