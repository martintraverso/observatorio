// Lógica de las fichas (M7) sin DOM: secciones por tema, nota de suma no aditiva y cita.

import { NOMBRE_NIVEL, rotuloCodigo, type Captura, type Ficha, type FuenteRef, type Indicador, type Observacion, type Resumen } from '../datos.ts';
import { fecha, numero, porcentaje } from '../formato.ts';
import { codigoReferenciaIne } from '../mapa/estado.ts';
import { medidasEducacion, type MedidaEducacion } from './aperturas.ts';

/** Secciones de la ficha y los temas de indicadores que agrupan (SYSTEM.md §8). */
export const SECCIONES_FICHA = [
	{ id: 'poblacion', titulo: 'Población', temas: ['Población'] },
	{ id: 'vivienda', titulo: 'Vivienda y hogares', temas: ['Vivienda', 'Hogares'] },
	{ id: 'trabajo', titulo: 'Trabajo e ingresos', temas: ['Trabajo', 'Ingresos'] },
	{ id: 'pobreza', titulo: 'Pobreza', temas: ['Pobreza'] },
	{ id: 'educacion', titulo: 'Educación', temas: ['Educación'] },
	{ id: 'seguridad', titulo: 'Seguridad', temas: ['Seguridad'] }
] as const;

/**
 * AC-C27 (#414): las secciones que muestra una ficha. Seguridad va solo si hay datos en la ficha o en un nivel que la
 * contiene: mientras su fuente esté «en preparación» no se ofrece una sección vacía. Pobreza, igual, o si los hay en la
 * región del Interior (F6.7b, #485).
 */
export function seccionesDeFicha(f: Pick<Ficha, 'observaciones' | 'padres' | 'indicadores' | 'region'>): (typeof SECCIONES_FICHA)[number][] {
	return SECCIONES_FICHA.filter(
		(s) =>
			(s.id !== 'seguridad' && s.id !== 'pobreza') ||
			f.observaciones.some((o) => f.indicadores[o.indicador]?.tema === s.titulo) ||
			datosEnPadre(f, s.temas) !== null ||
			!!f.region?.temas.includes(s.titulo)
	);
}

const FUENTE_CENSO = 'ine_unidades_geoestadisticas_2023';
/** AC-C32 (#414): los valores del Censo de un nivel que contiene a la ficha; los demás están en la ficha de ese nivel. */
export function valoresDelCenso(padre: Pick<Resumen, 'valores'>, indicadores: Ficha['indicadores'], periodo = '2023'): [string, number][] {
	return Object.entries(padre.valores).flatMap(([codigo, v]) =>
		indicadores[codigo]?.fuente_id === FUENTE_CENSO && v[periodo] != null ? [[codigo, v[periodo]] as [string, number]] : []
	);
}

export const SIN_FUENTES = 'Todavía no hay fuentes cargadas para este tema.';

/** Observaciones de una sección de la ficha (las de sus temas), en el orden del catálogo. */
export function observacionesDeSeccion(f: Ficha, temas: readonly string[]): Observacion[] {
	// Los totales (…_total) primero; después, por nombre.
	const clave = (o: Observacion) => [o.indicador.endsWith('_total') ? 0 : 1, f.indicadores[o.indicador]?.nombre ?? o.indicador] as const;
	return f.observaciones
		.filter((o) => temas.includes(f.indicadores[o.indicador]?.tema ?? ''))
		.sort((a, b) => clave(a)[0] - clave(b)[0] || clave(a)[1].localeCompare(clave(b)[1], 'es'));
}

/**
 * F2.8c: separa los valores de un solo período (Censo) de las series (p. ej. trimestres móviles de la ECH),
 * agrupadas por indicador y en orden de período, para mostrarlas como gráfico (AC-L25).
 */
export function separarSeries(lista: Observacion[]): { puntuales: Observacion[]; series: Map<string, Observacion[]> } {
	const puntuales: Observacion[] = [];
	const series = new Map<string, Observacion[]>();
	for (const o of lista) {
		if (o.tipo_periodo === 'censo') puntuales.push(o);
		else series.set(o.indicador, [...(series.get(o.indicador) ?? []), o]);
	}
	for (const s of series.values()) s.sort((a, b) => a.periodo_fin.localeCompare(b.periodo_fin));
	return { puntuales, series };
}

export interface PuntoSerie {
	periodo: string;
	periodo_fin: string;
	valor: number;
}

/**
 * Puntos del gráfico: la serie del territorio y la del total del país tal como la publica la fuente, desde el
 * primer informe que la trae (decisión del mantenedor, #67). Nunca se suma territorios (SYSTEM.md §4).
 */
export function puntosSerie(
	territorio: Observacion[],
	pais: Ficha | null,
	indicador: string
): { periodos: string[]; territorio: PuntoSerie[]; pais: PuntoSerie[] } {
	const punto = (o: Observacion): PuntoSerie | null =>
		o.valor === null ? null : { periodo: o.periodo, periodo_fin: o.periodo_fin, valor: o.valor };
	const delPais = (pais?.observaciones ?? [])
		.filter((o) => o.indicador === indicador && o.tipo_periodo !== 'censo')
		.sort((a, b) => a.periodo_fin.localeCompare(b.periodo_fin));
	const periodos = territorio.map((o) => o.periodo);
	const enEje = new Set(periodos);
	return {
		periodos,
		territorio: territorio.map(punto).filter((p): p is PuntoSerie => p !== null),
		// solo los períodos del eje (los del territorio): lo que se dibuja es lo que se cuenta
		pais: delPais.map(punto).filter((p): p is PuntoSerie => p !== null && enEje.has(p.periodo))
	};
}

/** Valor de un indicador en un territorio resumido (padre o contenido). */
export function valorDe(r: Resumen, indicador: string, periodo: string): number | null {
	return r.valores[indicador]?.[periodo] ?? null;
}

/** "x % de <padre>": proporción del valor publicado del territorio sobre el del padre (no es una suma). */
export function partes(o: Observacion, f: Ficha): { texto: string; padre: Resumen }[] {
	if (o.valor === null) return [];
	return f.padres
		.map((p) => ({ p, v: valorDe(p, o.indicador, o.periodo) }))
		.filter(({ v }) => v !== null && v > 0)
		.map(({ p, v }) => ({ texto: `${porcentaje(o.valor! / v!)} de ${p.nombre}`, padre: p }))
		.reverse();
}

/**
 * AC-F4: en un departamento, si la suma de los valores publicados de sus secciones no coincide con el
 * valor publicado del departamento, el texto que lo explica. Solo para mostrar: nada se guarda ni se pinta.
 */
