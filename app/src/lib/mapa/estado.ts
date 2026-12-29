// Lógica del mapa sin DOM (M6): temas, niveles según el catálogo (M11), clases de la coropleta y estado en la URL.

import type { Indicador } from '../datos.ts';
import { numero, publicado } from '../formato.ts';
import { ATRIBUCION_MAPA } from './colores.ts';

/** Temas de la app, en orden (SYSTEM.md §8). */
export const TEMAS = ['Población', 'Vivienda', 'Hogares', 'Trabajo', 'Ingresos', 'Pobreza', 'Educación', 'Seguridad'] as const;
export type Tema = (typeof TEMAS)[number];

/** Los temas que ofrece el mapa. Pobreza va solo si tiene indicadores: hasta que su fuente esté activa (F6.8) sería un
 * tema vacío (R1), como Seguridad en las fichas (AC-C27). */
export function temasDelMapa(indicadores: IndicadorMapa[]): Tema[] {
	return TEMAS.filter((t) => t !== 'Pobreza' || indicadores.some((i) => i.tema === t));
}

/** Un nivel del catálogo que escribe el pipeline en niveles.json (M11.1, AC-N1). */
export interface NivelCatalogo {
	id: string;
	etiqueta: string;
	/** Aclaración bajo la etiqueta en el selector, p. ej. «Solo Montevideo» (AC-V2). */
	ayuda: string | null;
	/** De grueso a fino (D2). */
	orden: number;
	/** Va al mapa (D1) y tiene capa en el PMTiles. */
	dibujable: boolean;
	/** Tiene capa en el PMTiles, vaya o no al selector (el mapa resalta ahí lo elegido en la búsqueda). */
	capa: boolean;
	/** Zoom desde el que la capa está en el PMTiles; null = desde el principio. */
	minzoom: number | null;
	/** Dónde tiene sentido encuadrar el nivel (AC-V7). */
	ambito: 'pais' | 'montevideo';
	/** Versión de la geometría del nivel (D7): «INE-2023», «MI-2025». Arma el id de cada territorio (AC-C30). */
	version_geo?: string;
	/** Niveles que contienen enteros a sus territorios (AC-N7, #202). */
	dentro_de: string[];
}

/** Un nivel del mapa: cualquier id del catálogo (M11.2: la app no tiene una lista fija, AC-N13). */
export type NivelMapa = string;

/** Los niveles que se pueden dibujar, en el orden del catálogo (capas del mapa). */
export function nivelesDibujables(catalogo: NivelCatalogo[]): NivelCatalogo[] {
	return catalogo.filter((n) => n.dibujable).sort((a, b) => a.orden - b.orden);
}

/** AC-N4: los niveles que ofrece el selector para un indicador: con datos y dibujables, en el orden del catálogo. */
export function nivelesOfrecidos(
	ind: { niveles: string[]; niveles_mapa?: string[] } | undefined,
	catalogo: NivelCatalogo[]
): NivelMapa[] {
	if (!ind) return [];
	// AC-N6 (#204): los niveles con valor en al menos 2 territorios (`niveles_mapa`, del pipeline); sin ese dato, los
	// niveles con datos.
	const conDatos = ind.niveles_mapa ?? ind.niveles;
	return nivelesDibujables(catalogo)
		.filter((n) => conDatos.includes(n.id))
		.map((n) => n.id);
}

/**
 * AC-N7: el nivel al cambiar de tema o indicador. Se conserva si se ofrece; si no, el más cercano de los niveles que
 * lo contienen (`dentro_de`, decisión del mantenedor en #202: de un barrio no se pasa a la seccional, que no lo
 * contiene); si ninguno se ofrece, el más grueso ofrecido. null si no se ofrece ninguno (solo país y región).
 */
export function nivelAlCambiar(actual: NivelMapa, ofrecidos: NivelMapa[], catalogo: NivelCatalogo[]): NivelMapa | null {
	if (!ofrecidos.length) return null;
	if (ofrecidos.includes(actual)) return actual;
	const orden = (id: string) => catalogo.find((n) => n.id === id)?.orden ?? Infinity;
	const contienen = catalogo.find((n) => n.id === actual)?.dentro_de ?? [];
	const padre = ofrecidos.filter((id) => contienen.includes(id)).sort((a, b) => orden(b) - orden(a))[0];
	return padre ?? [...ofrecidos].sort((a, b) => orden(a) - orden(b))[0];
}

