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

/** Abre /fichas?buscar=… (a donde lleva el Enter anticipado) con el índice retenido; devuelve cómo soltarlo. */
async function conSaltoPendiente(page: Page): Promise<() => void> {
	let soltar = () => {};
	const espera = new Promise<void>((r) => (soltar = r));
	await page.route('**/territorios_index.json', async (r) => {
		await espera;
		await r.continue();
	});
	await page.goto(`fichas?buscar=${seccion.codigo}`);
	await responde(page).waitFor({ state: 'attached' });
	await expect(campo(page)).toHaveValue(seccion.codigo);
	return soltar;
}

test('#407: tocar otro enlace mientras carga el índice cancela el salto del Enter anticipado', async ({ page }) => {
	// los datos de Fuentes llegan después que el índice: la navegación sigue en curso cuando el salto se decide
	let soltarDatos = () => {};
	const datos = new Promise<void>((r) => (soltarDatos = r));
	await page.route('**/fuentes/__data.json*', async (r) => {
		await datos;
		await r.continue();
	});
	const soltarIndice = await conSaltoPendiente(page);
	await page.getByRole('navigation', { name: 'Principal' }).getByRole('link', { name: 'Fuentes' }).click();
	const indiceListo = page.waitForResponse('**/territorios_index.json');
	soltarIndice();
	await (await indiceListo).finished();
	soltarDatos();
	await expect(page.getByRole('heading', { level: 1 })).toHaveText('Fuentes');
	await expect(page).toHaveURL(/\/fuentes\/$/);
});

test('#438: el salto se cancela con el clic en el enlace, sin esperar a que el router empiece a navegar', async ({ page }) => {
	// después del clic, SvelteKit espera un cuadro (o 100 ms) antes de `beforeNavigate` (client.js, 3.2.0): acá esa espera dura 3 s
	await page.addInitScript(() => {
		const original = window.setTimeout;
		window.setTimeout = ((f: () => void, ms?: number) => original(f, ms === 100 ? 3000 : ms)) as typeof window.setTimeout;
		addEventListener('click', () => (window.requestAnimationFrame = () => 0), { capture: true });
	});
	const fichasPedidas: string[] = [];
	page.on('request', (r) => {
		if (r.url().includes('/datos-web/fichas/')) fichasPedidas.push(r.url());
	});
	const soltarIndice = await conSaltoPendiente(page);
	await page.getByRole('navigation', { name: 'Principal' }).getByRole('link', { name: 'Fuentes' }).click();
	const indiceListo = page.waitForResponse('**/territorios_index.json');
	soltarIndice();
	await (await indiceListo).finished();
	await expect(page).toHaveURL(/\/fichas\?buscar=/); // el índice llegó antes de que el router empezara a navegar
	await expect(page.getByRole('heading', { level: 1 })).toHaveText('Fuentes');
	expect(fichasPedidas).toEqual([]);
});

test('#438: abrir un enlace en otra pestaña no cancela el salto del Enter anticipado', async ({ page }) => {
	const soltar = await conSaltoPendiente(page);
	await page.getByRole('navigation', { name: 'Principal' }).getByRole('link', { name: 'Fuentes' }).click({ modifiers: ['ControlOrMeta'] });
	soltar();
	await expect(page).toHaveURL(new RegExp(`/territorio/seccion/${seccion.codigo}$`));
});

test('#407: Escape mientras carga el índice cancela el salto del Enter anticipado', async ({ page }) => {
	const soltar = await conSaltoPendiente(page);
	await campo(page).press('Escape');
	soltar();
	// cuando el índice llega, la flecha abre las sugerencias: para entonces el salto ya se decidió
	await expect(async () => {
		await campo(page).press('ArrowDown');
		await expect(page.getByRole('option').first()).toBeVisible({ timeout: 200 });
	}).toPass();
	await expect(page).toHaveURL(/\/fichas\?buscar=/);
});

test('#407: lo elegido en los filtros de Fuentes filtra la tabla cuando la página responde', async ({ page }) => {
	const soltar = await abrirSinResponder(page, 'fuentes/');
	const filas = page.getByRole('table', { name: 'Fuentes de datos' }).locator('tbody tr');
	const todas = await filas.count();
	await page.getByLabel('Estado').selectOption('activa');
	await page.getByLabel('Nivel').selectOption('departamento');
	await page.getByLabel('Organismo').selectOption({ index: 1 });
	const organismo = await page.getByLabel('Organismo').inputValue();
	const texto = page.getByRole('searchbox', { name: 'Buscar', exact: true });
	await texto.fill('no existe ninguna');
	await texto.press('Enter'); // no recarga la página
	soltar();
	await expect(filas).toHaveCount(1);
	await expect(filas).toContainText('Ninguna fuente cumple estos filtros.');
	await expect(page).toHaveURL(/\/fuentes\/$/);
	await expect(page.getByLabel('Estado')).toHaveValue('activa');
	await expect(page.getByLabel('Nivel')).toHaveValue('departamento');
	await expect(page.getByLabel('Organismo')).toHaveValue(organismo);
	await expect(texto).toHaveValue('no existe ninguna');
	await page.getByRole('button', { name: 'Limpiar filtros' }).click();
	await expect(filas).toHaveCount(todas);
});

