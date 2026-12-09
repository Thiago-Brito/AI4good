import { useRef, useState } from "react";
import type { Deck, Slide } from "./types";
import { Preview } from "./Preview";
import { uploadOwnPhoto } from "./photo";
import { DOCUMENT_KINDS, editWithDocument } from "./documentEdit";
import { VoiceButton, VOICE_NOTICE, speechRecognition } from "./VoiceButton";
import {
  parseEditRequest,
  planVoiceAction,
  type VoiceAction,
} from "./voiceCommands";

const appendSpoken = (current: string, spoken: string, max: number) =>
  (current.trim() ? `${current.trim()} ${spoken}` : spoken).slice(0, max);

/** Envia a foto escolhida e aplica a edição; erros de envio aparecem como os erros de edição. */
async function withPhoto(
  file: File | undefined,
  edit: (payload: Record<string, unknown>) => Promise<void>,
  payload: Record<string, unknown>,
  fail: (message: string) => void,
) {
  if (!file) return;
  try {
    fail("");
    await edit({ ...payload, foto_arquivo: await uploadOwnPhoto(file) });
  } catch (e) {
    fail(e instanceof Error ? e.message : String(e));
  }
}

/** Usar um documento neste slide: o tipo sai do pedido ("faça um gráfico", "compare", "resuma em tópicos") ou do
 * seletor; gráfico de tabela (CSV, tabela do documento) é montado sem IA. Igual ao botão do celular. */
function DocumentEdit({
  number,
  disabled,
  edit,
  input,
}: {
  number: number;
  disabled: boolean;
  edit: (payload: Record<string, unknown>) => Promise<void>;
  /** Seletor de arquivo do documento; o comando de voz "usa um documento" também o abre. */
  input: React.RefObject<HTMLInputElement | null>;
}) {
  const [instruction, setInstruction] = useState("");
  const [kind, setKind] = useState("");
  const [error, setError] = useState("");
  const insert = useRef(false);
  const choose = (inserting: boolean) => {
    insert.current = inserting;
    input.current?.click();
  };
  return (
    <fieldset className="document-edit" disabled={disabled}>
      <legend>Usar documento no slide {number}</legend>
      <label>
        O que fazer com o documento no slide {number}
        <input
          value={instruction}
          maxLength={300}
          placeholder="Ex.: resuma em tópicos; faça um gráfico das vendas"
          onChange={(e) => setInstruction(e.target.value)}
        />
      </label>
      <VoiceButton
        label={`Ditar o pedido do documento do slide ${number}`}
        onText={(t) => setInstruction((c) => appendSpoken(c, t, 300))}
      />
      <label>
        Tipo do slide
        <select
          aria-label={`Tipo do slide ${number} com o documento`}
          value={kind}
          onChange={(e) => setKind(e.target.value)}
        >
          <option value="">automático</option>
          {DOCUMENT_KINDS.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <input
        ref={input}
        type="file"
        hidden
        accept=".txt,.md,.csv,.pdf,.docx"
        aria-label={`Documento para o slide ${number}`}
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = "";
          if (!file) return;
          setError("");
          editWithDocument(file, edit, {
            slide: number,
            instrucao: instruction,
            tipo: kind,
            inserir: insert.current,
          })
            .finally(() => {
              insert.current = false;
            })
            .catch((x) => setError(x instanceof Error ? x.message : String(x)));
        }}
      />
      <button onClick={() => choose(false)}>
        Usar documento: substituir este slide
      </button>
      <button onClick={() => choose(true)}>
        Usar documento: inserir depois
      </button>
      <small>
        PDF, DOCX, TXT, MD ou CSV. No automático o tipo sai do pedido (sem
        pedido de tipo, fica o atual). Gráfico de tabela é montado sem IA.
      </small>
      {error && <p role="alert">{error}</p>}
    </fieldset>
  );
}

/** Versões de um slide guardadas pelo servidor (slide_versions.py): até 10, da mais antiga à mais nova. */
export type SlideVersions = {
  items: { alto: string; ir: Slide }[];
  current: number;
};

/** Carrossel de versões do slide (etapa 6 da feira): as setas mostram a prévia de cada versão e "Usar esta versão"
 * põe em uso a que está na tela, sem apagar as outras. Igual ao carrossel do celular (lá, deslizando). */