/**
 * AC-V7 (M11.3): dónde se encuadra el mapa al elegir un nivel, según el catálogo y sin código por nivel:
 * los niveles solo de Montevideo, en Montevideo; los que no están dentro de un departamento (el departamento mismo),
 * en el país; los demás, en el departamento elegido (con el zoom mínimo del nivel, si tiene).
 */
export function encuadreNivel(catalogo: NivelCatalogo[], nivel: string): 'montevideo' | 'pais' | 'departamento' {
	const n = catalogo.find((c) => c.id === nivel);
	if (n?.ambito === 'montevideo') return 'montevideo';
	return n?.dentro_de.includes('departamento') ? 'departamento' : 'pais';
}

/** AC-C30 (#307): id de un territorio con la versión de geometría de su nivel («MI-2025/seccional_policial/1001»). */
export function idTerritorio(catalogo: NivelCatalogo[], nivel: string, codigo: string): string {
	return `${catalogo.find((n) => n.id === nivel)?.version_geo ?? 'INE-2023'}/${nivel}/${codigo}`;
}

/** AC-C3 (#307): la atribución del mapa nombra al MI cuando se ve la capa de seccionales. */
export function atribucionMapa(nivel: string | null): string {
	return nivel === 'seccional_policial' ? `${ATRIBUCION_MAPA} · Seccionales: Ministerio del Interior` : ATRIBUCION_MAPA;
}

/** Zoom desde el que se dibuja el nivel (0 si no tiene mínimo). Reemplaza la constante de los segmentos. */
export function zoomMinimo(catalogo: NivelCatalogo[], nivel: string): number {
	return catalogo.find((n) => n.id === nivel)?.minzoom ?? 0;
}

/** Etiqueta y ayuda del nivel en el selector (AC-V2), tomadas del catálogo. */
export function opcionNivel(catalogo: NivelCatalogo[], nivel: string): { etiqueta: string; ayuda?: string } {
	const n = catalogo.find((x) => x.id === nivel);
	return n ? { etiqueta: n.etiqueta, ...(n.ayuda ? { ayuda: n.ayuda } : {}) } : { etiqueta: nivel };
}

/** Lo que trae indicadores.json para cada indicador. */
export interface IndicadorMapa extends Indicador {
	tema: string;
	/** Niveles con datos (indicadores.json, AC-N2): cualquier id del catálogo, no una lista fija (AC-N13). */
	niveles: string[];
	/** Niveles con valor en al menos 2 territorios: los que pueden ir al mapa (AC-N6, #204). */
	niveles_mapa?: string[];
	/** Si va a la lista del mapa (de educación, solo las tasas calculadas, #213). */
	mapa?: boolean;
	/** Nivel educativo del cuadro del anuario («Primaria», «Media básica»…); vacío en los demás temas (#213). */
	grupo?: string;
	periodos: string[];
	/** M12.1b (AC-V34/V35): nombre para la lista (≤ 48), el código del total de su familia y su apertura ([] = total). */
	nombre_corto?: string;
	familia?: string;
	apertura?: { dimension: string; valor: string }[];
}

/** El código del total de la familia del indicador (él mismo si es un total o no tiene familia). */
export function familiaDe(ind: Pick<IndicadorMapa, 'codigo' | 'familia'> | undefined): string | undefined {
	return ind ? (ind.familia ?? ind.codigo) : undefined;
}

/** El nombre que va en la lista y en el selector del mapa (AC-V37): el corto, si lo tiene. */
export function etiquetaLista(ind: IndicadorMapa): string {
	return ind.nombre_corto ?? ind.nombre;
}

/**
 * AC-V40: la línea de detalle de un ítem de la lista, «% · por departamento»: la unidad y el nivel más detallado del
 * mapa (o «por región» si va a la comparación regional, AC-I20). El organismo va una sola vez, en la leyenda.
 */
export function detalleLista(ind: IndicadorMapa, catalogo: NivelCatalogo[]): string {
	const n = nivelesOfrecidos(ind, catalogo).at(-1);
	const o = n ? opcionNivel(catalogo, n) : null;
	const donde = o
		? `por ${minuscula(o.etiqueta)}${o.ayuda ? ` (${minuscula(o.ayuda)})` : ''}`
		: ind.niveles.includes('region')
			? 'por región'
			: 'para todo el país';
	return `${ind.unidad} · ${donde}`;
}

export function indicadoresDelTema(indicadores: IndicadorMapa[], tema: string): IndicadorMapa[] {
	return indicadores.filter((i) => i.tema === tema);
}

/** El indicador con que abre cada tema; si no está, el primero del tema. Educación: D3 (#214). Seguridad: AC-C24 (#313). */
export const INDICADOR_POR_DEFECTO: Record<string, string> = {
	Educación: 'edu_ii_2_2_13_rendimiento_escolar_tasa_promocion_total',
	Seguridad: 'crim_homicidios_tasa'
};

