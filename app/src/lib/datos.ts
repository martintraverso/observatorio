// Acceso a los datos publicados por el pipeline (pipeline/web.py).
//
// Un solo lugar define de dónde salen: la carpeta `datos-web/` dentro del sitio
// (static/datos-web en desarrollo, copiada desde web.zip del último release en el deploy).
// La app no necesita servidor: todo son archivos JSON estáticos.

import { asset, resolve } from '$app/paths';

/** Carpeta de los datos dentro del sitio. */
export const CARPETA_DATOS = 'datos-web';

// ---------------------------------------------------------------- tipos (ver pipeline/web.py)

export type Nivel =
	| 'pais'
	| 'departamento'
	| 'seccion'
	| 'segmento'
	| 'localidad'
	| 'barrio_mvd'
	| 'municipio_mvd'
	| 'ccz_mvd'
	| 'area_especial'
	| 'region'
	// F5.3a (#320) y F5.3b (#307): seccionales policiales del MI (MI-2025)
	| 'seccional_policial';

export interface EntradaIndice {
	id: string;
	nivel: Nivel;
	codigo: string;
	nombre: string;
	nombre_busqueda: string;
	depto: string;
	padre_id: string | null;
	/** null en los niveles sin geometría (region, F3.2) */
	bbox: [number, number, number, number] | null;
}

export interface Observacion {
	indicador: string;
	/** Etiqueta para mostrar: "2023", "2026-07/2026-09". */
	periodo: string;
	/** Primer y último día del período (AAAA-MM-DD). */
	periodo_inicio: string;
	periodo_fin: string;
	tipo_periodo: 'censo' | 'mes' | 'trimestre_movil' | 'trimestre' | 'semestre' | 'anio';
	valor: number | null;
	es_estimado: boolean;
	captura_id: string;
	/** F3.9 (AC-I27, AC-I33): solo en los valores calculados con microdatos. */
	margen_error_95?: number | null;
	metodo?: string;
}

export interface Resumen {
	id: string;
	nivel: Nivel;
	codigo: string;
	nombre: string;
	valores: Record<string, Record<string, number | null>>;
	estimados?: string[];
	/** #227: tiene valores de educación (van aparte, en su `educacion.json`): «Educación: datos por departamento». */
	educacion?: boolean;
}

export interface Relacion {
	tipo: string;
	destino_id: string;
	metodo: string;
	nivel: string;
	codigo: string;
	nombre: string | null;
	existe: boolean;
}

export interface Indicador {
	codigo: string;
	nombre: string;
	unidad: string;
	/** Población, Vivienda, Hogares, Trabajo, Ingresos, Pobreza, Educación, Seguridad. */
	tema: string;
	columna_origen: string;
	fuente_id: string;
	nota: string;
	/** Calculado por el observatorio a partir de valores publicados (F4.2), con su fórmula. */
	es_derivado?: boolean;
	formula?: string;
	/** Código del cuadro del anuario del MEC («II-2.2.1»); vacío en las demás fuentes (F4.7a). */
	cuadro?: string;
	/** F3.9c1 (AC-I32): calculado por el observatorio con microdatos; solo esos traen la etiqueta y el enlace al método. */
	es_calculado?: boolean;
	/** #381: `false` si la sección de la ficha no lo muestra (sigue en el CSV, el catálogo y las descargas, con su nota). */
	en_seccion?: boolean;
	/** #381: por qué no se muestra; va al pie de su cuadro. */
	aviso_seccion?: string;
	/** M14.3 (AC-V61): el total de su familia y su apertura ([] = total); `detalle`, un nivel de abajo de «Oferta». */
	familia?: string;
	apertura?: { dimension: string; valor: string }[];
	detalle?: boolean;
	/** M14.5 (#361): qué mide en su cuadro («Promovidos»; vacío, lo del cuadro), en qué forma del encabezado, y si quedó aparte. */
	medida?: string;
	forma?: string;
	aparte?: boolean;
	etiqueta_calculo?: string;
	metodo_url?: string;
}