function VersionCarousel({
  deck,
  slide,
  versions,
  disabled,
  edit,
}: {
  deck: Deck;
  slide: Slide;
  versions: SlideVersions;
  disabled: boolean;
  edit: (payload: Record<string, unknown>) => Promise<void>;
}) {
  const [shown, setShown] = useState(versions.current);
  const total = versions.items.length;
  const number = slide.number;
  // A versão em uso mostra o slide como está agora (número e estilo atuais).
  const preview =
    shown === versions.current
      ? slide
      : { ...versions.items[shown].ir, number };
  return (
    <div
      className="version-carousel"
      role="group"
      aria-label={`Versões do slide ${number}`}
    >
      <Preview
        deck={deck}
        slide={preview}
        selected=""
        diagnostics={[]}
        onSelect={() => {}}
      />
      <div className="version-carousel-bar">
        <button
          type="button"
          aria-label={`Versão anterior do slide ${number}`}
          disabled={shown === 0}
          onClick={() => setShown(shown - 1)}
        >
          ‹
        </button>
        <small aria-label={`Versão do slide ${number}`} aria-live="polite">
          Versão {shown + 1} de {total}
          {shown === versions.current ? " · em uso" : ""}
        </small>
        <button
          type="button"
          aria-label={`Próxima versão do slide ${number}`}
          disabled={shown === total - 1}
          onClick={() => setShown(shown + 1)}
        >
          ›
        </button>
        <button
          type="button"
          disabled={disabled || shown === versions.current}
          onClick={() =>
            void edit({ acao: "usar_versao", slide: number, versao: shown + 1 })
          }
        >
          Usar esta versão
        </button>
      </div>
    </div>
  );
}