/** Orden de los niveles educativos en el selector (#214). */
const ORDEN_GRUPOS = ['Primera infancia e inicial', 'Primaria', 'Media básica', 'Media superior'];

export function indicadorInicialDelTema(indicadores: IndicadorMapa[], tema: string): IndicadorMapa | undefined {
	const del = indicadoresDelTema(indicadores, tema).filter((i) => familiaDe(i) === i.codigo); // #249: un total
	return del.find((i) => i.codigo === INDICADOR_POR_DEFECTO[tema]) ?? del[0];
}

/** AC-E26: los niveles educativos del tema (vacío si el tema no tiene grupos), en el orden del sistema educativo. */
export function gruposDelTema(indicadores: IndicadorMapa[], tema: string): string[] {
	const g = new Set(indicadoresDelTema(indicadores, tema).map((i) => i.grupo ?? '').filter(Boolean));
	return [...g].sort((a, b) => (ORDEN_GRUPOS.indexOf(a) + 1 || 99) - (ORDEN_GRUPOS.indexOf(b) + 1 || 99));
}

/**
 * Los ítems de la lista del mapa: del tema en el nivel educativo elegido (o todos, si el tema no tiene grupos), un ítem
 * por familia, su total (AC-V37, D-M12.2), en el orden del catálogo. Las aperturas se eligen con «Ver por» (M12.2b).
 */
export function indicadoresDelGrupo(indicadores: IndicadorMapa[], tema: string, grupo: string | null): IndicadorMapa[] {
	return indicadoresDelTema(indicadores, tema).filter((i) => (!grupo || i.grupo === grupo) && familiaDe(i) === i.codigo);
}

/** El nivel más detallado del mapa en que el indicador tiene datos, o null. */
export function nivelMasDetallado(ind: IndicadorMapa, catalogo: NivelCatalogo[]): NivelMapa | null {
	return nivelesOfrecidos(ind, catalogo).at(-1) ?? null;
}

/** Los temas que se publican por región (AC-I20, AC-PB26), con su concordancia. */
const SE_PUBLICA: Record<string, string> = { Ingresos: 'Los ingresos se publican', Pobreza: 'La pobreza se publica' };

/**
 * AC-N9 (M11.4): el mapa solo ofrece niveles con datos, así que nunca avisa «no se publica por…». Queda un aviso
 * solo para el indicador que no tiene ningún nivel en el mapa (AC-N6): lo que se publica por región (los ingresos de
 * la ECH, AC-I20) va con la comparación entre regiones; lo que solo tiene el total del país lo dice.
 */
export function avisoSinMapa(ind: IndicadorMapa, catalogo: NivelCatalogo[]): { mensaje: string; regional: boolean } | null {
	if (nivelesOfrecidos(ind, catalogo).length) return null;
	if (ind.niveles.includes('region')) {
		return { mensaje: `${SE_PUBLICA[ind.tema] ?? `«${ind.nombre}» se publica`} por región: País · Montevideo · Interior.`, regional: true };
	}
	return { mensaje: `«${ind.nombre}» se publica solo para todo el país: no hay datos por territorio para el mapa.`, regional: false };
}

/** AC-N6: cómo se muestra el selector de nivel según cuántos niveles ofrece el indicador. */
export function formaSelectorNivel(ofrecidos: NivelMapa[]): 'oculto' | 'texto' | 'lista' {
	return ofrecidos.length === 0 ? 'oculto' : ofrecidos.length === 1 ? 'texto' : 'lista';
}


/**
 * Si la fuente publica el total del país para este indicador: en este período ('periodo'), solo en otros
 * ('otros', p. ej. la ECH antes de 2025) o nunca ('nunca'). Nunca se calcula sumando territorios.
 */
export function totalDelPais(
	valoresPais: { indicadores: Record<string, Record<string, Record<string, number | null>>> } | null,
	indicador: string,
	periodo: string
): 'periodo' | 'otros' | 'nunca' {
	const porPeriodo = valoresPais?.indicadores[indicador];
	if (!porPeriodo || !Object.values(porPeriodo).some((v) => v.UY != null)) return 'nunca';
	return porPeriodo[periodo]?.UY != null ? 'periodo' : 'otros';
}

/** "Municipio (Montevideo)" -> "municipio (Montevideo)". */
export function minuscula(s: string): string {
	return s.charAt(0).toLowerCase() + s.slice(1);
}

