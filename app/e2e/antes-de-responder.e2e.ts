// #407: el sitio es prerenderizado y se ve antes de responder. Lo que una persona escribe o elige en ese rato no se pierde.
// Usa el `test` de Playwright, sin la espera de `base.ts`, y retiene los .js hasta que el test los suelta.
import { expect, test, type Page } from '@playwright/test';
import { readFileSync } from 'node:fs';

const indice = JSON.parse(readFileSync('build/datos-web/territorios_index.json', 'utf-8')) as { nivel: string; codigo: string; nombre: string; depto: string }[];
const seccion = indice.find((t) => t.nivel === 'seccion' && t.depto === '07')!;
const campo = (page: Page) => page.getByRole('combobox', { name: /Buscar departamento/ });
const responde = (page: Page) => page.locator('html[data-hidratada]');

/** Abre la página con los .js retenidos; devuelve cómo soltarlos. */
async function abrirSinResponder(page: Page, ruta: string): Promise<() => void> {
	let soltar = () => {};
	const espera = new Promise<void>((r) => (soltar = r));
	await page.route(/\.js$/, async (r) => {
		await espera;
		await r.continue();
	});
	await page.goto(ruta, { waitUntil: 'commit' });
	await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
	await expect(responde(page)).toHaveCount(0);
	return soltar;
}

test('#407: lo escrito en el buscador abre las sugerencias cuando la página responde', async ({ page }) => {
	const soltar = await abrirSinResponder(page, 'fichas');
	await campo(page).fill('san jose');
	soltar();
	await expect(page.getByRole('listbox', { name: 'Territorios encontrados' }).getByRole('option').first()).toContainText('San José');
	await expect(campo(page)).toHaveValue('san jose');
	await expect(campo(page)).toBeFocused();
});

test('#407: Enter en el buscador antes de que la página responda lleva a la ficha, y Atrás no vuelve a saltar', async ({ page }) => {
	const soltar = await abrirSinResponder(page, 'fuentes/');
	await campo(page).fill(seccion.codigo);
	await campo(page).press('Enter');
	await expect(page).toHaveURL(new RegExp(`/fichas\\?buscar=${seccion.codigo}$`)); // sin JavaScript queda acá: la lista de fichas
	soltar();
	await expect(page).toHaveURL(new RegExp(`/territorio/seccion/${seccion.codigo}$`));
	await expect(page.getByRole('heading', { level: 1 })).toHaveText(seccion.nombre);
	await page.goBack();
	await expect(page.getByRole('heading', { level: 1 })).toHaveText('Fuentes');
});

test('#407: un Enter anticipado sin resultados lo dice y conserva lo escrito', async ({ page }) => {
	const soltar = await abrirSinResponder(page, 'fichas');
	await campo(page).fill('zzzz');
	await campo(page).press('Enter');
	await expect(page).toHaveURL(/\/fichas\?buscar=zzzz$/);
	soltar();
	await expect(page.locator('.buscar .vacio')).toHaveText('Sin resultados para «zzzz».');
	await expect(campo(page)).toHaveValue('zzzz');
});

test('#407: lo elegido en los filtros de Fuentes filtra la tabla cuando la página responde', async ({ page }) => {
	const soltar = await abrirSinResponder(page, 'fuentes/');
	const filas = page.getByRole('table', { name: 'Fuentes de datos' }).locator('tbody tr');
	const todas = await filas.count();
	await page.getByLabel('Estado').selectOption('activa');
	const texto = page.getByRole('searchbox', { name: 'Buscar', exact: true });
	await texto.fill('no existe ninguna');
	await texto.press('Enter'); // no recarga la página
	soltar();
	await expect(filas).toHaveCount(1);
	await expect(filas).toContainText('Ninguna fuente cumple estos filtros.');
	await expect(page).toHaveURL(/\/fuentes\/$/);
	await expect(page.getByLabel('Estado')).toHaveValue('activa');
	await expect(texto).toHaveValue('no existe ninguna');
	await page.getByRole('button', { name: 'Limpiar filtros' }).click();
	await expect(filas).toHaveCount(todas);
});
