// `test` de los e2e que corren en Safari: `page.goto` espera a que la página hidrate. El sitio es prerenderizado: se ve
// antes de responder, y lo que un test escribe, filtra o toca en ese rato se pierde o recarga la página. La marca la
// pone `+layout.svelte`. Una página con error (404) no se espera: puede no hidratar.
import { test as base } from '@playwright/test';

export { expect, type Page } from '@playwright/test';

export const test = base.extend({
	page: async ({ page }, usar) => {
		const ir = page.goto.bind(page);
		page.goto = async (url, opciones) => {
			const r = await ir(url, opciones);
			if (r?.ok()) await page.locator('html[data-hidratada]').waitFor({ state: 'attached' });
			return r;
		};
		await usar(page);
	}
});
