import { describe, expect, it } from 'vitest';
import { cambioDelito, delitosDeFicha, hastaElAnio, homicidiosEnCarceles, notasDeSeguridad, textoDelito } from './seguridad.ts';

const ind = (codigo: string, nombre: string, unidad: string) => [codigo, { codigo, nombre, unidad, tema: 'Seguridad' }];
const obs = (indicador: string, periodo: string, valor: number | null, es_estimado = false) => ({ indicador, periodo, valor, es_estimado });
const FICHA = {
	indicadores: Object.fromEntries([
		ind('crim_hurtos', 'Hurtos denunciados', 'denuncias'),
		ind('crim_hurtos_tasa', 'Tasa de hurtos denunciados', 'por 100.000 habitantes'),
		ind('crim_homicidios', 'Homicidios dolosos consumados', 'víctimas'),
		['pob_total', { codigo: 'pob_total', nombre: 'Personas', unidad: 'personas', tema: 'Población' }]
	]),
	observaciones: [
		obs('pob_total', '2023', 26271),
		obs('crim_hurtos', '2025', 345),
		obs('crim_hurtos', '2024', 353),
		obs('crim_hurtos_tasa', '2025', 1327.55, true),
		obs('crim_homicidios', '2025', 0)
	]
} as never;

describe('F5.10b (#415): la sección Seguridad', () => {
	it('AC-C25: cada delito con su cantidad y su tasa por año, en el orden del registro', () => {
		const ds = delitosDeFicha(FICHA);
		expect(ds.map((d) => d.codigo)).toEqual(['crim_homicidios', 'crim_hurtos']);
		expect(ds[1].cantidad.map((p) => [p.anio, p.valor])).toEqual([['2024', 353], ['2025', 345]]);
		expect(ds[1].tasa).toEqual([{ anio: '2025', valor: 1327.55, estimado: true }]);
		expect(ds[0].tasa).toEqual([]); // sin tasa publicada, vacía: nunca se calcula acá
	});

	it('AC-C25: el cambio contra el año anterior, en palabras', () => {
		const p = (anio: string, valor: number) => ({ anio, valor, estimado: false });
		expect(cambioDelito([p('2024', 353), p('2025', 345)], 'cantidad')).toEqual({ flecha: '▼', texto: '8 menos que en 2024' });
		expect(cambioDelito([p('2024', 1000), p('2025', 2345)], 'cantidad').texto).toBe('1.345 más que en 2024');
		expect(cambioDelito([p('2024', 11.02), p('2025', 10.79)], 'tasa')).toEqual({ flecha: '▼', texto: '0,2 menos que en 2024' });
		// 10,8 y 10,8 se leen iguales: el cambio dice lo mismo que las cifras
		expect(cambioDelito([p('2024', 10.76), p('2025', 10.84)], 'tasa')).toEqual({ flecha: '', texto: 'igual que en 2024' });
		expect(cambioDelito([p('2025', 3)], 'cantidad').texto).toBe('sin año anterior');
		expect(cambioDelito([p('2022', 3), p('2025', 4)], 'cantidad').texto).toBe('sin año anterior');
	});

	it('AC-C25 (#416): los homicidios en cárceles van aparte, no como otro delito', () => {
		const indicadores = Object.fromEntries([
			ind('crim_homicidios', 'Homicidios dolosos consumados', 'víctimas'),
			ind('crim_homicidios_carceles', 'Homicidios dolosos consumados en cárceles', 'víctimas')
		]);
		const pais = { indicadores, observaciones: [obs('crim_homicidios', '2025', 376), obs('crim_homicidios_carceles', '2025', 17), obs('crim_homicidios_carceles', '2024', 16)] } as never;
		expect(homicidiosEnCarceles(pais).map((p) => [p.anio, p.valor])).toEqual([['2024', 16], ['2025', 17]]);
		expect(delitosDeFicha(pais).map((d) => d.codigo)).toEqual(['crim_homicidios']);
		expect(homicidiosEnCarceles(FICHA)).toEqual([]);
	});

	it('la tasa va con un decimal y la cantidad entera', () => {
		expect(textoDelito(3911.866, 'tasa')).toBe('3.911,9');
		expect(textoDelito(0, 'tasa')).toBe('0,0');
		expect(textoDelito(102841, 'cantidad')).toBe('102.841');
		expect(textoDelito(undefined, 'tasa')).toBe('—');
	});

	it('la tabla no mezcla años: un delito sin el último año queda sin valor', () => {
		const p = [{ anio: '2023', valor: 1, estimado: false }, { anio: '2024', valor: 2, estimado: false }];
		expect(hastaElAnio(p, '2025')).toEqual([]);
		expect(hastaElAnio(p, '2024')).toEqual(p);
	});

	it('AC-C26: las notas de cada nivel', () => {
		const ds = delitosDeFicha(FICHA);
		const sec = notasDeSeguridad('seccional_policial', ds).join(' ');
		expect(sec).toContain('Las denuncias incluyen tentativas');
		expect(sec).toContain('calculado por el observatorio con población INE Censo 2023, estimada para la seccional');
		expect(sec).toContain('Las tasas pueden diferir de las del Ministerio del Interior (que usa otra estimación de población).');
		// los años viejos están como los registró el MI: la nota no puede decir que la serie es comparable
		expect(sec).toContain('Cada hecho se cuenta en la seccional que registró el Ministerio del Interior en su momento');
		expect(sec).toContain('un salto en la serie puede deberse a un cambio de límites');
		expect(sec).toContain('seccionales que se suprimieron cuentan en el departamento y en el país, no en otra seccional');
		expect(sec).toContain('la que vive dentro de los límites actuales');
		expect(sec).toContain('el total del país incluye las víctimas en cárceles');
		const depto = notasDeSeguridad('departamento', [{ ...ds[1], tasa: [{ anio: '2025', valor: 1, estimado: false }] }]).join(' ');
		expect(depto).toContain('con población INE estimaciones y proyecciones (revisión 2025).');
		expect(depto).not.toContain('suprimieron');
		const carceles = 'incluye las víctimas en cárceles';
		expect(depto).toContain(carceles);
		for (const nivel of ['pais', 'barrio_mvd']) expect(notasDeSeguridad(nivel, ds).join(' ')).not.toContain(carceles);
		expect(notasDeSeguridad('seccional_policial', [ds[0]]).join(' ')).not.toContain('límites actuales'); // sin tasa
		expect(depto).toContain('corregir también los años anteriores');
		expect(notasDeSeguridad('barrio_mvd', ds).join(' ')).toContain('no publica los homicidios por barrio');
		expect(notasDeSeguridad('seccional_policial', [ds[0]]).join(' ')).toContain('menos de 1.000 habitantes');
	});
});
