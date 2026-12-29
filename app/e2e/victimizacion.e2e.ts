// F5.y6 (#476, AC-VI18 a AC-VI21): la victimización en la sección Seguridad del país. El fixture del CI no la trae: se
// suma la de la ficha real que exporta web.py (`ficha-victimizacion.json`).
import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from './base.ts';
import { readFileSync } from 'node:fs';
import { mapaCon, sumarDatos } from './sumar.ts';

const UY = JSON.parse(readFileSync('e2e/fixtures/ficha-victimizacion.json', 'utf-8'))['pais/UY'];
type Obs = { indicador: string };

/** La ficha con los valores de la victimización; se llega con un enlace de la app, que pide el JSON. */
async function ficha(page: Page, id: string) {
	await sumarDatos(page, `fichas/${id}.json`, (f) => ({
		...f,
		observaciones: [...((f.observaciones ?? []) as Obs[]).filter((o) => !(o.indicador in UY.indicadores)), ...UY.observaciones],
		...Object.fromEntries(['indicadores', 'capturas', 'fuentes'].map((k) => [k, { ...((f[k] ?? {}) as object), ...UY[k] }]))
	}));
	const s = page.locator('section#seguridad');
	await mapaCon(page, `territorio/${id}`, async () => {
		await expect(s.getByRole('heading', { name: 'Seguridad', exact: true })).toBeVisible({ timeout: 5_000 });
	});
	return s;
}

async function sinFallasNiDesborde(page: Page) {
	const { violations } = await new AxeBuilder({ page }).include('section#seguridad').analyze();
	const graves = violations.filter((v) => v.impact === 'serious' || v.impact === 'critical');
	expect(graves.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(' ')}`)).toEqual([]);
	expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBe(0);
}

test('AC-VI18, AC-VI20: Uruguay, el último semestre con su margen, el cambio escrito y la fuente una vez', async ({ page }) => {
	const s = (await ficha(page, 'pais/UY')).locator('.victimizacion');
	await expect(s.getByRole('heading')).toHaveText('Robos y estafas que declaran los hogares y las personas · primer semestre de 2026');
	await expect(s.locator('.cifra')).toHaveText(['3,9 %', '3,1 %', '41,0 %', '35,5 %']);
	const tarjeta = s.locator('.tarjeta-cifra');
	await expect(tarjeta.first()).toContainText('± 0,4 de margen de error (95 %)');
	await expect(tarjeta.first()).toContainText('+0,3 puntos');
	await expect(s).toContainText('Los cambios son respecto al segundo semestre de 2025.');
	await expect(tarjeta.nth(2)).toContainText('Robos: 43,7 % · Estafas: 31,2 %');
	await expect(s.getByRole('row', { name: /Robos a los hogares/ })).toContainText('29,2');
	await expect(s.getByRole('row', { name: /Muy inseguras/ })).toContainText('8,7 %');
	await expect(s.getByText('Fuente:')).toHaveCount(1);
	const pie = s.locator(':scope > p').last();
	await expect(pie).toContainText('Fuente: INE, Encuesta Continua de Hogares.');
	await expect(pie).toContainText('no son comparables con los delitos denunciados del Ministerio del Interior');
	await expect(pie).toContainText('muchos delitos son estacionales');
	await sinFallasNiDesborde(page);
});

test('AC-VI19: las series semestrales se abren a demanda', async ({ page }) => {
	const s = (await ficha(page, 'pais/UY')).locator('.victimizacion');
	const svg = s.locator('svg');
	await expect(svg).toBeHidden();
	await s.getByText('Evolución por semestre').click();
	await expect(svg).toBeVisible();
	await expect(svg.locator('text.eje', { hasText: 'S' })).toHaveText(['S2 2024', 'S1 2025', 'S2 2025', 'S1 2026']);
	await expect(svg).toHaveAttribute('aria-label', /segundo semestre de 2024: 5,2 %; .*; primer semestre de 2026: 3,9 %$/);
	await expect(s.locator('figcaption')).toContainText('El eje no empieza en 0.');
	await expect(s.locator('option')).toHaveCount(15);
	await s.getByLabel('Dato').selectOption({ label: 'Estafas a las personas' });
	await expect(svg.locator('text.valor')).toHaveText(['26,9', '12,5']);
	await s.getByLabel('Dato').selectOption({ label: 'Reportados: estafas' });
	await expect(svg.locator('text.valor')).toHaveText(['16,2', '31,2']);
	await s.getByLabel('Dato').selectOption({ label: 'Muy inseguras' });
	await expect(svg.locator('text.valor')).toHaveText(['7,5', '8,7']);
	await sinFallasNiDesborde(page);
});

test('AC-VI21: la ficha de un departamento no muestra el bloque', async ({ page }) => {
	const s = await ficha(page, 'departamento/07');
	await expect(s.locator('.victimizacion')).toHaveCount(0);
});
