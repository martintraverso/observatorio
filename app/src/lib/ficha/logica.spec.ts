import { describe, expect, it } from 'vitest';
import type { Ficha, Observacion } from '../datos';
import {
	ingresosCalculados,
	cita,
	consultaMapa,
	CORTE_SIN_MOTIVO,
	cuadrosEducacion,
	comparableConPais,
	matriculaDelSistema,
	esMatricula,
	rutaLegible,
	cuadroDelFragmento,
	elegirCuadro,
	fragmentoEducacion,
	seriePaisEducacion,
	cuadroConValores,
	opcionesEducacion,
	NIVELES_EDUCATIVOS,
	datosEnPadre,
	datosEnRegion,
	indicadorIngreso,
	INGRESO_POR_DEFECTO,
	serieIngreso,
	decimalesComunes,
	densidad,
	fuentesDeFicha,
	alturaRotulo,
	geometriaDetalle,
	tablaAperturas,
	cambioCuadro,
	indicesEtiquetas,
	aniosEtiqueta,
	anuariosEducacion,
	SEPARACION_ANIOS,
	marcasRedondas,
	notaNoAditiva,
	observacionesDeSeccion,
	ordenSerieEducacion,
	partes,
	puntosSerie,
	SECCIONES_FICHA,
	separarSeries,
	seccionesDeFicha,
	textoEnPadre,
	valoresDelCenso
} from './logica';

const obs = (indicador: string, valor: number) => ({
	indicador,
	periodo: '2023',
	periodo_inicio: '2023-01-01',
	periodo_fin: '2023-01-01',
	tipo_periodo: 'censo' as const,
	valor,
	es_estimado: false,
	captura_id: 'c'
});
const ind = (codigo: string, nombre: string, tema: string) => ({ codigo, nombre, tema, unidad: 'personas' });
const sec = (codigo: string, pob: number) => ({
	id: `INE-2023/seccion/${codigo}`,
	nivel: 'seccion',
	codigo,
	nombre: `Sección ${codigo.slice(2)}`,
	valores: { pob_total: { '2023': pob } }
});

const DEPTO = {
	id: 'INE-2023/departamento/07',
	nivel: 'departamento',
	codigo: '07',
	nombre: 'Flores',
	padres: [],
	contenidos: { seccion: [sec('0701', 20000), sec('0702', 5738)] },
	observaciones: [obs('pob_total', 26271), obs('viviendas_total', 12497)],
	indicadores: {
		pob_total: ind('pob_total', 'Personas', 'Población'),
		viviendas_total: ind('viviendas_total', 'Viviendas', 'Vivienda')
	},
	capturas: {},
	fuentes: { f: { nombre: 'Unidades geoestadísticas Censo 2023', organismo: 'Instituto Nacional de Estadística (INE)' } }
} as unknown as Ficha;

describe('secciones por tema (AC-F7)', () => {
	it('agrupa observaciones por los temas de cada sección', () => {
		const [poblacion, vivienda, trabajo] = SECCIONES_FICHA;
		expect(observacionesDeSeccion(DEPTO, poblacion.temas).map((o) => o.indicador)).toEqual(['pob_total']);
		expect(observacionesDeSeccion(DEPTO, vivienda.temas).map((o) => o.indicador)).toEqual(['viviendas_total']);
		expect(observacionesDeSeccion(DEPTO, trabajo.temas)).toEqual([]);
	});

	it('pone los totales primero', () => {
		const f = {
			...DEPTO,
			observaciones: [obs('pob_hombres', 1), obs('pob_mujeres', 1), obs('pob_total', 2)],
			indicadores: {
				pob_hombres: ind('pob_hombres', 'Hombres', 'Población'),
				pob_mujeres: ind('pob_mujeres', 'Mujeres', 'Población'),
				pob_total: ind('pob_total', 'Personas', 'Población')
			}
		} as unknown as Ficha;
		expect(observacionesDeSeccion(f, ['Población']).map((o) => o.indicador)).toEqual(['pob_total', 'pob_hombres', 'pob_mujeres']);
	});
});

describe('AC-F4: la suma de secciones no es el total del departamento', () => {
	it('explica la diferencia con la razón del INE', () => {
		const nota = notaNoAditiva(DEPTO)!;
		expect(nota).toContain('La suma de las 2 secciones (25.738 personas)');
		expect(nota).toContain('total del departamento (26.271)');
		expect(nota).toContain('diferencia es de 533 (2,0 %)');
		expect(nota).toContain('registros administrativos');
	});

	it('no dice nada si coincide o si no es un departamento', () => {
		const igual = { ...DEPTO, contenidos: { seccion: [sec('0701', 26271)] } } as unknown as Ficha;
		expect(notaNoAditiva(igual)).toBeNull();
		expect(notaNoAditiva({ ...DEPTO, nivel: 'seccion' } as Ficha)).toBeNull();
	});
});

describe('proporción sobre los territorios que lo contienen', () => {
	it('usa valores publicados, del más cercano al más lejano', () => {
		const seg = {
			...DEPTO,
			nivel: 'segmento',
			padres: [
				{ id: 'd', nombre: 'Flores', valores: { pob_total: { '2023': 26271 } } },
				{ id: 's', nombre: 'Sección 01', valores: { pob_total: { '2023': 20000 } } }
			]
		} as unknown as Ficha;
		expect(partes(obs('pob_total', 1000), seg).map((p) => p.texto)).toEqual(['5,0 % de Sección 01', '3,8 % de Flores']);
	});
});

describe('AC-F6: cómo citar', () => {
	it('incluye observatorio, territorio, fuente original, URL y fecha de consulta', () => {
		const texto = cita(DEPTO, 'https://ejemplo.uy/territorio/departamento/07', new Date('2026-11-17T15:00:00Z'));
		expect(texto).toBe(
			'Observatorio Uruguay. «Flores» (departamento, código INE 07). Datos: Instituto Nacional de Estadística (INE), ' +
				'Unidades geoestadísticas Censo 2023. https://ejemplo.uy/territorio/departamento/07. Consultado el 17/11/2026.'
		);
	});
});

describe('enlace al mapa', () => {
	it('usa el nivel del territorio si el mapa lo tiene', () => {
		expect(consultaMapa({ nivel: 'segmento', codigo: '0701001' })).toBe(
			'?indicador=pob_total&nivel=segmento&periodo=2023&territorio=segmento/0701001'
		);
		expect(consultaMapa({ nivel: 'localidad', codigo: '07020' })).toContain('nivel=departamento');
	});
});

