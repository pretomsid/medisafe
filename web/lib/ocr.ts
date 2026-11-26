"use client";

/**
 * Free prescription reading in the browser (Tesseract.js). Only the recognised text is sent to the
 * server, which matches it against the catalogue. Works on clear printed photos; not on PDFs.
 * The language data is downloaded from the tesseract.js CDN the first time it runs.
 */
export async function ocrImage(file: Blob, onStatus?: (msg: string) => void): Promise<string> {
  if (!/^image\//.test(file.type)) {
    throw new Error("The free in-browser reader only works on JPG or PNG photos. For a PDF, type the medicines instead.");
  }
  onStatus?.("Loading the reader…");
  const { recognize } = await import("tesseract.js");
  const res = await recognize(file, "eng", {
    logger: (m) => {
      if (m.status) onStatus?.(`${m.status[0]!.toUpperCase()}${m.status.slice(1)}${m.progress ? ` ${Math.round(m.progress * 100)}%` : ""}`);
    },
  });
  return res.data.text || "";
}
