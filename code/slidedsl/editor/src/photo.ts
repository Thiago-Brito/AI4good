import { request } from "./api";

/** Mesmo limite do celular e do servidor: lado maior de até 1600 px, JPEG com qualidade 0,8. */
export const MAX_PHOTO_SIDE = 1600;

/** Tamanho reduzido da foto, ou null se ela já cabe (igual a photoResize do app). */
export function photoResize(
  width: number,
  height: number,
  max = MAX_PHOTO_SIDE,
): { width: number; height: number } | null {
  const side = Math.max(width, height);
  if (!(side > max)) return null;
  const k = max / side;
  return {
    width: Math.max(1, Math.round(width * k)),
    height: Math.max(1, Math.round(height * k)),
  };
}

/** Reduz a foto no navegador e a reescreve em JPEG (sem EXIF); devolve o base64 sem o prefixo. */
async function reducedBase64(file: File): Promise<string> {
  const bitmap = await createImageBitmap(file, {
    imageOrientation: "from-image",
  });
  const size = photoResize(bitmap.width, bitmap.height) ?? {
    width: bitmap.width,
    height: bitmap.height,
  };
  const canvas = document.createElement("canvas");
  canvas.width = size.width;
  canvas.height = size.height;
  const context = canvas.getContext("2d");
  if (!context) throw new Error("O navegador não conseguiu abrir a foto.");
  context.drawImage(bitmap, 0, 0, size.width, size.height);
  bitmap.close();
  return canvas.toDataURL("image/jpeg", 0.8).split(",")[1];
}

/** Envia uma foto do computador e devolve o caminho do asset, para `foto_arquivo` da edição. */
export async function uploadOwnPhoto(file: File): Promise<string> {
  if (!file.type.startsWith("image/"))
    throw new Error("Escolha um arquivo de imagem.");
  const image = await request<{ asset: string }>("images/local", {
    name: file.name.replace(/\.[^.]+$/, "") + ".jpg",
    data_base64: await reducedBase64(file),
    author: "Foto do usuário",
    license_note: "Própria",
    rights_confirmed: true,
  });
  return image.asset;
}