// ---------------------------------------------------------------- período y fuente (AC-L24)

const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'set', 'oct', 'nov', 'dic'];

/** "2026-07/2026-09" -> "Trimestre móvil jul–set 2026"; "2025-12/2026-02" -> "Trimestre móvil dic 2025–feb 2026". */
export function etiquetaPeriodo(periodo: string): string {
	// F3.7b: trimestre calendario «2026-T3» -> «jul–set 2026»
	const t = /^(\d{4})-T([1-4])$/.exec(periodo);
	if (t) return `${MESES[(Number(t[2]) - 1) * 3]}–${MESES[Number(t[2]) * 3 - 1]} ${t[1]}`;
	// F5.y6 (#476): un semestre, «2026-S1» -> «primer semestre de 2026» (la victimización)
	const s = /^(\d{4})-S([12])$/.exec(periodo);
	if (s) return `${s[2] === '1' ? 'primer' : 'segundo'} semestre de ${s[1]}`;
	// F6.7b (#485): un mes, «2026-11» -> «nov 2026» (las líneas de pobreza)
	const mes = /^(\d{4})-(\d{2})$/.exec(periodo);
	if (mes) return MESES[Number(mes[2]) - 1] ? `${MESES[Number(mes[2]) - 1]} ${mes[1]}` : periodo;
	const m = /^(\d{4})-(\d{2})\/(\d{4})-(\d{2})$/.exec(periodo);
	if (!m) return periodo;
	const [, a1, m1, a2, m2] = m;
	const desde = MESES[Number(m1) - 1];
	const hasta = MESES[Number(m2) - 1];
	if (!desde || !hasta) return periodo;
	return a1 === a2 ? `Trimestre móvil ${desde}–${hasta} ${a2}` : `Trimestre móvil ${desde} ${a1}–${hasta} ${a2}`;
}

/**
 * "INE, ECH · Trimestre móvil jul–set 2026". Si el período es un año que la fuente ya nombra, no se repite:
 * "INE, Unidades geoestadísticas Censo 2023", no "… Censo 2023 · 2023" (AC-V17).
 */
export function fuenteYPeriodo(fuente: string, periodo: string): string {
	if (!periodo) return fuente;
	const yaEsta = /^\d{4}$/.test(periodo) && new RegExp(`(^|\\D)${periodo}(\\D|$)`).test(fuente);
	return yaEsta ? fuente : `${fuente} · ${periodo}`;
}

/** "INE, ECH" si el nombre de la fuente termina con su sigla entre paréntesis; si no, "INE, <nombre>". */
export function fuenteCorta(f: { organismo: string; nombre: string }): string {
	const siglas = (s: string) => /\(([^()]+)\)\s*$/.exec(s)?.[1];
	const org = siglas(f.organismo) ?? f.organismo;
	const nom = siglas(f.nombre) ?? f.nombre;
	// «MEC, MEC» no dice nada: si la sigla del nombre es la del organismo, va el nombre sin la sigla (#214)
	return nom === org ? `${org}, ${f.nombre.replace(/\s*\([^()]+\)\s*$/, '')}` : `${org}, ${nom}`;
}

// ---------------------------------------------------------------- clases (cuantiles)

export interface Clases {
	/** Límites superiores de cada clase salvo la última (n-1 cortes para n clases). */
	cortes: number[];
	min: number;
	max: number;
}

/** Hasta `n` clases por cuantiles; menos si hay pocos valores distintos. */
export function clasesCuantiles(valores: number[], n = 5): Clases | null {
	const v = valores.filter((x) => Number.isFinite(x)).sort((a, b) => a - b);
	if (!v.length) return null;
	const cortes: number[] = [];
	for (let k = 1; k < n; k++) {
		const c = v[Math.min(v.length - 1, Math.floor((k * v.length) / n))];
		if (c > (cortes.at(-1) ?? -Infinity) && c < v.at(-1)!) cortes.push(c);
	}
	return { cortes, min: v[0], max: v.at(-1)! };
}

/** Índice de clase (0..cortes.length) de un valor. */
export function clase(valor: number, c: Clases): number {
	let i = 0;
	while (i < c.cortes.length && valor > c.cortes[i]) i++;
	return i;
}

/**
 * Etiquetas de la leyenda en es-UY: "Hasta 1.234", "1.235 a 5.000", "Más de 5.000". Si los valores tienen
 * decimales (tasas, miles de personas), con un decimal y saltos de 0,1: "Hasta 59,4", "59,5 a 62,6".
 */
