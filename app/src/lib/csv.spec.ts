import { describe, expect, it } from 'vitest';
import { COLUMNAS_CSV, csvDeFicha, nombreArchivoCsv } from './csv';
import type { Ficha } from './datos';

const FICHA = {
	id: 'INE-2023/departamento/16',
	nivel: 'departamento',
	codigo: '16',
	nombre: 'San José',
	observaciones: [
		{ indicador: 'pob_total', periodo: '2023', periodo_inicio: '2023-01-01', periodo_fin: '2023-01-01', tipo_periodo: 'censo', valor: 119715, es_estimado: false, captura_id: 'c1' },
		{ indicador: 'viviendas_total', periodo: '2026-07/2026-09', periodo_inicio: '2026-07-01', periodo_fin: '2026-09-30', tipo_periodo: 'trimestre_movil', valor: 52000.5, es_estimado: true, captura_id: 'c1' }
	],
	indicadores: {
		pob_total: { codigo: 'pob_total', nombre: 'Personas', unidad: 'personas' },
		viviendas_total: { codigo: 'viviendas_total', nombre: 'Viviendas', unidad: 'viviendas' }
	},
	capturas: { c1: { id: 'c1', fuente_id: 'f', archivo: 'Unidades, "INE".zip', sha256: 'abc', fecha_proceso: '' } },
	fuentes: { f: { nombre: 'Unidades geoestadísticas', organismo: 'INE' } }
} as unknown as Ficha;

describe('AC-F5 y AC-L27: CSV de la ficha', () => {
	const lineas = csvDeFicha(FICHA).trimEnd().split('\r\n');

	it('tiene exactamente las columnas pedidas', () => {
		expect(lineas[0]).toBe(COLUMNAS_CSV.join(','));
		expect(COLUMNAS_CSV).toEqual([
			'territorio_id', 'nivel', 'codigo', 'nombre', 'indicador', 'periodo', 'periodo_inicio', 'periodo_fin',
			'tipo_periodo', 'valor', 'unidad', 'es_estimado', 'fuente', 'archivo_origen', 'sha256', 'cuadro', 'es_derivado',
			'es_calculado', 'metodo', 'margen_error_95'
		]);
	});

	it('una fila por valor mostrado, con su origen y escapando comillas y comas', () => {
		expect(lineas).toHaveLength(3);
		expect(lineas[1]).toBe(
			'INE-2023/departamento/16,departamento,16,San José,pob_total,2023,2023-01-01,2023-01-01,censo,119715,personas,false,INE · Unidades geoestadísticas,"Unidades, ""INE"".zip",abc,,false,false,,'
		);
		expect(lineas[2]).toContain(',2026-07/2026-09,2026-07-01,2026-09-30,trimestre_movil,52000.5,viviendas,true,'); // AC-L27
		expect(nombreArchivoCsv(FICHA)).toBe('observatorio_departamento_16.csv');
	});
});

describe('AC-I33: los valores calculados con microdatos en el CSV de la ficha', () => {
	it('traen es_calculado, el método y el margen de error; los demás van vacíos', () => {
		const ficha = {
			...FICHA,
			observaciones: [
				FICHA.observaciones[0],
				{ indicador: 'ing_hogar_medio_sagu_svl_calc', periodo: '2025', periodo_inicio: '2025-01-01', periodo_fin: '2025-12-31', tipo_periodo: 'anio', valor: 85000.5, es_estimado: false, captura_id: 'c1', margen_error_95: 2197.18, metodo: 'Media ponderada con W_ANO, Kish' }
			]
		} as unknown as Ficha;
		const [, publicado, calculado] = csvDeFicha(ficha).trim().split('\r\n');
		expect(publicado.endsWith(',false,false,,')).toBe(true);
		// el método lleva comas: va entre comillas
		expect(calculado.endsWith(',false,true,"Media ponderada con W_ANO, Kish",2197.18')).toBe(true);
	});

	it('un margen publicado por la fuente va en su columna, sin método y sin marcar la fila calculada (F6.3b1)', () => {
		const ficha = {
			...FICHA,
			observaciones: [{ ...FICHA.observaciones[0], indicador: 'pobreza_personas', margen_error_95: 0.9 }],
			indicadores: { pobreza_personas: { codigo: 'pobreza_personas', unidad: '%', es_calculado: false } }
		} as unknown as Ficha;
		expect(csvDeFicha(ficha).trimEnd().split('\r\n')[1].endsWith(',false,false,,0.9')).toBe(true);
	});

	it('un indicador con es_calculado marca la fila aunque falte el margen (F3.9c1)', () => {
		const ficha = {
			...FICHA,
			observaciones: [{ ...FICHA.observaciones[0], indicador: 'ing_calc' }],
			indicadores: { ing_calc: { codigo: 'ing_calc', unidad: 'pesos', es_calculado: true } }
		} as unknown as Ficha;
		expect(csvDeFicha(ficha).trimEnd().split('\r\n')[1].endsWith(',false,true,,')).toBe(true);
	});
});

