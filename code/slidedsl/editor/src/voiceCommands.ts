// Pedido de edição de UM slide, escrito ou falado → ação de edição, sem IA (plano da feira, etapas 2b e 6).
// Cada slide tem uma caixa só de edição: o texto enviado passa primeiro por aqui. Se for um comando conhecido
// (excluir, mover, título, foto, documento), é aplicado sem IA; qualquer outra frase vira "refazer com a IA".
// O pedido vale só para o slide da caixa usada; não é preciso dizer o número do slide.
// Este arquivo é o mesmo no app (mobile/app/src/pipeline/voiceCommands.ts) e no editor do PC
// (editor/src/voiceCommands.ts): tests/test_feira_voz.py confere que os dois são iguais, byte a byte.
// Casos: mobile/app/test/fixtures/feira_voz.json. A tela sempre mostra o que foi entendido e pede confirmação.

export type VoiceMove = "up" | "down" | "first" | "last" | number;
type VoiceCommand =
  | { type: "delete" }
  | { type: "move"; to: VoiceMove }
  | { type: "text"; field: "title" | "subtitle"; value: string }
  // "attached": a foto já anexada à caixa de edição (etapa 6), sem abrir a galeria.
  | { type: "photo"; origin: "gallery" | "camera" | "attached" }
  | { type: "photo_search"; query: string }
  | { type: "photo_remove" }
  | { type: "document" }
  // `photo`: a foto anexada entra no slide depois de a IA refazê-lo.
  | { type: "redo"; instruction: string; photo?: boolean };
/** `slide`: o pedido começou por "no slide N ..." (N a partir de 1). Só vale na caixa do slide N: em outra caixa,
 * planVoiceAction recusa com "Use a caixa do slide N." em vez de mandar a frase para a IA. */
export type VoiceAction = VoiceCommand & { slide?: number };

/** Minúsculas sem acento, um caractere por caractere do original (os índices valem nos dois textos). */
function plain(text: string): string {
  let out = "";
  for (const ch of text) {
    const base = ch.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
    out += base.length === ch.length ? base : ch.toLowerCase();
  }
  return out;
}

const NUMBERS: Record<string, number> = {
  um: 1,
  uma: 1,
  primeiro: 1,
  primeira: 1,
  dois: 2,
  duas: 2,
  segundo: 2,
  segunda: 2,
  tres: 3,
  terceiro: 3,
  terceira: 3,
  quatro: 4,
  quarto: 4,
  quarta: 4,
  cinco: 5,
  quinto: 5,
  quinta: 5,
  seis: 6,
  sexto: 6,
  sexta: 6,
  sete: 7,
  setimo: 7,
  setima: 7,
  oito: 8,
  oitavo: 8,
  oitava: 8,
  nove: 9,
  nono: 9,
  nona: 9,
  dez: 10,
  decimo: 10,
  decima: 10,
};
const NUMBER = `(\\d{1,2}|${Object.keys(NUMBERS).join("|")})`;

function toNumber(word: string): number {
  return /^\d+$/.test(word) ? Number(word) : (NUMBERS[word] ?? 0);
}