describe('F2.8c: series en la ficha (AC-L25)', () => {
	const tm = (indicador: string, fin: string, valor: number | null) => {
		const [a, m] = fin.split('-').map(Number);
		const ini = m > 2 ? `${a}-${String(m - 2).padStart(2, '0')}` : `${a - 1}-${String(m + 10).padStart(2, '0')}`;
		return { ...obs(indicador, valor ?? 0), valor, periodo: `${ini}/${fin}`, periodo_inicio: `${ini}-01`, periodo_fin: `${fin}-28`, tipo_periodo: 'trimestre_movil' as const };
	};
	const ficha = (observaciones: Observacion[]) =>
		({ observaciones, indicadores: { tasa_actividad: { nombre: 'Tasa de actividad', unidad: '%', tema: 'Trabajo' }, pob_total: { nombre: 'Personas', unidad: 'personas', tema: 'Población' } } }) as unknown as Ficha;

	it('separa valores puntuales (Censo) de series (trimestres móviles), en orden de período', () => {
		const f = ficha([tm('tasa_actividad', '2026-09', 69.1), obs('pob_total', 100), tm('tasa_actividad', '2022-02', 63.2)]);
		const { puntuales, series } = separarSeries(observacionesDeSeccion(f, ['Trabajo', 'Población']));
		expect(puntuales.map((o) => o.indicador)).toEqual(['pob_total']);
		expect([...series.keys()]).toEqual(['tasa_actividad']);
		expect(series.get('tasa_actividad')!.map((o) => o.periodo)).toEqual(['2021-12/2022-02', '2026-07/2026-09']);
	});

	it('la línea del país empieza en el primer informe que lo publica (sin sumar territorios)', () => {
		const territorio = [tm('tasa_actividad', '2022-02', 63.2), tm('tasa_actividad', '2025-02', 64.0), tm('tasa_actividad', '2026-09', 69.1)];
		const pais = ficha([tm('tasa_actividad', '2025-02', 64.5), tm('tasa_actividad', '2026-09', 64.1)]);
		const s = puntosSerie(territorio, pais, 'tasa_actividad');
		expect(s.territorio.map((p) => p.valor)).toEqual([63.2, 64.0, 69.1]);
		expect(s.pais.map((p) => [p.periodo, p.valor])).toEqual([
			['2024-12/2025-02', 64.5],
			['2026-07/2026-09', 64.1]
		]);
		expect(s.periodos).toHaveLength(3); // eje: los períodos del territorio
		expect(puntosSerie(territorio, null, 'tasa_actividad').pais).toEqual([]);
		// un período del país que el territorio no tiene no se dibuja ni se cuenta
		const conOtro = ficha([...pais.observaciones, tm('tasa_actividad', '2023-05', 60.0)]);
		expect(puntosSerie(territorio, conOtro, 'tasa_actividad').pais).toHaveLength(2);
	});
});

describe('fuentesDeFicha (AC-V18)', () => {
	const cap = (id: string, fuente_id: string, fecha_proceso: string, archivo = `${id}.html`) => ({ id, fuente_id, archivo, sha256: 'x'.repeat(64), fecha_proceso });
	const fuente = (nombre: string) => ({ nombre, organismo: 'INE', licencia: 'L', pagina: '', url_descarga: '' });

	it('una entrada por fuente, con sus capturas de la más reciente a la más vieja', () => {
		const g = fuentesDeFicha({
			capturas: {
				a: cap('a', 'ech', '2026-01-10'),
				b: cap('b', 'censo', '2025-05-01'),
				c: cap('c', 'ech', '2026-03-10'),
				d: cap('d', 'ech', '2026-02-10')
			},
			fuentes: { ech: fuente('ECH'), censo: fuente('Censo') }
		});
		expect(g.map((x) => [x.id, x.capturas.length])).toEqual([['ech', 3], ['censo', 1]]);
		expect(g[0].capturas.map((c) => c.id)).toEqual(['c', 'd', 'a']);
		expect(g[0].ultima.id).toBe('c');
		expect(g[1].fuente?.nombre).toBe('Censo');
	});

	it('sin capturas, sin entradas', () => {
		expect(fuentesDeFicha({ capturas: {}, fuentes: {} })).toEqual([]);
	});
});

describe('series de ingresos (AC-I21)', () => {
	it('por defecto, la variante titular del INE', () => {
		expect(indicadorIngreso(INGRESO_POR_DEFECTO)).toBe('ing_hogar_medio_sagu_svl');
	});
	it('cada combinación da su indicador; a precios de enero de 2005 solo sin aguinaldo ni valor locativo', () => {
		expect(indicadorIngreso({ ...INGRESO_POR_DEFECTO, medida: 'pc', aguinaldo: true, valorLocativo: true })).toBe('ing_pc_medio_cagu_cvl');
		expect(indicadorIngreso({ ...INGRESO_POR_DEFECTO, base: 'ene2005', aguinaldo: true })).toBe('ing_hogar_medio_sagu_svl_ene2005');
	});
	it('trimestres o totales anuales', () => {
		const o = (periodo: string, tipo: 'trimestre' | 'anio') => ({ ...obs('ing_hogar_medio_sagu_svl', 1), periodo, tipo_periodo: tipo });
		const series = new Map([['ing_hogar_medio_sagu_svl', [o('2025-T4', 'trimestre'), o('2025', 'anio')]]]) as never;
		expect(serieIngreso(series, INGRESO_POR_DEFECTO).map((x) => x.periodo)).toEqual(['2025-T4']);
		expect(serieIngreso(series, { ...INGRESO_POR_DEFECTO, frecuencia: 'anio' }).map((x) => x.periodo)).toEqual(['2025']);
	});
});

describe('datosEnRegion (AC-I22)', () => {
	const indicadores = {
		tasa_actividad: { codigo: 'tasa_actividad', nombre: 'Tasa de actividad', tema: 'Trabajo', unidad: '%' }
	} as never;
	const region = { id: 'INE-2023/region/interior', nivel: 'region' as const, codigo: 'interior', nombre: 'Interior del país', temas: ['Ingresos'] };
	const depto = { padres: [], indicadores, region, observaciones: [{ ...obs('tasa_actividad', 60) }] };

	it('un departamento del Interior con trabajo propio: los ingresos están en la región', () => {
		const r = datosEnRegion(depto as never, ['Trabajo', 'Ingresos']);
		expect(r?.region.nombre).toBe('Interior del país');
		expect(r?.temas).toEqual(['Ingresos']);
	});

	it('sin región, o sin datos del tema en la región, nada', () => {
		expect(datosEnRegion({ ...depto, region: undefined } as never, ['Ingresos'])).toBeNull();
		expect(datosEnRegion({ ...depto, region: { ...region, temas: [] } } as never, ['Ingresos'])).toBeNull();
	});

	it('si un nivel que la contiene ya tiene el tema, no se repite', () => {
		const padres = [{ id: 'INE-2023/departamento/01', nivel: 'departamento', codigo: '01', nombre: 'Montevideo', valores: { ing_x: { '2026-T3': 1 } } }];
		const ind = { ...(indicadores as object), ing_x: { codigo: 'ing_x', nombre: 'Ingreso', tema: 'Ingresos', unidad: 'pesos' } };
		expect(datosEnRegion({ ...depto, padres, indicadores: ind } as never, ['Ingresos'])).toBeNull();
	});
});

describe('datosEnRegion (AC-I22)', () => {
	it('#222: la educación propia que todavía no llegó (`educacion: true`) no manda a la región', () => {
		const f = {
			observaciones: [],
			indicadores: {},
			padres: [],
			region: { id: 'INE-2023/region/interior', nivel: 'region', codigo: 'interior', nombre: 'Interior del país', temas: ['Educación', 'Ingresos'] }
		} as never;
		expect(datosEnRegion(f, ['Educación'])?.temas).toEqual(['Educación']);
		expect(datosEnRegion({ ...(f as object), educacion: true } as never, ['Educación'])).toBeNull();
	});
});

describe('Seguridad en los otros niveles (#414)', () => {
	const CENSO = 'ine_unidades_geoestadisticas_2023';
	const indicadores = {
		pob_total: { codigo: 'pob_total', tema: 'Población', fuente_id: CENSO },
		ing_pc: { codigo: 'ing_pc', tema: 'Ingresos', fuente_id: 'ine_ech_ingresos_series' },
		crim_hurtos: { codigo: 'crim_hurtos', tema: 'Seguridad', fuente_id: 'mi_delitos' }
	} as never;
	const padre = (valores: object) => ({ nivel: 'departamento', codigo: '07', nombre: 'Flores', valores }) as never;
	const ids = (f: object) => seccionesDeFicha({ indicadores, observaciones: [], padres: [], ...f } as never).map((s) => s.id);

	it('la sección va solo si hay datos de delitos en la ficha o en un nivel que la contiene', () => {
		expect(ids({ padres: [padre({ pob_total: { '2023': 1 } })] })).toEqual(['poblacion', 'vivienda', 'trabajo', 'educacion']);
		expect(ids({ padres: [padre({ crim_hurtos: { '2025': 1 } })] })).toContain('seguridad');
		expect(ids({ observaciones: [{ indicador: 'crim_hurtos', periodo: '2025' }] })).toContain('seguridad');
	});

	it('#485: Pobreza va después de Trabajo e ingresos y solo si hay datos en la ficha, en un nivel que la contiene o en el Interior', () => {
		const region = (temas: string[]) => ({ region: { id: 'r', nivel: 'region', codigo: 'interior', nombre: 'Interior', temas } });
		expect(ids(region(['Ingresos']))).not.toContain('pobreza');
		expect(ids(region(['Pobreza']))).toEqual(['poblacion', 'vivienda', 'trabajo', 'pobreza', 'educacion']);
	});

	it('AC-C32: de los niveles que la contienen, solo los valores del Censo', () => {
		const valores = { pob_total: { '2023': 26271 }, ing_pc: { '2023': 40000 }, crim_hurtos: { '2023': 353, '2025': 300 } };
		expect(valoresDelCenso(padre(valores), indicadores)).toEqual([['pob_total', 26271]]);
		expect(valoresDelCenso(padre({ pob_total: { '2011': 25050 } }), indicadores)).toEqual([]);
	});
});

