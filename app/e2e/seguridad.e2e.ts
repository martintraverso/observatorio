// Tema Seguridad en el mapa (F5.9, #313). El fixture no trae datos del MI (con los datos completos, sí: #441): se suman
// dos delitos con su tasa y su cantidad, con la forma que publica web.py, en Flores y en una seccional de Flores.
import AxeBuilder from '@axe-core/playwright';
import { readFileSync } from 'node:fs';
import { stringify, unflatten } from 'devalue';
import type { Route } from '@playwright/test';
import { expect, test, type Page } from './base';
import { abrirOpciones } from './visual/ayudas';

const indice = JSON.parse(readFileSync('build/datos-web/territorios_index.json', 'utf-8')) as { nivel: string; codigo: string; depto: string }[];
const NIVELES = ['departamento', 'seccional_policial'];
const delito = (codigo: string, corto: string, unidad: string, niveles: string[], familia?: string) => ({
	codigo, nombre: corto, nombre_corto: corto, unidad, tema: 'Seguridad', grupo: '', fuente_id: 'mi_delitos', mapa: true,
	es_derivado: !familia, es_calculado: false, niveles: ['pais', ...niveles], niveles_mapa: niveles, periodos: ['2024', '2025'],
	familia: familia ?? codigo, apertura: familia ? [{ dimension: 'Medida', valor: 'Cantidad' }] : []
});
const POR_100_MIL = 'por 100.000 habitantes';
const DELITOS = [
	delito('crim_hurtos', 'Hurtos: cantidad', 'denuncias', [...NIVELES, 'barrio_mvd'], 'crim_hurtos_tasa'),
	delito('crim_hurtos_tasa', 'Tasa de hurtos', POR_100_MIL, [...NIVELES, 'barrio_mvd']),
	delito('crim_homicidios', 'Homicidios: cantidad', 'víctimas', NIVELES, 'crim_homicidios_tasa'),
	delito('crim_homicidios_tasa', 'Tasa de homicidios', POR_100_MIL, NIVELES)
];
const FUENTE = { id: 'mi_delitos', nombre: 'Delitos denunciados en el Uruguay', organismo: 'Ministerio del Interior (MI)', licencia: 'Licencia DAG', pagina: 'https://catalogodatos.gub.uy/', url_descarga: 'https://catalogodatos.gub.uy/' };
const SEC = { id: 'MI-2025/seccional_policial/0701', nivel: 'seccional_policial', codigo: '0701', nombre: 'Seccional 1' };
const CAPTURA = 'mi_delitos:prueba';

/** Las observaciones de una ficha, en 2025. */
const ficha = (valores: Record<string, number>) => ({
	observaciones: Object.entries(valores).map(([indicador, valor]) => ({
		indicador, periodo: '2025', periodo_inicio: '2025-01-01', periodo_fin: '2025-12-31', tipo_periodo: 'anio', valor, es_estimado: false, captura_id: CAPTURA
	})),
	indicadores: Object.fromEntries(DELITOS.map((d) => [d.codigo, d])),
	capturas: { [CAPTURA]: { id: CAPTURA, fuente_id: FUENTE.id, archivo: 'mi_delitos/prueba.csv.gz', sha256: 'a'.repeat(64), fecha_proceso: '2026-12-17T00:00:00+00:00', url: 'https://catalogodatos.gub.uy/prueba.csv', descargado: '2026-12-09', vigente: true } },
	fuentes: { [FUENTE.id]: FUENTE }
});

