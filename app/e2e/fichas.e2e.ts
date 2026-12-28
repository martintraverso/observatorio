import AxeBuilder from '@axe-core/playwright';
import { expect, test } from './base.ts';
import { existsSync, readFileSync } from 'node:fs';
import { observacionesEducacion } from './educacion.ts';

const indice = JSON.parse(readFileSync('build/datos-web/territorios_index.json', 'utf-8')) as {
	nivel: string;
	codigo: string;
	nombre: string;
	depto: string;
	padre_id: string | null;
}[];
const de = (nivel: string) => indice.find((t) => t.nivel === nivel && t.depto === '07')!;

test('AC-F1: hay ficha para cada departamento, sección, segmento y localidad', () => {
	const niveles = ['departamento', 'seccion', 'segmento', 'localidad'];
	const faltan = indice
		.filter((t) => niveles.includes(t.nivel))
		.filter((t) => !existsSync(`build/territorio/${t.nivel}/${t.codigo}.html`))
		.map((t) => `${t.nivel}/${t.codigo}`);
	expect(faltan).toEqual([]);
});

test('AC-F2: ficha de departamento con migas, identidad, ubicación, cifras y enlaces', async ({ page }) => {
	await page.goto('territorio/departamento/07');
	await expect(page.getByRole('navigation', { name: 'Ubicación' })).toContainText('Uruguay');
	await expect(page.getByRole('heading', { level: 1 })).toHaveText('Flores');
	await expect(page.getByText('Código INE 07', { exact: true })).toBeVisible();
	await expect(page.getByRole('img', { name: 'Ubicación de Flores en Uruguay' })).toBeVisible();
	await expect(page.getByText('Personas (2023)').first()).toBeVisible();
	await expect(page.locator('.kpis')).toContainText('26.271');
	// Enlace a un territorio contenido
	const seccion = de('seccion');
	await page.getByRole('tabpanel').getByRole('link', { name: seccion.nombre, exact: true }).click();
	await expect(page.getByRole('heading', { level: 1 })).toHaveText(seccion.nombre);
	// y de vuelta al padre por las migas
	await page.getByRole('navigation', { name: 'Ubicación' }).getByRole('link', { name: 'Flores' }).click();
	await expect(page.getByRole('heading', { level: 1 })).toHaveText('Flores');
});

test('AC-F3: ficha de segmento con sus conteos y los de su sección y departamento', async ({ page }) => {
	const seg = de('segmento');
	await page.goto(`territorio/segmento/${seg.codigo}`);
	await expect(page.getByRole('table', { name: `Población en ${seg.nombre}` })).toContainText('personas');
	const contienen = page.getByRole('region', { name: 'Más datos en los niveles que contienen este territorio' });
	await expect(contienen.getByRole('article')).toHaveCount(2);
	await expect(contienen.getByRole('link', { name: 'Flores' })).toBeVisible();
	await expect(contienen).toContainText('26.271 personas');
	await expect(contienen.getByRole('link', { name: /^Sección / })).toBeVisible();
	// proporción del valor publicado sobre el de los niveles que lo contienen
	await expect(page.getByRole('table', { name: `Población en ${seg.nombre}` })).toContainText('% de Flores');
	await expect(page.getByRole('heading', { name: 'Hechos registrados' })).toBeVisible();
});

test('AC-F4: el departamento explica que la suma de secciones no es su total', async ({ page }) => {
	await page.goto('territorio/departamento/07');
	const nota = page.locator('#poblacion .nota');
	await expect(nota).toContainText('La suma de las 6 secciones');
	await expect(nota).toContainText('no coincide con el total del departamento (26.271)');
	await expect(nota).toContainText('registros administrativos');
});