export function notaNoAditiva(f: Ficha, indicador = 'pob_total', periodo = '2023'): string | null {
	if (f.nivel !== 'departamento') return null;
	const propio = f.observaciones.find((o) => o.indicador === indicador && o.periodo === periodo)?.valor;
	const secciones = f.contenidos.seccion ?? [];
	const valores = secciones.map((s) => valorDe(s, indicador, periodo));
	if (propio == null || !secciones.length || valores.some((v) => v === null)) return null;
	const suma = valores.reduce<number>((a, v) => a + (v ?? 0), 0);
	if (suma === propio) return null;
	const nombre = f.indicadores[indicador]?.nombre.toLowerCase() ?? indicador;
	return (
		`La suma de las ${secciones.length} secciones (${numero(suma)} ${nombre}) no coincide con el total del ` +
		`departamento (${numero(propio)}): la diferencia es de ${numero(propio - suma)} (${porcentaje((propio - suma) / propio)}). ` +
		'El INE ubica a parte de las personas enumeradas por registros administrativos solo a nivel de localidad ' +
		'o de departamento, por eso la suma de unidades menores no coincide con el total de la unidad mayor. ' +
		'Cada valor se muestra tal como lo publica el INE para su nivel.'
	);
}

/** AC-F6: texto para citar la ficha. */
export function cita(f: Ficha, url: string, accedido: Date): string {
	const fuentes = [...new Set(Object.values(f.fuentes).map((x) => `${x.organismo}, ${x.nombre}`))].join('; ');
	return (
		`Observatorio Uruguay. «${f.nombre}» (${NOMBRE_NIVEL[f.nivel].toLowerCase()}, ${rotuloCodigo(f.nivel).replace('Código', 'código')} ${f.codigo}). ` +
		`Datos: ${fuentes}. ${url}. Consultado el ${fecha(accedido.toISOString())}.`
	);
}

/** URL del mapa con este territorio seleccionado. */
export function consultaMapa(t: { nivel: string; codigo: string }): string {
	const nivel = ['departamento', 'seccion', 'segmento'].includes(t.nivel) ? t.nivel : 'departamento';
	return `?indicador=pob_total&nivel=${nivel}&periodo=2023&territorio=${t.nivel}/${t.codigo}`;
}

/** Una fuente de la ficha con todas sus capturas, de la más reciente a la más vieja (AC-V18). */
export interface FuenteDeFicha {
	id: string;
	fuente: FuenteRef | undefined;
	capturas: Captura[];
	ultima: Captura;
}

/**
 * «Fuentes de esta ficha»: una entrada por fuente (no una por captura). La ECH tiene una captura por
 * informe mensual; repetir nombre y licencia en cada una alargaba la ficha a miles de px (V-14).
 */
export function fuentesDeFicha(f: Pick<Ficha, 'capturas' | 'fuentes'>): FuenteDeFicha[] {
	const grupos = new Map<string, Captura[]>();
	for (const c of Object.values(f.capturas)) grupos.set(c.fuente_id, [...(grupos.get(c.fuente_id) ?? []), c]);
	return [...grupos].map(([id, capturas]) => {
		const orden = [...capturas].sort((a, b) => b.fecha_proceso.localeCompare(a.fecha_proceso) || b.archivo.localeCompare(a.archivo));
		return { id, fuente: f.fuentes[id], capturas: orden, ultima: orden[0] };
	});
}

/**
 * AC-V24: si una sección no tiene datos al nivel de la ficha, el nivel más cercano que la contiene y sí los
 * tiene, con los temas que publica ahí («Trabajo: se publica por departamento → ver San José»). null si
 * ningún nivel que la contiene tiene datos de esos temas.
 */
export function datosEnPadre(f: Pick<Ficha, 'padres' | 'indicadores'>, temas: readonly string[]): { padre: Resumen; temas: string[] } | null {
	for (const padre of [...f.padres].reverse()) {
		// #227: los valores de educación van aparte; el padre avisa que los tiene (`educacion`)
		const conDatos = temas.filter(
			// F3.9c2b (#344): un valor calculado por el observatorio no es «se publica» ni tapa la región del INE (AC-I32)
			(t) =>
				(t === 'Educación' && padre.educacion) ||
				Object.keys(padre.valores).some((k) => !f.indicadores[k]?.es_calculado && f.indicadores[k]?.tema === t)
		);
		if (conDatos.length) return { padre, temas: conDatos };
	}
	return null;
}

/**
 * AC-I22 (F3.7a): temas de la sección que no tienen datos en la ficha ni en un nivel que la contiene, pero sí en la
 * región del Interior (p. ej. los ingresos de un departamento que no es Montevideo).
 */
export function datosEnRegion(
	f: Pick<Ficha, 'observaciones' | 'indicadores' | 'padres' | 'region' | 'educacion'>,
	temas: readonly string[]
): { region: NonNullable<Ficha['region']>; temas: string[] } | null {
	if (!f.region) return null;
	// F3.9c2b (#344): un valor calculado por el observatorio no reemplaza a la cifra del INE de la región (AC-I32)
	const propios = new Set(f.observaciones.filter((o) => !f.indicadores[o.indicador]?.es_calculado).map((o) => f.indicadores[o.indicador]?.tema));
	if (f.educacion) propios.add('Educación'); // #222: la propia, todavía sin cargar (va aparte, #227)
	const arriba = new Set(datosEnPadre(f, temas)?.temas ?? []);
	const enRegion = temas.filter((t) => !propios.has(t) && !arriba.has(t) && f.region!.temas.includes(t));
	return enRegion.length ? { region: f.region, temas: enRegion } : null;
}

/** AC-I23 (F3.7a): qué es cada región, en una frase. */
export const DESCRIPCION_REGION: Record<string, string> = {
	interior: 'Todos los departamentos salvo Montevideo.',
	'interior-5000': 'Las localidades de 5.000 o más habitantes de todos los departamentos salvo Montevideo.',
	'interior-menores': 'Las localidades de menos de 5.000 habitantes y las zonas rurales de todos los departamentos salvo Montevideo.'
};

/**
 * AC-V20: marcas del eje y en valores redondos (paso de 1, 2, 2,5 o 5 × 10ⁿ), como mucho 5 intervalos, que
 * cubren [min, max]. El eje va de la primera a la última marca. Con `enteros` (conteos, #362) el paso es al menos 1:
 * no hay «2,5 establecimientos».
 */
export function marcasRedondas(min: number, max: number, enteros = false): number[] {
	if (!Number.isFinite(min) || !Number.isFinite(max)) return [0, 1];
	if (!(max > min)) {
		if (enteros) return marcasRedondas(Math.max(0, min - 1), max + 1, true);
		const d = Math.abs(min) * 0.1 || 1;
		return marcasRedondas(min - d, max + d);
	}
	const potencia = 10 ** Math.floor(Math.log10((max - min) / 5));
	const e = 1e-9; // tolerancia de coma flotante
	const intervalos = (p: number) => Math.ceil(max / p - e) - Math.floor(min / p + e);
	// el paso redondo más chico que deja como mucho 5 intervalos una vez redondeados los extremos
	const paso = [1, 2, 2.5, 5, 10, 20, 25, 50].map((m) => m * potencia).find((p) => intervalos(p) <= 5 && (!enteros || Number.isInteger(p))) ?? 100 * potencia;
	const desde = Math.floor(min / paso + e) * paso;
	const hasta = Math.ceil(max / paso - e) * paso;
	const marcas: number[] = [];
	for (let v = desde; v <= hasta + paso / 2; v += paso) marcas.push(Number(v.toFixed(10)));
	return marcas;
}

