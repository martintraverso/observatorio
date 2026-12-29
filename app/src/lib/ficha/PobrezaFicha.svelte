<script lang="ts">
	// F6.7b (#485, AC-PB27): la pobreza en la ficha. La fuente, el margen y la etiqueta de lo calculado van una vez, al pie (R7).
	import { hrefFicha, hrefMetodo, type Ficha, type Observacion } from '#lib/datos.ts';
	import { numero } from '#lib/formato.ts';
	import { etiquetaPeriodo, textoMargen } from '#lib/mapa/estado.ts';
	import { referenciasDePobreza, type Pobreza } from './pobreza.ts';
	import SerieFicha from './SerieFicha.svelte';

	let { ficha, pobreza: p, pais, fuenteDe }: { ficha: Ficha; pobreza: Pobreza; pais: Ficha | null; fuenteDe: (o: Observacion) => string } = $props();

	let anio = $derived(p.incidencias[0]?.observacion.periodo ?? '');
	let calculo = $derived(p.calculado ? ficha.indicadores[p.incidencias[0]?.observacion.indicador ?? ''] : undefined);
	let metodo = $derived(hrefMetodo(calculo));
	const mayuscula = (t: string) => t.charAt(0).toUpperCase() + t.slice(1);
	const conMargen = (o: { margen_error_95?: number | null }) => textoMargen(o.margen_error_95);
</script>

{#snippet interior()}<a href="{hrefFicha(ficha.region!)}#pobreza">{ficha.region!.nombre}</a>{/snippet}

<div class="pobreza">
	{#if p.sinValor}
		<div class="info">
			<p>
				Sin valor calculado para {ficha.nombre}: con los hogares encuestados ahí, el margen de error sería demasiado grande.
			</p>
			<p>
				Como referencia, el INE publica para el {@render interior()}:
				{#each referenciasDePobreza(p) as r, i (r.nombre)}{i ? ' y ' : ''}{numero(r.valor, 1)} %{#if conMargen(r)}{' '}({conMargen(r)}){/if} de {r.nombre.toLowerCase()}{/each}
				({referenciasDePobreza(p)[0]?.periodo}).
			</p>
		</div>
	{:else}
		<h3>{p.calculado ? `Pobreza en ${ficha.nombre}, calculada` : `Pobreza e indigencia en ${ficha.nombre}`} · {anio}</h3>
		<div class="tarjetas">
			{#each p.incidencias as x (x.nombre)}
				<div class="tarjeta-cifra">
					<p class="medida">{x.nombre}{#if x.observacion.periodo !== anio}{' '}· {x.observacion.periodo}{/if}</p>
					<p class="cifra">{numero(x.observacion.valor, 1)}{' '}<span class="unidad">%</span></p>
					{#if conMargen(x.observacion)}<p class="chico">{conMargen(x.observacion)} de margen de error (95 %)</p>{/if}
					{#if x.cambio}<p class="chico">{x.cambio}</p>{/if}
					{#if x.referencia}
						<p class="suave chico">
							Referencia: el INE publica {numero(x.referencia.valor, 1)} %{#if conMargen(x.referencia)}{' '}({conMargen(x.referencia)}){/if} para el {@render interior()}.
						</p>
					{/if}
				</div>
			{/each}
		</div>
	{/if}

	{#if p.aperturas.length}
		<div class="tarjetas">
			{#each p.aperturas as a (a.titulo)}
				<table>
					<caption>{a.titulo} · {a.filas[0].observacion.periodo}</caption>
					<thead class="visualmente-oculto"><tr><th scope="col">Grupo</th><th scope="col">Porcentaje</th></tr></thead>
					<tbody>
						{#each a.filas as x (x.nombre)}
							<tr>
								<th scope="row">{x.nombre}</th>
								<td>{numero(x.observacion.valor, 1)} %{#if conMargen(x.observacion)}{' '}<span class="suave">{conMargen(x.observacion)}</span>{/if}</td>
							</tr>
						{/each}
					</tbody>
				</table>
			{/each}
		</div>
	{/if}

	{#if p.lineas.length}
		<table>
			<caption>Líneas por persona, en pesos corrientes por mes · {etiquetaPeriodo(p.lineas[0].observacion.periodo)}</caption>
			<thead class="visualmente-oculto"><tr><th scope="col">Línea</th><th scope="col">Pesos por mes</th></tr></thead>
			<tbody>
				{#each p.lineas as x (x.nombre)}<tr><th scope="row">{x.nombre}</th><td>$ {numero(x.observacion.valor)}</td></tr>{/each}
			</tbody>
		</table>
	{/if}

	{#if ficha.nivel === 'region' && !p.lineas.length}
		<p>
			Las líneas de pobreza se publican para todo el
			<a href="{hrefFicha({ nivel: 'region', codigo: 'interior' })}#pobreza">Interior del país</a>.
		</p>
	{/if}

	{#if p.conEvolucion}
		<details>
			<summary>Evolución de la pobreza{p.lineas.length ? ', la indigencia y las líneas' : ' y la indigencia'}</summary>
			<SerieFicha {ficha} series={p.series} {pais} {fuenteDe} titulo="Pobreza" seccion="pobreza" ordenar={(c) => c} />
		</details>
	{/if}

	{#if p.calculado && calculo}
		<p class="suave chico">
			{mayuscula(calculo.etiqueta_calculo ?? '')}. Una medida con un margen de error demasiado grande no se muestra.{#if metodo}{' '}<a href={metodo}>Cómo se calcula</a>{/if}
		</p>
	{:else if !p.calculado}
		<p class="suave chico">Fuente: INE, Encuesta Continua de Hogares. ±: margen de error (95 %), donde el INE lo publica.</p>
	{/if}
</div>

<style>
	.pobreza {
		display: grid;
		gap: var(--espacio-3);
	}

	h3,
	p {
		margin: 0;
	}

	h3 {
		font-size: var(--texto-m);
	}

	.info {
		display: grid;
		gap: var(--espacio-2);
	}

	.tarjetas {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(min(100%, 220px), 1fr));
		gap: var(--espacio-3);
		align-items: start;
	}

	.tarjeta-cifra {
		display: grid;
		gap: var(--espacio-1);
		height: 100%;
		align-content: start;
		padding: var(--espacio-3);
		border: 1px solid var(--borde);
		border-radius: var(--radio-m, 12px);
		background: var(--tarjeta);
	}

	.medida,
	caption {
		font-weight: 600;
	}

	.cifra {
		font-family: var(--fuente-titulos);
		font-size: 2rem; /* ≥ 28 px, como las tarjetas de ingresos y educación */
		font-weight: 600;
		line-height: 1.1;
		font-variant-numeric: tabular-nums;
	}

	.unidad {
		font-size: var(--texto-m);
		color: var(--texto-suave);
	}

	.chico {
		font-size: var(--texto-s);
	}

	table {
		width: 100%;
		max-width: 36rem;
		border-collapse: collapse;
	}

	caption {
		text-align: left;
		padding-bottom: var(--espacio-1);
	}

	tbody th {
		text-align: left;
		font-weight: 400;
	}

	tbody th,
	td {
		padding: 0.35rem 0;
		border-top: 1px solid var(--borde);
	}

	td {
		text-align: right;
		white-space: nowrap; /* una cifra con su margen: largo acotado (R4) */
		font-variant-numeric: tabular-nums;
	}

	summary {
		min-height: 44px;
		display: list-item;
		padding-block: 0.6rem;
		cursor: pointer;
	}
</style>
