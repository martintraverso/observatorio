<script lang="ts">
	// Panel del territorio seleccionado (AC-M3, AC-M4, AC-G2).
	import { tick } from 'svelte';
	import { descargarCsvCompleto } from '../csv.ts';
	import { hrefFicha, hrefMetodo, NOMBRE_NIVEL, rotuloCodigo, type Ficha, type Observacion } from '../datos.ts';
	import { numero, publicado } from '../formato.ts';
	import {
		cambioRespecto,
		cantidadDeLaTasa,
		codigoReferenciaIne,
		etiquetaPeriodo,
		filaApilada,
		fuenteCorta,
		masDelTema,
		minuscula,
		POR_100_MIL,
		textoMargen,
		tituloPanel,
		unidadDe,
		valorDeIndicador,
		type IndicadorMapa
	} from './estado.ts';
	import AdvertenciasFuente from '../AdvertenciasFuente.svelte';
	import MiniMapa from './MiniMapa.svelte';

	let {
		ficha,
		indicador,
		periodo,
		totalPais = 'nunca',
		valorPais = null,
		indicadores = [],
		onelegir,
		oncerrar
	}: {
		ficha: Ficha;
		indicador: string;
		periodo: string;
		/** Si la fuente publica el total del país en este período, solo en otros o nunca (estado.totalDelPais). */
		totalPais?: 'periodo' | 'otros' | 'nunca';
		/** AC-V44 (#251): el total del país que publica la fuente para este indicador y período, o null. */
		valorPais?: number | null;
		/** Los indicadores del mapa (con nombre corto, familia y apertura, M12.1b). */
		indicadores?: IndicadorMapa[];
		/** AC-V46: elegir otro indicador en el mapa, como desde la lista. */
		onelegir?: (codigo: string) => void;
		oncerrar: () => void;
	} = $props();

	// #227: el CSV con la educación aunque el panel no la haya pedido (va aparte)
	let avisoCsv = $state('');
	async function bajarCsv() {
		avisoCsv = '';
		try {
			await descargarCsvCompleto(ficha);
		} catch {
			avisoCsv = 'No se pudo cargar la educación: el CSV no se bajó. Probá de nuevo.';
		}
	}

	let principal = $derived(ficha.observaciones.find((o) => o.indicador === indicador && o.periodo === periodo) ?? null);

	function fuente(o: Observacion): string {
		const c = ficha.capturas[o.captura_id];
		const f = c && ficha.fuentes[c.fuente_id];
		return f ? fuenteCorta(f) : o.captura_id;
	}
	const ind = (o: Observacion) => ficha.indicadores[o.indicador];
	const refFuente = (o: Observacion) => ficha.fuentes[ficha.capturas[o.captura_id]?.fuente_id];
	let actual = $derived(indicadores.find((i) => i.codigo === indicador));
	// AC-V43: nombre corto + apertura + año
	let titulo = $derived(tituloPanel(actual, indicadores) ?? (principal ? ind(principal)?.nombre : '') ?? '');
	const valorDe = (codigo: string, per: string) =>
		ficha.observaciones.find((o) => o.indicador === codigo && o.periodo === per && o.valor !== null) ?? null;
	// AC-V44: el cambio contra el período anterior del indicador
	let cambio = $derived.by(() => {
		const ps = actual?.periodos ?? [];
		const i = ps.indexOf(periodo);
		if (!principal || principal.valor === null || i < 1) return null;
		return cambioRespecto(principal.valor, valorDe(indicador, ps[i - 1])?.valor, ind(principal)?.unidad ?? '', ps[i - 1]);
	});
	// AC-C15 (#313): con menos de 1.000 habitantes no hay tasa: va la cantidad, con el motivo
	let indCantidad = $derived(principal ? null : cantidadDeLaTasa(actual, indicadores));
	let cantidad = $derived(indCantidad && valorDe(indCantidad.codigo, periodo));
	// R6/AC-V20: los mismos decimales para el territorio y el país (hasta 2)
	const decimales = (v: number) => Math.min(2, (String(v).split('.')[1] ?? '').length);
	let decBarras = $derived(principal && ind(principal)?.unidad === POR_100_MIL ? 1 : Math.max(decimales(principal?.valor ?? 0), decimales(valorPais ?? 0)));
	let escala = $derived(Math.max(Math.abs(principal?.valor ?? 0), Math.abs(valorPais ?? 0)) || 1);
	// AC-V45: «Más de <tema> en <territorio>»
	// AC-V46: elegir una fila; la fila pasa a ser el valor principal, así que el foco va a su título
	let tituloValor = $state<HTMLElement | null>(null);
	async function elegirFila(codigo: string) {
		onelegir?.(codigo);
		await tick();
		tituloValor?.focus();
	}
	let mas = $derived(masDelTema(indicadores, (cantidad && indCantidad) || actual, (c) => !!valorDe(c, periodo)));
	// F3.9c2a (AC-I32): un valor calculado con microdatos lleva su margen, la etiqueta y el método; donde el INE publica
	// la misma variante (Montevideo), su cifra va como referencia.
	let margen = $derived(textoMargen(principal?.margen_error_95));
	let calculo = $derived(principal ? ind(principal) : undefined);
	let metodo = $derived(hrefMetodo(calculo));
	let referencia = $derived.by(() => {
		const codigo = codigoReferenciaIne(calculo);
		return codigo ? valorDe(codigo, periodo) : null;
	});
