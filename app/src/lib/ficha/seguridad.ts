// F5.10b (#415, AC-C25/AC-C26): los delitos de una ficha, cada uno con su cantidad y su tasa por año. Solo lee los
// valores publicados en la ficha: no suma ni calcula ninguno.
import type { Ficha } from '../datos.ts';
import { numero, publicado } from '../formato.ts';

export interface PuntoDelito {
	anio: string;
	valor: number;
	estimado: boolean;
}

export type Medida = 'tasa' | 'cantidad';

export interface Delito {
	codigo: string;
	nombre: string;
	/** «víctimas» o «denuncias». */
	unidad: string;
	cantidad: PuntoDelito[];
	/** Vacía si el territorio no tiene tasa (menos de 1.000 habitantes). */
	tasa: PuntoDelito[];
}

export const UNIDAD_TASA = 'por 100.000 habitantes';
const ORDEN = ['crim_homicidios', 'crim_rapinas', 'crim_hurtos', 'crim_violencia_domestica', 'crim_lesiones', 'crim_abigeatos'];

const serie = (f: Pick<Ficha, 'observaciones'>, codigo: string): PuntoDelito[] =>
	f.observaciones
		.filter((o) => o.indicador === codigo && o.valor !== null)
		.map((o) => ({ anio: o.periodo, valor: o.valor as number, estimado: o.es_estimado }))
		.sort((a, b) => a.anio.localeCompare(b.anio));

/** Los delitos con datos en la ficha, en el orden del registro (un barrio no trae homicidios: el MI no los ubica ahí). */
export function delitosDeFicha(f: Pick<Ficha, 'observaciones' | 'indicadores'>): Delito[] {
	return ORDEN.filter((c) => f.indicadores[c])
		.map((codigo) => ({
			codigo,
			nombre: f.indicadores[codigo].nombre,
			unidad: f.indicadores[codigo].unidad,
			cantidad: serie(f, codigo),
			tasa: serie(f, `${codigo}_tasa`)
		}))
		.filter((d) => d.cantidad.length > 0);
}

/** AC-C25 (#416): las víctimas en cárceles, que el país incluye y ningún departamento. Solo las trae la ficha del país. */
export const homicidiosEnCarceles = (f: Pick<Ficha, 'observaciones'>): PuntoDelito[] => serie(f, 'crim_homicidios_carceles');

/** La tasa va siempre con un decimal, como en el mapa (#313); la cantidad, entera. */
export const textoDelito = (valor: number | null | undefined, medida: Medida): string => (medida === 'tasa' ? numero(valor, valor == null ? undefined : 1) : publicado(valor));

/** AC-C25: el cambio contra el año anterior en palabras. La flecha es decorativa. */
export function cambioDelito(puntos: PuntoDelito[], medida: Medida): { flecha: string; texto: string } {
	const [anterior, ultimo] = [puntos.at(-2), puntos.at(-1)];
	if (!ultimo || !anterior || Number(anterior.anio) !== Number(ultimo.anio) - 1) return { flecha: '', texto: 'sin año anterior' };
	// la diferencia de lo que se lee: las tasas, ya redondeadas a un decimal
	const r = (v: number) => (medida === 'tasa' ? Math.round(v * 10) : v * 10);
	const d = (r(ultimo.valor) - r(anterior.valor)) / 10;
	if (d === 0) return { flecha: '', texto: `igual que en ${anterior.anio}` };
	return { flecha: d > 0 ? '▲' : '▼', texto: `${textoDelito(Math.abs(d), medida)} ${d > 0 ? 'más' : 'menos'} que en ${anterior.anio}` };
}

/** Los puntos hasta `anio`, o ninguno si la serie no llega a ese año: la tabla no mezcla años (cada archivo del MI trae los suyos). */
export const hastaElAnio = (puntos: PuntoDelito[], anio: string): PuntoDelito[] => {
	const hasta = puntos.filter((p) => p.anio <= anio);
	return hasta.at(-1)?.anio === anio ? hasta : [];
};

/** AC-C26: las notas de la sección, en el orden en que se leen. */
export function notasDeSeguridad(nivel: string, delitos: Delito[]): string[] {
	const conTasa = delitos.some((d) => d.tasa.length);
	const chico = nivel === 'seccional_policial' || nivel === 'barrio_mvd';
	const estimada = delitos.some((d) => d.tasa.some((p) => p.estimado));
	return [
		'Son hechos denunciados o registrados, no todos los ocurridos. Las denuncias incluyen tentativas.',
		conTasa
			? `Tasas: calculado por el observatorio con población INE ${chico ? 'Censo 2023' : 'estimaciones y proyecciones (revisión 2025)'}${estimada ? ', estimada para la seccional' : ''}. Las tasas pueden diferir de las del Ministerio del Interior (que usa otra estimación de población).`
			: 'Sin tasa: el territorio tiene menos de 1.000 habitantes.',
		...(nivel === 'seccional_policial'
			? [
					'Cada hecho se cuenta en la seccional que registró el Ministerio del Interior en su momento. Los límites de las seccionales cambian con el tiempo, así que un salto en la serie puede deberse a un cambio de límites o a una seccional nueva.',
					'Los hechos de las seccionales que se suprimieron cuentan en el departamento y en el país, no en otra seccional.',
					...(conTasa ? ['La población de las tasas es, para todos los años, la que vive dentro de los límites actuales.'] : [])
				]
			: []),
		...(nivel === 'departamento' || nivel === 'seccional_policial'
			? ['En homicidios, el total del país incluye las víctimas en cárceles; los departamentos y las seccionales, no.']
			: []),
		...(nivel === 'barrio_mvd' ? ['El Ministerio del Interior no publica los homicidios por barrio.'] : []),
		'Cada actualización del Ministerio del Interior puede corregir también los años anteriores.'
	];
}
