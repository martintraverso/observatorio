import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import type { Ficha } from '../datos.ts';
import { ingresosCalculados, textoEnPadre } from './logica.ts';
import { pobrezaDeFicha, referenciasDePobreza } from './pobreza.ts';

// las fichas reales que exporta web.py, solo con la pobreza (en Uruguay, toda la serie anual; en las demás, 2024 y 2025) y los dos últimos meses de las líneas
const F = JSON.parse(readFileSync('e2e/fixtures/fichas-pobreza.json', 'utf-8')) as Record<string, Ficha>;
const de = (id: string) => pobrezaDeFicha(F[id])!;
const cifras = (id: string) => de(id).incidencias.map((i) => [i.nombre, i.observacion.valor]);

describe('pobrezaDeFicha (AC-PB27, AC-PB28)', () => {
	it('país: las cuatro incidencias del INE y las aperturas por edad (en orden), ascendencia y sexo', () => {
		const p = de('pais/UY');
		expect(p.calculado).toBe(false);
		expect(cifras('pais/UY').map(([, v]) => v)).toEqual([16.6, 13.2, 1.7, 1.3]);
		expect(p.incidencias[0].cambio).toBe('−0,7 puntos respecto a 2024');
		expect(p.aperturas.map((a) => a.titulo)).toEqual([
			'Personas bajo la línea de pobreza, por grupo de edad',
			'Personas bajo la línea de pobreza, por ascendencia étnico-racial',
			'Hogares bajo la línea de pobreza, por sexo del referente del hogar'
		]);
		expect(p.aperturas.find((a) => a.titulo.endsWith('edad'))!.filas.map((x) => x.nombre)).toEqual([
			'Menores de 6 años',
			'6 a 12 años',
			'13 a 17 años',
			'18 a 64 años',
			'65 o más años'
		]);
		expect([p.lineas.length, p.conEvolucion]).toEqual([0, true]);
	});
	it('Montevideo: la cifra del INE, nunca la calculada, y las tres líneas', () => {
		const p = de('departamento/01');
		expect(F['departamento/01'].observaciones.some((o) => o.indicador === 'pobreza_personas_calc')).toBe(true);
		expect(p.calculado).toBe(false);
		expect(p.incidencias.map((i) => i.observacion.indicador)).toEqual(['pobreza_personas', 'pobreza_hogares', 'indigencia_personas', 'indigencia_hogares']);
		expect(p.lineas).toHaveLength(3);
		expect([...p.series.keys()].some((c) => c.endsWith('_calc'))).toBe(false);
	});
	it('un departamento: solo los calculados, con el Interior del INE como referencia', () => {
		const p = de('departamento/02');
		expect(p.calculado).toBe(true);
		expect(p.incidencias.map((i) => [i.observacion.indicador, i.referencia?.valor])).toEqual([
			['pobreza_personas_calc', 15.3],
			['pobreza_hogares_calc', 12.5]
		]);
		expect(p.series.size).toBe(0);
	});
	it('un departamento sin valor calculado no toma el del Interior: solo lo nombra', () => {
		const p = de('departamento/07');
		expect(p.sinValor).toBe(true);
		expect(p.incidencias).toEqual([]);
		expect(referenciasDePobreza(p).map((r) => r.valor)).toEqual([15.3, 12.5]);
	});
	it('Florida: solo hogares, que es lo que alcanza la precisión mínima', () => {
		const p = de('departamento/08');
		expect(p.sinValor).toBe(false);
		expect(p.incidencias.map((i) => [i.observacion.indicador, i.referencia?.valor])).toEqual([['pobreza_hogares_calc', 12.5]]);
	});
	it('una parte del Interior: las cifras del INE, sin líneas ni un gráfico de dos años', () => {
		const p = de('region/interior-5000');
		expect(p.calculado).toBe(false);
		expect(p.incidencias.map((i) => i.observacion.valor)).toEqual([14.9, 12.3, 1.4, 1.1]);
		expect([p.lineas.length, p.conEvolucion]).toEqual([0, false]);
		expect(de('region/interior').lineas).toHaveLength(3);
	});
	it('dentro de Montevideo, el texto no dice que se publica por departamento', () => {
		expect(textoEnPadre(['Pobreza'], 'departamento')).toBe('Pobreza: se publica para Montevideo');
	});
	it('sin datos de pobreza ni referencia (fuentes «en preparación») no hay sección', () => {
		const f = F['departamento/07'];
		expect(pobrezaDeFicha({ ...f, region: { ...f.region!, referencias: undefined } })).toBeNull();
	});
	it('la pobreza calculada no se muestra como ingreso', () => {
		expect(ingresosCalculados(F['departamento/02'])).toEqual([]);
	});
});
