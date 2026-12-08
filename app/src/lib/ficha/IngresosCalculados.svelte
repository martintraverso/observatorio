<script lang="ts">
	// F3.9c2b (#344, AC-I32): el ingreso medio del departamento calculado por el observatorio con los microdatos de
	// la ECH (regla 7 de SYSTEM.md §4): cifra, margen de error y, donde el INE publica la misma variante (Montevideo),
	// su cifra como referencia. La etiqueta y el enlace al método van una vez, al pie (R7).
	import { hrefMetodo } from '#lib/datos.ts';
	import { numero, publicado } from '#lib/formato.ts';
	import { etiquetaPeriodo, textoMargen } from '#lib/mapa/estado.ts';
	import type { IngresoCalculado } from './logica.ts';

	let { valores, territorio }: { valores: IngresoCalculado[]; territorio: string } = $props();

	let primero = $derived(valores[0]);
	let periodo = $derived(valores.map((v) => v.observacion.periodo).sort().at(-1) ?? '');
	const mayuscula = (t: string) => t.charAt(0).toUpperCase() + t.slice(1);
	let metodo = $derived(hrefMetodo(primero?.indicador));
</script>

{#if primero}
	<div class="calculados">
		<!-- el año, del más reciente; si una medida tiene otro (p. ej. su CV pasó de 15 % ese año), va en su tarjeta -->
		<h3>Ingreso medio de {territorio}, calculado · {etiquetaPeriodo(periodo)}</h3>
		<div class="tarjetas">
			{#each valores as v (v.observacion.indicador)}
				<div class="tarjeta-cifra">
					<p class="medida">
						{v.medida}{#if v.observacion.periodo !== periodo}{' '}· {etiquetaPeriodo(v.observacion.periodo)}{/if}
					</p>
					<!-- con un margen de miles de pesos, los decimales del cálculo no dicen nada: en enteros -->
					<p class="cifra">{numero(v.observacion.valor)}</p>
					<p class="unidad">{v.indicador.unidad}</p>
					{#if textoMargen(v.observacion.margen_error_95)}
						<p class="margen">{textoMargen(v.observacion.margen_error_95)} de margen de error (95 %)</p>
					{/if}
					{#if v.referencia}
						<p class="suave referencia">
							Referencia: el INE publica {publicado(v.referencia.valor)} para {territorio} en {etiquetaPeriodo(v.referencia.periodo)}.
						</p>
					{/if}
				</div>
			{/each}
		</div>
		<p class="suave pie">
			{#if primero.indicador.etiqueta_calculo}{mayuscula(primero.indicador.etiqueta_calculo)}.{' '}{/if}Sin aguinaldo ni valor locativo.{#if metodo}{' '}<a href={metodo}
					>Cómo se calcula</a
				>{/if}
		</p>
	</div>
{/if}

<style>
	.calculados {
		display: grid;
		gap: var(--espacio-2);
		margin-bottom: var(--espacio-4);
	}

	h3 {
		font-size: var(--texto-m);
		margin: 0;
	}

	.tarjetas {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(min(100%, 220px), 1fr));
		gap: var(--espacio-2);
	}

	.tarjeta-cifra {
		display: flex;
		flex-direction: column;
		gap: var(--espacio-1);
		padding: var(--espacio-3);
		border: 1px solid var(--borde);
		border-radius: var(--radio-m, 12px);
		background: var(--tarjeta);
	}

	.tarjeta-cifra p {
		margin: 0;
	}

	.medida {
		font-weight: 600;
	}

	.cifra {
		font-family: var(--fuente-titulos);
		font-size: 2rem; /* ≥ 28 px, estilo KPI (como las tarjetas de educación) */
		font-weight: 600;
		line-height: 1.1;
		font-variant-numeric: tabular-nums;
	}

	.unidad,
	.referencia,
	.pie {
		font-size: var(--texto-s);
	}

	.margen {
		font-size: var(--texto-s);
		font-variant-numeric: tabular-nums;
	}

	.unidad {
		color: var(--texto-suave);
	}

	.pie {
		margin: 0;
	}
</style>