/** AC-V20: índices de los períodos que llevan etiqueta en el eje x (n repartidos, el primero y el último incluidos). */
export function indicesEtiquetas(cantidad: number, n = 5): number[] {
	if (cantidad <= n) return Array.from({ length: cantidad }, (_, i) => i);
	return Array.from({ length: n }, (_, i) => Math.round((i * (cantidad - 1)) / (n - 1)));
}

/** AC-V20: decimales para mostrar juntos valores comparables (territorio y país): los del que más tiene (hasta 2). */
export function decimalesComunes(valores: number[]): number {
	return Math.min(2, Math.max(0, ...valores.map((v) => (String(v).split('.')[1] ?? '').length)));
}

/**
 * AC-V27: densidad de población (personas por km²). No es una observación: la calcula la app al mostrar la
 * ficha con la población del Censo y la superficie de la geometría del INE (decisión del mantenedor, #111).
 * null si falta alguno de los dos datos.
 */
export function densidad(personas: number | null, km2: number | null): number | null {
	if (personas === null || km2 === null || !(km2 > 0)) return null;
	return personas / km2;
}

/** F3.7b (AC-I21): las opciones de la serie de ingresos y el indicador que les corresponde. */
export interface OpcionesIngreso {
	medida: 'hogar' | 'pc';
	aguinaldo: boolean;
	valorLocativo: boolean;
	base: 'corrientes' | 'ene2005';
	frecuencia: 'trimestre' | 'anio';
}

/** Por defecto, la variante titular del INE: hogares, sin aguinaldo, sin valor locativo, corrientes (F3.1, #134). */
export const INGRESO_POR_DEFECTO: OpcionesIngreso = {
	medida: 'hogar',
	aguinaldo: false,
	valorLocativo: false,
	base: 'corrientes',
	frecuencia: 'trimestre'
};

/** Código del indicador. A precios de enero de 2005 el INE publica solo sin aguinaldo y sin valor locativo. */
export function indicadorIngreso(o: OpcionesIngreso): string {
	if (o.base === 'ene2005') return `ing_${o.medida}_medio_sagu_svl_ene2005`;
	return `ing_${o.medida}_medio_${o.aguinaldo ? 'cagu' : 'sagu'}_${o.valorLocativo ? 'cvl' : 'svl'}`;
}

/** Las observaciones del indicador elegido en la frecuencia elegida (trimestres o totales anuales). */
export function serieIngreso(series: Map<string, Observacion[]>, o: OpcionesIngreso): Observacion[] {
	return (series.get(indicadorIngreso(o)) ?? []).filter((x) => x.tipo_periodo === o.frecuencia);
}

// ---------------------------------------------------------------- educación (F4.7b1, #210)

/** Nivel educativo según el código del cuadro del anuario del MEC: II-<nivel>.<grupo>.<n>. */
export const NIVELES_EDUCATIVOS: Record<string, string> = {
	'1': 'Primera infancia e inicial',
	'2': 'Primaria',
	'3': 'Media básica',
	'4': 'Media superior',
	// M14.4a (#371): los capítulos del anuario que el select «Nivel» mostraba como «Nivel 5»…«Nivel 8» (R3)
	'5': 'Terciaria no universitaria',
	'6': 'Formación en educación',
	'7': 'Universitaria',
	'8': 'Otras ofertas educativas'
};
/** Grupo de AC-E27 según el segundo número del código: .1 centros, .2 estudiantes, .3 docentes. */
export const GRUPOS_EDUCACION: Record<string, string> = { '1': 'Centros', '2': 'Estudiantes', '3': 'Docentes' };

export interface ValorEducacion {
	observacion: Observacion;
	/** Qué mide dentro del cuadro: la apertura («FORMA DE ADMINISTRACIÓN/PÚBLICA/TOTAL») o el nombre de la tasa. */
	etiqueta: string;
	unidad: string;
	calculado: boolean;
}

export interface CuadroEducacion {
	cuadro: string;
	titulo: string;
	/** Año del último valor publicado del cuadro. */
	anio: string;
	/** El valor que resume el cuadro (la tasa total calculada, o el TOTAL publicado); null si el cuadro no tiene. */
	principal: ValorEducacion | null;
	/** Las demás aperturas del mismo año (van en el bloque plegable). */
	aperturas: ValorEducacion[];
	/** Pie del cuadro (notas, AC-E29). */
	nota: string;
	/** «Fuente: MEC, Anuario Estadístico de Educación 2024, cuadro II-2.2.1» (AC-E29). */
	fuente: string;
	/**
	 * F4.7b2 (#211): la serie del valor que resume el cuadro, año por año (misma regla y misma unidad que el último año),
	 * en tramos: cuando el resumen pasa a un indicador de otro concepto (AC-E13), empieza un tramo nuevo (AC-E30).
	 */
	tramos: { anio: string; valor: number; indicador: string }[][];
	/** Por qué se corta la serie (el motivo del registro, AC-E30); vacío si no se corta. */
	cortes: string[];
	/** AC-V50 (#278): los dos últimos años del cuadro (o el único) y la tabla de aperturas con esos años. */
	anios: string[];
	tabla: FilaApertura[];
	/** AC-V48 (#279): el título corto del cuadro (registro revisado) o, si no tiene, el del MEC. */
	tituloCorto: string;
	/** AC-V48: el valor anterior del mismo concepto (el punto anterior del último tramo) y su año; null si es el primero. */
	anterior: { anio: string; valor: number } | null;
	/** AC-V48: el total del país que publica la fuente para el valor principal en ese año; null si no se publica. */
	pais: number | null;
	/**
	 * M14.4b (#372, AC-V58): la serie del total del país que publica el MEC para los mismos indicadores, en los mismos
	 * tramos que `tramos` (el tramo i cubre desde su primer año hasta el anterior al primero del siguiente). Nunca se suma.
	 */
	seriePais: { anio: string; valor: number }[][];
	/** #354: el cuadro está en el índice de la ficha pero sus valores no llegaron (se piden al abrirlo). */
	pendiente?: boolean;
	/** M14.5 (#361, AC-V61): lo que se puede elegir con «Ver por», por medida. */
	medidas?: MedidaEducacion[];
}

/**
 * AC-V48 (#279): el cambio contra el año anterior, en palabras, con una flecha que es solo decoración (va con
 * aria-hidden): «0,9 puntos más que en 2023», «13 menos que en 2023», «sin cambios desde 2023» o «primer año con datos».
 */
export function cambioCuadro(
	valor: number | null,
	anterior: { anio: string; valor: number } | null,
	unidad: string,
	cortado = false
): { flecha: string; texto: string } {
	// revisión de #279: si el último año empieza otro concepto (AC-E30), hay años anteriores pero no comparables
	if (valor === null || !anterior) return { flecha: '', texto: cortado ? 'sin año anterior comparable (cambió la definición)' : 'primer año con datos' };
	const d = valor - anterior.valor;
	const umbral = unidad === '%' ? 0.05 : 0.5;
	if (Math.abs(d) < umbral) return { flecha: '', texto: `sin cambios desde ${anterior.anio}` };
	const n = new Intl.NumberFormat('es-UY', { maximumFractionDigits: unidad === '%' ? 1 : 0 }).format(Math.abs(d));
	const cuanto = unidad === '%' ? `${n} ${n === '1' ? 'punto' : 'puntos'}` : n;
	return { flecha: d > 0 ? '▲' : '▼', texto: `${cuanto} ${d > 0 ? 'más' : 'menos'} que en ${anterior.anio}` };
}