describe('datosEnPadre (AC-V24)', () => {
	const res = (nivel: string, codigo: string, nombre: string, valores: Record<string, Record<string, number>>) =>
		({ id: `INE-2023/${nivel}/${codigo}`, nivel, codigo, nombre, valores }) as never;
	const indicadores = {
		pob_total: { codigo: 'pob_total', nombre: 'Personas', tema: 'Población', unidad: 'personas' },
		tasa_actividad: { codigo: 'tasa_actividad', nombre: 'Tasa de actividad', tema: 'Trabajo', unidad: '%' }
	} as never;
	const padres = [
		res('departamento', '16', 'San José', { pob_total: { '2023': 1 }, tasa_actividad: { '2026-07/2026-09': 60 } }),
		res('seccion', '1601', 'Sección 01', { pob_total: { '2023': 1 } })
	];

	it('el nivel más cercano que tiene datos del tema', () => {
		const r = datosEnPadre({ padres, indicadores }, ['Trabajo', 'Ingresos']);
		expect(r?.padre.nombre).toBe('San José');
		expect(r?.temas).toEqual(['Trabajo']);
		expect(datosEnPadre({ padres, indicadores }, ['Población'])?.padre.nivel).toBe('seccion');
	});

	it('null si ningún nivel que la contiene tiene datos', () => {
		expect(datosEnPadre({ padres, indicadores }, ['Educación'])).toBeNull();
		expect(datosEnPadre({ padres: [], indicadores }, ['Trabajo'])).toBeNull();
	});

	it('#227: la educación del padre va aparte; su aviso `educacion` alcanza', () => {
		const conEdu = [{ ...(padres[0] as object), educacion: true }, padres[1]] as never;
		const r = datosEnPadre({ padres: conEdu, indicadores }, ['Educación']);
		expect(r?.padre.nombre).toBe('San José');
		expect(r?.temas).toEqual(['Educación']);
	});
});

describe('ejes de los gráficos de series (AC-V20)', () => {
	it('marcas redondas (1, 2, 2,5 o 5 × 10ⁿ) que cubren el rango', () => {
		const m = marcasRedondas(52.2, 65.7);
		expect(m).toEqual([50, 55, 60, 65, 70]);
		for (const [min, max] of [[0.3, 0.9], [12, 980], [3.1, 3.4], [1200, 1450], [52.2, 65.7]] as const) {
			const t = marcasRedondas(min, max);
			expect(t[0]).toBeLessThanOrEqual(min);
			expect(t.at(-1)).toBeGreaterThanOrEqual(max);
			expect(t.length).toBeGreaterThanOrEqual(3);
			expect(t.length).toBeLessThanOrEqual(7);
			const paso = t[1] - t[0];
			const mantisa = paso / 10 ** Math.floor(Math.log10(paso));
			expect([1, 2, 2.5, 5]).toContain(Number(mantisa.toFixed(6)));
		}
		expect(marcasRedondas(5, 5).length).toBeGreaterThanOrEqual(2); // rango vacío: igual hay eje
		expect(marcasRedondas(NaN, 3)).toEqual([0, 1]); // sin valores válidos no se cuelga
		// #362: los conteos, con marcas enteras y nunca bajo 0
		expect(marcasRedondas(8, 10, true)).toEqual([8, 9, 10]);
		expect(marcasRedondas(2, 2, true)).toEqual([1, 2, 3]);
		expect(marcasRedondas(0, 0, true)).toEqual([0, 1]);
		for (const max of [1, 3, 7, 11, 13, 56, 2145]) {
			const t = marcasRedondas(0, max, true);
			expect(t.every(Number.isInteger) && t.at(-1)! >= max && t.length <= 7).toBe(true);
		}
	});

	it('al menos 4 etiquetas en el eje x, la primera y la última incluidas', () => {
		expect(indicesEtiquetas(57, 5)).toEqual([0, 14, 28, 42, 56]);
		expect(indicesEtiquetas(3, 5)).toEqual([0, 1, 2]);
		expect(indicesEtiquetas(1, 5)).toEqual([0]);
	});

	it('los mismos decimales para el territorio y el país', () => {
		expect(decimalesComunes([60, 64.1])).toBe(1);
		expect(decimalesComunes([60, 61])).toBe(0);
		expect(decimalesComunes([1.25, 3])).toBe(2);
	});
});

describe('densidad (AC-V27)', () => {
	it('personas ÷ km², sin inventar si falta un dato', () => {
		expect(densidad(26271, 5144)).toBeCloseTo(5.107, 3);
		expect(densidad(null, 5144)).toBeNull();
		expect(densidad(26271, null)).toBeNull();
		expect(densidad(26271, 0)).toBeNull();
	});
});

