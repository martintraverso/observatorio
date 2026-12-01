---
name: revisar-ui
description: Reglas de usabilidad y visualización del Observatorio y control antes de entregar cualquier cambio en la app (app/src). Usar siempre que se cree o modifique una pantalla, lista, selector, panel, ficha, tarjeta, gráfico o texto visible, cuando se agregue un tema o una fuente que llega a la UI, o cuando el mantenedor invoca /revisar-ui.
argument-hint: "[pantalla o componente a revisar, opcional]"
---

# Revisar la UI antes de entregar

Esta skill existe porque los mismos problemas volvieron con cada fuente nueva: listas interminables de indicadores sin datos, nombres crudos de cuadros del MEC en la interfaz, paneles con scroll horizontal y gráficos chiquitos llenos de texto (hallazgos V-01…V-31, `docs/ACCEPTANCE_CRITERIA_UI.md` y `docs/ACCEPTANCE_CRITERIA_UI_educacion.md`). Las reglas de abajo valen para **todo** tema y fuente, no solo para Educación.

Lo que no se cambia: la identidad visual de `docs/SYSTEM.md` §8 y `app/src/lib/tokens.css` (Inter + Space Grotesk, fondo `#F6F7F5`, tarjetas blancas con borde `#DDE1E5`, radios 10–16 px, rampa azul, naranja solo para la selección y advertencias, botón primario `#1F4E8C`). Una mejora usa esos tokens; si hace falta un token nuevo, se agrega a `tokens.css` y se dice en el PR.

## Cuándo

- Antes de escribir código de UI: leé las reglas que aplican y diseñá con ellas.
- Antes de abrir el PR: corré el control (sección "Control") y pegá el resultado en el PR.
- Cuando entra una fuente o un tema nuevo: aunque no toques componentes, revisá cómo se ven sus indicadores en la lista del mapa, el panel y la ficha. Los datos nuevos rompen pantallas viejas.

## Reglas

### R1. Solo se ofrece lo que funciona
- Un control (lista, select, pill, filtro) ofrece solo opciones que, elegidas, muestran algo. Nada de ítems con "sin datos", "no disponible" o un mapa vacío.
- Lo que se oculta no desaparece del sistema: sigue en fichas, catálogo, CSV y `/datos`. Donde se oculta, **un** aviso info (AC-V22) dice que hay más y adónde ir. No se listan los ocultos.
- La regla se aplica en los datos (`indicadores.json`: `mapa`, `niveles_mapa`) y la app la respeta; no se filtra con texto.

### R2. Un ítem por concepto; las combinaciones son filtros
- Si dos opciones difieren solo por una apertura (administración, área, sexo, grado, región, modalidad), no son dos ítems: es un ítem con un filtro "Ver por".
- Los filtros muestran solo combinaciones existentes en el nivel y período actuales. Una dimensión con un solo valor no se muestra.

### R3. Nombres para personas, no para el archivo
- En la UI se usa `nombre_corto` (≤ 48 caracteres): sin código de cuadro, sin rutas con "/" o "·", sin asteriscos, sin MAYÚSCULAS del archivo, sin "según departamento".
- El nombre largo del cuadro y el código van una sola vez: en el detalle, en "Fuentes" o en el CSV.
- Un nombre ocupa como máximo 2 líneas en listas y paneles. Si no entra, el nombre está mal, no el ancho.
- Una línea secundaria tiene que aportar algo distinto en cada ítem (unidad, nivel). Si es igual en todos (p. ej. "MEC"), va una vez en la leyenda o al pie.

### R4. Paneles angostos: nada desborda
- Ningún elemento tiene `scrollWidth > clientWidth` en el panel lateral (330 px), la hoja inferior móvil (390 px) ni ninguna de las cuatro vistas.
- Etiqueta + valor se maquetan con grilla `minmax(0,1fr) auto`: la etiqueta se ajusta, el valor y su unidad quedan en una línea. Nunca `white-space: nowrap` en un texto de largo variable.
- Nunca un ancho fijo mayor que el contenedor ni un scroll horizontal dentro de un panel. Las tablas anchas, solo en `TablaDesplazable` y nunca en el panel del mapa.