async function conSeguridad(page: Page) {
	const valores = (nivel: string, v: Record<string, Record<string, number>>) =>
		page.route(`**/datos-web/valores/${nivel}.json`, (route) =>
			route.fulfill({ json: { nivel, indicadores: Object.fromEntries(Object.entries(v).map(([i, x]) => [i, { '2025': x }])), estimados: {} } })
		);
	await valores('departamento', { crim_homicidios_tasa: { '07': 3.7642, '10': 8.1 }, crim_homicidios: { '07': 1, '10': 17 } });
	await valores('seccional_policial', { crim_hurtos_tasa: { '0702': 900 }, crim_hurtos: { '0701': 38, '0702': 90 } });
	await valores('pais', { crim_homicidios_tasa: { UY: 10.7512 } });
	await page.route('**/datos-web/fichas/departamento/07.json', async (route) => {
		const r = await route.fetch();
		const nueva = ficha({ crim_homicidios_tasa: 3.7642, crim_homicidios: 1, crim_hurtos_tasa: 1327.61, crim_hurtos: 353 });
		await route.fulfill({ response: r, json: { ...(await r.json()), ...nueva } });
	});
	await page.route('**/datos-web/fichas/seccional_policial/0701.json', async (route) => {
		const r = await route.fetch({ url: route.request().url().replace('seccional_policial/0701', 'seccion/0701') });
		await route.fulfill({ response: r, json: { ...(await r.json()), ...SEC, contenidos: {}, relaciones: [], ...ficha({ crim_hurtos: 38, crim_homicidios: 0 }) } });
	});
	// la lista del mapa viene en los datos de la página: se suma al navegar dentro de la app
	await page.route(/\/__data\.json/, async (route) => {
		const r = await route.fetch();
		if (!(r.headers()['content-type'] ?? '').includes('json')) return route.fulfill({ response: r });
		const cuerpo = await r.json();
		for (const nodo of cuerpo.nodes ?? []) {
			if (nodo?.type !== 'data') continue;
			const datos = unflatten(nodo.data) as { indicadores?: { tema: string }[]; fuentes?: object[] };
			if (!datos.indicadores) continue;
			datos.indicadores = [...datos.indicadores.filter((i) => i.tema !== 'Seguridad'), ...DELITOS];
			datos.fuentes = [...(datos.fuentes ?? []), FUENTE];
			nodo.data = JSON.parse(stringify(datos));
		}
		await route.fulfill({ response: r, json: cuerpo });
	});
}

async function abrirMapa(page: Page, consulta = '') {
	await conSeguridad(page);
	await page.goto('fichas');
	await page.evaluate((destino) => {
		const a = document.createElement('a');
		a.href = destino;
		document.body.append(a);
		a.click();
	}, new URL(`./${consulta}`, page.url()).href);
	await expect(page.getByRole('heading', { level: 1, name: 'Mapa' })).toBeVisible();
}

const panel = (page: Page) => page.getByRole('complementary', { name: 'Territorio seleccionado' });

test('AC-C24: Seguridad abre en la tasa de homicidios del último año, y «Ver por» ofrece Tasa y Cantidad', async ({ page }) => {
	await abrirMapa(page);
	await abrirOpciones(page);
	await page.getByRole('group', { name: 'Tema' }).getByText('Seguridad', { exact: true }).click();
	await expect(page).toHaveURL(/indicador=crim_homicidios_tasa&nivel=departamento&periodo=2025/);
	const niveles = page.getByRole('group', { name: 'Nivel territorial' }).getByRole('radio');
	await expect(niveles).toHaveCount(2); // homicidios: sin barrio
	const medida = page.getByRole('group', { name: 'Medida' });
	await expect(medida.getByRole('radio')).toHaveCount(2);
	await expect(medida.getByRole('radio', { name: 'Tasa' })).toBeChecked();
	await medida.getByText('Cantidad', { exact: true }).click();
	await expect(page).toHaveURL(/indicador=crim_homicidios&/);
	await medida.getByText('Tasa', { exact: true }).click();
	await expect(page).toHaveURL(/indicador=crim_homicidios_tasa&/);
	// AC-C28: solo años
	await expect(page.getByLabel('Período').locator('option')).toHaveText(['2024', '2025']);
});

test('AC-C14 y AC-V45: el panel muestra la tasa con un decimal, el total del país y primero la cantidad del mismo delito', async ({ page }) => {
	await abrirMapa(page, '?indicador=crim_homicidios_tasa&nivel=departamento&periodo=2025&territorio=departamento/07');
	await expect(panel(page).locator('.valor')).toHaveText('3,8 por 100.000 habitantes');
	await expect(panel(page).locator('.barras')).toContainText('10,8');
	await expect(page.getByRole('region', { name: 'Leyenda' }).locator('visible=true')).toContainText('Sin dato'); // todos tienen tasa
	await expect(panel(page).locator('.mas li')).toHaveText([/Homicidios: cantidad\s*1 víctima$/, /Tasa de hurtos\s*1\.327,6 por 100\.000 habitantes$/]);
});

