import { useRef, useState } from "react";
import type { Deck, Slide } from "./types";
import { Preview } from "./Preview";
import { uploadOwnPhoto } from "./photo";
import { DOCUMENT_KINDS, editWithDocument } from "./documentEdit";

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
}: {
  number: number;
  disabled: boolean;
  edit: (payload: Record<string, unknown>) => Promise<void>;
}) {
  const [instruction, setInstruction] = useState("");
  const [kind, setKind] = useState("");
  const [error, setError] = useState("");
  const insert = useRef(false);
  const input = useRef<HTMLInputElement>(null);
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
          }).catch((x) => setError(x instanceof Error ? x.message : String(x)));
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

function SlideEdit({
  deck,
  slide,
  disabled,
  edit,
}: {
  deck: Deck;
  slide: Slide;
  disabled: boolean;
  edit: (payload: Record<string, unknown>) => Promise<void>;
}) {
  const [instruction, setInstruction] = useState("");
  const [photo, setPhoto] = useState("");
  const [photoError, setPhotoError] = useState("");
  const number = slide.number;
  return (
    <article aria-label={`Editar slide ${number}`}>
      <h4>Slide {number}</h4>
      <Preview
        deck={deck}
        slide={slide}
        selected=""
        diagnostics={[]}
        onSelect={() => {}}
      />
      <label>
        Instrução para o slide {number}
        <input
          value={instruction}
          disabled={disabled}
          maxLength={2000}
          onChange={(e) => setInstruction(e.target.value)}
        />
      </label>
      <button
        disabled={disabled || !instruction.trim()}
        onClick={() =>
          void edit({ acao: "refazer", slide: number, instrucao: instruction })
        }
      >
        Refazer este slide
      </button>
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
      <DocumentEdit number={number} disabled={disabled} edit={edit} />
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
  edit,
}: {
  deck: Deck;
  disabled: boolean;
  canUndo: boolean;
  edit: (payload: Record<string, unknown>) => Promise<void>;
}) {
  return (
    <section aria-label="Revisões da apresentação">
      <h3>Editar apresentação</h3>
      <button
        disabled={disabled || !canUndo}
        onClick={() => void edit({ acao: "desfazer" })}
      >
        Desfazer a última edição
      </button>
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
        {deck.slides.map((slide) => (
          <SlideEdit
            key={slide.number}
            deck={deck}
            slide={slide}
            disabled={disabled}
            edit={edit}
          />
        ))}
        <NewPhotoSlide disabled={disabled} edit={edit} />
      </div>
    </section>
  );
}
