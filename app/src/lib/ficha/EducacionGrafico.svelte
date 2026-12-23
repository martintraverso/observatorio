<script lang="ts">
	// M14.4a (#371, D-M14.1/D-M14.2): la educación de la ficha en un solo gráfico grande, como «Trabajo e ingresos»:
	// selects «Nivel» y «Cuadro» (AC-V54/AC-V55), una línea de resumen (cifra, cambio en palabras, país y «calculado»),
	// el gráfico con ejes (AC-V56, AC-V59) y el detalle del cuadro plegado (AC-V60). Reemplaza la grilla de tarjetas.
	import { tick, untrack } from 'svelte';
	import { replaceState } from '$app/navigation';
	import { page } from '$app/state';
	import { publicado } from '../formato.ts';
	import TablaDesplazable from '../TablaDesplazable.svelte';
	import VerPor from '../VerPor.svelte';
	import type { OpcionVerPor } from '../mapa/estado.ts';
	import { anuncioReinicio, filtrosEducacion, textoElegido, vistaEducacion } from './aperturas.ts';
	import GraficoCuadro from './GraficoCuadro.svelte';
	import { cambioCuadro, cuadroDelFragmento, esMatricula, elegirCuadro, fragmentoEducacion, opcionesEducacion, type cuadrosEducacion } from './logica.ts';

	// M14.4b (#372, AC-V58): `territorio` nombra la serie en la leyenda; en la ficha del país no hay línea del país
	let {
		niveles: todos,
		anunciar = () => {},
		territorio = '',
		esPais = false,
		pedir = () => Promise.resolve()
	}: {
		niveles: ReturnType<typeof cuadrosEducacion>;
		anunciar?: (texto: string) => void;
		territorio?: string;
		esPais?: boolean;
		/** #354: pide los valores de un cuadro del índice que todavía no llegó. */
		pedir?: (cuadro: string) => Promise<void>;
	} = $props();

	let niveles = $derived(opcionesEducacion(todos));
	// AC-V65 (#373, D-M14.6): `#educacion?cuadro=<código>` abre ese cuadro (y su nivel); un código desconocido, el primero
	// (solo al crear el componente: la página lo vuelve a crear con cada ficha)
	const desdeUrl = untrack(() => elegirCuadro(opcionesEducacion(todos), cuadroDelFragmento(page.url.hash)));
	let nivel = $state(desdeUrl?.nivel ?? '');
	let codigo = $state(desdeUrl?.cuadro ?? '');
	let abierto = $state(false);
	let ancho = $state(0);

	let elegido = $derived(niveles.find((n) => n.nivel === nivel) ?? niveles[0]);
	let cuadros = $derived(elegido?.grupos.flatMap((g) => g.cuadros) ?? []);
	let cuadro = $derived(cuadros.find((x) => x.cuadro === codigo) ?? cuadros[0]);
	// M14.5 (#361, AC-V61): lo elegido en «Ver por»; null = el total del cuadro (o su primera apertura, D-M14.8). Al
	// cambiar de cuadro vuelve solo, porque el indicador elegido no es del otro cuadro
	let apertura = $state<string | null>(null);
	let filtros = $derived(cuadro ? filtrosEducacion(cuadro, apertura) : []);
	let elegidoTexto = $derived(cuadro ? textoElegido(cuadro, apertura) : '');
	let c = $derived(cuadro && vistaEducacion(cuadro, apertura));
	let cambio = $derived(
		c?.principal ? cambioCuadro(c.principal.observacion.valor, c.anterior, c.principal.unidad, c.tramos.length > 1) : null
	);
	let puntos = $derived(c?.tramos.flat() ?? []);
	// M14.4d (#374): la serie nacional no es un cuadro numerado: se nombra por su hoja (nunca por el código interno)
	let deCuadro = $derived(esMatricula(c?.cuadro) ? 'de la hoja «Matrícula del sistema»' : `del cuadro ${c?.cuadro}`);
	let seriePais = $derived(esPais ? [] : (c?.seriePais ?? []));
	// AC-V60: la tabla de la serie, por año, con el país al lado cuando se dibuja
	let filasSerie = $derived.by(() => {
		const delPais = new Map(seriePais.flat().map((p) => [p.anio, p.valor]));
		const propios = new Map(puntos.map((p) => [p.anio, p.valor]));
		return [...new Set([...propios.keys(), ...delPais.keys()])]
			.sort()
			.map((anio) => ({ anio, valor: propios.get(anio) ?? null, pais: delPais.get(anio) ?? null }));
	});
	let conPais = $derived(seriePais.some((t) => t.length > 0));
	// AC-V56: 320 px de alto con lugar (desde 1024 la sección tiene más de 600 px), 220 en el celular
	let alto = $derived(ancho >= 600 ? 320 : 220);

	// #354: un cuadro que no llegó se pide al elegirlo; si falla, se dice y se puede reintentar
	let fallo = $state('');
	$effect(() => {
		const x = c;
		if (x?.pendiente && fallo !== x.cuadro) pedir(x.cuadro).catch(() => (fallo = x.cuadro));
	});
	function reintentar() {
		fallo = '';
	}

	// AC-V51: los años de los anuarios y los cuadros de la sección, para la fuente al pie
	// M14.4d (#374): la serie nacional de matrícula no tiene número de cuadro: se nombra por su hoja
	let pie = $derived.by(() => {
		const todosLos = todos.flatMap((n) => n.grupos.flatMap((g) => g.cuadros));
		if (!todosLos.length) return null;
		// F4.9d2 (#459): también los años de las series que se dibujan (desde 2017 en los cuadros comparables): cada año
		// sale del anuario de ese año, aunque la fuente del cuadro nombre el más reciente. No la serie nacional de
		// matrícula (2002–2024), que sale entera del anuario más reciente.
		const deSeries = todosLos.filter((x) => !esMatricula(x.cuadro)).flatMap((x) => (x.tramos ?? []).flat().map((p) => p.anio));
		const delPie = todosLos.map((x) => /Educación (\d{4}),/.exec(x.fuente)?.[1]);
		const anios = [...new Set([...delPie, ...deSeries].filter((a): a is string => !!a && /^\d{4}$/.test(a)))].sort();
		const rango = anios.length > 1 ? `${anios[0]}–${anios.at(-1)}` : (anios[0] ?? '');
		const cs = todosLos.filter((x) => !esMatricula(x.cuadro));
		const cuadros = cs.length > 1 ? `cuadros ${cs[0].cuadro} a ${cs.at(-1)!.cuadro}` : cs.length ? `cuadro ${cs[0].cuadro}` : '';
		const hoja = cs.length < todosLos.length ? 'hoja «Matrícula del sistema»' : '';
		return { anios: rango, cuadros: [hoja, cuadros].filter(Boolean).join(' y ') };
	});

	function cambiarNivel(e: Event) {
		nivel = (e.currentTarget as HTMLSelectElement).value;
		const primero = (niveles.find((n) => n.nivel === nivel)?.grupos[0]?.cuadros[0]) ?? null;
		codigo = primero?.cuadro ?? '';
		abierto = false;
		apertura = null;
		// AC-V55: el cuadro cambió solo; se anuncia en la región viva de la página
		if (primero) anunciar(`Cuadro: ${primero.tituloCorto}`);
		if (codigo) enLaUrl(codigo);
	}

	function cambiarCuadro(e: Event) {
		codigo = (e.currentTarget as HTMLSelectElement).value;
		abierto = false;
		apertura = null;
		enLaUrl(codigo);
	}

	async function elegirApertura(o: OpcionVerPor) {
		const conFoco = document.activeElement !== document.body; // Safari no enfoca un radio con el mouse: ahí no hay qué recuperar
		apertura = o.codigo;
		const texto = anuncioReinicio(cuadro, o);
		if (texto) anunciar(texto);
		// si el grupo elegido desaparece o pasa de desplegable a botones, el foco no se pierde (como en el mapa)
		await tick();
		if (conFoco && document.activeElement === document.body)
			(document.querySelector<HTMLElement>('#educacion .ver-por :is(input:checked, select)') ?? document.getElementById('educacion-cuadro'))?.focus();
	}

	/** AC-V65: el cuadro elegido queda en el fragmento, sin entradas nuevas en el historial (se comparte el enlace). */
	function enLaUrl(cuadro: string) {
		replaceState(fragmentoEducacion(cuadro), page.state);
	}