</script>

<article class="panel" aria-labelledby="panel-titulo">
	<header>
		<div>
			<h2 id="panel-titulo">{ficha.nombre}</h2>
			<p class="suave">{NOMBRE_NIVEL[ficha.nivel]} · {rotuloCodigo(ficha.nivel)} {ficha.codigo}</p>
		</div>
		<button type="button" class="cerrar" onclick={oncerrar} aria-label="Cerrar el panel de {ficha.nombre}">✕</button>
	</header>

	{#if ficha.bbox}
		<div class="ubicacion">
			<MiniMapa nombre={ficha.nombre} depto={ficha.depto} nivel={ficha.nivel} bbox={ficha.bbox} />
		</div>
	{/if}

	{#if principal}
		<div class="principal">
			<p class="etiqueta" tabindex="-1" bind:this={tituloValor}>{titulo} · {etiquetaPeriodo(principal.periodo)}</p>
			<p class="valor">
				{valorDeIndicador(principal.valor, ind(principal))} <span class="unidad">{unidadDe(principal.valor, ind(principal)?.unidad ?? '')}</span>
				{#if principal.es_estimado}<span class="estimado">estimado</span>{/if}
			</p>
			{#if margen}<p class="margen">{margen} <span class="suave">de margen de error (95 %)</span></p>{/if}
			{#if calculo?.es_calculado}
				<p class="suave fuente">
					Valor {calculo.etiqueta_calculo}.{#if metodo}{' '}<a href={metodo}>Cómo se calcula</a>{/if}
				</p>
			{/if}
			{#if referencia && referencia.valor !== null}
				<p class="suave fuente referencia">
					Referencia: el INE publica {publicado(referencia.valor)} {ind(referencia)?.unidad} para {ficha.nombre} en {etiquetaPeriodo(
						referencia.periodo
					)}.
				</p>
			{/if}
			{#if totalPais === 'periodo' && valorPais !== null && principal.valor !== null}
				<!-- AC-V44: el territorio y el total del país que publica la fuente, en la misma escala, con los números -->
				<div class="barras">
					<span class="nombre-barra">{ficha.nombre}</span>
					<span class="pista" aria-hidden="true"><span class="relleno territorio" style:width="{(Math.abs(principal.valor) / escala) * 100}%"></span></span>
					<span class="num">{numero(principal.valor, decBarras)}</span>
					<span class="nombre-barra">Total del país</span>
					<span class="pista" aria-hidden="true"><span class="relleno pais" style:width="{(Math.abs(valorPais) / escala) * 100}%"></span></span>
					<span class="num">{numero(valorPais, decBarras)}</span>
				</div>
			{:else if !calculo?.es_calculado}
				<!-- un calculado no lleva esta línea: el observatorio calcula solo departamentos, y el INE sí publica el país -->
				<!-- AC-V11: una línea corta. El total es el que publica la fuente; nunca se calcula sumando territorios. -->
				<p class="suave fuente">
					{#if totalPais === 'otros'}
						Total del país: no publicado para este período (sí para otros, en la <a
							href={hrefFicha({ nivel: 'pais', codigo: 'UY' })}>ficha de Uruguay</a
						>).
					{:else if totalPais === 'periodo'}
						Total del país: en la <a href={hrefFicha({ nivel: 'pais', codigo: 'UY' })}>ficha de Uruguay</a>.
					{:else}
						Total del país: no publicado por la fuente.
					{/if}
				</p>
			{/if}
			{#if cambio}<p class="cambio">{cambio}</p>{/if}
			<AdvertenciasFuente
				fuente={refFuente(principal)?.nombre ?? ''}
				advertencias={refFuente(principal)?.advertencias ?? []}
				resumen={refFuente(principal)?.resumen_advertencias}
			/>
		</div>
	{:else if cantidad && indCantidad}
		<div class="principal">
			<p class="etiqueta">{tituloPanel(indCantidad, indicadores)} · {etiquetaPeriodo(cantidad.periodo)}</p>
			<p class="valor">{publicado(cantidad.valor)} <span class="unidad">{unidadDe(cantidad.valor, indCantidad.unidad)}</span></p>
			<p class="suave fuente">Sin tasa: población muy chica para calcular una tasa.</p>
		</div>
	{:else if actual?.es_calculado && actual.niveles.includes(ficha.nivel)}
		<!-- AC-PB21/AC-I28: el cálculo no publica un valor con CV mayor a 15 %; se dice por qué falta. Solo en el nivel que
		     se calcula: a un barrio o una localidad no le falta por la muestra, no se calcula ahí -->
		<p class="info">
			Sin valor para {ficha.nombre} en {etiquetaPeriodo(periodo)}: con los hogares encuestados ahí, el margen de error sería
			demasiado grande.{#if hrefMetodo(actual)}{' '}<a href={hrefMetodo(actual)}>Cómo se calcula</a>{/if}
		</p>
	{:else}
		<p class="info">Este territorio no tiene datos de este indicador para {etiquetaPeriodo(periodo)}.</p>
	{/if}

	{#if mas.length && actual}
		<!-- AC-V45/AC-V46: hasta 3 indicadores del mismo tema y período; cada fila lo elige en el mapa -->
		<section class="mas" aria-labelledby="mas-titulo">
			<h3 id="mas-titulo">Más de {actual.tema} en {ficha.nombre}</h3>
			<ul>
				{#each mas as m (m.codigo)}
					{@const o = valorDe(m.codigo, periodo)}
					<li>
						<button type="button" class="fila" class:apilada={filaApilada(m.unidad)} onclick={() => elegirFila(m.codigo)}>
							<span class="nombre-fila">{tituloPanel(m, indicadores)}</span>
							<!-- R4: la cifra en una línea; una unidad larga («pesos corrientes por mes») baja debajo, no aplasta el nombre -->
							<span class="valor-fila"><span class="cifra">{valorDeIndicador(o?.valor, m)}</span> {unidadDe(o?.valor, m.unidad)}{#if o?.es_estimado}<span class="estimado">estimado</span>{/if}</span>
						</button>
					</li>
				{/each}
			</ul>
		</section>
	{/if}
	{#if principal || cantidad || mas.length}
		<!-- AC-V47: el año y la fuente, una sola vez, al pie del bloque -->
		{@const o = principal ?? cantidad ?? valorDe(mas[0].codigo, periodo)}
		{#if o}<p class="suave fuente pie-bloque">Todo de {minuscula(etiquetaPeriodo(periodo))} · Fuente: {fuente(o)}</p>{/if}
	{/if}

	<div class="acciones">
		<!-- AC-V65 (#373): con un indicador de educación, la ficha abre su cuadro -->
		<a class="boton primario" href={hrefFicha(ficha, actual?.cuadro)}>Ver ficha completa</a>
		<button type="button" class="boton" onclick={bajarCsv}>Descargar CSV</button>
	</div>
	<p class="visualmente-oculto" role="status" aria-live="polite">{avisoCsv}</p>
	{#if avisoCsv}<p class="error" aria-hidden="true">{avisoCsv}</p>{/if}
</article>

<style>
	.panel {
		display: grid;
		gap: var(--espacio-3);
	}

	header {
		display: flex;
		justify-content: space-between;
		align-items: flex-start;
		gap: var(--espacio-2);
	}

	h2 {
		margin: 0;
	}

	header p {
		margin: var(--espacio-1) 0 0;
		font-size: var(--texto-s);
	}

	h3 {
		font-size: var(--texto-m);
		margin: 0;
	}

	.cerrar {
		min-width: var(--toque-min);
		min-height: var(--toque-min);
		border: 1px solid var(--borde);
		border-radius: var(--radio-s);
		background: var(--tarjeta);
		font-size: var(--texto-m);
		cursor: pointer;
	}

	.ubicacion {
		max-width: 220px;
	}

	@media (max-width: 900px) {
		/* En la hoja inferior, el mini-mapa chico para que se siga viendo el mapa. */
		.ubicacion {
			max-width: 110px;
		}
	}

	.principal p {
		margin: 0;
	}

	.etiqueta {
		font-size: var(--texto-s);
		font-weight: 600;
	}

	.valor {
		font-family: var(--fuente-titulos);
		font-size: var(--texto-xl);
		font-weight: 700;
		line-height: 1.15; /* una unidad larga que baja de línea no deja un hueco */
	}

	.unidad {
		font-size: var(--texto-m);
		font-weight: 500;
		color: var(--texto-suave);
	}

	.fuente {
		font-size: var(--texto-xs);
		margin-top: var(--espacio-1) !important;
	}

	.margen {
		margin: 0;
		font-size: var(--texto-s);
		font-variant-numeric: tabular-nums;
	}




	.estimado {
		margin-left: var(--espacio-1);
		padding: 0 var(--espacio-1);
		border: 1px solid var(--aviso-borde);
		border-radius: var(--radio-s);
		color: var(--aviso-texto);
		background: var(--aviso-fondo);
		font-size: var(--texto-xs);
	}

	/* los botones del mismo ancho, uno debajo del otro: en 330 px dos columnas cortaban el texto (AC-V11) */
	.barras {
		display: grid;
		grid-template-columns: minmax(0, 7.5rem) minmax(0, 1fr) auto;
		align-items: center;
		gap: var(--espacio-1) var(--espacio-2);
		font-size: var(--texto-s);
	}

	.nombre-barra {
		overflow-wrap: anywhere;
	}

	.pista {
		display: block;
		height: 0.75rem;
		background: var(--azul-1);
		border-radius: 999px;
	}

	.relleno {
		display: block;
		height: 100%;
		border-radius: 999px;
	}

	.relleno.territorio {
		background: var(--azul-5);
	}

	.relleno.pais {
		background: var(--azul-3);
	}

	.num {
		white-space: nowrap;
		font-variant-numeric: tabular-nums;
	}

	.cambio {
		margin: 0;
		font-size: var(--texto-s);
	}

	.mas h3 {
		margin: 0 0 var(--espacio-2);
		font-size: var(--texto-m, 1rem);
	}

	.mas ul {
		list-style: none;
		margin: 0;
		padding: 0;
		display: grid;
		gap: var(--espacio-1);
	}

	.fila {
		display: grid;
		grid-template-columns: minmax(0, 1fr) auto;
		align-items: center;
		gap: var(--espacio-2);
		width: 100%;
		min-height: var(--toque-min);
		padding: var(--espacio-2) var(--espacio-3);
		border: 1px solid var(--borde);
		border-radius: var(--radio-s);
		background: var(--tarjeta);
		text-align: left;
		font: inherit;
		font-size: var(--texto-s); /* R3: el nombre más largo (47 caracteres) en 2 líneas al lado del valor */
		color: inherit;
		cursor: pointer;
	}

	.fila:hover {
		border-color: var(--primario);
	}

	.nombre-fila {
		overflow-wrap: anywhere;
	}

	/* R3 (#345): con una unidad larga, el nombre ocupa todo el ancho y la cifra va debajo */
	.fila.apilada {
		grid-template-columns: minmax(0, 1fr);
		gap: var(--espacio-1);
	}

	.fila.apilada .valor-fila {
		max-width: none;
		text-align: left;
	}

	.valor-fila {
		max-width: 11rem;
		text-align: right;
		font-weight: 600;
	}

	.cifra {
		white-space: nowrap;
	}

	.pie-bloque {
		margin: 0;
	}

	.acciones {
		display: grid;
		grid-template-columns: 1fr;
		gap: var(--espacio-2);
	}

	.acciones .boton {
		justify-content: center;
		text-align: center;
	}

	.boton {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		min-height: var(--toque-min);
		padding: 0 var(--espacio-4);
		border-radius: var(--radio-m);
		border: 1px solid var(--borde);
		background: var(--tarjeta);
		color: var(--primario);
		font: inherit;
		font-weight: 600;
		text-decoration: none;
		cursor: pointer;
	}

	.boton.primario {
		background: var(--primario);
		border-color: var(--primario);
		color: var(--sobre-primario);
	}

	.boton.primario:hover {
		background: var(--primario-hover);
	}
</style>
