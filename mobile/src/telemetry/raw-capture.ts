import type { RawFrame } from './demo-core';
import { rawJsonLine } from './demo-core';

let captureUri: string | null = null;
let count = 0;
let pending: Promise<void> = Promise.resolve();
let lastError: Error | null = null;

export function recordRaw(frame: RawFrame): Promise<void> {
  const task = pending.then(async () => {
    const { File, Paths, FileMode } = await import('expo-file-system');
    if (!captureUri) {
      const file = new File(Paths.document, `footify-raw-${Date.now()}.jsonl`);
      await file.create();
      captureUri = file.uri;
    }
    const file = new File(captureUri);
    const handle = file.open(FileMode.Append);
    try { await handle.writeBytes(new TextEncoder().encode(rawJsonLine(frame))); }
    finally { handle.close(); }
    count++;
    lastError = null;
  });
  pending = task.catch(cause => { lastError = cause instanceof Error ? cause : new Error(String(cause)); });
  return task;
}

export function rawCaptureCount() { return count; }
export async function exportRawCapture() {
  await pending;
  if (lastError) throw lastError;
  const { File, Paths, Directory } = await import('expo-file-system');
  // Recover the latest persisted recording after app reload, without inventing samples.
  if (!captureUri) {
    const entries = await new Directory(Paths.document).list();
    const files = entries.filter(entry => entry instanceof File && /^footify-raw-\d+\.jsonl$/.test(entry.name));
    captureUri = files.sort((a, b) => b.name.localeCompare(a.name))[0]?.uri ?? null;
  }
  if (!captureUri) throw new Error('No physical sensor readings have been recorded yet.');
  const sharing = await import('expo-sharing');
  if (!await sharing.isAvailableAsync()) throw new Error('File sharing is unavailable on this device.');
  await sharing.shareAsync(captureUri, { mimeType: 'application/x-ndjson', UTI: 'public.plain-text', dialogTitle: 'Raw physical sensor readings' });
}