function SlideEdit({
  deck,
  slide,
  versions,
  disabled,
  edit,
}: {
  deck: Deck;
  slide: Slide;
  versions?: SlideVersions | null;
  disabled: boolean;
  edit: (payload: Record<string, unknown>) => Promise<void>;
}) {
  const [request, setRequest] = useState("");
  const [photo, setPhoto] = useState("");
  const [photoError, setPhotoError] = useState("");
  const number = slide.number;
  const photoInput = useRef<HTMLInputElement>(null);
  const documentInput = useRef<HTMLInputElement>(null);
  // Caixa única de edição deste slide (etapa 6 da feira): o pedido escrito ou falado passa primeiro por
  // voiceCommands.ts (comandos sem IA, o mesmo arquivo do celular); o que não é comando vai para a IA.
  // Nada é aplicado sem o clique em Confirmar.
  const [asked, setAsked] = useState<{
    text: string;
    action?: VoiceAction;
    question?: string;
    target?: number;
    problem?: string;
  } | null>(null);
  // Foto anexada ao pedido (etapa 6): o texto vai para a IA e a foto entra no slide refeito.
  const [attached, setAttached] = useState<File | null>(null);
  const submit = (text: string) => {
    const action = parseEditRequest(text, !!attached);
    if (!action) return;
    const plan = planVoiceAction(action, number - 1, deck.slides.length);
    setAsked(
      plan.ok
        ? { text, action, question: plan.question, target: plan.target }
        : { text, problem: plan.message },
    );
  };
  /** `ai`: o usuário preferiu mandar o texto para a IA em vez do comando entendido ("muda o título para algo mais curto"). */
  const apply = (ai = false) => {
    const action: VoiceAction | undefined =
      ai && asked ? { type: "redo", instruction: asked.text } : asked?.action;
    const target = asked?.target;
    setAsked(null);
    if (!action) return;
    const file = attached;
    setRequest("");
    setAttached(null);
    if (action.type === "delete") void edit({ acao: "excluir", slide: number });
    else if (action.type === "move")
      void edit({ acao: "ajustar", slide: number, mover_para: target! + 1 });
    else if (action.type === "text")
      void edit({
        acao: "ajustar",
        slide: number,
        [action.field === "title" ? "titulo" : "subtitulo"]: action.value,
      });
    else if (action.type === "photo") {
      if (action.origin !== "attached") photoInput.current?.click();
      else if (file)
        void withPhoto(
          file,
          edit,
          { acao: "ajustar", slide: number },
          setPhotoError,
        );
    } else if (action.type === "photo_search")
      void edit({ acao: "ajustar", slide: number, foto_buscar: action.query });
    else if (action.type === "photo_remove")
      void edit({ acao: "sem_foto", slide: number });
    else if (action.type === "document") documentInput.current?.click();
    else if (action.photo && file)
      // A foto é enviada e a edição "refazer" leva `foto_arquivo`: a IA refaz e a foto entra no slide.
      void withPhoto(
        file,
        edit,
        { acao: "refazer", slide: number, instrucao: action.instruction },
        setPhotoError,
      );
    else
      void edit({
        acao: "refazer",
        slide: number,
        instrucao: action.instruction,
      });
  };
  return (
    <article aria-label={`Editar slide ${number}`}>
      <h4>Slide {number}</h4>
      {versions && versions.items.length > 1 ? (
        <VersionCarousel
          key={`${versions.items.length}-${versions.current}`}
          deck={deck}
          slide={slide}
          versions={versions}
          disabled={disabled}
          edit={edit}
        />
      ) : (
        <Preview
          deck={deck}
          slide={slide}
          selected=""
          diagnostics={[]}
          onSelect={() => {}}
        />
      )}
      <form
        className="edit-box"
        onSubmit={(e) => {
          e.preventDefault();
          submit(request);
        }}
      >
        <label>
          Edição do slide {number}
          <input
            value={request}
            disabled={disabled}
            maxLength={2000}
            placeholder="Escreva ou fale: “deixe mais curto”, “o título é…”, “sobe”"
            onChange={(e) => setRequest(e.target.value)}
          />
        </label>
        <VoiceButton
          label={`Falar a edição do slide ${number}`}
          disabled={disabled}
          onText={(spoken) => {
            // A fala é um pedido inteiro: substitui o que estava no campo e já pede a confirmação.
            setRequest(spoken.slice(0, 2000));
            submit(spoken.slice(0, 2000));
          }}
        />
        <label>
          Anexar foto ao pedido do slide {number}
          <input
            type="file"
            accept="image/*"
            aria-label={`Anexar foto ao pedido do slide ${number}`}
            disabled={disabled}
            onChange={(e) => {
              setAttached(e.target.files?.[0] ?? null);
              e.target.value = "";
            }}
          />
        </label>
        {attached && (
          <small>
            Foto anexada: {attached.name}. A IA refaz o slide com o pedido e a
            foto entra nele; sem texto, só a foto entra.{" "}
            <button
              type="button"
              disabled={disabled}
              onClick={() => setAttached(null)}
            >
              Tirar anexo
            </button>
          </small>
        )}
        <button
          type="submit"
          disabled={disabled || (!request.trim() && !attached)}
        >
          Enviar
        </button>
        <small>
          Comandos como “sobe”, “apaga este slide”, “o título é…” ou “põe uma
          foto” são aplicados sem IA; qualquer outro pedido refaz este slide com
          a IA. Sempre há confirmação.
        </small>
      </form>
      {asked && (
        <div
          className="voice-confirm"
          role="group"
          aria-label={`Confirmar edição do slide ${number}`}
        >
          <small>
            {asked.text.trim()
              ? `Pedido: “${asked.text}”`
              : "Pedido: só a foto anexada"}
          </small>
          {asked.problem ? (
            <p role="alert">{asked.problem}</p>
          ) : (
            <strong>{asked.question}</strong>
          )}
          {asked.action && (
            <button disabled={disabled} onClick={() => apply()}>
              Confirmar
            </button>
          )}
          {asked.action &&
            asked.action.type !== "redo" &&
            asked.text.trim() && (
              <button disabled={disabled} onClick={() => apply(true)}>
                Pedir à IA
              </button>
            )}
          <button onClick={() => setAsked(null)}>
            {asked.action ? "Cancelar" : "Fechar"}
          </button>
        </div>
      )}
      <label>
        Nova foto do slide {number}
        <input
          value={photo}
          disabled={disabled}
          maxLength={200}
          placeholder="Consulta para foto livre"
          onChange={(e) => setPhoto(e.target.value)}
        />
      </label>
      <button
        disabled={disabled || !photo.trim()}
        onClick={() =>
          void edit({ acao: "ajustar", slide: number, foto_buscar: photo })
        }
      >
        Trocar foto
      </button>
      <button
        disabled={disabled}
        onClick={() => void edit({ acao: "sem_foto", slide: number })}
      >
        Remover foto
      </button>
      <label>
        Enviar foto do computador para o slide {number}
        <input
          ref={photoInput}
          type="file"
          accept="image/*"
          aria-label={`Enviar foto do computador para o slide ${number}`}
          disabled={disabled}
          onChange={(e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            void withPhoto(
              file,
              edit,
              { acao: "ajustar", slide: number },
              setPhotoError,
            );
          }}
        />
      </label>
      <small>
        Foto sua, reduzida para até 1600 px. Slide que não é de imagem vira
        slide de imagem, com o título e os itens que couberem.
      </small>
      {photoError && <p role="alert">{photoError}</p>}
      <DocumentEdit
        number={number}
        disabled={disabled}
        edit={edit}
        input={documentInput}
      />
      <button
        disabled={disabled || number === 1}
        onClick={() =>
          void edit({ acao: "ajustar", slide: number, mover_para: number - 1 })
        }
      >
        Mover antes
      </button>
      <button
        disabled={disabled || number === deck.slides.length}
        onClick={() =>
          void edit({ acao: "ajustar", slide: number, mover_para: number + 1 })
        }
      >
        Mover depois
      </button>
      <button
        disabled={disabled || deck.slides.length === 1}
        onClick={() => void edit({ acao: "excluir", slide: number })}
      >
        Excluir slide
      </button>
    </article>
  );
}

