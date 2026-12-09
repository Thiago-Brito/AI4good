import { expect, test } from "@playwright/test";
import fs from "node:fs/promises";
import path from "node:path";
import { apiBaseURL } from "./helpers";

test("OpenAI envia limites, mantém modelo remoto e mostra consumo parcial", async ({
  page,
  request,
}) => {
  const source = await fs.readFile(
    path.resolve("../examples/cinco_slides.sld"),
    "utf8",
  );
  const imported = await request.post(apiBaseURL + "/api/parse", {
    data: { source },
  });
  const ir = (await imported.json()).ir;
  await page.route("**/api/providers", (route) =>
    route.fulfill({
      json: {
        openai: { configured: true, default_model: "fixture-remote-model" },
      },
    }),
  );
  await page.route("**/api/models", (route) =>
    route.fulfill({
      json: {
        available: true,
        models: [{ name: "fixture-local-model" }],
      },
    }),
  );
  let payload: Record<string, unknown> | null = null;
  const usage = {
    calls: 4,
    max_calls: 9,
    failed_calls: 1,
    known_usage_calls: 3,
    unknown_usage_calls: 1,
    known_input_tokens: 450,
    known_output_tokens: 90,
    cost_usd: null,
  };
  await page.route("**/api/criar", async (route) => {
    // GET /api/criar é a lista de "Minhas apresentações"; a criação é o POST.
    if (route.request().method() === "GET")
      return route.fulfill({ json: { apresentacoes: [] } });
    payload = route.request().postDataJSON();
    await route.fulfill({
      json: {
        id: "a".repeat(32),
        state: "completed",
        events: [],
        usage,
        error: null,
        result: {
          source,
          ir,
          diagnostics: [],
          folder: "outputs/fixture",
          report: { valid: true, calls: 4, seconds: 1, usage },
        },
      },
    });
  });
  await page.goto("/");
  await page.getByLabel("Motor de geração").selectOption("completo");
  await page.getByLabel("Provedor", { exact: true }).selectOption("openai");
  await expect(
    page.getByLabel("Modelo para criar", { exact: true }),
  ).toHaveValue("fixture-remote-model");
  await page.getByText("Pesquisa e opções avançadas", { exact: true }).click();
  await page.getByLabel("Pesquisar na internet com o SearXNG local").uncheck();
  await page.getByLabel("Limite de chamadas", { exact: true }).fill("9");
  await page
    .getByRole("button", { name: "Criar apresentação", exact: true })
    .click();
  await expect(page.getByLabel("Consumo da execução")).toContainText(
    "4/9 chamadas",
  );
  await expect(page.getByLabel("Consumo da execução")).toContainText(
    "totais parciais",
  );
  await expect(page.getByLabel("Consumo da execução")).toContainText(
    "Custo total indisponível",
  );
  expect(payload).toMatchObject({
    provider: "openai",
    model: "fixture-remote-model",
    max_calls: 9,
    max_output_tokens: 2048,
    candidatos: 1,
    buscador: "nenhum",
  });
  await expect(page.locator(".slides-panel > button:has(> span)")).toHaveCount(
    5,
  );
  await page.reload();
  await expect(page.getByLabel("Provedor", { exact: true })).toHaveValue(
    "openai",
  );
  await expect(
    page.getByLabel("Modelo para criar", { exact: true }),
  ).toHaveValue("fixture-remote-model");
});

test("chave ausente fica visível e impede envio pela interface", async ({
  page,
}) => {
  await page.route("**/api/providers", (route) =>
    route.fulfill({
      json: {
        openai: { configured: false, default_model: "fixture-model" },
      },
    }),
  );
  await page.goto("/");
  await page.getByLabel("Motor de geração").selectOption("completo");
  await page.getByLabel("Provedor", { exact: true }).selectOption("openai");
  await expect(
    page.getByText(
      "Cole a chave em “GPT com a sua chave (OpenAI)” ou configure OPENAI_API_KEY no ambiente do servidor.",
    ),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Criar apresentação", exact: true }),
  ).toBeDisabled();
});

test("erros em vermelho: chave recusada no teste; o aviso do SearXNG só aparece no motor completo", async ({
  page,
}) => {
  await page.route("**/api/providers", (route) =>
    route.fulfill({
      json: {
        openai: {
          configured: true,
          default_model: "fixture-model",
          key_last4: "FAKE",
          key_source: "arquivo",
        },
      },
    }),
  );
  await page.route("**/api/searxng/status", (route) =>
    route.fulfill({ json: { ok: false, message: "SearXNG não encontrado." } }),
  );
  await page.route("**/api/openai/test", (route) =>
    route.fulfill({
      json: {
        ok: false,
        model: "fixture-model",
        message: "A OpenAI recusou a chave (HTTP 401).",
      },
    }),
  );
  await page.goto("/");
  // Motor padrão ("igual ao celular") não pesquisa: nada de aviso vermelho do SearXNG na primeira tela.
  await expect(page.getByLabel("Motor de geração")).toHaveValue("celular");
  await expect(page.getByLabel("Modelo GGUF")).toBeVisible();
  await expect(page.getByText("SearXNG não encontrado.")).toHaveCount(0);
  await page.getByLabel("Motor de geração").selectOption("completo");
  await expect(page.getByText("SearXNG não encontrado.")).toBeVisible();

  await page.getByText("GPT com a sua chave (OpenAI)", { exact: true }).click();
  await page.getByRole("button", { name: "Testar chave" }).click();
  const note = page.getByLabel("Aviso do GPT");
  await expect(note).toHaveText("A OpenAI recusou a chave (HTTP 401).");
  await expect(note).toHaveCSS("color", "rgb(161, 33, 33)");
});
