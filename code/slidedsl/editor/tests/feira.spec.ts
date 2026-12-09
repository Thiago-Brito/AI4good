import { test, expect, type Page } from "@playwright/test";
import fs from "node:fs/promises";
import path from "node:path";
import { apiBaseURL } from "./helpers";

// Feira: foto do computador, documento e voz na edição de um slide (os mesmos recursos do celular).
// O servidor de edição é simulado; o que se confere é o que a tela envia.

/** Reconhecedor de fala falso: cada `start()` entrega a próxima frase de `window.__falas`. */
function fakeSpeech(page: Page, phrases: string[]) {
  return page.addInitScript((list) => {
    const queue = [...list];
    class Fake {
      lang = "";
      interimResults = false;
      continuous = false;
      onresult: ((e: unknown) => void) | null = null;
      onerror: ((e: unknown) => void) | null = null;
      onend: (() => void) | null = null;
      start() {
        (window as unknown as { __lang: string }).__lang = this.lang;
        setTimeout(() => {
          const transcript = queue.shift();
          if (transcript) this.onresult?.({ results: [[{ transcript }]] });
          this.onend?.();
        }, 20);
      }
      stop() {
        this.onend?.();
      }
      abort() {}
    }
    const w = window as unknown as Record<string, unknown>;
    w.SpeechRecognition = Fake;
    w.webkitSpeechRecognition = Fake;
  }, phrases);
}

async function openEdits(
  page: Page,
  request: Parameters<Parameters<typeof test>[2]>[0]["request"],
) {
  const source = await fs.readFile(
    path.resolve("../examples/cinco_slides.sld"),
    "utf8",
  );
  const response = await request.post(apiBaseURL + "/api/parse", {
    data: { source },
  });
  const ir = (await response.json()).ir;
  const job = {
    id: "f".repeat(32),
    state: "completed",
    events: [],
    error: null,
    history: [] as string[],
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
  const sent: Record<string, unknown>[] = [];
  await page.route("**/api/models", (route) =>
    route.fulfill({ json: { models: [{ name: "mock" }] } }),
  );
  await page.route("**/api/criar", (route) => route.fulfill({ json: job }));
  await page.route("**/api/criar/*/editar", async (route) => {
    sent.push(route.request().postDataJSON());
    job.history = ["versoes/fixture/anterior.json"];
    await route.fulfill({ json: job });
  });
  await page.goto("/");
  await page
    .getByRole("button", { name: "Criar apresentação", exact: true })
    .click();
  return sent;
}

test("documento num slide: envia o arquivo, o pedido e o tipo; apaga o envio depois", async ({
  page,
  request,
}) => {
  const sent = await openEdits(page, request);
  let uploaded: Record<string, unknown> = {};
  let deleted = "";
  await page.route("**/api/documents", async (route) => {
    uploaded = route.request().postDataJSON();
    await route.fulfill({
      status: 201,
      json: { id: "d".repeat(32), name: "vendas.csv", chunk_count: 1 },
    });
  });
  await page.route("**/api/documents/*", async (route) => {
    deleted = route.request().method();
    await route.fulfill({ json: { deleted: true } });
  });
  const slide = page.getByRole("article", {
    name: "Editar slide 2",
    exact: true,
  });
  await slide
    .getByLabel("O que fazer com o documento no slide 2")
    .fill("faça um gráfico das vendas");
  await slide
    .getByLabel("Tipo do slide 2 com o documento")
    .selectOption("grafico");
  const chooser = page.waitForEvent("filechooser");
  await slide
    .getByRole("button", { name: "Usar documento: inserir depois" })
    .click();
  await (
    await chooser
  ).setFiles({
    name: "vendas.csv",
    mimeType: "text/csv",
    buffer: Buffer.from("mês,vendas\njaneiro,1300\nfevereiro,1800\n"),
  });
  await expect.poll(() => sent.length).toBe(1);
  expect(uploaded.name).toBe("vendas.csv");
  expect(sent[0]).toEqual({
    acao: "documento",
    slide: 2,
    documento: "d".repeat(32),
    instrucao: "faça um gráfico das vendas",
    tipo: "grafico",
    inserir: true,
  });
  await expect.poll(() => deleted).toBe("DELETE");
});

test("foto do computador num slide de tópicos: reduz, envia e aplica no slide", async ({
  page,
  request,
}) => {
  const sent = await openEdits(page, request);
  let image: Record<string, unknown> = {};
  await page.route("**/api/images/local", async (route) => {
    image = route.request().postDataJSON();
    await route.fulfill({ json: { asset: "assets/usuario/foto.jpg" } });
  });
  // PNG 1×1 válido: o navegador abre, redesenha em JPEG e envia.
  const png = Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==",
    "base64",
  );
  await page
    .getByLabel("Enviar foto do computador para o slide 3")
    .setInputFiles({ name: "equipe.png", mimeType: "image/png", buffer: png });
  await expect.poll(() => sent.length).toBe(1);
  expect(image).toMatchObject({
    name: "equipe.jpg",
    author: "Foto do usuário",
    license_note: "Própria",
  });
  expect(sent[0]).toEqual({
    acao: "ajustar",
    slide: 3,
    foto_arquivo: "assets/usuario/foto.jpg",
  });
});

