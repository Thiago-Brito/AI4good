import { test, expect, type Page } from "@playwright/test";
import fs from "node:fs/promises";
import path from "node:path";
import { apiBaseURL } from "./helpers";

// Feira, etapa 6.4: GPT com a chave do usuário. Todas as rotas da OpenAI do servidor são simuladas aqui:
// nenhuma chave é salva neste computador e nenhuma chamada real é feita.
const KEY = "sk-test-0000000000000000000000000000FAKE"; // chave falsa, só para o teste

async function setup(
  page: Page,
  request: Parameters<Parameters<typeof test>[2]>[0]["request"],
  configured: boolean,
) {
  const source = await fs.readFile(
    path.resolve("../examples/cinco_slides.sld"),
    "utf8",
  );
  const ir = (
    await (
      await request.post(apiBaseURL + "/api/parse", { data: { source } })
    ).json()
  ).ir;
  const state = {
    openai: {
      configured,
      default_model: "gpt-5.4-mini",
      key_last4: configured ? "FAKE" : null,
      key_source: configured ? "arquivo" : null,
    } as Record<string, unknown>,
  };
  const calls = {
    config: [] as Record<string, unknown>[],
    tests: [] as Record<string, unknown>[],
    criar: [] as Record<string, unknown>[],
    edits: [] as Record<string, unknown>[],
    deleted: 0,
    failEdit: "",
  };
  const job = {
    id: "9".repeat(32),
    state: "completed",
    events: [],
    error: null,
    history: [] as string[],
    future: [] as string[],
    usage: null,
    result: {
      source,
      alto: 'deck "fixture" { capa { titulo "fixture" } }',
      ir,
      diagnostics: [],
      folder: "outputs/fixture",
      report: { valid: true, calls: 5, seconds: 1, theme: "claro" },
    },
  };
  await page.route("**/api/providers", (route) =>
    route.fulfill({ json: state }),
  );
  await page.route("**/api/openai/config", async (route) => {
    if (route.request().method() === "DELETE") {
      calls.deleted += 1;
      Object.assign(state.openai, {
        configured: false,
        key_last4: null,
        key_source: null,
      });
    } else {
      const body = route.request().postDataJSON();
      calls.config.push(body);
      if (body.api_key)
        Object.assign(state.openai, {
          configured: true,
          key_last4: String(body.api_key).slice(-4),
          key_source: "arquivo",
        });
      if (body.model) state.openai.default_model = body.model;
    }
    await route.fulfill({ json: state });
  });
  await page.route("**/api/openai/test", async (route) => {
    const body = route.request().postDataJSON();
    calls.tests.push(body);
    await route.fulfill({
      json: {
        ok: true,
        model: body.model,
        message: `Chave válida: o modelo “${body.model}” está acessível. A geração ainda depende de crédito na conta.`,
      },
    });
  });
  await page.route("**/api/models", (route) =>
    route.fulfill({ json: { models: [{ name: "mock" }] } }),
  );
  await page.route("**/api/modelos-locais", (route) =>
    route.fulfill({
      json: {
        modelos: [
          {
            id: "qwen3-0.6b-lora",
            rotulo: "Qwen3 0.6B LoRA",
            disponivel: true,
            padrao: true,
          },
        ],
      },
    }),
  );
  await page.route("**/api/criar", async (route) => {
    // GET /api/criar é a lista de "Minhas apresentações"; a criação é o POST.
    if (route.request().method() === "GET")
      return route.fulfill({ json: { apresentacoes: [] } });
    calls.criar.push(route.request().postDataJSON());
    await route.fulfill({ json: job });
  });
  await page.route("**/api/criar/*/editar", async (route) => {
    calls.edits.push(route.request().postDataJSON());
    if (calls.failEdit)
      await route.fulfill({ status: 422, json: { detail: calls.failEdit } });
    else await route.fulfill({ json: job });
  });
  await page.route("**/api/criar/" + job.id, (route) =>
    route.fulfill({ json: job }),
  );
  await page.goto("/");
  await page.getByText("GPT com a sua chave (OpenAI)", { exact: true }).click();
  return calls;
}

async function redoSlide3(page: Page, text: string) {
  const slide = page.getByRole("article", {
    name: "Editar slide 3",
    exact: true,
  });
  await slide.getByLabel("Edição do slide 3", { exact: true }).fill(text);
  await slide.getByRole("button", { name: "Enviar", exact: true }).click();
  await slide
    .getByRole("group", { name: "Confirmar edição do slide 3" })
    .getByRole("button", { name: "Confirmar" })
    .click();
}

