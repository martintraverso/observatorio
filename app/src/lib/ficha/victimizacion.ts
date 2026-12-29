// F5.y6 (#476, AC-VI18, AC-VI19): lo que declaran los hogares y las personas en la ECH (INE), en la ficha del país. Solo
// lee los valores publicados: no suma ni calcula ninguno, ni los mezcla con los delitos denunciados del MI.

import type { Ficha, Observacion } from '../datos.ts';
import { cambioRespecto } from '../mapa/estado.ts';

export interface Medida {
	nombre: string;
	observacion: Observacion;
	/** El cambio contra el semestre anterior, escrito (R6); null si ese semestre no está. */
	cambio: string | null;
}

export interface Tarjeta extends Medida {
	/** El mismo porcentaje para los robos y las estafas (reportados y denunciados). */
	porTipo: { nombre: string; observacion: Observacion }[];
}

export interface Evolucion {
	seccion: string;
	titulo: string;
	series: Map<string, Observacion[]>;
	/** Los nombres del selector: los del catálogo no entran en un celular y solo difieren al final (R3). */
	nombres: Record<string, string>;
}

export interface Victimizacion {
	/** El último semestre publicado; todas las cifras del bloque son de ahí. */
	periodo: string;
	tarjetas: Tarjeta[];
	eventos: Medida[];
	percepcion: Medida[];
	evolucion: Evolucion[];
}

const TARJETAS = [
	['vict_prevalencia_hogares', 'Hogares víctimas de al menos un delito en el mes'],
	['vict_prevalencia_personas', 'Personas de 14 años o más víctimas de al menos un delito en el mes'],
	['vict_reportados', 'Delitos reportados a la policía'],
	['vict_denunciados', 'Delitos denunciados formalmente a la policía']
] as const;
const EVENTOS = [
	['vict_robos_hogares', 'Robos a los hogares'],
	['vict_eventos_personas_robos', 'Robos a las personas'],
	['vict_eventos_personas_estafas', 'Estafas a las personas']
] as const;
const PERCEPCION = [
	['vict_percepcion_noche_muy_seguro', 'Muy seguras'],
	['vict_percepcion_noche_seguro', 'Seguras'],
	['vict_percepcion_noche_inseguro', 'Inseguras'],
	['vict_percepcion_noche_muy_inseguro', 'Muy inseguras']
] as const;
type Lista = readonly (readonly [string, string])[];

/** El semestre anterior: «2026-S1» -> «2025-S2». */
export function semestreAnterior(periodo: string): string {
	const [anio, n] = periodo.split('-S');
	return n === '2' ? `${anio}-S1` : `${Number(anio) - 1}-S2`;
}

export function victimizacionDeFicha(f: Pick<Ficha, 'nivel' | 'observaciones'>): Victimizacion | null {
	if (f.nivel !== 'pais') return null; // el INE publica solo el total del país (AC-VI21)
	// los semestres; los valores anuales, promedio de los mismos meses, van en el CSV
	const obs = f.observaciones.filter((o) => o.indicador.startsWith('vict_') && o.tipo_periodo === 'semestre' && o.valor !== null);
	if (!obs.length) return null;
	const periodo = obs.map((o) => o.periodo).sort().at(-1)!;
	const de = (codigo: string, p: string) => obs.find((o) => o.indicador === codigo && o.periodo === p);

	const medidas = (lista: Lista, unidad: string) =>
		lista.flatMap(([codigo, nombre]): (Medida & { codigo: string })[] => {
			const observacion = de(codigo, periodo);
			if (!observacion) return [];
			const anterior = semestreAnterior(periodo);
			return [{ codigo, nombre, observacion, cambio: cambioRespecto(observacion.valor!, de(codigo, anterior)?.valor, unidad, anterior) }];
		});
	const evolucion = (seccion: string, titulo: string, lista: Lista): Evolucion => ({
		seccion,
		titulo,
		series: new Map(
			lista.flatMap(([c]) => {
				const s = obs.filter((o) => o.indicador === c).sort((a, b) => a.periodo.localeCompare(b.periodo));
				return s.length >= 4 ? [[c, s] as const] : []; // con menos, un gráfico no dice nada (R6)
			})
		),
		nombres: Object.fromEntries(lista)
	});

	return {
		periodo,
		tarjetas: medidas(TARJETAS, '%').map(({ codigo, ...m }) => ({
			...m,
			porTipo: [['robos', 'Robos'], ['estafas', 'Estafas']].flatMap(([tipo, nombre]) => {
				const observacion = de(`${codigo}_${tipo}`, periodo);
				return observacion ? [{ nombre, observacion }] : [];
			})
		})),
		eventos: medidas(EVENTOS, 'miles'),
		percepcion: medidas(PERCEPCION, '%'),
		evolucion: [
			evolucion('victimizacion', 'Evolución de los delitos declarados', [...TARJETAS, ...EVENTOS]),
			evolucion('percepcion', 'Evolución de la percepción de seguridad', PERCEPCION)
		].filter((e) => e.series.size > 0)
	};
}