/** Una fila de la tabla de aperturas del detalle: el valor de cada uno de los dos últimos años (null si no hay). */
export interface FilaApertura {
	/** El indicador de la fila (también es la clave: dos aperturas pueden tener la misma etiqueta, II-2.2.12 por grado). */
	indicador: string;
	etiqueta: string;
	unidad: string;
	calculado: boolean;
	anterior: number | null;
	ultimo: number | null;
}

/**
 * AC-V50: las aperturas del último año con su valor del año anterior. El año anterior es el del **mismo indicador**
 * (el mismo corte, AC-E13): nunca se empareja por la etiqueta, que puede repetirse (revisión de #278: los grados de
 * II-2.2.12 tienen la misma etiqueta). Si el indicador no tiene ese año, null.
 */
export function tablaAperturas(ultimo: ValorEducacion[], anterior: ValorEducacion[]): FilaApertura[] {
	const previo = new Map(anterior.map((v) => [v.observacion.indicador, v.observacion.valor]));
	return [...ultimo]
		.sort((a, b) => a.etiqueta.localeCompare(b.etiqueta, 'es') || a.observacion.indicador.localeCompare(b.observacion.indicador))
		.map((v) => ({
			indicador: v.observacion.indicador,
			etiqueta: v.etiqueta,
			unidad: v.unidad,
			calculado: v.calculado,
			anterior: previo.get(v.observacion.indicador) ?? null,
			ultimo: v.observacion.valor
		}));
}

type IndicadorConCorte = { corte?: string | null };

/** El aviso de un corte de serie cuando el registro no dice el motivo (AC-E30). */
export const CORTE_SIN_MOTIVO = 'el anuario publica este total en otra columna; puede no medir lo mismo';

/** Un punto del gráfico del detalle, con su posición en el lienzo. */
export interface PuntoDetalle {
	anio: string;
	valor: number;
	cx: number;
	cy: number;
}

/**
 * M12.4a (#278, AC-V50): la geometría del gráfico de «Evolución y detalle». x por año (no por posición); y entre
 * marcas redondas (AC-V20), que pueden no empezar en 0 (`empiezaEnCero` lo dice para el pie). Cada tramo de otro
 * concepto (AC-E30) es una serie aparte, y dentro de un tramo la línea se parte donde falta un año. Las etiquetas del
 * eje x son al menos 4 años (todos si hay menos), parejas y sin pisarse (`aniosEtiqueta`).
 */
/**
 * F4.9d2 (#459, AC-V51): los años de los anuarios del MEC de los que salen los valores de una ficha: el archivo de cada
 * captura de educación («mec_anuario/2017.rar», «mec_anuario/2024.xlsx»). Cada valor lleva su captura, así que la serie
 * por institución 2020–2023, que se toma del anuario de 2024, cuenta como 2024.
 */
export function anuariosEducacion(capturas: Record<string, { fuente_id: string; archivo: string }>): string[] {
	const anios = Object.values(capturas)
		.filter((c) => c.fuente_id === 'mec_anuario_educacion')
		.map((c) => /(?:^|\/)(\d{4})\.(?:xlsx|rar)$/.exec(c.archivo)?.[1])
		.filter((a): a is string => !!a);
	return [...new Set(anios)].sort();
}

/** Separación mínima entre dos etiquetas de año del eje x («2024» a 12 px mide unos 30 px). */
export const SEPARACION_ANIOS = 44;

/**
 * F4.9d2 (#459, AC-V20): los años con etiqueta en el eje x, cada `paso` años contando desde el último (que siempre la
 * lleva): el paso más chico que deja `SEPARACION_ANIOS` entre etiquetas en `ancho` px, sin bajar de 4 etiquetas (todas
 * si hay menos años). Con 2017–2024 en el celular, 2018, 2020, 2022 y 2024; en escritorio, los ocho.
 */
export function aniosEtiqueta(a0: number, a1: number, ancho: number): number[] {
	const tramo = a1 - a0;
	if (tramo <= 0) return [a1];
	const cuantas = (paso: number) => Math.floor(tramo / paso) + 1;
	let paso = 1;
	while (cuantas(paso + 1) >= 4 && (paso * ancho) / tramo < SEPARACION_ANIOS) paso++;
	return Array.from({ length: cuantas(paso) }, (_, i) => a1 - i * paso).reverse();
}

export function geometriaDetalle(
	tramos: { anio: string; valor: number }[][],
	ancho: number,
	alto: number,
	m: { izq: number; der: number; arriba: number; abajo: number }
): {
	series: { tramo: number; puntos: PuntoDetalle[] }[];
	marcasY: { valor: number; y: number }[];
	etiquetasX: { anio: string; x: number }[];
	empiezaEnCero: boolean;
} {
	const pts = tramos.flat();
	if (!pts.length) return { series: [], marcasY: [], etiquetasX: [], empiezaEnCero: true };
	const anios = [...new Set(pts.map((p) => Number(p.anio)))].sort((a, b) => a - b);
	const [a0, a1] = [anios[0], anios.at(-1)!];
	const vs = pts.map((p) => p.valor);
	const marcas = marcasRedondas(Math.min(...vs), Math.max(...vs), vs.every(Number.isInteger));
	const [y0, y1] = [marcas[0], marcas.at(-1)!];
	const x = (a: number) => m.izq + ((a - a0) * (ancho - m.izq - m.der)) / Math.max(1, a1 - a0);
	const y = (v: number) => alto - m.abajo - ((v - y0) * (alto - m.arriba - m.abajo)) / (y1 - y0 || 1);
	const series: { tramo: number; puntos: PuntoDetalle[] }[] = [];
	tramos.forEach((t, i) => {
		let actual: PuntoDetalle[] = [];
		t.forEach((p, k) => {
			if (k > 0 && Number(p.anio) - Number(t[k - 1].anio) > 1) {
				series.push({ tramo: i, puntos: actual });
				actual = [];
			}
			actual.push({ ...p, cx: x(Number(p.anio)), cy: y(p.valor) });
		});
		if (actual.length) series.push({ tramo: i, puntos: actual });
	});
	const etiquetas = aniosEtiqueta(a0, a1, ancho - m.izq - m.der);
	return {
		series,
		marcasY: marcas.map((v) => ({ valor: v, y: y(v) })),
		etiquetasX: [...new Set(etiquetas)].map((a) => ({ anio: String(a), x: x(a) })),
		empiezaEnCero: y0 <= 0
	};
}

/**
 * M14.6 (#362, AC-V20): la altura (línea de base) del valor escrito en el primer o el último punto: el lugar libre más
 * cercano, arriba o abajo, sin tapar ninguna línea, a menos de `TOPE_ROTULO` px del punto y sin pasar al otro lado de la
 * línea del país (`otras`): ahí se leería como un valor del país. Si no hay, queda pegado al punto, con su halo: donde no
 * tape al país y, si tampoco se puede, arriba. `hacia` es 1 si el texto va a la derecha del punto y -1 si va a la izquierda.
 */
