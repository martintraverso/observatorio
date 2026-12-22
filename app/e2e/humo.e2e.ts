import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from './base.ts';
import { readFileSync, readdirSync } from 'node:fs';

// Territorios reales del build (sirve igual con el fixture que con los datos completos).
const indice = JSON.parse(readFileSync('build/datos-web/territorios_index.json', 'utf-8')) as {
	nivel: string;
	codigo: string;
	nombre: string;
	depto: string;
}[];
const seccion = indice.find((t) => t.nivel === 'seccion' && t.depto === '07')!;
const segmento = indice.find((t) => t.nivel === 'segmento' && t.depto === '07')!;

// Rutas sin barra inicial: se resuelven contra baseURL (…/observatorio/).
const RUTAS = [
	{ ruta: '', titulo: 'Mapa' },
	{ ruta: 'fichas', titulo: 'Fichas' },
	{ ruta: 'datos', titulo: 'Datos' },
	{ ruta: 'fuentes', titulo: 'Fuentes' },
	{ ruta: 'educacion', titulo: 'Catálogo de educación' },
	{ ruta: 'territorio/departamento/07', titulo: 'Flores' },
	{ ruta: 'territorio/pais/UY', titulo: 'Uruguay' } // #281
];

async function sinErroresDeConsola(page: Page) {
	const errores: string[] = [];
	page.on('console', (m) => m.type() === 'error' && errores.push(m.text()));
	page.on('pageerror', (e) => errores.push(e.message));
	return errores;
}

for (const { ruta, titulo } of RUTAS) {
	test.describe(`/${ruta}`, () => {
		test('carga directa, título, navegación y sin errores', async ({ page }) => {
			const errores = await sinErroresDeConsola(page);
			const r = await page.goto(ruta);
			expect(r?.status()).toBe(200);
			await expect(page.getByRole('heading', { level: 1 })).toHaveText(titulo);
			await expect(page.getByRole('navigation', { name: 'Principal' })).toBeVisible();
			await expect(page.getByRole('combobox', { name: /Buscar departamento/ })).toBeVisible();
			await expect(page.getByRole('contentinfo')).toContainText(/Fuentes?: INE/);
			await page.waitForLoadState('networkidle');
			expect(errores).toEqual([]);
		});

		test('accesibilidad: sin violaciones serias ni críticas (axe)', async ({ page }) => {
			await page.goto(ruta);
			const { violations } = await new AxeBuilder({ page }).analyze();
			const graves = violations.filter((v) => v.impact === 'serious' || v.impact === 'critical');
			expect(graves.map((v) => `${v.id}: ${v.nodes.length} nodos`)).toEqual([]);
		});

		test('AC-G5: áreas táctiles de al menos 44 px (salvo enlaces dentro de un texto)', async ({ page }) => {
			await page.goto(ruta);
			await page.waitForLoadState('networkidle');
			const chicos = await page.evaluate(() => {
				// #281: una casilla dentro de su <label> (Aguinaldo, Valor locativo) se toca en la etiqueta: se mide la etiqueta,
				// como con los radios
				const selector = 'button, input:not([type="radio"]):not(label > input[type="checkbox"]), label:has(> input[type="checkbox"]), select, [role="tab"], [role="combobox"], nav a, td a, .acciones a, label.chip, .segmentado label, label.indicador';
				return [...document.querySelectorAll<HTMLElement>(selector)]
					.filter((e) => e.offsetParent !== null && !e.closest('.maplibregl-ctrl-attrib, .visualmente-oculto'))
					.map((e) => ({ e: `${e.tagName.toLowerCase()} ${(e.textContent || e.getAttribute('aria-label') || '').trim().slice(0, 30)}`, alto: e.getBoundingClientRect().height }))
					.filter((x) => x.alto > 0 && x.alto < 43.5)
					.map((x) => `${x.e} (${Math.round(x.alto)} px)`);
			});
			expect(chicos).toEqual([]);
		});

		test('sin scroll horizontal de la página', async ({ page }) => {
			await page.goto(ruta);
			// #281: la educación de una ficha llega al bajar a la sección (#227); se mide también con ella cargada
			const educacion = page.locator('#educacion');
			if (await educacion.count()) {
				await educacion.scrollIntoViewIfNeeded();
				await page.waitForLoadState('networkidle');
				// si la ficha tiene educación, se espera a que llegue algo concreto (su primer selector o tarjeta)
				await educacion.locator('select, .cuadro').first().waitFor({ timeout: 10_000 }).catch(() => {});
			}
			const desborde = await page.evaluate(
				() => document.documentElement.scrollWidth - document.documentElement.clientWidth
			);
			expect(desborde).toBeLessThanOrEqual(0);
		});
	});
}