test('AC-F5: el CSV tiene exactamente los valores que muestra la ficha', async ({ page }) => {
	test.slow(); // con los datos completos compara unas 3500 filas; en Firefox se acerca a los 30 s (#352)
	await page.goto('territorio/departamento/07');
	// todas las secciones de temas: con la vista previa (F2.8a) también trae Trabajo
	// la sección Seguridad muestra un delito a la vez (#441): se compara aparte, con su gráfico
	const filas = page.locator('section.seccion:not(#fuentes):not(#seguridad) tbody tr');
	const mostradas = await filas.evaluateAll((trs) =>
		trs.map((tr) => [...tr.querySelectorAll('td')].slice(0, 3).map((td) => td.textContent!.trim().replace(/\s+/g, ' ')))
	);
	const [descarga] = await Promise.all([
		page.waitForEvent('download'),
		page.getByRole('button', { name: 'Descargar CSV' }).click()
	]);
	const [cabecera, ...todas] = readFileSync((await descarga.path())!, 'utf-8').replace(/^﻿/, '').trim().split('\r\n');
	expect(cabecera).toBe('territorio_id,nivel,codigo,nombre,indicador,periodo,periodo_inicio,periodo_fin,tipo_periodo,valor,unidad,es_estimado,fuente,archivo_origen,sha256,cuadro,es_derivado,es_calculado,metodo,margen_error_95');
	// #222: la educación (MEC) no se muestra en tablas sino por cuadro del anuario: sus filas son las de educacion.json
	const edu = observacionesEducacion('build/datos-web/fichas/departamento/07/educacion.json'); // #354: con sus cuadros
	// F3.9 (#344): los ingresos calculados con microdatos van en tarjetas, no en tablas; su método lleva comas (entre comillas)
	const campos = (l: string) => [...l.matchAll(/("(?:[^"]|"")*"|[^,]*)(?:,|$)/g)].map((m) => m[1]).slice(0, 20);
	const calculadas = todas.filter((l) => campos(l)[17] === 'true');
	const resto = todas.filter((l) => campos(l)[17] !== 'true');
	const csv = resto.filter((l) => !l.split(',')[4].startsWith('edu_') && !l.split(',')[4].startsWith('crim_'));
	const delitos = resto.filter((l) => l.split(',')[4].startsWith('crim_'));
	expect(resto.length - csv.length - delitos.length).toBe(edu);
	// cuadro, es_derivado, es_calculado (false), sin método ni margen
	// #459: el MEC publica los anuarios 2017–2019 en .rar y los demás en .xlsx
	for (const l of resto.filter((x) => x.split(',')[4].startsWith('edu_'))) expect(l).toMatch(/,anio,.*mec_anuario\/(201[789]\.rar|20[2-9]\d\.xlsx),[0-9a-f]{64},II-[\d.]+,(true|false),false,,$/);
	const tarjetas = page.locator('.calculados .tarjeta-cifra');
	// una fila por tarjeta: si un día hay más de un año, el CSV no puede traer valores que la ficha no muestra (AC-F5)
	expect(calculadas).toHaveLength(await tarjetas.count());
	for (const l of calculadas) {
		const c = campos(l);
		expect(c[4], l).toMatch(/_calc$/);
		expect(c[18].length, l).toBeGreaterThan(2); // el método
		expect(Number(c[19]), l).toBeGreaterThan(0); // el margen de error
	}
	expect(csv).toHaveLength(mostradas.length);
	// hasta dos decimales, como `publicado` (la población anual del INE trae más: 25684,8269… → 25.684,83)
	const es = new Intl.NumberFormat('es-UY', { useGrouping: 'always', maximumFractionDigits: 2 });
	// #441: cada valor de un delito está en el gráfico de su delito y su medida (desde 2013; la tasa con un decimal)
	const s = page.locator('#seguridad');
	const etiquetas = new Map<string, string>(); // «delito|medida» → la serie del aria-label ('' sin gráfico: todo en 0)
	if (delitos.length) {
		const selector = s.getByLabel('Delito', { exact: true });
		for (const d of await selector.locator('option').evaluateAll((os) => os.map((o) => (o as HTMLOptionElement).value))) {
			await selector.selectOption(d);
			await expect(s.locator('.resumen')).toHaveAttribute('data-delito', d);
			for (const medida of ['Tasa', 'Cantidad']) {
				const opcion = s.getByText(medida, { exact: true });
				if (await opcion.count()) await opcion.first().click();
				else if (medida === 'Tasa') continue; // sin tasa: solo la cantidad
				const svg = s.locator('figure svg');
				if (medida === 'Tasa' && (await svg.count())) await expect(svg).toHaveAttribute('aria-label', /por 100\.000/);
				if (medida === 'Cantidad' && (await svg.count())) await expect(svg).not.toHaveAttribute('aria-label', /por 100\.000/);
				etiquetas.set(`${d}|${medida}`, (await svg.count()) ? (await svg.getAttribute('aria-label'))!.split('. Total del país:')[0] : '');
			}
		}
	}
	for (const l of delitos) {
		const c = campos(l);
		const tasa = c[4].endsWith('_tasa');
		const etiqueta = etiquetas.get(`${tasa ? c[4].slice(0, -'_tasa'.length) : c[4]}|${tasa ? 'Tasa' : 'Cantidad'}`);
		expect(etiqueta, l).toBeDefined();
		const valor = tasa ? Math.round(Number(c[9]) * 10) / 10 : Number(c[9]);
		if (etiqueta === '') expect(valor, l).toBe(0); // «Ningún caso registrado desde 2013»: sin gráfico
		else expect(etiqueta, l).toContain(`${c[5]}: ${es.format(valor)} ${c[10]}`);
	}
	for (const linea of csv) {
		const c = campos(linea); // la fuente puede llevar comas (entre comillas): «…1996–2023, revisión 2025»
		const fila = mostradas.find(([, valor, periodo]) => valor === `${es.format(Number(c[9]))} ${c[10]}` && periodo === c[5]);
		expect(fila, linea).toBeTruthy();
		expect(c[0]).toBe('INE-2023/departamento/07');
		if (c[8] === 'censo') {
			expect(c.slice(6, 9)).toEqual(['2023-01-01', '2023-01-01', 'censo']); // AC-L27
			expect(c[13]).toMatch(/\.zip$/);
		} else if (c[8] === 'anio') {
			expect(c[13]).toMatch(/\.xlsx$/); // la población anual del INE (#441)
		} else {
			expect(c[8]).toBe('trimestre_movil'); // ECH, solo en la vista previa
			expect(c[13]).toMatch(/\.html$/);
		}
		expect(c[14]).toMatch(/^[0-9a-f]{64}$/);
	}
});

test('AC-F6: cómo citar incluye observatorio, territorio, fecha de consulta e INE', async ({ page }) => {
	await page.goto('territorio/departamento/07');
	const cita = page.locator('blockquote.cita');
	await expect(cita).toContainText('Observatorio Uruguay');
	await expect(cita).toContainText('«Flores»');
	await expect(cita).toContainText('Instituto Nacional de Estadística (INE)');
	await expect(cita).toContainText(/Consultado el \d\d\/\d\d\/\d{4}\./);
	await expect(cita).toContainText('/observatorio/territorio/departamento/07');
});

test('AC-F7: los temas sin datos lo dicen', async ({ page }) => {
	// los temas sin datos salen de los datos del build (con la vista previa, Trabajo sí tiene)
	const conDatos = new Set(
		(JSON.parse(readFileSync('build/datos-web/indicadores.json', 'utf-8')) as { tema: string }[]).map((i) => i.tema)
	);
	// secciones de la ficha y sus temas (src/lib/ficha/logica.ts): sin datos si ninguno de sus temas tiene
	const secciones: Record<string, string[]> = { trabajo: ['Trabajo', 'Ingresos'], educacion: ['Educación'] };
	const sinDatos = Object.entries(secciones).filter(([, ts]) => !ts.some((t) => conDatos.has(t))).map(([id]) => id);
	await page.goto('territorio/departamento/07');
	for (const id of sinDatos) {
		await expect(page.locator(`#${id}`)).toContainText('Todavía no hay fuentes cargadas para este tema');
	}
	// #222: con todas las fuentes activas no queda un tema sin datos: se simula Flores sin educación (ni propia, ni de
	// su país, ni de su región), como un tema que todavía no tiene fuentes. Se navega para que la app pida el JSON.
	await page.route('**/datos-web/fichas/departamento/07.json', async (route) => {
		const r = await route.fetch();
		const f = await r.json();
		await route.fulfill({
			response: r,
			json: {
				...f,
				educacion: false,
				padres: f.padres.map((p: object) => ({ ...p, educacion: false })),
				region: f.region && { ...f.region, temas: f.region.temas.filter((t: string) => t !== 'Educación') }
			}
		});
	});
	await page.goto('fichas');
	await page.getByRole('link', { name: 'Flores', exact: true }).first().click();
	await expect(page).toHaveURL(/territorio\/departamento\/07$/);
	await expect(page.locator('#educacion')).toContainText('Todavía no hay fuentes cargadas para este tema');
});

test('pestañas de "Dentro de": clic y flechas del teclado', async ({ page }) => {
	await page.goto('territorio/departamento/07');
	const pestanas = page.getByRole('tablist', { name: 'Unidades dentro de Flores' }).getByRole('tab');
	await expect(pestanas.first()).toHaveAttribute('aria-selected', 'true');
	// #441: abre en Sección; las seccionales del MI, si las hay, van al final
	await expect(pestanas.first()).toHaveText(/^Sección censal/);
	const seccionales = page.getByRole('tab', { name: /^Seccional policial/ });
	if (await seccionales.count()) await expect(pestanas.last()).toHaveText(/^Seccional policial/);
	await pestanas.first().focus();
	await page.keyboard.press('ArrowRight');
	await expect(pestanas.nth(1)).toHaveAttribute('aria-selected', 'true');
	await expect(pestanas.nth(1)).toBeFocused();
	await expect(page.getByRole('tabpanel')).toContainText('Segmento');
});

test('ficha de localidad lista sus segmentos y el enlace al mapa conserva el territorio', async ({ page }) => {
	const loc = de('localidad');
	await page.goto(`territorio/localidad/${loc.codigo}`);
	await expect(page.getByRole('tab', { name: /Segmento censal/ })).toBeVisible();
	await page.getByRole('link', { name: 'Ver en el mapa' }).first().click();
	await expect(page).toHaveURL(new RegExp(`territorio=localidad%2F${loc.codigo}|territorio=localidad/${loc.codigo}`));
});

test('el límite contestado avisa que no tiene datos propios', async ({ page }) => {
	await page.goto('territorio/area_especial/02-limite-contestado');
	await expect(page.getByText('Este polígono no tiene datos propios')).toBeVisible();
});

for (const nivel of ['segmento', 'localidad', 'seccion']) {
	test(`accesibilidad de la ficha de ${nivel} (axe)`, async ({ page }) => {
		await page.goto(`territorio/${nivel}/${de(nivel).codigo}`);
		const { violations } = await new AxeBuilder({ page }).analyze();
		const graves = violations.filter((v) => v.impact === 'serious' || v.impact === 'critical');
		expect(graves.map((v) => `${v.id}: ${v.nodes.length} nodos`)).toEqual([]);
	});
}

test('AC-L17 y AC-L28: el país y los municipios de Montevideo tienen ficha', async ({ page }) => {
	const deptos = indice.filter((t) => t.nivel === 'departamento').length;
	await page.goto('fichas');
	await page.getByRole('link', { name: 'Uruguay', exact: true }).last().click();
	await expect(page).toHaveURL(/territorio\/pais\/UY$/);
	await expect(page.getByRole('heading', { level: 1 })).toHaveText('Uruguay');
	await expect(page.getByText('País', { exact: true })).toBeVisible();
	await expect(page.getByRole('tab', { name: `Departamento (${deptos})` })).toBeVisible();

	await page.goto('territorio/departamento/07');
	await expect(page.getByText('Pertenece al país:')).toContainText('Uruguay');

	const mun = indice.filter((t) => t.nivel === 'municipio_mvd');
	expect(mun.map((t) => t.codigo).sort()).toEqual(['A', 'B', 'C', 'CH', 'D', 'E', 'F', 'G']);
	await page.goto('territorio/municipio_mvd/CH');
	await expect(page.getByRole('heading', { level: 1 })).toHaveText('Municipio CH');
	await expect(page.getByRole('navigation', { name: 'Ubicación' })).toContainText('Montevideo');
	const ccz = indice.filter((t) => t.nivel === 'ccz_mvd' && t.nombre.endsWith('(Municipio CH)'));
	await expect(page.getByRole('tab', { name: `CCZ (Montevideo) (${ccz.length})` })).toBeVisible();
	expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);

	await page.goto(`territorio/ccz_mvd/${ccz[0].codigo}`);
	await expect(page.getByText('Pertenece al municipio:')).toContainText('Municipio CH');
});

test('AC-C32: sin valores del Censo en los niveles que la contienen, la ficha no muestra una tarjeta vacía', async ({ page }) => {
	// una región solo está dentro de Uruguay, que no trae valores del Censo: ni la sección ni su enlace
	await page.goto('territorio/region/interior');
	await expect(page.locator('#poblacion')).toBeVisible();
	await expect(page.locator('#contienen')).toHaveCount(0);
	await expect(page.getByRole('navigation', { name: 'Secciones de la ficha' })).not.toContainText('Niveles que lo contienen');
	// y donde la sección está, ninguna tarjeta queda sin valores
	await page.goto(`territorio/segmento/${de('segmento').codigo}`);
	const tarjetas = page.locator('#contienen article');
	await expect(tarjetas.first()).toBeVisible();
	await expect(tarjetas.filter({ hasNot: page.locator('dd') })).toHaveCount(0);
});

