// M10.10 (#88): capturas de referencia de AC-V31, solo en Chromium (proyectos `visual-1440` … `visual-390`).
//
// - Corren con el fixture (el CI de cada PR). Con los datos completos (el deploy) se saltean: esos datos cambian
//   con cada release de datos y las capturas fallarían sin que nada esté roto.
// - Las referencias (`capturas.visual.ts-snapshots/*-linux.png`) son las del runner de CI: la letra se dibuja
//   distinto en otras máquinas. Para actualizarlas, en un PR con la etiqueta `visual` y capturas antes/después:
//   correr el CI, bajar el artefacto `playwright` de la corrida que falla y copiar los `*-actual.png` como
//   referencias (ver app/README.md).
// - Lo que cambia entre corridas se estabiliza: las fechas se reemplazan por «00/00/0000» y los lienzos de
//   MapLibre (mapa y localizador de cerca) se ocultan con CSS (no con una máscara, que taparía también la
//   leyenda superpuesta): paneles, leyenda y textos quedan en la captura.
import { expect, test, type Page } from '../base.ts';
import { stringify, unflatten } from 'devalue';
import { readFileSync } from 'node:fs';
import { detectarDesbordes, esperarQuieta } from './ayudas';

const indice = JSON.parse(readFileSync('build/datos-web/territorios_index.json', 'utf-8')) as { nivel: string; codigo: string; depto: string }[];
/** El fixture tiene unos pocos cientos de territorios; los datos completos, más de 5000. */
const ES_FIXTURE = indice.length < 1000;
const SEGMENTO = indice.find((t) => t.nivel === 'segmento' && t.depto === '07')!;

/** El indicador por defecto de Educación en el mapa (D3): la tasa de promoción en primaria pública. */
const D3 = 'edu_ii_2_2_13_rendimiento_escolar_tasa_promocion_total';

const RUTAS_AC_V31 = [
	{ nombre: 'mapa-departamento', ruta: '?indicador=pob_total&nivel=departamento&periodo=2023' },
	{ nombre: 'mapa-departamento-seleccion', ruta: '?indicador=pob_total&nivel=departamento&periodo=2023&territorio=departamento/07' },
	{ nombre: 'mapa-municipio', ruta: '?indicador=pob_total&nivel=municipio_mvd&periodo=2023' },
	{ nombre: 'mapa-segmento', ruta: '?indicador=pob_total&nivel=segmento&periodo=2023' },
	{ nombre: 'ficha-departamento', ruta: 'territorio/departamento/07' },
	{ nombre: 'ficha-segmento', ruta: `territorio/segmento/${SEGMENTO.codigo}` },
	{ nombre: 'fuentes', ruta: 'fuentes' },
	{ nombre: 'datos', ruta: 'datos' }
];

type MapaLibre = { loaded(): boolean; areTilesLoaded(): boolean };

/** Espera a que terminen de dibujarse el mapa y el localizador de cerca, si la página los tiene. */
async function mapasQuietos(page: Page) {
	await page.waitForFunction(
		() => {
			const w = window as unknown as { __mapa?: MapaLibre; __localizador?: MapaLibre };
			const listo = (m?: MapaLibre) => !m || (m.loaded() && m.areTilesLoaded());
			return listo(w.__mapa) && listo(w.__localizador) && !document.querySelector('.cargando[role="status"]');
		},
		undefined,
		{ timeout: 20_000 }
	);
}

/** Las fechas (generación de los datos, capturas) cambian en cada corrida: se reemplazan por un texto fijo. */
async function fechasFijas(page: Page) {
	await page.evaluate(() => {
		const caminante = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
		for (let n = caminante.nextNode(); n; n = caminante.nextNode()) {
			if (n.textContent && /\d{2}\/\d{2}\/\d{4}/.test(n.textContent)) n.textContent = n.textContent.replace(/\d{2}\/\d{2}\/\d{4}/g, '00/00/0000');
		}
	});
}

/** Captura de página completa; los lienzos de MapLibre no se ven, pero paneles y leyenda quedan. */
const OPCIONES = {
	animations: 'disabled',
	caret: 'hide',
	style: 'canvas.maplibregl-canvas { opacity: 0 !important; }',
	maxDiffPixelRatio: 0.01
} as const;

async function capturar(page: Page, nombre: string) {
	await esperarQuieta(page);
	await mapasQuietos(page);
	await fechasFijas(page);
	await expect(page).toHaveScreenshot(`${nombre}.png`, { ...OPCIONES, fullPage: true });
}