test('AC-G3: las URL de sección y segmento abren directo (sitio estático)', async ({ page }) => {
	for (const t of [seccion, segmento]) {
		const r = await page.goto(`territorio/${t.nivel}/${t.codigo}`);
		expect(r?.status()).toBe(200);
		await expect(page.getByRole('heading', { level: 1 })).toHaveText(t.nombre);
		await expect(page.locator('.chip', { hasText: `Código INE ${t.codigo}` })).toBeVisible();
	}
});

test('AC-G3: un territorio inexistente da 404 en español', async ({ page }) => {
	const r = await page.goto('territorio/departamento/99');
	expect(r?.status()).toBe(404);
	await expect(page.getByRole('heading', { level: 1 })).toHaveText('Página no encontrada');
});

test('AC-G1 y AC-G2: valores en es-UY, con fuente y período', async ({ page }) => {
	await page.goto('territorio/departamento/07');
	// las del Censo; la población anual del INE va plegada aparte (#441)
	const filas = page.locator('#poblacion tbody tr:not(details tr), #vivienda tbody tr:not(details tr)');
	await expect(filas).toHaveCount(4);
	// la población anual (con los datos completos), plegada: arranca cerrada
	const anual = page.locator('#poblacion details.anual');
	if (await anual.count()) {
		await expect(anual).not.toHaveAttribute('open');
		await expect(anual.locator('summary')).toHaveText(/^Población anual al 30 de junio, \d{4}–\d{4} \(INE, \d+ valores\)$/);
	}
	const personas = page.getByRole('row', { name: /^Personas / });
	await expect(personas).toContainText('26.271 personas');
	for (const fila of await filas.all()) {
		await expect(fila).toContainText('2023');
		await expect(fila).toContainText('INE · Unidades geoestadísticas Censo 2023');
	}
});

test('navegar entre páginas sin recargar mantiene los datos', async ({ page }) => {
	await page.goto('fichas');
	await page.getByRole('link', { name: 'Flores' }).first().click();
	await expect(page).toHaveURL(/\/observatorio\/territorio\/departamento\/07$/);
	await page.getByRole('link', { name: seccion.nombre }).first().click();
	await expect(page.getByRole('heading', { level: 1 })).toHaveText(seccion.nombre);
	await expect(page.getByRole('navigation', { name: 'Ubicación' })).toContainText('Flores');
});

test('teclado: el primer Tab lleva a "Saltar al contenido"', async ({ page }) => {
	await page.goto('');
	await page.keyboard.press('Tab');
	await expect(page.getByRole('link', { name: 'Saltar al contenido' })).toBeFocused();
});

test('áreas táctiles de al menos 44 px en la navegación', async ({ page }) => {
	await page.goto('');
	for (const link of await page.getByRole('navigation', { name: 'Principal' }).getByRole('link').all()) {
		const caja = await link.boundingBox();
		expect(caja!.height).toBeGreaterThanOrEqual(44);
	}
});

test('AC-G6: las páginas de listado pesan poco (no incrustan el índice ni el manifest)', async ({ request }) => {
	for (const ruta of ['', 'fichas', 'datos', 'fuentes']) {
		const cuerpo = await (await request.get(ruta)).body();
		expect(cuerpo.length, `/${ruta}`).toBeLessThan(150_000);
	}
});

// #455 (AC-V67, AC-V68): la marca del observatorio, opción B «Mosaico» de docs/logo/, en el encabezado y en el favicon
test('el encabezado y el favicon usan la marca del observatorio, no la de Svelte', async ({ page, request }) => {
	await page.goto('');
	const simbolo = page.locator('header a.marca svg.simbolo');
	await expect(simbolo).toHaveAttribute('aria-hidden', 'true');
	await expect(simbolo.locator('path')).toHaveCount(8); // las 8 teselas del mosaico
	await expect(page.locator('header a.marca .nombre')).toHaveText('Observatorio Uruguay');
	const href = await page.locator('link[rel="icon"]').getAttribute('href');
	// Vite incrusta los SVG chicos como data: URI; si no, es un archivo servido
	const favicon = href!.startsWith('data:')
		? decodeURIComponent(href!.slice(href!.indexOf(',') + 1))
		: await (await request.get(new URL(href!, page.url()).toString())).text();
	expect(favicon).toContain('<title>Observatorio Uruguay</title>');
	expect(favicon).not.toMatch(/svelte|#ff3e00/i);
});

// AC-V68: ningún archivo de texto servido (el build) trae el logo de la plantilla de Svelte
test('ningún archivo servido trae el logo de Svelte', () => {
	const conLogo = (readdirSync('build', { recursive: true }) as string[])
		.filter((f) => /\.(html|js|css|svg|json|webmanifest)$/.test(f) && !f.startsWith('datos-web'))
		.filter((f) => /svelte-logo|#ff3e00/i.test(readFileSync(`build/${f}`, 'utf-8')));
	expect(conLogo).toEqual([]);
});