test("foto anexada ao pedido: a IA refaz o slide e a foto vai junto; sem texto, só a foto entra", async ({
  page,
  request,
}) => {
  const sent = await openEdits(page, request);
  let uploads = 0;
  await page.route("**/api/images/local", async (route) => {
    uploads += 1;
    await route.fulfill({ json: { asset: "assets/usuario/anexo.jpg" } });
  });
  const png = Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==",
    "base64",
  );
  const slide = page.getByRole("article", {
    name: "Editar slide 3",
    exact: true,
  });
  const field = slide.getByLabel("Edição do slide 3", { exact: true });
  const attach = slide.getByLabel("Anexar foto ao pedido do slide 3");
  const send = slide.getByRole("button", { name: "Enviar", exact: true });
  const confirm = slide.getByRole("group", {
    name: "Confirmar edição do slide 3",
  });

  await attach.setInputFiles({
    name: "feira.png",
    mimeType: "image/png",
    buffer: png,
  });
  await expect(slide.getByText("Foto anexada: feira.png")).toBeVisible();
  await field.fill("sobe"); // com anexo, o texto vai sempre para a IA
  await send.click();
  await expect(confirm).toContainText(
    "Refazer o slide 3 com a IA e colocar a foto anexada: “Sobe”?",
  );
  expect(uploads).toBe(0); // nada é enviado antes da confirmação
  await confirm.getByRole("button", { name: "Confirmar" }).click();
  await expect
    .poll(() => sent.at(-1))
    .toEqual({
      acao: "refazer",
      slide: 3,
      instrucao: "Sobe",
      foto_arquivo: "assets/usuario/anexo.jpg",
    });
  await expect(slide.getByText("Foto anexada: feira.png")).toHaveCount(0);

  await attach.setInputFiles({
    name: "feira.png",
    mimeType: "image/png",
    buffer: png,
  });
  await send.click(); // sem texto: só a foto
  await expect(confirm).toContainText("Colocar a foto anexada no slide 3?");
  await confirm.getByRole("button", { name: "Confirmar" }).click();
  await expect
    .poll(() => sent.at(-1))
    .toEqual({
      acao: "ajustar",
      slide: 3,
      foto_arquivo: "assets/usuario/anexo.jpg",
    });

  // Sem anexo, o refazer continua igual: sem foto_arquivo.
  await field.fill("deixe mais curto");
  await send.click();
  await confirm.getByRole("button", { name: "Confirmar" }).click();
  await expect
    .poll(() => sent.at(-1))
    .toEqual({
      acao: "refazer",
      slide: 3,
      instrucao: "Deixe mais curto",
    });
  expect(uploads).toBe(2);
});