export function alturaRotulo(
	p: { cx: number; cy: number },
	ancho: number,
	hacia: 1 | -1,
	propias: { cx: number; cy: number }[][],
	otras: { cx: number; cy: number }[][],
	limites: { arriba: number; abajo: number }
): number {
	const [x0, x1] = hacia === 1 ? [p.cx, p.cx + ancho] : [p.cx - ancho, p.cx];
	// el tramo vertical que ocupa cada segmento (o punto suelto) dentro del ancho del texto
	const ocupado = (series: { cx: number; cy: number }[][]) =>
		series.flatMap((s) =>
			s.flatMap((a, i) => {
				const b = s[i + 1] ?? a;
				const [d, h] = [Math.max(x0, a.cx), Math.min(x1, b.cx)];
				if (d > h) return [];
				const y = (x: number) => (b.cx === a.cx ? a.cy : a.cy + ((b.cy - a.cy) * (x - a.cx)) / (b.cx - a.cx));
				return [[Math.min(y(d), y(h)), Math.max(y(d), y(h))]];
			})
		);
	const ALTO = 11; // alto de las cifras sobre la línea de base
	const RADIO = 4; // el del punto, con su borde
	const [mias, ajenas] = [ocupado(propias), ocupado(otras)];
	const entra = (y: number) => y - ALTO >= limites.arriba && y <= limites.abajo;
	const tapa = (y: number, zonas: number[][]) => zonas.some(([a, b]) => y > a - RADIO && y - ALTO < b + RADIO);
	const cruza = (y: number) => ajenas.some(([a, b]) => (y < p.cy ? a < p.cy && b > y : b > p.cy && a < y - ALTO));
	const bien = (y: number) => entra(y) && !tapa(y, ajenas) && !cruza(y);
	const [arriba, abajo] = [p.cy - 9, p.cy + 19];
	for (let k = 0; k <= TOPE_ROTULO - 9; k++) {
		const y = [arriba - k, abajo + k].find((c) => bien(c) && !tapa(c, mias));
		if (y !== undefined) return y;
	}
	return [arriba, abajo].find(bien) ?? arriba;
}

const TOPE_ROTULO = 28;

/**
 * M14.4b (#372, respuesta del mantenedor): la línea del país solo va cuando las dos series se leen en un mismo eje: un
 * porcentaje, una tasa o un promedio («alumnos por grupo»). Con un conteo (estudiantes, docentes…) el país es cientos de
 * veces el territorio y su línea dejaría plana la del territorio; ahí el país queda en la línea de resumen.
 */
export function comparableConPais(unidad: string): boolean {
	return unidad === '%' || / por /.test(unidad);
}

/**
 * M14.4b (#372, AC-V58): el total del país de cada tramo, con el indicador del tramo (el que publica el MEC para el
 * país; nunca una suma). El primer tramo toma también los años anteriores y cada uno llega hasta el año antes del
 * siguiente: un año en el que solo el país tiene valor queda como un punto suelto.
 */
export function seriePaisEducacion(
	tramos: { anio: string; indicador: string }[][],
	pais: Record<string, Record<string, number>>
): { anio: string; valor: number }[][] {
	const inicios = tramos.map((t) => Number(t[0]?.anio ?? Infinity));
	return tramos.map((t, i) => {
		const ind = t[0]?.indicador;
		const serie = (ind && pais[ind]) || {};
		const desde = i === 0 ? -Infinity : inicios[i];
		const hasta = i + 1 < inicios.length ? inicios[i + 1] : Infinity;
		return Object.keys(serie)
			.filter((a) => Number(a) >= desde && Number(a) < hasta && Number.isFinite(serie[a]))
			.sort()
			.map((a) => ({ anio: a, valor: serie[a] }));
	});
}

/** La ruta de la columna de origen de un indicador del anuario («FORMA DE ADMINISTRACIÓN/PÚBLICA/TOTAL»). */
function rutaEducacion(ind: { columna_origen: string }): string {
	return ind.columna_origen.split(' · ').slice(1).join(' · ');
}

/** Siglas que aparecen en las aperturas del anuario: quedan en mayúsculas. */
const SIGLAS = new Set(['ANEP', 'CAIF', 'CEIP', 'CENFORES', 'CES', 'CETP', 'DGEIP', 'DGES', 'DGETP', 'INAU', 'JICI', 'MEC', 'UTU']);

/** «FORMA DE ADMINISTRACIÓN/PÚBLICA/TOTAL» → «Forma de administración · Pública · Total»: legible, sin cambiar palabras. */
export function rutaLegible(ruta: string): string {
	return ruta
		.split(/\/(?![^(]*\))/) // «(s/cont. educativa)»: la barra dentro de un paréntesis no separa tramos
		.map((t) => t.trim())
		// «CENFORES - INAU»: un tramo hecho solo de siglas queda como está
		.map((t) => (t === t.toUpperCase() && /\p{L}{2}/u.test(t) && !t.split(/[^\p{L}]+/u).filter(Boolean).every((w) => SIGLAS.has(w)) ? t.charAt(0) + t.slice(1).toLowerCase() : t))
		.join(' · ');
}

type IndicadorEducacion = { columna_origen: string; nombre: string; es_derivado?: boolean; formula?: string };

/**
 * Lo que mide un indicador del anuario dentro de su cuadro: su apertura legible. Una tasa de promoción calculada toma
 * la apertura del indicador «promovidos» de su fórmula (con la ortografía del archivo), sin los tramos de rendimiento,
 * para que dos tasas del mismo cuadro nunca se llamen igual.
 */
function etiquetaEducacion(ind: IndicadorEducacion, indicadores: Record<string, IndicadorEducacion>): string {
	if (!ind.es_derivado) {
		// la categoría de un indicador con «__» (p. ej. «— diurna») va en el nombre: sin ella, dos columnas se leerían igual
		const categoria = ind.nombre.includes(' — ') ? ind.nombre.split(' — ').at(-1) : '';
		return (rutaLegible(rutaEducacion(ind)) || ind.nombre) + (categoria ? ` — ${categoria}` : '');
	}
	const prom = indicadores[(ind.formula ?? '').split(' / ')[0].trim()];
	if (!prom || !/tasa de promoci/i.test(ind.nombre)) return ind.nombre;
	const tramos = rutaEducacion(prom)
		.split('/')
		.filter((t) => !/^(rendimiento( escolar| educativo)?|promovidos?)$/i.test(t.trim()));
	const apertura = rutaLegible(tramos.filter((t) => t.trim().toUpperCase() !== 'TOTAL').join('/'));
	return apertura ? `Tasa de promoción · ${apertura}` : 'Tasa de promoción (total)';
}

/** El id de la tasa de promoción total de un cuadro: solo «total» o «rendimiento» entre el código y la tasa. */
const TASA_TOTAL = /^edu_ii_\d+_\d+_\d+_(total_)?(rendimiento(_escolar)?_)?tasa_promocion(_total)?$/;

/**
 * AC-E27 / AC-E29 (decisión del mantenedor en #210: una fila por cuadro, con el detalle plegado): los valores de
 * educación de la ficha agrupados por nivel educativo, grupo (centros, estudiantes, docentes) y cuadro, con el valor
 * que resume cada cuadro en su último año, sus aperturas, la nota del cuadro y la fuente con el año del anuario.
 */