export function etiquetasLeyenda(c: Clases): string[] {
	const conDecimales = [c.min, c.max, ...c.cortes].some((v) => !Number.isInteger(v));
	const d = conDecimales ? 1 : undefined;
	const paso = conDecimales ? 0.1 : 1;
	const f = (v: number) => numero(v, d);
	if (!c.cortes.length) return [c.min === c.max ? f(c.min) : `${f(c.min)} a ${f(c.max)}`];
	return [
		c.min === 0 && c.cortes[0] === 0 ? '0' : `Hasta ${f(c.cortes[0])}`,
		...c.cortes.slice(1).map((corte, i) => `${f(c.cortes[i] + paso)} a ${f(corte)}`),
		`Más de ${f(c.cortes.at(-1)!)}`
	];
}

// ---------------------------------------------------------------- estado en la URL (AC-M5)

export interface EstadoMapa {
	indicador: string;
	nivel: NivelMapa;
	periodo: string;
	/** Territorio seleccionado: "seccion/1605", o null. */
	territorio: string | null;
}

/**
 * AC-M5 / AC-N8: el estado desde la URL. Un `nivel` que no se ofrece para el indicador (un enlace viejo o escrito a
 * mano) se cambia con la regla de AC-N7; la página reescribe la URL con replaceState, sin aviso.
 */
export function estadoDesdeUrl(params: URLSearchParams, indicadores: IndicadorMapa[], catalogo: NivelCatalogo[]): EstadoMapa {
	const ind = indicadores.find((i) => i.codigo === params.get('indicador')) ?? indicadores[0];
	const dibujables = nivelesDibujables(catalogo).map((n) => n.id);
	const pedido = params.get('nivel') ?? '';
	const base = catalogo.some((n) => n.id === pedido) ? pedido : (dibujables[0] ?? 'departamento');
	// Sin niveles dibujables para el indicador (solo país y región, AC-I20): queda el pedido si se dibuja, o el más grueso.
	const nivel =
		nivelAlCambiar(base, nivelesOfrecidos(ind, catalogo), catalogo) ?? (dibujables.includes(base) ? base : (dibujables[0] ?? 'departamento'));
	const periodo = ind?.periodos.includes(params.get('periodo') ?? '') ? params.get('periodo')! : (ind?.periodos.at(-1) ?? '');
	const t = params.get('territorio');
	const valido = t && /^[a-z_]+\/[0-9A-Za-z-]+$/.test(t) ? t : null;
	// AC-N8 + AC-V8: si el nivel se corrigió, el territorio sigue la regla de selección (nunca uno de otro nivel).
	const territorio = valido && nivel !== pedido ? territorioAlCambiarNivel(valido, nivel, catalogo) : valido;
	return { indicador: ind?.codigo ?? '', nivel, periodo, territorio };
}

/**
 * AC-V8 sin la ficha (al abrir desde la URL): el territorio se conserva si es del nivel; si el nivel nuevo lo contiene
 * (`dentro_de`) y el padre se sabe por el código, pasa al padre: sección y segmento → su departamento (los dos primeros
 * dígitos del código INE), lo de Montevideo → departamento 01. Si no, la selección se vacía.
 */
export function territorioAlCambiarNivel(territorio: string, nivel: NivelMapa, catalogo: NivelCatalogo[]): string | null {
	const [desde, codigo] = territorio.split('/');
	if (desde === nivel) return territorio;
	const origen = catalogo.find((n) => n.id === desde);
	if (nivel !== 'departamento' || !origen?.dentro_de.includes('departamento')) return null;
	if (origen.ambito === 'montevideo') return 'departamento/01';
	if (desde === 'seccion' || desde === 'segmento') return `departamento/${codigo.slice(0, 2)}`;
	return null;
}

export function urlDesdeEstado(e: EstadoMapa): string {
	const p = new URLSearchParams({ indicador: e.indicador, nivel: e.nivel, periodo: e.periodo });
	if (e.territorio) p.set('territorio', e.territorio);
	return `?${p.toString()}`;
}

/** AC-I20: los territorios de la comparación regional, en orden, con su nombre corto. */
export const COMPARACION_REGIONAL = [
	{ nivel: 'pais', codigo: 'UY', nombre: 'Total país' },
	{ nivel: 'departamento', codigo: '01', nombre: 'Montevideo' },
	{ nivel: 'region', codigo: 'interior', nombre: 'Interior' },
	{ nivel: 'region', codigo: 'interior-5000', nombre: 'Interior: localidades de 5.000 o más' },
	{ nivel: 'region', codigo: 'interior-menores', nombre: 'Interior: localidades pequeñas y rurales' }
] as const;

