// Foto do próprio aparelho (galeria ou câmera) para um slide. A foto é reduzida (lado maior ≤ 1600 px) e
// reescrita em JPEG pelo expo-image-manipulator, o que também tira o EXIF (inclusive localização).
import * as ImagePicker from 'expo-image-picker';
import {manipulateAsync, SaveFormat} from 'expo-image-manipulator';
import {MAX_PHOTO_BYTES, photoResize, type OwnPhoto} from '../pipeline/edit';
export type PhotoOrigin = 'gallery' | 'camera';
/** Abre a galeria ou a câmera; devolve null se o usuário cancelar. */
export async function pickPhoto(origin: PhotoOrigin): Promise<OwnPhoto | null> {
  const options: ImagePicker.ImagePickerOptions = {mediaTypes: ['images'], allowsMultipleSelection: false, exif: false, quality: 1};
  let picked: ImagePicker.ImagePickerResult;
  if (origin === 'camera') {
    const permission = await ImagePicker.requestCameraPermissionsAsync();
    if (!permission.granted) throw Error('Sem permissão para usar a câmera. Libere nas configurações do aparelho ou use a galeria.');
    picked = await ImagePicker.launchCameraAsync(options);
  } else picked = await ImagePicker.launchImageLibraryAsync(options);  // seletor de fotos do Android: sem permissão
  const asset = picked.canceled ? null : picked.assets?.[0];
  if (!asset) return null;
  for (const [side, compress] of [[1600, 0.8], [1280, 0.7], [960, 0.6]] as const) {
    const size = photoResize(asset.width, asset.height, side);
    const out = await manipulateAsync(asset.uri, size ? [{resize: size}] : [], {compress, format: SaveFormat.JPEG, base64: true});
    if (out.base64 && out.base64.length * 3 / 4 <= MAX_PHOTO_BYTES) return {base64: out.base64, mime: 'image/jpeg', width: out.width, height: out.height};
  }
  throw Error('Não foi possível reduzir a foto para menos de 5 MB.');
}
