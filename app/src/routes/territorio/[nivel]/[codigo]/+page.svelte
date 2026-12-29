<script lang="ts">
	// Ficha de un territorio (M7, AC-F1…F7).
	import { onMount } from 'svelte';
	import { afterNavigate } from '$app/navigation';
	import { resolve } from '$app/paths';
	import TablaDesplazable from '#lib/TablaDesplazable.svelte';
	import MiniMapa from '#lib/mapa/MiniMapa.svelte';
	import LocalizadorCerca from '#lib/mapa/LocalizadorCerca.svelte';
	import SerieIngresos from '#lib/ficha/SerieIngresos.svelte';
	import IngresosCalculados from '#lib/ficha/IngresosCalculados.svelte';
	import EducacionGrafico from '#lib/ficha/EducacionGrafico.svelte';
	import { descargarCsv } from '#lib/csv.ts';
	import {
		cargarCuadroEducacion,
		cargarEducacion,
		educacionCompleta,
		hrefFicha,
		NOMBRE_NIVEL,
		rotuloCodigo,
		NIVELES,
		partesId,
		unirEducacion,
		type Nivel,
		type Observacion,
		type ParteEducacion,
		type Relacion
	} from '#lib/datos.ts';
	import { fecha, numero, publicado } from '#lib/formato.ts';
	import { NOMBRE_SITIO } from '#lib/sitio.ts';
	import {
		cita,
		consultaMapa,
		datosEnPadre,
		datosEnRegion,
		DESCRIPCION_REGION,
		densidad,
		esCalculado,
		ingresosCalculados,
		fuentesDeFicha,
		notaNoAditiva,
		cuadrosEducacion,
		anuariosEducacion,
		cuadroDelFragmento,
		observacionesDeSeccion,
		partes,
		seccionesDeFicha,
		textoEnPadre,
		valoresDelCenso,
		SIN_FUENTES,
		valorDe,
		separarSeries
	} from '#lib/ficha/logica.ts';
	import PobrezaFicha from '#lib/ficha/PobrezaFicha.svelte';
	import { pobrezaDeFicha } from '#lib/ficha/pobreza.ts';
	import Victimizacion from '#lib/ficha/Victimizacion.svelte';
	import { victimizacionDeFicha } from '#lib/ficha/victimizacion.ts';
	import SeguridadFicha from '#lib/ficha/SeguridadFicha.svelte';
	import SerieFicha from '#lib/ficha/SerieFicha.svelte';

	let { data } = $props();

	// #227: la educación va en su propio archivo; se pide al ver la sección (o al bajar el CSV). Va con el id de la
	// ficha para que, al navegar a otra, no se mezcle la de la anterior.
	let parte = $state<{ id: string; datos: ParteEducacion } | null>(null);
	// el error, con el id de su ficha: al navegar a otra no queda pegado
	let falloEdu = $state<{ id: string; texto: string } | null>(null);
	let errorEdu = $derived(falloEdu?.id === data.ficha.id ? falloEdu.texto : '');
	let cargaEdu: { id: string; promesa: Promise<void> } | null = null;
	// #354: los cuadros de educación que ya llegaron (cada uno en su archivo), con el id de su ficha
	let cuadrosEdu = $state<{ id: string; datos: Record<string, ParteEducacion> }>({ id: '', datos: {} });
	let f = $derived(
		Object.values(cuadrosEdu.id === data.ficha.id ? cuadrosEdu.datos : {}).reduce(
			unirEducacion,
			unirEducacion(data.ficha, parte?.id === data.ficha.id ? parte.datos : null)
		)
	);
	let fuentes = $derived(fuentesDeFicha(f));
	// los niveles que contienen a la ficha y tienen valores del Censo, del más cercano al más grande
	let contienen = $derived(
		[...f.padres].reverse().map((padre) => ({ padre, valores: valoresDelCenso(padre, f.indicadores, PERIODO) })).filter((c) => c.valores.length > 0)
	);

	/** #354: pide los valores de un cuadro al abrirlo (una vez por ficha). */
	async function pedirCuadro(cuadro: string): Promise<void> {
		const ficha = data.ficha;
		const datos = await cargarCuadroEducacion(ficha.nivel, ficha.codigo, cuadro);
		if (data.ficha.id !== ficha.id) return;
		const previos = cuadrosEdu.id === ficha.id ? cuadrosEdu.datos : {};
		if (!previos[cuadro]) cuadrosEdu = { id: ficha.id, datos: { ...previos, [cuadro]: datos } };
	}
	// #361: la sección guarda desde el principio el alto del primer cuadro: si creciera al llegar los datos, correría lo de
	// abajo y un clic en curso se perdería (WebKit). Al elegir otra cosa en ella, toma el alto de lo que muestra
	let eduUsada = $state(false);
	let idFicha = $derived(data.ficha.id);
	$effect(() => {
		void idFicha; // otra ficha (o la misma, al volver) empieza de nuevo con la reserva
		eduUsada = false;
	});
	let pendienteEdu = $derived(!!data.ficha.educacion && parte?.id !== data.ficha.id);

	function cargarEdu(): Promise<void> {
		const ficha = data.ficha;
		if (!ficha.educacion || parte?.id === ficha.id) return Promise.resolve();
		if (cargaEdu?.id === ficha.id) return cargaEdu.promesa;
		falloEdu = null;
		const promesa = cargarEducacion(ficha.nivel, ficha.codigo)
			.then((datos) => {
				if (data.ficha.id === ficha.id) parte = { id: ficha.id, datos };
			})
			.catch((e) => {
				if (cargaEdu?.id === ficha.id) cargaEdu = null;
				falloEdu = { id: ficha.id, texto: 'No se pudo cargar la educación de esta ficha.' };
				throw e;
			});
		cargaEdu = { id: ficha.id, promesa };
		return promesa;
	}

	/** #227: pide la educación cuando la sección se acerca a la pantalla (y de nuevo al cambiar de ficha). */
	function alVer(nodo: HTMLElement, id: string) {
		let obs: IntersectionObserver | null = null;
		const observar = () => {
			obs?.disconnect();
			if (!id) return; // solo la sección «Educación»
			obs = new IntersectionObserver(
				(e) => {
					if (e.some((x) => x.isIntersecting)) {
						obs?.disconnect();
						cargarEdu().catch(() => {});
					}
				},
				{ rootMargin: '400px' }
			);
			obs.observe(nodo);
		};
		observar();
		return {
			update(nuevo: string) {
				if (nuevo !== id) {
					id = nuevo;
					observar();
				}
			},
			destroy: () => obs?.disconnect()
		};
	}

	/** El botón desaparece al reintentar: el foco va al título de la sección, que anuncia lo que sigue. */
	function reintentarEdu() {
		document.getElementById('titulo-educacion')?.focus();
		cargarEdu().catch(() => {});
	}

	async function bajarCsv() {
		try {
			await cargarEdu();
		} catch {
			mensaje = 'No se pudo cargar la educación: el CSV no se bajó. Probá de nuevo.';
			return;
		}
		try {
			descargarCsv(await educacionCompleta(data.ficha)); // #354: con todos los cuadros (AC-F5)
		} catch {
			mensaje = 'No se pudo cargar la educación: el CSV no se bajó. Probá de nuevo.';
		}
	}

	const secciones = $derived(seccionesDeFicha(f));
	const PERIODO = '2023';
	const PERTENECE: Partial<Record<string, string>> = {
		localidad: 'Pertenece a la localidad:',
		municipio_mvd: 'Pertenece al municipio:',
		pais: 'Pertenece al país:',
		region: 'Pertenece a la región:'
	};
	// #441: las seccionales del MI van después de las unidades del INE, y la ficha abre como antes (en Sección)
	const ORDEN_DENTRO = [...NIVELES.filter((n) => n !== 'seccional_policial'), 'seccional_policial' as Nivel];
	let contenidos = $derived(ORDEN_DENTRO.filter((n) => f.contenidos[n]?.length).map((n) => [n, f.contenidos[n]!] as const));
	let pestana = $state<Nivel | null>(null);
	let activa = $derived(pestana && f.contenidos[pestana]?.length ? pestana : (contenidos[0]?.[0] ?? null));
	let nota = $derived(notaNoAditiva(f));
	let url = $state('');
	let mensaje = $state('');
	// M14.4a (#371, AC-V55): lo que anuncia la sección Educación, en la misma región viva
	// Guarda de qué ficha es: al pasar a otra ficha no se relee el «Cuadro: …» de la anterior.
	let anuncioEdu = $state({ id: '', texto: '' });
	let textoCita = $derived(url ? cita(f, url, new Date()) : '');
	// #441 (AC-V18): «Cómo citar» va plegado; el botón de arriba lo abre
	let citaAbierta = $state(false);

	onMount(() => {
		url = location.href;
	});
	// con `#citar` en la URL (enlace compartido, recarga) la cita se abre; en otra ficha vuelve plegada
	// (un ancla a otra sección de la misma ficha no la cierra)
	afterNavigate(({ from, to }) => {
		if (location.hash === '#citar') citaAbierta = true;
		else if (from?.url.pathname !== to?.url.pathname) citaAbierta = false;
	});

	// AC-V65 (#373): `#educacion?cuadro=…` no es el id de un elemento, así que el navegador no baja solo: se baja a la
	// sección (eso además pide su educación, #227). Al volver atrás no: ahí manda el scroll que restaura el router.
	afterNavigate(({ type }) => {
		if (type !== 'popstate' && cuadroDelFragmento(location.hash)) document.getElementById('educacion')?.scrollIntoView();
	});

	const valor = (codigo: string) => f.observaciones.find((o) => o.indicador === codigo && o.periodo === PERIODO)?.valor ?? null;
	const ind = (o: Observacion) => f.indicadores[o.indicador];

	function fuenteDe(o: Observacion): string {
		const c = f.capturas[o.captura_id];
		const fu = c && f.fuentes[c.fuente_id];
		return fu ? `${fu.organismo.replace(/^.*\((\w+)\)$/, '$1')} · ${fu.nombre}` : o.captura_id;
	}

	// AC-V27: solo en las fichas de departamento; no es una observación (decisión del mantenedor, #111)
	let densidadDepto = $derived(f.nivel === 'departamento' ? densidad(valor('pob_total'), f.area_km2) : null);
	let fuenteKpi = $derived.by(() => {
		const o = f.observaciones.find((x) => x.indicador === 'pob_total' && x.periodo === PERIODO);
		return o ? fuenteDe(o) : '';
	});

	function textoRelacion(r: Relacion): string {
		if (r.existe) return r.nombre ?? r.codigo;
		if (r.codigo.endsWith('900')) return `Zona rural (código ${r.codigo}; el INE no publica un polígono de localidad)`;
		return `Código ${r.codigo} (el INE no publica un polígono de localidad)`;
	}

	async function copiar(texto: string, aviso: string) {
		try {
			await navigator.clipboard.writeText(texto);
			mensaje = aviso;
		} catch {
			mensaje = 'No se pudo copiar. Seleccioná el texto y copialo a mano.';
		}
	}

	const hrefMapa = (t: { nivel: string; codigo: string }) => `${resolve('/')}${consultaMapa(t)}`;
