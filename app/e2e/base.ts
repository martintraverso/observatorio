// `test` de los e2e: `page.goto` y `page.reload` esperan a que la página hidrate. El sitio es prerenderizado: se ve
// antes de responder, y lo que un test escribe, filtra o toca en ese rato se pierde o recarga la página. La marca la
// pone `+layout.svelte`. Una página con error (404) no se espera: puede no hidratar.
// Lo que pasa antes de hidratar se prueba en `antes-de-responder.e2e.ts`, sin esta espera (#407).
import { test as base, type Response } from '@playwright/test';

export { expect, type Page } from '@playwright/test';

export const test = base.extend({
	page: async ({ page }, usar) => {
		const lista = async (r: Response | null) => {
			if (r?.ok()) await page.locator('html[data-hidratada]').waitFor({ state: 'attached' });
			return r;
		};
		const ir = page.goto.bind(page);
		const recargar = page.reload.bind(page);
		page.goto = async (url, opciones) => lista(await ir(url, opciones));
		page.reload = async (opciones) => lista(await recargar(opciones));
		await usar(page);
		// un pedido interceptado que sigue en vuelo al terminar el test no es una falla (#438)
		await page.unrouteAll({ behavior: 'ignoreErrors' });
	}
});