for (const { nombre, ruta } of RUTAS_AC_V31) {
	test(`AC-V31: captura ${nombre}`, async ({ page }) => {
		test.skip(!ES_FIXTURE, 'las capturas de referencia son del fixture (el CI de cada PR)');
		// AC-V31 pide el mapa por municipio: si el fixture dejara de tenerlo, que falle en vez de faltar la captura
		if (nombre === 'mapa-municipio') expect(indice.some((t) => t.nivel === 'municipio_mvd')).toBe(true);
		await page.goto(ruta);
		await capturar(page, nombre);
	});
}

// AC-V53 (#253): Educación en el mapa y en la ficha. La fuente del MEC no está en el fixture del CI: se suman los
// indicadores de educación del mapa con sus valores (`mapa-educacion.json`, de los datos completos) y la educación
// de Flores (`ficha-educacion-flores.json`, la misma de los e2e de la ficha).
const MAPA_EDU = JSON.parse(readFileSync('e2e/fixtures/mapa-educacion.json', 'utf-8'));
const EDU_FLORES = JSON.parse(readFileSync('e2e/fixtures/ficha-educacion-flores.json', 'utf-8'));
const EDU_PAIS = JSON.parse(readFileSync('e2e/fixtures/ficha-educacion-pais.json', 'utf-8'));

async function conEducacion(page: Page) {
	const sumar = (archivo: string, agregar: (j: Record<string, unknown>) => Record<string, unknown>) =>
		page.route(`**/datos-web/${archivo}`, async (route) => {
			const r = await route.fetch();
			await route.fulfill({ response: r, json: agregar(await r.json()) });
		});
	await sumar('valores/departamento.json', (j) => ({ ...j, indicadores: { ...(j.indicadores as object), ...MAPA_EDU.departamento } }));
	// el fixture no publica totales del país (no hay `valores/pais.json`): el de educación lo trae el fixture del MEC
	await page.route('**/datos-web/valores/pais.json', (route) =>
		route.fulfill({ json: { nivel: 'pais', indicadores: MAPA_EDU.pais, estimados: {} } })
	);
	for (const [ficha, edu] of [['departamento/07', EDU_FLORES], ['pais/UY', EDU_PAIS]] as const) {
		await sumar(`fichas/${ficha}.json`, (f) => ({
			...f,
			educacion: true,
			capturas: { ...(f.capturas as object), ...edu.capturas },
			fuentes: { ...(f.fuentes as object), ...edu.fuentes }
		}));
		await page.route(`**/datos-web/fichas/${ficha}/educacion.json`, (route) => route.fulfill({ json: edu }));
	}
}

/**
 * La lista del mapa viene en los datos de la página (`+page.server.ts`, prerenderizados), no en un JSON aparte: se
 * llega al mapa navegando dentro de la app, que pide `__data.json`, y ahí se suman los indicadores de educación.
 */
async function mapaConEducacion(page: Page, ruta: string) {
	await page.route(/\/__data\.json/, async (route) => {
		const r = await route.fetch();
		if (!(r.headers()['content-type'] ?? '').includes('json')) return route.fulfill({ response: r }); // p. ej. una página sin datos
		const cuerpo = await r.json();
		for (const nodo of cuerpo.nodes ?? []) {
			if (nodo?.type !== 'data') continue;
			const datos = unflatten(nodo.data) as { indicadores?: object[]; fueraDelMapa?: Record<string, number> };
			if (!datos.indicadores) continue;
			const sinUso = new Set(['formula', 'nota', 'columna_origen', 'cuadro', 'corte']); // como `+page.server.ts`
			datos.indicadores.push(
				...MAPA_EDU.indicadores.map((i: object) => Object.fromEntries(Object.entries(i).filter(([k]) => !sinUso.has(k))))
			);
			datos.fueraDelMapa = { ...datos.fueraDelMapa, ...MAPA_EDU.fuera_del_mapa };
			nodo.data = JSON.parse(stringify(datos));
		}
		await route.fulfill({ response: r, json: cuerpo });
	});
	// Un enlace de la propia app: SvelteKit lo sigue sin recargar y pide los datos del mapa. Si todavía no hidrató, el
	// navegador carga el `/` prerenderizado (sin educación) y el mapa cae en Población: se reintenta hasta que el panel
	// muestre Educación, para no tomar nunca esa captura como referencia.
	await expect(async () => {
		await page.goto('fichas');
		await page.evaluate((destino) => {
			const a = document.createElement('a');
			a.href = destino;
			document.body.append(a);
			a.click();
		}, new URL(ruta, page.url()).href);
		await expect(page.getByRole('heading', { name: 'Más de Educación en Flores' })).toBeVisible({ timeout: 5_000 });
	}).toPass({ timeout: 45_000 });
}