describe('F4.7b1: educación en la ficha (AC-E27, AC-E28, AC-E29)', () => {
	const ind = (codigo: string, cuadro: string, columna: string, extra: Record<string, unknown> = {}) => ({
		codigo,
		nombre: `Estudiantes matriculados en educación primaria común según departamento: ${columna}`,
		unidad: 'estudiantes',
		tema: 'Educación',
		columna_origen: `Cuadro ${cuadro} · ${columna}`,
		fuente_id: 'mec_anuario_educacion',
		nota: 'Fuente: DIEE.',
		cuadro,
		...extra
	});
	const o = (indicador: string, periodo: string, valor: number, captura = 'c24') =>
		({ indicador, periodo, valor, captura_id: captura, tipo_periodo: 'anio', es_estimado: false }) as never;
	const f = {
		capturas: { c24: { archivo: 'mec_anuario/2024.xlsx' }, c23: { archivo: 'mec_anuario/2023.xlsx' } },
		indicadores: {
			a_total: ind('a_total', 'II-2.2.1', 'TOTAL'),
			a_pub: ind('a_pub', 'II-2.2.1', 'FORMA DE ADMINISTRACIÓN/PÚBLICA/TOTAL'),
			b_prom: ind('b_prom', 'II-2.2.13', 'RENDIMIENTO ESCOLAR/PROMOVIDOS/TOTAL'),
			edu_ii_2_2_13_rendimiento_escolar_tasa_promocion_total: ind('edu_ii_2_2_13_rendimiento_escolar_tasa_promocion_total', 'II-2.2.13', '', {
				nombre: 'Tasa de promoción (II-2.2.13): total',
				columna_origen: 'Cuadro II-2.2.13 (calculado)',
				unidad: '%',
				es_derivado: true
			}),
			c_doc: ind('c_doc', 'II-2.3.1', 'TOTAL', { unidad: 'docentes' }),
			pob: { codigo: 'pob', nombre: 'Personas', unidad: 'personas', tema: 'Población', columna_origen: '', fuente_id: 'ine', nota: '' }
		},
		observaciones: [o('a_total', '2023', 90, 'c23'), o('a_total', '2024', 100), o('a_pub', '2024', 70), o('b_prom', '2024', 80), o('edu_ii_2_2_13_rendimiento_escolar_tasa_promocion_total', '2024', 95.5), o('c_doc', '2024', 7), o('pob', '2023', 1)]
	} as never;

	it('agrupa por nivel educativo, grupo y cuadro, con el total del último año y las aperturas plegadas', () => {
		const r = cuadrosEducacion(f);
		expect(r.map((n) => n.nivel)).toEqual(['Primaria']);
		expect(r[0].grupos.map((g) => g.grupo)).toEqual(['Estudiantes', 'Docentes']);
		const [matricula, rendimiento] = r[0].grupos[0].cuadros;
		expect(matricula.cuadro).toBe('II-2.2.1');
		expect(matricula.titulo).toBe('Estudiantes matriculados en educación primaria común');
		expect(matricula.anio).toBe('2024');
		expect(matricula.principal?.observacion.valor).toBe(100);
		expect(matricula.aperturas.map((a) => a.etiqueta)).toEqual(['Forma de administración · Pública · Total']);
		expect(matricula.nota).toBe('Fuente: DIEE.');
		// AC-E29: la fuente con el año del anuario y el cuadro
		expect(matricula.fuente).toBe('Fuente: MEC, Anuario Estadístico de Educación 2024, cuadro II-2.2.1');
		// en rendimiento, el resumen es la tasa calculada, marcada como tal
		expect(rendimiento.principal?.observacion.valor).toBe(95.5);
		expect(rendimiento.principal?.calculado).toBe(true);
		expect(rendimiento.principal?.unidad).toBe('%');
	});

	it('#381: un indicador con en_seccion false no aparece en la sección', () => {
		const g = {
			capturas: { c24: { archivo: 'mec_anuario/2024.xlsx' } },
			indicadores: {
				t: ind('t', 'II-2.2.17', 'TOTAL'),
				m: ind('m', 'II-2.2.17', 'PÚBLICA/SEXO/M', { en_seccion: false, aviso_seccion: 'No se muestra la columna «M».' }),
				solo: ind('solo', 'II-2.2.18', 'TOTAL', { en_seccion: false })
			},
			observaciones: [o('t', '2024', 100), o('m', '2024', 6560), o('solo', '2024', 5)]
		} as never;
		const cs = cuadrosEducacion(g).flatMap((n) => n.grupos.flatMap((x) => x.cuadros));
		expect(cs.map((c) => c.cuadro)).toEqual(['II-2.2.17']);
		expect(cs[0].aperturas).toEqual([]);
		expect(cs[0].nota).toBe('Fuente: DIEE. No se muestra la columna «M».');
	});

	it('la apertura se lee sin mayúsculas sostenidas ni barras, sin cambiar sus palabras', () => {
		expect(rutaLegible('FORMA DE ADMINISTRACIÓN/PRIVADA/SEXO/M')).toBe('Forma de administración · Privada · Sexo · M');
		expect(rutaLegible('TIPO DE CURSO/Articulación/RENDIMIENTO/Promovido')).toBe('Tipo de curso · Articulación · Rendimiento · Promovido');
	});

	it('el resumen es solo el total: la tasa total aunque haya tasas de subconjuntos, o el total de una dimensión', () => {
		const tasa = (codigo: string, prom: string) =>
			ind(codigo, 'II-4.2.14', '', { nombre: 'Tasa de promoción (II-4.2.14): x', unidad: '%', es_derivado: true, formula: `${prom} / (${prom} + n) × 100` });
		const g = {
			capturas: { c24: { archivo: 'mec_anuario/2024.xlsx' } },
			indicadores: {
				p_priv: ind('p_priv', 'II-4.2.14', 'FORMA DE ADMINISTRACIÓN/PRIVADA/RENDIMIENTO/Promovido/SEXO/Mujer'),
				p_tot: ind('p_tot', 'II-4.2.14', 'TOTAL/RENDIMIENTO/Promovido/TOTAL'),
				edu_ii_4_2_14_forma_de_administracion_privada_tasa_promocion_total: tasa('edu_ii_4_2_14_forma_de_administracion_privada_tasa_promocion_total', 'p_priv'),
				edu_ii_4_2_14_total_tasa_promocion_total: tasa('edu_ii_4_2_14_total_tasa_promocion_total', 'p_tot'),
				centros_pub: ind('centros_pub', 'II-2.1.1', 'FORMA DE ADMINISTRACIÓN/PÚBLICA', { unidad: 'establecimientos' }),
				centros_tot: ind('centros_tot', 'II-2.1.1', 'FORMA DE ADMINISTRACIÓN/TOTAL', { unidad: 'establecimientos' })
			},
			observaciones: [
				o('edu_ii_4_2_14_forma_de_administracion_privada_tasa_promocion_total', '2024', 100),
				o('edu_ii_4_2_14_total_tasa_promocion_total', '2024', 86.7),
				o('centros_pub', '2024', 30),
				o('centros_tot', '2024', 37)
			]
		} as never;
		const cs = cuadrosEducacion(g).flatMap((n) => n.grupos.flatMap((x) => x.cuadros));
		const rend = cs.find((c) => c.cuadro === 'II-4.2.14')!;
		expect(rend.principal?.observacion.valor).toBe(86.7); // no la privada (100 %)
		expect(rend.principal?.etiqueta).toBe('Tasa de promoción (total)');
		// cada tasa se nombra con la apertura de su «promovidos», con la ortografía del archivo: no se repiten
		expect(rend.aperturas.map((a) => a.etiqueta)).toEqual(['Tasa de promoción · Forma de administración · Privada · Sexo · Mujer']);
		const centros = cs.find((c) => c.cuadro === 'II-2.1.1')!;
		expect(centros.principal?.observacion.valor).toBe(37); // el total publicado de su única dimensión
		expect(centros.principal?.etiqueta).toBe('Forma de administración · Total');
	});

	it('F4.7b2 (AC-E30): la serie del resumen se corta en dos tramos cuando cambia de concepto, con la nota', () => {
		const MOTIVO = 'hasta 2022 el total no incluye privados; desde 2023 sí';
		const h = {
			capturas: { c24: { archivo: 'mec_anuario/2024.xlsx' } },
			indicadores: {
				sin_priv: ind('sin_priv', 'II-3.1.1', 'TOTAL', { unidad: 'establecimientos', corte: MOTIVO }),
				con_priv: ind('con_priv', 'II-3.1.1', 'TOTAL', { unidad: 'establecimientos', corte: '' }),
				viejo: ind('viejo', 'II-2.1.1', 'TOTAL', { unidad: 'establecimientos' }),
				nuevo: ind('nuevo', 'II-2.1.1', 'TOTAL', { unidad: 'establecimientos' })
			},
			observaciones: [
				o('sin_priv', '2021', 10), o('sin_priv', '2022', 11), o('con_priv', '2023', 15), o('con_priv', '2024', 16),
				o('viejo', '2022', 30), o('nuevo', '2023', 31), o('nuevo', '2024', 32)
			]
		} as never;
		const cs = cuadrosEducacion(h).flatMap((n) => n.grupos.flatMap((x) => x.cuadros));
		const media = cs.find((c) => c.cuadro === 'II-3.1.1')!;
		expect(media.tramos.map((t) => t.map((p) => `${p.anio}:${p.valor}`))).toEqual([['2021:10', '2022:11'], ['2023:15', '2024:16']]);
		expect(media.cortes).toEqual([MOTIVO]);
		// otro id sin motivo en el registro (p. ej. una tasa calculada de otras columnas): también se corta, con el aviso
		// general; no se supone que mida lo mismo (II-4.2.14: hasta 2023 solo pública, en 2024 pública y privada)
		const prim = cs.find((c) => c.cuadro === 'II-2.1.1')!;
		expect(prim.tramos.map((t) => t.map((p) => p.valor))).toEqual([[30], [31, 32]]);
		expect(prim.cortes).toEqual([CORTE_SIN_MOTIVO]);
	});

	const M = { izq: 2, der: 2, arriba: 0, abajo: 0 };
	it('AC-V50 (#278): el gráfico del detalle ubica cada punto por año, no une la línea sobre un año sin dato y cada tramo es una serie', () => {
		const g = geometriaDetalle([[{ anio: '2020', valor: 1 }, { anio: '2022', valor: 2 }, { anio: '2023', valor: 3 }], [{ anio: '2024', valor: 4 }]], 104, 20, M);
		expect(g.series.map((t) => [t.tramo, t.puntos.map((p) => p.anio)])).toEqual([
			[0, ['2020']],
			[0, ['2022', '2023']],
			[1, ['2024']]
		]);
		// x por año: 2020 en 2, 2024 en 102, 2022 a mitad de camino
		expect(g.series.flatMap((t) => t.puntos.map((p) => p.cx))).toEqual([2, 52, 77, 102]);
	});
	it('AC-V50 (revisión de #278): el año anterior de una apertura es el de su mismo indicador, aunque otra tenga la misma etiqueta', () => {
		const v = (indicador: string, valor: number) =>
			({ observacion: { indicador, valor } as Observacion, etiqueta: 'Tasa de promoción (total)', unidad: '%', calculado: true });
		const t = tablaAperturas([v('t__primero', 100), v('t__segundo', 97)], [v('t__segundo', 95.89), v('t__primero', 98.96), v('t__tercero', 90)]);
		expect(t.map((f) => [f.indicador, f.anterior, f.ultimo])).toEqual([
			['t__primero', 98.96, 100],
			['t__segundo', 95.89, 97]
		]);
		expect(tablaAperturas([v('t__cuarto', 99)], [v('t__primero', 98)])[0].anterior).toBeNull(); // sin su año anterior
	});
	it('AC-V48 (#279): el cambio contra el año anterior en palabras, con la flecha aparte', () => {
		expect(cambioCuadro(2112, { anio: '2023', valor: 2125 }, 'estudiantes')).toEqual({ flecha: '▼', texto: '13 menos que en 2023' });
		expect(cambioCuadro(16.7, { anio: '2023', valor: 15.8 }, '%')).toEqual({ flecha: '▲', texto: '0,9 puntos más que en 2023' });
		expect(cambioCuadro(16, { anio: '2023', valor: 15 }, '%')).toEqual({ flecha: '▲', texto: '1 punto más que en 2023' });
		expect(cambioCuadro(10, { anio: '2023', valor: 10 }, 'establecimientos')).toEqual({ flecha: '', texto: 'sin cambios desde 2023' });
		expect(cambioCuadro(10, null, 'establecimientos')).toEqual({ flecha: '', texto: 'primer año con datos' });
		// revisión: el último año empieza otro concepto (AC-E30): hay años anteriores, pero no comparables
		expect(cambioCuadro(10, null, 'establecimientos', true)).toEqual({ flecha: '', texto: 'sin año anterior comparable (cambió la definición)' });
	});
	it('AC-V50/AC-V20: marcas redondas en y, al menos 4 años en x y aviso si el eje no empieza en 0', () => {
		const serie = ['2018', '2019', '2020', '2021', '2022', '2023', '2024'].map((anio, i) => ({ anio, valor: 96.2 + i * 0.4 }));
		const g = geometriaDetalle([serie], 300, 160, { izq: 40, der: 10, arriba: 10, abajo: 24 });
		expect(g.marcasY.map((m) => m.valor).every((v) => Number.isInteger(v * 2))).toBe(true);
		expect(g.marcasY.length).toBeLessThanOrEqual(6);
		expect(g.etiquetasX.length).toBeGreaterThanOrEqual(4);
		expect(g.etiquetasX[0].anio).toBe('2018');
		expect(g.etiquetasX.at(-1)!.anio).toBe('2024');
		expect(g.empiezaEnCero).toBe(false);
		expect(geometriaDetalle([[{ anio: '2023', valor: 0 }, { anio: '2024', valor: 8 }]], 300, 160, M).empiezaEnCero).toBe(true);
		// F4.9d2 (#459): 2017–2024 en el celular, etiquetas parejas que no se pisan; en escritorio, los ocho años
		const ocho = ['2017', '2018', '2019', '2020', '2021', '2022', '2023', '2024'].map((anio, i) => ({ anio, valor: 95 + i }));
		const movil = geometriaDetalle([ocho], 310, 220, { izq: 56, der: 28, arriba: 26, abajo: 30 }).etiquetasX;
		expect(movil.map((e) => e.anio)).toEqual(['2018', '2020', '2022', '2024']);
		expect(Math.min(...movil.slice(1).map((e, i) => e.x - movil[i].x))).toBeGreaterThanOrEqual(SEPARACION_ANIOS);
		expect(geometriaDetalle([ocho], 1100, 320, { izq: 56, der: 28, arriba: 26, abajo: 30 }).etiquetasX).toHaveLength(8);
		expect(aniosEtiqueta(2023, 2024, 300)).toEqual([2023, 2024]);
		expect(aniosEtiqueta(2024, 2024, 300)).toEqual([2024]);
		// con huecos el eje sigue siendo por año (2018 sin dato lleva etiqueta igual); la serie nacional 2002–2024 en el celular
		expect(aniosEtiqueta(2017, 2024, 1000)).toEqual([2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024]);
		const nacional = aniosEtiqueta(2002, 2024, 310);
		expect(nacional.at(-1)).toBe(2024);
		expect(nacional.length).toBeGreaterThanOrEqual(4);
		expect((310 * (nacional[1] - nacional[0])) / 22).toBeGreaterThanOrEqual(SEPARACION_ANIOS);
	});
	it('F4.9d2 (#459, AC-V51): los anuarios de la sección salen de sus capturas, no de los cuadros ya pedidos', () => {
		const c = (archivo: string, fuente_id = 'mec_anuario_educacion') => ({ fuente_id, archivo });
		expect(anuariosEducacion({ a: c('mec_anuario/2024.xlsx'), b: c('mec_anuario/2017.rar'), d: c('mec_anuario/2020.xlsx'),
			e: c('mec_anuario/2024.xlsx'), f: c('ine_2023/censo.zip', 'ine_unidades_geoestadisticas_2023') })).toEqual(['2017', '2020', '2024']);
		expect(anuariosEducacion({})).toEqual([]);
	});

	it('F4.7b3: la serie nacional de matrícula empieza por el total del sistema, después los niveles, cada apertura tras lo que abre', () => {
		const i = (ruta: string) => ({ columna_origen: `Hoja MATRÍCULA DEL SISTEMA · ${ruta}` });
		const ind = {
			cenfores: i('CENFORES - INAU'),
			total: i('TOTAL SISTEMA'),
			prim_pub: i('Total Educación Primaria/Común Pública'),
			prim: i('Total Educación Primaria'),
			ini: i('Total Edu. en la Primera Infancia e Inicial')
		};
		expect(ordenSerieEducacion(Object.keys(ind), ind)).toEqual(['total', 'ini', 'prim', 'prim_pub', 'cenfores']);
	});

	it('las siglas quedan en mayúsculas', () => {
		expect(rutaLegible('DGES/TOTAL')).toBe('DGES · Total');
	});

	it('AC-E28: las fichas más chicas dicen «Educación: datos por departamento»', () => {
		expect(textoEnPadre(['Educación'], 'departamento')).toBe('Educación: datos por departamento');
		expect(textoEnPadre(['Trabajo'], 'departamento')).toBe('Trabajo: se publica por departamento');
	});

	it('AC-C27: Seguridad dice los tres niveles donde hay datos', () => {
		expect(textoEnPadre(['Seguridad'], 'departamento')).toBe('Seguridad: datos por departamento, seccional policial y barrio');
	});
});

