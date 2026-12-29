import { describe, expect, it } from 'vitest';
import {
	atribucionMapa,
	idTerritorio,
	codigoReferenciaIne,
	textoMargen,
	avisoSinMapa,
	filasComparacion,
	clase,
	clasesCuantiles,
	encuadreNivel,
	estadoDesdeUrl,
	formaSelectorNivel,
	etiquetaPeriodo,
	etiquetasLeyenda,
	fuenteCorta,
	fuenteYPeriodo,
	gruposDelTema,
	indicadorInicialDelTema,
	indicadoresDelGrupo,
	detalleLista,
	etiquetaLista,
	familiaDe,
	verPor,
	tituloPanel,
	cambioRespecto,
	cantidadDeLaTasa,
	INDICADOR_POR_DEFECTO,
	POR_100_MIL,
	TEMAS,
	temasDelMapa,
	valorConDecimales,
	valorDeIndicador,
	unidadDe,
	masDelTema,
	filaApilada,
	indicadoresDelTema,
	nivelAlCambiar,
	nivelesDibujables,
	nivelesOfrecidos,
	nivelMasDetallado,
	opcionNivel,
	totalDelPais,
	urlDesdeEstado,
	zoomMinimo,
	type IndicadorMapa,
	territorioAlCambiarNivel,
	type NivelCatalogo
} from './estado';

const ind = (codigo: string, tema: string, niveles: IndicadorMapa['niveles'], periodos = ['2023']) =>
	({ codigo, nombre: codigo === 'pob_total' ? 'Personas' : 'Desempleo', unidad: 'personas', tema, niveles, periodos }) as IndicadorMapa;

const PERSONAS = ind('pob_total', 'Población', ['departamento', 'seccion', 'segmento', 'localidad']);
const DESEMPLEO = ind('desempleo', 'Trabajo', ['departamento'], ['2022', '2023']);
const INDICADORES = [PERSONAS, DESEMPLEO];

/** Como niveles.json de pipeline/web.py (M11.1): orden de D2, dibujables de D1. */
const nivel = (
	id: string,
	etiqueta: string,
	orden: number,
	dibujable: boolean,
	dentro_de: string[],
	extra: Partial<NivelCatalogo> = {}
): NivelCatalogo => ({ id, etiqueta, ayuda: null, orden, dibujable, capa: dibujable, minzoom: null, ambito: 'pais', dentro_de, ...extra });
const MVD = { ayuda: 'Solo Montevideo', ambito: 'montevideo' } as const;
const CATALOGO: NivelCatalogo[] = [
	nivel('pais', 'País', 0, false, []),
	nivel('region', 'Región', 1, false, ['pais']),
	nivel('departamento', 'Departamento', 2, true, ['pais']),
	nivel('municipio_mvd', 'Municipio', 3, true, ['pais', 'departamento'], MVD),
	nivel('seccion', 'Sección', 4, true, ['pais', 'departamento']),
	nivel('barrio_mvd', 'Barrio', 5, true, ['pais', 'departamento'], MVD),
	nivel('segmento', 'Segmento', 6, true, ['pais', 'departamento', 'seccion'], { minzoom: 9 }),
	nivel('localidad', 'Localidad', 7, false, ['pais', 'departamento']),
	nivel('ccz_mvd', 'CCZ', 8, false, ['pais', 'departamento'], MVD)
];

describe('AC-M2 / AC-V9 en el mapa: reemplazados por AC-N4/AC-N9 (M11.4)', () => {
	it('AC-N9: el mapa nunca llega a «no se publica por…»: solo ofrece niveles con datos y sin aviso', () => {
		for (const i of INDICADORES) {
			expect(avisoSinMapa(i, CATALOGO)).toBeNull();
			for (const n of nivelesOfrecidos(i, CATALOGO)) expect(i.niveles).toContain(n);
		}
	});

	it('el indicador sin ningún nivel en el mapa lo dice, sin «no se publica por…»', () => {
		const a = avisoSinMapa(ind('solo_uy', 'Trabajo', ['pais']), CATALOGO);
		expect(a).toEqual({ mensaje: '«Desempleo» se publica solo para todo el país: no hay datos por territorio para el mapa.', regional: false });
		expect(a?.mensaje).not.toContain('no se publica por');
	});

	it('AC-N6: lista con 2 o más niveles, texto fijo con 1, oculto con 0', () => {
		expect(formaSelectorNivel(['departamento', 'municipio_mvd'])).toBe('lista');
		expect(formaSelectorNivel(['departamento'])).toBe('texto');
		expect(formaSelectorNivel([])).toBe('oculto');
	});

	it('nivel más detallado', () => {
		expect(nivelMasDetallado(PERSONAS, CATALOGO)).toBe('segmento');
		expect(nivelMasDetallado(DESEMPLEO, CATALOGO)).toBe('departamento');
		expect(nivelMasDetallado(ind('x', 'Trabajo', ['localidad']), CATALOGO)).toBeNull();
	});

	it('agrupa por tema', () => {
		expect(indicadoresDelTema(INDICADORES, 'Trabajo')).toEqual([DESEMPLEO]);
		expect(indicadoresDelTema(INDICADORES, 'Educación')).toEqual([]);
	});
});

describe('clases por cuantiles y leyenda es-UY', () => {
	it('5 clases con cortes crecientes', () => {
		const v = Array.from({ length: 100 }, (_, i) => (i + 1) * 100);
		const c = clasesCuantiles(v)!;
		expect(c.cortes).toEqual([2100, 4100, 6100, 8100]);
		expect([clase(100, c), clase(2100, c), clase(2101, c), clase(10000, c)]).toEqual([0, 0, 1, 4]);
		expect(etiquetasLeyenda(c)).toEqual(['Hasta 2.100', '2.101 a 4.100', '4.101 a 6.100', '6.101 a 8.100', 'Más de 8.100']);
	});

	it('menos clases si hay pocos valores distintos', () => {
		const c = clasesCuantiles([0, 0, 0, 0, 5])!;
		expect(c.cortes.length).toBeLessThan(4);
		expect(etiquetasLeyenda(clasesCuantiles([7, 7])!)).toEqual(['7']);
		expect(clasesCuantiles([])).toBeNull();
	});
});

