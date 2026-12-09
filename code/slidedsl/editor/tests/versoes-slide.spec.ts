import { test, expect } from "@playwright/test";
import fs from "node:fs/promises";
import path from "node:path";
import { apiBaseURL } from "./helpers";

// Feira, etapa 6: carrossel de versões por slide. O servidor é simulado aqui; a regra dele (guardar, escolher,
// desfazer) está em tests/test_feira_versoes_slide.py.
test("carrossel de versões do slide: setas, indicador, prévia e Usar esta versão", async ({
  page,
  request,
}) => {
  const source = await fs.readFile(
    path.resolve("../examples/cinco_slides.sld"),
    "utf8",
  );
  const ir = (
    await (
      await request.post(apiBaseURL + "/api/parse", { data: { source } })
    ).json()
  ).ir;
  // Três versões do slide 3: a prévia de cada uma troca o primeiro texto do slide.
  const version = (title: string) => {
    const slide = JSON.parse(JSON.stringify(ir.slides[2]));
    slide.elements.find((e: { type: string }) => e.type === "text").text =
      title;
    return { alto: `topicos { titulo "${title}" }`, ir: slide };
  };
  const items = [
    version("Primeira versão do slide"),
    version("Segunda versão do slide"),
    version("Terceira versão do slide"),
  ];
  const withCurrent = (current: number) => {
    const slides = ir.slides.map((s: unknown, i: number) =>
      i === 2 ? items[current].ir : s,
    );
    return {
      id: "9".repeat(32),
      state: "completed",
      events: [],
      error: null,
      history: ["versoes/a/anterior.json", "versoes/b/anterior.json"],
      future: [],
      usage: null,
      result: {
        source,
        alto: 'deck "fixture" { capa { titulo "fixture" } }',
        ir: { ...ir, slides },
        versoes_slides: [null, null, { items, current }, null, null],
        diagnostics: [],
        folder: "outputs/fixture",
        report: { valid: true, calls: 5, seconds: 1, theme: "claro" },
      },
    };
  };
  const edits: Record<string, unknown>[] = [];
  await page.route("**/api/models", (route) =>
    route.fulfill({ json: { models: [{ name: "mock" }] } }),
  );
  await page.route("**/api/criar", (route) =>
    route.fulfill({ json: withCurrent(2) }),
  );
  await page.route("**/api/criar/*/editar", async (route) => {
    const payload = route.request().postDataJSON();
    edits.push(payload);
    await route.fulfill({ json: withCurrent(payload.versao - 1) });
  });
  await page.route("**/api/criar/" + "9".repeat(32), (route) =>
    route.fulfill({ json: withCurrent(2) }),
  );
  await page.goto("/");
  await page
    .getByRole("button", { name: "Criar apresentação", exact: true })
    .click();

  // Slide sem versões: só a prévia, sem carrossel.
  await expect(
    page.getByRole("group", { name: "Versões do slide 2" }),
  ).toHaveCount(0);
  const carousel = page.getByRole("group", { name: "Versões do slide 3" });
  const label = carousel.getByLabel("Versão do slide 3", { exact: true });
  const use = carousel.getByRole("button", { name: "Usar esta versão" });
  const previous = carousel.getByRole("button", {
    name: "Versão anterior do slide 3",
  });
  const next = carousel.getByRole("button", {
    name: "Próxima versão do slide 3",
  });
  await expect(label).toHaveText("Versão 3 de 3 · em uso");
  await expect(carousel).toContainText("Terceira versão do slide");
  await expect(use).toBeDisabled();
  await expect(next).toBeDisabled();

  await previous.click();
  await expect(label).toHaveText("Versão 2 de 3");
  await expect(carousel).toContainText("Segunda versão do slide");
  await previous.click();
  await expect(label).toHaveText("Versão 1 de 3");
  await expect(carousel).toContainText("Primeira versão do slide");
  await expect(previous).toBeDisabled();
  expect(edits).toEqual([]); // olhar as versões não muda nada

  await use.click();
  await expect
    .poll(() => edits)
    .toEqual([{ acao: "usar_versao", slide: 3, versao: 1 }]);
  // As outras versões continuam lá e a escolhida passa a ser a em uso.
  await expect(label).toHaveText("Versão 1 de 3 · em uso");
  await next.click();
  await next.click();
  await expect(label).toHaveText("Versão 3 de 3");
  await expect(carousel).toContainText("Terceira versão do slide");
  await expect(use).toBeEnabled();
});