export interface Captura {
	id: string;
	fuente_id: string;
	archivo: string;
	sha256: string;
	fecha_proceso: string;
	/** De dónde se bajó el original, cuándo (si se registró) y si es la versión vigente (F2.5b). */
	url?: string | null;
	descargado?: string | null;
	vigente?: boolean;
}

export interface FuenteRef {
	nombre: string;
	organismo: string;
	licencia: string;
	pagina: string;
	url_descarga: string;
	/** Advertencias de la fuente (texto del INE), si las tiene (AC-L26). */
	advertencias?: string[];
	/** Resumen de una o dos líneas de las advertencias, siempre a la vista (AC-L26, AC-V23). */
	resumen_advertencias?: string;
}

export interface Ficha {
	id: string;
	nivel: Nivel;
	codigo: string;
	nombre: string;
	depto: string;
	version_geo: string;
	area_km2: number | null;
	codigo_iso: string | null;
	/** null en los niveles sin geometría (region, F3.2) */
	bbox: [number, number, number, number] | null;
	padres: Resumen[];
	contenidos: Partial<Record<Nivel, Resumen[]>>;
	relaciones: Relacion[];
	observaciones: Observacion[];
	indicadores: Record<string, Indicador>;
	capturas: Record<string, Captura>;
	fuentes: Record<string, FuenteRef>;
	/** F3.7a (#148): fuera de Montevideo, la región del Interior y los temas que tienen datos en ella */
	region?: RegionRef;
	/**
	 * #227: la ficha tiene educación propia que todavía no trae: está en `fichas/<nivel>/<código>/educacion.json`
	 * (`cargarEducacion`, `unirEducacion`). Las capturas y fuentes de educación sí vienen (la cita, AC-F6).
	 */
	educacion?: boolean;
	/** #279: con la educación unida, el título corto de cada cuadro y el total del país de cada indicador. */
	cuadrosEducacion?: Record<string, string>;
	paisEducacion?: Record<string, Record<string, number>>;
	/** #354: los cuadros de educación de la ficha (del índice); los que no llegaron todavía se piden al abrirlos. */
	listaEducacion?: Record<string, CuadroListado>;
}

/** #354: un cuadro del índice de educación: el título del MEC y el año del anuario, para listarlo sin pedirlo. */
export interface CuadroListado {
	titulo: string;
	anuario: string;
	/** #381: todos sus indicadores están fuera de la sección (no se lista; sí va en el CSV). */
	en_seccion?: false;
	/** Sin ningún valor publicado en la sección (no se lista, como `cuadroConValores`). */
	vacio?: true;
}

/** #227: la educación de una ficha, aparte (la app la pide al ver la sección). */
export type ParteEducacion = Pick<Ficha, 'observaciones' | 'indicadores' | 'capturas' | 'fuentes'> & {
	/** #279: título corto de cada cuadro del MEC (registro revisado). */
	cuadros?: Record<string, string>;
	/** #279: el total del país publicado de cada indicador en su último año en esta ficha. */
	pais?: Record<string, Record<string, number>>;
	/** #354: en el índice (`educacion.json`), todos los cuadros de la ficha; cada uno va en `educacion/<cuadro>.json`. */
	lista?: Record<string, CuadroListado>;
};

/**
 * #227: la ficha con su educación (ficha principal + `educacion.json` = la ficha completa). La unida ya no tiene nada
 * pendiente: `educacion` pasa a false.
 */
