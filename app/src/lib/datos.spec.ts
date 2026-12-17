import { describe, expect, it, vi } from 'vitest';

vi.mock('$app/paths', () => ({
	asset: (p: string) => `/observatorio${p}`,
	resolve: (ruta: string, p: Record<string, string>) => `/observatorio${ruta.replace(/\[(\w+)\]/g, (_, k) => p[k])}`
}));

const { NIVELES, esNivel, hrefFicha, hrefMetodo, partesId, rotuloCodigo, rutaFicha, urlDatos, leerJson, ErrorDatos } = await import('./datos');

describe('datos', () => {
	it('arma las URL de datos con el base path', () => {
		expect(urlDatos('manifest.json')).toBe('/observatorio/datos-web/manifest.json');
		expect(urlDatos('fichas/segmento/0701001.json')).toBe('/observatorio/datos-web/fichas/segmento/0701001.json');
	});

	it('rutas y ids de territorio', () => {
		expect(rutaFicha({ nivel: 'departamento', codigo: '16' })).toBe('/territorio/departamento/16');
		expect(hrefFicha({ nivel: 'segmento', codigo: '0701001' })).toBe('/observatorio/territorio/segmento/0701001');
		// AC-V65 (#373): con un cuadro del MEC, la ficha abre ese cuadro
		expect(hrefFicha({ nivel: 'departamento', codigo: '07' }, 'II-2.2.13')).toBe('/observatorio/territorio/departamento/07#educacion?cuadro=II-2.2.13');
		expect(partesId('INE-2023/seccion/0701')).toEqual({ nivel: 'seccion', codigo: '0701' });
		expect(esNivel('segmento')).toBe(true);
		expect(esNivel('zona')).toBe(false);
		expect(NIVELES).toHaveLength(11); // F5.3a (#320): seccional_policial
		expect(NIVELES.slice(0, 2)).toEqual(['pais', 'region']); // F3.2: las regiones, después del país
		expect(esNivel('region')).toBe(true);
		expect(esNivel('pais') && esNivel('municipio_mvd')).toBe(true);
		expect(partesId('INE-2023/municipio_mvd/CH')).toEqual({ nivel: 'municipio_mvd', codigo: 'CH' });
	});

	it('F3.9c2a (AC-I32): el enlace al método de un calculado, con el base path', () => {
		expect(hrefMetodo({ metodo_url: '/fuentes/ine_ech_microdatos' })).toBe('/observatorio/fuentes/ine_ech_microdatos');
		expect(hrefMetodo({})).toBeNull();
		expect(hrefMetodo({ metodo_url: 'https://otro.sitio/x' })).toBeNull(); // solo páginas de fuentes del sitio
	});

	it('leerJson usa el fetch recibido y falla con ErrorDatos si no hay archivo', async () => {
		const ok = vi.fn(async () => new Response('{"a":1}', { status: 200 }));
		await expect(leerJson('x.json', ok as unknown as typeof fetch)).resolves.toEqual({ a: 1 });
		expect(ok).toHaveBeenCalledWith('/observatorio/datos-web/x.json');

		const no = vi.fn(async () => new Response('', { status: 404 }));
		await expect(leerJson('falta.json', no as unknown as typeof fetch)).rejects.toBeInstanceOf(ErrorDatos);
	});
});