test('AC-V53: captura mapa-educacion-seleccion', async ({ page }) => {
	test.skip(!ES_FIXTURE, 'las capturas de referencia son del fixture (el CI de cada PR)');
	await conEducacion(page);
	await mapaConEducacion(page, `./?indicador=${D3}&nivel=departamento&periodo=2024&territorio=departamento/07`);
	await expect(page).toHaveURL(new RegExp(`indicador=${D3}`));
	const panel = page.getByRole('complementary', { name: 'Territorio seleccionado' });
	await expect(panel.getByRole('heading', { name: 'Flores', exact: true })).toBeVisible();
	await expect(panel.getByText('Promoción en primaria pública · 2024')).toBeVisible();
	// #289 (V-32): la leyenda y la barra compacta tampoco usan el nombre largo del cuadro; la barra, en ≤ 2 líneas
	const leyenda = page.getByRole('region', { name: 'Leyenda' }).locator('visible=true').getByRole('heading');
	await expect(leyenda).toContainText('Promoción en primaria pública');
	await expect(leyenda).not.toContainText('educación primaria común');
	const resumen = page.locator('.barra-opciones .resumen');
	// la barra compacta está en celular y tableta (≤ 900 px, AC-V13): ahí tiene que verse
	if (page.viewportSize()!.width <= 900) {
		await expect(resumen).toBeVisible();
		await expect(resumen).toHaveText(/^Promoción en primaria pública · /);
		const lineas = await resumen.evaluate((e) => Math.round(e.getBoundingClientRect().height / parseFloat(getComputedStyle(e).lineHeight)));
		expect(lineas).toBeLessThanOrEqual(2);
	}
	expect(await detectarDesbordes(page)).toEqual([]); // R4 / AC-V5, con los datos de educación
	await capturar(page, 'mapa-educacion-seleccion');
});

// La sección Educación de la ficha de Flores y de la del país (AC-V63, con la serie 2002–2024): selects, resumen, gráfico
// y pie con la fuente (M14.4a), con el detalle plegado. Se captura la sección sola: la ficha entera ya está en `ficha-departamento`. Se llega desde /fichas para que la app
// pida el JSON de la ficha (la carga directa viene prerenderizada, sin `educacion: true`).
for (const [ac, nivel, codigo, nombre, cual] of [
	['AC-V53', 'departamento', '07', 'Flores', 'first'],
	['AC-V63', 'pais', 'UY', 'Uruguay', 'last']
] as const)
	test(`${ac}: captura ficha-${nivel}-educacion`, async ({ page }) => {
		test.skip(!ES_FIXTURE, 'las capturas de referencia son del fixture (el CI de cada PR)');
		await conEducacion(page);
		const seccion = page.locator('#educacion');
		// sin hidratar, el clic carga la ficha prerenderizada (sin educación): se reintenta hasta que lleguen las tarjetas
		await expect(async () => {
			await page.goto('fichas');
			await page.getByRole('link', { name: nombre, exact: true })[cual]().click();
			await expect(page).toHaveURL(new RegExp(`territorio/${nivel}/${codigo}$`));
			await seccion.scrollIntoViewIfNeeded();
			// la sección pide su archivo al acercarse a la pantalla
			await expect(seccion.locator('.resumen')).toBeVisible({ timeout: 5_000 });
		}).toPass({ timeout: 45_000 });
		await expect(seccion.getByText('Cargando…')).toHaveCount(0);
		await esperarQuieta(page);
		await mapasQuietos(page);
		await fechasFijas(page);
		// el índice de secciones es fijo arriba y taparía el comienzo de la sección según el desplazamiento (ya está en
		// la captura `ficha-departamento`)
		expect(await detectarDesbordes(page)).toEqual([]); // R4 / AC-V5, con los datos de educación
		// AC-V64 (M14.4a): con el detalle plegado, la sección de Flores mide como mucho 900 px de alto a 1440
		if (page.viewportSize()!.width >= 1440) expect((await seccion.boundingBox())!.height).toBeLessThanOrEqual(900);
		await page.getByRole('navigation', { name: 'Secciones de la ficha' }).evaluate((n) => (n.style.visibility = 'hidden'));
		await expect(seccion).toHaveScreenshot(`ficha-${nivel}-educacion.png`, OPCIONES);
	});
