Qwen3-1.7B, no checkpoint. A request sent while asleep at L2 waits.

- plain (`/wake_up` → `reload_weights`): `/wake_up` returns awake; the queued request's output differs from the baseline ("!!!:  I'm trying to use the `@types/express` package ..."); new requests afterwards match.
- tagged (`/wake_up?tags=weights` → `reload_weights` → `/wake_up?tags=kv_cache`): waking only the weights returns `"status":"sleeping"`, and the request keeps waiting; after waking kv_cache, awake; the queued request matches the baseline; new requests afterwards match.

Upstream #29341 ("sleep level 2 causes gibberish outputs") was closed as user error (no reload); here we did reload, and the problem is that the queued request runs between wake_up and reload.