export function unirEducacion(f: Ficha, parte: ParteEducacion | null): Ficha {
	if (!parte) return f;
	return {
		...f,
		educacion: false,
		observaciones: [...f.observaciones, ...parte.observaciones],
		indicadores: { ...f.indicadores, ...parte.indicadores },
		capturas: { ...f.capturas, ...parte.capturas },
		fuentes: { ...f.fuentes, ...parte.fuentes },
		// #354: el índice y cada cuadro se suman (un cuadro no borra lo que trajo el índice)
		cuadrosEducacion: { ...f.cuadrosEducacion, ...parte.cuadros },
		paisEducacion: { ...f.paisEducacion, ...parte.pais },
		listaEducacion: { ...f.listaEducacion, ...parte.lista }
	};
}

/**
 * #354: la ficha con su educación entera (el índice y todos sus cuadros), para el CSV (AC-F5). Sirve también para una
 * ficha que ya trae el índice y algunos cuadros (el panel del mapa): pide solo los que faltan, sin repetir ninguno.
 */
export async function educacionCompleta(f: Ficha, fetcher?: Fetch): Promise<Ficha> {
	const u = f.educacion ? unirEducacion(f, await cargarEducacion(f.nivel, f.codigo, fetcher)) : f;
	const tiene = new Set(Object.values(u.indicadores).map((i) => i.cuadro));
	const faltan = Object.keys(u.listaEducacion ?? {}).filter((c) => !tiene.has(c));
	const cuadros = await Promise.all(faltan.map((c) => cargarCuadroEducacion(f.nivel, f.codigo, c, fetcher)));
	return cuadros.reduce(unirEducacion, u);
}

/** Una cifra que publica el INE para el Interior, como referencia de los valores calculados de un departamento. */
export interface Referencia {
	periodo: string;
	valor: number;
	margen_error_95?: number;
	captura_id: string;
}

export interface RegionRef {
	id: string;
	nivel: 'region';
	codigo: string;
	nombre: string;
	temas: string[];
	/** F6.7b (#485): solo en los departamentos, y solo si hay pobreza calculada; por indicador del INE. */
	referencias?: Record<string, Referencia>;
}

export interface Fuente extends FuenteRef {
	id: string;
	formato: string;
	frecuencia: string;
	estado: 'activa' | 'en preparación' | 'a relevar';
	contacto: string | null;
	version_geo: string | null;
	temas: string[];
	nivel_mas_detallado: Nivel;
	niveles_publicados: Nivel[];
	notas: string[];
}

export interface ArchivoManifest {
	ruta: string;
	bytes: number;
	sha256: string;
}

export interface Manifest {
	generado: string;
	capturas: string[];
	archivos: ArchivoManifest[];
}

// ---------------------------------------------------------------- etiquetas

export const NOMBRE_NIVEL: Record<Nivel, string> = {
	pais: 'País',
	// F3.2 (#126): regiones de la ECH de ingresos (Interior y sus partes), sin geometría
	region: 'Región',
	departamento: 'Departamento',
	seccional_policial: 'Seccional policial',
	seccion: 'Sección censal',
	segmento: 'Segmento censal',
	localidad: 'Localidad censal',
	barrio_mvd: 'Barrio (Montevideo)',
	municipio_mvd: 'Municipio (Montevideo)',
	ccz_mvd: 'CCZ (Montevideo)',
	area_especial: 'Área especial'
};

export const NIVELES: Nivel[] = Object.keys(NOMBRE_NIVEL) as Nivel[];

/** Nombre para mostrar de cualquier nivel (nunca el código interno). */
export function etiquetaNivel(nivel: string): string {
	return NOMBRE_NIVEL[nivel as Nivel] ?? nivel;
}

/** AC-C30 (#307): el código se rotula con quien lo publica: el MI en las seccionales, el INE en el resto. */
export function rotuloCodigo(nivel: string): string {
	return nivel === 'seccional_policial' ? 'Código MI' : 'Código INE';
}

export function esNivel(x: string): x is Nivel {
	return x in NOMBRE_NIVEL;
}

// ---------------------------------------------------------------- carga

type Fetch = typeof fetch;