type PorIndicador = Record<string, Record<string, Record<string, number | null>>>;
export type ValoresNivel = { indicadores: PorIndicador; margenes?: PorIndicador };
type ValoresPorNivel = Partial<Record<string, ValoresNivel | null>>;

/** AC-I20: valor de cada territorio de la comparación para el indicador y el período (null si no está publicado), con
 * el margen de error que publica la fuente, si lo publica (AC-PB26). */
export function filasComparacion(valores: ValoresPorNivel, indicador: string, periodo: string) {
	return COMPARACION_REGIONAL.map((t) => ({
		...t,
		valor: valores[t.nivel]?.indicadores[indicador]?.[periodo]?.[t.codigo] ?? null,
		margen: valores[t.nivel]?.margenes?.[indicador]?.[periodo]?.[t.codigo] ?? null
	}));
}

// ---------------------------------------------------------------- «Ver por» (M12.2b, #250)

export interface OpcionVerPor {
	/** null = «Todas/Todos» (sin esa dimensión). */
	valor: string | null;
	etiqueta: string;
	/** El indicador que se dibuja al elegirla. */
	codigo: string;
	activo: boolean;
	/** Dimensiones que vuelven a «Todas» al elegirla porque la combinación no existe (AC-V39). */
	reinicia: string[];
}

export interface FiltroVerPor {
	dimension: string;
	opciones: OpcionVerPor[];
}

/** Lo que mira «Ver por» de un indicador: del mapa o de un cuadro de la ficha (M14.5, #361). */
type ConFamilia = Pick<IndicadorMapa, 'codigo' | 'familia' | 'apertura'>;

const DIMENSIONES_FEMENINAS = new Set(['Área', 'Administración']);

/** D8 (#313): dimensiones en las que el total de la familia es una opción más y no «Todos»: la tasa, frente a la cantidad. */
const TOTAL_CON_NOMBRE: Record<string, string> = { Medida: 'Tasa' };

/** «Todas» o «Todos» según la dimensión («Todas» las áreas, «Todos» los sexos), o el nombre del total («Tasa»). */
export function todasLas(dimension: string): string {
	if (TOTAL_CON_NOMBRE[dimension]) return TOTAL_CON_NOMBRE[dimension];
	return DIMENSIONES_FEMENINAS.has(dimension) ? 'Todas' : 'Todos';
}

/**
 * AC-V38/AC-V39 (#250): los filtros «Ver por» de la familia del indicador elegido. Una dimensión por cada una de sus
 * aperturas, con «Todas/Todos» primero y después solo los valores que existen en la familia y tienen datos en el nivel
 * y el período actuales (`conDatos`). Cada opción dice qué indicador dibuja; si la combinación con los otros filtros no
 * existe, va a la que más se parece y nombra las dimensiones que vuelven a «Todas» (nunca ofrece una que no existe).
 * Una dimensión con un solo valor no se muestra, salvo que sea la elegida (para poder volver al total) o que el total
 * sea también una opción («Medida»: Tasa | Cantidad, D8).
 */