describe('AC-I25: los ingresos en el CSV de la ficha', () => {
	it('cada fila trae tipo y fechas del período y la base de precios en la unidad', async () => {
		const { readFileSync } = await import('node:fs');
		const f = JSON.parse(readFileSync('e2e/fixtures/ficha-region-interior-ingresos.json', 'utf-8')) as Ficha;
		const [cabecera, ...filas] = csvDeFicha(f).trim().split('\r\n').map((l) => l.split(','));
		const col = (n: string) => cabecera.indexOf(n);
		const t3 = filas.find((r) => r[col('indicador')] === 'ing_hogar_medio_sagu_svl' && r[col('periodo')] === '2026-T3')!;
		expect([t3[col('tipo_periodo')], t3[col('periodo_inicio')], t3[col('periodo_fin')]]).toEqual(['trimestre', '2026-07-01', '2026-09-30']);
		expect(t3[col('unidad')]).toBe('pesos corrientes por mes');
		const anual = filas.find((r) => r[col('indicador')] === 'ing_hogar_medio_sagu_svl_ene2005' && r[col('tipo_periodo')] === 'anio')!;
		expect(anual[col('unidad')]).toBe('pesos de enero de 2005 por mes');
		expect([anual[col('periodo_inicio')].slice(5), anual[col('periodo_fin')].slice(5)]).toEqual(['01-01', '12-31']);
	});
});

describe('AC-E31: la educación en el CSV de la ficha', () => {
	it('cada fila trae el cuadro de origen y si es un valor calculado', () => {
		const ficha = {
			...FICHA,
			observaciones: [
				{ indicador: 'edu_ii_2_2_1_total', periodo: '2024', periodo_inicio: '2024-01-01', periodo_fin: '2024-12-31', tipo_periodo: 'anio', valor: 10094, es_estimado: false, captura_id: 'c1' },
				{ indicador: 'edu_tasa', periodo: '2024', periodo_inicio: '2024-01-01', periodo_fin: '2024-12-31', tipo_periodo: 'anio', valor: 97.97, es_estimado: false, captura_id: 'c1' }
			],
			indicadores: {
				edu_ii_2_2_1_total: { codigo: 'edu_ii_2_2_1_total', unidad: 'estudiantes', cuadro: 'II-2.2.1', es_derivado: false },
				edu_tasa: { codigo: 'edu_tasa', unidad: '%', cuadro: 'II-2.2.13', es_derivado: true }
			}
		} as unknown as Ficha;
		const lineas = csvDeFicha(ficha).trimEnd().split('\r\n');
		expect(lineas[1]).toMatch(/,2024,2024-01-01,2024-12-31,anio,10094,estudiantes,false,.*,II-2\.2\.1,false,false,,$/);
		expect(lineas[2]).toMatch(/,97\.97,%,false,.*,II-2\.2\.13,true,false,,$/);
	});
});

describe('AC-C29: los delitos en el CSV de la ficha', () => {
	it('cada fila trae tipo de período, unidad, si es derivado y si es estimado', () => {
		const anio = { periodo: '2025', periodo_inicio: '2025-01-01', periodo_fin: '2025-12-31', tipo_periodo: 'anio', captura_id: 'c1' };
		const ficha = {
			...FICHA,
			observaciones: [
				{ ...anio, indicador: 'crim_hurtos', valor: 353, es_estimado: false },
				{ ...anio, indicador: 'crim_hurtos_tasa', valor: 1327.61, es_estimado: true }
			],
			indicadores: {
				crim_hurtos: { codigo: 'crim_hurtos', unidad: 'denuncias', es_derivado: false },
				crim_hurtos_tasa: { codigo: 'crim_hurtos_tasa', unidad: 'por 100.000 habitantes', es_derivado: true }
			}
		} as unknown as Ficha;
		const [cabecera, ...filas] = csvDeFicha(ficha).trimEnd().split('\r\n').map((l) => l.split(/,(?=(?:[^"]*"[^"]*")*[^"]*$)/));
		const ver = (fila: string[]) => ['indicador', 'tipo_periodo', 'unidad', 'es_derivado', 'es_estimado'].map((c) => fila[cabecera.indexOf(c)]);
		expect(filas.map(ver)).toEqual([
			['crim_hurtos', 'anio', 'denuncias', 'false', 'false'],
			['crim_hurtos_tasa', 'anio', 'por 100.000 habitantes', 'true', 'true']
		]);
	});
});