export function cuadrosEducacion(
	f: Pick<Ficha, 'observaciones' | 'indicadores' | 'capturas' | 'cuadrosEducacion' | 'paisEducacion' | 'listaEducacion'>
): { nivel: string; grupos: { grupo: string; cuadros: CuadroEducacion[] }[] }[] {
	const porCuadro = new Map<string, Observacion[]>();
	const avisos = new Map<string, Set<string>>();
	for (const o of f.observaciones) {
		const oculto = f.indicadores[o.indicador];
		if (oculto?.cuadro && oculto.en_seccion === false && oculto.aviso_seccion)
			avisos.set(oculto.cuadro, (avisos.get(oculto.cuadro) ?? new Set()).add(oculto.aviso_seccion));
		const i = f.indicadores[o.indicador];
		// #381: un indicador con `en_seccion: false` no se muestra (sigue en el CSV de la ficha)
		if (i?.cuadro && i.tema === 'Educación' && i.en_seccion !== false) {
			if (!porCuadro.has(i.cuadro)) porCuadro.set(i.cuadro, []);
			porCuadro.get(i.cuadro)!.push(o); // #354: sin copiar la lista en cada valor (era cuadrático)
		}
	}
	const cuadros: (CuadroEducacion & { nivel: string; grupo: string })[] = [];
	for (const [cuadro, lista] of porCuadro) {
		const m = /^II-(\d+)\.(\d+)\./.exec(cuadro);
		if (!m) continue;
		const anios = [...new Set(lista.map((o) => o.periodo))].sort();
		const anio = anios.at(-1)!;
		const valoresDe = (a: string): ValorEducacion[] =>
			lista
				.filter((o) => o.periodo === a)
				.map((o) => {
					const ind = f.indicadores[o.indicador];
					return { observacion: o, etiqueta: etiquetaEducacion(ind, f.indicadores), unidad: ind.unidad, calculado: !!ind.es_derivado };
				});
		// El resumen, solo si es único: la tasa de promoción total calculada (rendimiento); si no, el total publicado del
		// cuadro («TOTAL» o «TOTAL GENERAL», o el total de su única dimensión, «FORMA DE ADMINISTRACIÓN/TOTAL»). Nunca una suma (§4).
		const unico = (xs: ValorEducacion[]) => (xs.length === 1 ? xs[0] : null);
		const rutaDe = (v: ValorEducacion) => rutaEducacion(f.indicadores[v.observacion.indicador]);
		const resumenDe = (vs: ValorEducacion[]) => {
			const publicados = vs.filter((v) => !v.calculado);
			return (
				unico(vs.filter((v) => v.calculado && TASA_TOTAL.test(v.observacion.indicador))) ??
				unico(publicados.filter((v) => /^TOTAL( GENERAL)?$/.test(rutaDe(v)))) ??
				unico(publicados.filter((v) => /^[^/]+\/TOTAL( GENERAL)?$/.test(rutaDe(v)))) ??
				null
			);
		};
		const valores = valoresDe(anio);
		const principal = resumenDe(valores);
		// La serie del resumen: un tramo nuevo cada vez que el resumen pasa a otro indicador (AC-E30). No se supone que dos
		// ids distintos midan lo mismo: el motivo es el del registro (AC-E13) o, si no lo hay, el aviso general.
		const tramos: { anio: string; valor: number; indicador: string }[][] = [];
		const cortes = new Set<string>();
		if (principal) {
			let previo: string | null = null;
			for (const a of anios) {
				const r = resumenDe(valoresDe(a));
				if (!r || r.unidad !== principal.unidad || r.observacion.valor === null) continue;
				const ind = r.observacion.indicador;
				const corte = (k: string) => (f.indicadores[k] as IndicadorConCorte | undefined)?.corte || '';
				if (previo === null || ind !== previo) {
					if (previo !== null) {
						const motivos = [corte(previo), corte(ind)].filter(Boolean);
						for (const c of motivos.length ? motivos : [CORTE_SIN_MOTIVO]) cortes.add(c);
					}
					tramos.push([]);
				}
				tramos.at(-1)!.push({ anio: a, valor: r.observacion.valor, indicador: ind });
				previo = ind;
			}
		}
		const base = Object.keys(f.indicadores).find((k) => f.indicadores[k].cuadro === cuadro && !f.indicadores[k].es_derivado);
		const titulo = (base ? f.indicadores[base].nombre.split(': ')[0] : cuadro).replace(/ según departamento$/i, '');
		const archivo = f.capturas[(principal ?? valores[0]).observacion.captura_id]?.archivo ?? '';
		const anioAnuario = /(\d{4})\.\w+$/.exec(archivo)?.[1] ?? anio;
		cuadros.push({
			cuadro,
			titulo,
			anio,
			principal,
			aperturas: valores.filter((v) => v !== principal).sort((a, b) => a.etiqueta.localeCompare(b.etiqueta, 'es')),
			// AC-V50: las aperturas en tabla, con los dos últimos años del cuadro (filas = apertura)
			anios: anios.slice(-2),
			tabla: tablaAperturas(valores.filter((v) => v !== principal), anios.length > 1 ? valoresDe(anios.at(-2)!) : []),
			tituloCorto: f.cuadrosEducacion?.[cuadro] ?? titulo,
			anterior: (() => {
				const t = tramos.at(-1) ?? [];
				const p = t.at(-1)?.anio === anio ? t.at(-2) : undefined; // el anterior del mismo concepto (AC-E30)
				return p ? { anio: p.anio, valor: p.valor } : null;
			})(),
			pais: principal ? (f.paisEducacion?.[principal.observacion.indicador]?.[anio] ?? null) : null,
			// #381: lo que el cuadro no muestra se dice al pie, con su motivo
			nota: [(base && f.indicadores[base].nota) || '', ...(avisos.get(cuadro) ?? [])].filter(Boolean).join(' '),
			fuente: `Fuente: MEC, Anuario Estadístico de Educación ${anioAnuario}, cuadro ${cuadro}`,
			tramos,
			seriePais: principal && comparableConPais(principal.unidad) ? seriePaisEducacion(tramos, f.paisEducacion ?? {}) : [],
			cortes: [...cortes],
			medidas: medidasEducacion(f, lista, anio, principal?.observacion.indicador, (c) => etiquetaEducacion(f.indicadores[c], f.indicadores)),
			nivel: NIVELES_EDUCATIVOS[m[1]] ?? `Nivel ${m[1]}`,
			grupo: GRUPOS_EDUCACION[m[2]] ?? 'Otros'
		});
	}
	// #354: los cuadros del índice que todavía no llegaron van en la lista, para elegirlos (se piden al abrirlos)
	for (const [cuadro, l] of Object.entries(f.listaEducacion ?? {})) {
		const m = /^II-(\d+)\.(\d+)\./.exec(cuadro);
		if (porCuadro.has(cuadro) || l.en_seccion === false || l.vacio || !m) continue;
		cuadros.push({
			cuadro,
			titulo: l.titulo,
			anio: '',
			principal: null,
			aperturas: [],
			anios: [],
			tabla: [],
			tituloCorto: f.cuadrosEducacion?.[cuadro] ?? l.titulo,
			anterior: null,
			pais: null,
			nota: '',
			fuente: `Fuente: MEC, Anuario Estadístico de Educación ${l.anuario}, cuadro ${cuadro}`,
			tramos: [],
			seriePais: [],
			cortes: [],
			pendiente: true,
			nivel: NIVELES_EDUCATIVOS[m[1]] ?? `Nivel ${m[1]}`,
			grupo: GRUPOS_EDUCACION[m[2]] ?? 'Otros'
		});
	}
	const orden = (c: string) => c.split(/[-.]/).slice(1).map(Number);
	cuadros.sort((a, b) => {
		const [x, y] = [orden(a.cuadro), orden(b.cuadro)];
		for (let i = 0; i < Math.max(x.length, y.length); i++) if ((x[i] ?? 0) !== (y[i] ?? 0)) return (x[i] ?? 0) - (y[i] ?? 0);
		return 0;
	});
	const salida: { nivel: string; grupos: { grupo: string; cuadros: CuadroEducacion[] }[] }[] = [];
	// M14.4d (#374, D-M14.5): en la ficha del país, la serie nacional de matrícula es la primera entrada del gráfico
	const matricula = matriculaDelSistema(f);
	if (matricula.length) salida.push({ nivel: matricula[0].nivel, grupos: [{ grupo: matricula[0].grupo, cuadros: matricula }] });
	for (const c of cuadros) {
		let n = salida.find((x) => x.nivel === c.nivel);
		if (!n) salida.push((n = { nivel: c.nivel, grupos: [] }));
		let g = n.grupos.find((x) => x.grupo === c.grupo);
		if (!g) n.grupos.push((g = { grupo: c.grupo, cuadros: [] }));
		g.cuadros.push(c);
	}
	return salida;
}