test("colar a chave, testar e ligar o GPT: a tela só mostra os 4 últimos caracteres e a criação vai para a OpenAI", async ({
  page,
  request,
}) => {
  const calls = await setup(page, request, false);
  const status = page.getByLabel("Chave da OpenAI em uso");
  const useGpt = page.getByLabel("Usar o GPT (OpenAI) em vez do modelo local");
  const keyField = page.getByLabel("Chave da OpenAI", { exact: true });
  await expect(status).toHaveText("Nenhuma chave configurada.");
  await expect(useGpt).toBeDisabled();
  await expect(
    page.getByRole("button", { name: "Testar chave" }),
  ).toBeDisabled();
  await expect(keyField).toHaveAttribute("type", "password");

  await keyField.fill(KEY);
  await page.getByRole("button", { name: "Salvar chave" }).click();
  await expect(status).toHaveText(
    "Chave em uso: ••••FAKE (salva neste computador, fora do projeto).",
  );
  expect(calls.config).toEqual([{ api_key: KEY }]);
  await expect(keyField).toHaveValue(""); // o campo é limpo: a chave não fica na tela
  expect(await page.content()).not.toContain(KEY);
  expect(
    await page.evaluate(() => JSON.stringify({ ...window.localStorage })),
  ).not.toContain("sk-test"); // nem no armazenamento do navegador

  const modelField = page.getByLabel("Modelo do GPT");
  await expect(modelField).toHaveValue("gpt-5.4-mini");
  await modelField.fill("gpt-feira");
  await modelField.blur();
  await expect.poll(() => calls.config.at(-1)).toEqual({ model: "gpt-feira" });
  await page.getByRole("button", { name: "Testar chave" }).click();
  await expect(page.getByLabel("Aviso do GPT")).toContainText(
    "Chave válida: o modelo “gpt-feira” está acessível.",
  );
  expect(calls.tests).toEqual([{ model: "gpt-feira" }]);

  await useGpt.check();
  await expect(page.getByLabel("Motor de geração")).toHaveValue("completo");
  await expect(page.getByLabel("Provedor", { exact: true })).toHaveValue(
    "openai",
  );
  await page
    .getByRole("button", { name: "Criar apresentação", exact: true })
    .click();
  await expect.poll(() => calls.criar.length).toBe(1);
  expect(calls.criar[0]).toMatchObject({
    motor: "completo",
    provider: "openai",
    model: "gpt-feira",
    buscador: "nenhum",
  });
  expect(JSON.stringify(calls.criar[0])).not.toContain("sk-");

  // Edição da apresentação criada com o GPT: vai pelo motor que a criou, sem campo extra.
  await redoSlide3(page, "deixe mais curto");
  await expect
    .poll(() => calls.edits.at(-1))
    .toEqual({ acao: "refazer", slide: 3, instrucao: "Deixe mais curto" });

  // Chave recusada no meio do uso: mensagem clara e a opção de voltar ao modelo local.
  calls.failEdit =
    "A OpenAI recusou a chave (HTTP 401): chave inválida ou revogada. Confira a chave ou volte ao modelo local.";
  await redoSlide3(page, "use um exemplo");
  await expect(
    page.getByRole("alert").filter({ hasText: "HTTP 401" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Voltar ao modelo local" }).click();
  await expect(useGpt).not.toBeChecked();
  await expect(page.getByLabel("Motor de geração")).toHaveValue("celular");
  calls.failEdit = "";
  await redoSlide3(page, "use um exemplo");
  await expect
    .poll(() => calls.edits.at(-1))
    .toEqual({
      acao: "refazer",
      slide: 3,
      instrucao: "Use um exemplo",
      ia: "local",
      ia_modelo: "qwen3-0.6b-lora",
    });

  await page.getByRole("button", { name: "Apagar chave" }).click();
  await expect(status).toHaveText("Nenhuma chave configurada.");
  expect(calls.deleted).toBe(1);
  await expect(useGpt).toBeDisabled();
});

test("GPT ligado depois de criar com o modelo local: as edições com IA passam a usar a OpenAI; as sem IA não mudam", async ({
  page,
  request,
}) => {
  const calls = await setup(page, request, true);
  await expect(page.getByLabel("Chave da OpenAI em uso")).toContainText(
    "••••FAKE",
  );
  await page
    .getByRole("button", { name: "Criar apresentação", exact: true })
    .click();
  await expect.poll(() => calls.criar.length).toBe(1);
  expect(calls.criar[0]).toMatchObject({ motor: "celular" });
  await page.getByLabel("Usar o GPT (OpenAI) em vez do modelo local").check();
  await redoSlide3(page, "deixe mais curto");
  await expect
    .poll(() => calls.edits.at(-1))
    .toEqual({
      acao: "refazer",
      slide: 3,
      instrucao: "Deixe mais curto",
      ia: "openai",
      ia_modelo: "gpt-5.4-mini",
    });
  await redoSlide3(page, "sobe");
  await expect
    .poll(() => calls.edits.at(-1))
    .toEqual({ acao: "ajustar", slide: 3, mover_para: 2 });
});
