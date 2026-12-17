import { describe, expect, it } from 'vitest';
import { anuncioReinicio, filtrosEducacion, textoElegido, vistaEducacion } from './aperturas.ts';
import { cuadrosEducacion } from './logica.ts';

type Par = [string, string];
const ind = (codigo: string, medida: string | undefined, apertura: Par[], extra: object = {}) => ({
	codigo, nombre: `Título: ${codigo}`, unidad: 'estudiantes', tema: 'Educación', cuadro: 'II-2.2.13', fuente_id: 'mec', nota: '',
	columna_origen: `Cuadro II-2.2.13 · ${codigo}`, familia: 'x', medida, apertura: apertura.map(([dimension, valor]) => ({ dimension, valor })), ...extra
});
const obs = (indicador: string, valores: Record<string, number | null>) =>
	Object.entries(valores).map(([periodo, valor]) => ({ indicador, periodo, valor, captura_id: 'c', tipo_periodo: 'anio', es_estimado: false }));
const cuadro = (indicadores: ReturnType<typeof ind>[], valores: Record<string, Record<string, number | null>>, paisEducacion = {}) =>
	cuadrosEducacion({
		capturas: { c: { archivo: 'mec_anuario/2024.xlsx' } },
		indicadores: Object.fromEntries(indicadores.map((i) => [i.codigo, i])),
		observaciones: Object.entries(valores).flatMap(([c, v]) => obs(c, v)),
		paisEducacion
	} as never)[0].grupos[0].cuadros[0];

const TASA = 'edu_ii_2_2_13_tasa_promocion_total';
const calc = { es_derivado: true, unidad: '%' };
const RENDIMIENTO = cuadro(
	[
		ind('no', 'No promovidos', []), ind('no_rural', 'No promovidos', [['Área', 'Rural']]), ind('no_urb', 'No promovidos', [['Área', 'Urbana']]),
		ind(TASA, 'Tasa de promoción', [], calc), ind('t_rural', 'Tasa de promoción', [['Área', 'Rural']], calc),
		ind('t_urb', 'Tasa de promoción', [['Área', 'Urbana']], calc), ind('t_muj', 'Tasa de promoción', [['Sexo', 'Mujeres']], calc),
		ind('no_2020', 'No promovidos', [], { forma: 'encabezado de 2020' }), ind('rep', '', [], { aparte: true })
	],
	{
		no: { '2023': 10, '2024': 8 }, no_rural: { '2024': 1 }, no_urb: { '2024': 7 }, [TASA]: { '2022': 95, '2023': 96, '2024': 97 },
		t_rural: { '2022': 98, '2023': null, '2024': 99 }, t_urb: { '2024': 96 }, t_muj: { '2024': 98 }, no_2020: { '2020': 20 }, rep: { '2024': 5 }
	},
	{ t_rural: { '2022': 94, '2024': 95 } }
);
const resumen = (codigo: string | null) => filtrosEducacion(RENDIMIENTO, codigo).map((f) => [f.dimension, f.opciones.map((o) => (o.activo ? `*${o.etiqueta}` : o.etiqueta))]);
const opcion = (codigo: string | null, dimension: string, etiqueta: string) =>
	filtrosEducacion(RENDIMIENTO, codigo).find((f) => f.dimension === dimension)!.opciones.find((o) => o.etiqueta === etiqueta)!;

