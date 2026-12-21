<script lang="ts">
	// F5.10b (#415, AC-C25): la sección Seguridad: un delito a la vez (cifra, cambio en palabras, país y gráfico desde
	// 2013, como en Educación) y la tabla de los seis delitos del último año. Las notas y la fuente, una vez (AC-C26).
	import { resolve } from '$app/paths';
	import type { Ficha } from '../datos.ts';
	import VerPor from '../VerPor.svelte';
	import GraficoCuadro from './GraficoCuadro.svelte';
	import { cambioDelito, delitosDeFicha, hastaElAnio, homicidiosEnCarceles, notasDeSeguridad, textoDelito, UNIDAD_TASA, type Medida, type PuntoDelito } from './seguridad.ts';

	let { ficha, pais = null }: { ficha: Ficha; pais?: Ficha | null } = $props();

	let delitos = $derived(delitosDeFicha(ficha));
	let codigo = $state('');
	let pedida = $state<Medida>('tasa');
	let ancho = $state(0);

	let d = $derived(delitos.find((x) => x.codigo === codigo) ?? delitos[0]);
	// un territorio de menos de 1.000 habitantes no tiene tasa: muestra la cantidad
	let medida = $derived<Medida>(d?.tasa.length ? pedida : 'cantidad');
	let puntos = $derived(d?.[medida] ?? []);
	let ultimo = $derived(puntos.at(-1));
	let unidad = $derived(medida === 'tasa' ? UNIDAD_TASA : (d?.unidad ?? ''));
	let cambio = $derived(cambioDelito(puntos, medida));
	// el total del país solo se compara en tasas: la cantidad del país no dice nada de un departamento
	let delPais = $derived(medida === 'tasa' && pais ? (delitosDeFicha(pais).find((x) => x.codigo === d?.codigo)?.tasa ?? []) : []);
	let valorPais = $derived(delPais.find((p) => p.anio === ultimo?.anio)?.valor);
	let filtros = $derived(
		d?.tasa.length
			? [
					{
						dimension: 'Medida',
						opciones: (['tasa', 'cantidad'] as const).map((m) => ({ valor: m, etiqueta: m === 'tasa' ? 'Tasa' : 'Cantidad', codigo: m, activo: m === medida, reinicia: [] }))
					}
				]
			: []
	);
	// los puntos del gráfico con los decimales que se leen
	const tramo = (ps: PuntoDelito[]) => ps.map((p) => ({ anio: p.anio, valor: medida === 'tasa' ? Math.round(p.valor * 10) / 10 : p.valor }));
	let anio = $derived(delitos.map((x) => x.cantidad.at(-1)!.anio).sort().at(-1) ?? '');
	let conTasas = $derived(delitos.some((x) => x.tasa.length));
	let departamento = $derived(ficha.nivel === 'seccional_policial' ? ficha.padres.find((p) => p.nivel === 'departamento') : undefined);
	let carceles = $derived(homicidiosEnCarceles(ficha));
	let cambioCarceles = $derived(cambioDelito(carceles, 'cantidad'));
	let notas = $derived(notasDeSeguridad(ficha.nivel, delitos));
	const rotulo = (nombre: string, unidad: string) => (unidad === 'víctimas' ? `${nombre} (víctimas)` : nombre);
</script>