describe('M14.4a (#371, AC-V54): opciones de «Nivel» y «Cuadro»', () => {
	const cuadro = (codigo: string, extra: Record<string, unknown> = {}) =>
		({ cuadro: codigo, principal: null, tramos: [], tabla: [], tituloCorto: codigo, ...extra }) as never;
	const conValor = cuadro('II-2.2.1', { tramos: [[{ anio: '2024', valor: 1, indicador: 'a' }]] });
	const soloApertura = cuadro('II-2.2.5', { tabla: [{ indicador: 'b', etiqueta: 'b', unidad: '', calculado: false, anterior: null, ultimo: 3 }] });
	const vacio = cuadro('II-2.3.1', { tabla: [{ indicador: 'c', etiqueta: 'c', unidad: '', calculado: false, anterior: null, ultimo: null }] });
	const niveles = [
		{ nivel: 'Primaria', grupos: [{ grupo: 'Estudiantes', cuadros: [conValor, soloApertura] }, { grupo: 'Docentes', cuadros: [vacio] }] },
		{ nivel: 'Media básica', grupos: [{ grupo: 'Centros', cuadros: [vacio] }] }
	];

	it('un cuadro sin ningún valor no se ofrece (R1), ni su grupo ni su nivel si quedan vacíos', () => {
		expect([conValor, soloApertura, vacio].map(cuadroConValores)).toEqual([true, true, false]);
		const r = opcionesEducacion(niveles);
		expect(r.map((n) => n.nivel)).toEqual(['Primaria']);
		expect(r[0].grupos.map((g) => g.grupo)).toEqual(['Estudiantes']);
		expect(r[0].grupos[0].cuadros.map((c) => c.cuadro)).toEqual(['II-2.2.1', 'II-2.2.5']);
	});

	it('cada capítulo del anuario (II-1 a II-8) tiene nombre: nunca «Nivel 5»', () => {
		expect(Object.keys(NIVELES_EDUCATIVOS)).toEqual(['1', '2', '3', '4', '5', '6', '7', '8']);
		expect(Object.values(NIVELES_EDUCATIVOS).every((n) => !/^Nivel \d/.test(n) && n.length <= 48)).toBe(true);
	});

	it('conserva el orden del anuario de niveles, grupos y cuadros', () => {
		const media = { nivel: 'Media básica', grupos: [{ grupo: 'Centros', cuadros: [cuadro('II-3.1.1', { tramos: [[{ anio: '2024', valor: 2, indicador: 'm' }]] })] }] };
		const r = opcionesEducacion([niveles[0], media]);
		expect(r.map((n) => n.nivel)).toEqual(['Primaria', 'Media básica']);
		expect(r.flatMap((n) => n.grupos.flatMap((g) => g.cuadros.map((c) => c.cuadro)))).toEqual(['II-2.2.1', 'II-2.2.5', 'II-3.1.1']);
	});
});

