import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import type { Ficha } from '../datos.ts';
import { cambioEscrito, numeroDeSemestre, semestreAnterior, semestreDeNumero, victimizacionDeFicha } from './victimizacion.ts';

// la ficha real que exporta web.py, solo con la victimización
const UY = (JSON.parse(readFileSync('e2e/fixtures/ficha-victimizacion.json', 'utf-8')) as Record<string, Ficha>)['pais/UY'];
const v = victimizacionDeFicha(UY)!;
const filas = (m: { nombre: string; observacion: { valor: number | null }; cambio: string | null }[]) => m.map((x) => [x.nombre, x.observacion.valor, x.cambio]);
const sin = (quitar: (o: Ficha['observaciones'][number]) => boolean) => victimizacionDeFicha({ ...UY, observaciones: UY.observaciones.filter((o) => !quitar(o)) });

describe('victimizacionDeFicha (AC-VI18, AC-VI19)', () => {
	it('el último semestre, con su margen y el cambio escrito contra el anterior', () => {
		expect(v.periodo).toBe('2026-S1');
		expect(v.tarjetas.map((t) => [t.observacion.valor, t.observacion.margen_error_95, t.cambio])).toEqual([
			[3.9, 0.4, '+0,3 puntos'],
			[3.1, 0.4, '+0,5 puntos'],
			[41, undefined, '+1,6 puntos'],
			[35.5, undefined, '+3,6 puntos']
		]);
		expect(v.tarjetas.map((t) => t.porTipo.map((x) => [x.nombre, x.observacion.valor]))).toEqual([
			[],
			[],
			[['Robos', 43.7], ['Estafas', 31.2]],
			[['Robos', 37.9], ['Estafas', 26.6]]
		]);
		expect(filas(v.eventos)).toEqual([
			['Robos a los hogares', 29.2, '7,6 mil más'],
			['Robos a las personas', 16.5, '2,7 mil más'],
			['Estafas a las personas', 12.5, '3,8 mil menos']
		]);
		expect(filas(v.percepcion).map(([n, x]) => [n, x])).toEqual([['Muy seguras', 9.7], ['Seguras', 46], ['Inseguras', 35.6], ['Muy inseguras', 8.7]]);
	});

	it('la evolución es semestral y no mezcla el valor anual', () => {
		expect(v.evolucion.map((g) => g.series.length)).toEqual([5, 6, 4]);
		for (const s of v.evolucion.flatMap((g) => g.series)) {
			expect(s.puntos.map((p) => semestreDeNumero(p.anio))).toEqual(['2024-S2', '2025-S1', '2025-S2', '2026-S1']);
			expect(s.unidad).toBeTruthy();
		}
		expect(v.evolucion[0].series[0].puntos.map((p) => p.valor)).toEqual([5.2, 4.3, 3.6, 3.9]);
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

	it('dos semestres seguidos son números seguidos', () => {
		expect(['2024-S2', '2025-S1', '2025-S2'].map(numeroDeSemestre)).toEqual(['4049', '4050', '4051']);
		expect(['4049', '4050'].map(semestreDeNumero)).toEqual(['2024-S2', '2025-S1']);
	});

	it('cambioEscrito: la diferencia de lo publicado', () => {
		expect(cambioEscrito(9.7, 10.7, false)).toBe('−1,0 puntos');
		expect([cambioEscrito(5, 5, false), cambioEscrito(5, undefined, true)]).toEqual(['sin cambios', null]);
	});

	it('semestreAnterior', () => expect(['2026-S1', '2025-S2'].map(semestreAnterior)).toEqual(['2025-S2', '2025-S1']));
});
