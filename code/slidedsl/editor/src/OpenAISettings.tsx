import { useState } from "react";
import { request } from "./api";

/** O que o servidor conta sobre a OpenAI: da chave, só os 4 últimos caracteres e de onde ela veio. */
export type Providers = {
  openai: {
    configured: boolean;
    default_model: string;
    key_last4?: string | null;
    key_source?: "arquivo" | "ambiente" | null;
  };
};

/** GPT com a chave do usuário (feira, etapa 6.4), igual à tela Modelo do celular: colar a chave, escolher o
 * modelo, "Testar chave" e ligar o GPT no lugar do modelo local. A chave vai uma vez ao servidor local, que a
 * guarda na pasta do usuário (fora do projeto); ela não fica no navegador nem volta para a tela. */
export function OpenAISettings({
  providers,
  disabled,
  useGpt,
  model,
  onProviders,
  onUseGpt,
  onModel,
}: {
  providers: Providers | null;
  disabled: boolean;
  useGpt: boolean;
  model: string;
  onProviders: (value: Providers) => void;
  onUseGpt: (value: boolean) => void;
  onModel: (value: string) => void;
}) {
  const [draft, setDraft] = useState("");
  const [note, setNote] = useState("");
  // Aviso de falha (chave recusada, sem internet, formato errado) aparece em vermelho, como os outros erros.
  const [failed, setFailed] = useState(false);
  const [working, setWorking] = useState(false);
  const openai = providers?.openai;
  const run = async (action: () => Promise<string>) => {
    setWorking(true);
    setNote("");
    setFailed(false);
    try {
      setNote(await action());
    } catch (e) {
      setFailed(true);
      setNote(e instanceof Error ? e.message : String(e));
    } finally {
      setWorking(false);
    }
  };
  const locked = disabled || working;
  return (
    <details className="generation-advanced openai-settings">
      <summary>GPT com a sua chave (OpenAI)</summary>
      <p
        className="criar-help"
        role="status"
        aria-label="Chave da OpenAI em uso"
      >
        {openai?.configured
          ? `Chave em uso: ••••${openai.key_last4 ?? ""} (${
              openai.key_source === "arquivo"
                ? "salva neste computador, fora do projeto"
                : "do ambiente do servidor"
            }).`
          : "Nenhuma chave configurada."}
      </p>
      <label>
        Chave da OpenAI
        <input
          type="password"
          aria-label="Chave da OpenAI"
          autoComplete="off"
          spellCheck={false}
          maxLength={400}
          placeholder="Cole aqui a chave da OpenAI (sk-…)"
          value={draft}
          disabled={locked}
          onChange={(e) => setDraft(e.target.value)}
        />
      </label>
      <button
        type="button"
        disabled={locked || !draft.trim()}
        onClick={() =>
          void run(async () => {
            onProviders(
              await request<Providers>("openai/config", { api_key: draft }),
            );
            setDraft("");
            return "Chave salva neste computador. Clique em “Testar chave” para conferir.";
          })
        }
      >
        Salvar chave
      </button>
      <button
        type="button"
        disabled={locked || openai?.key_source !== "arquivo"}
        onClick={() =>
          void run(async () => {
            const response = await fetch("/api/openai/config", {
              method: "DELETE",
            });
            if (!response.ok) throw new Error("Não foi possível apagar.");
            const data: Providers = await response.json();
            onProviders(data);
            if (!data.openai.configured) onUseGpt(false);
            return "Chave apagada deste computador.";
          })
        }
      >
        Apagar chave
      </button>
      <label>
        Modelo do GPT
        <input
          aria-label="Modelo do GPT"
          value={model}
          maxLength={80}
          spellCheck={false}
          disabled={locked}
          onChange={(e) => onModel(e.target.value)}
          onBlur={() => {
            const name = model.trim();
            if (name && name !== openai?.default_model)
              void request<Providers>("openai/config", { model: name })
                .then(onProviders)
                .catch((e) => {
                  setFailed(true);
                  setNote(e instanceof Error ? e.message : "");
                });
          }}
        />
      </label>
      <button
        type="button"
        disabled={locked || !openai?.configured || !model.trim()}
        onClick={() =>
          void run(async () => {
            const result = await request<{ ok: boolean; message: string }>(
              "openai/test",
              { model: model.trim() },
            );
            if (!result.ok) throw new Error(result.message);
            return result.message;
          })
        }
      >
        Testar chave
      </button>
      <label className="strict-option">
        <input
          type="checkbox"
          checked={useGpt}
          disabled={locked || !openai?.configured}
          onChange={(e) => onUseGpt(e.target.checked)}
        />
        Usar o GPT (OpenAI) em vez do modelo local
      </label>
      {note && (
        <p
          className={failed ? "generation-error" : "criar-help"}
          role="status"
          aria-label="Aviso do GPT"
        >
          {note}
        </p>
      )}
      <p className="criar-help">
        A chave fica só neste computador, na pasta do usuário, e a tela mostra
        apenas os 4 últimos caracteres. Com o GPT ligado, a geração e as edições
        com IA usam a OpenAI: o pedido, os fatos e os trechos do documento são
        enviados a ela, precisa de internet e consome créditos da sua conta. Sem
        internet ou com a chave recusada, a tela avisa e oferece voltar ao
        modelo local.
      </p>
    </details>
  );
}
