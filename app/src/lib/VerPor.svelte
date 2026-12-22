<script lang="ts">
	// «Ver por» (M12.2b, #250; M14.5, #361): las aperturas de lo elegido, una fila de opciones por dimensión. Lo usan el
	// mapa y el gráfico de educación de la ficha. Con más opciones de las que se leen de un vistazo (28 edades, R10) o
	// con nombres largos, la dimensión es un desplegable.
	import type { FiltroVerPor, OpcionVerPor } from './mapa/estado.ts';

	let { filtros, elegir }: { filtros: FiltroVerPor[]; elegir: (o: OpcionVerPor) => void } = $props();

	const MAX_BOTONES = 8;
	const MAX_LARGO = 32;
	const enLista = (f: FiltroVerPor) =>
		f.opciones.filter((o) => o.valor !== null).length > MAX_BOTONES || f.opciones.some((o) => o.etiqueta.length > MAX_LARGO);
	const id = $props.id();
</script>

{#if filtros.length}
	<!-- el nombre va en aria-label y no en aria-labelledby: con este último, Firefox se cerraba en los e2e al buscar por etiqueta (#406) -->
	<div class="ver-por" role="group" aria-label="Ver por">
		<p class="titulo-ver-por">Ver por</p>
		<div class="filtros">
		{#each filtros as f, i (f.dimension)}
			{#if enLista(f)}
				<div class="segmentado lista">
					<label class="dimension" for="{id}-{i}">{f.dimension}</label>
					<select
						id="{id}-{i}"
						value={f.opciones.find((o) => o.activo)?.codigo}
						onchange={(e) => {
							const o = f.opciones.find((x) => x.codigo === e.currentTarget.value);
							if (o) elegir(o);
						}}
					>
						{#each f.opciones as o (o.etiqueta)}<option value={o.codigo}>{o.etiqueta}</option>{/each}
					</select>
				</div>
			{:else}
				<fieldset class="segmentado">
					<legend class="dimension">{f.dimension}</legend>
					<div class="segmentos">
						{#each f.opciones as o (o.etiqueta)}
							<label class="segmento" class:activo={o.activo}>
								<!-- autocomplete="off": #429 lo lee antes de responder (anticipado.ts) -->
								<input type="radio" name="ver-por-{f.dimension}" value={o.codigo} checked={o.activo} autocomplete="off" onchange={() => elegir(o)} />
								{o.etiqueta}
							</label>
						{/each}
					</div>
				</fieldset>
			{/if}
		{/each}
		</div>
	</div>
{/if}

<style>
	/* AC-V40 (#250): con los tokens del sistema. 44 px también en escritorio (AC-V40 permite 40, AC-G5 pide 44) */
	.ver-por {
		display: grid;
		gap: var(--espacio-2);
		margin-top: var(--espacio-3);
	}

	.titulo-ver-por {
		margin: 0;
		font-weight: 600;
	}

	/* lado a lado si entran (la ficha, AC-V64); en el panel del mapa, uno debajo del otro */
	.filtros {
		display: flex;
		flex-wrap: wrap;
		gap: var(--espacio-2) var(--espacio-5);
	}

	.lista {
		flex: 1 1 16rem;
		max-width: 24rem;
	}

	.segmentado {
		margin: 0;
		padding: 0;
		border: 0;
		min-width: 0;
	}

	.dimension {
		font-size: var(--texto-s);
		color: var(--texto-suave);
		padding: 0;
		margin-bottom: var(--espacio-1);
	}

	.segmentos {
		display: flex;
		flex-wrap: wrap;
		gap: var(--espacio-1);
	}

	.segmento {
		position: relative;
		display: inline-flex;
		align-items: center;
		min-height: var(--toque-min);
		padding: 0 var(--espacio-3);
		border: 1px solid var(--borde);
		border-radius: var(--radio-s);
		background: var(--tarjeta);
		cursor: pointer;
		white-space: nowrap;
		font-size: var(--texto-s);
	}

	/* oculto dentro de su etiqueta, que es la que se ve (y la que muestra el foco) */
	.segmento input {
		position: absolute;
		inset: 0;
		opacity: 0;
		width: 1px;
		height: 1px;
		margin: 0;
	}

	.segmento.activo {
		background: var(--primario);
		border-color: var(--primario);
		color: var(--sobre-primario);
	}

	.segmento:has(input:focus-visible) {
		outline: 3px solid var(--foco);
		outline-offset: 2px;
	}

	select {
		min-height: var(--toque-min);
		width: 100%;
		min-width: 0;
		padding: 0 var(--espacio-2);
		border: 1px solid var(--borde);
		border-radius: var(--radio-s);
		background: var(--tarjeta);
		color: var(--texto);
		font: inherit;
	}
</style>