describe('F3.9c2b (AC-I32): ingresos calculados con microdatos en la ficha', () => {
	const obs = (indicador: string, periodo: string, valor: number, extra = {}) =>
		({ indicador, periodo, periodo_inicio: `${periodo}-01-01`, periodo_fin: `${periodo}-12-31`, tipo_periodo: 'anio', valor, es_estimado: false, captura_id: 'c', ...extra }) as Observacion;
	const calc = { es_calculado: true, tema: 'Ingresos', unidad: 'pesos corrientes por mes' };
	const ficha = (observaciones: Observacion[]) =>
		({
			observaciones,
			indicadores: {
				ing_hogar_medio_sagu_svl_calc: { codigo: 'ing_hogar_medio_sagu_svl_calc', ...calc },
				ing_pc_medio_sagu_svl_calc: { codigo: 'ing_pc_medio_sagu_svl_calc', ...calc },
				ing_hogar_medio_sagu_svl: { codigo: 'ing_hogar_medio_sagu_svl', unidad: 'pesos corrientes por mes' }
			}
		}) as unknown as Ficha;

	it('el último año de cada calculado, por hogar primero, con su margen', () => {
		const r = ingresosCalculados(
			ficha([
				obs('ing_pc_medio_sagu_svl_calc', '2025', 40696.7, { margen_error_95: 847.7 }),
				obs('ing_hogar_medio_sagu_svl_calc', '2024', 100000, { margen_error_95: 2000 }),
				obs('ing_hogar_medio_sagu_svl_calc', '2025', 109985.6, { margen_error_95: 2197.2 })
			])
		);
		expect(r.map((x) => [x.medida, x.observacion.periodo, x.observacion.margen_error_95])).toEqual([
			['Por hogar', '2025', 2197.2],
			['Per cápita', '2025', 847.7]
		]);
		expect(r.every((x) => x.referencia === null)).toBe(true); // fuera de Montevideo el INE no publica la variante
	});

	it('la cifra del INE del mismo año y variante va como referencia (Montevideo)', () => {
		const ine = obs('ing_hogar_medio_sagu_svl', '2025', 110868.5);
		const r = ingresosCalculados(
			ficha([obs('ing_hogar_medio_sagu_svl', '2024', 1), ine, obs('ing_hogar_medio_sagu_svl_calc', '2025', 109985.6)])
		);
		expect(r[0].referencia).toBe(ine);
	});

	it('el Interior sigue como referencia del INE aunque el departamento tenga ingresos calculados', () => {
		const f = {
			...ficha([obs('ing_hogar_medio_sagu_svl_calc', '2025', 75000)]),
			padres: [],
			region: { id: 'INE-2023/region/interior', nivel: 'region', codigo: 'interior', nombre: 'Interior del país', temas: ['Ingresos'] }
		} as unknown as Ficha;
		f.indicadores.ing_hogar_medio_sagu_svl_calc.tema = 'Ingresos';
		expect(datosEnRegion(f, ['Trabajo', 'Ingresos'])?.temas).toEqual(['Ingresos']);
	});

	it('en una sección de Flores, el departamento con solo calculados no reemplaza al Interior', () => {
		const f = {
			...ficha([]),
			padres: [{ id: 'INE-2023/departamento/07', nivel: 'departamento', codigo: '07', nombre: 'Flores', valores: { ing_hogar_medio_sagu_svl_calc: { '2025': 77975 } } }],
			region: { id: 'INE-2023/region/interior', nivel: 'region', codigo: 'interior', nombre: 'Interior del país', temas: ['Ingresos'] }
		} as unknown as Ficha;
		f.indicadores.ing_hogar_medio_sagu_svl_calc.tema = 'Ingresos';
		expect(datosEnPadre(f, ['Trabajo', 'Ingresos'])).toBeNull();
		expect(datosEnRegion(f, ['Trabajo', 'Ingresos'])?.temas).toEqual(['Ingresos']);
	});

	it('sin indicadores calculados, nada', () => {
		expect(ingresosCalculados(ficha([obs('ing_hogar_medio_sagu_svl', '2025', 1)]))).toEqual([]);
	});
});

