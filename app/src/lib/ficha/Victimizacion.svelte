<script lang="ts">
	// F5.y6 (#476, AC-VI18…VI20): la victimización que declaran los encuestados, en la sección Seguridad del país. La
	// fuente, el margen y la aclaración del INE van una vez, al pie (R7).
	import type { Observacion } from '#lib/datos.ts';
	import { numero } from '#lib/formato.ts';
	import { etiquetaPeriodo, textoMargen } from '#lib/mapa/estado.ts';
	import GraficoCuadro from './GraficoCuadro.svelte';
	import { semestreAnterior, semestreDeNumero, type Medida, type Victimizacion } from './victimizacion.ts';

	let { victimizacion: v }: { victimizacion: Victimizacion } = $props();

	const conMargen = (o: Observacion) => textoMargen(o.margen_error_95);
	let codigo = $state('');
	let ancho = $state(0);
	let series = $derived(v.evolucion.flatMap((g) => g.series));
	let elegida = $derived(series.find((s) => s.codigo === codigo) ?? series[0]);
	let hayCambios = $derived([...v.tarjetas, ...v.eventos, ...v.percepcion].some((m) => m.cambio));
	/** «S1 2026», como lo escribe el INE: entra cuatro veces en un celular. */
	const corto = (n: string) => semestreDeNumero(n).replace(/^(\d+)-(S\d)$/, '$2 $1');
	const largo = (n: string) => etiquetaPeriodo(semestreDeNumero(n));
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
	<h3>Robos y estafas que declaran los hogares y las personas · {etiquetaPeriodo(v.periodo)}</h3>
	{#if hayCambios}<p class="chico">Los cambios son respecto al {etiquetaPeriodo(semestreAnterior(v.periodo))}.</p>{/if}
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

	{#if elegida}
		<details>
			<summary>Evolución por semestre</summary>
			<div class="evolucion" bind:clientWidth={ancho}>
				<label for="victimizacion-serie">Dato</label>
				<select id="victimizacion-serie" value={elegida.codigo} onchange={(e) => (codigo = e.currentTarget.value)}>
					{#each v.evolucion as g (g.titulo)}
						<optgroup label={g.titulo}>
							{#each g.series as s (s.codigo)}<option value={s.codigo}>{s.nombre}</option>{/each}
						</optgroup>
					{/each}
				</select>
				<GraficoCuadro tramos={[elegida.puntos]} unidad={elegida.unidad} maximo={4000} alto={ancho >= 600 ? 320 : 220} rotulo={corto} leido={largo} />
				<p class="suave chico">El CSV de la ficha trae también los valores por año y los delitos con violencia.</p>
			</div>
		</details>
	{/if}

	<p class="suave chico">
		Fuente: INE, Encuesta Continua de Hogares. Promedios mensuales del semestre. ±: margen de error (95 %), donde el INE lo publica. Un
		cambio entre semestres puede deberse a la muestra o a la época del año: el INE advierte que muchos delitos son estacionales. También
		aclara que estas cifras no son comparables con los delitos denunciados del Ministerio del Interior, que se miden de otra forma.
	</p>
</div>

<style>
	.victimizacion {
		display: grid;
		grid-template-columns: minmax(0, 1fr);
		gap: var(--espacio-3);
		margin-top: var(--espacio-4);
	}

	/* debajo de los delitos denunciados: otra fuente y otra medida */
	:global(.seguridad) + .victimizacion {
		padding-top: var(--espacio-4);
		border-top: 1px solid var(--borde);
	}

	.evolucion {
		display: grid;
		grid-template-columns: minmax(0, 1fr);
		gap: var(--espacio-1);
	}

	label {
		font-weight: 600;
		font-size: var(--texto-s);
	}

	select {
		min-height: var(--toque-min);
		width: 100%;
		max-width: 32rem;
		padding: 0 var(--espacio-2);
		border: 1px solid var(--borde);
		border-radius: var(--radio-s);
		background: var(--tarjeta);
		color: var(--texto);
		font: inherit;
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