describe('unirEducacion (#227)', () => {
	it('la ficha principal más su educación dan la ficha completa; sin parte, la misma ficha', async () => {
		const { unirEducacion } = await import('./datos.ts');
		const o = (indicador: string, captura_id: string) => ({ indicador, periodo: '2024', captura_id }) as never;
		const f = {
			id: 'INE-2023/departamento/07',
			observaciones: [o('pob_total', 'c1')],
			indicadores: { pob_total: { tema: 'Población' } },
			capturas: { c1: { fuente_id: 'ine' } },
			fuentes: { ine: { nombre: 'INE' } },
			educacion: true
		} as never;
		const parte = {
			observaciones: [o('edu_x', 'c2')],
			indicadores: { edu_x: { tema: 'Educación' } },
			capturas: { c2: { fuente_id: 'mec' } },
			fuentes: { mec: { nombre: 'MEC' } }
		} as never;
		const u = unirEducacion(f, parte);
		expect(u.observaciones.map((x) => x.indicador)).toEqual(['pob_total', 'edu_x']);
		expect(Object.keys(u.indicadores)).toEqual(['pob_total', 'edu_x']);
		expect(Object.keys(u.capturas)).toEqual(['c1', 'c2']);
		expect(Object.keys(u.fuentes)).toEqual(['ine', 'mec']);
		expect(u.educacion).toBe(false); // nada pendiente
		expect(unirEducacion(f, null)).toBe(f);
	});

	it('#354: el índice y cada cuadro se suman, sin perder los títulos ni la serie del país del índice', async () => {
		const { unirEducacion } = await import('./datos.ts');
		const f = { observaciones: [], indicadores: {}, capturas: {}, fuentes: {}, educacion: true } as never;
		const indice = { observaciones: [], indicadores: {}, capturas: {}, fuentes: {}, cuadros: { a: 'A' }, pais: { x: { '2024': 1 } }, lista: { a: { titulo: 'A', anuario: '2024' } } } as never;
		const cuadro = { observaciones: [], indicadores: {}, capturas: {}, fuentes: {}, pais: { y: { '2024': 2 } } } as never;
		const u = unirEducacion(unirEducacion(f, indice), cuadro);
		expect(u.cuadrosEducacion).toEqual({ a: 'A' });
		expect(u.paisEducacion).toEqual({ x: { '2024': 1 }, y: { '2024': 2 } });
		expect(Object.keys(u.listaEducacion ?? {})).toEqual(['a']);
	});

	it('#354: educacionCompleta pide el índice y todos sus cuadros (el CSV)', async () => {
		const { educacionCompleta } = await import('./datos.ts');
		const pedidos: string[] = [];
		const archivos: Record<string, unknown> = {
			'educacion.json': { observaciones: [], indicadores: {}, capturas: {}, fuentes: {}, lista: { 'II-1.1.1': { titulo: 'x', anuario: '2024' } } },
			'II-1.1.1.json': { observaciones: [{ indicador: 'e', periodo: '2024' }], indicadores: { e: {} }, capturas: {}, fuentes: {} }
		};
		const fetcher = vi.fn(async (url: string) => {
			pedidos.push(url);
			return new Response(JSON.stringify(archivos[url.split('/').at(-1)!]));
		});
		const f = { nivel: 'departamento', codigo: '07', observaciones: [], indicadores: {}, capturas: {}, fuentes: {}, educacion: true } as never;
		const u = await educacionCompleta(f, fetcher as unknown as typeof fetch);
		expect(u.observaciones.map((o) => o.indicador)).toEqual(['e']);
		expect(pedidos.map((p) => p.replace(/.*fichas\//, ''))).toEqual(['departamento/07/educacion.json', 'departamento/07/educacion/II-1.1.1.json']);
	});

	it('#354 (revisión): con el índice y un cuadro ya unidos (el panel del mapa), pide solo los cuadros que faltan', async () => {
		const { educacionCompleta } = await import('./datos.ts');
		const pedidos: string[] = [];
		const fetcher = vi.fn(async (url: string) => {
			pedidos.push(url);
			return new Response(JSON.stringify({ observaciones: [{ indicador: 'b', periodo: '2024' }], indicadores: { b: { cuadro: 'II-1.1.2' } }, capturas: {}, fuentes: {} }));
		});
		const f = {
			nivel: 'departamento', codigo: '07', educacion: false, capturas: {}, fuentes: {},
			observaciones: [{ indicador: 'a', periodo: '2024' }],
			indicadores: { a: { cuadro: 'II-1.1.1' } },
			listaEducacion: { 'II-1.1.1': { titulo: 'x', anuario: '2024' }, 'II-1.1.2': { titulo: 'y', anuario: '2024' } }
		} as never;
		const u = await educacionCompleta(f, fetcher as unknown as typeof fetch);
		expect(pedidos.map((p) => p.replace(/.*fichas\//, ''))).toEqual(['departamento/07/educacion/II-1.1.2.json']);
		expect(u.observaciones.map((o) => o.indicador)).toEqual(['a', 'b']);
	});
});

describe('AC-C30 (#307): el nivel de las seccionales y el rótulo de su código', () => {
	it('«seccional_policial» es un nivel (su ficha carga y se prerenderiza)', () => {
		expect(esNivel('seccional_policial')).toBe(true);
		expect(NIVELES).toContain('seccional_policial');
	});
	it('«Código MI» en las seccionales; «Código INE» en el resto', () => {
		expect(rotuloCodigo('seccional_policial')).toBe('Código MI');
		expect(rotuloCodigo('seccion')).toBe('Código INE');
		expect(partesId('MI-2025/seccional_policial/0110')).toEqual({ nivel: 'seccional_policial', codigo: '0110' });
	});
});