describe('M14.4b: el total del país en el gráfico de educación (AC-V58, #372)', () => {
	it('cada tramo con el país de su indicador: desde su primer año (el primero, también antes) hasta el anterior al siguiente', () => {
		const tramos = [
			[{ anio: '2021', indicador: 'a' }, { anio: '2022', indicador: 'a' }],
			[{ anio: '2023', indicador: 'b' }]
		];
		const pais = { a: { '2020': 1, '2022': 2, '2023': 9 }, b: { '2022': 8, '2023': 3, '2024': 4 } };
		expect(seriePaisEducacion(tramos, pais)).toEqual([
			[{ anio: '2020', valor: 1 }, { anio: '2022', valor: 2 }],
			[{ anio: '2023', valor: 3 }, { anio: '2024', valor: 4 }]
		]);
		// sin país publicado (p. ej. la ficha del país, que no trae `pais`), nada
		expect(seriePaisEducacion(tramos, {})).toEqual([[], []]);
	});

	it('solo con unidades que se leen en un mismo eje (respuesta del mantenedor): porcentajes y promedios, no conteos', () => {
		expect(comparableConPais('%')).toBe(true);
		expect(comparableConPais('alumnos por grupo')).toBe(true);
		for (const u of ['estudiantes', 'docentes', 'horas docentes', 'establecimientos']) expect(comparableConPais(u)).toBe(false);
	});

	it('cuadrosEducacion: la tasa lleva la serie del país; el conteo, no (el país queda en el resumen)', () => {
		const ind = (codigo: string, cuadro: string, unidad: string, extra: Record<string, unknown> = {}) => ({
			codigo, nombre: `X: ${codigo}`, unidad, tema: 'Educación', columna_origen: `Cuadro ${cuadro} · TOTAL`,
			fuente_id: 'mec_anuario_educacion', nota: '', cuadro, ...extra
		});
		const tasa = 'edu_ii_2_2_13_rendimiento_escolar_tasa_promocion_total';
		const o = (indicador: string, periodo: string, valor: number) =>
			({ indicador, periodo, valor, captura_id: 'c', tipo_periodo: 'anio', es_estimado: false }) as never;
		const f = {
			capturas: { c: { archivo: 'mec_anuario/2024.xlsx' } },
			indicadores: {
				a_total: ind('a_total', 'II-2.2.1', 'estudiantes'),
				[tasa]: ind(tasa, 'II-2.2.13', '%', { columna_origen: 'Cuadro II-2.2.13 (calculado)', es_derivado: true })
			},
			observaciones: [o('a_total', '2023', 90), o('a_total', '2024', 100), o(tasa, '2023', 95), o(tasa, '2024', 96)],
			paisEducacion: { a_total: { '2023': 9000, '2024': 9100 }, [tasa]: { '2022': 94, '2023': 95.5, '2024': 96.2 } }
		} as never;
		const cs = cuadrosEducacion(f).flatMap((n) => n.grupos.flatMap((g) => g.cuadros));
		const de = (c: string) => cs.find((x) => x.cuadro === c)!;
		expect(de('II-2.2.13').seriePais).toEqual([[{ anio: '2022', valor: 94 }, { anio: '2023', valor: 95.5 }, { anio: '2024', valor: 96.2 }]]);
		expect(de('II-2.2.1').seriePais).toEqual([]);
		expect(de('II-2.2.1').pais).toBe(9100); // el resumen sigue con «País: …»
	});
});

describe('M14.4c: el cuadro de educación en la URL (AC-V65, #373)', () => {
	it('el fragmento va y vuelve; otro fragmento no es un cuadro', () => {
		expect(fragmentoEducacion('II-2.2.13')).toBe('#educacion?cuadro=II-2.2.13');
		expect(cuadroDelFragmento('#educacion?cuadro=II-2.2.13')).toBe('II-2.2.13');
		expect(cuadroDelFragmento('#educacion%3Fcuadro=II-2.2.13')).toBe('II-2.2.13');
		for (const h of ['', '#educacion', '#fuentes', '#educacion?cuadro=', '#educacion?cuadro=<x>', '#educacion?cuadro=II%']) expect(cuadroDelFragmento(h)).toBeNull();
	});

	it('el código elige su nivel; un código que no está en la ficha cae al primer cuadro (null)', () => {
		const niveles = [
			{ nivel: 'Primaria', grupos: [{ cuadros: [{ cuadro: 'II-2.2.1' }, { cuadro: 'II-2.2.13' }] }] },
			{ nivel: 'Media básica', grupos: [{ cuadros: [{ cuadro: 'II-3.1.1' }] }] }
		];
		expect(elegirCuadro(niveles, 'II-3.1.1')).toEqual({ nivel: 'Media básica', cuadro: 'II-3.1.1' });
		expect(elegirCuadro(niveles, 'II-9.9.9')).toBeNull();
		expect(elegirCuadro(niveles, null)).toBeNull();
	});
});

describe('M14.4d: la matrícula del sistema, una entrada por nivel (AC-V66, #374)', () => {
	const ind = (codigo: string, ruta: string) => ({
		codigo, nombre: `Matrícula del sistema educativo: ${ruta}`, unidad: 'estudiantes', tema: 'Educación',
		columna_origen: `Hoja MATRÍCULA DEL SISTEMA · ${ruta}`, fuente_id: 'mec_anuario_educacion', nota: ''
	});
	const o = (indicador: string, periodo: string, valor: number | null) =>
		({ indicador, periodo, valor, captura_id: 'c', tipo_periodo: 'anio', es_estimado: false }) as never;
	const f = {
		capturas: { c: { archivo: 'mec_anuario/2024.xlsx' } },
		indicadores: {
			cen: ind('cen', 'CENFORES - INAU'),
			cenp: ind('cenp', 'CENFORES - INAU/Privada'),
			pri: ind('pri', 'Total Educación Primaria'),
			pric: ind('pric', 'Total Educación Primaria/Primaria Común'),
			prij: ind('prij', 'Total Educación Primaria/Programa Jóvenes y Adultos ANEP'),
			tot: ind('tot', 'TOTAL SISTEMA'),
			a_total: { codigo: 'a_total', nombre: 'X: TOTAL', unidad: 'estudiantes', tema: 'Educación', columna_origen: 'Cuadro II-2.2.1 · TOTAL', fuente_id: 'mec_anuario_educacion', nota: '', cuadro: 'II-2.2.1' }
		},
		observaciones: [
			o('tot', '2002', 900), o('tot', '2023', 1000), o('tot', '2024', 1010),
			o('pri', '2002', 280), o('pri', '2023', 300), o('pri', '2024', 310), o('pric', '2023', 290), o('pric', '2024', 300),
			o('prij', '2010', 4), o('prij', '2013', 6), o('prij', '2024', null),
			o('cen', '2024', 5), o('cenp', '2002', 1), o('cenp', '2016', 2), o('a_total', '2024', 7)
		]
	} as never;

	it('«Matrícula» es el total del sistema con su serie; su detalle, los totales por nivel y lo que no cuelga de ninguno', () => {
		const [m] = matriculaDelSistema(f);
		expect([m.nivel, m.grupo, m.cuadro, m.tituloCorto, m.anio]).toEqual(['Sistema educativo', 'Estudiantes', 'matricula', 'Matrícula', '2024']);
		expect([m.principal?.observacion.indicador, m.principal?.etiqueta]).toEqual(['tot', 'Total del sistema']);
		expect(m.tramos).toEqual([[{ anio: '2002', valor: 900, indicador: 'tot' }, { anio: '2023', valor: 1000, indicador: 'tot' }, { anio: '2024', valor: 1010, indicador: 'tot' }]]);
		expect(m.anterior).toEqual({ anio: '2023', valor: 1000 });
		expect(m.tabla.map((x) => [x.etiqueta, x.anterior, x.ultimo])).toEqual([['Total Educación Primaria', 300, 310], ['CENFORES - INAU', null, 5]]);
		// la serie discontinua no se pierde: va en la nota con sus años
		expect(m.nota).toBe('Series que el anuario dejó de publicar: CENFORES - INAU · Privada (2002–2016).');
		expect(m.fuente).toBe('Fuente: MEC, Anuario Estadístico de Educación 2024, hoja «Matrícula del sistema»');
	});

	it('cada nivel con su total es una entrada con su serie 2002–2024; el detalle, sus aperturas sin repetir el nivel', () => {
		const [, p] = matriculaDelSistema(f);
		expect([p.cuadro, p.tituloCorto, p.principal?.etiqueta]).toEqual(['matricula-primaria', 'Matrícula en primaria', 'Total primaria']);
		expect(p.tramos[0].map((x) => x.anio)).toEqual(['2002', '2023', '2024']);
		expect(p.tabla.map((x) => [x.etiqueta, x.ultimo])).toEqual([['Primaria Común', 300]]);
		expect(p.nota).toBe('Series que el anuario dejó de publicar: Programa Jóvenes y Adultos ANEP (2010–2013).');
		expect(matriculaDelSistema(f)).toHaveLength(2); // sin inicial, media ni terciaria en estos datos
	});

	it('es la primera entrada de cuadrosEducacion; sin la hoja (una ficha de departamento), no está', () => {
		const r = cuadrosEducacion(f);
		expect(r[0].nivel).toBe('Sistema educativo');
		expect(r[0].grupos[0].cuadros.map((c) => c.cuadro)).toEqual(['matricula', 'matricula-primaria']);
		expect(r[1].nivel).toBe('Primaria');
		const sinSerie = { ...(f as object), observaciones: [o('a_total', '2024', 7)] } as never;
		expect(cuadrosEducacion(sinSerie).map((n) => n.nivel)).toEqual(['Primaria']);
	});

	it('#394: con la jerarquía de la hoja, terciaria lista la universitaria y la formación en educación; el total del sistema no lista el CIEP', () => {
		const T = 'Total Educación Terciaria';
		const g = {
			capturas: { c: { archivo: 'mec_anuario/2024.xlsx' } },
			indicadores: {
				tot: ind('tot', 'TOTAL SISTEMA'),
				ter: ind('ter', T),
				tnu: ind('tnu', `${T}/Terciaria No Universitaria`),
				fe: ind('fe', `${T}/Formación en Educación`),
				uni: ind('uni', `${T}/Total Educación Universitaria`),
				ciep: ind('ciep', `${T}/Formación en Educación/Privada/Centro de Inv. y Experim. Pedagógica (CIEP)`)
			},
			observaciones: [
				o('tot', '2023', 1049780), o('tot', '2024', 1042564), o('ter', '2023', 237325), o('ter', '2024', 236188),
				o('tnu', '2024', 17800), o('fe', '2024', 27761), o('uni', '2024', 190627), o('ciep', '2002', 125)
			]
		} as never;
		const [m, t] = matriculaDelSistema(g);
		expect(m.tabla.map((x) => x.etiqueta)).toEqual([T]);
		expect(m.nota).toBe('');
		expect([t.tituloCorto, t.principal?.observacion.valor]).toEqual(['Matrícula en terciaria', 236188]);
		expect(t.tabla.map((x) => [x.etiqueta, x.ultimo])).toEqual([
			['Formación en Educación', 27761], ['Terciaria No Universitaria', 17800], ['Total Educación Universitaria', 190627]
		]);
		expect(t.nota).toBe('Series que el anuario dejó de publicar: Formación en Educación · Privada · Centro de Inv. y Experim. Pedagógica (CIEP) (2002–2002).');
	});

	it('rutaLegible no corta en una barra dentro de un paréntesis, y deja un tramo de siglas como está', () => {
		expect(rutaLegible('Total Edu. Técnica (s/cont. educativa)')).toBe('Total Edu. Técnica (s/cont. educativa)');
		expect(rutaLegible('CENFORES - INAU/Privada')).toBe('CENFORES - INAU · Privada');
	});

	it('esMatricula reconoce las entradas de la hoja, no los cuadros numerados', () => {
		expect(['matricula', 'matricula-media', 'II-3.2.1', undefined].map(esMatricula)).toEqual([true, true, false, false]);
	});
});

