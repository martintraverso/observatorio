// M14.5 (#361, AC-V61): «Ver por» en el gráfico de educación de la ficha. Cada cuadro tiene una o más medidas
// («Promovidos», «Tasa de promoción») y cada medida, sus aperturas («Sexo: Mujeres»). Se elige una serie publicada a la
// vez: nunca se suma (§4.1). Las combinaciones salen de `verPor`, la misma regla que el mapa.

import type { Ficha, Observacion } from '../datos.ts';
import { todasLas, verPor, type FiltroVerPor, type OpcionVerPor } from '../mapa/estado.ts';
import { comparableConPais, seriePaisEducacion, type CuadroEducacion } from './logica.ts';

type Apertura = { dimension: string; valor: string }[];

/** La serie publicada de un indicador del cuadro. */
export interface SerieApertura {
	codigo: string;
	apertura: Apertura;
	/** Con valor, por año. */
	serie: Observacion[];
	etiqueta: string;
	unidad: string;
	calculado: boolean;
	pais: Record<string, number>;
	/** Por qué la serie no sigue en otros años (AC-E13), del registro. */
	corte: string;
}

export interface MedidaEducacion {
	etiqueta: string;
	/** Con qué abre: su total o, si el MEC no lo publica, su primera apertura (D-M14.8). */
	inicial: string;
	series: SerieApertura[];
}

const orden = new Intl.Collator('es', { numeric: true });
const texto = (a: Apertura) => a.map((p) => p.valor).join(' ');
const inicialEnMayuscula = (t: string) => t.charAt(0).toUpperCase() + t.slice(1);

/**
 * Las medidas de un cuadro, con las series que se pueden elegir: solo las que tienen valor en el último año del cuadro
 * (R2, AC-V61), para que ninguna opción cambie de año sin decirlo. Las que terminan antes siguen en el CSV.
 * Primero la del valor que resume el cuadro; después las tasas calculadas y el resto en el orden del catálogo. Quedan
 * fuera de «Ver por» (siguen en el detalle) las columnas `aparte` y los niveles de abajo de «Oferta» (D-M14.9). Los datos
 * publicados antes de #361 no traen `medida`: sin medidas, el cuadro se ve como siempre.
 */
export function medidasEducacion(
	f: Pick<Ficha, 'indicadores' | 'paisEducacion'>,
	observaciones: Observacion[],
	anio: string,
	principal: string | undefined,
	etiqueta: (codigo: string) => string
): MedidaEducacion[] {
	const series = new Map<string, Observacion[]>();
	for (const o of observaciones) {
		const i = f.indicadores[o.indicador];
		if (o.valor === null || i?.medida === undefined || i.aparte || i.detalle) continue;
		if (!series.has(o.indicador)) series.set(o.indicador, []);
		series.get(o.indicador)!.push(o);
	}
	const grupos = new Map<string, string[]>();
	for (const c of series.keys()) {
		const clave = `${f.indicadores[c].medida}|${f.indicadores[c].forma ?? ''}`;
		grupos.set(clave, [...(grupos.get(clave) ?? []), c]);
	}
	const medidas = [...grupos.values()]
		.map((cs) => cs.filter((c) => series.get(c)!.some((o) => o.periodo === anio)))
		.filter((cs) => cs.length)
		.map((cs) => {
			const i = f.indicadores[cs[0]];
			const total = cs.find((c) => !f.indicadores[c].apertura?.length);
			const ordenados = cs
				.map((c): SerieApertura => ({
					codigo: c,
					apertura: f.indicadores[c].apertura ?? [],
					serie: series.get(c)!.sort((a, b) => a.periodo.localeCompare(b.periodo)),
					etiqueta: etiqueta(c),
					unidad: f.indicadores[c].unidad,
					calculado: !!f.indicadores[c].es_derivado,
					pais: f.paisEducacion?.[c] ?? {},
					corte: (f.indicadores[c] as { corte?: string | null }).corte ?? ''
				}))
				.sort((a, b) => a.apertura.length - b.apertura.length || orden.compare(texto(a.apertura), texto(b.apertura)));
			const inicial = total ?? cs.find((c) => f.indicadores[c].familia === c) ?? ordenados[0].codigo;
			return { etiqueta: i.medida || inicialEnMayuscula(i.unidad), inicial, series: ordenados };
		});
	const peso = (m: MedidaEducacion) => (m.series.some((s) => s.codigo === principal) ? 0 : m.series[0].calculado ? 1 : 2);
	medidas.sort((a, b) => peso(a) - peso(b)); // estable: entre iguales, el orden del catálogo
	// un resumen que no está en ninguna medida no se puede volver a elegir: el cuadro queda sin «Ver por»
	return principal && medidas.length && peso(medidas[0]) !== 0 ? [] : medidas;
}

