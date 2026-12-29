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
	await expect(s.getByRole('heading')).toHaveText('Delitos que declaran los hogares y las personas · primer semestre de 2026');
	await expect(s.locator('.cifra')).toHaveText(['3,9 %', '3,1 %', '41,0 %', '35,5 %']);
	const tarjeta = s.locator('.tarjeta-cifra');
	await expect(tarjeta.first()).toContainText('± 0,4 de margen de error (95 %)');
	await expect(tarjeta.first()).toContainText('+0,3 puntos respecto al segundo semestre de 2025');
	await expect(tarjeta.nth(2)).toContainText('Robos: 43,7 % · Estafas: 31,2 %');
	await expect(s.getByRole('row', { name: /Robos a los hogares/ })).toContainText('29,2');
	await expect(s.getByRole('row', { name: /Muy inseguras/ })).toContainText('8,7 %');
	const pie = s.locator(':scope > p');
	await expect(pie).toHaveCount(1);
	await expect(pie).toContainText('Fuente: INE, Encuesta Continua de Hogares.');
	await expect(pie).toContainText('no se comparan directo con los delitos denunciados del Ministerio del Interior');
	await sinFallasNiDesborde(page);
});

test('AC-VI19: las series semestrales se abren a demanda', async ({ page }) => {
	const s = (await ficha(page, 'pais/UY')).locator('.victimizacion');
	await expect(s.locator('svg').first()).toBeHidden();
	await s.getByText('Evolución de los delitos declarados').click();
	const svg = s.locator('svg[data-puntos]').first();
	await expect(svg).toBeVisible();
	await expect(svg).toHaveAttribute('data-puntos', '4');
	await expect(svg.locator('text', { hasText: 'sem.' })).toHaveText(['2.º sem. 24', '1.er sem. 25', '2.º sem. 25', '1.er sem. 26']);
	await expect(s.locator('select').first().locator('option')).toHaveCount(7);
	await s.locator('select').first().selectOption({ label: 'Estafas a las personas' });
	await expect(s.locator('.ultimo').first()).toContainText('12,5');
	await s.getByText('Evolución de la percepción de seguridad').click();
	await expect(s.locator('select').nth(1).locator('option')).toHaveText(['Muy seguras', 'Seguras', 'Inseguras', 'Muy inseguras']);
	await sinFallasNiDesborde(page);
});

test('AC-VI21: la ficha de un departamento no muestra el bloque', async ({ page }) => {
	const s = await ficha(page, 'departamento/07');
	await expect(s.locator('.victimizacion')).toHaveCount(0);
});