export function verPor(indicadores: ConFamilia[], actual: ConFamilia | undefined, conDatos: (codigo: string) => boolean): FiltroVerPor[] {
	if (!actual) return [];
	const familia = familiaDe(actual);
	// toda la familia (también lo que no tiene datos en este período: el total de II-3.2.11 llega a 2023 y sus cortes
	// por sexo son de 2024); los valores que se ofrecen salen solo de los miembros con datos (y del elegido)
	const familiaEntera = indicadores.filter((i) => familiaDe(i) === familia);
	const aperturas = new Map(familiaEntera.map((i) => [i.codigo, Object.fromEntries((i.apertura ?? []).map((a) => [a.dimension, a.valor]))]));
	const conDatosAqui = new Set(familiaEntera.filter((i) => i.codigo === actual.codigo || conDatos(i.codigo)).map((i) => i.codigo));
	const elegido = aperturas.get(actual.codigo) ?? {};
	const dimensiones = [...new Set(familiaEntera.filter((i) => conDatosAqui.has(i.codigo)).flatMap((i) => (i.apertura ?? []).map((a) => a.dimension)))];
	// el miembro con exactamente esa combinación, o el que más coincide con ella (sin la dimensión si `valor` es null).
	// Un valor se ofrece solo si su destino tiene datos aquí; «Todas» siempre (es la vuelta al total), prefiriendo uno con
	// datos y, si no hay, el que más coincide aunque cambie el período (la página lo anuncia).
	function destino(dimension: string, valor: string | null): { codigo: string; reinicia: string[] } | null {
		const buscado: Record<string, string> = { ...elegido };
		if (valor === null) delete buscado[dimension];
		else buscado[dimension] = valor;
		let mejor: { codigo: string; reinicia: string[]; costo: number } | null = null;
		for (const [codigo, ap] of aperturas) {
			if ((ap[dimension] ?? null) !== valor) continue;
			if (valor !== null && !conDatosAqui.has(codigo)) continue;
			if (Object.keys(ap).some((d) => d !== dimension && ap[d] !== buscado[d])) continue; // no agrega otros filtros
			const reinicia = Object.keys(buscado).filter((d) => d !== dimension && ap[d] !== buscado[d]);
			const costo = reinicia.length * 2 + (conDatosAqui.has(codigo) ? 0 : 1);
			if (!mejor || costo < mejor.costo) mejor = { codigo, reinicia, costo };
		}
		return mejor && { codigo: mejor.codigo, reinicia: mejor.reinicia };
	}
	const filtros: FiltroVerPor[] = [];
	for (const d of dimensiones) {
		const valores = [...new Set([...aperturas].filter(([c]) => conDatosAqui.has(c)).map(([, ap]) => ap[d]).filter((v): v is string => !!v))];
		if (valores.length < (TOTAL_CON_NOMBRE[d] ? 1 : 2) && !elegido[d]) continue;
		const opciones: OpcionVerPor[] = [];
		for (const v of [null, ...valores]) {
			const a = destino(d, v);
			if (a) opciones.push({ valor: v, etiqueta: v ?? todasLas(d), codigo: a.codigo, activo: (elegido[d] ?? null) === v, reinicia: a.reinicia });
		}
		if (opciones.length > 1) filtros.push({ dimension: d, opciones });
	}
	return filtros;
}

// ---------------------------------------------------------------- panel del territorio (M12.3, #251)

/**
 * AC-V43: el nombre del indicador en el panel: su nombre corto (M12.1b), que ya trae la apertura y tiene ≤ 48 caracteres
 * («Promoción en primaria pública: rural»). Armarlo con «dimensión valor» daba títulos de 95 caracteres («…, sexo
 * mujeres», revisión de #251). Sin nombre corto (un indicador fuera del registro), el total de la familia y los valores.
 */
export function tituloPanel(ind: IndicadorMapa | undefined, indicadores: IndicadorMapa[]): string | null {
	if (!ind) return null;
	if (ind.nombre_corto) return ind.nombre_corto;
	const total = indicadores.find((i) => i.codigo === familiaDe(ind)) ?? ind;
	const valores = (ind.apertura ?? []).map((a) => (/^\p{Lu}\p{Ll}/u.test(a.valor) ? minuscula(a.valor) : a.valor));
	return valores.length ? `${total.nombre_corto ?? total.nombre}: ${valores.join(', ')}` : (total.nombre_corto ?? total.nombre);
}

const cifra = new Intl.NumberFormat('es-UY', { maximumFractionDigits: 1 });

/** F3.9c2a (AC-I32): el margen de error al 95 % de un valor calculado, «± 2.197» (con un decimal si es menor que 100). */
export function textoMargen(margen: number | null | undefined): string | null {
	if (margen === null || margen === undefined || Number.isNaN(margen)) return null;
	return `± ${numero(margen, Math.abs(margen) < 100 ? 1 : 0)}`;
}

/**
 * F3.9c2a (AC-I32): el indicador del INE del que un calculado es la misma variante («ing_hogar_medio_sagu_svl_calc» →
 * «ing_hogar_medio_sagu_svl»). Donde el INE lo publica (Montevideo), su cifra va como referencia; null si no es calculado.
 */
export function codigoReferenciaIne(ind: Pick<IndicadorMapa, 'codigo' | 'es_calculado'> | undefined): string | null {
	return ind?.es_calculado && ind.codigo.endsWith('_calc') ? ind.codigo.slice(0, -'_calc'.length) : null;
}

export const POR_100_MIL = 'por 100.000 habitantes';

/** AC-C14 (#313): las tasas por 100.000 habitantes se calculan con toda la precisión y se muestran con un decimal. */
export function valorConDecimales(valor: number | null | undefined, unidad: string | undefined): string {
	return unidad === POR_100_MIL ? numero(valor, 1) : publicado(valor);
}

/**
 * El valor de un indicador con los decimales que dice su precisión. Uno calculado con microdatos guarda todos los del
 * cálculo: un porcentaje va con uno, como los del INE (AC-PB26), y los pesos, en enteros (su margen es de miles, F3.9c2b).
 */