describe('#354: la educación de la ficha, por cuadro', () => {
	const ind = (cuadro: string) => ({ codigo: `edu_${cuadro}`, nombre: `Matrícula: TOTAL`, unidad: 'estudiantes', tema: 'Educación', columna_origen: 'TOTAL', cuadro }) as never;
	const base = {
		observaciones: [],
		indicadores: {},
		capturas: {},
		cuadrosEducacion: { 'II-2.2.1': 'Matrícula en primaria común' },
		listaEducacion: {
			'II-2.2.1': { titulo: 'Matrícula de primaria común', anuario: '2024' },
			'II-2.2.2': { titulo: 'Oculto', anuario: '2024', en_seccion: false as const },
			'II-2.2.3': { titulo: 'Vacío', anuario: '2024', vacio: true as const }
		}
	};
	it('un cuadro del índice que no llegó se lista pendiente, con su título corto y su fuente; los ocultos y vacíos, no', () => {
		const cs = opcionesEducacion(cuadrosEducacion(base)).flatMap((n) => n.grupos.flatMap((g) => g.cuadros));
		expect(cs.map((c) => [c.cuadro, c.tituloCorto, !!c.pendiente])).toEqual([['II-2.2.1', 'Matrícula en primaria común', true]]);
		expect(cs[0].fuente).toBe('Fuente: MEC, Anuario Estadístico de Educación 2024, cuadro II-2.2.1');
	});
	it('cuando llega, el cuadro se arma con sus valores y deja de estar pendiente', () => {
		const o = { indicador: 'edu_II-2.2.1', periodo: '2024', valor: 10, es_estimado: false, captura_id: 'c' } as Observacion;
		const f = { ...base, observaciones: [o], indicadores: { 'edu_II-2.2.1': ind('II-2.2.1') }, capturas: { c: { archivo: 'mec_anuario/2024.xlsx' } } } as never;
		const [c] = cuadrosEducacion(f).flatMap((n) => n.grupos.flatMap((g) => g.cuadros));
		expect(c.pendiente).toBeUndefined();
		expect([c.principal, ...c.aperturas].some((v) => v?.observacion.valor === 10)).toBe(true);
	});
});

describe('M14.6 (#362, AC-V20): el valor del primer y el último punto, en el lugar libre más cercano', () => {
	const L = { arriba: 0, abajo: 200 };
	const p = { cx: 0, cy: 100 };
	it('va pegado arriba del punto; si la línea sube por ahí, abajo', () => {
		expect(alturaRotulo(p, 40, 1, [[p, { cx: 100, cy: 120 }]], [], L)).toBe(91);
		expect(alturaRotulo(p, 40, 1, [[p, { cx: 100, cy: 20 }]], [], L)).toBe(119);
	});
	it('si pegado no entra, el lugar libre más cercano', () => {
		const sube = [p, { cx: 20, cy: 92 }, { cx: 100, cy: 92 }];
		expect(alturaRotulo(p, 40, 1, [sube], [], { arriba: 0, abajo: 110 })).toBe(88); // abajo está el eje
	});
	it('nunca lejos del punto: sin lugar a menos de 28 px, queda pegado', () => {
		const sube = [p, { cx: 20, cy: 20 }, { cx: 100, cy: 20 }];
		expect(alturaRotulo(p, 40, 1, [sube], [], { arriba: 0, abajo: 110 })).toBe(91);
	});
	it('hacia la izquierda mira lo que hay antes del punto, y una línea fuera de su ancho no lo mueve', () => {
		const u = { cx: 100, cy: 100 };
		expect(alturaRotulo(u, 40, -1, [[{ cx: 0, cy: 20 }, u]], [], L)).toBe(119);
		expect(alturaRotulo(u, 40, -1, [[{ cx: 0, cy: 90 }, { cx: 50, cy: 90 }]], [], L)).toBe(91);
	});
	it('nunca pasa al otro lado de la línea del país: se leería como su valor (Flores, II-3.2.10)', () => {
		// la propia sube desde el eje; el país va por arriba
		const propia = [p, { cx: 100, cy: 60 }];
		const pais = [{ cx: 0, cy: 80 }, { cx: 100, cy: 75 }];
		const y = alturaRotulo(p, 40, 1, [propia], [pais], { arriba: 0, abajo: 104 });
		expect(y).toBeGreaterThan(80);
		expect(p.cy - y).toBeLessThanOrEqual(28);
		// pegado arriba taparía al país: va abajo si hay lugar
		expect(alturaRotulo(p, 40, 1, [propia], [pais], L)).toBe(119);
	});
});