/** Texto ditado para um campo: sem aspas e ponto final, com a primeira letra maiúscula. */
function spokenValue(text: string): string {
  const t = text
    .trim()
    .replace(/^["“”'«]+|["“”'»]+$/g, "")
    .replace(/\s+/g, " ")
    .replace(/[.]$/, "")
    .trim();
  return t ? t[0].toUpperCase() + t.slice(1) : "";
}

const PUT =
  "(?:poe|ponha|por|coloca|coloque|colocar|bota|bote|botar|adiciona|adicione|adicionar|insere|insira|inserir|usa|use|usar|escolhe|escolha|escolher|quero|troca|troque|trocar|muda|mude|mudar)";
const MOVE =
  "(?:move|mova|mover|coloca|coloque|colocar|poe|ponha|por|bota|bote|passa|passe|passar|leva|leve|levar|manda|mande|mandar|joga|jogue)";
const THIS = "(?: (?:este|esse|esta|essa|isso|isto|o|a))?(?: slide)?";
const OWN =
  /^(?:minha|meu|galeria|celular|computador|aparelho|arquivo|camera|pc)\b/;

/** Pedido de cortesia no começo ("pode apagar esse slide", "eu quero que ...", "dá pra subir"): sai antes de procurar o comando. */
const POLITE =
  /^(?:por favor,? |pode |voce pode |da (?:pra|para) |eu |quero que(?: voce)? |quero |gostaria (?:de|que) )/;
/** "no slide 3 sobe", "slide 2: o título é ...": o número e o resto do pedido. */
const ON_SLIDE = new RegExp(
  `^(?:(?:no|para o|pro) )?slide (?:numero )?${NUMBER}[,:]? (.+)$`,
);
/** "muda o título para algo mais curto", "... para um título melhor": não é o texto do título, é um pedido à IA. */
const VAGUE =
  /^(?:(?:algo|mais|menos)\b|(?:um|uma|outro|outra)\b.*\b(?:titulo|nome|mais|menos|melhor|menor|maior|curt[oa]|chamativ[oa]|criativ[oa]|simples|diferente|coisa|pouco)\b)/;
/** "título X" e "bota o título X" não têm "é/para" antes do texto: frases sobre o título ("título está errado") não são o texto dele. */
const NOT_A_TITLE =
  /^(?:esta|ficou|ta|errado|ruim|grande|pequeno|longo|curto|em|no|na|de|do|da|com|sem|novo|nova|melhor|maior|menor|precisa|deve|nao|tem|que)\b/;

function normalized(spoken: string): string {
  return spoken
    .trim()
    .replace(/\s+/g, " ")
    .replace(/[.!?]+$/, "")
    .trim();
}

function redo(
  original: string,
  extra: { photo?: boolean; slide?: number } = {},
): VoiceAction {
  return {
    type: "redo",
    instruction: original[0].toUpperCase() + original.slice(1),
    ...extra,
  };
}

/** "no slide N <pedido>" → [N, pedido]; sem esse começo, null. */
function onSlide(original: string): [number, string] | null {
  const m = plain(original).match(ON_SLIDE);
  const slide = m ? toNumber(m[1]) : 0;
  return m && slide >= 1
    ? [slide, original.slice(original.length - m[2].length).trim()]
    : null;
}

/** Interpreta o pedido (escrito ou falado). Frase vazia → null. O que não é um comando conhecido vira "refazer com a IA" com a frase. */
export function parseVoiceCommand(spoken: string): VoiceAction | null {
  const original = normalized(spoken);
  if (!original) return null;
  // "no slide 3 sobe": o comando é o resto da frase e o número fica na ação (planVoiceAction confere a caixa).
  const other = onSlide(original);
  if (other) {
    const inner = parseVoiceCommand(other[1]);
    if (inner) return { ...inner, slide: other[0] };
  }
  // Procura o comando na frase inteira e, se não achar, sem a cortesia do começo ("pode", "eu quero que", "dá pra").
  let rest = original.replace(/,? por favor$/i, "").trim();
  for (let k = 0; rest && k < 4; k++) {
    const found = knownCommand(rest);
    if (found === "ai") break;
    if (found) return found;
    const polite = plain(rest).match(POLITE);
    if (!polite) break;
    rest = rest.slice(polite[0].length);
  }
  // Qualquer outra frase: refazer este slide com a IA ("deixa mais curto", "transforma em gráfico").
  return redo(original);
}

/** Comando conhecido (sem IA) ou null. "ai": a frase parece comando, mas pede um texto que só a IA escreve. */
function knownCommand(original: string): VoiceAction | "ai" | null {
  const text = plain(original);
  let m: RegExpMatchArray | null;

  // Texto de um campo: "o título é ...", "muda o título para ...", "o título deveria ser ...", "muda o nome do slide para ...".
  m =
    text.match(
      /^(?:(?:muda|mude|mudar|troca|troque|trocar|altera|altere|alterar|edita|edite|editar|coloca|coloque|poe|ponha|bota|bote) )?(?:o )?(titulo|subtitulo|nome(?= (?:deste|desse|do) slide)) (?:deste slide |desse slide |do slide )?(?:(?:e|para|pra|por|vira|fica|sera|como|deveria ser|devia ser|deve ser|tem que ser|vai ser) |: ?)(.+)$/,
    ) ?? text.match(/^(titulo|subtitulo) ?: ?(.+)$/);
  // Sem "é/para": "título Horta da turma", "bota o título Horta da turma".
  const bare = m
    ? null
    : (text.match(/^(titulo|subtitulo) (.+)$/) ??
      text.match(
        /^(?:bota|bote|botar|coloca|coloque|colocar|poe|ponha|usa|use|usar) (?:o |como )?(titulo|subtitulo) (.+)$/,
      ));
  if (bare && !NOT_A_TITLE.test(bare[2])) m = bare;
  if (m) {
    if (VAGUE.test(m[2])) return "ai";
    const value = spokenValue(original.slice(original.length - m[2].length));
    if (value)
      return {
        type: "text",
        field: m[1] === "subtitulo" ? "subtitle" : "title",
        value,
      };
  }

  // Foto da internet: "busca uma foto de ...".
  m = text.match(
    /^(?:busca|busque|buscar|procura|procure|procurar|pesquisa|pesquise|pesquisar|acha|ache|achar) (?:uma |outra |a )?(?:foto|imagem)(?: na internet)? (?:de |do |da |dos |das |sobre |com )(.+)$/,
  );
  if (m)
    return {
      type: "photo_search",
      query: original.slice(original.length - m[1].length).trim(),
    };

  // Tirar a foto do slide: "tira a foto", "remove a imagem", "sem foto".
  if (
    /^(?:(?:tira|tire|tirar|remove|remova|remover|apaga|apague|apagar|exclui|exclua|excluir) (?:a |essa |esta )(?:foto|imagem)(?: daqui| deste slide| desse slide| do slide)?|sem (?:foto|imagem))$/.test(
      text,
    )
  )
    return { type: "photo_remove" };

  // Foto do aparelho: "põe uma foto", "tira uma foto" (câmera), "foto da galeria".
  if (
    /^(?:tira|tire|tirar|bate|bata|bater) (?:uma |outra )(?:foto|imagem)\b/.test(
      text,
    ) ||
    /^(?:(?:abre|abra|abrir|usa|use|usar) a )?camera$/.test(text)
  )
    return { type: "photo", origin: "camera" };
  m = text.match(
    new RegExp(
      `^${PUT} (?:uma |outra |a |minha |uma nova )?(?:foto|imagem)(?: minha| nossa)?(?: (?:de|do|da|dos|das|sobre|com) (.+))?(?: (?:aqui|neste slide|nesse slide|no slide))?$`,
    ),
  );
  if (m) {
    const about = (m[1] ?? "").replace(
      / (?:aqui|neste slide|nesse slide|no slide)$/,
      "",
    );
    if (about && !OWN.test(about.replace(/^(?:a |o )/, "")))
      return {
        type: "photo_search",
        query: original
          .slice(original.length - (m[1] ?? "").length)
          .replace(/ (?:aqui|neste slide|nesse slide|no slide)$/i, "")
          .trim(),
      };
    return { type: "photo", origin: "gallery" };
  }
  if (
    /^(?:foto|imagem) (?:da galeria|do celular|do computador|do aparelho|minha)$/.test(
      text,
    )
  )
    return { type: "photo", origin: "gallery" };

  // Documento: "usa um documento", "abre um arquivo", "usa uma planilha".
  if (
    new RegExp(
      `^(?:${PUT}|abre|abra|abrir|anexa|anexe|anexar|le|leia|ler) (?:um |uma |o |a |outro |outra |meu |minha )?(?:documento|arquivo|pdf|planilha|csv)\\b`,
    ).test(text)
  )
    return { type: "document" };

  // Excluir: "apaga este slide", "exclui", "remove o slide", "apaga isso", "remove esse", "tira esse slide daqui".
  // Pedido sobre um item ("exclui o segundo item", "tira o último tópico") não casa: vai para a IA.
  if (
    new RegExp(
      `^(?:(?:apaga|apague|apagar|exclui|exclua|excluir|deleta|delete|deletar)${THIS}|(?:remove|remova|remover|tira|tire|tirar|some com|elimina|elimine|eliminar) (?:(?:este |esse |esta |essa |o )?slide|este|esse|isso|isto))(?: daqui| dai)?$`,
    ).test(text)
  )
    return { type: "delete" };

  // Mover: "sobe", "desce", "move para a posição 2", "coloca no começo", "coloca no fim", "esse slide vai pro final".
  const moving = `^(?:${MOVE}${THIS} |(?:este|esse) slide(?: (?:vai|va|fica|fique|vem))? )?`;
  if (
    new RegExp(
      `^(?:sobe|suba|subir)${THIS}(?: uma posicao| um)?$|${moving}(?:para|pra) (?:cima|antes|tras)$|^${MOVE}${THIS} antes$`,
    ).test(text)
  )
    return { type: "move", to: "up" };
  if (
    new RegExp(
      `^(?:desce|desca|descer)${THIS}(?: uma posicao| um)?$|${moving}(?:para|pra) (?:baixo|depois|frente)$|^${MOVE}${THIS} depois$`,
    ).test(text)
  )
    return { type: "move", to: "down" };
  if (
    new RegExp(
      `${moving}(?:para o|pro|no|ao|para|em) (?:comeco|inicio|primeiro|primeiro lugar)$|^${MOVE}${THIS} (?:em |por )?primeiro$`,
    ).test(text)
  )
    return { type: "move", to: "first" };
  if (
    new RegExp(
      `${moving}(?:para o|pro|no|ao|para|em|por) (?:fim|final|ultimo|ultimo lugar)$`,
    ).test(text)
  )
    return { type: "move", to: "last" };
  m =
    text.match(
      new RegExp(
        `${moving}(?:para a|para o|pra|para|na|no|em) (?:posicao|lugar|numero|slide) (?:numero )?${NUMBER}$`,
      ),
    ) ??
    text.match(
      new RegExp(
        `${moving}(?:para a|para o|pra|para|na|no|em) ${NUMBER}[ªºao]? ?(?:posicao|lugar)$`,
      ),
    ) ??
    text.match(new RegExp(`^(?:posicao|lugar) ${NUMBER}$`));
  if (m && toNumber(m[1]) >= 1) return { type: "move", to: toNumber(m[1]) };
  return null;
}

/** Pedido da caixa de edição. Sem foto anexada, vale parseVoiceCommand. Com foto anexada, o texto vai sempre para a
 * IA e a foto entra no slide refeito; sem texto, só a foto entra no slide (sem IA). */
export function parseEditRequest(
  text: string,
  withPhoto: boolean,
): VoiceAction | null {
  if (!withPhoto) return parseVoiceCommand(text);
  const original = normalized(text);
  if (!original) return { type: "photo", origin: "attached" };
  // "no slide 2 explique a foto": o pedido é o resto e só vale na caixa do slide 2.
  const other = onSlide(original);
  return other
    ? redo(other[1], { photo: true, slide: other[0] })
    : redo(original, { photo: true });
}

export type VoicePlan =
  | { ok: true; question: string; target?: number }
  | { ok: false; message: string };

/** O que mostrar antes de aplicar ("Excluir o slide 3?") e, para mover, o índice de destino (a partir de 0).
 * `index` é o slide da caixa de edição (a partir de 0); `total`, o número de slides. */
export function planVoiceAction(
  action: VoiceAction,
  index: number,
  total: number,
): VoicePlan {
  const n = index + 1;
  // "no slide 4 ..." dito na caixa de outro slide: a IA reescreveria o slide errado. O pedido vale na caixa do slide 4.
  if (action.slide !== undefined && action.slide !== n)
    return {
      ok: false,
      message:
        action.slide > total
          ? `A apresentação tem ${total} slides; não existe o slide ${action.slide}.`
          : `Use a caixa do slide ${action.slide}.`,
    };
  switch (action.type) {
    case "delete":
      return { ok: true, question: `Excluir o slide ${n}?` };
    case "move": {
      const target =
        action.to === "up"
          ? index - 1
          : action.to === "down"
            ? index + 1
            : action.to === "first"
              ? 0
              : action.to === "last"
                ? total - 1
                : action.to - 1;
      if (target < 0 || target >= total)
        return {
          ok: false,
          message:
            typeof action.to === "number"
              ? `A apresentação tem ${total} slides; não existe a posição ${action.to}.`
              : `O slide ${n} já está ${target < 0 ? "no começo" : "no fim"}.`,
        };
      if (target === index)
        return {
          ok: false,
          message: `O slide ${n} já está na posição ${n}.`,
        };
      return {
        ok: true,
        target,
        question: `Mover o slide ${n} para a posição ${target + 1}?`,
      };
    }
    case "text":
      return {
        ok: true,
        question: `Trocar o ${action.field === "title" ? "título" : "subtítulo"} do slide ${n} para “${action.value}”?`,
      };
    case "photo":
      return {
        ok: true,
        question:
          action.origin === "camera"
            ? `Tirar uma foto para o slide ${n}?`
            : action.origin === "attached"
              ? `Colocar a foto anexada no slide ${n}?`
              : `Escolher uma foto para o slide ${n}?`,
      };
    case "photo_search":
      return {
        ok: true,
        question: `Buscar na internet uma foto de “${action.query}” para o slide ${n}?`,
      };
    case "photo_remove":
      return { ok: true, question: `Remover a foto do slide ${n}?` };
    case "document":
      return {
        ok: true,
        question: `Escolher um documento para usar no slide ${n}?`,
      };
    case "redo":
      return {
        ok: true,
        question: action.photo
          ? `Refazer o slide ${n} com a IA e colocar a foto anexada: “${action.instruction}”?`
          : `Refazer o slide ${n} com a IA: “${action.instruction}”?`,
      };
  }
}
