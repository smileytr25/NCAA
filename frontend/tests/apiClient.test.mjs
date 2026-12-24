import assert from "node:assert/strict";
import { test } from "node:test";
import { getCachedData, getData } from "../src/services/apiClient.js";

test("cache keys deduplicate parameters and retain date isolation", async () => {
    globalThis.window = { location: { origin: "http://localhost" } };
    const storage = new Map();
    globalThis.sessionStorage = {
        getItem: (key) => storage.get(key) ?? null,
        setItem: (key, value) => storage.set(key, value),
    };
    const requests = [];
    globalThis.fetch = async (url) => {
        requests.push(url.toString());
        return { ok: true, json: async () => ({ request: requests.length }) };
    };

    const [first, duplicate] = await Promise.all([
        getData("/leaders", { stat: "pts", as_of: "2025-12-21" }),
        getData("/leaders", { as_of: "2025-12-21", stat: "pts" }),
    ]);
    assert.deepEqual(first, duplicate);
    assert.equal(requests.length, 1, "concurrent callers share one request");
    assert.equal(getCachedData("/leaders", { as_of: "2025-12-21", stat: "pts" }).hit, true);
    assert.equal(getCachedData("/leaders", { as_of: "2025-12-20", stat: "pts" }).hit, false);
    await getData("/leaders", { stat: "pts", as_of: "2025-12-20" });
    assert.equal(requests.length, 2, "historical dates never share results");

    await getData("/games/day", { date: "2025-12-21", as_of: "2025-12-21" });
    await getData("/games/day", { date: "2025-12-21", as_of: "2026-10-20" });
    assert.equal(requests.length, 4, "day badges retain separate ranking cutoffs");
    await getData("/games/day", { date: "2025-12-20" });
    assert.equal(requests.length, 5, "changing the game date still fetches new results");
    assert.match(requests[2], /as_of=2025-12-21/);
    assert.match(requests[3], /as_of=2026-10-20/);
});

test('new finals invalidate March Lab and game caches together', async () => {
    const { invalidateLiveData, isLiveDataPath } = await import('../src/services/apiClient.js');
    globalThis.window = { location: { origin: 'http://localhost' } };
    const storage = new Map();
    globalThis.sessionStorage = {
        get length() { return storage.size; },
        key: (i) => [...storage.keys()][i],
        getItem: (key) => storage.get(key) ?? null,
        setItem: (key, value) => storage.set(key, value),
        removeItem: (key) => storage.delete(key),
    };
    let requests = 0;
    globalThis.fetch = async () => ({ ok: true, json: async () => ({ revision: ++requests }) });
    assert.equal(isLiveDataPath('/march-lab'), true);
    assert.equal(isLiveDataPath('/teams/Arizona'), true);
    assert.equal(isLiveDataPath('/conferences/Big%2012/standings'), true);
    assert.equal(isLiveDataPath('/teams/Arizona/analytics'), false);
    await getData('/march-lab', { as_of: '2026-11-07' });
    assert.equal(getCachedData('/march-lab', { as_of: '2026-11-07' }).hit, true);
    invalidateLiveData();
    assert.equal(getCachedData('/march-lab', { as_of: '2026-11-07' }).hit, false);
    assert.equal(storage.size, 0);
    const refreshed = await getData('/march-lab', { as_of: '2026-11-07' });
    assert.equal(refreshed.revision, 2);
});

test("slates and game detail share in-flight work and read fresh data on re-entry", async () => {
    globalThis.window = { location: { origin: "http://localhost" } };
    let requests = 0;
    globalThis.fetch = async () => ({ ok: true, json: async () => ({ revision: ++requests }) });
    for (const [path, params] of [["/games/day", { date: "2026-12-23" }], ["/games/njit-wagner", {}]]) {
        const [first, shared] = await Promise.all([getData(path, params), getData(path, params)]);
        assert.deepEqual(shared, first);
        assert.equal(getCachedData(path, params).hit, false);
        assert.equal((await getData(path, params)).revision, first.revision + 1);
    }
});