test('AC-V24: si un tema no se publica al nivel de la ficha, enlaza al nivel que lo contiene y lo publica', async ({ page }) => {
	// Las secciones de la ficha y sus temas (SECCIONES_FICHA en src/lib/ficha/logica.ts).
	const SECCIONES_FICHA = [
		{ id: 'poblacion', temas: ['Población'] },
		{ id: 'vivienda', temas: ['Vivienda', 'Hogares'] },
		{ id: 'trabajo', temas: ['Trabajo', 'Ingresos'] },
		{ id: 'educacion', temas: ['Educación'] }
	];
	// Un segmento de San José (con datos completos su departamento tiene la ECH); si no está, uno de Flores.
	const seg = indice.find((t) => t.nivel === 'segmento' && t.depto === '16') ?? de('segmento');
	const f = JSON.parse(readFileSync(`build/datos-web/fichas/segmento/${seg.codigo}.json`, 'utf-8')) as {
		padres: { nivel: string; nombre: string; valores: Record<string, unknown>; educacion?: boolean }[];
		indicadores: Record<string, { tema: string }>;
		observaciones: { indicador: string }[];
	};
	await page.goto(`territorio/segmento/${seg.codigo}`);
	let enPadre = 0;
	for (const s of SECCIONES_FICHA) {
		const temas = s.temas;
		const propios = f.observaciones.some((o) => temas.includes(f.indicadores[o.indicador]?.tema));
		if (propios) continue;
		// #227: los valores de educación del padre van aparte; el padre lo avisa con `educacion`
		const padre = [...f.padres].reverse().find(
			(p) => (temas.includes('Educación') && p.educacion) || Object.keys(p.valores).some((k) => temas.includes(f.indicadores[k]?.tema))
		);
		const seccion = page.locator(`section#${s.id}`);
		if (padre) {
			if (s.id !== 'educacion') enPadre++;
			// la educación lo dice así (AC-E28)
			await expect(seccion).toContainText(s.id === 'educacion' ? 'Educación: datos por departamento' : `se publica por ${padre.nivel}`);
			await expect(seccion.getByRole('link', { name: `ver ${padre.nombre}` })).toHaveAttribute('href', new RegExp(`/territorio/${padre.nivel}/\\w+#${s.id}$`));
			await expect(seccion).not.toContainText('Todavía no hay fuentes cargadas');
		} else {
			await expect(seccion).toContainText('Todavía no hay fuentes cargadas para este tema.');
		}
	}
	// Con datos completos la ECH (Trabajo) está por departamento y no por segmento: tiene que aparecer el enlace.
	const hayEch = Object.values(f.indicadores).some((i) => i.tema === 'Trabajo');
	expect(enPadre > 0).toBe(hayEch);
	if (hayEch && seg.depto === '16') {
		// el caso del hallazgo V-19, literal
		await expect(page.locator('section#trabajo')).toContainText('Trabajo: se publica por departamento');
		await expect(page.locator('section#trabajo').getByRole('link', { name: 'ver San José' })).toBeVisible();
	}
});

test('AC-V22: información, advertencia y error tienen estilos distintos y se usan según el tipo de mensaje', async ({ page }) => {
	await page.goto('territorio/departamento/07');
	// explicaciones y «todavía no hay…»: información (azul), no advertencia
	await expect(page.locator('#poblacion .nota')).toHaveClass(/\binfo\b/);
	await expect(page.locator('section .aviso')).toHaveCount(0);
	const fondo = (sel: string) => page.locator(sel).first().evaluate((el) => getComputedStyle(el).backgroundColor);
	const info = await fondo('#poblacion .nota');
	// «se publica por…» de un tema que no está al nivel de la ficha: información (#222: Flores ya tiene todos sus temas)
	await page.goto(`territorio/segmento/${de('segmento').codigo}`);
	await expect(page.locator('#educacion .vacio')).toHaveClass(/\binfo\b/);
	// algo que no existe: error (rojo)
	await page.goto('./?indicador=pob_total&nivel=departamento&periodo=2023&territorio=departamento/99');
	const error = page.getByRole('complementary', { name: 'Territorio seleccionado' }).getByRole('alert');
	await expect(error).toBeVisible(); // también en celular (la hoja se abre con el error)
	await expect(error).toContainText('No encontramos ese territorio.');
	await expect(error).toHaveClass(/\berror\b/);
	const rojo = await error.evaluate((el) => getComputedStyle(el).backgroundColor);
	// la advertencia (naranja) sigue existiendo para lo que se puede malinterpretar
	const naranja = await page.evaluate(() => {
		const p = document.createElement('p');
		p.className = 'aviso';
		document.body.append(p);
		const c = getComputedStyle(p).backgroundColor;
		p.remove();
		return c;
	});
	expect(new Set([info, rojo, naranja]).size).toBe(3);
	// y se puede cerrar
	await error.getByRole('button', { name: 'Cerrar' }).click();
	await expect(error).toHaveCount(0);
	await expect(page).not.toHaveURL(/territorio=/);
});

test('AC-V26: las fichas de segmento, sección y localidad muestran la unidad de cerca entre sus vecinos', async ({ page }, info) => {
	test.skip(!['escritorio', 'movil'].includes(info.project.name), 'el mapa de cerca necesita WebGL (Chromium)');
	type L = { loaded(): boolean; areTilesLoaded(): boolean; queryRenderedFeatures(o: { layers: string[] }): { properties: { id: string } }[] };
	// además del urbano, el segmento de caja más grande (rural): no puede quedar en blanco por el zoom mínimo del PMTiles
	const area = (t: { bbox: number[] }) => (t.bbox[2] - t.bbox[0]) * (t.bbox[3] - t.bbox[1]);
	const rural = (indice as unknown as { nivel: string; codigo: string; nombre: string; depto: string; bbox: number[] }[])
		.filter((t) => t.nivel === 'segmento')
		.sort((a, b) => area(b) - area(a))[0];
	const casos = [
		de('segmento'),
		rural,
		de('seccion'),
		indice.find((t) => t.nivel === 'localidad' && existsSync(`build/territorio/localidad/${t.codigo}.html`))!
	].filter(Boolean);
	for (const t of casos) {
		await page.goto(`territorio/${t.nivel}/${t.codigo}`);
		const cerca = page.getByRole('img', { name: `${t.nombre} y sus vecinos, de cerca` });
		await cerca.scrollIntoViewIfNeeded();
		await expect(cerca).toBeVisible();
		await page.waitForFunction(() => {
			const m = (window as unknown as { __localizador?: L }).__localizador;
			return !!m && m.loaded() && m.areTilesLoaded();
		}, undefined, { timeout: 20_000 });
		const { propio, vecinos } = await page.evaluate((id) => {
			const m = (window as unknown as { __localizador: L & { getLayer(id: string): unknown } }).__localizador;
			// un segmento rural grande se marca con el rectángulo que ocupa (cerca-caja); los demás, con su polígono
			const marca = m.getLayer('cerca-caja')
				? m.queryRenderedFeatures({ layers: ['cerca-caja'] }).length
				: m.queryRenderedFeatures({ layers: ['cerca-seleccion'] }).filter((f) => f.properties.id === id).length;
			return {
				propio: marca,
				vecinos: new Set(m.queryRenderedFeatures({ layers: ['cerca-vecinos'] }).map((f) => f.properties.id)).size
			};
		}, `INE-2023/${t.nivel}/${t.codigo}`);
		expect(propio, t.nivel).toBeGreaterThan(0);
		// con vecinos alrededor (para una localidad, las secciones que la rodean)
		expect(vecinos, t.nivel).toBeGreaterThan(1);
	}
	// los departamentos no lo llevan
	await page.goto('territorio/departamento/07');
	await expect(page.getByRole('img', { name: /de cerca/ })).toHaveCount(0);
});

test('AC-V27: cada KPI dice de dónde sale y la ficha de departamento trae la densidad, marcada como calculada', async ({ page }) => {
	const f = JSON.parse(readFileSync('build/datos-web/fichas/departamento/07.json', 'utf-8')) as {
		area_km2: number;
		observaciones: { indicador: string; periodo: string; valor: number }[];
	};
	const personas = f.observaciones.find((o) => o.indicador === 'pob_total' && o.periodo === '2023')!.valor;
	const esperado = new Intl.NumberFormat('es-UY', { minimumFractionDigits: 1, maximumFractionDigits: 1, useGrouping: 'always' }).format(personas / f.area_km2);
	await page.goto('territorio/departamento/07');
	const kpi = page.locator('.kpis div').filter({ hasText: 'Densidad' });
	await expect(kpi.locator('dt')).toContainText('calculada');
	await expect(kpi.locator('dd')).toContainText(`${esperado} pers./km²`);
	const notas = page.locator('.notas-kpi');
	await expect(notas).toContainText('Personas y viviendas: INE · Unidades geoestadísticas Censo 2023');
	await expect(notas).toContainText('Superficie y localidades: a partir de la geometría del INE');
	await expect(notas).toContainText('Densidad: calculada por el observatorio');
	// no es una observación: no está en la tabla de indicadores (el CSV sale de las observaciones)
	expect(await page.locator('section.seccion tbody').allTextContents()).not.toContainEqual(expect.stringContaining('Densidad'));
	// solo en los departamentos
	await page.goto(`territorio/segmento/${de('segmento').codigo}`);
	await expect(page.locator('.kpis')).not.toContainText('Densidad');
	await expect(page.locator('.notas-kpi')).toContainText('Superficie');
});

test('AC-I23 y AC-I22: la ficha de región explica qué es; sin ingresos publicados, no hay enlace a una ficha vacía', async ({ page }) => {
	await page.goto('territorio/region/interior-5000');
	const desc = page.locator('.descripcion-region');
	await expect(desc).toContainText('Las localidades de 5.000 o más habitantes de todos los departamentos salvo Montevideo.');
	await expect(desc.getByRole('link', { name: 'Uruguay' })).toHaveAttribute('href', /territorio\/pais\/UY$/);
	await expect(desc.getByRole('link', { name: 'Montevideo' })).toHaveAttribute('href', /territorio\/departamento\/01$/);
	await expect(page.locator('.ubicacion')).toHaveCount(0);
	expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
	// AC-I22: Flores enlaza al Interior solo si el Interior tiene ingresos en estos datos (con el fixture, no)
	const flores = JSON.parse(readFileSync('build/datos-web/fichas/departamento/07.json', 'utf-8'));
	await page.goto('territorio/departamento/07');
	await expect(page.locator('.en-region')).toHaveCount(flores.region?.temas.includes('Ingresos') ? 1 : 0);
});