/** M14.4a (AC-V54, R1): un cuadro con al menos un valor publicado (el resumen, su serie o una apertura). */
export function cuadroConValores(c: CuadroEducacion): boolean {
	return (
		!!c.pendiente ||
		(c.principal !== null && c.principal.observacion.valor !== null) ||
		c.tramos.some((t) => t.length > 0) ||
		c.tabla.some((f) => f.ultimo !== null || f.anterior !== null)
	);
}

/**
 * M14.4a (#371, AC-V54): las opciones de los selects «Nivel» y «Cuadro» de la sección Educación: los niveles y grupos
 * en el orden del anuario, solo con los cuadros que tienen valores (R1); un nivel sin ninguno no se ofrece.
 */
export function opcionesEducacion(
	niveles: { nivel: string; grupos: { grupo: string; cuadros: CuadroEducacion[] }[] }[]
): { nivel: string; grupos: { grupo: string; cuadros: CuadroEducacion[] }[] }[] {
	return niveles
		.map((n) => ({
			nivel: n.nivel,
			grupos: n.grupos.map((g) => ({ grupo: g.grupo, cuadros: g.cuadros.filter(cuadroConValores) })).filter((g) => g.cuadros.length)
		}))
		.filter((n) => n.grupos.length);
}

/** AC-E28: lo que dice una ficha sin datos propios de un tema que se publica en un nivel que la contiene. */
export function textoEnPadre(temas: string[], nivelPadre: string): string {
	// Educación se publica solo por departamento (y país e Interior): el texto lo dice así (AC-E28).
	if (temas.length === 1 && temas[0] === 'Educación' && nivelPadre === 'departamento') return 'Educación: datos por departamento';
	// AC-C27: los niveles donde hay datos de delitos, no solo el que contiene a la ficha
	if (temas.length === 1 && temas[0] === 'Seguridad') return 'Seguridad: datos por departamento, seccional policial y barrio';
	// #485: el INE publica la pobreza de Montevideo y de las regiones, no la de cada departamento
	if (temas.length === 1 && temas[0] === 'Pobreza' && nivelPadre === 'departamento') return 'Pobreza: se publica para Montevideo';
	return `${temas.join(' e ')}: se publica por ${(NOMBRE_NIVEL[nivelPadre as keyof typeof NOMBRE_NIVEL] ?? nivelPadre).toLowerCase()}`;
}

/** El código con el que la serie nacional de matrícula va en el select y en la URL (`#educacion?cuadro=matricula`). */
export const CUADRO_MATRICULA = 'matricula';
/** #374: una entrada por nivel de la hoja (respuesta del mantenedor), en el orden de NIVELES_SERIE. */
const MATRICULA_POR_NIVEL = [
	{ codigo: '', corto: 'Matrícula', total: 'Total del sistema' },
	{ codigo: 'inicial', corto: 'Matrícula en primera infancia e inicial', total: 'Total primera infancia e inicial' },
	{ codigo: 'primaria', corto: 'Matrícula en primaria', total: 'Total primaria' },
	{ codigo: 'media', corto: 'Matrícula en media', total: 'Total media' },
	{ codigo: 'terciaria', corto: 'Matrícula en terciaria', total: 'Total terciaria' }
];
/** Si un código de cuadro es una entrada de la hoja «Matrícula del sistema» (no un cuadro numerado del anuario). */
export const esMatricula = (cuadro: string | undefined): boolean => cuadro === CUADRO_MATRICULA || !!cuadro?.startsWith(`${CUADRO_MATRICULA}-`);
const HOJA_MATRICULA = /^Hoja MATRÍCULA DEL SISTEMA · /;

/**
 * M14.4d (#374, AC-V66): la serie nacional de matrícula 2002–2024 (hoja «MATRÍCULA DEL SISTEMA», sin número de cuadro;
 * solo la ficha del país la trae) como un cuadro más: nivel «Sistema educativo», cuadro «Matrícula». Resume el total
 * del sistema, con su serie en el gráfico; las demás series (por nivel, en el orden de `ordenSerieEducacion`) van en el
 * detalle con sus dos últimos años. null si la ficha no trae la serie.
 */
