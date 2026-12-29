import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import type { Ficha } from '../datos.ts';
import { semestreAnterior, victimizacionDeFicha } from './victimizacion.ts';

// la ficha real que exporta web.py, solo con la victimización
const UY = (JSON.parse(readFileSync('e2e/fixtures/ficha-victimizacion.json', 'utf-8')) as Record<string, Ficha>)['pais/UY'];
const v = victimizacionDeFicha(UY)!;
const filas = (m: { nombre: string; observacion: { valor: number | null }; cambio: string | null }[]) => m.map((x) => [x.nombre, x.observacion.valor, x.cambio]);
const sin = (quitar: (o: Ficha['observaciones'][number]) => boolean) => victimizacionDeFicha({ ...UY, observaciones: UY.observaciones.filter((o) => !quitar(o)) });

describe('victimizacionDeFicha (AC-VI18, AC-VI19)', () => {
	it('el último semestre, con su margen y el cambio escrito contra el anterior', () => {
		expect(v.periodo).toBe('2026-S1');
		expect(v.tarjetas.map((t) => [t.observacion.valor, t.observacion.margen_error_95, t.cambio])).toEqual([
			[3.9, 0.4, '+0,3 puntos respecto al segundo semestre de 2025'],
			[3.1, 0.4, '+0,5 puntos respecto al segundo semestre de 2025'],
			[41, undefined, '+1,6 puntos respecto al segundo semestre de 2025'],
			[35.5, undefined, '+3,6 puntos respecto al segundo semestre de 2025']
		]);
		expect(v.tarjetas.map((t) => t.porTipo.map((x) => [x.nombre, x.observacion.valor]))).toEqual([
			[],
			[],
			[['Robos', 43.7], ['Estafas', 31.2]],
			[['Robos', 37.9], ['Estafas', 26.6]]
		]);
		expect(filas(v.eventos)).toEqual([
			['Robos a los hogares', 29.2, '7,6 más que en el segundo semestre de 2025'],
			['Robos a las personas', 16.5, '2,7 más que en el segundo semestre de 2025'],
			['Estafas a las personas', 12.5, '3,8 menos que en el segundo semestre de 2025']
		]);
		expect(filas(v.percepcion).map(([n, x]) => [n, x])).toEqual([['Muy seguras', 9.7], ['Seguras', 46], ['Inseguras', 35.6], ['Muy inseguras', 8.7]]);
	});

	it('la evolución es semestral y no mezcla el valor anual', () => {
		expect(v.evolucion.map((e) => [e.seccion, e.series.size])).toEqual([['victimizacion', 7], ['percepcion', 4]]);
		for (const e of v.evolucion)
			for (const [c, s] of e.series) {
				expect(s.map((o) => o.periodo)).toEqual(['2024-S2', '2025-S1', '2025-S2', '2026-S1']);
				expect(e.nombres[c]).toBeTruthy();
			}
	});

	it('sin el semestre anterior no hay cambio, y no se compara con otro', () => {
		const x = sin((o) => o.periodo === '2025-S2')!;
		expect(x.periodo).toBe('2026-S1');
		expect([...x.tarjetas, ...x.eventos, ...x.percepcion].every((m) => m.cambio === null)).toBe(true);
		expect(x.evolucion).toEqual([]); // con tres puntos no hay gráfico (R6)
	});

	it('una medida que falta en el último semestre no se completa con uno anterior', () => {
		const x = sin((o) => o.periodo === '2026-S1' && o.indicador === 'vict_prevalencia_hogares')!;
		expect(x.tarjetas.map((t) => t.nombre)).not.toContain('Hogares víctimas de al menos un delito en el mes');
		expect(x.tarjetas).toHaveLength(3);
	});

	it('solo en la ficha del país, y solo si hay datos (AC-VI21)', () => {
		expect(victimizacionDeFicha({ ...UY, nivel: 'departamento' })).toBeNull();
		expect(sin(() => true)).toBeNull();
		expect(sin((o) => o.tipo_periodo === 'semestre')).toBeNull();
	});

	it('semestreAnterior', () => expect(['2026-S1', '2025-S2'].map(semestreAnterior)).toEqual(['2025-S2', '2025-S1']));
});
