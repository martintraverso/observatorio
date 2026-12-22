// #407, #408: el sitio es prerenderizado y se ve antes de responder. Lo que una persona elige en ese rato vive solo en el
// DOM, y Svelte lo vuelve al valor inicial al hidratar. Leído antes de eso, se aplica al montar.
// Cuenta como elegido lo que difiere del valor con que se prerenderizó la página (`defaultChecked`, `defaultSelected`).
// Al llegar desde otra página del sitio, los campos todavía no existen y no hay nada anticipado. Los campos que se leen
// llevan `autocomplete="off"`: si no, Firefox los restaura al recargar y eso parecería elegido por la persona.

/** El valor del radio marcado del grupo `nombre`, si no es el que venía marcado; si no, null. */
export function radioAnticipado(nombre: string): string | null {
	const marcado = [...document.querySelectorAll<HTMLInputElement>(`input[type="radio"][name="${nombre}"]`)].find((i) => i.checked);
	return marcado && !marcado.defaultChecked ? marcado.value : null;
}

/** #429: los valores de los grupos de radios cuyo nombre empieza con `prefijo` (los de «Ver por») que no son los que venían. */
export function radiosAnticipados(prefijo: string): string[] {
	return [...document.querySelectorAll<HTMLInputElement>(`input[type="radio"][name^="${prefijo}"]`)]
		.filter((i) => i.checked && !i.defaultChecked)
		.map((i) => i.value);
}

/** El valor elegido en el `<select id={id}>`, si no es el que venía elegido; si no, null. */
export function selectAnticipado(id: string): string | null {
	const opcion = (document.getElementById(id) as HTMLSelectElement | null)?.selectedOptions[0];
	return opcion && !opcion.defaultSelected ? opcion.value : null;
}