test('AC-C15: una seccional sin tasa muestra la cantidad y dice por qué', async ({ page }) => {
	await abrirMapa(page, '?indicador=crim_hurtos_tasa&nivel=seccional_policial&periodo=2025&territorio=seccional_policial/0701');
	await expect(panel(page).locator('.valor')).toHaveText('38 denuncias');
	await expect(panel(page)).toContainText('Hurtos: cantidad · 2025');
	await expect(panel(page)).toContainText('población muy chica para calcular una tasa');
	await expect(panel(page).locator('.barras')).toHaveCount(0);
	await expect(panel(page).locator('.mas li')).toHaveText([/Homicidios: cantidad\s*0 víctimas$/]);
	const leyenda = page.getByRole('region', { name: 'Leyenda' }).locator('visible=true');
	await expect(leyenda).toContainText('Sin tasa: menos de 1.000 habitantes');
});

// #414: los niveles sin datos propios de delitos
for (const [nivel, depto, nombre] of [['seccion', '07', 'Flores'], ['segmento', '07', 'Flores'], ['localidad', '07', 'Flores'], ['ccz_mvd', '01', 'Montevideo']])
	test(`AC-C27 y AC-C32: la ficha de ${nivel} dice dónde hay datos de Seguridad y no lista delitos del departamento`, async ({ page }) => {
		await page.route(`**/datos-web/fichas/${nivel}/*.json`, async (route) => {
			const r = await route.fetch();
			const f = await r.json();
			const delitos = { crim_hurtos: { '2023': 353, '2025': 300 }, crim_hurtos_tasa: { '2023': 1343.7, '2025': 1141.9 } };
			const padres = f.padres.map((p: { nivel: string; valores: object }) => (p.nivel === 'departamento' ? { ...p, valores: { ...p.valores, ...delitos } } : p));
			await route.fulfill({ response: r, json: { ...f, padres, indicadores: { ...f.indicadores, ...ficha({}).indicadores } } });
		});
		// el enlace a la ficha se abre dentro de la app: la página ya armada no pasa por la ruta de arriba
		const { codigo } = indice.find((t) => t.nivel === nivel && t.depto === depto)!;
		await page.goto('fichas');
		await page.evaluate((destino) => {
			const a = document.createElement('a');
			a.href = destino;
			document.body.append(a);
			a.click();
		}, new URL(`./territorio/${nivel}/${codigo}`, page.url()).href);
		const aviso = page.locator('#seguridad .en-padre');
		await expect(aviso).toHaveText(`Seguridad: datos por departamento, seccional policial y barrio → ver ${nombre}`);
		await expect(aviso.getByRole('link')).toHaveAttribute('href', new RegExp(`territorio/departamento/${depto}#seguridad$`));
		await expect(page.locator('#contienen')).toContainText(/Personas \(2023\)\s*[\d.]+ personas/);
		await expect(page.locator('#contienen')).not.toContainText(/hurtos/i);
	});

test('sin datos de delitos, la ficha no ofrece la sección Seguridad', async ({ page }) => {
	const { codigo } = indice.find((t) => t.nivel === 'segmento' && t.depto === '07')!;
	const f = JSON.parse(readFileSync(`build/datos-web/fichas/segmento/${codigo}.json`, 'utf-8'));
	test.skip(Object.keys(f.indicadores).some((i) => i.startsWith('crim_')), 'el build trae los delitos');
	await page.goto(`territorio/segmento/${codigo}`);
	await expect(page.locator('#educacion')).toBeVisible();
	await expect(page.locator('#seguridad')).toHaveCount(0);
	await expect(page.getByRole('navigation', { name: 'Secciones de la ficha' })).not.toContainText('Seguridad');
});

// F5.10b (#415): la sección Seguridad de la ficha
const ANIOS = Array.from({ length: 13 }, (_, i) => 2013 + i);
const serieDe = (indicador: string, valor: (anio: number) => number, es_estimado = false) =>
	ANIOS.map((a) => ({ indicador, periodo: `${a}`, periodo_inicio: `${a}-01-01`, periodo_fin: `${a}-12-31`, tipo_periodo: 'anio', valor: valor(a), es_estimado, captura_id: CAPTURA }));

const SIN_FECHAS =
	/trimestre|semestre|\b(mes(es)?|horas?|enero|febrero|marzo|abril|mayo|junio|julio|agosto|setiembre|septiembre|octubre|noviembre|diciembre|lunes|martes|miércoles|jueves|viernes|sábado|domingo)\b/i;
const SERIES_PAIS = [
	...serieDe('crim_homicidios', () => 376), ...serieDe('crim_homicidios_tasa', (a) => (a === 2025 ? 10.8 : 11.5)),
	...serieDe('crim_hurtos', () => 102841), ...serieDe('crim_hurtos_tasa', () => 2950.2),
	...serieDe('crim_homicidios_carceles', (a) => (a === 2025 ? 17 : 16))
];

