<script lang="ts">
	// M12.4a (#278, AC-V50): la evolución del valor que resume un cuadro, con ejes (AC-V20): marcas redondas en y, al
	// menos 4 años en x, el valor escrito en el primer y el último punto, cada tramo de otro concepto (AC-E30) como
	// serie aparte y un aria-label con todos los valores. Nunca más angosto que 280 px (AC-V49).
	import { numero, publicado } from '../formato.ts';
	import { alturaRotulo, decimalesComunes, geometriaDetalle } from './logica.ts';

	// M14.4a (#371, AC-V56): `maximo` y `alto` para el gráfico grande de la sección (todo el ancho, 320 px de alto)
	// M14.4b (#372, AC-V58): `pais`, el total del país en los mismos tramos, punteado y con leyenda («nombre» y «Total
	// del país»); un año con valor en una sola de las dos series queda como un punto suelto
	// F5.y6 (#476): `rotulo` y `leido`, para períodos que no son años (semestres numerados): lo que dice el eje y lo que
	// dice el aria-label
	type Punto = { anio: string; valor: number };
	let {
		tramos,
		unidad,
		cortes = [],
		maximo = 720,
		alto = 220,
		pais = [],
		nombre = '',
		rotulo = (anio) => anio,
		leido = (anio) => anio
	}: { tramos: Punto[][]; unidad: string; cortes?: string[]; maximo?: number; alto?: number; pais?: Punto[][]; nombre?: string; rotulo?: (anio: string) => string; leido?: (anio: string) => string } =
		$props();

	// se dibuja a su ancho real (entre 280 px y `maximo`): el texto no se agranda ni se achica con el lienzo
	let ancho = $state(560);
	let W = $derived(Math.max(280, Math.min(maximo, ancho)));
	let H = $derived(alto);
	let conPais = $derived(pais.some((t) => t.length > 0));
	let todas = $derived(conPais ? [...tramos, ...pais] : tramos);
	// #374: el margen izquierdo toma el largo de la marca más larga del eje (13 px: ~8 px por cifra), para que
	// «1.100.000» no quede cortado; las marcas no dependen del margen
	let marcas = $derived(geometriaDetalle(todas, 560, alto, { izq: 56, der: 28, arriba: 26, abajo: 30 }).marcasY);
	let MARGEN = $derived({
		izq: Math.max(56, 14 + 8 * Math.max(0, ...marcas.map((m) => numero(m.valor, decimalesComunes(marcas.map((x) => x.valor))).length))),
		der: 28,
		arriba: 26,
		abajo: 30
	});
	// una sola escala para las dos series (un eje, nunca dos)
	let g = $derived(geometriaDetalle(todas, W, H, MARGEN));
	let propias = $derived(g.series.filter((s) => s.tramo < tramos.length));
	let delPais = $derived(g.series.filter((s) => s.tramo >= tramos.length));
	let puntos = $derived(propias.flatMap((s) => s.puntos));
	let dec = $derived(decimalesComunes(puntos.map((p) => p.valor)));
	let primero = $derived(puntos[0]);
	let ultimo = $derived(puntos.at(-1));
	// M14.6 (#362): el valor escrito no tapa ninguna línea (8 px por cifra en negrita)
	const altura = (p: { cx: number; cy: number; valor: number }, hacia: 1 | -1) =>
		alturaRotulo(p, 4 + 8 * numero(p.valor, dec).length, hacia, propias.map((s) => s.puntos), delPais.map((s) => s.puntos), { arriba: 0, abajo: H - MARGEN.abajo - 2 });
	const texto = (ts: Punto[][]) =>
		ts
			.filter((t) => t.length)
			.map((t) => t.map((p) => `${leido(p.anio)}: ${publicado(p.valor)}${unidad ? ` ${unidad}` : ''}`).join('; '))
			.join(' — serie cortada — ');
	let etiqueta = $derived(
		conPais ? `Evolución${nombre ? ` de ${nombre}` : ''}: ${texto(tramos)}. Total del país: ${texto(pais)}` : `Evolución: ${texto(tramos)}`
	);
</script>