export function matriculaDelSistema(
	f: Pick<Ficha, 'observaciones' | 'indicadores' | 'capturas'>
): (CuadroEducacion & { nivel: string; grupo: string })[] {
	const codigos = Object.keys(f.indicadores).filter(
		(c) => !f.indicadores[c].cuadro && f.indicadores[c].tema === 'Educación' && HOJA_MATRICULA.test(f.indicadores[c].columna_origen)
	);
	const orden = ordenSerieEducacion(codigos, f.indicadores);
	const ruta = (c: string) => rutaEducacion(f.indicadores[c]);
	const obs = (c: string) =>
		f.observaciones.filter((o) => o.indicador === c && o.valor !== null).sort((a, b) => a.periodo.localeCompare(b.periodo));
	// la serie de cada nivel: su total y lo que abre (por ruta); lo que no cuelga de ningún nivel va con el total del sistema
	const nivelDe = (c: string) => NIVELES_SERIE.slice(1).find((n) => ruta(c) === n || ruta(c).startsWith(`${n}/`)) ?? NIVELES_SERIE[0];
	const salida: (CuadroEducacion & { nivel: string; grupo: string })[] = [];
	for (const [k, n] of NIVELES_SERIE.entries()) {
		const total = orden.find((c) => ruta(c) === n);
		const serie = total ? obs(total) : [];
		if (!total || !serie.length) continue;
		// el total del sistema muestra en su detalle los totales de cada nivel (su composición) y lo que no cuelga de ninguno
		const resto = orden.filter((c) => c !== total && (nivelDe(c) === n || (!k && NIVELES_SERIE.includes(ruta(c)))));
		const etiqueta = (c: string) => rutaLegible(k ? ruta(c).slice(n.length + 1) : ruta(c));
		const ultimo = serie.at(-1)!;
		const anio = ultimo.periodo;
		const previo = serie.at(-2) ?? null;
		const valor = (o: Observacion): ValorEducacion => ({ observacion: o, etiqueta: etiqueta(o.indicador), unidad: f.indicadores[o.indicador].unidad, calculado: false });
		const vigentes = resto.filter((c) => obs(c).some((o) => o.periodo === anio));
		// #374: las series que el anuario dejó de publicar no se pierden: van en una nota, con sus años
		const discontinuas = resto
			.map((c) => ({ c, os: obs(c) }))
			.filter((x) => x.os.length && !x.os.some((o) => o.periodo === anio))
			.map((x) => `${etiqueta(x.c)} (${x.os[0].periodo}–${x.os.at(-1)!.periodo})`);
		const ind = f.indicadores[total];
		const archivo = f.capturas[ultimo.captura_id]?.archivo ?? '';
		const nombre = MATRICULA_POR_NIVEL[k];
		salida.push({
			cuadro: k ? `${CUADRO_MATRICULA}-${nombre.codigo}` : CUADRO_MATRICULA,
			titulo: ind.nombre.split(': ')[0],
			anio,
			principal: { ...valor(ultimo), etiqueta: nombre.total }, // R3: no «TOTAL SISTEMA», como en el archivo
			aperturas: vigentes.flatMap((c) => obs(c).filter((o) => o.periodo === anio).map(valor)),
			anios: previo ? [previo.periodo, anio] : [anio],
			tabla: vigentes.map((c) => {
				const os = obs(c);
				return { indicador: c, etiqueta: etiqueta(c), unidad: f.indicadores[c].unidad, calculado: false,
					anterior: previo ? (os.find((o) => o.periodo === previo.periodo)?.valor ?? null) : null,
					ultimo: os.find((o) => o.periodo === anio)!.valor };
			}),
			tituloCorto: nombre.corto,
			anterior: previo ? { anio: previo.periodo, valor: previo.valor! } : null,
			pais: null,
			seriePais: [],
			nota: [ind.nota ?? '', discontinuas.length ? `Series que el anuario dejó de publicar: ${discontinuas.join('; ')}.` : ''].filter(Boolean).join(' '),
			fuente: `Fuente: MEC, Anuario Estadístico de Educación ${/(\d{4})\.\w+$/.exec(archivo)?.[1] ?? anio}, hoja «Matrícula del sistema»`,
			tramos: [serie.map((o) => ({ anio: o.periodo, valor: o.valor!, indicador: total }))],
			cortes: [],
			nivel: 'Sistema educativo',
			grupo: 'Estudiantes'
		});
	}
	return salida;
}

/** Niveles de la serie nacional de matrícula del anuario (hoja «MATRÍCULA DEL SISTEMA»), en orden (F4.7b3). */
const NIVELES_SERIE = ['TOTAL SISTEMA', 'Total Edu. en la Primera Infancia e Inicial', 'Total Educación Primaria', 'Total Educación Media', 'Total Educación Terciaria'];

/**
 * F4.7b3 (#212): orden de la serie nacional de matrícula 2002–2024 en la ficha del país. Primero el total del sistema,
 * después los totales por nivel educativo y, al final, lo demás; cada apertura justo después de lo que abre (por ruta).
 */
export function ordenSerieEducacion(codigos: string[], indicadores: Record<string, { columna_origen: string }>): string[] {
	const ruta = (c: string) => indicadores[c]?.columna_origen.split(' · ').slice(1).join(' · ') ?? c;
	const rango = (c: string) => {
		const i = NIVELES_SERIE.indexOf(ruta(c).split('/')[0]);
		return i === -1 ? NIVELES_SERIE.length : i;
	};
	return [...codigos].sort((a, b) => rango(a) - rango(b) || ruta(a).localeCompare(ruta(b), 'es'));
}

// ---------------------------------------------------------------- ingresos calculados (F3.9c2b, #344, AC-I32)

export interface IngresoCalculado {
	observacion: Observacion;
	indicador: Indicador;
	/** «Por hogar» o «Per cápita». */
	medida: string;
	/** La misma variante y período que publica el INE para el territorio (Montevideo), como referencia; si no, null. */
	referencia: Observacion | null;
}

/** Si un indicador lo calcula el observatorio con microdatos (regla 7 de §4): va aparte de la serie del INE. */
export const esCalculado = (f: Ficha, codigo: string): boolean => !!f.indicadores[codigo]?.es_calculado;

/** El último valor de cada ingreso calculado de la ficha (la pobreza calculada va en su sección, #485), por hogar primero, con la cifra del INE de referencia. */
export function ingresosCalculados(f: Ficha): IngresoCalculado[] {
	const ultimos = new Map<string, Observacion>();
	for (const o of f.observaciones) {
		if (!esCalculado(f, o.indicador) || f.indicadores[o.indicador].tema !== 'Ingresos' || o.valor === null) continue;
		const prev = ultimos.get(o.indicador);
		if (!prev || o.periodo_fin > prev.periodo_fin) ultimos.set(o.indicador, o);
	}
	return [...ultimos.values()]
		.map((o) => {
			const indicador = f.indicadores[o.indicador];
			const ref = codigoReferenciaIne(indicador);
			return {
				observacion: o,
				indicador,
				medida: o.indicador.includes('_pc_') ? 'Per cápita' : 'Por hogar',
				referencia:
					(ref && f.observaciones.find((x) => x.indicador === ref && x.periodo === o.periodo && x.valor !== null)) || null
			};
		})
		.sort((a, b) => a.medida.localeCompare(b.medida) * -1);
}

/** M14.4c (#373, D-M14.6): el fragmento que nombra el cuadro elegido de la sección Educación. */
export function fragmentoEducacion(cuadro: string): string {
	return `#educacion?cuadro=${cuadro}`;
}

/** El código de cuadro de un fragmento `#educacion?cuadro=<código>`, o null si el fragmento no es ese. */
export function cuadroDelFragmento(hash: string): string | null {
	let texto = hash;
	try {
		texto = decodeURIComponent(hash);
	} catch {
		return null; // un «%» suelto (un enlace cortado): no es un cuadro
	}
	return /^#educacion\?cuadro=([\w.-]+)$/.exec(texto)?.[1] ?? null;
}

/** AC-V65: el nivel y el cuadro que abre un código; null si el código no está en la ficha (cae al primer cuadro). */
export function elegirCuadro(
	niveles: { nivel: string; grupos: { cuadros: { cuadro: string }[] }[] }[],
	codigo: string | null
): { nivel: string; cuadro: string } | null {
	if (!codigo) return null;
	const n = niveles.find((x) => x.grupos.some((g) => g.cuadros.some((c) => c.cuadro === codigo)));
	return n ? { nivel: n.nivel, cuadro: codigo } : null;
}
