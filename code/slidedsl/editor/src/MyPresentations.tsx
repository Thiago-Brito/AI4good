import { useEffect, useState } from "react";
import type { Deck, Slide } from "./types";
import { Preview } from "./Preview";

/** Uma criação pronta, como GET /api/criar devolve (alto_jobs.list_jobs). */
export type PresentationSummary = {
  id: string;
  titulo: string;
  criado_em: string;
  atualizado_em: string;
  slides: number;
  modelo: string;
  previa: Slide;
  tema: Deck["theme"];
  versoes: number;
};

const day = (iso: string) => {
  const date = new Date(iso);
  return Number.isNaN(date.getTime())
    ? iso
    : date.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
};

/** "Minhas apresentações" (feira, etapa 6, item 3b): as criações guardadas em outputs/criar/, da mais recente para a
 * mais antiga. Abrir volta à edição com o carrossel de versões e o Desfazer; dá para baixar o .pptx, renomear e
 * apagar (com confirmação). O mesmo painel da aba do celular. */
export function MyPresentations({
  disabled,
  currentId,
  refresh,
  onOpen,
  onDeleted,
}: {
  disabled: boolean;
  /** Apresentação aberta agora no painel de edição. */
  currentId: string | null;
  /** Muda quando uma criação ou edição termina: a lista é lida de novo. */
  refresh: unknown;
  onOpen: (id: string) => Promise<void>;
  onDeleted: (id: string) => void;
}) {
  const [items, setItems] = useState<PresentationSummary[]>([]);
  const [error, setError] = useState("");
  const [renaming, setRenaming] = useState<{ id: string; name: string } | null>(
    null,
  );
  const [deleting, setDeleting] = useState<string | null>(null);
  const [working, setWorking] = useState(false);
  const [open, setOpen] = useState(false);
  const load = () =>
    fetch("/api/criar")
      .then(async (response) => {
        if (!response.ok) throw new Error("Não foi possível ler a lista.");
        setItems((await response.json()).apresentacoes ?? []);
      })
      .catch((e) => setError(e instanceof Error ? e.message : String(e)));
  useEffect(() => {
    void load();
  }, [refresh]);
  const act = async (action: () => Promise<void>) => {
    setWorking(true);
    setError("");
    try {
      await action();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setWorking(false);
    }
  };
  const call = async (id: string, method: string, body?: unknown) => {
    const response = await fetch("/api/criar/" + id, {
      method,
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
    if (!response.ok) {
      const detail = (await response.json().catch(() => null))?.detail;
      throw new Error(
        typeof detail === "string" ? detail : "A operação não foi concluída.",
      );
    }
  };
  const off = disabled || working;
  return (
    <details
      className="generation-advanced my-presentations"
      onToggle={(e) => setOpen(e.currentTarget.open)}
    >
      <summary>Minhas apresentações ({items.length})</summary>
      {!items.length && (
        <p>
          Nenhuma apresentação guardada ainda. Cada criação fica salva neste
          computador, com as versões dos slides e o histórico.
        </p>
      )}
      <ul aria-label="Minhas apresentações">
        {/* As prévias só são desenhadas com o painel aberto. */}
        {(open ? items : []).map((item) => (
          <li key={item.id} aria-label={item.titulo}>
            <Preview
              deck={{ theme: item.tema } as Deck}
              slide={item.previa}
              selected=""
              diagnostics={[]}
              onSelect={() => {}}
            />
            <div>
              <strong>{item.titulo}</strong>
              {item.id === currentId && <em> · aberta</em>}
              <small>
                {day(item.atualizado_em)} · {item.slides} slides · {item.modelo}
                {item.versoes > 1 ? ` · ${item.versoes} versões` : ""}
              </small>
              {renaming?.id === item.id ? (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    void act(async () => {
                      await call(item.id, "PATCH", { nome: renaming.name });
                      setRenaming(null);
                      await load();
                    });
                  }}
                >
                  <input
                    aria-label={`Novo nome de ${item.titulo}`}
                    value={renaming.name}
                    maxLength={120}
                    autoFocus
                    onChange={(e) =>
                      setRenaming({ id: item.id, name: e.target.value })
                    }
                  />
                  <button disabled={off || !renaming.name.trim()}>
                    Salvar nome
                  </button>
                  <button type="button" onClick={() => setRenaming(null)}>
                    Cancelar
                  </button>
                </form>
              ) : deleting === item.id ? (
                <div
                  role="group"
                  aria-label={`Confirmar apagar ${item.titulo}`}
                >
                  <span>
                    Apagar “{item.titulo}” e todas as versões? Não dá para
                    desfazer.
                  </span>
                  <button
                    disabled={off}
                    onClick={() =>
                      void act(async () => {
                        await call(item.id, "DELETE");
                        setDeleting(null);
                        onDeleted(item.id);
                        await load();
                      })
                    }
                  >
                    Apagar de vez
                  </button>
                  <button onClick={() => setDeleting(null)}>Cancelar</button>
                </div>
              ) : (
                <div className="my-presentations-actions">
                  <button
                    disabled={off || item.id === currentId}
                    onClick={() => void act(() => onOpen(item.id))}
                  >
                    Abrir
                  </button>
                  <a href={`/api/criar/${item.id}/pptx`} download>
                    Baixar .pptx
                  </a>
                  <button
                    disabled={off}
                    onClick={() =>
                      setRenaming({ id: item.id, name: item.titulo })
                    }
                  >
                    Renomear
                  </button>
                  <button disabled={off} onClick={() => setDeleting(item.id)}>
                    Apagar
                  </button>
                </div>
              )}
            </div>
          </li>
        ))}
      </ul>
      {error && <p role="alert">{error}</p>}
    </details>
  );
}
