<script lang="ts">
	// F5.y6 (#476, AC-VI18…VI20): la victimización que declaran los encuestados, en la sección Seguridad del país. La
	// fuente, el margen y la aclaración del INE van una vez, al pie (R7).
	import type { Ficha, Observacion } from '#lib/datos.ts';
	import { numero } from '#lib/formato.ts';
	import { etiquetaPeriodo, textoMargen } from '#lib/mapa/estado.ts';
	import SerieFicha from './SerieFicha.svelte';
	import type { Evolucion, Medida, Victimizacion } from './victimizacion.ts';

	let { ficha, victimizacion: v, fuenteDe }: { ficha: Ficha; victimizacion: Victimizacion; fuenteDe: (o: Observacion) => string } = $props();

	const conMargen = (o: Observacion) => textoMargen(o.margen_error_95);
	/** La ficha con los nombres cortos en el selector de la evolución. */
	const conNombres = (e: Evolucion): Ficha => ({
		...ficha,
		indicadores: {
			...ficha.indicadores,
			...Object.fromEntries([...e.series.keys()].map((c) => [c, { ...ficha.indicadores[c], nombre: e.nombres[c] }]))
		}
	});
</script>

{#snippet tabla(titulo: string, columnas: [string, string], filas: Medida[], unidad: string)}
	<table>
		<caption>{titulo}</caption>
		<thead class="visualmente-oculto"><tr><th scope="col">{columnas[0]}</th><th scope="col">{columnas[1]}</th></tr></thead>
		<tbody>
			{#each filas as x (x.nombre)}
				<tr>
					<th scope="row">{x.nombre}{#if x.cambio}<span class="suave chico cambio">{x.cambio}</span>{/if}</th>
					<td>{numero(x.observacion.valor, 1)}{unidad}{#if conMargen(x.observacion)}{' '}<span class="suave">{conMargen(x.observacion)}</span>{/if}</td>
				</tr>
			{/each}
		</tbody>
	</table>
{/snippet}

<div class="victimizacion">
	<h3>Delitos que declaran los hogares y las personas · {etiquetaPeriodo(v.periodo)}</h3>
	<div class="grilla">
		{#each v.tarjetas as x (x.nombre)}
			<div class="tarjeta-cifra">
				<p class="medida">{x.nombre}</p>
				<p class="cifra">{numero(x.observacion.valor, 1)}{' '}<span class="unidad">%</span></p>
				{#if conMargen(x.observacion)}<p class="chico">{conMargen(x.observacion)} de margen de error (95 %)</p>{/if}
				{#if x.cambio}<p class="chico">{x.cambio}</p>{/if}
				{#if x.porTipo.length}
					<p class="suave chico">{#each x.porTipo as t, i (t.nombre)}{i ? ' · ' : ''}{t.nombre}: {numero(t.observacion.valor, 1)} %{/each}</p>
				{/if}
			</div>
		{/each}
	</div>
	<div class="grilla tablas">
		{#if v.eventos.length}{@render tabla('Delitos por mes, en miles', ['Delito', 'Miles por mes'], v.eventos, '')}{/if}
		{#if v.percepcion.length}
			{@render tabla('Cómo se sienten las personas al caminar solas de noche por su barrio', ['Percepción', 'Porcentaje'], v.percepcion, ' %')}
		{/if}
	</div>

	{#each v.evolucion as e (e.seccion)}
		<details>
			<summary>{e.titulo}</summary>
			<SerieFicha ficha={conNombres(e)} series={e.series} pais={null} {fuenteDe} titulo={e.titulo} seccion={e.seccion} ordenar={(c) => c} />
		</details>
	{/each}

	<p class="suave chico">
		Fuente: INE, Encuesta Continua de Hogares. Promedios mensuales del semestre. ±: margen de error (95 %), donde el INE lo publica. El INE
		aclara que estas cifras no se comparan directo con los delitos denunciados del Ministerio del Interior: se miden de otra forma.
	</p>
</div>

<style>
	.victimizacion {
		display: grid;
		grid-template-columns: minmax(0, 1fr);
		gap: var(--espacio-3);
		margin-top: var(--espacio-4);
	}

	h3,
	p {
		margin: 0;
	}

	h3 {
		font-size: var(--texto-m);
	}

	.grilla {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(min(100%, 220px), 1fr));
		gap: var(--espacio-3);
		align-items: start;
	}

	.tablas {
		grid-template-columns: repeat(auto-fit, minmax(min(100%, 280px), 1fr));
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
		font-size: 2rem;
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

	.cambio {
		display: block;
	}

	tbody th,
	td {
		padding: 0.35rem 0;
		border-top: 1px solid var(--borde);
		vertical-align: top;
	}

	td {
		padding-left: var(--espacio-2);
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
