import { test, expect } from "@playwright/test";
import fs from "node:fs/promises";
import path from "node:path";

// Feira, etapa 6.5: "Abrir no Google Slides" sem login. O Google Drive é simulado: nada sai para a internet.
test("Abrir no Google Slides baixa o .pptx e abre o Google Drive em outra aba, com a instrução", async ({
  page,
  context,
}) => {
  await context.route("https://drive.google.com/**", (route) =>
    route.fulfill({ contentType: "text/html", body: "<title>Drive</title>" }),
  );
  await page.goto("/");
  const source = await fs.readFile(
    path.resolve("../examples/cinco_slides.sld"),
    "utf8",
  );
  await page.locator('input[type="file"][accept*=".sld"]').setInputFiles({
    name: "cinco_slides.sld",
    mimeType: "text/plain",
    buffer: Buffer.from(source),
  });
  const button = page.getByRole("button", { name: "Abrir no Google Slides" });
  await expect(button).toBeEnabled();
  const [popup, download] = await Promise.all([
    page.waitForEvent("popup"),
    page.waitForEvent("download"),
    button.click(),
  ]);
  expect(download.suggestedFilename()).toBe("apresentacao.pptx");
  const bytes = await fs.readFile(await download.path());
  expect(bytes.subarray(0, 2).toString()).toBe("PK"); // um .pptx de verdade (ZIP)
  await popup.waitForURL("https://drive.google.com/drive/my-drive");
  await expect(page.locator("p.status")).toHaveText(
    "PPTX baixado. No Google Drive que abriu, envie o arquivo e abra com Google Apresentações.",
  );
});

test("se o .pptx não puder ser gerado, a aba do Google Drive não fica aberta", async ({
  page,
  context,
}) => {
  await context.route("https://drive.google.com/**", (route) =>
    route.fulfill({ contentType: "text/html", body: "<title>Drive</title>" }),
  );
  await page.route("**/api/compile", (route) =>
    route.fulfill({ status: 422, json: { detail: "falha simulada" } }),
  );
  await page.goto("/");
  const source = await fs.readFile(
    path.resolve("../examples/cinco_slides.sld"),
    "utf8",
  );
  await page.locator('input[type="file"][accept*=".sld"]').setInputFiles({
    name: "cinco_slides.sld",
    mimeType: "text/plain",
    buffer: Buffer.from(source),
  });
  const button = page.getByRole("button", { name: "Abrir no Google Slides" });
  await expect(button).toBeEnabled();
  const [popup] = await Promise.all([
    page.waitForEvent("popup"),
    button.click(),
  ]);
  await expect(page.locator("p.status")).toContainText("falha simulada");
  await expect.poll(() => popup.isClosed()).toBe(true);
});
