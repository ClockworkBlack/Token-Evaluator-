# E3. Layered configuration resolver

Implement `resolve(layers, env)` in `confres.py` (a stub now) so that this works from inside this folder:

    from confres import resolve

`layers` is a list of dicts, lowest priority first. Values are JSON values: dict, list, str, int, float, bool or None. `env` is a dict of str to str. `resolve` returns a new dict. It never modifies `layers` or `env`, and the result shares no dict or list with `layers`. Standard library only.

Resolution has two stages, always in this order: merge all layers, then interpolate once on the merged result.

## 1. Merge

Start from `{}` and merge the layers in order. To merge a higher layer H into the result R so far, for each key k of H:

- if `H[k]` is `None`, remove k from R (if present). `None` never appears as a dict value in the result;
- else if `H[k]` is a dict, merge it recursively into `R[k]` when `R[k]` is a dict, and into an empty dict when `R[k]` is missing or is not a dict (so a `None` inside it is simply dropped);
- else `R[k]` becomes a copy of `H[k]`. Lists replace, they are never merged. A list is copied as it is: nothing inside a list is merged, removed or reordered (a `None` inside a list stays).

## 2. Interpolation

After the merge, every string in the merged result is scanned, at any depth, including strings inside lists and inside dicts inside lists. Dict keys are never interpolated. A string is scanned for these forms:

- `${a.b.c}`: a dotted path into the merged result. Each part is a dict key; the path may only go through dicts. The value is the fully interpolated value found there (it may itself contain references; they are resolved first).
- `${env:NAME}`: the value of `env["NAME"]`, inserted as is (it is not scanned again).
- `${env:NAME:-default}`: the same, but `default` (any text, possibly empty, up to the closing brace) when `NAME` is not in `env`.
- `$${`: an escape. It stands for the literal text `${`, and what follows is ordinary text.
- A `${` with no closing `}` later in the string is ordinary text.

If the whole string is exactly one reference, the string is replaced by the referenced value with its own type (an int stays an int; a dict or list is copied; an `env` value stays a string). Otherwise each reference is replaced by text: a str as is, a bool as `true` or `false`, an int or float as `json.dumps` writes it. An embedded reference to a dict or a list is an error.

These are errors, and `resolve` raises `ValueError` (and no other exception type) for each: a path that does not exist or goes through a non-dict, an `env` name that is missing with no default, a reference cycle (a value that depends on itself, directly or through other values), and an embedded dict or list.

Merging comes first: a reference sees the merged result, so a higher layer can change what a lower layer's string refers to, and a key removed with `None` cannot be referred to.

## Examples

    resolve([{"a": {"x": 1, "y": 2}}, {"a": {"y": None, "z": 3}}], {})
        == {"a": {"x": 1, "z": 3}}
    resolve([{"name": "app", "ver": 2, "title": "${name}-v${ver}"}], {})
        == {"name": "app", "ver": 2, "title": "app-v2"}