const medidaDe = (c: CuadroEducacion, codigo: string) => c.medidas?.find((m) => m.series.some((s) => s.codigo === codigo));

/** El indicador que se dibuja: el elegido, si es de este cuadro; si no, su total o la primera apertura (D-M14.8). */
export function elegidoEducacion(c: CuadroEducacion, codigo: string | null): string | null {
	if (codigo && medidaDe(c, codigo)) return codigo;
	return c.principal?.observacion.indicador ?? c.medidas?.[0]?.inicial ?? null;
}

/** El cuadro con la serie elegida en el resumen y el gráfico. El total del cuadro conserva sus tramos (AC-E30). */
export function vistaEducacion(c: CuadroEducacion, codigo: string | null): CuadroEducacion {
	const elegido = elegidoEducacion(c, codigo);
	if (!elegido || elegido === c.principal?.observacion.indicador) return c;
	const s = medidaDe(c, elegido)!.series.find((x) => x.codigo === elegido)!;
	const ultimo = s.serie.at(-1)!;
	const previo = s.serie.at(-2);
	const tramos = [s.serie.map((o) => ({ anio: o.periodo, valor: o.valor!, indicador: elegido }))];
	return {
		...c,
		anio: ultimo.periodo,
		principal: { observacion: ultimo, etiqueta: s.etiqueta, unidad: s.unidad, calculado: s.calculado },
		anterior: previo ? { anio: previo.periodo, valor: previo.valor! } : null,
		pais: s.pais[ultimo.periodo] ?? null,
		tramos,
		cortes: s.corte ? [s.corte] : [],
		seriePais: comparableConPais(s.unidad) ? seriePaisEducacion(tramos, { [elegido]: s.pais }) : []
	};
}

/** Lo elegido, en palabras: «No promovidos, Rural»; vacío en el valor que resume el cuadro. */
export function textoElegido(c: CuadroEducacion, codigo: string | null): string {
	const elegido = elegidoEducacion(c, codigo);
	const m = elegido && elegido !== c.principal?.observacion.indicador ? medidaDe(c, elegido) : undefined;
	if (!m) return '';
	const valores = m.series.find((s) => s.codigo === elegido)!.apertura.map((p) => p.valor);
	return [...(c.medidas!.length > 1 ? [m.etiqueta] : []), ...valores].join(', ');
}

/** AC-V61: los filtros del cuadro: «Medida», si tiene varias, y uno por dimensión de la medida elegida. */
export function filtrosEducacion(c: CuadroEducacion, codigo: string | null): FiltroVerPor[] {
	const elegido = elegidoEducacion(c, codigo);
	const medida = elegido ? medidaDe(c, elegido) : undefined;
	if (!medida) return [];
	const miembros = (m: MedidaEducacion) => m.series.map((s) => ({ codigo: s.codigo, familia: m.inicial, apertura: s.apertura }));
	const suyos = miembros(medida);
	// una dimensión que ofrece un solo valor no se muestra (AC-V61), salvo que sea la elegida, para poder volver. Pasa
	// cuando el MEC publica los otros solo cruzados (II-1.1.1: la privada, solo por oferta)
	const dimensiones = verPor(suyos, suyos.find((s) => s.codigo === elegido), () => true).filter(
		(d) => d.opciones.filter((o) => o.valor !== null).length > 1 || d.opciones.some((o) => o.activo && o.valor !== null)
	);
	if (c.medidas!.length < 2) return dimensiones;
	// cambiar de medida conserva la apertura si la otra también la publica; si no, va a su total y se anuncia
	const actual = medida.series.find((s) => s.codigo === elegido)!.apertura;
	const clave = (a: Apertura) => JSON.stringify(a.map((p) => [p.dimension, p.valor]).sort());
	const opciones = c.medidas!.map((m): OpcionVerPor => {
		const misma = m.series.find((s) => clave(s.apertura) === clave(actual));
		return {
			valor: m.etiqueta,
			etiqueta: m.etiqueta,
			codigo: misma?.codigo ?? m.inicial,
			activo: m === medida,
			reinicia: misma ? [] : actual.map((p) => p.dimension)
		};
	});
	return [{ dimension: 'Medida', opciones }, ...dimensiones];
}

/** Lo que se anuncia al elegir una opción que no conserva los otros filtros (AC-V39): «Sexo: Todos». */
export function anuncioReinicio(c: CuadroEducacion, o: OpcionVerPor): string {
	const apertura = medidaDe(c, o.codigo)?.series.find((s) => s.codigo === o.codigo)?.apertura ?? [];
	return o.reinicia.map((d) => `${d}: ${apertura.find((p) => p.dimension === d)?.valor ?? todasLas(d)}`).join(', ');
}
