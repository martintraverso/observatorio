// F5.y6 (#476, AC-VI18, AC-VI19): lo que declaran los hogares y las personas en la ECH (INE), en la ficha del país. Solo
// lee los valores publicados: no suma ni calcula ninguno, ni los mezcla con los delitos denunciados del MI.

import type { Ficha, Observacion } from '../datos.ts';
import { numero } from '../formato.ts';

export interface Medida {
	nombre: string;
	observacion: Observacion;
	/** El cambio contra el semestre anterior, escrito (R6): «+0,3 puntos», «7,6 mil más»; null si ese semestre no está. */
	cambio: string | null;
}

export interface Tarjeta extends Medida {
	/** El mismo porcentaje para los robos y las estafas (reportados y denunciados). */
	porTipo: { nombre: string; observacion: Observacion }[];
}

/** Un grupo del selector de la evolución. Los nombres del catálogo no entran en un celular: van los de acá (R3). */
export interface GrupoEvolucion {
	titulo: string;
	series: { codigo: string; nombre: string; unidad: string; puntos: { anio: string; valor: number }[] }[];
}

export interface Victimizacion {
	/** El último semestre publicado; todas las cifras del bloque son de ahí. */
	periodo: string;
	tarjetas: Tarjeta[];
	eventos: Medida[];
	percepcion: Medida[];
	evolucion: GrupoEvolucion[];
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
const POLICIA = [
	['vict_reportados', 'Reportados: total'],
	['vict_reportados_robos', 'Reportados: robos'],
	['vict_reportados_estafas', 'Reportados: estafas'],
	['vict_denunciados', 'Denunciados: total'],
	['vict_denunciados_robos', 'Denunciados: robos'],
	['vict_denunciados_estafas', 'Denunciados: estafas']
] as const;
type Lista = readonly (readonly [string, string])[];

/** El semestre anterior: «2026-S1» -> «2025-S2». */
export function semestreAnterior(periodo: string): string {
	const [anio, n] = periodo.split('-S');
	return n === '2' ? `${anio}-S1` : `${Number(anio) - 1}-S2`;
}

// El gráfico ubica los puntos por número: cada semestre es un entero, y dos semestres seguidos, enteros seguidos.
export const numeroDeSemestre = (periodo: string): string => String(Number(periodo.slice(0, 4)) * 2 + Number(periodo.slice(-1)) - 1);
export const semestreDeNumero = (n: string): string => `${Math.floor(Number(n) / 2)}-S${(Number(n) % 2) + 1}`;

/** «+0,3 puntos» en un porcentaje, «7,6 mil más» en miles de delitos. */
export function cambioEscrito(valor: number, anterior: number | undefined, enMiles: boolean): string | null {
	if (anterior === undefined) return null;
	const d = Math.round((valor - anterior) * 10) / 10; // los dos se publican con un decimal
	if (d === 0) return 'sin cambios';
	const n = numero(Math.abs(d), 1);
	return enMiles ? `${n} mil ${d > 0 ? 'más' : 'menos'}` : `${d > 0 ? '+' : '−'}${n} puntos`;
}

export function victimizacionDeFicha(f: Pick<Ficha, 'nivel' | 'observaciones' | 'indicadores'>): Victimizacion | null {
	if (f.nivel !== 'pais') return null; // el INE publica solo el total del país (AC-VI21)
	// los semestres; los valores anuales, promedio de los mismos meses, van en el CSV
	const obs = f.observaciones.filter((o) => o.indicador.startsWith('vict_') && o.tipo_periodo === 'semestre' && o.valor !== null);
	if (!obs.length) return null;
	const periodo = obs.map((o) => o.periodo).sort().at(-1)!;
	const de = (codigo: string, p: string) => obs.find((o) => o.indicador === codigo && o.periodo === p);

	const medidas = (lista: Lista, enMiles = false) =>
		lista.flatMap(([codigo, nombre]): (Medida & { codigo: string })[] => {
			const observacion = de(codigo, periodo);
			if (!observacion) return [];
			return [{ codigo, nombre, observacion, cambio: cambioEscrito(observacion.valor!, de(codigo, semestreAnterior(periodo))?.valor ?? undefined, enMiles) }];
		});
	const grupo = (titulo: string, lista: Lista): GrupoEvolucion => ({
		titulo,
		series: lista.flatMap(([codigo, nombre]) => {
			const puntos = obs
				.filter((o) => o.indicador === codigo)
				.sort((a, b) => a.periodo.localeCompare(b.periodo))
				.map((o) => ({ anio: numeroDeSemestre(o.periodo), valor: o.valor! }));
			return puntos.length >= 4 ? [{ codigo, nombre, unidad: f.indicadores[codigo]?.unidad ?? '', puntos }] : []; // con menos, un gráfico no dice nada (R6)
		})
	});

	return {
		periodo,
		tarjetas: medidas(TARJETAS).map(({ codigo, ...m }) => ({
			...m,
			porTipo: [['robos', 'Robos'], ['estafas', 'Estafas']].flatMap(([tipo, nombre]) => {
				const observacion = de(`${codigo}_${tipo}`, periodo);
				return observacion ? [{ nombre, observacion }] : [];
			})
		})),
		eventos: medidas(EVENTOS, true),
		percepcion: medidas(PERCEPCION),
		evolucion: [grupo('Robos y estafas', [TARJETAS[0], TARJETAS[1], ...EVENTOS]), grupo('Cuántos llegan a la policía', POLICIA), grupo('Al caminar solas de noche, las personas se sienten', PERCEPCION)].filter((g) => g.series.length > 0)
	};
}