describe('AC-M5: estado en la URL', () => {
	it('ida y vuelta', () => {
		const e = { indicador: 'pob_total', nivel: 'seccion', periodo: '2023', territorio: 'seccion/1605' };
		expect(estadoDesdeUrl(new URLSearchParams(urlDesdeEstado(e)), INDICADORES, CATALOGO)).toEqual(e);
	});

	it('valores por defecto y valores inválidos', () => {
		expect(estadoDesdeUrl(new URLSearchParams(''), INDICADORES, CATALOGO)).toEqual({
			indicador: 'pob_total',
			nivel: 'departamento',
			periodo: '2023',
			territorio: null
		});
		const raro = estadoDesdeUrl(new URLSearchParams('indicador=x&nivel=zona&periodo=1900&territorio=../x'), INDICADORES, CATALOGO);
		expect(raro).toEqual({ indicador: 'pob_total', nivel: 'departamento', periodo: '2023', territorio: null });
	});
});

describe('F2.8b: Trabajo en el mapa', () => {
	const ACTIVIDAD = ind('tasa_actividad', 'Trabajo', ['pais', 'departamento', 'municipio_mvd'], ['2021-12/2022-02', '2026-07/2026-09']);

	it('AC-L23: el nivel municipio de Montevideo está en el mapa; Trabajo ofrece Departamento y Municipio, sin aviso (AC-N9)', () => {
		expect(nivelesDibujables(CATALOGO).map((n) => n.id)).toContain('municipio_mvd');
		expect(nivelesOfrecidos(ACTIVIDAD, CATALOGO)).toEqual(['departamento', 'municipio_mvd']);
		expect(avisoSinMapa(ACTIVIDAD, CATALOGO)).toBeNull();
		expect(nivelMasDetallado(ind('pob_total', 'Población', ['departamento', 'seccion'], ['2023']), CATALOGO)).toBe('seccion');
	});

	it('AC-L24: etiqueta del trimestre móvil', () => {
		expect(etiquetaPeriodo('2026-07/2026-09')).toBe('Trimestre móvil jul–set 2026');
		expect(etiquetaPeriodo('2025-12/2026-02')).toBe('Trimestre móvil dic 2025–feb 2026');
		expect(etiquetaPeriodo('2026-11')).toBe('nov 2026');
		expect(etiquetaPeriodo('2026-S1')).toBe('primer semestre de 2026'); // F5.y6 (#476)
		expect(etiquetaPeriodo('2025-S2')).toBe('segundo semestre de 2025');
		expect(etiquetaPeriodo('2026-S3')).toBe('2026-S3');
		expect(etiquetaPeriodo('2026-13')).toBe('2026-13');
		expect(etiquetaPeriodo('2026-T3')).toBe('jul–set 2026'); // F3.7b: trimestre calendario
		expect(etiquetaPeriodo('2016-T1')).toBe('ene–mar 2016');
		expect(etiquetaPeriodo('2023')).toBe('2023');
	});

	it('AC-V17: la fuente y el período no repiten el año', () => {
		expect(fuenteYPeriodo('INE, Unidades geoestadísticas Censo 2023', '2023')).toBe('INE, Unidades geoestadísticas Censo 2023');
		expect(fuenteYPeriodo('INE, ECH', 'Trimestre móvil jul–set 2026')).toBe('INE, ECH · Trimestre móvil jul–set 2026');
		expect(fuenteYPeriodo('INE, ECH', '2025')).toBe('INE, ECH · 2025');
		expect(fuenteYPeriodo('INE, Censo 2023', '2011')).toBe('INE, Censo 2023 · 2011');
		expect(fuenteYPeriodo('INE, Censo 12023', '2023')).toBe('INE, Censo 12023 · 2023');
	});

	it('AC-V2: el municipio se ofrece como «Municipio» con la ayuda «Solo Montevideo»', () => {
		expect(opcionNivel(CATALOGO, 'municipio_mvd')).toEqual({ etiqueta: 'Municipio', ayuda: 'Solo Montevideo' });
		expect(opcionNivel(CATALOGO, 'departamento')).toEqual({ etiqueta: 'Departamento' });
		for (const n of nivelesDibujables(CATALOGO)) expect(opcionNivel(CATALOGO, n.id).etiqueta).not.toMatch(/\(/);
	});

	it('el selector ofrece solo los niveles con datos del indicador elegido (AC-N4, reemplaza la unión de M6)', () => {
		expect(nivelesOfrecidos(PERSONAS, CATALOGO)).toEqual(['departamento', 'seccion', 'segmento']);
		expect(nivelesOfrecidos(ACTIVIDAD, CATALOGO)).toEqual(['departamento', 'municipio_mvd']);
	});

	it('total del país según el período: nunca se suma', () => {
		const pais = { indicadores: { tasa_actividad: { '2026-07/2026-09': { UY: 64.1 } } } };
		expect(totalDelPais(pais, 'tasa_actividad', '2026-07/2026-09')).toBe('periodo');
		expect(totalDelPais(pais, 'tasa_actividad', '2021-12/2022-02')).toBe('otros');
		expect(totalDelPais(pais, 'pob_total', '2023')).toBe('nunca');
		expect(totalDelPais(null, 'tasa_actividad', '2026-07/2026-09')).toBe('nunca');
		expect(etiquetaPeriodo('2026-13/2027-01')).toBe('2026-13/2027-01');
	});

	it('fuente corta sin repetir la sigla («MEC, Anuario Estadístico de Educación», no «MEC, MEC»)', () => {
		expect(fuenteCorta({ organismo: 'Ministerio de Educación y Cultura (MEC)', nombre: 'Anuario Estadístico de Educación (MEC)' })).toBe(
			'MEC, Anuario Estadístico de Educación'
		);
	});

	it('AC-L24: fuente corta («INE, ECH»)', () => {
		expect(fuenteCorta({ organismo: 'Instituto Nacional de Estadística (INE)', nombre: 'Mercado de trabajo por área geográfica de residencia (ECH)' })).toBe('INE, ECH');
		expect(fuenteCorta({ organismo: 'Instituto Nacional de Estadística (INE)', nombre: 'Unidades geoestadísticas Censo 2023' })).toBe(
			'INE, Unidades geoestadísticas Censo 2023'
		);
	});

	it('la leyenda de una tasa con decimales no salta de a 1', () => {
		const c = clasesCuantiles([54.1, 57.6, 59.4, 61.9, 62.6, 63.4, 65.5, 66.7, 69.1]);
		const e = etiquetasLeyenda(c!);
		expect(e[0]).toMatch(/^Hasta \d+,\d$/);
		expect(e[1]).toMatch(/^\d+,\d a \d+,\d$/);
		expect(e.slice(1, -1).every((x) => /^\d+,\d a \d+,\d$/.test(x))).toBe(true);
		expect(e.at(-1)).toMatch(/^Más de \d+,\d$/);
	});
});

describe('AC-I20: lo que se publica por región', () => {
	// Como en indicadores.json: Montevideo en «departamento», pero un solo territorio: ningún nivel en el mapa (#204).
	const ingreso = {
		codigo: 'ing_x',
		nombre: 'Ingreso',
		unidad: 'pesos',
		tema: 'Ingresos',
		niveles: ['departamento', 'pais', 'region'],
		niveles_mapa: [],
		periodos: ['2026-T3']
	} as never;
	it('avisa y no usa el coroplético, aunque Montevideo esté en el nivel departamento', () => {
		expect(nivelesOfrecidos(ingreso, CATALOGO)).toEqual([]);
		const a = avisoSinMapa(ingreso, CATALOGO);
		expect(a?.regional).toBe(true);
		expect(a?.mensaje).toBe('Los ingresos se publican por región: País · Montevideo · Interior.');
	});
	it('AC-PB26: la pobreza tiene su frase, y un tema sin frase propia nombra el indicador', () => {
		const de = (tema: string) => avisoSinMapa({ ...(ingreso as object), tema } as never, CATALOGO)?.mensaje;
		expect(de('Pobreza')).toBe('La pobreza se publica por región: País · Montevideo · Interior.');
		expect(de('Hogares')).toBe('«Ingreso» se publica por región: País · Montevideo · Interior.');
	});
	it('el tema Pobreza se ofrece solo si tiene indicadores (fuente activa)', () => {
		expect(temasDelMapa([])).toEqual(TEMAS.filter((t) => t !== 'Pobreza'));
		expect(temasDelMapa([{ ...(ingreso as object), tema: 'Pobreza' } as never])).toEqual([...TEMAS]);
	});
	it('AC-PB26: cada fila lleva el margen que publica la fuente, o null', () => {
		const v = {
			pais: { indicadores: { p: { '2023': { UY: 19.7 }, '2025': { UY: 16.6 } } }, margenes: { p: { '2025': { UY: 0.7 } } } },
			region: { indicadores: { p: { '2025': { interior: 15.3 } } } }
		};
		expect(filasComparacion(v, 'p', '2025').slice(0, 3).map((f) => f.margen)).toEqual([0.7, null, null]);
		expect(filasComparacion(v, 'p', '2023')[0]).toMatchObject({ valor: 19.7, margen: null });
	});
	it('arma las cinco filas en orden, con null si falta un valor', () => {
		const v = {
			pais: { indicadores: { ing_x: { '2026-T3': { UY: 98653 } } } },
			departamento: { indicadores: { ing_x: { '2026-T3': { '01': 120938 } } } },
			region: { indicadores: { ing_x: { '2026-T3': { interior: 83651, 'interior-5000': 85181 } } } }
		};
		expect(filasComparacion(v, 'ing_x', '2026-T3').map((f) => [f.nombre, f.valor])).toEqual([
			['Total país', 98653],
			['Montevideo', 120938],
			['Interior', 83651],
			['Interior: localidades de 5.000 o más', 85181],
			['Interior: localidades pequeñas y rurales', null]
		]);
	});
});

describe('M11.2: niveles según el indicador elegido', () => {
	// Los niveles de cada indicador como los publica indicadores.json con la base completa (2026-11-24).
	const POBLACION = ind('pob_total', 'Población', ['barrio_mvd', 'ccz_mvd', 'departamento', 'localidad', 'seccion', 'segmento']);
	const TASA_DESEMPLEO = ind('tasa_desempleo', 'Trabajo', ['departamento', 'municipio_mvd', 'pais']);
	const MATRICULA = ind('edu_matricula', 'Educación', ['departamento', 'pais', 'region']);
	// Ingresos publica Montevideo en el nivel departamento, un solo territorio: `niveles_mapa` vacío (AC-N6, #204).
	const INGRESO = { ...ind('ing_medio', 'Ingresos', ['departamento', 'pais', 'region']), niveles_mapa: [] };
	const SOLO_PAIS = ind('solo_pais', 'Trabajo', ['pais', 'region']);
	// F5 (criminalidad): la seccional entra al catálogo entre municipio y sección (D2), sin tocar el código de la app.
	const CON_SECCIONAL = [...CATALOGO, nivel('seccional', 'Seccional', 3.5, true, ['pais', 'departamento'], { ayuda: 'Seccional policial' })];
	const HOMICIDIOS = ind('tasa_homicidios', 'Seguridad', ['departamento', 'seccional']);
	const RAPINAS = ind('tasa_rapinas', 'Seguridad', ['departamento', 'seccional', 'barrio_mvd']);

	it('AC-N4: con datos y dibujables, en el orden del catálogo; ninguno sin datos', () => {
		expect(nivelesOfrecidos(POBLACION, CATALOGO)).toEqual(['departamento', 'seccion', 'barrio_mvd', 'segmento']);
		for (const i of [POBLACION, TASA_DESEMPLEO, MATRICULA, INGRESO, SOLO_PAIS]) {
			for (const n of nivelesOfrecidos(i, CATALOGO)) expect(i.niveles).toContain(n);
		}
		expect(nivelesOfrecidos(undefined, CATALOGO)).toEqual([]);
	});

	it('AC-N5: la tabla de niveles por indicador (D1: localidad y CCZ no van al mapa)', () => {
		const tabla = (i: IndicadorMapa, cat = CATALOGO) => nivelesOfrecidos(i, cat).map((n) => opcionNivel(cat, n).etiqueta).join(' · ');
		expect(tabla(POBLACION)).toBe('Departamento · Sección · Barrio · Segmento');
		expect(tabla(TASA_DESEMPLEO)).toBe('Departamento · Municipio');
		expect(tabla(MATRICULA)).toBe('Departamento');
		expect(tabla(INGRESO)).toBe('');
		expect(tabla({ ...MATRICULA, niveles_mapa: ['departamento', 'pais', 'region'] })).toBe('Departamento'); // 19 departamentos
		expect(tabla(SOLO_PAIS)).toBe('');
		expect(tabla(HOMICIDIOS, CON_SECCIONAL)).toBe('Departamento · Seccional');
		expect(tabla(RAPINAS, CON_SECCIONAL)).toBe('Departamento · Seccional · Barrio');
	});

	it('AC-N3: país y región nunca se ofrecen', () => {
		expect(nivelesOfrecidos(ind('x', 'Trabajo', ['pais', 'region']), CATALOGO)).toEqual([]);
	});

	it('AC-N7: se conserva el nivel si se ofrece; si no, el más cercano que lo contiene; si no, el más grueso', () => {
		const al = (actual: string, i: IndicadorMapa, cat = CATALOGO) => nivelAlCambiar(actual, nivelesOfrecidos(i, cat), cat);
		expect(al('segmento', TASA_DESEMPLEO)).toBe('departamento'); // Personas / Segmento → Trabajo
		expect(al('municipio_mvd', POBLACION)).toBe('departamento'); // Trabajo / Municipio → Personas
		expect(al('barrio_mvd', HOMICIDIOS, CON_SECCIONAL)).toBe('departamento'); // la seccional no contiene al barrio (#202)
		expect(al('seccion', POBLACION)).toBe('seccion'); // se conserva
		expect(al('segmento', ind('x', 'Población', ['seccion', 'departamento']))).toBe('seccion'); // el más cercano que lo contiene
		expect(al('departamento', ind('x', 'Población', ['seccion', 'segmento']))).toBe('seccion'); // nada lo contiene: el más grueso
		expect(al('departamento', SOLO_PAIS)).toBeNull();
	});

	it('AC-N8: un enlace con un nivel que el indicador no ofrece abre con la regla de AC-N7', () => {
		const url = (q: string) => estadoDesdeUrl(new URLSearchParams(q), [POBLACION, TASA_DESEMPLEO, INGRESO, SOLO_PAIS], CATALOGO);
		expect(url('indicador=tasa_desempleo&nivel=seccion&periodo=2023').nivel).toBe('departamento');
		expect(url('indicador=pob_total&nivel=municipio_mvd&periodo=2023').nivel).toBe('departamento');
		expect(url('indicador=pob_total&nivel=barrio_mvd&periodo=2023').nivel).toBe('barrio_mvd');
		expect(url('indicador=ing_medio&nivel=seccion&periodo=2023').nivel).toBe('seccion'); // sin niveles en el mapa: queda el pedido
		// sin niveles dibujables: queda un nivel del mapa
		expect(url('indicador=solo_pais&nivel=seccion&periodo=2023').nivel).toBe('seccion');
		expect(url('indicador=solo_pais&nivel=pais&periodo=2023').nivel).toBe('departamento');
		// AC-V8: el territorio sigue al nivel corregido; nunca queda uno de otro nivel en el panel
		const t = (q: string) => url(q).territorio;
		expect(t('indicador=pob_total&nivel=municipio_mvd&periodo=2023&territorio=municipio_mvd/A')).toBe('departamento/01');
		expect(t('indicador=tasa_desempleo&nivel=segmento&periodo=2023&territorio=segmento/0710101')).toBe('departamento/07');
		expect(t('indicador=tasa_desempleo&nivel=seccion&periodo=2023&territorio=seccion/1605')).toBe('departamento/16');
		expect(t('indicador=tasa_desempleo&nivel=localidad&periodo=2023&territorio=localidad/0710')).toBeNull(); // el padre no se sabe por el código: se vacía
		expect(t('indicador=pob_total&nivel=seccion&periodo=2023&territorio=seccion/1605')).toBe('seccion/1605'); // nivel válido: no se toca
	});

	it('AC-N13: un nivel nuevo del catálogo aparece sin cambiar el código', () => {
		const cat = [...CATALOGO, nivel('nivel_falso', 'Nivel falso', 4.5, true, ['departamento'], { minzoom: 11 })];
		const i = ind('x', 'Población', ['departamento', 'nivel_falso']);
		expect(nivelesOfrecidos(i, cat)).toEqual(['departamento', 'nivel_falso']);
		expect(zoomMinimo(cat, 'nivel_falso')).toBe(11);
		expect(estadoDesdeUrl(new URLSearchParams('indicador=x&nivel=nivel_falso&periodo=2023'), [i], cat).nivel).toBe('nivel_falso');
	});

	it('el zoom mínimo sale del catálogo (segmentos desde 9)', () => {
		expect(zoomMinimo(CATALOGO, 'segmento')).toBe(9);
		expect(zoomMinimo(CATALOGO, 'departamento')).toBe(0);
	});
});

describe('M11.3: encuadre y selección según el catálogo', () => {
	it('AC-V7: Montevideo para los niveles solo de Montevideo, el país para el departamento, el departamento para los demás', () => {
		expect(encuadreNivel(CATALOGO, 'municipio_mvd')).toBe('montevideo');
		expect(encuadreNivel(CATALOGO, 'barrio_mvd')).toBe('montevideo');
		expect(encuadreNivel(CATALOGO, 'departamento')).toBe('pais');
		expect(encuadreNivel(CATALOGO, 'seccion')).toBe('departamento');
		expect(encuadreNivel(CATALOGO, 'segmento')).toBe('departamento');
	});

	it('AC-N13: un nivel nuevo se encuadra por su ámbito y su dentro_de, sin código nuevo', () => {
		const cat = [...CATALOGO, nivel('nacional', 'Nacional', 2.5, true, ['pais']), nivel('zona_mvd', 'Zona', 5.5, true, ['pais', 'departamento'], MVD)];
		expect(encuadreNivel(cat, 'nacional')).toBe('pais');
		expect(encuadreNivel(cat, 'zona_mvd')).toBe('montevideo');
	});

	it('AC-V8 sin la ficha: el departamento por el código o por el ámbito; si no se sabe, se vacía', () => {
		expect(territorioAlCambiarNivel('barrio_mvd/1000000', 'departamento', CATALOGO)).toBe('departamento/01');
		expect(territorioAlCambiarNivel('segmento/0710101', 'departamento', CATALOGO)).toBe('departamento/07');
		expect(territorioAlCambiarNivel('barrio_mvd/1000000', 'municipio_mvd', CATALOGO)).toBeNull(); // un barrio no está dentro de un municipio
		expect(territorioAlCambiarNivel('departamento/07', 'seccion', CATALOGO)).toBeNull(); // ir a uno más fino vacía
	});
});

describe('F4.7c2 (AC-E26): tema «Educación» en el mapa', () => {
	const tasa = (codigo: string, nombre: string, grupo: string) =>
		({ ...ind(codigo, 'Educación', ['departamento'], ['2023', '2024']), nombre, grupo, es_derivado: true }) as IndicadorMapa;
	const D3 = tasa('edu_ii_2_2_13_rendimiento_escolar_tasa_promocion_total', 'Tasa de promoción en educación primaria común pública', 'Primaria');
	const EDU = [
		tasa('edu_ii_2_2_14_x', 'Tasa de promoción en educación primaria común pública — sexo · mujer', 'Primaria'),
		D3,
		tasa('edu_ii_4_2_14_total_tasa_promocion_total', 'Tasa de promoción en educación media superior general', 'Media superior'),
		tasa('edu_ii_3_2_11_y', 'Tasa de promoción en educación media básica general — grado · primero', 'Media básica'),
		tasa('edu_ii_3_2_10_rendimiento_tasa_promocion', 'Tasa de promoción en educación técnica media básica', 'Media básica')
	];
	it('abre en la tasa de promoción en primaria pública (D3)', () => {
		expect(indicadorInicialDelTema([PERSONAS, ...EDU], 'Educación')?.codigo).toBe(D3.codigo);
		expect(indicadorInicialDelTema([PERSONAS, ...EDU], 'Población')?.codigo).toBe('pob_total');
	});
	it('ofrece los niveles educativos en el orden del sistema; los demás temas no tienen', () => {
		expect(gruposDelTema(EDU, 'Educación')).toEqual(['Primaria', 'Media básica', 'Media superior']);
		expect(gruposDelTema([PERSONAS], 'Población')).toEqual([]);
	});
	it('AC-V37 (#249): un ítem por familia, su total; las aperturas no son ítems de la lista', () => {
		const conFamilias = EDU.map((i) =>
			i.codigo === 'edu_ii_2_2_14_x' ? { ...i, familia: D3.codigo, apertura: [{ dimension: 'Sexo', valor: 'Mujeres' }] } : i
		);
		expect(indicadoresDelGrupo(conFamilias, 'Educación', 'Primaria').map((i) => i.codigo)).toEqual([D3.codigo]);
		expect(indicadoresDelGrupo(EDU, 'Educación', 'Media básica').map((i) => i.codigo)).toEqual(['edu_ii_3_2_11_y', 'edu_ii_3_2_10_rendimiento_tasa_promocion']);
		expect(indicadoresDelGrupo([PERSONAS, DESEMPLEO], 'Población', null)).toEqual([PERSONAS]);
		expect(familiaDe(conFamilias[0])).toBe(D3.codigo);
		expect(familiaDe(D3)).toBe(D3.codigo);
	});
	it('AC-V37/AC-V40 (#249): la lista usa el nombre corto y la línea «unidad · por nivel»; sin organismo', () => {
		expect(etiquetaLista({ ...D3, nombre_corto: 'Promoción en primaria pública' })).toBe('Promoción en primaria pública');
		expect(etiquetaLista(D3)).toBe(D3.nombre);
		expect(detalleLista({ ...D3, unidad: '%' }, CATALOGO)).toBe('% · por departamento');
		const regional = { ...ind('ing', 'Ingresos', ['pais', 'region']), unidad: 'pesos corrientes por mes' } as IndicadorMapa;
		expect(detalleLista(regional, CATALOGO)).toBe('pesos corrientes por mes · por región');
	});
});

describe('«Ver por» (M12.2b, #250)', () => {
	const m = (codigo: string, apertura: [string, string][], familia = 'prom') =>
		({ ...ind(codigo, 'Educación', ['departamento']), familia, apertura: apertura.map(([dimension, valor]) => ({ dimension, valor })) }) as IndicadorMapa;
	const FAM = [
		m('prom', []),
		m('prom_urb', [['Área', 'Urbana']]),
		m('prom_rur', [['Área', 'Rural']]),
		m('prom_muj', [['Sexo', 'Mujeres']]),
		m('prom_var', [['Sexo', 'Varones']])
	];
	const todos = () => true;
	it('AC-V38: un filtro por dimensión, «Todas/Todos» primero, y cada opción dibuja su corte', () => {
		const f = verPor(FAM, FAM[0], todos);
		expect(f.map((x) => x.dimension)).toEqual(['Área', 'Sexo']);
		expect(f[0].opciones.map((o) => [o.etiqueta, o.codigo, o.activo])).toEqual([
			['Todas', 'prom', true], ['Urbana', 'prom_urb', false], ['Rural', 'prom_rur', false]
		]);
		expect(f[1].opciones[0].etiqueta).toBe('Todos');
	});
	it('AC-V38: abrir un corte marca su valor; «Todas» vuelve al total', () => {
		const f = verPor(FAM, FAM[2], todos);
		expect(f[0].opciones.find((o) => o.activo)?.valor).toBe('Rural');
		expect(f[0].opciones[0]).toMatchObject({ codigo: 'prom', reinicia: [] });
	});
	it('AC-V39: una combinación que no existe no se ofrece: elegir sexo con un área elegida vuelve el área a «Todas»', () => {
		const sexo = verPor(FAM, FAM[2], todos)[1];
		expect(sexo.opciones.find((o) => o.valor === 'Mujeres')).toMatchObject({ codigo: 'prom_muj', reinicia: ['Área'] });
	});
	it('AC-V38: solo valores con datos en el nivel y período; una dimensión con un solo valor no se muestra', () => {
		const f = verPor(FAM, FAM[0], (c) => c !== 'prom_var');
		expect(f.map((x) => x.dimension)).toEqual(['Área']);
		// salvo que sea la elegida: desde «Mujeres» se puede volver a «Todos»
		expect(verPor(FAM, FAM[3], (c) => c !== 'prom_var').map((x) => x.dimension)).toEqual(['Área', 'Sexo']);
	});
	it('AC-V39: tres dimensiones; administración y grado con sexo existe, sin administración no', () => {
		const G = [
			m('g', [], 'g'), m('g_pub', [['Administración', 'Pública']], 'g'), m('g_priv', [['Administración', 'Privada']], 'g'),
			m('g_pub_1', [['Administración', 'Pública'], ['Grado', '1.º']], 'g'), m('g_pub_2', [['Administración', 'Pública'], ['Grado', '2.º']], 'g'),
			m('g_pub_1_m', [['Administración', 'Pública'], ['Grado', '1.º'], ['Sexo', 'Mujeres']], 'g'),
			m('g_pub_1_v', [['Administración', 'Pública'], ['Grado', '1.º'], ['Sexo', 'Varones']], 'g')
		];
		const desde = verPor(G, G[3], todos);
		expect(desde.find((x) => x.dimension === 'Sexo')?.opciones.find((o) => o.valor === 'Mujeres')).toMatchObject({ codigo: 'g_pub_1_m', reinicia: [] });
		// elegir «Privada» con «1.º» elegido: no hay privada por grado acá, el grado vuelve a «Todos»
		expect(desde[0].opciones.find((o) => o.valor === 'Privada')).toMatchObject({ codigo: 'g_priv', reinicia: ['Grado'] });
		expect(verPor(G, G[0], todos).find((x) => x.dimension === 'Sexo')).toBeUndefined(); // sexo solo existe con adm. y grado
	});
	it('AC-V39 (revisión): familia con períodos distintos; «Todos» vuelve al corte que existe aunque no tenga datos en este período', () => {
		// como II-3.2.11: el total y «Pública» llegan a 2023; los cortes por sexo son de 2024 (el período actual)
		const P = [
			m('t', [], 't'), m('t_pub', [['Administración', 'Pública']], 't'), m('t_priv', [['Administración', 'Privada']], 't'),
			m('t_m', [['Sexo', 'Mujeres']], 't'), m('t_v', [['Sexo', 'Varones']], 't'),
			m('t_pub_m', [['Administración', 'Pública'], ['Sexo', 'Mujeres']], 't'), m('t_pub_v', [['Administración', 'Pública'], ['Sexo', 'Varones']], 't'),
			m('t_priv_m', [['Administración', 'Privada'], ['Sexo', 'Mujeres']], 't')
		];
		const en2024 = (c: string) => c.includes('_m') || c.includes('_v');
		const sexoDesde = (c: string) => verPor(P, P.find((i) => i.codigo === c), en2024).find((f) => f.dimension === 'Sexo')!;
		expect(sexoDesde('t_m').opciones[0]).toMatchObject({ etiqueta: 'Todos', codigo: 't', reinicia: [] });
		expect(sexoDesde('t_pub_m').opciones[0]).toMatchObject({ codigo: 't_pub', reinicia: [] }); // no vuelve Administración a «Todas»
		// desde «Privada, Mujeres»: «Varones» existe solo sin administración, así que Administración vuelve a «Todas»
		expect(sexoDesde('t_priv_m').opciones.map((o) => o.valor)).toEqual([null, 'Mujeres', 'Varones']);
		expect(sexoDesde('t_priv_m').opciones.find((o) => o.valor === 'Varones')).toMatchObject({ codigo: 't_v', reinicia: ['Administración'] });
	});
	it('sin familia (los demás temas) no hay filtros', () => {
		expect(verPor([PERSONAS], PERSONAS, todos)).toEqual([]);
	});
});

describe('tema Seguridad (F5.9, #313)', () => {
	const del = (codigo: string, unidad: string, familia: string, apertura: IndicadorMapa['apertura'] = []) =>
		({ ...ind(codigo, 'Seguridad', ['pais', 'departamento', 'seccional_policial']), unidad, familia, apertura }) as IndicadorMapa;
	const CANTIDAD = [{ dimension: 'Medida', valor: 'Cantidad' }];
	const HOM = del('crim_homicidios_tasa', POR_100_MIL, 'crim_homicidios_tasa');
	const HOM_N = del('crim_homicidios', 'víctimas', 'crim_homicidios_tasa', CANTIDAD);
	const HUR = del('crim_hurtos_tasa', POR_100_MIL, 'crim_hurtos_tasa');
	const HUR_N = del('crim_hurtos', 'denuncias', 'crim_hurtos_tasa', CANTIDAD);
	const SEG = [HUR_N, HUR, HOM_N, HOM];
	it('AC-C24: abre en la tasa de homicidios, con un ítem por delito', () => {
		expect(TEMAS).toContain('Seguridad');
		expect(TEMAS.indexOf('Pobreza')).toBe(TEMAS.indexOf('Ingresos') + 1); // #437
		expect(INDICADOR_POR_DEFECTO.Seguridad).toBe('crim_homicidios_tasa');
		expect(indicadorInicialDelTema(SEG, 'Seguridad')).toBe(HOM);
		expect(indicadoresDelGrupo(SEG, 'Seguridad', null)).toEqual([HUR, HOM]);
	});
	it('AC-C24 (D8): «Ver por» ofrece Medida: Tasa | Cantidad, desde las dos', () => {
		for (const actual of [HOM, HOM_N]) {
			const f = verPor(SEG, actual, () => true);
			expect(f.map((x) => x.dimension)).toEqual(['Medida']);
			expect(f[0].opciones.map((o) => [o.etiqueta, o.codigo, o.activo])).toEqual([
				['Tasa', HOM.codigo, actual === HOM], ['Cantidad', HOM_N.codigo, actual === HOM_N]
			]);
		}
	});
	it('AC-C14: las tasas, con un decimal; las cantidades, como se publican', () => {
		expect(valorConDecimales(10.7421, POR_100_MIL)).toBe('10,7');
		expect(valorConDecimales(8, POR_100_MIL)).toBe('8,0');
		expect(valorConDecimales(14.93, '%')).toBe('14,93');
		expect(valorConDecimales(null, POR_100_MIL)).toBe('—');
		expect([0, 1, 2].map((n) => unidadDe(n, 'víctimas'))).toEqual(['víctimas', 'víctima', 'víctimas']);
	});
	it('la leyenda dice «0» y no «Hasta 0,0» cuando la primera clase es solo cero', () => {
		expect(etiquetasLeyenda(clasesCuantiles([0, 0, 0, 2.1, 11.5, 20])!)[0]).toBe('0');
	});
	it('AC-C15: la cantidad que reemplaza a una tasa que no se calcula es la del mismo delito', () => {
		expect(cantidadDeLaTasa(HOM, SEG)).toBe(HOM_N);
		expect(cantidadDeLaTasa(HOM_N, SEG)).toBeNull();
		expect(cantidadDeLaTasa(undefined, SEG)).toBeNull();
	});
	it('AC-V45: el panel suma la cantidad del mismo delito y después las tasas de los otros', () => {
		expect(masDelTema(SEG, HOM, () => true)).toEqual([HOM_N, HUR]);
		// donde no hay tasas (menos de 1.000 habitantes), las cantidades de los otros delitos
		expect(masDelTema(SEG, HOM_N, (c) => !c.endsWith('_tasa'))).toEqual([HUR_N]);
	});
});

describe('panel del territorio (M12.3, #251)', () => {
	const t = (codigo: string, extra: Partial<IndicadorMapa> = {}) =>
		({ ...ind(codigo, 'Educación', ['departamento'], ['2023', '2024']), grupo: 'Primaria', unidad: '%', ...extra }) as IndicadorMapa;
	const TOT = t('prom', { nombre_corto: 'Promoción en primaria pública', familia: 'prom', apertura: [] });
	const RUR = t('prom_rur', { familia: 'prom', apertura: [{ dimension: 'Área', valor: 'Rural' }] });
	const MUJ = t('prom_muj', { familia: 'prom', apertura: [{ dimension: 'Sexo', valor: 'Mujeres' }] });
	const PRIV = t('priv', { nombre_corto: 'Promoción en primaria privada', familia: 'priv', apertura: [] });
	const PRIV_M = t('priv_m', { familia: 'priv', apertura: [{ dimension: 'Sexo', valor: 'Mujeres' }] });
	const MAT = t('mat', { nombre_corto: 'Matrícula privada en primaria (%)', familia: 'mat', apertura: [] });
	const OTRO = t('media', { grupo: 'Media básica', familia: 'media', apertura: [] });
	const TODOS = [TOT, RUR, MUJ, PRIV, PRIV_M, MAT, OTRO];
	it('AC-V43: el título es el nombre corto del indicador (ya trae la apertura); sin él, la familia y los valores', () => {
		expect(tituloPanel({ ...RUR, nombre_corto: 'Promoción en primaria pública: rural' }, TODOS)).toBe('Promoción en primaria pública: rural');
		expect(tituloPanel(RUR, TODOS)).toBe('Promoción en primaria pública: rural');
		expect(tituloPanel(MUJ, TODOS)).toBe('Promoción en primaria pública: mujeres'); // nunca «sexo mujeres»
		expect(tituloPanel(TOT, TODOS)).toBe('Promoción en primaria pública');
	});
	it('AC-V44: el cambio escrito, en puntos para porcentajes y en cantidad para conteos', () => {
		expect(cambioRespecto(97.4, 97.2, '%', '2023')).toBe('+0,2 puntos respecto a 2023');
		expect(cambioRespecto(97.0, 97.2, '%', '2023')).toBe('−0,2 puntos respecto a 2023');
		expect(cambioRespecto(100, 113, 'estudiantes', '2023')).toBe('13 menos que en 2023');
		expect(cambioRespecto(100, 100, 'estudiantes', '2023')).toBe('igual que en 2023');
		expect(cambioRespecto(10.02, 10, 'miles de personas', '2023')).toBe('igual que en 2023');
		expect(cambioRespecto(60, 59, '%', '2026-06/2026-08')).toMatch(/^\+1 punto respecto a trimestre móvil/);
		expect(cambioRespecto(3.9, 3.6, '%', '2025-S2')).toBe('+0,3 puntos respecto al segundo semestre de 2025');
		expect(cambioRespecto(3.6, 3.6, '%', '2025-S1')).toBe('igual que en el primer semestre de 2025');
		expect(cambioRespecto(29.2, 21.6, 'miles', '2025-S2')).toBe('7,6 más que en el segundo semestre de 2025');
		expect(cambioRespecto(100, null, 'estudiantes', '2023')).toBeNull();
	});
	it('AC-V45: hasta 3, primero las aperturas de su familia, después otras familias del mismo nivel; nunca otro nivel ni sin valor', () => {
		const todos = () => true;
		expect(masDelTema(TODOS, TOT, todos).map((i) => i.codigo)).toEqual(['prom_rur', 'prom_muj', 'priv']);
		expect(masDelTema(TODOS, RUR, todos).map((i) => i.codigo)).toEqual(['prom', 'prom_muj', 'priv']);
		expect(masDelTema(TODOS, TOT, (c) => c !== 'prom_rur').map((i) => i.codigo)).toEqual(['prom_muj', 'priv', 'mat']);
		expect(masDelTema([TOT, OTRO], TOT, todos)).toEqual([]); // otro nivel educativo: no
		expect(masDelTema([TOT, { ...PRIV, tema: 'Trabajo', grupo: '' } as IndicadorMapa], TOT, todos)).toEqual([]); // otro tema: no
		expect(masDelTema([TOT, { ...PRIV, mapa: false }], TOT, todos)).toEqual([]); // fuera del mapa: no
		expect(masDelTema(TODOS, TOT, todos).some((i) => i.codigo === 'priv_m')).toBe(false); // apertura de otra familia: no
	});
	it('AC-V45 (#345): nunca de otra fuente; los calculados con microdatos no se mezclan con los del INE', () => {
		const ing = (codigo: string, fuente_id: string) =>
			({ ...ind(codigo, 'Ingresos', ['departamento']), familia: codigo, apertura: [], fuente_id }) as IndicadorMapa;
		const HOGAR = ing('ing_hogar_medio_sagu_svl', 'ine_ech_ingresos_series');
		const PC = ing('ing_pc_medio_sagu_svl', 'ine_ech_ingresos_series');
		const HOGAR_CALC = ing('ing_hogar_medio_sagu_svl_calc', 'ine_ech_microdatos');
		const PC_CALC = ing('ing_pc_medio_sagu_svl_calc', 'ine_ech_microdatos');
		const ING = [HOGAR, PC, HOGAR_CALC, PC_CALC];
		expect(masDelTema(ING, HOGAR, () => true)).toEqual([PC]);
		expect(masDelTema(ING, PC_CALC, () => true)).toEqual([HOGAR_CALC]);
	});
	it('R3 (#345): la fila de «Más de» va apilada solo con una unidad larga', () => {
		expect(filaApilada('pesos corrientes por mes')).toBe(true);
		expect(filaApilada('pesos de enero de 2005 por mes')).toBe(true);
		expect(filaApilada('por 100.000 habitantes')).toBe(false);
		expect(filaApilada('miles de personas')).toBe(false);
		expect(filaApilada('%')).toBe(false);
	});
});

describe('F3.9c2a (AC-I32): ingresos calculados con microdatos', () => {
	it('el margen de error al 95 %, en es-UY', () => {
		// AC-PB26: el cálculo guarda todos los decimales; se muestran los que dice su precisión
		expect(valorDeIndicador(18.676035, { unidad: '%', es_calculado: true })).toBe('18,7');
		expect(valorDeIndicador(109986.4, { unidad: 'pesos corrientes por mes', es_calculado: true })).toBe('109.986');
		expect(valorDeIndicador(14.93, { unidad: '%' })).toBe('14,93');
		expect(textoMargen(2197.18)).toBe('± 2.197');
		expect(textoMargen(0.84)).toBe('± 0,8');
		expect(textoMargen(null)).toBeNull();
		expect(textoMargen(undefined)).toBeNull();
	});

	it('la referencia del INE es la misma variante sin «_calc», solo para los calculados', () => {
		expect(codigoReferenciaIne({ codigo: 'ing_hogar_medio_sagu_svl_calc', es_calculado: true })).toBe('ing_hogar_medio_sagu_svl');
		expect(codigoReferenciaIne({ codigo: 'ing_hogar_medio_sagu_svl', es_calculado: false })).toBeNull();
		expect(codigoReferenciaIne({ codigo: 'x_calc' })).toBeNull();
		expect(codigoReferenciaIne(undefined)).toBeNull();
	});
});

describe('AC-C30 y AC-C3 (#307): ids con la versión de geometría del nivel y atribución del MI', () => {
	const cat = [
		{ id: 'seccion', version_geo: 'INE-2023' },
		{ id: 'seccional_policial', version_geo: 'MI-2025' }
	] as NivelCatalogo[];
	it('el id sale de `version_geo` del catálogo, no de un prefijo INE-2023 fijo', () => {
		expect(idTerritorio(cat, 'seccional_policial', '0110')).toBe('MI-2025/seccional_policial/0110');
		expect(idTerritorio(cat, 'seccion', '0110')).toBe('INE-2023/seccion/0110');
	});
	it('la atribución nombra al MI solo con la capa de seccionales', () => {
		expect(atribucionMapa('seccional_policial')).toBe('Límites: INE, unidades geoestadísticas 2023 · Seccionales: Ministerio del Interior');
		expect(atribucionMapa('departamento')).toBe('Límites: INE, unidades geoestadísticas 2023');
	});
});