/** Slide novo de imagem com uma foto do computador; entra antes da conclusão (ou no fim). */
function NewPhotoSlide({
  disabled,
  edit,
}: {
  disabled: boolean;
  edit: (payload: Record<string, unknown>) => Promise<void>;
}) {
  const [title, setTitle] = useState("");
  const [error, setError] = useState("");
  return (
    <article aria-label="Novo slide com foto">
      <h4>Novo slide com foto</h4>
      <label>
        Título do novo slide
        <input
          value={title}
          disabled={disabled}
          maxLength={60}
          placeholder="Ex.: Nossa equipe no laboratório"
          onChange={(e) => setTitle(e.target.value)}
        />
      </label>
      <label>
        Foto do novo slide
        <input
          type="file"
          accept="image/*"
          aria-label="Foto do novo slide"
          disabled={disabled || !title.trim()}
          onChange={(e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            void withPhoto(
              file,
              edit,
              { acao: "inserir_foto", titulo: title.trim() },
              setError,
            ).then(() => setTitle(""));
          }}
        />
      </label>
      <small>
        O slide entra antes da conclusão; depois use “Mover antes” e “Mover
        depois”.
      </small>
      {error && <p role="alert">{error}</p>}
    </article>
  );
}

export function AltoSlideEdits({
  deck,
  disabled,
  canUndo,
  canRedo,
  version,
  slideVersions,
  edit,
}: {
  /** Versões por slide (`result.versoes_slides`), alinhadas com os slides; null = slide nunca editado. */
  slideVersions?: (SlideVersions | null)[] | null;
  deck: Deck;
  disabled: boolean;
  canUndo: boolean;
  /** Há versão desfeita para avançar (uma edição nova depois de desfazer descarta esse ramo). */
  canRedo: boolean;
  /** "Versão 3 de 5": o servidor guarda até 30 estados junto da apresentação. */
  version: string;
  edit: (payload: Record<string, unknown>) => Promise<void>;
}) {
  return (
    <section aria-label="Revisões da apresentação">
      <h3>Editar apresentação</h3>
      {speechRecognition() && <small>{VOICE_NOTICE}</small>}
      <button
        disabled={disabled || !canUndo}
        onClick={() => void edit({ acao: "desfazer" })}
      >
        ↶ Desfazer
      </button>
      <button
        disabled={disabled || !canRedo}
        onClick={() => void edit({ acao: "avancar" })}
      >
        ↷ Refazer
      </button>
      <small aria-label="Versão da apresentação">{version}</small>
      <label>
        Trocar estilo
        <select
          aria-label="Trocar estilo"
          disabled={disabled}
          defaultValue=""
          onChange={(e) => {
            if (e.target.value)
              void edit({ acao: "ajustar", tema: e.target.value });
            e.target.value = "";
          }}
        >
          <option value="">Escolher…</option>
          {[
            "auto",
            "claro",
            "escuro",
            "editorial",
            "vibrante",
            "natural",
            "noturno",
          ].map((theme) => (
            <option key={theme}>{theme}</option>
          ))}
        </select>
      </label>
      <div className="alto-slide-edits">
        {deck.slides.map((slide, index) => (
          <SlideEdit
            key={slide.number}
            deck={deck}
            slide={slide}
            versions={slideVersions?.[index]}
            disabled={disabled}
            edit={edit}
          />
        ))}
        <NewPhotoSlide disabled={disabled} edit={edit} />
      </div>
    </section>
  );
}
