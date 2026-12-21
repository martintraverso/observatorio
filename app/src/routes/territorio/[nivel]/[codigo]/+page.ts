import { error } from '@sveltejs/kit';
import { CARPETA_DATOS, cargarFicha, ErrorDatos, esNivel, leerJson } from '#lib/datos.ts';
import { zoomMinimo, type NivelCatalogo } from '#lib/mapa/estado.ts';
import type { PageLoad } from './$types';

// #441: al prerenderizar, los JSON se leen del disco (static/datos-web/, que arma preparar-datos.mjs) y no con el `fetch`
// de SvelteKit, que los copia dentro de cada página: eran el 59 % del HTML de /territorio y, con Seguridad, el sitio
// pasaba de 1 GB. La página sigue prerenderizada y legible sin JavaScript (AC-G3); al hidratar, el navegador pide la
// ficha a datos-web/ (la misma que bajaría al navegar dentro del sitio).
const delDisco: typeof fetch = async (entrada) => {
	const { readFile } = await import('node:fs/promises');
	const ruta = new URL(String(entrada), 'http://prerender').pathname;
	const archivo = `static${decodeURIComponent(ruta.slice(ruta.indexOf(`/${CARPETA_DATOS}/`)))}`;
	try {
		return new Response(await readFile(archivo), { headers: { 'content-type': 'application/json' } });
	} catch {
		return new Response(null, { status: 404 });
	}
};

export const load: PageLoad = async ({ params, fetch: fetchKit }) => {
	if (!esNivel(params.nivel)) error(404, `No existe el nivel territorial «${params.nivel}».`);
	const fetch = import.meta.env.SSR ? delDisco : fetchKit;
	try {
		const ficha = await cargarFicha(params.nivel, params.codigo, fetch);
		// F2.8c: si la ficha trae series (p. ej. la ECH), el total del país tal como lo publica la fuente.
		// La población anual (#441) va en una tabla, sin comparar con el país: no cuenta.
		const conSeries =
			ficha.nivel !== 'pais' && ficha.observaciones.some((o) => o.tipo_periodo !== 'censo' && ficha.indicadores[o.indicador]?.tema !== 'Población');
		const pais = conSeries ? await cargarFicha('pais', 'UY', fetch).catch(() => null) : null;
		// M11.2: el zoom desde el que el nivel está en el PMTiles, del catálogo (lo usa el localizador de cerca).
		const catalogo = await leerJson<NivelCatalogo[]>('niveles.json', fetch).catch(() => []);
		return { ficha, pais, minzoom: zoomMinimo(catalogo, ficha.nivel) };
	} catch (e) {
		if (e instanceof ErrorDatos && e.status === 404) {
			error(404, `No hay un territorio con código ${params.codigo} en el nivel ${params.nivel}.`);
		}
		throw e;
	}
};