describe('M14.5 (#361, AC-V61): «Ver por» en el gráfico de educación', () => {
	it('un filtro por dimensión con datos; una dimensión con un solo valor, una medida de otro año o una columna aparte no se ofrecen', () => {
		expect(resumen(null)).toEqual([['Medida', ['*Tasa de promoción', 'No promovidos']], ['Área', ['*Todas', 'Rural', 'Urbana']]]);
	});

	it('elegir un valor cambia el resumen, la serie (sin los años sin valor) y la línea del país de esa apertura', () => {
		expect(vistaEducacion(RENDIMIENTO, null)).toBe(RENDIMIENTO); // el total, con sus tramos
		const v = vistaEducacion(RENDIMIENTO, 't_rural');
		expect(v.principal).toMatchObject({ unidad: '%', calculado: true, observacion: { valor: 99 } });
		expect(v.anterior).toEqual({ anio: '2022', valor: 98 });
		expect(v.pais).toBe(95);
		expect(v.tramos.flat().map((p) => p.anio)).toEqual(['2022', '2024']);
		expect(v.seriePais.flat()).toEqual([{ anio: '2022', valor: 94 }, { anio: '2024', valor: 95 }]);
		expect(textoElegido(RENDIMIENTO, 't_rural')).toBe('Tasa de promoción, Rural');
		expect(textoElegido(RENDIMIENTO, null)).toBe('');
		// sin el total del país de esa apertura, no hay línea ni cifra (nunca la de otra)
		expect(vistaEducacion(RENDIMIENTO, 't_urb')).toMatchObject({ pais: null, seriePais: [[]] });
	});

	it('cambiar de medida conserva la apertura si existe; si no, va al total y lo anuncia', () => {
		expect(opcion('t_rural', 'Medida', 'No promovidos')).toMatchObject({ codigo: 'no_rural', reinicia: [] });
		const o = opcion('t_muj', 'Medida', 'No promovidos');
		expect(o).toMatchObject({ codigo: 'no', reinicia: ['Sexo'] });
		expect(anuncioReinicio(RENDIMIENTO, o)).toBe('Sexo: Todos');
	});

	it('un indicador de otro cuadro vuelve al total', () => {
		expect(vistaEducacion(RENDIMIENTO, 'de_otro_cuadro')).toBe(RENDIMIENTO);
	});

	it('D-M14.8: sin total publicado abre en la primera apertura, sin «Todas» y nunca con una suma', () => {
		const st = { sin_total: true, familia: 'g1_m' };
		const c = cuadro(
			[
				ind('g1_m', '', [['Grado', '1.º'], ['Sexo', 'Mujeres']], st), ind('g1_v', '', [['Grado', '1.º'], ['Sexo', 'Varones']], st),
				ind('g2_m', '', [['Grado', '2.º'], ['Sexo', 'Mujeres']], st), ind('g2_v', '', [['Grado', '2.º'], ['Sexo', 'Varones']], st)
			],
			{ g1_m: { '2024': 1 }, g1_v: { '2024': 2 }, g2_m: { '2024': 3 }, g2_v: { '2024': 4 } }
		);
		expect(c.principal).toBeNull();
		expect(vistaEducacion(c, null).principal?.observacion.valor).toBe(1);
		expect(textoElegido(c, null)).toBe('1.º, Mujeres');
		expect(filtrosEducacion(c, null).map((f) => f.opciones.map((o) => o.etiqueta))).toEqual([['1.º', '2.º'], ['Mujeres', 'Varones']]);
	});

	it('una apertura que termina antes del último año no se ofrece, y el cuadro sin total abre en una que llega', () => {
		const c = cuadro(
			[
				ind('docentes', 'Docentes', []), ind('d_publica', 'Docentes', [['Institución', 'DGETP']], { corte: 'desde 2023, solo la DGETP' }),
				ind('d_vieja', 'Docentes', [['Institución', 'UDELAR']])
			],
			{ docentes: { '2021': 15, '2022': 14 }, d_publica: { '2023': 12, '2024': 13 }, d_vieja: { '2022': 2 } }
		);
		expect(c.principal).toBeNull();
		const v = vistaEducacion(c, null);
		expect([v.anio, v.principal?.observacion.valor]).toEqual(['2024', 13]);
		expect(v.cortes).toEqual(['desde 2023, solo la DGETP']); // AC-V59: el motivo no se pierde
		expect(vistaEducacion(c, 'd_vieja').principal?.observacion.valor).toBe(13);
	});

	it('AC-V61: una dimensión que desde el total ofrece un solo valor no se muestra (II-1.1.1)', () => {
		const c = cuadro(
			[ind('TOTAL', '', []), ind('pub', '', [['Administración', 'Pública']]), ind('priv_jardin', '', [['Administración', 'Privada'], ['Oferta', 'Jardines']])],
			{ TOTAL: { '2024': 2 }, pub: { '2024': 2 }, priv_jardin: { '2024': 0 } }
		);
		expect(c.principal?.observacion.valor).toBe(2);
		expect(filtrosEducacion(c, null)).toEqual([]);
	});

	it('los datos publicados antes de #361 (sin `medida`) se ven como siempre', () => {
		const c = cuadro([ind('TOTAL', undefined, []), ind('a', undefined, [['Área', 'Rural']])], { TOTAL: { '2024': 3 }, a: { '2024': 1 } });
		expect(filtrosEducacion(c, null)).toEqual([]);
		expect(vistaEducacion(c, 'a')).toBe(c);
	});
});
