// Song lists on their way to the engine: a file as it is, because only the engine knows how to read it.

/** What a file picker or a drop may bring. */
export const KINDS = ".csv,.tsv,.txt,.m3u,.m3u8";

export async function packed(file) {
  if (file.size > 10_000_000) throw new Error("This file is too big for a song list.");
  const address = await new Promise((done, failed) => {
    const reader = new FileReader();
    reader.onload = () => done(reader.result);
    reader.onerror = () => failed(new Error("This file could not be read."));
    reader.readAsDataURL(file);
  });
  return { name: file.name, data: address.slice(address.indexOf(",") + 1) };
}

/** Several lines that are no links: a list that was copied from somewhere. */
export function isList(text) {
  const lines = text.split(/\r?\n/).filter((line) => line.trim());
  return lines.length > 1 && !lines.every((line) => /^(https?:\/\/|spotify:)/.test(line.trim()));
}