### R5. Lo relacionado tiene que estar relacionado
- Un bloque de "otros datos" muestra indicadores del mismo tema y período, que el usuario puede abrir (en el mapa: que también se pueden pintar). Nunca "los primeros N" de una lista.
- Máximo 3 filas en el panel; si no hay ninguno, el bloque no se dibuja.

### R6. Cifras antes que gráficos chicos
- No hay gráficos de menos de 280 px de ancho ni gráficos sin ejes. Una línea de 5 puntos sin escala exagera cambios mínimos.
- Para resumir un valor: cifra grande (estilo KPI), variación contra el período anterior **escrita** ("0,9 puntos más que en 2023", "13 menos"), y el total del país si la fuente lo publica. Las flechas son decorativas (`aria-hidden`); el sentido lo dice el texto, nunca solo el color.
- Un gráfico de evolución va a demanda (detalle plegado) o como pieza principal, siempre con AC-V20: ticks redondos, ≥ 4 etiquetas de período, mismos decimales para territorio y país, valores en el primer y último punto, `aria-label` con la serie, y aviso si el eje no empieza en 0.
- Antes de cualquier gráfico nuevo, leé la skill `dataviz` si está disponible.

### R7. Una fuente, una vez
- La fuente se escribe una vez por bloque (panel, sección de ficha), al pie. Junto al valor quedan unidad, año, "estimado" y "calculado".
- Ningún texto interno del mantenedor llega a la UI (AC-V19).

### R8. Densidad
- Cada valor tiene como mucho: título, cifra, unidad/año, una línea de contexto. El resto (aperturas, notas, códigos, series) va plegado.
- Si una sección repite el mismo bloque de 5 o más líneas por cada fila, rediseñala como grilla de tarjetas o tabla.

### R9. Base de accesibilidad y táctil
- Áreas táctiles ≥ 44 px (≥ 40 px en controles segmentados de escritorio), contraste ≥ 4,5:1, controles reales (`<button>`, `<a>`, radios con `<label>`), foco visible, anuncios en la región `aria-live` existente cuando un cambio de filtro reinicia otro.

### R10. Escala con los datos reales
- Revisá con el catálogo completo, no solo con el fixture: el tema con más indicadores (hoy Educación) y el territorio con nombres más largos. Contá cuántos ítems muestra cada control; si son más de 8, R1–R2 no se están cumpliendo o hace falta agrupar.

## Control

1. **Inventario.** Listá las pantallas y estados que tu cambio toca (tema, nivel educativo, nivel territorial, con y sin territorio elegido, móvil con hoja abierta).
2. **Datos.** Con los datos completos (`OBS_DATOS=completo` o el release `datos`), contá por tema y grupo: ítems de la lista del mapa, ítems sin nivel dibujable (debe ser 0), largo máximo de `nombre_corto`, aperturas por familia.
3. **Capturas.** Build y servidor como en `app/README.md`; capturá las cuatro vistas (`VISTAS` en `app/e2e/visual/ayudas.ts`) de cada estado del inventario. Miralas vos con Read: no alcanza con que los tests pasen.
4. **Medición.** En cada captura medí desborde horizontal del documento y del panel (`scrollWidth - clientWidth`), alto de la lista de indicadores a 1440×900 y alto de la sección afectada de la ficha antes/después.
5. **Checklist.** Recorré R1–R10 y marcá cada una: cumple / no aplica / no cumple (con archivo:línea).
6. **Tests.** Si encontraste un problema que un test podría haber atrapado, agregá el test (`app/e2e/visual/calidad.visual.ts` o un unit test de `estado.ts` / `logica.ts`) en el mismo PR.

## Qué entregar en el PR

```
### Revisión de UI (/revisar-ui)
Pantallas y estados: …
Datos: lista del mapa por tema → …; sin nivel dibujable: 0; nombre_corto máx.: N caracteres
Desborde horizontal (1440/1024/768/390): 0/0/0/0
R1 ✅ · R2 ✅ · R3 ✅ · R4 ✅ · R5 n/a · R6 ✅ · R7 ✅ · R8 ✅ · R9 ✅ · R10 ✅
Capturas antes/después: …
```

Si alguna regla no se cumple y arreglarla está fuera del alcance de la tarea, no la escondas: dejala en el PR como "No cumple" y abrí un issue con el hallazgo (formato V-xx de `docs/ACCEPTANCE_CRITERIA_UI.md`).
