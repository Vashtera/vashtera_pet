import { en } from "../i18n/en";

/** The backend checks the same rules again. These only save the user a useless upload. */
export const IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"];
export const MAX_IMAGE_BYTES = 5 * 1024 * 1024;
export const MAX_PREMISE_PHOTOS = 10;

/** Return a message if the file cannot be uploaded. */
export function imageProblem(file: File): string | null {
  if (!IMAGE_TYPES.includes(file.type)) return en.photos.wrongType(file.name);
  if (file.size > MAX_IMAGE_BYTES) return en.photos.tooLarge(file.name);
  return null;
}

/** Read a file as a data: URL. The page's CSP allows those for images, but not blob: URLs. */
export function readPreview(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error ?? new Error("The file cannot be read"));
    reader.readAsDataURL(file);
  });
}

/**
 * Request options for an endpoint with one `file` field. The generated type of a file is
 * `string`, so the real File is put into the form by the serializer.
 */
export function fileBody(file: File) {
  return {
    body: { file: file.name },
    bodySerializer: () => {
      const form = new FormData();
      form.append("file", file);
      return form;
    },
  };
}