{#if d && ultimo}
	<div class="seguridad" bind:clientWidth={ancho}>
		{#if departamento}
			<p class="suave">Seccional policial de <a href="{resolve('/territorio/[nivel]/[codigo]', { nivel: 'departamento', codigo: departamento.codigo })}#seguridad">{departamento.nombre}</a>.</p>
		{/if}
		<div class="control">
			<label for="seguridad-delito">Delito</label>
			<select id="seguridad-delito" value={d.codigo} onchange={(e) => (codigo = e.currentTarget.value)}>
				{#each delitos as x (x.codigo)}<option value={x.codigo}>{x.nombre}</option>{/each}
			</select>
		</div>
		<VerPor {filtros} elegir={(o) => (pedida = o.codigo as Medida)} />

		<div class="resumen" data-delito={d.codigo}>
			<p class="titulo">{rotulo(d.nombre, d.unidad)} · {ultimo.anio}</p>
			<p class="valor">
				<span class="cifra">{textoDelito(ultimo.valor, medida)}</span>
				<span class="unidad">{unidad}</span>
				<span class="cambio">{#if cambio.flecha}<span class="flecha" aria-hidden="true">{cambio.flecha}</span>{/if}{cambio.texto}</span>
				{#if valorPais !== undefined}<span class="chico suave">País: {textoDelito(valorPais, 'tasa')}</span>{/if}
				{#if medida === 'tasa'}<span class="chico marca">calculado{ultimo.estimado ? ' · estimado' : ''}</span>{/if}
			</p>
		</div>
		{#if puntos.length > 1 && puntos.every((p) => p.valor === 0)}
			<p class="info">Ningún caso registrado desde {puntos[0].anio}.</p>
		{:else if puntos.length > 1}
			<GraficoCuadro tramos={[tramo(puntos)]} {unidad} maximo={4000} alto={ancho >= 600 ? 320 : 220} pais={delPais.length ? [tramo(delPais)] : []} nombre={ficha.nombre} />
		{/if}

		{#if carceles.length}
			<p class="carceles">
				<strong>Homicidios en cárceles, {carceles.at(-1)?.anio}:</strong>
				{textoDelito(carceles.at(-1)?.valor, 'cantidad')} {carceles.at(-1)?.valor === 1 ? 'víctima' : 'víctimas'}
				({cambioCarceles.texto}). Están en el total del país y en el de ningún departamento.
			</p>
		{/if}

		<!-- #441 (AC-V18): la tabla del último año y las notas, plegadas -->
		<details class="todos">
		<summary>Ver todos los delitos de {anio} y las notas</summary>
		<!-- tres columnas que entran a 390 px sin apilar: el cambio va debajo de cada nombre -->
		<table>
			<caption>Todos los delitos, {anio}</caption>
			<thead>
				<tr>
					<th scope="col">Delito</th>
					<th scope="col" class="num">Cantidad</th>
					{#if conTasas}<th scope="col" class="num">Tasa {UNIDAD_TASA}</th>{/if}
				</tr>
			</thead>
			<tbody>
				{#each delitos as x (x.codigo)}
					{@const cantidad = hastaElAnio(x.cantidad, anio)}
					{@const c = cantidad.length ? cambioDelito(cantidad, 'cantidad') : { flecha: '', texto: `sin dato de ${anio}` }}
					<tr>
						<th scope="row">
							{rotulo(x.nombre, x.unidad)}
							<span class="chico suave cambio-fila">{#if c.flecha}<span class="flecha" aria-hidden="true">{c.flecha}</span>{/if}{c.texto}</span>
						</th>
						<td class="num">{textoDelito(cantidad.at(-1)?.valor, 'cantidad')}</td>
						{#if conTasas}<td class="num">{textoDelito(hastaElAnio(x.tasa, anio).at(-1)?.valor, 'tasa')}</td>{/if}
					</tr>
				{/each}
			</tbody>
		</table>

		<ul class="notas suave">
			{#each notas as n (n)}<li>{n}</li>{/each}
		</ul>
		</details>
		<p class="suave fuente">Fuente: Ministerio del Interior (AECA), datos abiertos · agregado por el observatorio.</p>
	</div>
{/if}

<style>
	.todos summary {
		cursor: pointer;
		min-height: var(--toque-min);
		display: flex;
		align-items: center;
		color: var(--primario);
	}

	.control {
		display: flex;
		flex-direction: column;
		gap: var(--espacio-1);
		margin: var(--espacio-3) 0 0;
		max-width: 32rem;
	}

	label {
		font-weight: 600;
		font-size: var(--texto-s);
	}

	select {
		min-height: var(--toque-min);
		width: 100%;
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
		font-size: 2rem;
		font-weight: 600;
		line-height: 1.1;
	}

	.unidad {
		color: var(--texto-suave);
	}

	.cambio,
	.chico {
		font-size: var(--texto-s);
	}

	.marca {
		font-style: italic;
	}

	.flecha {
		margin-right: 0.35em;
	}

	table {
		width: 100%;
		border-collapse: collapse;
		font-size: var(--texto-s);
	}

	th,
	td {
		padding: var(--espacio-2);
		border-bottom: 1px solid var(--borde);
		text-align: left;
		vertical-align: top;
	}

	tbody th {
		font-weight: 400;
	}

	thead .num {
		max-width: 8rem;
		white-space: normal; /* «Tasa por 100.000 habitantes» en varias líneas: la tabla entra a 390 px */
	}

	.num {
		text-align: right;
		font-variant-numeric: tabular-nums;
	}

	.cambio-fila {
		display: block;
	}

	caption {
		text-align: left;
		font-weight: 600;
		padding-bottom: var(--espacio-1);
	}

	.carceles {
		margin: var(--espacio-3) 0 0;
		font-size: var(--texto-s);
	}

	.notas {
		margin: var(--espacio-3) 0 var(--espacio-2);
		padding-left: 1.1rem;
		font-size: var(--texto-s);
	}
</style>
