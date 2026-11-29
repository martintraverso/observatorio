<script lang="ts">
	// F4.7b1 (#210, AC-E27, AC-E29): la educación de la ficha, una fila por cuadro del anuario del MEC con el valor
	// que lo resume en su último año. M12.4a (#278, AC-V49/AC-V50): sin gráfico chico; «Evolución y detalle», plegado,
	// con el gráfico con ejes, las aperturas en tabla (los dos últimos años) y las notas del cuadro.
	import { publicado } from '../formato.ts';
	import TablaDesplazable from '../TablaDesplazable.svelte';
	import GraficoCuadro from './GraficoCuadro.svelte';
	import { cambioCuadro, type cuadrosEducacion } from './logica.ts';

	let { niveles }: { niveles: ReturnType<typeof cuadrosEducacion> } = $props();
	let abiertos = $state<Record<string, boolean>>({});
	// AC-V51: los años de los anuarios y los cuadros de la sección, para la fuente al pie
	let pie = $derived.by(() => {
		const cs = niveles.flatMap((n) => n.grupos.flatMap((g) => g.cuadros));
		if (!cs.length) return null;
		const anios = [...new Set(cs.map((c) => /(\d{4}), cuadro/.exec(c.fuente)?.[1]).filter(Boolean))].sort();
		const rango = anios.length > 1 ? `${anios[0]}–${anios.at(-1)}` : (anios[0] ?? '');
		return { anios: rango, cuadros: cs.length > 1 ? `${cs[0].cuadro} a ${cs.at(-1)!.cuadro}` : cs[0].cuadro };
	});
</script>

{#each niveles as n (n.nivel)}
	<div class="nivel-educativo">
		<h3>{n.nivel}</h3>
		{#each n.grupos as g (g.grupo)}
			<h4>{g.grupo}</h4>
			<ul class="cuadros">
				{#each g.cuadros as c (c.cuadro)}
					<li class="cuadro tarjeta" data-cuadro={c.cuadro} class:abierta={!!abiertos[c.cuadro]}>
						<p class="titulo" title={c.titulo}>{c.tituloCorto}</p>
						{#if c.principal}
							{@const cambio = cambioCuadro(c.principal.observacion.valor, c.anterior, c.principal.unidad)}
							<p class="valor">
								<span class="cifra">{publicado(c.principal.observacion.valor)}</span>
								<span class="unidad">{c.principal.unidad} · {c.anio}</span>
							</p>
							<p class="cambio">{#if cambio.flecha}<span class="flecha" aria-hidden="true">{cambio.flecha}</span>{/if}{cambio.texto}</p>
							{#if c.pais !== null}<p class="pais suave">País: {publicado(c.pais)} {c.principal.unidad}</p>{/if}
							{#if c.principal.calculado}<p class="calculado">calculado</p>{/if}
						{:else}
							<p class="valor suave">Ver el detalle ({c.anio}).</p>
						{/if}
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
									<p class="titulo-mec suave">{c.titulo} (cuadro {c.cuadro})</p>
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
								{/if}
							</div>
						{/if}
					</li>
				{/each}
			</ul>
		{/each}
	</div>
{/each}

{#if pie}
	<!-- AC-V51 (#279): la fuente, una vez por sección; cada detalle conserva el código de su cuadro -->
	<div class="pie-educacion">
		<p class="suave">
			Fuente de esta sección: MEC, Anuario Estadístico de Educación {pie.anios} (cuadros {pie.cuadros}).
			«Calculado»: lo calcula el observatorio a partir de los valores que publica el MEC (una tasa o un porcentaje).
		</p>
	</div>
{/if}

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

	/* AC-V48: tarjetas en grilla, 3 columnas desde 1024, 2 desde 768, 1 en celular; la abierta ocupa la fila */
	.cuadros {
		display: grid;
		grid-template-columns: minmax(0, 1fr);
		gap: var(--espacio-3);
	}

	@media (min-width: 768px) {
		.cuadros {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}
	}

	@media (min-width: 1024px) {
		.cuadros {
			grid-template-columns: repeat(3, minmax(0, 1fr));
		}
	}

	.tarjeta {
		display: flex;
		flex-direction: column;
		gap: var(--espacio-1);
		padding: var(--espacio-3);
		border: 1px solid var(--borde);
		border-radius: var(--radio-m, 12px);
		background: var(--tarjeta);
		min-width: 0;
	}

	.tarjeta.abierta {
		grid-column: 1 / -1;
	}

	.cifra {
		font-family: var(--fuente-titulos);
		font-size: 2rem; /* ≥ 28 px, estilo KPI */
		font-weight: 600;
		line-height: 1.1;
	}

	.cambio,
	.pais {
		font-size: var(--texto-s);
	}

	.flecha {
		margin-right: 0.35em;
	}

	.titulo-mec {
		font-size: var(--texto-s);
	}

	.pie-educacion {
		margin-top: var(--espacio-4);
		font-size: var(--texto-s);
	}

	.cuadro p {
		margin: 0 0 var(--espacio-1);
	}

	.titulo {
		font-weight: 600;
		/* ≤ 2 líneas: el título corto entra (≤ 48 caracteres); el del MEC va en el detalle */
		overflow-wrap: anywhere;
	}

	.calculado {
		margin-left: var(--espacio-2);
		font-size: var(--texto-s);
		font-style: italic;
	}

	.ver-detalle {
		margin-top: auto;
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
	}

	.num {
		text-align: right;
	}

	.nota {
		font-size: var(--texto-s);
		margin-top: var(--espacio-2);
	}
</style>