// #408: lo mismo en el mapa (tema y nivel) y en el selector de la serie de las fichas
test('#408: el tema y el nivel elegidos en el mapa antes de que la página responda se aplican', async ({ page }, info) => {
	test.skip(info.project.name.includes('movil'), 'en el móvil las opciones del mapa están en una hoja que se abre con JavaScript');
	// como el resto de los tests del mapa (SIN_MAPA en playwright.config.ts): en WebKit el panel no queda estable antes de responder
	test.skip(info.project.name.startsWith('safari'), 'el mapa no se prueba en Safari');
	const soltar = await abrirSinResponder(page, '');
	const tema = page.getByRole('group', { name: 'Tema' }).getByRole('radio', { name: 'Vivienda' });
	const nivel = page.locator('input[name="nivel"][value="seccion"]');
	// como una persona: tocando la etiqueta (el radio del tema está oculto en su chip; WebKit no lo marca directo)
	await page.locator('label.chip').filter({ has: page.locator('input[name="tema"][value="Vivienda"]') }).click();
	await page.locator('label.nivel').filter({ has: page.locator('input[value="seccion"]') }).click();
	await expect(tema).toBeChecked();
	await expect(nivel).toBeChecked();
	soltar();
	await responde(page).waitFor({ state: 'attached' });
	await expect(tema).toBeChecked();
	await expect(nivel).toBeChecked();
	await expect(page).toHaveURL(/nivel=seccion/);
	await expect(page.getByRole('group', { name: 'Indicador' }).getByRole('radio', { checked: true })).toHaveCount(1);
	expect(new URL(page.url()).searchParams.get('indicador') ?? '').toMatch(/^viv/);
});

// #429: «Ver por» (AC-V38). Antes de responder, la página prerenderizada trae solo el «Ver por» del indicador inicial
// (Personas: Sexo); por eso se prueba con «Mujeres» y no con «Rural», que es de otra familia.
test('#429: el «Ver por» elegido en el mapa antes de que la página responda se aplica y queda en la URL', async ({ page }, info) => {
	test.skip(info.project.name.includes('movil'), 'en el móvil las opciones del mapa están en una hoja que se abre con JavaScript');
	test.skip(info.project.name.startsWith('safari'), 'el mapa no se prueba en Safari');
	const soltar = await abrirSinResponder(page, '');
	const mujeres = page.locator('input[name="ver-por-Sexo"][value="pob_mujeres"]');
	await page.locator('label.segmento').filter({ has: mujeres }).click();
	await expect(mujeres).toBeChecked();
	soltar();
	await responde(page).waitFor({ state: 'attached' });
	await expect(page).toHaveURL(/indicador=pob_mujeres/);
	await expect(mujeres).toBeChecked();
	await expect(page.locator('label.segmento.activo')).toHaveText('Mujeres');
});

test('#429: una opción de «Ver por» que no es de la familia que quedó se ignora: queda el indicador del tema, sin error', async ({ page }, info) => {
	test.skip(info.project.name.includes('movil') || info.project.name.startsWith('safari'), 'como el test anterior');
	// el tema pasa a Vivienda: «Sexo → Mujeres» era de Personas y no corresponde. (La condición de nivel y período no se
	// puede armar con el fixture: Personas, Hombres y Mujeres tienen los mismos niveles y períodos.)
	const errores: string[] = [];
	page.on('pageerror', (e) => errores.push(e.message));
	const soltar = await abrirSinResponder(page, '');
	await page.locator('label.chip').filter({ has: page.locator('input[name="tema"][value="Vivienda"]') }).click();
	await page.locator('label.segmento').filter({ has: page.locator('input[name="ver-por-Sexo"][value="pob_mujeres"]') }).click();
	soltar();
	await responde(page).waitFor({ state: 'attached' });
	await expect(page.getByRole('group', { name: 'Tema' }).getByRole('radio', { name: 'Vivienda' })).toBeChecked();
	expect(new URL(page.url()).searchParams.get('indicador') ?? '').toMatch(/^viv/);
	await expect(page.locator('input[name="ver-por-Sexo"]')).toHaveCount(0);
	expect(errores).toEqual([]);
});

test('#429: sin tocar nada, la URL no cambia al responder', async ({ page }, info) => {
	test.skip(info.project.name.includes('movil') || info.project.name.startsWith('safari'), 'como el test anterior');
	const soltar = await abrirSinResponder(page, '?indicador=pob_hombres');
	soltar();
	await responde(page).waitFor({ state: 'attached' });
	await expect(page.locator('input[name="ver-por-Sexo"][value="pob_hombres"]')).toBeChecked();
	expect(new URL(page.url()).searchParams.get('indicador')).toBe('pob_hombres');
});

const fichaPais = JSON.parse(readFileSync('build/datos-web/fichas/pais/UY.json', 'utf-8')) as { observaciones: { indicador: string; tipo_periodo: string }[] };
const conSerie = new Set(fichaPais.observaciones.filter((o) => o.tipo_periodo !== 'censo').map((o) => o.indicador)).size > 1;

test('#408: el indicador elegido en la serie de la ficha antes de que la página responda se conserva', async ({ page }) => {
	test.skip(!conSerie, 'el build no trae series en la ficha del país (como en CI)');
	const soltar = await abrirSinResponder(page, 'territorio/pais/UY');
	// la ficha del país puede tener más de una serie: cada selector con su id, para que su etiqueta lo nombre
	const ids = await page.locator('select[id^="serie-"]').evaluateAll((s) => s.map((x) => x.id));
	expect(new Set(ids).size).toBe(ids.length);
	const serie = page.locator('div.serie').filter({ has: page.locator('select'), visible: true }).last(); // la de Pobreza arranca plegada (#438)
	const selector = serie.getByLabel('Indicador', { exact: true });
	const segunda = selector.locator('option').nth(1);
	const [valor, nombre] = [await segunda.getAttribute('value'), (await segunda.textContent())!.trim()];
	await selector.selectOption(valor!);
	soltar();
	await responde(page).waitFor({ state: 'attached' });
	await expect(selector).toHaveValue(valor!);
	const literal = nombre.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
	await expect(serie.locator('figure svg')).toHaveAttribute('aria-label', new RegExp(`^${literal}:`));
});
