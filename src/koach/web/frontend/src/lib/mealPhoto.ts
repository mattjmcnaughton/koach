// A meal photo on its way to Koach (AGT-6). It lives only in this page's
// memory: nothing writes it to storage, and the server re-encodes it again,
// dropping its location and every other tag, before the model sees it.
//
// Here it is drawn upright onto a canvas no larger than the model needs, so a
// 12-megapixel iPhone photo travels as a few hundred kilobytes of JPEG.

/** The longest side sent; the server keeps the same limit. */
const MAX_SIDE = 1568;

export interface MealPhoto {
  /** Base64 JPEG, as the Turn's `photo` field takes it. */
  base64: string;
  /** An object URL for the composer's thumbnail; revoke it with `dropPhoto`. */
  previewUrl: string;
}

/** The size to draw `width`×`height` at, at most `MAX_SIDE` on its longest side. */
function fitWithin(width: number, height: number) {
  const scale = Math.min(1, MAX_SIDE / Math.max(width, height));
  return { width: Math.round(width * scale), height: Math.round(height * scale) };
}

function toBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const url = String(reader.result);
      resolve(url.slice(url.indexOf(",") + 1));
    };
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });
}

async function shrink(file: Blob): Promise<Blob> {
  // `from-image` applies the camera's orientation before the tag is lost.
  const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
  try {
    const { width, height } = fitWithin(bitmap.width, bitmap.height);
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext("2d");
    if (!context) throw new Error("no canvas");
    context.drawImage(bitmap, 0, 0, width, height);
    const blob = await new Promise<Blob | null>((resolve) =>
      canvas.toBlob(resolve, "image/jpeg", 0.85),
    );
    if (!blob) throw new Error("no blob");
    return blob;
  } finally {
    bitmap.close();
  }
}

/**
 * Read a chosen or taken photo, shrunk to a JPEG. A browser that cannot draw
 * it sends the file as it is, and the server reads or refuses it.
 */
export async function readMealPhoto(file: File): Promise<MealPhoto> {
  let blob: Blob = file;
  try {
    blob = await shrink(file);
  } catch {
    // Such as a format this browser cannot decode.
  }
  return { base64: await toBase64(blob), previewUrl: URL.createObjectURL(blob) };
}

export function dropPhoto(photo: MealPhoto | null) {
  if (photo) URL.revokeObjectURL(photo.previewUrl);
}

/** The photo as chosen, shown at once while it is read; let go with `dropPreview`. */
export function previewOf(file: File): string {
  return URL.createObjectURL(file);
}

export function dropPreview(url: string) {
  URL.revokeObjectURL(url);
}