/** URL de un archivo de datos, con el base path del sitio (p. ej. /observatorio/datos/...). */
export function urlDatos(ruta: string): string {
	return asset(`/${CARPETA_DATOS}/${ruta}` as Parameters<typeof asset>[0]);
}

const cache = new Map<string, Promise<unknown>>();

/**
 * Lee un JSON de datos. Usar el `fetch` que SvelteKit pasa a `load` (sirve durante el prerender
 * y evita pedir dos veces lo mismo al hidratar). Cachea por ruta en el navegador.
 */
export function leerJson<T>(ruta: string, f: Fetch = fetch): Promise<T> {
	const enNavegador = typeof window !== 'undefined';
	if (enNavegador && cache.has(ruta)) return cache.get(ruta) as Promise<T>;
	const p = f(urlDatos(ruta)).then((r) => {
		if (!r.ok) throw new ErrorDatos(ruta, r.status);
		return r.json() as Promise<T>;
	});
	if (enNavegador) {
		cache.set(ruta, p);
		p.catch(() => cache.delete(ruta));
	}
	return p;
}

export class ErrorDatos extends Error {
	constructor(
		public ruta: string,
		public status: number
	) {
		super(`No se pudo leer ${ruta} (HTTP ${status})`);
	}
}

export const cargarManifest = (f?: Fetch) => leerJson<Manifest>('manifest.json', f);
export const cargarIndice = (f?: Fetch) => leerJson<EntradaIndice[]>('territorios_index.json', f);
export const cargarFuentes = (f?: Fetch) => leerJson<Fuente[]>('fuentes.json', f);
export const cargarIndicadores = (f?: Fetch) => leerJson<Indicador[]>('indicadores.json', f);
export const cargarFicha = (nivel: Nivel, codigo: string, f?: Fetch) =>
	leerJson<Ficha>(`fichas/${nivel}/${encodeURIComponent(codigo)}.json`, f);
export const cargarEducacion = (nivel: Nivel, codigo: string, f?: Fetch) =>
	leerJson<ParteEducacion>(`fichas/${nivel}/${encodeURIComponent(codigo)}/educacion.json`, f);
/** #354: los valores de un cuadro de educación de la ficha. */
export const cargarCuadroEducacion = (nivel: Nivel, codigo: string, cuadro: string, f?: Fetch) =>
	leerJson<ParteEducacion>(`fichas/${nivel}/${encodeURIComponent(codigo)}/educacion/${encodeURIComponent(cuadro)}.json`, f);

// ---------------------------------------------------------------- utilidades

/** Ruta de la ficha de un territorio (sin base path: usar con resolve()). */
export function rutaFicha(t: { nivel: string; codigo: string }): `/territorio/${string}/${string}` {
	return `/territorio/${t.nivel}/${t.codigo}`;
}

/** "INE-2023/seccion/0701" -> { nivel: "seccion", codigo: "0701" }. */
export function partesId(id: string): { nivel: string; codigo: string } {
	const [, nivel, codigo] = id.split('/');
	return { nivel, codigo };
}

/** href de la ficha de un territorio, con el base path del sitio. */
export function hrefFicha(t: { nivel: string; codigo: string }, cuadro?: string): string {
	// M14.4c (#373, AC-V65): con un cuadro del MEC, la ficha abre la sección Educación con ese cuadro elegido
	return resolve('/territorio/[nivel]/[codigo]', { nivel: t.nivel, codigo: t.codigo }) + (cuadro ? `#educacion?cuadro=${cuadro}` : '');
}

/** F3.9c2a (AC-I32): href del método de un indicador calculado (`metodo_url`, «/fuentes/<id>»), con el base path. */
export function hrefMetodo(ind: Pick<Indicador, 'metodo_url'> | undefined): string | null {
	const id = ind?.metodo_url?.match(/^\/fuentes\/([\w-]+)$/)?.[1];
	return id ? resolve('/fuentes/[id]', { id }) : null;
}
