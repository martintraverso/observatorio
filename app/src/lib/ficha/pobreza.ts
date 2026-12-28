// F6.7b (#485, AC-PB27, AC-PB28): la sección Pobreza de la ficha. Lo que publica el INE y lo que calcula el observatorio
// nunca van juntos: donde hay cifras del INE (país, Montevideo, regiones) van esas; en los demás departamentos, los
// valores calculados, con la cifra del INE para el Interior como referencia.

import type { Ficha, Observacion, Referencia } from '../datos.ts';
import { cambioRespecto } from '../mapa/estado.ts';

/** Las cuatro incidencias, en el orden de las tarjetas. */
const INCIDENCIAS = [
	['pobreza_personas', 'Personas bajo la línea de pobreza'],
	['pobreza_hogares', 'Hogares bajo la línea de pobreza'],
	['indigencia_personas', 'Personas bajo la línea de indigencia'],
	['indigencia_hogares', 'Hogares bajo la línea de indigencia']
] as const;
const LINEAS = [
	['linea_indigencia', 'Línea de indigencia'],
	['linea_pobreza_no_inquilinos', 'Línea de pobreza, hogares que no alquilan'],
	['linea_pobreza_inquilinos', 'Línea de pobreza, hogares que alquilan']
] as const;
const CALC = '_calc';

export interface Incidencia {
	nombre: string;
	observacion: Observacion;
	/** El cambio contra el año anterior, escrito (R6); null si no hay año anterior o es un valor calculado. */
	cambio: string | null;
	/** Para un valor calculado, la cifra del INE para el Interior en el mismo año. */
	referencia: Referencia | null;
}

export interface Pobreza {
	/** true si las incidencias las calculó el observatorio; false si las publica el INE. */
	calculado: boolean;
	incidencias: Incidencia[];
	aperturas: { titulo: string; filas: { nombre: string; observacion: Observacion }[] }[];
	lineas: { nombre: string; observacion: Observacion }[];
	/** Las series publicadas, sin aperturas (tienen dos años): para la evolución. */
	series: Map<string, Observacion[]>;
	/** Si hay años suficientes para un gráfico (R6): las dos partes del Interior tienen solo 2024 y 2025. */
	conEvolucion: boolean;
	/** Un departamento para el que el cálculo no alcanza la precisión mínima (AC-PB21): la cifra del Interior, sola. */
	sinValor: boolean;
	referencias: Record<string, Referencia>;
}

const nombreDe = (codigo: string) => INCIDENCIAS.find(([c]) => c === codigo)?.[1] ?? codigo;

export function pobrezaDeFicha(f: Pick<Ficha, 'nivel' | 'observaciones' | 'indicadores' | 'region'>): Pobreza | null {
	const series = new Map<string, Observacion[]>();
	for (const o of f.observaciones) {
		if (f.indicadores[o.indicador]?.tema !== 'Pobreza' || o.valor === null) continue;
		series.set(o.indicador, [...(series.get(o.indicador) ?? []), o]);
	}
	for (const s of series.values()) s.sort((a, b) => a.periodo_fin.localeCompare(b.periodo_fin));
	const ultimo = (codigo: string) => series.get(codigo)?.at(-1);
	const publicado = INCIDENCIAS.some(([c]) => series.has(c));
	const referencias = f.nivel === 'departamento' ? (f.region?.referencias ?? {}) : {};
	if (!series.size && !Object.keys(referencias).length) return null;

	const incidencias = INCIDENCIAS.flatMap(([codigo, nombre]): Incidencia[] => {
		const observacion = ultimo(publicado ? codigo : codigo + CALC);
		if (!observacion) return [];
		const previa = publicado ? series.get(codigo)!.at(-2) : undefined;
		const ref = publicado ? undefined : referencias[codigo];
		return [
			{
				nombre,
				observacion,
				cambio: previa ? cambioRespecto(observacion.valor!, previa.valor, '%', previa.periodo) : null,
				referencia: ref?.periodo === observacion.periodo ? ref : null
			}
		];
	});

	// «Personas bajo la línea de pobreza · Grupo de edad: 6 a 12 años»: la dimensión y la categoría, como las escribe el INE
	const grupos = new Map<string, { nombre: string; observacion: Observacion }[]>();
	const edad = (c: string) => Number(/_edad_(\d+)/.exec(c)?.[1] ?? 0);
	for (const codigo of [...series.keys()].sort((a, b) => edad(a) - edad(b) || a.localeCompare(b))) {
		const m = /^(.+?) · (.+?): (.+)$/.exec(f.indicadores[codigo].nombre);
		if (!m) continue;
		const titulo = `${m[1]}, por ${m[2].charAt(0).toLowerCase()}${m[2].slice(1)}`;
		grupos.set(titulo, [...(grupos.get(titulo) ?? []), { nombre: m[3], observacion: ultimo(codigo)! }]);
	}

	return {
		calculado: !publicado,
		incidencias,
		// edad, ascendencia y sexo: de la que tiene más grupos a la que tiene menos
		aperturas: [...grupos].map(([titulo, filas]) => ({ titulo, filas })).sort((a, b) => b.filas.length - a.filas.length),
		lineas: LINEAS.flatMap(([c, nombre]) => (ultimo(c) ? [{ nombre, observacion: ultimo(c)! }] : [])),
		series: new Map([...INCIDENCIAS, ...LINEAS].flatMap(([c]) => (series.has(c) ? [[c, series.get(c)!] as const] : []))),
		conEvolucion: INCIDENCIAS.some(([c]) => (series.get(c)?.length ?? 0) >= 4),
		sinValor: !incidencias.length,
		referencias
	};
}

/** Las cifras del INE para el Interior, para un departamento sin ningún valor calculado: personas y hogares en pobreza. */
export const referenciasDePobreza = (p: Pobreza) =>
	['pobreza_personas', 'pobreza_hogares'].flatMap((c) => (p.referencias[c] ? [{ nombre: nombreDe(c), ...p.referencias[c] }] : []));