</script>

{#if c}
	<div class="educacion-grafico" bind:clientWidth={ancho}>
		<div class="controles">
			<div class="control">
				<label for="educacion-nivel">Nivel</label>
				<select id="educacion-nivel" value={elegido.nivel} onchange={cambiarNivel}>
					{#each niveles as n (n.nivel)}<option value={n.nivel}>{n.nivel}</option>{/each}
				</select>
			</div>
			<div class="control">
				<label for="educacion-cuadro">Cuadro</label>
				<select id="educacion-cuadro" value={c.cuadro} onchange={cambiarCuadro}>
					{#each elegido.grupos as g (g.grupo)}
						<optgroup label={g.grupo}>
							{#each g.cuadros as x (x.cuadro)}<option value={x.cuadro}>{x.tituloCorto}</option>{/each}
						</optgroup>
					{/each}
				</select>
			</div>
		</div>

		<VerPor {filtros} elegir={elegirApertura} />

		{#if c.pendiente}
			<div class="resumen" data-cuadro={c.cuadro} aria-busy={fallo !== c.cuadro}>
				<p class="titulo">{c.tituloCorto}</p>
				{#if fallo === c.cuadro}
					<div class="error" role="alert">
						<p>No se pudo cargar este cuadro.</p>
						<button type="button" class="boton" onclick={reintentar}>Reintentar</button>
					</div>
				{:else}
					<p class="info vacio" role="status">Cargando…</p>
				{/if}
			</div>
		{:else}
		<!-- D-M14.2: una línea de resumen sobre el gráfico, en lugar de la tarjeta -->
		<div class="resumen" data-cuadro={c.cuadro}>
			<p class="titulo">{c.tituloCorto}{elegidoTexto ? `: ${elegidoTexto}` : ''} · {c.anio}</p>
			{#if c.principal}
				<p class="valor">
					<span class="cifra">{publicado(c.principal.observacion.valor)}</span>
					<span class="unidad">{c.principal.unidad}</span>
					{#if cambio}
						<span class="cambio">{#if cambio.flecha}<span class="flecha" aria-hidden="true">{cambio.flecha}</span>{/if}{cambio.texto}</span>
					{/if}
					{#if c.pais !== null}<span class="pais suave">País: {publicado(c.pais)} {c.principal.unidad}</span>{/if}
					{#if c.principal.calculado}<span class="calculado">calculado</span>{/if}
				</p>
			{:else}
				<p class="valor suave">Este cuadro no tiene un total publicado: sus aperturas están en el detalle.</p>
			{/if}
		</div>

		<!-- AC-V56: con un solo año, la cifra de arriba alcanza (sin gráfico, R6) -->
		{#if puntos.length > 1}
			<GraficoCuadro
				tramos={c.tramos}
				unidad={c.principal?.unidad ?? ''}
				cortes={c.cortes}
				maximo={4000}
				{alto}
				pais={seriePais}
				nombre={territorio}
			/>
		{/if}

		<button
			type="button"
			class="ver-detalle"
			aria-expanded={abierto}
			aria-controls="detalle-{c.cuadro}"
			onclick={() => (abierto = !abierto)}
		>
			Detalle {deCuadro}
		</button>
		<div class="detalle" id="detalle-{c.cuadro}" hidden={!abierto}>
			{#if abierto}
				<p class="titulo-mec suave">{c.titulo} ({deCuadro.replace(/^del? (la )?/, '')})</p>
				{#if c.tabla.length}
					<TablaDesplazable etiqueta="Aperturas {deCuadro}" clase="tabla-apilada">
						<table>
							<caption class="visualmente-oculto">Aperturas {deCuadro}</caption>
							<thead>
								<tr>
									<th scope="col">Apertura</th>
									{#each c.anios as a (a)}<th scope="col" class="num">{a}</th>{/each}
								</tr>
							</thead>
							<tbody>
								{#each c.tabla as f (f.indicador)}
									<tr>
										<th scope="row">
											{f.etiqueta}
											{#if f.calculado}<span class="calculado">calculado</span>{/if}
										</th>
										{#if c.anios.length > 1}<td class="num" data-etiqueta={c.anios[0]}>{publicado(f.anterior)}</td>{/if}
										<td class="num" data-etiqueta={c.anios.at(-1)}><span>{publicado(f.ultimo)} <span class="unidad">{f.unidad}</span></span></td>
									</tr>
								{/each}
							</tbody>
						</table>
					</TablaDesplazable>
				{/if}
				{#if c.nota}<p class="nota">{c.nota}</p>{/if}
				{#if puntos.length > 1}
					<!-- AC-V60: la serie del gráfico como tabla (equivalente accesible). #395: el espacio antes de la unidad va
					     explícito ({' '}): Svelte quita el espacio con que empieza un bloque {#if} -->
					<table class="serie-tabla">
						<caption>Serie del gráfico{c.principal ? `: ${c.principal.etiqueta}` : ''}</caption>
						<thead>
							<tr>
								<th scope="col">Año</th>
								<th scope="col" class="num">{conPais ? territorio || 'Valor' : 'Valor'}</th>
								{#if conPais}<th scope="col" class="num">Total del país</th>{/if}
							</tr>
						</thead>
						<tbody>
							{#each filasSerie as fila (fila.anio)}
								<tr>
									<th scope="row">{fila.anio}</th>
									<td class="num">{publicado(fila.valor)}{#if fila.valor !== null}{' '}<span class="unidad">{c.principal?.unidad ?? ''}</span>{/if}</td>
									{#if conPais}<td class="num">{publicado(fila.pais)}{#if fila.pais !== null}{' '}<span class="unidad">{c.principal?.unidad ?? ''}</span>{/if}</td>{/if}
								</tr>
							{/each}
						</tbody>
					</table>
				{/if}
			{/if}
		</div>
		{/if}
	</div>
{/if}

{#if pie}
	<!-- AC-V51 (#279): la fuente, una vez por sección; el detalle conserva el código de su cuadro -->
	<div class="pie-educacion">
		<p class="suave">
			Fuente de esta sección: MEC, Anuario Estadístico de Educación {pie.anios} ({pie.cuadros}).
			«Calculado»: lo calcula el observatorio a partir de los valores que publica el MEC (una tasa o un porcentaje).
		</p>
	</div>
{/if}

<style>
	.controles {
		display: flex;
		flex-wrap: wrap;
		gap: var(--espacio-3);
		margin: var(--espacio-3) 0;
	}

	.control {
		display: flex;
		flex-direction: column;
		gap: var(--espacio-1);
		min-width: 0;
		flex: 1 1 16rem;
		max-width: 100%;
	}

	label {
		font-weight: 600;
		font-size: var(--texto-s);
	}

	select {
		min-height: var(--toque-min);
		width: 100%;
		max-width: 100%;
		min-width: 0;
		padding: 0 var(--espacio-2);
		border: 1px solid var(--borde);
		border-radius: var(--radio-s);
		background: var(--tarjeta);
		color: var(--texto);
		font: inherit;
	}

	.resumen {
		margin-top: var(--espacio-3);
	}

	.resumen p {
		margin: 0 0 var(--espacio-1);
	}

	.titulo {
		font-weight: 600;
		overflow-wrap: anywhere;
	}

	.valor {
		display: flex;
		flex-wrap: wrap;
		align-items: baseline;
		column-gap: var(--espacio-3);
		row-gap: var(--espacio-1);
	}

	.cifra {
		font-family: var(--fuente-titulos);
		font-size: 2rem; /* ≥ 28 px, estilo KPI */
		font-weight: 600;
		line-height: 1.1;
	}

	.cambio,
	.pais,
	.calculado {
		font-size: var(--texto-s);
	}

	.calculado {
		font-style: italic;
	}

	.flecha {
		margin-right: 0.35em;
	}

	.unidad {
		color: var(--texto-suave);
	}

	.ver-detalle {
		min-height: var(--toque-min);
		padding: 0 var(--espacio-3);
		border: 1px solid var(--borde);
		border-radius: var(--radio-s);
		background: var(--tarjeta);
		color: var(--primario);
		font: inherit;
		font-size: var(--texto-s);
		cursor: pointer;
		text-align: left;
	}

	.ver-detalle[aria-expanded='true'] {
		border-color: var(--primario);
	}

	.detalle {
		padding-top: var(--espacio-3);
	}

	.titulo-mec,
	.nota {
		font-size: var(--texto-s);
	}

	.nota {
		margin-top: var(--espacio-2);
	}

	table {
		border-collapse: collapse;
		width: 100%;
		font-size: var(--texto-s);
	}

	.serie-tabla {
		margin-top: var(--espacio-3);
		width: auto;
	}

	caption {
		text-align: left;
		font-weight: 600;
		padding-bottom: var(--espacio-1);
	}

	th,
	td {
		padding: var(--espacio-1) var(--espacio-2);
		border-bottom: 1px solid var(--borde);
		text-align: left;
		vertical-align: top;
	}

	/* la columna de la apertura toma el lugar que queda y se ajusta: los años siempre se ven */
	tbody th,
	thead th:first-child {
		width: 100%;
	}

	.serie-tabla tbody th,
	.serie-tabla thead th:first-child {
		width: auto;
	}

	tbody th {
		font-weight: 400;
		overflow-wrap: anywhere;
	}

	td.num,
	th.num {
		white-space: nowrap;
		text-align: right;
	}

	.pie-educacion {
		margin-top: var(--espacio-4);
		font-size: var(--texto-s);
	}
</style>