</script>

<svelte:head>
	<title>{f.nombre} · {NOMBRE_NIVEL[f.nivel]} · {NOMBRE_SITIO}</title>
	<meta name="description" content="Datos de {f.nombre} ({NOMBRE_NIVEL[f.nivel].toLowerCase()}, {rotuloCodigo(f.nivel).replace('Código', 'código')} {f.codigo}) con su fuente." />
</svelte:head>

<nav aria-label="Ubicación" class="migas">
	<ol>
		<li><a href={resolve('/fichas')}>Uruguay</a></li>
		<!-- el país ya es la raíz («Uruguay»): no se repite cuando es el padre (regiones, F3.2) -->
		{#each f.padres.filter((p) => p.nivel !== 'pais') as p (p.id)}
			<li><a href={hrefFicha(p)}>{p.nombre}</a></li>
		{/each}
		<li aria-current="page">{f.nombre}</li>
	</ol>
</nav>

<header class="cabecera">
	<div class="identidad">
		<h1>{f.nombre}</h1>
		<p class="chips">
			<span class="chip">{NOMBRE_NIVEL[f.nivel]}</span>
			<!-- el código de las regiones lo pone el observatorio: no es un código del INE -->
			{#if f.nivel !== 'region'}<span class="chip">{rotuloCodigo(f.nivel)} {f.codigo}</span>{/if}
			{#if f.codigo_iso}<span class="chip">ISO {f.codigo_iso}</span>{/if}
		</p>
		{#if f.nivel === 'region'}
			<!-- AC-I23: qué es la región y a dónde mirar el resto del país -->
			<p class="relacion descripcion-region">
				{DESCRIPCION_REGION[f.codigo] ?? ''} El INE publica para esta región las series de ingresos de la Encuesta Continua de Hogares.
				Ver también <a href={hrefFicha({ nivel: 'pais', codigo: 'UY' })}>Uruguay</a> y
				<a href={hrefFicha({ nivel: 'departamento', codigo: '01' })}>Montevideo</a>.
			</p>
		{/if}
		{#each f.relaciones as r (r.destino_id)}
			<p class="relacion">
				{PERTENECE[r.nivel] ?? 'Pertenece a:'}
				{#if r.existe}<a href={hrefFicha(partesId(r.destino_id))}>{textoRelacion(r)}</a>{:else}{textoRelacion(r)}{/if}
			</p>
		{/each}

		<dl class="kpis">
			{#if valor('pob_total') !== null}
				<div><dt>Personas ({PERIODO})</dt><dd>{numero(valor('pob_total'))}</dd></div>
			{/if}
			{#if valor('viviendas_total') !== null}
				<div><dt>Viviendas ({PERIODO})</dt><dd>{numero(valor('viviendas_total'))}</dd></div>
			{/if}
			{#if f.area_km2 !== null}
				<div><dt>Superficie</dt><dd>{numero(f.area_km2, f.area_km2 < 10 ? 2 : 0)} km²</dd></div>
			{/if}
			{#if f.contenidos.localidad?.length}
				<div><dt>Localidades</dt><dd>{numero(f.contenidos.localidad.length)}</dd></div>
			{/if}
			{#if densidadDepto !== null}
				<div>
					<dt>Densidad ({PERIODO}) <span class="calculada">calculada</span></dt>
					<dd>{numero(densidadDepto, 1)} <span class="unidad-kpi">pers./km²</span></dd>
				</div>
			{/if}
		</dl>
		<!-- AC-V27: de dónde sale cada cifra destacada -->
		<p class="suave notas-kpi">
			{#if fuenteKpi}Personas y viviendas: {fuenteKpi}.{/if}
			{#if f.area_km2 !== null}Superficie{f.contenidos.localidad?.length ? ' y localidades' : ''}: a partir de la geometría {f.nivel === 'seccional_policial' ? 'del Ministerio del Interior (seccionales policiales)' : 'del INE (Unidades geoestadísticas Censo 2023)'}.{/if}
			{#if densidadDepto !== null}Densidad: calculada por el observatorio, personas (Censo {PERIODO}) ÷ superficie (geometría del INE); no la publica el INE.{/if}
		</p>

		<div class="acciones">
			{#if f.bbox}<a class="boton primario" href={hrefMapa(f)}>Ver en el mapa</a>{/if}
			<button type="button" class="boton" onclick={bajarCsv}>Descargar CSV</button>
			<button type="button" class="boton" onclick={() => copiar(location.href, 'Enlace copiado.')}>Copiar enlace</button>
			<a class="boton" href="#citar" onclick={() => (citaAbierta = true)}>Cómo citar</a>
		</div>
		<!-- también lo que cambia solo en la sección Educación (AC-V55: «Cuadro: …» al cambiar de nivel) -->
		<p class="visualmente-oculto" role="status" aria-live="polite">{mensaje || (anuncioEdu.id === data.ficha.id ? anuncioEdu.texto : '')}</p>
		{#if mensaje}<p class="suave mensaje" aria-hidden="true">{mensaje}</p>{/if}
	</div>
	<!-- Las regiones (F3.2) no tienen geometría: sin mapa de ubicación (AC-I23 completa la ficha en F3.7) -->
	{#if f.bbox}
		<div class="ubicacion">
			<MiniMapa nombre={f.nombre} depto={f.depto} nivel={f.nivel} bbox={f.bbox} />
			<!-- AC-V26: las unidades chicas, además, de cerca entre sus vecinos -->
			{#if f.nivel === 'segmento' || f.nivel === 'seccion' || f.nivel === 'localidad'}
				{#key f.id}<LocalizadorCerca nombre={f.nombre} nivel={f.nivel} id={f.id} bbox={f.bbox} minzoom={data.minzoom} />{/key}
			{/if}
		</div>
	{/if}
</header>

<nav aria-label="Secciones de la ficha" class="indice">
	<ul>
		{#each secciones as s (s.id)}<li><a href="#{s.id}">{s.titulo}</a></li>{/each}
		{#if contenidos.length}<li><a href="#dentro">Dentro de {f.nombre}</a></li>{/if}
		{#if contienen.length}<li><a href="#contienen">Niveles que lo contienen</a></li>{/if}
		<li><a href="#fuentes">Fuentes</a></li>
	</ul>
</nav>

{#if f.nivel === 'area_especial'}
	<p class="info">
		Este polígono no tiene datos propios: el INE repite en él los conteos de Artigas, por eso no se guardan.
	</p>
{/if}

{#each secciones as s (s.id)}
	{@const lista = observacionesDeSeccion(f, s.temas)}
	{@const { puntuales, series: todas } = separarSeries(lista)}
	<!-- F3.7b: los ingresos tienen su propio selector (variante, base de precios, frecuencia) -->
	<!-- F3.9c2b (#344): los calculados por el observatorio van aparte, con su margen (no en el selector del INE) -->
	{@const ingresos = new Map([...todas].filter(([c]) => c.startsWith('ing_') && !esCalculado(f, c)))}
	{@const calculados = s.id === 'trabajo' ? ingresosCalculados(f) : []}
	<!-- F4.7b1 (#210): la educación va por cuadro del anuario, no como serie de un selector -->
	{@const educacion = s.id === 'educacion' ? cuadrosEducacion(f) : []}
	{@const series = new Map([...todas].filter(([c]) => !c.startsWith('ing_') && !esCalculado(f, c) && !(educacion.length && f.indicadores[c]?.cuadro) && f.indicadores[c]?.en_seccion !== false))}
	<!-- #441: la población anual del INE va plegada debajo del Censo, sin gráfico (el país no se compara con un depto.) -->
	{@const anual = s.id === 'poblacion' ? [...series.values()].flat().sort((a, b) => a.periodo_fin.localeCompare(b.periodo_fin) || a.indicador.localeCompare(b.indicador)) : []}
	{@const pobreza = s.id === 'pobreza' ? pobrezaDeFicha(f) : null}
	<!-- la sección Pobreza de un departamento ya trae la cifra del Interior, con su enlace -->
	{@const enRegion = pobreza ? null : datosEnRegion(f, s.temas)}
	<section
		id={s.id}
		class="tarjeta seccion"
		class:reserva={s.id === 'educacion' && !!data.ficha.educacion && !errorEdu && !eduUsada}
		aria-labelledby="titulo-{s.id}"
		use:alVer={s.id === 'educacion' ? data.ficha.id : ''}
		onchange={() => s.id === 'educacion' && (eduUsada = true)}
	>
		<h2 id="titulo-{s.id}" tabindex="-1">{s.titulo}</h2>
		{#if s.id === 'educacion' && pendienteEdu}
			<!-- #227: la educación llega aparte -->
			{#if errorEdu}
				<div class="error" role="alert">
					<p>{errorEdu}</p>
					<button type="button" class="boton" onclick={reintentarEdu}>Reintentar</button>
				</div>
			{:else}
				<p class="info vacio" role="status">Cargando…</p>
			{/if}
		{:else if lista.length === 0 && !educacion.length && !pobreza}
			{@const arriba = datosEnPadre(f, s.temas)}
			{#if arriba}
				<!-- AC-V24: el tema no se publica a este nivel, pero sí en uno que lo contiene -->
				<p class="info vacio en-padre">
					{textoEnPadre(arriba.temas, arriba.padre.nivel)} →
					<a href="{hrefFicha(arriba.padre)}#{s.id}">ver {arriba.padre.nombre}</a>
				</p>
			{:else if !enRegion}
				<p class="info vacio">{SIN_FUENTES}</p>
			{/if}
		{/if}
		{#if enRegion}
			<!-- AC-I22: el tema se publica para la región del Interior, que no contiene a la ficha por geometría -->
			<p class="info vacio en-region">
				{enRegion.temas.join(' e ')}: {enRegion.temas.join() === 'Pobreza' ? 'se publica' : 'se publican'} para el {enRegion.region.nombre} →
				<a href="{hrefFicha(enRegion.region)}#{s.id}">ver {enRegion.region.nombre}</a>
			</p>
		{/if}
		<!-- M14.4d (#374, AC-V66): la serie nacional de matrícula va en el gráfico de educación, no en un gráfico aparte -->
		{#if s.id === 'seguridad'}
			<!-- F5.10b (#415): con sus cantidades y tasas, no como una serie de un selector; otra ficha, otro delito elegido -->
			{#key data.ficha.id}<SeguridadFicha ficha={f} pais={data.pais} />{/key}
			<!-- F5.y6 (#476): lo que declaran los encuestados, aparte de lo denunciado: no se comparan directo -->
			{@const victimizacion = victimizacionDeFicha(f)}
			{#if victimizacion}<Victimizacion ficha={f} {victimizacion} {fuenteDe} />{/if}
		{:else if s.id === 'pobreza'}
			{#if pobreza}{#key data.ficha.id}<PobrezaFicha ficha={f} {pobreza} pais={data.pais} {fuenteDe} />{/key}{/if}
		{:else if series.size && s.id !== 'educacion' && s.id !== 'poblacion'}
			<SerieFicha ficha={f} {series} pais={data.pais} fuenteDe={fuenteDe} titulo={s.titulo} seccion={s.id} />
		{/if}
		{#if educacion.length}
			<!-- otra ficha, otra sección: el nivel, el cuadro y el detalle abierto no pasan de una ficha a otra -->
			{#key data.ficha.id}
				<EducacionGrafico
					niveles={educacion}
					territorio={f.nombre}
					esPais={f.nivel === 'pais'}
					pedir={pedirCuadro}
					anuarios={anuariosEducacion(f.capturas)}
					anunciar={(t) => {
						mensaje = ''; // el último aviso es el que se lee (AC-V55): «Enlace copiado.» no lo tapa
						anuncioEdu = { id: data.ficha.id, texto: t };
					}}
				/>
			{/key}
			<!-- AC-E32: el catálogo de los cuadros del anuario -->
			<p class="suave"><a href={resolve('/educacion')}>Catálogo de educación: todos los cuadros del anuario</a></p>
		{/if}
		{#if calculados.length}
			<IngresosCalculados valores={calculados} territorio={f.nombre} />
		{/if}
		{#if ingresos.size}
			<SerieIngresos ficha={f} series={ingresos} pais={data.pais} fuenteDe={fuenteDe} titulo="Ingresos" />
		{/if}
		{#if puntuales.length && s.id !== 'seguridad'}
			<TablaDesplazable etiqueta="{s.titulo} en {f.nombre}" clase="tabla-apilada">
				<!-- roles explícitos: con las filas apiladas (CSS) la tabla conserva su semántica -->
				<!-- svelte-ignore a11y_no_redundant_roles (las filas apiladas por CSS pierden la semántica de tabla) -->
				<table role="table">
					<caption class="visualmente-oculto">{s.titulo} en {f.nombre}</caption>
					<!-- svelte-ignore a11y_no_redundant_roles (las filas apiladas por CSS pierden la semántica de tabla) -->
					<thead role="rowgroup">
						<!-- svelte-ignore a11y_no_redundant_roles (las filas apiladas por CSS pierden la semántica de tabla) -->
						<tr role="row">
							<th role="columnheader" scope="col">Indicador</th>
							<th role="columnheader" scope="col" class="num">Valor</th>
							<th role="columnheader" scope="col">Período</th>
							<th role="columnheader" scope="col">Fuente</th>
							{#if f.padres.length}<th role="columnheader" scope="col">En relación con</th>{/if}
						</tr>
					</thead>
					<!-- svelte-ignore a11y_no_redundant_roles (las filas apiladas por CSS pierden la semántica de tabla) -->
					<tbody role="rowgroup">
						{#each puntuales as o (o.indicador + o.periodo)}
							<!-- svelte-ignore a11y_no_redundant_roles (las filas apiladas por CSS pierden la semántica de tabla) -->
							<tr role="row">
								<td role="cell" data-etiqueta="Indicador">{ind(o)?.nombre ?? o.indicador}</td>
								<td role="cell" class="num" data-etiqueta="Valor">
									{publicado(o.valor)}
									{ind(o)?.unidad}
									{#if o.es_estimado}<span class="estimado">estimado</span>{/if}
								</td>
								<td role="cell" data-etiqueta="Período">{o.periodo}</td>
								<td role="cell" data-etiqueta="Fuente">{fuenteDe(o)}</td>
								{#if f.padres.length}
									<td role="cell" data-etiqueta="En relación con">{partes(o, f).map((p) => p.texto).join(' · ')}</td>
								{/if}
							</tr>
						{/each}
					</tbody>
				</table>
			</TablaDesplazable>
		{/if}
		{#if s.id === 'poblacion'}
			{#if nota}<p class="info nota">{nota}</p>{/if}
			{#if anual.length}
				<details class="anual">
					<summary>Población anual al 30 de junio, {anual[0].periodo}–{anual.at(-1)?.periodo} (INE, {anual.length} valores)</summary>
					<TablaDesplazable etiqueta="Población anual en {f.nombre}" clase="tabla-apilada">
						<!-- svelte-ignore a11y_no_redundant_roles (las filas apiladas por CSS pierden la semántica de tabla) -->
						<table role="table">
							<caption class="visualmente-oculto">Población anual en {f.nombre}</caption>
							<!-- svelte-ignore a11y_no_redundant_roles (las filas apiladas por CSS pierden la semántica de tabla) -->
							<thead role="rowgroup">
								<!-- svelte-ignore a11y_no_redundant_roles (las filas apiladas por CSS pierden la semántica de tabla) -->
								<tr role="row">
									<th role="columnheader" scope="col">Indicador</th>
									<th role="columnheader" scope="col" class="num">Valor</th>
									<th role="columnheader" scope="col">Período</th>
									<th role="columnheader" scope="col">Fuente</th>
								</tr>
							</thead>
							<!-- svelte-ignore a11y_no_redundant_roles (las filas apiladas por CSS pierden la semántica de tabla) -->
							<tbody role="rowgroup">
								{#each anual as o (o.indicador + o.periodo)}
									<!-- svelte-ignore a11y_no_redundant_roles (las filas apiladas por CSS pierden la semántica de tabla) -->
									<tr role="row">
										<td role="cell" data-etiqueta="Indicador">{ind(o)?.nombre ?? o.indicador}</td>
										<td role="cell" class="num" data-etiqueta="Valor">
											{publicado(o.valor)}
											{ind(o)?.unidad}
											{#if o.es_estimado}<span class="estimado">estimado</span>{/if}
										</td>
										<td role="cell" data-etiqueta="Período">{o.periodo}</td>
										<td role="cell" data-etiqueta="Fuente">{fuenteDe(o)}</td>
									</tr>
								{/each}
							</tbody>
						</table>
					</TablaDesplazable>
				</details>
			{/if}
			<p class="suave">Pirámide de población: todavía no hay datos por edad cargados.</p>
		{/if}
	</section>
{/each}

{#if contenidos.length && activa}
	<section id="dentro" aria-labelledby="titulo-dentro">
		<h2 id="titulo-dentro">Dentro de {f.nombre}</h2>
		<div role="tablist" aria-label="Unidades dentro de {f.nombre}" class="pestanas">
			{#each contenidos as [nivel, lista] (nivel)}
				<button
					type="button"
					role="tab"
					id="pestana-{nivel}"
					aria-selected={activa === nivel}
					aria-controls="panel-dentro"
					tabindex={activa === nivel ? 0 : -1}
					onclick={() => (pestana = nivel)}
					onkeydown={(e) => {
						const i = contenidos.findIndex(([n]) => n === nivel);
						const paso = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
						if (!paso) return;
						const sig = contenidos[(i + paso + contenidos.length) % contenidos.length][0];
						pestana = sig;
						document.getElementById(`pestana-${sig}`)?.focus();
					}}
				>
					{NOMBRE_NIVEL[nivel]} ({numero(lista.length)})
				</button>
			{/each}
		</div>
		<div id="panel-dentro" role="tabpanel" aria-labelledby="pestana-{activa}" class="tarjeta">
			<TablaDesplazable etiqueta="{NOMBRE_NIVEL[activa]} dentro de {f.nombre}">
				<table>
					<caption class="visualmente-oculto">{NOMBRE_NIVEL[activa]} dentro de {f.nombre}</caption>
					<thead>
						<tr>
							<th scope="col">Nombre</th>
							<th scope="col">Código</th>
							<th scope="col" class="num">Personas ({PERIODO})</th>
							<th scope="col" class="num">Viviendas ({PERIODO})</th>
							<th scope="col"><span class="visualmente-oculto">Mapa</span></th>
						</tr>
					</thead>
					<tbody>
						{#each f.contenidos[activa] ?? [] as h (h.id)}
							<tr>
								<td><a href={hrefFicha(h)}>{h.nombre}</a></td>
								<td>{h.codigo}</td>
								<td class="num">{numero(valorDe(h, 'pob_total', PERIODO))}</td>
								<td class="num">{numero(valorDe(h, 'viviendas_total', PERIODO))}</td>
								<td><a href={hrefMapa(h)} aria-label="Ver en el mapa: {h.nombre}">Ver en el mapa</a></td>
							</tr>
						{/each}
					</tbody>
				</table>
			</TablaDesplazable>
			<p class="suave fuente">Fuente: INE, Unidades geoestadísticas Censo 2023. Valores publicados para cada unidad.</p>
		</div>
	</section>
{/if}

{#if contienen.length}
	<section id="contienen" aria-labelledby="titulo-contienen">
		<h2 id="titulo-contienen">Más datos en los niveles que contienen este territorio</h2>
		<div class="tarjetas">
			{#each contienen as { padre: p, valores } (p.id)}
				<article class="tarjeta">
					<h3><a href={hrefFicha(p)}>{p.nombre}</a></h3>
					<p class="suave">{NOMBRE_NIVEL[p.nivel]} · {rotuloCodigo(p.nivel)} {p.codigo}</p>
					<dl class="valores">
						<!-- AC-C32: solo los valores del Censo 2023; los demás están en la ficha del padre -->
						{#each valores as [codigo, v] (codigo)}
							<div>
								<dt>{f.indicadores[codigo]?.nombre ?? codigo} ({PERIODO})</dt>
								<dd>{numero(v)} {f.indicadores[codigo]?.unidad}</dd>
							</div>
						{/each}
					</dl>
				</article>
			{/each}
		</div>
		<p class="suave fuente">Fuente: INE, Unidades geoestadísticas Censo 2023.</p>
	</section>
{/if}

{#if f.nivel === 'segmento'}
	<section class="tarjeta seccion" aria-labelledby="titulo-hechos">
		<h2 id="titulo-hechos">Hechos registrados</h2>
		<p class="info vacio">Todavía no hay fuentes de hechos con ubicación (por ejemplo, siniestros o centros educativos).</p>
	</section>
	<section class="tarjeta seccion" aria-labelledby="titulo-anteriores">
		<h2 id="titulo-anteriores">En censos anteriores</h2>
		<p class="info vacio">Todavía no está cargada la correspondencia con los segmentos del Censo 2011.</p>
	</section>
{/if}

<section id="fuentes" class="tarjeta seccion" aria-labelledby="titulo-fuentes">
	<h2 id="titulo-fuentes">Fuentes de esta ficha</h2>
	{#if Object.keys(f.capturas).length === 0}
		<p class="suave">Esta ficha no tiene datos propios.</p>
	{/if}
	<!-- Una entrada por fuente; los archivos (capturas) plegados (AC-V18). -->
	{#snippet lista()}
		<ul class="fuentes">
			{#each fuentes as g (g.id)}
				{@const fu = g.fuente}
				<li>
					<!-- #441 (AC-V18): a la vista, el nombre y el organismo; la captura, los enlaces, la licencia y los archivos, plegados -->
					<strong><a href={resolve('/fuentes/[id]', { id: g.id })}>{fu?.nombre ?? g.id}</a></strong>
					({fu?.organismo}).
					<details class="archivos">
						<summary>{g.capturas.length === 1 ? 'Ver el archivo' : `Ver los ${g.capturas.length} archivos`} y la licencia</summary>
						<p>
							Última captura procesada el {fecha(g.ultima.fecha_proceso)}.
							{#if fu?.url_descarga}<a href={fu.url_descarga}>Original</a> ·{/if}
							{#if fu?.pagina}<a href={fu.pagina}>Metodología y metadatos</a>.{/if}
							Licencia: «{fu?.licencia}»
						</p>
						<ul>
							{#each g.capturas as c (c.id)}
								<li>
									<code>{c.archivo}</code>, sha256 <code>{c.sha256.slice(0, 16)}…</code>, procesado el {fecha(c.fecha_proceso)}.
								</li>
							{/each}
						</ul>
					</details>
				</li>
			{/each}
		</ul>
	{/snippet}
	<!-- #438 (AC-V18): con más de tres, la lista va plegada -->
	{#if fuentes.length > 3}
		<details class="todas">
			<summary>Ver las {fuentes.length} fuentes, sus archivos y licencias</summary>
			{@render lista()}
		</details>
	{:else}
		{@render lista()}
	{/if}

	<details class="citar" id="citar" bind:open={citaAbierta}>
		<summary><h3>Cómo citar</h3></summary>
		<blockquote class="cita">{textoCita || `Observatorio Uruguay. «${f.nombre}» (${NOMBRE_NIVEL[f.nivel].toLowerCase()}, ${rotuloCodigo(f.nivel).replace('Código', 'código')} ${f.codigo}).`}</blockquote>
		<button type="button" class="boton" onclick={() => copiar(textoCita, 'Cita copiada.')} disabled={!textoCita}>
			Copiar cita
		</button>
	</details>
</section>

<style>
	.anual summary {
		cursor: pointer;
		min-height: var(--toque-min);
		display: flex;
		align-items: center;
	}

	section {
		margin-top: var(--espacio-5);
	}

	.migas ol {
		display: flex;
		flex-wrap: wrap;
		gap: var(--espacio-1);
		align-items: center;
		list-style: none;
		padding: 0;
		margin: 0 0 var(--espacio-2);
		font-size: var(--texto-s);
	}

	.migas li + li::before {
		content: '›';
		margin-right: var(--espacio-1);
		color: var(--texto-suave);
	}

	.migas a,
	.indice a,
	td a {
		display: inline-flex;
		align-items: center;
		min-height: var(--toque-min);
	}

	.cabecera {
		display: grid;
		grid-template-columns: minmax(0, 1fr) 220px;
		gap: var(--espacio-5);
		align-items: start;
	}

	.chips {
		display: flex;
		flex-wrap: wrap;
		gap: var(--espacio-2);
	}

	.chip {
		background: var(--azul-1);
		border: 1px solid var(--borde);
		border-radius: 999px;
		padding: var(--espacio-1) var(--espacio-3);
		font-size: var(--texto-s);
	}

	.kpis {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
		gap: var(--espacio-3);
		margin: var(--espacio-4) 0;
	}

	.kpis div {
		background: var(--tarjeta);
		border: 1px solid var(--borde);
		border-radius: var(--radio-m);
		padding: var(--espacio-3) var(--espacio-4);
	}

	.kpis dt {
		font-size: var(--texto-s);
		color: var(--texto-suave);
	}

	.notas-kpi {
		margin: calc(-1 * var(--espacio-2)) 0 var(--espacio-4);
		font-size: var(--texto-xs);
	}

	.calculada {
		margin-left: var(--espacio-1);
		padding: 0 var(--espacio-1);
		border: 1px solid var(--info-borde);
		border-radius: var(--radio-s);
		background: var(--info-fondo);
		color: var(--info-texto);
		font-size: var(--texto-xs);
	}

	.unidad-kpi {
		font-size: var(--texto-s);
		font-weight: 400;
	}

	.kpis dd {
		margin: 0;
		font-family: var(--fuente-titulos);
		font-size: var(--texto-xl);
		font-weight: 700;
		font-variant-numeric: tabular-nums;
	}

	.acciones {
		display: flex;
		flex-wrap: wrap;
		gap: var(--espacio-2);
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

	.boton:disabled {
		opacity: 0.6;
		cursor: default;
	}

	.mensaje {
		margin: var(--espacio-2) 0 0;
	}

	.indice {
		position: sticky;
		top: 0;
		z-index: 5;
		background: var(--fondo);
		border-bottom: 1px solid var(--borde);
		margin-top: var(--espacio-5);
	}

	/* desplazable sin barra visible; el borde derecho se desvanece para mostrar que hay más (AC-V25) */
	.indice ul {
		display: flex;
		gap: var(--espacio-1) var(--espacio-4);
		list-style: none;
		margin: 0;
		padding: 0 40px 0 0; /* tanto como el desvanecido: el último enlace termina fuera de él */
		overflow-x: auto;
		white-space: nowrap;
		scrollbar-width: none;
		mask-image: linear-gradient(to right, #000 calc(100% - 40px), transparent);
	}

	.indice ul::-webkit-scrollbar {
		display: none;
	}

	.indice ul:has(:focus-visible) {
		mask-image: none;
	}

	/* el alto medido del primer cuadro en las 21 fichas con educación: 745–766 px, y 859–908 en el celular */
	.reserva {
		box-sizing: border-box;
		min-height: 48rem;
	}

	@media (max-width: 700px) {
		.reserva {
			min-height: 57rem;
		}
	}

	.seccion h2 {
		margin-bottom: var(--espacio-3);
	}

	.vacio,
	.nota {
		margin: var(--espacio-3) 0 0;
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

	.pestanas {
		display: flex;
		flex-wrap: wrap;
		gap: var(--espacio-1);
		margin-bottom: var(--espacio-2);
	}

	.pestanas button {
		min-height: var(--toque-min);
		padding: 0 var(--espacio-4);
		border: 1px solid var(--borde);
		border-radius: var(--radio-m) var(--radio-m) 0 0;
		background: var(--tarjeta);
		font: inherit;
		color: var(--texto);
		cursor: pointer;
	}

	.pestanas button[aria-selected='true'] {
		background: var(--primario);
		border-color: var(--primario);
		color: var(--sobre-primario);
		font-weight: 600;
	}

	.tarjetas {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
		gap: var(--espacio-4);
	}

	.tarjetas h3 {
		margin: 0;
	}

	.tarjetas h3 a {
		display: inline-flex;
		align-items: center;
		min-height: var(--toque-min);
	}

	.valores {
		margin: var(--espacio-2) 0 0;
		display: grid;
		gap: var(--espacio-1);
	}

	.valores div {
		display: flex;
		justify-content: space-between;
		gap: var(--espacio-2);
		border-bottom: 1px solid var(--borde);
		padding: var(--espacio-1) 0;
		font-size: var(--texto-s);
	}

	.valores dd {
		margin: 0;
		font-variant-numeric: tabular-nums;
		text-align: right;
	}

	.fuente {
		font-size: var(--texto-xs);
	}

	/* #441 (AC-V18): en escritorio, una grilla de 2 o 3 columnas; en celular, una */
	.fuentes {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(min(100%, 20rem), 1fr));
		column-gap: var(--espacio-5);
		align-items: start;
	}

	.fuentes > li {
		margin-bottom: var(--espacio-2);
		min-width: 0;
	}

	.citar summary {
		cursor: pointer;
		min-height: var(--toque-min);
		display: flex;
		align-items: center;
	}

	.citar h3 {
		margin: 0;
	}

	.todas > summary::before {
		content: '▸' / '';
		margin-right: var(--espacio-2);
	}

	.todas[open] > summary::before {
		content: '▾' / '';
	}

	.todas > summary,
	.archivos summary {
		cursor: pointer;
		min-height: var(--toque-min);
		display: inline-flex;
		align-items: center;
		color: var(--primario);
	}

	.archivos ul {
		margin: 0;
		padding-left: var(--espacio-4);
		font-size: var(--texto-s);
	}

	code {
		font-size: var(--texto-xs);
		overflow-wrap: anywhere;
	}

	.cita {
		margin: 0 0 var(--espacio-3);
		padding: var(--espacio-3) var(--espacio-4);
		border-left: 4px solid var(--primario);
		background: var(--fondo);
		overflow-wrap: anywhere;
	}

	/* AC-V25: los valores KPI no se cortan en dos líneas */
	@media (max-width: 600px) {
		.kpis dd {
			white-space: nowrap;
			font-size: var(--texto-l);
		}
	}

	@media (max-width: 700px) {
		.cabecera {
			grid-template-columns: minmax(0, 1fr);
		}

		.ubicacion {
			max-width: 160px;
		}
	}
</style>