test('AC-I22: con ingresos en el Interior, un departamento que no es Montevideo enlaza a la región', async ({ page }) => {
	// Simula la fuente activa: la ficha de Flores llega con la región y el tema Ingresos. Se navega desde la ficha
	// del Interior para que la app pida el JSON (la carga directa viene prerenderizada).
	await page.route('**/datos-web/fichas/departamento/07.json', async (route) => {
		const r = await route.fetch();
		const f = await r.json();
		await route.fulfill({ response: r, json: { ...f, region: { ...f.region, temas: ['Ingresos'] } } });
	});
	await page.goto('territorio/region/interior');
	await page.getByRole('tab', { name: /^Departamento/ }).click();
	await page.getByRole('link', { name: 'Flores', exact: true }).first().click();
	await expect(page).toHaveURL(/territorio\/departamento\/07$/);
	const aviso = page.locator('#trabajo .en-region');
	await expect(aviso).toHaveText('Ingresos: se publican para el Interior del país → ver Interior del país');
	await expect(aviso.getByRole('link')).toHaveAttribute('href', /territorio\/region\/interior#trabajo$/);
	await expect(page.locator('#trabajo')).not.toContainText('Todavía no hay fuentes cargadas');
});

test('AC-I21 y AC-I24: la serie de ingresos con su variante, base de precios, frecuencia y notas', async ({ page }) => {
	// La ficha del Interior con los ingresos reales de 2024–2026 (la fuente está «en preparación» y no llega a la
	// app): se intercepta el JSON y se navega desde el país para que la app lo pida.
	const conIngresos = JSON.parse(readFileSync('e2e/fixtures/ficha-region-interior-ingresos.json', 'utf-8'));
	await page.route('**/datos-web/fichas/region/interior.json', (route) => route.fulfill({ json: conIngresos }));
	// #222: la educación del país (11 MB) se carga al pasar por su sección y corre el enlace: no es de este test
	await page.route('**/datos-web/fichas/pais/UY/educacion.json', (route) => route.abort());
	await page.goto('territorio/pais/UY');
	await page.getByRole('tab', { name: /^Región/ }).click();
	await page.getByRole('link', { name: 'Interior del país', exact: true }).first().click();
	await expect(page).toHaveURL(/territorio\/region\/interior$/);

	const ingresos = page.locator('#trabajo .ingresos');
	// por defecto, la variante titular del INE: hogares, sin aguinaldo ni valor locativo, precios corrientes, trimestres
	await expect(ingresos.getByRole('radio', { name: 'De los hogares' })).toBeChecked();
	await expect(ingresos.getByRole('checkbox', { name: 'Aguinaldo' })).not.toBeChecked();
	await expect(ingresos.locator('.nombre-serie')).toHaveText(
		'Ingreso medio de los hogares (sin aguinaldo, sin valor locativo, a precios corrientes)'
	);
	await expect(ingresos.locator('.ultimo')).toContainText('jul–set 2026');
	await expect(ingresos.locator('.ultimo')).toContainText('83.651');
	// AC-I24: base de precios y período, fuente, revisión y YDA
	const notas = ingresos.locator('.notas-ingresos');
	await expect(notas).toContainText('pesos corrientes por mes · jul–set 2026');
	await expect(notas).toContainText('Fuente: INE, Encuesta Continua de Hogares');
	await expect(notas).toContainText('sujetas a revisión');
	await expect(notas).toContainText('ingreso disponible ajustado (YDA)');

	// per cápita, con aguinaldo: otra serie
	await ingresos.getByRole('radio', { name: 'Per cápita' }).check();
	await ingresos.getByRole('checkbox', { name: 'Aguinaldo' }).check();
	await expect(ingresos.locator('.nombre-serie')).toContainText('per cápita de los hogares (con aguinaldo, sin valor locativo');
	await expect(ingresos.locator('.ultimo')).toContainText('30.889'); // ECHING13, Interior, jul–set 2026 (sin aguinaldo: 28.878)
	// a precios de enero de 2005: aguinaldo y valor locativo quedan fijos (el INE publica solo esa variante)
	await ingresos.getByRole('radio', { name: 'De enero de 2005' }).check();
	await expect(ingresos.getByRole('checkbox', { name: 'Aguinaldo' })).toBeDisabled();
	// lo que se ve coincide con la serie: sin aguinaldo ni valor locativo
	await expect(ingresos.getByRole('checkbox', { name: 'Aguinaldo' })).not.toBeChecked();
	await expect(ingresos.getByRole('checkbox', { name: 'Valor locativo' })).not.toBeChecked();
	await expect(ingresos.locator('.nombre-serie')).toContainText('(sin aguinaldo, sin valor locativo, a precios de enero de 2005)');
	await expect(notas).toContainText('pesos de enero de 2005 por mes');
	// al volver a precios corrientes vuelve la preferencia (con aguinaldo)
	await ingresos.getByRole('radio', { name: 'Corrientes' }).check();
	await expect(ingresos.getByRole('checkbox', { name: 'Aguinaldo' })).toBeChecked();
	// totales anuales
	await ingresos.getByRole('radio', { name: 'Totales anuales' }).check();
	await expect(ingresos.locator('.ultimo')).toContainText('2025');
	await expect(notas).toContainText('promedio de sus cuatro trimestres');
	expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
});

// F4.7b1 (#210): la educación de una ficha de departamento, una fila por cuadro con el detalle plegado. La fuente del
// MEC está «en preparación» y no llega a la app: se suman a la ficha de Flores dos cuadros reales de 2023–2024.
const EDUCACION = JSON.parse(readFileSync('e2e/fixtures/ficha-educacion-flores.json', 'utf-8'));

/**
 * #227: como la escribe el pipeline: la ficha avisa que tiene educación (`educacion: true`) y trae sus capturas y
 * fuentes (la cita, AC-F6); las observaciones e indicadores llegan aparte, en `educacion.json`.
 */
async function conEducacion(
	page: import('@playwright/test').Page,
	ficha: string,
	parte: { capturas: object; fuentes: object }
) {
	await page.route(`**/datos-web/fichas/${ficha}.json`, async (route) => {
		const r = await route.fetch();
		const f = await r.json();
		await route.fulfill({
			response: r,
			json: { ...f, educacion: true, capturas: { ...f.capturas, ...parte.capturas }, fuentes: { ...f.fuentes, ...parte.fuentes } }
		});
	});
	await page.route(`**/datos-web/fichas/${ficha}/educacion.json`, (route) => route.fulfill({ json: parte }));
}

/**
 * Se navega desde /fichas para que la app pida el JSON (la carga directa viene prerenderizada). No desde la ficha del
 * país: con la vista previa, al bajar hasta «Flores» se pasa por su educación, que se carga y corre el enlace (#227).
 */
async function irAFlores(page: import('@playwright/test').Page) {
	await page.goto('fichas');
	await page.getByRole('link', { name: 'Flores', exact: true }).first().click();
	await expect(page).toHaveURL(/territorio\/departamento\/07$/);
}

async function floresConEducacion(page: import('@playwright/test').Page) {
	await conEducacion(page, 'departamento/07', EDUCACION);
	await irAFlores(page);
	// #227: la educación se pide cuando la sección se acerca a la pantalla
	await page.locator('#educacion').scrollIntoViewIfNeeded();
}

test('AC-E27 y AC-E29: la sección «Educación» de un departamento, por nivel y cuadro, con fuente y notas', async ({ page, browserName }) => {
	// #384 (mantenedor): con los datos completos, en WebKit axe sobre la sección pasa los 30 s (en Chromium tarda ~3 s);
	// no es una aserción que falla. Triple de tiempo solo en WebKit.
	test.slow(browserName === 'webkit', 'WebKit tarda más de 30 s en axe con los datos completos (#384)');
	await floresConEducacion(page);
	const s = page.locator('#educacion');
	// M14.4a (#371, AC-V54): «Nivel» (en el orden del anuario) y «Cuadro» (por grupo, con el título corto)
	const nivel = s.getByLabel('Nivel', { exact: true });
	const cuadro = s.getByLabel('Cuadro', { exact: true });
	await expect(nivel.locator('option')).toHaveText(['Primaria', 'Media básica']);
	await expect(cuadro.locator('optgroup')).toHaveAttribute('label', 'Estudiantes');
	await expect(cuadro.locator('option')).toHaveText(['Matrícula en primaria común', 'Promoción en primaria pública, urbana y rural']);
	// el total publicado del último año, con unidad y año (AC-E29), en la línea de resumen (D-M14.2)
	const r = s.locator('.resumen');
	await expect(r.locator('.titulo')).toHaveText('Matrícula en primaria común · 2024');
	await expect(r.locator('.cifra')).toHaveText('2.112');
	await expect(r.locator('.valor')).toContainText('estudiantes');
	await expect(r.locator('.cambio')).toHaveText(/^(▲|▼)? ?\d[\d.,]* (más|menos) que en 2023$|^sin cambios desde 2023$/);
	await expect(s.locator('.pie-educacion')).toContainText('Fuente de esta sección: MEC, Anuario Estadístico de Educación');
	await expect(s.getByRole('link', { name: /Catálogo de educación/ })).toHaveAttribute('href', /\/educacion$/);
	await expect(s.getByText(/^Fuente: MEC/)).toHaveCount(0);
	// el detalle (aperturas, notas y la serie como tabla) está plegado (AC-V60)
	const boton = s.getByRole('button', { name: 'Detalle del cuadro II-2.2.1' });
	await expect(boton).toHaveAttribute('aria-expanded', 'false');
	await expect(s.locator('.detalle .nota')).toBeHidden();
	await boton.click();
	await expect(boton).toHaveAttribute('aria-expanded', 'true');
	await expect(s.locator('.detalle .nota')).toContainText('Pública no incluye JI');
	await expect(s.locator('.detalle tbody tr').filter({ hasText: '% en privada' })).toContainText('calculado');
	await expect(s.locator('.detalle .titulo-mec')).toContainText('(cuadro II-2.2.1)');
	// AC-V60: la serie del gráfico como tabla, con sus cinco años
	await expect(s.locator('.serie-tabla tbody tr')).toHaveCount(5);
	// en rendimiento, el resumen es la tasa de promoción calculada por el observatorio
	await cuadro.selectOption('II-2.2.13');
	await expect(r.locator('.valor')).toContainText('99,78');
	await expect(r.locator('.calculado')).toHaveText('calculado');
	await expect(s.getByRole('button', { name: 'Detalle del cuadro II-2.2.13' })).toHaveAttribute('aria-expanded', 'false');
	await expect(s).not.toContainText('Todavía no hay fuentes cargadas');
	// axe, salvo en Firefox: ahí la página con la ficha inyectada por `route` se cae a veces dentro de axe («Page crashed»),
	// también sin dibujar esta sección (probado en local, ver el PR #215). Chromium y WebKit sí lo corren.
	if (browserName !== 'firefox') expect((await new AxeBuilder({ page }).include('#educacion').analyze()).violations).toEqual([]);
});

test('AC-E28: una sección dentro de un departamento con educación dice «Educación: datos por departamento»', async ({ page }) => {
	// La sección llega con su departamento (padre) con un valor de educación, como cuando la fuente esté activa.
	// #227: los valores de educación del departamento van aparte; el padre avisa que los tiene (`educacion: true`)
	await page.route('**/datos-web/fichas/seccion/*.json', async (route) => {
		const r = await route.fetch();
		const f = await r.json();
		const padres = f.padres.map((p: { nivel: string }) => (p.nivel === 'departamento' ? { ...p, educacion: true } : p));
		await route.fulfill({ response: r, json: { ...f, padres } });
	});
	await page.goto('territorio/departamento/07');
	await page.getByRole('tab', { name: /^Sección/ }).click();
	await page.locator('#dentro').getByRole('link').first().click();
	await expect(page).toHaveURL(/territorio\/seccion\//);
	const aviso = page.locator('#educacion .en-padre');
	await expect(aviso).toHaveText('Educación: datos por departamento → ver Flores');
	await expect(aviso.getByRole('link')).toHaveAttribute('href', /territorio\/departamento\/07#educacion$/);
});

test('AC-E27, AC-E30 y AC-V59: el gráfico del cuadro con su serie 2020–2024; si cambia de concepto, dos tramos sin unir y la nota', async ({ page }) => {
	await floresConEducacion(page);
	const s = page.locator('#educacion');
	const grafico = s.locator('figure.grafico');
	// matrícula de primaria: una sola línea con los cinco años, sin abrir nada (M14.4a, AC-V56)
	await expect(grafico.locator('polyline')).toHaveCount(1);
	await expect(grafico.locator('circle')).toHaveCount(5);
	await expect(grafico.locator('svg')).toHaveAttribute('aria-label', /^Evolución: 2020: 2\.145 estudiantes;.*2024: 2\.112 estudiantes$/);
	// AC-V20: al menos 4 años en el eje x, del primero al último, y el valor escrito en el primer y el último punto
	const anios = await grafico.locator('text.eje').allTextContents();
	expect(anios.filter((t) => /^\d{4}$/.test(t)).length).toBeGreaterThanOrEqual(4);
	expect(anios).toEqual(expect.arrayContaining(['2020', '2024']));
	await expect(grafico.locator('text.valor')).toHaveText(['2.145', '2.112']);
	// AC-V60: las aperturas en tabla con los dos últimos años
	await s.getByRole('button', { name: 'Detalle del cuadro II-2.2.1' }).click();
	await expect(s.locator('.detalle thead th').first()).toHaveText('Apertura');
	await expect(s.locator('.detalle table').first().locator('thead th')).toHaveText(['Apertura', '2023', '2024']);
	// establecimientos de media básica: hasta 2022 sin privados, desde 2023 con privados (AC-E13): dos tramos y la nota
	await s.getByLabel('Nivel', { exact: true }).selectOption('Media básica');
	// AC-V55: el primer cuadro del nivel, anunciado en la región viva de la página
	await expect(s.getByLabel('Cuadro', { exact: true }).locator('option:checked')).toHaveText('Liceos y escuelas de media básica');
	await expect(page.getByRole('status').filter({ hasText: 'Cuadro: Liceos y escuelas de media básica' })).toHaveCount(1);
	await expect(s.getByRole('button', { name: 'Detalle del cuadro II-3.1.1' })).toHaveAttribute('aria-expanded', 'false');
	await expect(grafico.locator('polyline')).toHaveCount(2);
	await expect(grafico.locator('polyline.otro')).toHaveCount(1);
	await expect(grafico.locator('svg')).toHaveAttribute('aria-label', /serie cortada/);
	await expect(grafico.locator('figcaption')).toContainText('Serie cortada: hasta 2022 el total no incluye privados; desde 2023 sí');
	// AC-V49: ninguna mini serie, y ningún gráfico de la sección más angosto que 280 px
	await expect(s.locator('.mini-serie')).toHaveCount(0);
	for (const svg of await s.locator('svg').all()) expect((await svg.boundingBox())!.width).toBeGreaterThanOrEqual(280);
});

test('AC-E27 (país) y AC-V66 (#374): la serie de matrícula 2002–2024 es la primera entrada del gráfico, con el total del sistema, y los cuadros B y C van por nivel', async ({ page }) => {
	// La ficha del país con tres series nacionales y un cuadro de tipo B (II-3.2.1), reales, de la vista previa.
	const E = JSON.parse(readFileSync('e2e/fixtures/ficha-educacion-pais.json', 'utf-8'));
	await conEducacion(page, 'pais/UY', E);
	// se navega desde /fichas para que la app pida el JSON: la carga directa viene prerenderizada, y otras fichas (el
	// Interior, un departamento con la ECH) ya piden la del país al cargar y la guardan en la caché
	await page.goto('fichas');
	await page.getByRole('link', { name: 'Uruguay', exact: true }).last().click();
	await expect(page).toHaveURL(/territorio\/pais\/UY$/);
	const s = page.locator('#educacion');
	await s.scrollIntoViewIfNeeded(); // #227: la educación se pide al ver la sección
	// M14.4d (#374, AC-V66): «Sistema educativo» → «Matrícula» es la primera entrada del mismo gráfico; no hay otro
	const nivel = s.getByLabel('Nivel', { exact: true });
	const cuadro = s.getByLabel('Cuadro', { exact: true });
	await expect(nivel.locator('option').first()).toHaveText('Sistema educativo');
	await expect(nivel.locator('option:checked')).toHaveText('Sistema educativo');
	// una entrada por nivel de la hoja (respuesta del mantenedor en #374): el fixture trae el total, primaria y terciaria
	await expect(cuadro.locator('option')).toHaveText(['Matrícula', 'Matrícula en primaria', 'Matrícula en terciaria']);
	await expect(s.locator('figure.grafico')).toHaveCount(1);
	await expect(s.locator('.resumen .titulo')).toHaveText('Matrícula · 2024');
	// la serie 2002–2024 del total del sistema, en el gráfico y en su tabla (AC-V60)
	await expect(s.locator('figure.grafico svg[role="img"]')).toHaveAttribute('aria-label', /^Evolución: 2002: .*2024: 1\.042\.564 estudiantes$/);
	// el detalle se nombra por la hoja, nunca por el código interno
	await s.getByRole('button', { name: 'Detalle de la hoja «Matrícula del sistema»' }).click();
	await expect(s.getByText(/matricula/)).toHaveCount(0);
	await expect(s.locator('table.serie-tabla tbody tr')).toHaveCount(23);
	await expect(s.locator('table.serie-tabla tbody tr').first().locator('th')).toHaveText('2002');
	// #395: el valor y la unidad, separados por un espacio (como en el detalle)
	await expect(s.locator('table.serie-tabla tbody tr').first().locator('td')).toHaveText('942.084 estudiantes');
	await expect(s.locator('table.serie-tabla caption')).toHaveText('Serie del gráfico: Total del sistema');
	// las otras series en el detalle, el total del sistema primero en el gráfico y después los niveles (ordenSerieEducacion)
	// #394: CENFORES cuelga de terciaria (formación en educación pública), no del total del sistema
	await expect(s.locator('#detalle-matricula table').first().locator('tbody th')).toHaveText(['Total Educación Primaria', 'Total Educación Terciaria']);
	// las marcas del eje (millones) entran enteras: ninguna empieza antes del borde del gráfico
	const izq = await s.locator('figure.grafico svg[role="img"] text.eje').evaluateAll((ts) => Math.min(...ts.map((t) => (t as SVGTextElement).getBBox().x)));
	expect(izq).toBeGreaterThanOrEqual(0);
	await expect(s.locator('.pie-educacion')).toContainText('hoja «Matrícula del sistema» y cuadro');
	// la primaria, con su serie 2002–2024 en el mismo gráfico, y en la URL (#373)
	await cuadro.selectOption('Matrícula en primaria');
	await expect(s.locator('.resumen .titulo')).toHaveText('Matrícula en primaria · 2024');
	await expect(s.locator('figure.grafico svg[role="img"]')).toHaveAttribute('aria-label', /^Evolución: 2002: /);
	await expect(page).toHaveURL(/#educacion\?cuadro=matricula-primaria$/);
	// #394 (AC-V66): terciaria lista en su detalle lo que abre, con la jerarquía de la hoja
	await cuadro.selectOption('Matrícula en terciaria');
	await expect(s.locator('.resumen .titulo')).toHaveText('Matrícula en terciaria · 2024');
	await s.getByRole('button', { name: 'Detalle de la hoja «Matrícula del sistema»' }).click();
	await expect(s.locator('#detalle-matricula-terciaria table').first().locator('tbody th')).toHaveText(['Formación en Educación · Publica · CENFORES - INAU']);
	// el cuadro de tipo B (media básica, estudiantes), bajo su nivel educativo (M14.4a: en los selects)
	await nivel.selectOption('Media básica');
	await expect(cuadro.locator('option:checked')).toHaveAttribute('value', 'II-3.2.1');
});

test('AC-E32: el catálogo de educación lista cada cuadro con código, título, tipo, años y dónde se ve', async ({ page }) => {
	const catalogo = JSON.parse(readFileSync('build/datos-web/educacion_catalogo.json', 'utf-8')) as {
		cuadro: string;
		tipo: string;
		departamental: boolean;
		mapa: string | null;
	}[];
	await page.goto('educacion');
	await expect(page.getByRole('heading', { level: 1 })).toHaveText('Catálogo de educación');
	if (!catalogo.length) {
		// sin la fuente del MEC activa (CI del fixture, sitio publicado hasta #222)
		await expect(page.getByText('Todavía no hay cuadros de educación publicados en el sitio.')).toBeVisible();
		return;
	}
	const filas = page.locator('tbody tr');
	await expect(filas).toHaveCount(catalogo.length);
	// a propósito: uno por departamento, uno nacional y uno con tasa en el mapa (revisión de #234)
	const elegidos = [
		catalogo.find((c) => c.departamental),
		catalogo.find((c) => !c.departamental),
		catalogo.find((c) => c.mapa)
	].filter((c) => c !== undefined);
	for (const c of elegidos) {
		const fila = filas.filter({ has: page.getByRole('cell', { name: c.cuadro, exact: true }) });
		await expect(fila).toHaveCount(1);
		await expect(fila.getByRole('link', { name: `Ficha del país (${c.cuadro})` })).toBeVisible();
		await expect(fila.getByRole('link', { name: `Fichas de departamento (${c.cuadro})` })).toHaveCount(c.departamental ? 1 : 0);
		await expect(fila.getByRole('link', { name: `Mapa (${c.cuadro})` })).toHaveCount(c.mapa ? 1 : 0);
		if (c.mapa) await expect(fila.getByRole('link', { name: `Mapa (${c.cuadro})` })).toHaveAttribute('href', new RegExp(`indicador=${c.mapa}$`));
	}
	await expect(page.getByRole('cell', { name: /^[ABC]?$/ })).toHaveCount(0); // ninguna celda vacía (tipo null, #234)
	expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
});

test('#227: la educación llega aparte: «Cargando…», y si falla lo dice sin romper la página y se puede reintentar', async ({ page }) => {
	let falla = true;
	await page.route('**/datos-web/fichas/departamento/07.json', async (route) => {
		const r = await route.fetch();
		const f = await r.json();
		await route.fulfill({ response: r, json: { ...f, educacion: true, fuentes: { ...f.fuentes, ...EDUCACION.fuentes } } });
	});
	let liberar = () => {};
	const espera = new Promise<void>((ok) => (liberar = ok));
	await page.route('**/datos-web/fichas/departamento/07/educacion.json', async (route) => {
		await espera;
		if (falla) await route.abort();
		else await route.fulfill({ json: EDUCACION });
	});
	await irAFlores(page);
	const s = page.locator('#educacion');
	await s.scrollIntoViewIfNeeded();
	await expect(s.getByRole('status')).toHaveText('Cargando…');
	liberar();
	await expect(s.getByRole('alert')).toContainText('No se pudo cargar la educación de esta ficha.');
	await expect(page.getByRole('heading', { level: 1 })).toHaveText('Flores'); // el resto de la ficha sigue
	falla = false;
	await s.getByRole('button', { name: 'Reintentar' }).click();
	await expect(s.getByLabel('Nivel', { exact: true })).toHaveValue('Primaria'); // M14.4a: la sección, con sus selects
	await expect(s.getByRole('alert')).toHaveCount(0);
});

test('#227 y AC-F5: el CSV de la ficha trae la educación aunque la sección no se haya visto', async ({ page }) => {
	await conEducacion(page, 'departamento/07', EDUCACION);
	await irAFlores(page); // sin bajar a la sección
	await expect(page.locator('#educacion').getByLabel('Nivel', { exact: true })).toHaveCount(0);
	const [descarga] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Descargar CSV' }).click()]);
	const filas = readFileSync((await descarga.path())!, 'utf-8').trim().split('\r\n').slice(1);
	const edu = filas.filter((l) => l.split(',')[4].startsWith('edu_'));
	expect(edu).toHaveLength(EDUCACION.observaciones.length);
});

test('#227: la página prerenderizada de una ficha no incrusta la educación', async ({ request }) => {
	for (const ruta of ['territorio/departamento/07', 'territorio/pais/UY']) {
		const html = (await (await request.get(ruta)).text());
		expect(html, ruta).not.toMatch(/edu_ii_\d/);
	}
});

test('AC-C30 y AC-C31 (#307): la pestaña de seccionales de Flores lleva a la ficha de la seccional, con «Código MI»', async ({ page }) => {
	// el fixture no trae seccionales (la captura del MI es #365): se agrega una a Flores y su ficha, como las publica web.py
	const SEC = { id: 'MI-2025/seccional_policial/0701', nivel: 'seccional_policial', codigo: '0701', nombre: 'Seccional 1' };
	await page.route('**/datos-web/fichas/departamento/07.json', async (route) => {
		const r = await route.fetch();
		const f = await r.json();
		await route.fulfill({ response: r, json: { ...f, contenidos: { ...f.contenidos, seccional_policial: [{ ...SEC, valores: {} }] } } });
	});
	await page.route('**/datos-web/fichas/seccional_policial/0701.json', async (route) => {
		const r = await route.fetch({ url: route.request().url().replace('seccional_policial/0701', 'seccion/0701') });
		const f = await r.json();
		// sin población: nunca se suma hacia arriba ni se reparte (SYSTEM.md §4)
		await route.fulfill({ response: r, json: { ...f, ...SEC, version_geo: 'MI-2025', contenidos: {}, relaciones: [], observaciones: [], indicadores: {}, capturas: {}, fuentes: {} } });
	});
	await irAFlores(page);
	const pestana = page.getByRole('tab', { name: 'Seccional policial (1)' });
	await pestana.click();
	await expect(pestana).toHaveAttribute('aria-selected', 'true');
	await page.getByRole('tabpanel').getByRole('link', { name: 'Seccional 1', exact: true }).click();
	await expect(page).toHaveURL(/territorio\/seccional_policial\/0701$/);
	await expect(page.getByRole('heading', { level: 1 })).toHaveText('Seccional 1');
	await expect(page.locator('.chip').filter({ hasText: /^Código / })).toHaveText('Código MI 0701');
	await expect(page.getByRole('navigation', { name: 'Ubicación' })).toContainText('Flores');
	// ni en el chip, ni en la cita prerenderizada, ni en la meta descripción
	await expect(page.getByText(/c[oó]digo INE 0701/i)).toHaveCount(0);
	await expect(page.locator('meta[name="description"]').last()).toHaveAttribute('content', /código MI 0701/);
	await expect(page.getByText(/Superficie: a partir de la geometría del Ministerio del Interior/)).toBeVisible();
});

test('#227 y AC-F6: la cita y «Fuentes de esta ficha» nombran al MEC sin bajar a la educación', async ({ page }) => {
	await conEducacion(page, 'departamento/07', EDUCACION);
	await irAFlores(page);
	// #441: «Cómo citar» arranca plegado y el botón de arriba lo abre
	await expect(page.locator('#citar')).not.toHaveAttribute('open');
	await page.getByRole('link', { name: 'Cómo citar' }).click();
	await expect(page.locator('#citar')).toHaveAttribute('open', '');
	await expect(page.locator('blockquote.cita')).toBeVisible();
	await expect(page.getByRole('heading', { name: 'Cómo citar' })).toBeVisible();
	await expect(page.locator('blockquote.cita')).toContainText('Ministerio de Educación y Cultura (MEC), Anuario Estadístico de Educación (MEC)');
	await expect(page.locator('#fuentes')).toContainText('Anuario Estadístico de Educación (MEC)');
});

test('AC-V60 y AC-V50 (revisión de #278): abrir el detalle de II-2.2.12 en la ficha del país no rompe la ficha y cada grado tiene su año anterior', async ({ page }) => {
	test.slow(); // la ficha del país con la educación completa pasa los 30 s en Safari móvil (#352)
	const errores: string[] = [];
	page.on('pageerror', (e) => errores.push(e.message));
	await page.goto('territorio/pais/UY');
	const s = page.locator('#educacion');
	await s.scrollIntoViewIfNeeded();
	// la educación llega aparte (#227). Saltear lo deciden los datos, no el tiempo: si la sección tarda, el test falla (#352)
	const parte = 'build/datos-web/fichas/pais/UY/educacion.json';
	test.skip(!existsSync(parte) || !readFileSync(parte, 'utf-8').includes('"II-2.2.12"'), 'estos datos no traen II-2.2.12 en la ficha del país');
	const nivel = s.getByLabel('Nivel', { exact: true });
	await nivel.waitFor({ timeout: 60_000 });
	await nivel.selectOption('Primaria');
	await s.getByLabel('Cuadro', { exact: true }).selectOption('II-2.2.12');
	const boton = s.getByRole('button', { name: 'Detalle del cuadro II-2.2.12' });
	await boton.click();
	await expect(boton).toHaveAttribute('aria-expanded', 'true');
	// la tabla de aperturas (la primera del detalle; la serie del gráfico va aparte): un grado por fila, con su año anterior
	const aperturas = s.locator('#detalle-II-2\\.2\\.12 table').first();
	const filas = aperturas.locator('tbody tr');
	expect(await filas.count()).toBeGreaterThan(1);
	await expect(aperturas.locator('thead th')).toHaveCount(3);
	// #386: una sola lectura de todas las primeras celdas (con los datos completos son más de 60 filas y un expect por fila
	// pasa los 90 s en WebKit); la tabla ya está dibujada (el conteo de arriba)
	const primeras = await filas.evaluateAll((rs) => rs.map((r) => r.querySelector('td')?.textContent ?? ''));
	expect(primeras.filter((t) => t.trim() === '')).toEqual([]);
	expect(errores).toEqual([]);
	await expect(s.getByRole('button', { name: /^Detalle del cuadro/ })).toBeVisible(); // la sección sigue
});

test('AC-V58 (M14.4b, #372): el total del país punteado y con leyenda en una tasa; en un conteo, solo el territorio', async ({ page }) => {
	// la serie del país de la tasa de promoción, sin 2021 (un año en que solo el territorio tiene valor)
	const tasa = 'edu_ii_2_2_13_rendimiento_escolar_tasa_promocion_total';
	const pais = { ...EDUCACION.pais, [tasa]: { '2020': 95.1, '2022': 95.8, '2023': 96, ...EDUCACION.pais[tasa] } };
	await conEducacion(page, 'departamento/07', { ...EDUCACION, pais });
	await irAFlores(page);
	const s = page.locator('#educacion');
	await s.scrollIntoViewIfNeeded();
	const cuadro = s.getByLabel('Cuadro', { exact: true });
	// un conteo (matrícula): el país va en el resumen, no en el gráfico (respuesta del mantenedor en #372)
	await expect(s.locator('.resumen .pais')).toHaveText('País: 284.944 estudiantes');
	await expect(s.locator('figure.grafico .leyenda')).toHaveCount(0);
	await expect(s.locator('figure.grafico .punto.pais')).toHaveCount(0);
	// una tasa: el territorio sólido, el país punteado, con leyenda
	await cuadro.selectOption('II-2.2.13');
	const g = s.locator('figure.grafico');
	await expect(g.locator('.leyenda li')).toHaveText(['Flores', 'Total del país']);
	await expect(g.locator('.punto.pais')).toHaveCount(4); // 2020, 2022, 2023 y 2024
	await expect(g.locator('polyline.pais')).toHaveCount(2); // 2021 falta: la línea se parte
	const trazo = await g.locator('polyline.pais').first().evaluate((e) => getComputedStyle(e).strokeDasharray);
	expect(trazo).not.toBe('none');
	expect(await g.locator('polyline.serie:not(.pais)').first().evaluate((e) => getComputedStyle(e).strokeDasharray)).toBe('none');
	await expect(g.locator('svg[role="img"]')).toHaveAttribute('aria-label', /Total del país: 2020: 95,1 %/);
	// la tabla de la serie (AC-V60) suma la columna del país; 2021 sin valor del país
	await s.getByRole('button', { name: 'Detalle del cuadro II-2.2.13' }).click();
	const t = s.locator('table.serie-tabla');
	await expect(t.locator('thead th')).toHaveText(['Año', 'Flores', 'Total del país']);
	await expect(t.locator('tbody tr', { hasText: '2021' }).locator('td').nth(1)).toHaveText('—');
	await expect(t.locator('tbody tr', { hasText: '2020' }).locator('td').nth(1)).toHaveText(/^95,1 \S/); // #395: con el espacio antes de la unidad
});

test('AC-V65 (M14.4c, #373): #educacion?cuadro= abre ese cuadro y su nivel, elegir otro cambia el fragmento sin historial, y uno desconocido cae al primero', async ({ page }) => {
	await conEducacion(page, 'departamento/07', EDUCACION);
	// lo que copia «Copiar enlace», sin permisos del portapapeles (Firefox y WebKit no los dan)
	await page.addInitScript(() => {
		Object.defineProperty(navigator, 'clipboard', {
			value: { writeText: async (t: string) => void ((window as unknown as { copiado: string }).copiado = t) }
		});
	});
	const s = page.locator('#educacion');
	const nivel = s.getByLabel('Nivel', { exact: true });
	const cuadro = s.getByLabel('Cuadro', { exact: true });
	// navegación de la app, como un enlace del mapa (la carga directa viene prerenderizada, sin los datos inyectados);
	// si /fichas todavía no hidrató, el clic es una carga completa: se reintenta (como mapaCon en ingresos-calculados)
	const ir = (fragmento: string, cuadroEsperado: string) =>
		expect(async () => {
			await page.goto('fichas');
			await page.evaluate((f) => {
				const a = document.createElement('a');
				a.href = new URL(`territorio/departamento/07${f}`, document.baseURI).href;
				document.body.append(a);
				a.click();
			}, fragmento);
			await expect(cuadro).toHaveValue(cuadroEsperado, { timeout: 5_000 });
		}).toPass({ timeout: 45_000 });
	await ir('#educacion?cuadro=II-3.1.1', 'II-3.1.1');
	await expect(page).toHaveURL(/territorio\/departamento\/07#educacion\?cuadro=II-3\.1\.1$/);
	await expect(nivel).toHaveValue('Media básica');
	await expect(s).toBeInViewport(); // se bajó a la sección
	// elegir otro cuadro reescribe el fragmento sin sumar entradas al historial
	const largo = await page.evaluate(() => history.length);
	await nivel.selectOption('Primaria');
	await expect(page).toHaveURL(/#educacion\?cuadro=II-2\.2\.1$/);
	await cuadro.selectOption('II-2.2.13');
	await expect(page).toHaveURL(/#educacion\?cuadro=II-2\.2\.13$/);
	expect(await page.evaluate(() => history.length)).toBe(largo);
	// «Copiar enlace» copia el cuadro que se ve
	await page.getByRole('button', { name: 'Copiar enlace' }).click();
	await expect.poll(() => page.evaluate(() => (window as unknown as { copiado?: string }).copiado)).toMatch(/#educacion\?cuadro=II-2\.2\.13$/);
	// al volver atrás manda el scroll que se tenía, no la sección (revisión del PR): una posición del medio
	await page.evaluate(() => window.scrollTo(0, 400));
	const antes = await page.evaluate(() => window.scrollY);
	await page.getByRole('link', { name: /Catálogo de educación/ }).evaluate((a: HTMLAnchorElement) => a.click());
	await expect(page).toHaveURL(/\/educacion$/);
	await page.goBack();
	// la ficha de nuevo montada (el scroll se restaura y afterNavigate corre justo después)
	await expect(page.getByRole('heading', { level: 1 })).toHaveText('Flores');
	await page.waitForTimeout(500);
	expect(Math.abs((await page.evaluate(() => window.scrollY)) - antes)).toBeLessThan(50);
	// un código que la ficha no tiene: el primer cuadro
	await ir('#educacion?cuadro=II-9.9.9', 'II-2.2.1');
	await expect(nivel).toHaveValue('Primaria');
});

test('AC-V54, AC-V55, AC-V56 y AC-V64 (M14.4a): un gráfico grande y dos selects, sin tarjetas; resumen con cifra, cambio, país y «calculado»', async ({ page }) => {
	await floresConEducacion(page);
	const s = page.locator('#educacion');
	const nivel = s.getByLabel('Nivel', { exact: true });
	const cuadro = s.getByLabel('Cuadro', { exact: true });
	await expect(nivel).toBeVisible();
	// sin grilla de tarjetas (AC-V54) y un solo gráfico
	await expect(s.locator('li.cuadro')).toHaveCount(0);
	await expect(s.locator('figure.grafico')).toHaveCount(1);
	// los rótulos se ven, los selects se usan con el teclado y miden al menos 44 px (R9)
	for (const sel of [nivel, cuadro]) {
		expect((await sel.boundingBox())!.height).toBeGreaterThanOrEqual(44);
		await sel.focus();
		await expect(sel).toBeFocused();
	}
	await expect(s.locator('label', { hasText: /^Nivel$/ })).toBeVisible();
	await expect(s.locator('label', { hasText: /^Cuadro$/ })).toBeVisible();
	// los títulos cortos del select (R3)
	for (const t of await cuadro.locator('option').allTextContents()) expect(t.length).toBeLessThanOrEqual(48);
	// el resumen: cifra KPI, cambio en palabras (la flecha es decoración), país y «calculado» (D-M14.2)
	const r = s.locator('.resumen');
	const cifra = await r.locator('.cifra').evaluate((e) => ({ px: parseFloat(getComputedStyle(e).fontSize), familia: getComputedStyle(e).fontFamily }));
	expect(cifra.px).toBeGreaterThanOrEqual(28);
	expect(cifra.familia).toMatch(/Space Grotesk/);
	await expect(r.locator('.cambio')).toHaveText('▼13 menos que en 2023');
	await expect(r.locator('.cambio [aria-hidden="true"]')).toHaveText('▼');
	await expect(r.locator('.pais')).toHaveText('País: 284.944 estudiantes');
	await cuadro.selectOption('II-2.2.13');
	await expect(r.locator('.cambio')).toHaveText('▲0,2 puntos más que en 2023');
	await expect(r.locator('.calculado')).toHaveText('calculado');
	// AC-V56: el gráfico toma el ancho de la sección; 320 px de alto desde 1024 y 220 en el celular
	const ancho = page.viewportSize()!.width;
	const caja = (await s.locator('figure.grafico svg').boundingBox())!;
	const contenido = await s.locator('.educacion-grafico').evaluate((e) => e.clientWidth);
	expect(caja.width).toBeGreaterThanOrEqual(Math.min(280, contenido));
	expect(caja.width).toBeGreaterThanOrEqual(contenido - 2);
	expect(caja.height).toBeGreaterThanOrEqual(ancho >= 1024 ? 320 : 220);
	// la fuente, una vez al pie de la sección (AC-V51), con los años y los cuadros
	// los años salen de los archivos de la ficha: con los datos completos, desde 2017 (#459); con el fixture, desde 2020
	const desde = existsSync('build/datos-web/fichas/departamento/07/educacion.json') ? 2017 : 2020;
	await expect(s.locator('.pie-educacion')).toHaveText(new RegExp(`^Fuente de esta sección: MEC, Anuario Estadístico de Educación ${desde}–2024 \\(cuadros II-2\\.2\\.1 a II-3\\.1\\.1\\)\\.`));
	// AC-V64: con el detalle plegado la sección entra en una pantalla (900 px a 1440; acá desde 1280, más angosta y por lo
	// tanto más alta) y nada desborda a lo ancho (AC-V5)
	if (ancho >= 1280) expect((await s.boundingBox())!.height).toBeLessThanOrEqual(900);
	const desborde = await s.evaluate((e) => [e, ...e.querySelectorAll('*')].filter((x) => getComputedStyle(x).display !== 'inline' && x.scrollWidth > x.clientWidth + 1).length);
	expect(desborde).toBe(0);
});

test('#361: al llegar la educación, la sección no crece ni corre lo que está debajo (un clic en curso se perdía en WebKit)', async ({ page }) => {
	// el primer cuadro de las fichas reales (II-1.1.1) no tiene «Ver por»; el del fixture (II-2.2.1), tres filtros
	const simple = structuredClone(EDUCACION);
	for (const i of Object.values(simple.indicadores as Record<string, { cuadro?: string; medida?: string }>)) if (i.cuadro === 'II-2.2.1') delete i.medida;
	await conEducacion(page, 'departamento/07', simple);
	let soltar = () => {};
	const espera = new Promise<void>((r) => (soltar = r));
	await page.route('**/datos-web/fichas/departamento/07/educacion.json', async (route) => {
		await espera;
		await route.fulfill({ json: simple });
	});
	await irAFlores(page);
	const s = page.locator('#educacion');
	await s.scrollIntoViewIfNeeded();
	await expect(s.getByText('Cargando…')).toBeVisible();
	const antes = (await s.boundingBox())!.height;
	soltar();
	await expect(s.locator('.cifra')).toBeVisible();
	expect((await s.boundingBox())!.height).toBe(antes);
	// al elegir otra cosa toma el alto de lo que muestra; al volver a la ficha, la reserva está de nuevo
	await s.getByLabel('Cuadro', { exact: true }).selectOption('II-2.2.13');
	await expect(s).not.toHaveClass(/reserva/);
	const seccion = de('seccion');
	await page.getByRole('tabpanel').getByRole('link', { name: seccion.nombre, exact: true }).click();
	await expect(page.getByRole('heading', { level: 1 })).toHaveText(seccion.nombre);
	await page.getByRole('navigation', { name: 'Ubicación' }).getByRole('link', { name: 'Flores' }).click();
	await expect(page.getByRole('heading', { level: 1 })).toHaveText('Flores');
	await expect(s).toHaveClass(/reserva/);
});

test('AC-V61 (M14.5, #361): «Ver por» redibuja el gráfico y el resumen con la apertura elegida, y otro cuadro vuelve al total', async ({ page }) => {
	await floresConEducacion(page);
	const s = page.locator('#educacion');
	const cuadro = s.getByLabel('Cuadro', { exact: true });
	const titulo = s.locator('.resumen .titulo');
	const opcion = (grupo: string, valor: string) => s.getByRole('group', { name: grupo, exact: true }).getByRole('radio', { name: valor, exact: true });
	await cuadro.selectOption('II-2.2.13');
	const total = await s.locator('.resumen .cifra').textContent();
	await expect(opcion('Medida', 'Tasa de promoción')).toBeChecked();
	await expect(opcion('Área', 'Todas')).toBeChecked();
	// con el teclado: las flechas cambian la opción
	await opcion('Área', 'Todas').focus();
	await page.keyboard.press('ArrowRight');
	await expect(opcion('Área', 'Rural')).toBeChecked();
	await expect(titulo).toHaveText(/: Tasa de promoción, Rural · 2024$/);
	await expect(s.locator('.resumen .cifra')).not.toHaveText(total!);
	await expect(s.locator('figure.grafico')).toContainText('Total del país');
	// otra medida conserva la apertura: un conteo, sin «calculado»
	await opcion('Medida', 'Promovidos').check();
	await expect(opcion('Área', 'Rural')).toBeChecked();
	await expect(titulo).toHaveText(/: Promovidos, Rural · 2024$/);
	await expect(s.locator('.resumen .unidad')).toHaveText('estudiantes');
	await expect(s.locator('.resumen .calculado')).toHaveCount(0);
	await expect(s.locator('figure.grafico')).not.toContainText('Total del país');
	for (const c of await s.locator('.ver-por .segmento').all()) expect((await c.boundingBox())!.height).toBeGreaterThanOrEqual(44);
	// con el mouse, Safari no enfoca el radio: el foco no salta a otro control
	await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
	await s.getByRole('group', { name: 'Área', exact: true }).getByText('Urbana', { exact: true }).click();
	await expect(opcion('Área', 'Urbana')).toBeChecked();
	await expect(opcion('Medida', 'Promovidos')).not.toBeFocused();
	// otro cuadro vuelve al total
	await cuadro.selectOption('II-2.2.1');
	await cuadro.selectOption('II-2.2.13');
	await expect(opcion('Medida', 'Tasa de promoción')).toBeChecked();
	await expect(opcion('Área', 'Todas')).toBeChecked();
	await expect(s.locator('.resumen .cifra')).toHaveText(total!);
});

test('AC-V55: después de «Copiar enlace», cambiar de nivel se sigue anunciando', async ({ page }) => {
	await floresConEducacion(page);
	const s = page.locator('#educacion');
	const nivel = s.getByLabel('Nivel', { exact: true });
	await expect(nivel).toBeVisible();
	await page.getByRole('button', { name: 'Copiar enlace' }).click();
	await expect(page.getByRole('status').filter({ hasText: /^(Enlace copiado\.|No se pudo copiar)/ })).toHaveCount(1);
	await nivel.selectOption('Media básica');
	await expect(page.getByRole('status').filter({ hasText: 'Cuadro: Liceos y escuelas de media básica' })).toHaveCount(1);
	// otro cambio también se anuncia, y el select toma el foco del teclado (es un `<select>` nativo)
	await nivel.selectOption('Primaria');
	await expect(page.getByRole('status').filter({ hasText: 'Cuadro: Matrícula en primaria común' })).toHaveCount(1);
	await nivel.focus();
	await expect(nivel).toBeFocused();
});

test('#281 (AC-G4, R4): la ficha del país con su educación no desborda a lo ancho, aunque un indicador tenga un nombre largo', async ({ page }) => {
	const E = JSON.parse(readFileSync('e2e/fixtures/ficha-educacion-pais.json', 'utf-8'));
	// un select toma el ancho de su opción más larga: un título del MEC de ~200 caracteres en «Cuadro» (desde M14.4d,
	// #374, la serie nacional va en el mismo gráfico y su selector aparte ya no existe)
	E.cuadros = { ...E.cuadros, 'II-3.2.1': 'Estudiantes matriculados en el sistema educativo por nivel, forma de administración, modalidad, área demográfica y sexo según departamento y localidad, con apertura por grado y edades simples' };
	await conEducacion(page, 'pais/UY', E);
	await page.goto('fichas');
	await page.getByRole('link', { name: 'Uruguay', exact: true }).last().click();
	await expect(page).toHaveURL(/territorio\/pais\/UY$/);
	const s = page.locator('#educacion');
	await s.scrollIntoViewIfNeeded();
	await s.getByLabel('Nivel', { exact: true }).selectOption('Media básica');
	await expect(s.getByLabel('Cuadro', { exact: true }).locator('option', { hasText: 'con apertura por grado y edades simples' })).toHaveCount(1);
	const desborde = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
	expect(desborde).toBeLessThanOrEqual(0);
});