const CARCELES = { ...DELITOS[2], codigo: 'crim_homicidios_carceles', nombre: 'Homicidios dolosos consumados en cárceles', mapa: false };

async function abrirFicha(page: Page, ruta: string, observaciones: object[], mas: object = {}) {
	const con = (obs: object[], extra: object = {}) => async (route: Route) => {
		const origen = route.request().url().replace('seccional_policial/0701', 'seccion/0701');
		const r = await route.fetch({ url: origen });
		const f = await r.json();
		const d = ficha({});
		await route.fulfill({
			response: r,
			// con la fuente activa (#441) la ficha ya trae delitos reales: los de la prueba los reemplazan
			json: { ...f, ...extra, observaciones: [...f.observaciones.filter((o: { indicador: string }) => !o.indicador.startsWith('crim_')), ...obs], indicadores: { ...f.indicadores, ...d.indicadores, [CARCELES.codigo]: CARCELES }, capturas: { ...f.capturas, ...d.capturas }, fuentes: { ...f.fuentes, ...d.fuentes } }
		});
	};
	await page.route('**/datos-web/fichas/pais/UY.json', con(SERIES_PAIS));
	await page.route(`**/datos-web/fichas/${ruta}.json`, con(observaciones, mas));
	await page.goto('fichas');
	await page.evaluate((destino) => {
		const a = document.createElement('a');
		a.href = destino;
		document.body.append(a);
		a.click();
	}, new URL(`./territorio/${ruta}`, page.url()).href);
	await expect(page.locator('#seguridad')).toBeVisible();
	return page.locator('#seguridad');
}

test('AC-C25 y AC-C26: la ficha de un departamento muestra un delito a la vez desde 2013 y la tabla del último año', async ({ page }) => {
	const s = await abrirFicha(page, 'departamento/07', [
		...serieDe('crim_homicidios', (a) => (a === 2025 ? 1 : 2)),
		...serieDe('crim_homicidios_tasa', (a) => (a === 2025 ? 3.848 : 7.7)),
		...serieDe('crim_hurtos', (a) => a - 1680),
		...serieDe('crim_hurtos_tasa', () => 1327.55)
	]);
	await expect(s.locator('.resumen .titulo')).toHaveText(`${DELITOS[2].nombre} (víctimas) · 2025`);
	await expect(s.locator('.resumen .valor')).toHaveText(/^3,8\s*por 100\.000 habitantes\s*▼\s*3,9 menos que en 2024\s*País: 10,8\s*calculado\s*$/);
	const grafico = s.locator('figure svg');
	await expect(grafico).toHaveAttribute('aria-label', /2013: 7,7 por 100\.000 habitantes; .*2025: 3,8 .*Total del país: 2013: 11,5/);
	// #441 (AC-V18): la tabla del último año y las notas arrancan plegadas
	const todos = s.locator('details.todos');
	await expect(todos).not.toHaveAttribute('open');
	await expect(todos.locator('summary')).toHaveText('Ver todos los delitos de 2025 y las notas');
	await todos.locator('summary').click();
	const filas = s.locator('tbody tr');
	await expect(filas.first()).toBeVisible();
	await expect(filas).toHaveText([/\(víctimas\)\s*▼\s*1 menos que en 2024\s*1\s*3,8$/, /Hurtos.*\s*▲\s*1 más que en 2024\s*345\s*1\.327,6$/]);
	await s.getByLabel('Delito', { exact: true }).selectOption('crim_hurtos');
	await s.getByText('Cantidad', { exact: true }).first().click();
	await expect(s.locator('.resumen .valor')).toHaveText(/^345\s*denuncias\s*▲\s*1 más que en 2024\s*$/);
	await expect(s.locator('figure svg')).toHaveAttribute('aria-label', /^Evolución: 2013: 333 denuncias; /); // sin el total del país
	await expect(s).toContainText('Las denuncias incluyen tentativas');
	await expect(s).toContainText('Las tasas pueden diferir de las del Ministerio del Interior (que usa otra estimación de población)');
	await expect(s.getByText('Fuente: Ministerio del Interior (AECA), datos abiertos · agregado por el observatorio')).toHaveCount(1);
	// AC-C28: solo años
	await expect(s).not.toContainText(SIN_FECHAS);
	// nada desborda (R4)
	expect(await s.evaluate((e) => [e, ...e.querySelectorAll('table, figure, .resumen')].filter((x) => x.scrollWidth > x.clientWidth + 1).length)).toBe(0);
	expect((await new AxeBuilder({ page }).include('#seguridad').analyze()).violations).toEqual([]);
});

