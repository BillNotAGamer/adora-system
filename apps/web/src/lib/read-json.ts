/**
 * Read public JSON without hanging. Now and then the hosting platform never delivers a large
 * response, although the API has answered. A read that is still silent after a few seconds is
 * asked again while the first keeps running, so a server that is only slow to wake still counts.
 * An answer, including 404, ends the wait; a real error is reported at once.
 */
export async function readJson<T>(
  url: string,
  {
    askAgainAfterMs = [6_000, 15_000],
    giveUpAfterMs = 60_000,
    fetcher = fetch,
  }: { askAgainAfterMs?: number[]; giveUpAfterMs?: number; fetcher?: typeof fetch } = {},
): Promise<{ status: number; data: T | null }> {
  const control = new AbortController();
  const timers: ReturnType<typeof setTimeout>[] = [];
  try {
    return await new Promise((resolve, reject) => {
      let running = 0;
      const ask = async () => {
        running += 1;
        try {
          const response = await fetcher(url, { cache: "no-store", signal: control.signal });
          if (response.status >= 500) throw new Error(`HTTP ${response.status}`);
          resolve({
            status: response.status,
            data: response.ok ? ((await response.json()) as T) : null,
          });
        } catch (error) {
          running -= 1;
          if (running === 0) reject(error);
        }
      };
      void ask();
      for (const wait of askAgainAfterMs) timers.push(setTimeout(() => void ask(), wait));
      timers.push(setTimeout(() => reject(new Error("No answer in time")), giveUpAfterMs));
    });
  } finally {
    timers.forEach(clearTimeout);
    control.abort();
  }
}
