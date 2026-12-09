import { test, expect } from "@playwright/test";
import fs from "node:fs/promises";
import path from "node:path";
import { apiBaseURL } from "./helpers";

// Feira, etapa 6 (item 3b): "Minhas apresentações". O servidor é simulado: a lista real do computador não é lida nem
// alterada. As rotas de verdade estão em tests/test_feira_minhas.py.
test("Minhas apresentações: lista, abre uma antiga para continuar editando, baixa, renomeia e apaga com confirmação", async ({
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
  const ids = ["a".repeat(32), "b".repeat(32)];
  let items = [
    {
      id: ids[0],
      titulo: "Horta na escola",
      criado_em: "2026-12-08T22:00:00+00:00",
      atualizado_em: "2026-12-08T22:10:00+00:00",
      slides: 5,
      modelo: "local · qwen3-0.6b-lora",
      previa: ir.slides[0],
      tema: "claro",
      versoes: 3,
    },
    {
      id: ids[1],
      titulo: "Ciclo da água",
      criado_em: "2026-12-07T10:00:00+00:00",
      atualizado_em: "2026-12-07T10:05:00+00:00",
      slides: 5,
      modelo: "openai · gpt-5.4-mini",
      previa: ir.slides[0],
      tema: "escuro",
      versoes: 1,
    },
  ];
  const saved = {
    id: ids[0],
    state: "completed",
    events: [],
    error: null,
    payload: { motor: "celular" },
    history: ["versoes/a/anterior.json", "versoes/b/anterior.json"],
    future: [],
    usage: null,
    result: {
      source,
      alto: 'deck "fixture" { capa { titulo "fixture" } }',
      ir,
      versoes_slides: [
        null,
        {
          items: [
            { alto: "a", ir: ir.slides[1] },
            { alto: "b", ir: ir.slides[1] },
          ],
          current: 1,
        },
        null,
        null,
        null,
      ],
      diagnostics: [],
      folder: "outputs/fixture",
      report: { valid: true, calls: 5, seconds: 1, theme: "claro" },
    },
  };
  const calls: string[] = [];
  await page.route("**/api/models", (route) =>
    route.fulfill({ json: { models: [{ name: "mock" }] } }),
  );
  await page.route("**/api/criar", (route) =>
    route.fulfill({ json: { apresentacoes: items } }),
  );
  await page.route("**/api/criar/*", async (route) => {
    const method = route.request().method();
    const id = route.request().url().split("/").pop()!;
    calls.push(`${method} ${id.slice(0, 1)}`);
    if (method === "PATCH") {
      const nome = route.request().postDataJSON().nome;
      items = items.map((i) => (i.id === id ? { ...i, titulo: nome } : i));
      await route.fulfill({ json: { ...saved, nome } });
    } else if (method === "DELETE") {
      items = items.filter((i) => i.id !== id);
      await route.fulfill({ status: 204 });
    } else await route.fulfill({ json: saved });
  });
  await page.goto("/");
  await page.getByText("Minhas apresentações (2)").click();
  const list = page.getByRole("list", { name: "Minhas apresentações" });
  const rows = list.getByRole("listitem");
  await expect(rows).toHaveCount(2);
  const first = rows.nth(0);
  await expect(first).toContainText("Horta na escola");
  await expect(first).toContainText("5 slides · local · qwen3-0.6b-lora");
  await expect(first).toContainText("3 versões");
  await expect(first.getByTestId("preview")).toBeVisible(); // prévia do 1º slide
  await expect(rows.nth(1)).toContainText("openai · gpt-5.4-mini");
  await expect(
    first.getByRole("link", { name: "Baixar .pptx" }),
  ).toHaveAttribute("href", `/api/criar/${ids[0]}/pptx`);

  // Abrir: volta para a edição com o histórico e o carrossel de versões.
  await first.getByRole("button", { name: "Abrir" }).click();
  await expect(page.getByLabel("Versão da apresentação")).toHaveText(
    "Versão 3 de 3",
  );
  await expect(
    page.getByRole("group", { name: "Versões do slide 2" }),
  ).toContainText("Versão 2 de 2 · em uso");
  await expect(
    page.getByRole("button", { name: "↶ Desfazer", exact: true }),
  ).toBeEnabled();
  await expect(first).toContainText("aberta");
  await expect(first.getByRole("button", { name: "Abrir" })).toBeDisabled();

  // Renomear.
  const second = rows.nth(1);
  await second.getByRole("button", { name: "Renomear" }).click();
  await second.getByLabel("Novo nome de Ciclo da água").fill("Plano B: água");
  await second.getByRole("button", { name: "Salvar nome" }).click();
  await expect(rows.nth(1)).toContainText("Plano B: água");

  // Apagar pede confirmação; cancelar não apaga.
  await rows.nth(1).getByRole("button", { name: "Apagar" }).click();
  const confirm = page.getByRole("group", {
    name: "Confirmar apagar Plano B: água",
  });
  await confirm.getByRole("button", { name: "Cancelar" }).click();
  await expect(rows).toHaveCount(2);
  expect(calls.filter((c) => c.startsWith("DELETE"))).toEqual([]);
  await rows.nth(1).getByRole("button", { name: "Apagar" }).click();
  await confirm.getByRole("button", { name: "Apagar de vez" }).click();
  await expect(rows).toHaveCount(1);
  expect(calls).toEqual(["GET a", "PATCH b", "DELETE b"]);
});