test('AC-C25: la ficha de una seccional enlaza a su departamento; sin tasa, muestra la cantidad; sin casos, no dibuja un gráfico vacío', async ({ page }) => {
	const s = await abrirFicha(page, 'seccional_policial/0701', [...serieDe('crim_homicidios', () => 0), ...serieDe('crim_hurtos', () => 3)], { ...SEC, contenidos: {}, relaciones: [] });
	await expect(s.getByRole('link', { name: 'Flores' })).toHaveAttribute('href', /territorio\/departamento\/07#seguridad$/);
	await expect(s.locator('.resumen .valor')).toHaveText(/^0\s*víctimas\s*igual que en 2024\s*$/);
	await expect(s.getByRole('radio')).toHaveCount(0);
	await expect(s).toContainText('Ningún caso registrado desde 2013.');
	await expect(s.locator('figure')).toHaveCount(0);
	await expect(s).toContainText('Sin tasa: el territorio tiene menos de 1.000 habitantes.');
	await expect(s).toContainText('seccionales que se suprimieron cuentan en el departamento y en el país, no en otra seccional');
	await s.getByLabel('Delito', { exact: true }).selectOption('crim_hurtos');
	await expect(s.locator('figure svg')).toBeVisible();
});

test('AC-C25: la ficha del país no se compara consigo misma y la de un barrio no tiene homicidios', async ({ page }) => {
	// solo el bloque del MI: con la fuente activa (#477), la sección trae también la victimización, con su gráfico y tablas
	const pais = (await abrirFicha(page, 'pais/UY', SERIES_PAIS)).locator('.seguridad');
	await expect(pais.locator('.resumen .valor')).toHaveText(/^10,8\s*por 100\.000 habitantes\s*▼\s*0,7 menos que en 2024\s*calculado\s*$/);
	await expect(pais.locator('figure svg')).not.toHaveAttribute('aria-label', /Total del país/);
	// #416: las cárceles van en una línea aparte, no como otro delito
	await expect(pais.locator('.carceles')).toHaveText(/^Homicidios en cárceles, 2025:\s*17 víctimas\s*\(1 más que en 2024\)\. Están en el total del país y en el de ningún departamento\.$/);
	await expect(pais.locator('tbody tr')).toHaveCount(2);
	await expect(pais.getByLabel('Delito', { exact: true }).locator('option')).toHaveCount(2);

	const { codigo } = indice.find((t) => t.nivel === 'barrio_mvd')!;
	const barrio = await abrirFicha(page, `barrio_mvd/${codigo}`, [...serieDe('crim_hurtos', () => 438), ...serieDe('crim_hurtos_tasa', () => 3145.6)]);
	await expect(barrio.getByLabel('Delito', { exact: true }).locator('option')).toHaveCount(1);
	await expect(barrio.locator('.resumen .valor')).toContainText('País: 2.950,2');
	await expect(barrio).toContainText('no publica los homicidios por barrio');
	await expect(barrio.locator('.carceles')).toHaveCount(0);
	await expect(barrio).toContainText('población INE Censo 2023.');
});

test('AC-C26: una tasa de seccional dice «estimado», y el país se compara en el mismo año', async ({ page }) => {
	const hasta2024 = (o: { periodo: string }) => o.periodo <= '2024';
	const s = await abrirFicha(
		page,
		'seccional_policial/0701',
		[
			...serieDe('crim_homicidios', () => 1).filter(hasta2024),
			...serieDe('crim_homicidios_tasa', () => 5, true).filter(hasta2024),
			...serieDe('crim_hurtos', () => 3)
		],
		{ ...SEC, contenidos: {}, relaciones: [] }
	);
	await expect(s.locator('.resumen .valor')).toHaveText(/País: 11,5\s*calculado · estimado\s*$/);
	// la tabla es de 2025: homicidios no llega a ese año
	await expect(s.locator('caption')).toHaveText('Todos los delitos, 2025');
	await expect(s.locator('tbody tr').first()).toHaveText(/sin dato de 2025\s*—\s*—\s*$/);
});
