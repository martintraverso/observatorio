import { existsSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';

/**
 * #354: cuántas observaciones de educación publica una ficha: las del índice (`educacion.json`) más las de cada cuadro
 * (`educacion/<cuadro>.json`). 0 si la ficha no tiene educación.
 */
export function observacionesEducacion(indice: string): number {
	if (!existsSync(indice)) return 0;
	const leer = (p: string) => JSON.parse(readFileSync(p, 'utf-8')) as { observaciones: unknown[]; lista?: Record<string, unknown> };
	const i = leer(indice);
	const cuadros = Object.keys(i.lista ?? {}).map((c) => leer(join(dirname(indice), 'educacion', `${c}.json`)));
	return i.observaciones.length + cuadros.reduce((n, c) => n + c.observaciones.length, 0);
}
