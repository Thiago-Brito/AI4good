import { request } from "./api";

/** Tipos que o seletor oferece ao usar um documento num slide (vazio = automático: o tipo sai do pedido). */
export const DOCUMENT_KINDS: [string, string][] = [
  ["topicos", "tópicos"],
  ["numeros", "números"],
  ["grafico", "gráfico"],
  ["comparacao", "comparação"],
  ["etapas", "etapas"],
  ["linha_do_tempo", "linha do tempo"],
];

/** Envia o documento, aplica a edição "documento" no slide e apaga o envio (os fatos usados ficam no trabalho). */
export async function editWithDocument(
  file: File,
  edit: (payload: Record<string, unknown>) => Promise<void>,
  options: { slide: number; instrucao: string; tipo: string; inserir: boolean },
) {
  const limit = /\.docx$/i.test(file.name) ? 5 : 2;
  if (file.size > limit * 1024 * 1024)
    throw new Error(`${file.name}: limite de ${limit} MiB.`);
  const base64 = await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("Não consegui ler o arquivo."));
    reader.onload = () => resolve(String(reader.result).split(",")[1] ?? "");
    reader.readAsDataURL(file);
  });
  const { id } = await request<{ id: string }>("documents", {
    name: file.name,
    data_base64: base64,
  });
  try {
    await edit({
      acao: "documento",
      slide: options.slide,
      documento: id,
      instrucao: options.instrucao.trim(),
      ...(options.tipo ? { tipo: options.tipo } : {}),
      inserir: options.inserir,
    });
  } finally {
    await fetch(`/api/documents/${id}`, { method: "DELETE" }).catch(() => {});
  }
}