<figure class="grafico" bind:clientWidth={ancho}>
	{#if conPais}
		<ul class="leyenda">
			<li><span class="muestra" aria-hidden="true"></span>{nombre}</li>
			<li><span class="muestra pais" aria-hidden="true"></span>Total del país</li>
		</ul>
	{/if}
	<svg viewBox="0 0 {W} {H}" width={W} height={H} role="img" aria-label={etiqueta}>
		{#each g.marcasY as m (m.valor)}
			<line class="guia" x1={MARGEN.izq} x2={W - MARGEN.der} y1={m.y} y2={m.y} />
			<text class="eje" x={MARGEN.izq - 6} y={m.y} text-anchor="end" dominant-baseline="middle">{numero(m.valor, decimalesComunes(g.marcasY.map((x) => x.valor)))}</text>
		{/each}
		<line class="eje-linea" x1={MARGEN.izq} x2={W - MARGEN.der} y1={H - MARGEN.abajo} y2={H - MARGEN.abajo} />
		{#each g.etiquetasX as e (e.anio)}
			<text class="eje" x={e.x} y={H - MARGEN.abajo + 18} text-anchor="middle">{rotulo(e.anio)}</text>
		{/each}
		{#each delPais as s, i (i)}
			<polyline class="serie pais" points={s.puntos.map((p) => `${p.cx},${p.cy}`).join(' ')} />
			{#each s.puntos as p (p.anio)}<circle class="punto pais" cx={p.cx} cy={p.cy} r="3.5" />{/each}
		{/each}
		{#each propias as s, i (i)}
			<polyline class="serie" class:otro={s.tramo % 2 === 1} points={s.puntos.map((p) => `${p.cx},${p.cy}`).join(' ')} />
			{#each s.puntos as p (p.anio)}<circle class="punto" class:otro={s.tramo % 2 === 1} cx={p.cx} cy={p.cy} r="3.5" />{/each}
		{/each}
		{#if primero}<text class="valor" x={primero.cx} y={altura(primero, 1)} text-anchor="start">{numero(primero.valor, dec)}</text>{/if}
		{#if ultimo && ultimo !== primero}<text class="valor" x={ultimo.cx} y={altura(ultimo, -1)} text-anchor="end">{numero(ultimo.valor, dec)}</text>{/if}
	</svg>
	<figcaption class="suave">
		{[unidad, g.empiezaEnCero ? '' : 'El eje no empieza en 0.'].filter(Boolean).join(' · ')}
		{#if cortes.length}<span class="corte"> · Serie cortada: {cortes.join(' ')}</span>{/if}
	</figcaption>
</figure>

<style>
	.grafico {
		margin: 0 0 var(--espacio-3);
		min-width: 280px;
	}

	svg {
		display: block;
		max-width: none;
	}

	.guia {
		stroke: var(--borde);
	}

	.eje-linea {
		stroke: var(--texto-suave);
	}

	.eje {
		fill: var(--texto-suave);
		font-size: 13px;
	}

	.serie {
		fill: none;
		stroke: var(--primario);
		stroke-width: 2.5;
	}

	.serie.otro {
		stroke: var(--azul-3);
		stroke-dasharray: 6 4;
	}

	.punto {
		fill: var(--primario);
	}

	.punto.otro {
		fill: var(--azul-3);
	}

	/* AC-V58: el país, gris y punteado (la forma lo distingue, no solo el color), debajo del territorio */
	.serie.pais {
		stroke: var(--texto-suave);
		stroke-width: 2;
		stroke-dasharray: 2 4;
		stroke-linecap: round;
	}

	.punto.pais {
		fill: var(--tarjeta);
		stroke: var(--texto-suave);
		stroke-width: 2;
	}

	.leyenda {
		display: flex;
		flex-wrap: wrap;
		gap: var(--espacio-1) var(--espacio-3);
		margin: 0 0 var(--espacio-1);
		padding: 0;
		list-style: none;
		font-size: var(--texto-s);
	}

	.leyenda li {
		display: inline-flex;
		align-items: center;
		gap: 6px;
	}

	/* la muestra repite el trazo de cada serie: sólido el territorio, punteado el país */
	.muestra {
		display: inline-block;
		width: 28px;
		border-top: 2.5px solid var(--primario);
	}

	.muestra.pais {
		border-top: 2px dotted var(--texto-suave);
	}

	/* el valor escrito no queda tapado por la línea: un halo del color del fondo */
	.valor {
		font-size: 14px;
		font-weight: 600;
		fill: var(--texto);
		stroke: var(--tarjeta);
		stroke-width: 4px;
		paint-order: stroke;
	}

	figcaption {
		font-size: var(--texto-s);
	}
</style>