test("caixa única por slide, falando: mostra o que entendeu e só aplica depois de confirmar", async ({
  page,
  request,
}) => {
  await fakeSpeech(page, [
    "apaga este slide",
    "move para a posição 2",
    "o título é Vendas do semestre",
    "deixa mais curto",
    "move para a posição 30",
    "usa um documento",
  ]);
  const sent = await openEdits(page, request);
  await expect(page.getByText("enviam o áudio ao serviço")).toBeVisible();
  const slide = page.getByRole("article", {
    name: "Editar slide 3",
    exact: true,
  });
  const speak = slide.getByRole("button", {
    name: "Falar a edição do slide 3",
  });
  const field = slide.getByLabel("Edição do slide 3", { exact: true });
  const confirm = slide.getByRole("group", {
    name: "Confirmar edição do slide 3",
  });
  // O botão separado de voz e o botão "Refazer este slide" saíram: há uma caixa só.
  await expect(
    page.getByRole("button", { name: /Falar uma edição/ }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Refazer este slide" }),
  ).toHaveCount(0);

  await speak.click();
  await expect(confirm).toContainText("Excluir o slide 3?");
  await expect(field).toHaveValue("Apaga este slide");
  expect(
    await page.evaluate(() => (window as unknown as { __lang: string }).__lang),
  ).toBe("pt-BR");
  expect(sent).toHaveLength(0); // nada é aplicado sem o clique
  await confirm.getByRole("button", { name: "Cancelar" }).click();
  await expect(confirm).toHaveCount(0);
  expect(sent).toHaveLength(0);

  await speak.click(); // a fala nova substitui o pedido cancelado
  await expect(confirm).toContainText("Mover o slide 3 para a posição 2?");
  await confirm.getByRole("button", { name: "Confirmar" }).click();
  await expect
    .poll(() => sent.at(-1))
    .toEqual({ acao: "ajustar", slide: 3, mover_para: 2 });
  await expect(field).toHaveValue("");

  await speak.click();
  await expect(confirm).toContainText(
    "Trocar o título do slide 3 para “Vendas do semestre”?",
  );
  await confirm.getByRole("button", { name: "Confirmar" }).click();
  await expect
    .poll(() => sent.at(-1))
    .toEqual({ acao: "ajustar", slide: 3, titulo: "Vendas do semestre" });

  await speak.click();
  await expect(confirm).toContainText(
    "Refazer o slide 3 com a IA: “Deixa mais curto”?",
  );
  await confirm.getByRole("button", { name: "Confirmar" }).click();
  await expect
    .poll(() => sent.at(-1))
    .toEqual({ acao: "refazer", slide: 3, instrucao: "Deixa mais curto" });

  await speak.click();
  await expect(confirm).toContainText("não existe a posição 30");
  // O erro aparece em vermelho, como os outros erros do painel.
  await expect(confirm.getByRole("alert")).toHaveCSS(
    "color",
    "rgb(161, 33, 33)",
  );
  await expect(confirm.getByRole("button", { name: "Confirmar" })).toHaveCount(
    0,
  );
  await confirm.getByRole("button", { name: "Fechar" }).click();

  await speak.click();
  await expect(confirm).toContainText(
    "Escolher um documento para usar no slide 3?",
  );
  const chooser = page.waitForEvent("filechooser");
  await confirm.getByRole("button", { name: "Confirmar" }).click();
  await chooser; // o seletor de documento deste slide abre
  expect(sent).toHaveLength(3);
});

test("caixa única por slide, escrevendo: comando conhecido não usa IA; o resto vai para a IA, com a mesma confirmação", async ({
  page,
  request,
}) => {
  const sent = await openEdits(page, request);
  const slide = page.getByRole("article", {
    name: "Editar slide 3",
    exact: true,
  });
  const field = slide.getByLabel("Edição do slide 3", { exact: true });
  const send = slide.getByRole("button", { name: "Enviar", exact: true });
  const confirm = slide.getByRole("group", {
    name: "Confirmar edição do slide 3",
  });
  await expect(send).toBeDisabled();

  await field.fill("sobe");
  await send.click();
  await expect(confirm).toContainText("Pedido: “sobe”");
  await expect(confirm).toContainText("Mover o slide 3 para a posição 2?");
  expect(sent).toHaveLength(0);
  await confirm.getByRole("button", { name: "Confirmar" }).click();
  await expect
    .poll(() => sent.at(-1))
    .toEqual({ acao: "ajustar", slide: 3, mover_para: 2 });

  await field.fill("use um exemplo do dia a dia");
  await field.press("Enter");
  await expect(confirm).toContainText(
    "Refazer o slide 3 com a IA: “Use um exemplo do dia a dia”?",
  );
  await confirm.getByRole("button", { name: "Cancelar" }).click();
  await expect(field).toHaveValue("use um exemplo do dia a dia"); // cancelar deixa o texto para corrigir
  expect(sent).toHaveLength(1);
  await send.click();
  await confirm.getByRole("button", { name: "Confirmar" }).click();
  await expect
    .poll(() => sent.at(-1))
    .toEqual({
      acao: "refazer",
      slide: 3,
      instrucao: "Use um exemplo do dia a dia",
    });
  await expect(field).toHaveValue("");

  // Texto que parece comando, mas era um pedido para a IA: a confirmação oferece "Pedir à IA".
  await field.fill("troca o título por outro");
  await send.click();
  await expect(confirm).toContainText(
    "Trocar o título do slide 3 para “Outro”?",
  );
  await confirm.getByRole("button", { name: "Pedir à IA" }).click();
  await expect
    .poll(() => sent.at(-1))
    .toEqual({
      acao: "refazer",
      slide: 3,
      instrucao: "troca o título por outro",
    });

  // "algo mais curto" não é o texto do título: o pedido já vai para a IA (teste real de 09/12/2026).
  await field.fill("muda o título para algo mais curto");
  await send.click();
  await expect(confirm).toContainText(
    "Refazer o slide 3 com a IA: “Muda o título para algo mais curto”?",
  );
  await confirm.getByRole("button", { name: "Cancelar" }).click();

  // Frases naturais de visitante viram comando, sem IA.
  await field.fill("pode apagar esse slide");
  await send.click();
  await expect(confirm).toContainText("Excluir o slide 3?");
  await confirm.getByRole("button", { name: "Cancelar" }).click();

  // "no slide N ...": na caixa do slide N é o comando; na caixa de outro slide, nada vai para a IA.
  await field.fill("no slide 3 o título é Nossa horta");
  await send.click();
  await expect(confirm).toContainText(
    "Trocar o título do slide 3 para “Nossa horta”?",
  );
  await confirm.getByRole("button", { name: "Cancelar" }).click();
  const before = sent.length;
  await field.fill("no slide 2 sobe");
  await send.click();
  await expect(confirm).toContainText("Use a caixa do slide 2.");
  await expect(confirm.getByRole("button", { name: "Confirmar" })).toHaveCount(
    0,
  );
  expect(sent).toHaveLength(before);
});

test("navegador sem reconhecimento de fala: os botões de voz não aparecem", async ({
  page,
  request,
}) => {
  await page.addInitScript(() => {
    delete (window as unknown as Record<string, unknown>).SpeechRecognition;
    delete (window as unknown as Record<string, unknown>)
      .webkitSpeechRecognition;
  });
  await openEdits(page, request);
  await expect(
    page.getByRole("article", { name: "Editar slide 3", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: /Falar a edição/ }),
  ).toHaveCount(0);
  await expect(page.getByText("enviam o áudio ao serviço")).toHaveCount(0);
  // Sem voz, a caixa de edição continua lá para escrever.
  await expect(
    page.getByLabel("Edição do slide 3", { exact: true }),
  ).toBeVisible();
});