export function valorDeIndicador(valor: number | null | undefined, ind: Pick<IndicadorMapa, 'unidad' | 'es_calculado'> | undefined): string {
	if (ind?.es_calculado) return numero(valor, ind.unidad === '%' ? 1 : 0);
	return valorConDecimales(valor, ind?.unidad);
}

const SINGULAR: Record<string, string> = { víctimas: 'víctima', denuncias: 'denuncia' };

/** «1 víctima», «2 víctimas» (#313). */
export function unidadDe(valor: number | null | undefined, unidad: string): string {
	return valor === 1 ? (SINGULAR[unidad] ?? unidad) : unidad;
}

/**
 * R3 (#345): en «Más de», una unidad más larga que «por 100.000 habitantes» («pesos corrientes por mes») le quita
 * el ancho al nombre, que llegaba a 4 líneas: la fila va apilada, el nombre arriba y la cifra con su unidad abajo.
 */
export function filaApilada(unidad: string): boolean {
	return unidad.length > POR_100_MIL.length;
}

/**
 * AC-C15 (#313): la cantidad de la familia de una tasa, para mostrarla donde no hay tasa por tener menos de 1.000
 * habitantes. null si el indicador no es una tasa por 100.000.
 */
export function cantidadDeLaTasa(ind: IndicadorMapa | undefined, indicadores: IndicadorMapa[]): IndicadorMapa | null {
	if (ind?.unidad !== POR_100_MIL) return null;
	const esCantidad = (i: IndicadorMapa) => i.apertura?.length === 1 && i.apertura[0].dimension === 'Medida' && i.apertura[0].valor === 'Cantidad';
	return indicadores.find((i) => i.familia === ind.codigo && esCantidad(i)) ?? null;
}

/**
 * AC-V44: el cambio contra el período anterior, escrito. En porcentajes, en puntos («+0,2 puntos respecto a 2023»); en
 * conteos, «13 menos que en 2023». null si no hay valor anterior.
 */
export function cambioRespecto(valor: number, anterior: number | null | undefined, unidad: string, periodoAnterior: string): string | null {
	if (anterior === null || anterior === undefined) return null;
	const etiqueta = minuscula(etiquetaPeriodo(periodoAnterior));
	const semestre = /semestre/.test(etiqueta); // «que en el primer semestre», «respecto al primer semestre»
	const en = `en ${semestre ? 'el ' : ''}${etiqueta}`;
	const d = valor - anterior;
	if (unidad === '%') {
		if (Math.abs(d) < 0.05) return `igual que ${en}`;
		const n = cifra.format(Math.abs(d));
		return `${d > 0 ? '+' : '−'}${n} ${n === '1' ? 'punto' : 'puntos'} respecto a${semestre ? 'l' : ''} ${etiqueta}`;
	}
	if (Math.abs(d) < 0.05) return `igual que ${en}`;
	return `${cifra.format(Math.abs(d))} ${d > 0 ? 'más' : 'menos'} que ${en}`;
}

/**
 * AC-V45: «Más de <tema> en <territorio>»: hasta 3 indicadores del mapa del mismo tema (y nivel educativo), con valor
 * en este territorio y este período (`tieneValor`), sin el elegido; primero los de su familia, después las otras
 * familias (sus totales; o la cantidad, si lo elegido es una cantidad y ahí no hay tasa, #313). Ninguno de otro tema o nivel, ni uno que no va al mapa,
 * ni uno de otra fuente: los calculados con microdatos (con margen) no se mezclan con los que publica el INE (#345).
 */
export function masDelTema(indicadores: IndicadorMapa[], actual: IndicadorMapa | undefined, tieneValor: (codigo: string) => boolean): IndicadorMapa[] {
	if (!actual) return [];
	const mismo = indicadores.filter(
		(i) =>
			i.mapa !== false &&
			i.tema === actual.tema &&
			(i.grupo ?? '') === (actual.grupo ?? '') &&
			i.fuente_id === actual.fuente_id &&
			i.codigo !== actual.codigo &&
			tieneValor(i.codigo)
	);
	const familia = familiaDe(actual);
	const deSuFamilia = mismo.filter((i) => familiaDe(i) === familia);
	const esMedida = (i: IndicadorMapa) => i.apertura?.length === 1 && i.apertura[0].dimension in TOTAL_CON_NOMBRE;
	const otras = mismo.filter(
		(i) => familiaDe(i) !== familia && (familiaDe(i) === i.codigo || (esMedida(actual) && esMedida(i) && !tieneValor(familiaDe(i)!)))
	);
	return [...deSuFamilia, ...otras].slice(0, 3);
}
