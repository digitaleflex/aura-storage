import { Blob as NodeBlob } from 'node:buffer';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  OfflineDownloadError,
  downloadAudio,
  getDownloads,
  isDownloaded,
  isOfflineSupported,
  pruneExpiredDownloads,
  removeDownload,
} from '../offlineStorage';

class FakeCache {
  store = new Map<string, Response>();

  private key(request: Request | string): string {
    return typeof request === 'string' ? request : request.url;
  }

  async put(request: Request | string, response: Response): Promise<void> {
    this.store.set(this.key(request), response.clone());
  }

  async match(request: Request | string): Promise<Response | undefined> {
    return this.store.get(this.key(request))?.clone();
  }

  async delete(request: Request | string): Promise<boolean> {
    return this.store.delete(this.key(request));
  }
}

let cache: FakeCache;

beforeEach(() => {
  localStorage.clear();
  // jsdom's Blob is not streamable by Node's undici Response: use Node's Blob.
  vi.stubGlobal('Blob', NodeBlob);
  cache = new FakeCache();
  (window as unknown as { caches: unknown }).caches = {
    open: vi.fn(async () => cache),
    delete: vi.fn(async () => true),
    keys: vi.fn(async () => []),
  };
  vi.stubGlobal(
    'fetch',
    vi.fn(async () =>
      new Response('audio-bytes', {
        status: 200,
        headers: { 'content-type': 'audio/mpeg', 'content-length': '11' },
      }),
    ),
  );
});

afterEach(() => {
  vi.unstubAllGlobals();
  delete (window as unknown as { caches?: unknown }).caches;
  localStorage.clear();
});

describe('offlineStorage', () => {
  it('detects Cache Storage support', () => {
    expect(isOfflineSupported()).toBe(true);
  });

  it('stores authorised audio and its metadata', async () => {
    const stored = await downloadAudio({
      bookId: 'book-1',
      title: 'Livre 1',
      audioUrl: 'https://example.test/media/book-1.mp3',
      expiresAt: null,
    });

    expect(stored.bookId).toBe('book-1');
    expect(stored.url).toContain('https://example.test/media/book-1.mp3');
    expect(getDownloads()).toHaveLength(1);
    expect(isDownloaded('book-1')).toBe(true);
    expect(cache.store.size).toBe(1);
  });

  it('removes cached audio and metadata', async () => {
    await downloadAudio({ bookId: 'book-1', title: 'Livre 1', audioUrl: 'https://example.test/media/book-1.mp3' });

    await expect(removeDownload('book-1')).resolves.toBe(true);

    expect(getDownloads()).toHaveLength(0);
    expect(isDownloaded('book-1')).toBe(false);
    expect(cache.store.size).toBe(0);
  });

  it('prunes expired downloads', async () => {
    await downloadAudio({
      bookId: 'book-1',
      title: 'Livre 1',
      audioUrl: 'https://example.test/media/book-1.mp3',
      expiresAt: '2020-01-01T00:00:00.000Z',
    });
    await downloadAudio({
      bookId: 'book-2',
      title: 'Livre 2',
      audioUrl: 'https://example.test/media/book-2.mp3',
      expiresAt: '2999-01-01T00:00:00.000Z',
    });

    const removed = await pruneExpiredDownloads();

    expect(removed).toEqual(['book-1']);
    expect(getDownloads().map((item) => item.bookId)).toEqual(['book-2']);
  });

  it('rejects a refused download without storing metadata', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response('forbidden', { status: 403 })));

    await expect(
      downloadAudio({ bookId: 'book-1', title: 'Livre 1', audioUrl: 'https://example.test/media/book-1.mp3' }),
    ).rejects.toBeInstanceOf(OfflineDownloadError);
    expect(getDownloads()).toHaveLength(0);
  });
});
