<script lang="ts">
	// F4.7b1 (#210, AC-E27, AC-E29): la educación de la ficha, una fila por cuadro del anuario del MEC con el valor
	// que lo resume en su último año. M12.4a (#278, AC-V49/AC-V50): sin gráfico chico; «Evolución y detalle», plegado,
	// con el gráfico con ejes, las aperturas en tabla (los dos últimos años) y las notas del cuadro.
	import { publicado } from '../formato.ts';
	import TablaDesplazable from '../TablaDesplazable.svelte';
	import GraficoCuadro from './GraficoCuadro.svelte';
	import type { cuadrosEducacion } from './logica.ts';

	let { niveles }: { niveles: ReturnType<typeof cuadrosEducacion> } = $props();
	let abiertos = $state<Record<string, boolean>>({});
</script>

{#each niveles as n (n.nivel)}
	<div class="nivel-educativo">
		<h3>{n.nivel}</h3>
		{#each n.grupos as g (g.grupo)}
			<h4>{g.grupo}</h4>
			<ul class="cuadros">
				{#each g.cuadros as c (c.cuadro)}
					<li class="cuadro">
						<p class="titulo">{c.titulo}</p>
						{#if c.principal}
							<p class="valor">
								{#if !/(^|· )Total$/.test(c.principal.etiqueta) && c.principal.etiqueta !== 'Tasa de promoción (total)'}
									<span class="suave">{c.principal.etiqueta}:</span>
								{/if}
								<strong>{publicado(c.principal.observacion.valor)} {c.principal.unidad}</strong>
								<span class="suave">· {c.anio}</span>
								{#if c.principal.calculado}<span class="calculado">calculado por el observatorio</span>{/if}
							</p>
						{:else}
							<p class="valor suave">Ver el detalle ({c.anio}).</p>
						{/if}
						<p class="fuente suave">{c.fuente}</p>
						{#if c.tramos.flat().length > 1 || c.tabla.length || c.nota}
							<button
								type="button"
								class="ver-detalle"
								aria-expanded={!!abiertos[c.cuadro]}
								aria-controls="detalle-{c.cuadro}"
								onclick={() => (abiertos[c.cuadro] = !abiertos[c.cuadro])}
							>
								Evolución y detalle del cuadro {c.cuadro}
							</button>
							<div class="detalle" id="detalle-{c.cuadro}" hidden={!abiertos[c.cuadro]}>
								{#if abiertos[c.cuadro]}
									{#if c.tramos.flat().length > 1}
										<GraficoCuadro tramos={c.tramos} unidad={c.principal?.unidad ?? ''} cortes={c.cortes} />
									{/if}
									{#if c.tabla.length}
										<TablaDesplazable etiqueta="Aperturas del cuadro {c.cuadro}" clase="tabla-apilada">
											<table>
												<caption class="visualmente-oculto">Aperturas del cuadro {c.cuadro}</caption>
												<thead>
													<tr>
														<th scope="col">Apertura</th>
														{#each c.anios as a (a)}<th scope="col" class="num">{a}</th>{/each}
													</tr>
												</thead>
												<tbody>
													{#each c.tabla as f (f.etiqueta + f.unidad)}
														<tr>
															<th scope="row">
																{f.etiqueta}
																{#if f.calculado}<span class="calculado">calculado</span>{/if}
															</th>
															{#if c.anios.length > 1}<td class="num" data-etiqueta={c.anios[0]}>{publicado(f.anterior)}</td>{/if}
															<td class="num" data-etiqueta={c.anios.at(-1)}>{publicado(f.ultimo)} <span class="unidad">{f.unidad}</span></td>
														</tr>
													{/each}
												</tbody>
											</table>
										</TablaDesplazable>
									{/if}
									{#if c.nota}<p class="nota">{c.nota}</p>{/if}
								{/if}
							</div>
						{/if}
					</li>
				{/each}
			</ul>
		{/each}
	</div>
{/each}

<style>
	h3 {
		font-size: var(--texto-m);
		margin: var(--espacio-4) 0 var(--espacio-2);
	}

	h4 {
		font-size: var(--texto-s);
		margin: var(--espacio-3) 0 var(--espacio-2);
	}

	.cuadros {
		list-style: none;
		margin: 0;
		padding: 0;
	}

	.cuadro {
		border-top: 1px solid var(--borde);
		padding: var(--espacio-2) 0;
	}

	.cuadro p {
		margin: 0 0 var(--espacio-1);
	}

	.titulo {
		font-weight: 600;
	}

	.fuente {
		font-size: var(--texto-s);
	}

	.calculado {
		margin-left: var(--espacio-2);
		font-size: var(--texto-s);
		font-style: italic;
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

	table {
		border-collapse: collapse;
		width: 100%;
		font-size: var(--texto-s);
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

	tbody th {
		font-weight: 400;
		overflow-wrap: anywhere;
	}

	td.num,
	th.num {
		white-space: nowrap;
	}

	.unidad {
		color: var(--texto-suave);
		grid-column: 2; /* en celular (tabla apilada), junto al valor */
	}

	.num {
		text-align: right;
	}

	.nota {
		font-size: var(--texto-s);
		margin-top: var(--espacio-2);
	}
</style>
