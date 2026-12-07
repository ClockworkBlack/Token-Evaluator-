# E3. Layered configuration resolver

Implement `resolve(layers, env)` in `confres.py` (a stub now) so that this works from inside this folder:

    from confres import resolve

`layers` is a list of dicts, lowest priority first. Values are JSON values: dict, list, str, int, float, bool or None. `env` is a dict of str to str. `resolve` returns a new dict. It never modifies `layers` or `env`, and the result shares no dict or list with `layers`. Standard library only. If an element of `layers` is not a dict, `resolve` raises `TypeError`.

Resolution has two stages, always in this order: merge all layers, then interpolate once on the merged result.

## 1. Merge

Start from `{}` and merge the layers in order. To merge a higher layer H into the result R so far, go through the keys of H in the order they appear in H. For a key k of H, look at its last character:

- `k` ends with `!` (for example `db!`): let `name` be k without that last character. First remove `name` from R (if present), then handle `name` with the value `H[k]` by the plain rules below. So `{"db!": {"port": 1}}` replaces a whole `db` dict instead of merging into it, and `{"db!": None}` just removes `db`.
- `k` ends with `+` (for example `tags+`): let `name` be k without that last character. `H[k]` must be a list, otherwise `ValueError`. If `R[name]` is a list, it becomes that list followed by a copy of `H[k]`; otherwise (missing or not a list) `R[name]` becomes a copy of `H[k]`. Nothing inside the lists is merged, removed or reordered.
- otherwise k is a plain key, and the plain rules apply:
  - if `H[k]` is `None`, remove k from R (if present). `None` never appears as a dict value in the result;
  - else if `H[k]` is a dict, merge it recursively into `R[k]` when `R[k]` is a dict, and into an empty dict when `R[k]` is missing or is not a dict (so a `None` inside it is simply dropped); the `!` and `+` rules apply to the keys of that dict too;
  - else `R[k]` becomes a copy of `H[k]`. Lists replace, they are never merged. A list is copied as it is: nothing inside a list is merged, removed or reordered (a `None` inside a list stays, and a key ending in `!` or `+` inside a dict inside a list stays as it is).

Keys ending in `!` or `+` never appear in the result of a merge.

## 2. Interpolation

After the merge, every string in the merged result is scanned, at any depth, including strings inside lists and inside dicts inside lists. Dict keys are never interpolated. A string is scanned for these forms:

- `${a.b.c}`: a path into the merged result. The path is split at `.`. Each part is a dict key; when the current value is a list, the part must be a list index written as `0` or a decimal number without a sign or leading zeros (`1`, `12`), and the value is the item at that index. Paths can not go through anything else (a str, number, bool or a missing key or index is a missing path). The value is the fully interpolated value found there (it may itself contain references; they are resolved first).
- `${a.b.c:-default}`: the same, but `default` (any text, possibly empty, up to the closing brace) when the path is missing. A reference cycle is still an error.
- `${env:NAME}`: the value of `env["NAME"]`, inserted as is (it is not scanned again).
- `${env:NAME:-default}`: the same, but `default` when `NAME` is not in `env`.
- `$${`: an escape. It stands for the literal text `${`, and what follows is ordinary text. A `$` that is not followed by `{` is ordinary text, and so is a `$` before `$${`.
- A `${` with no closing `}` later in the string is ordinary text. A reference ends at the first `}` after its `${`.

If the whole string is exactly one reference, the string is replaced by the referenced value with its own type (an int stays an int; a dict or list is copied; an `env` value or a default stays a string). A string that only holds an escape or ordinary text is never a reference. Otherwise each reference is replaced by text: a str as is, a bool as `true` or `false`, an int or float as `json.dumps` writes it. An embedded reference to a dict or a list is an error.

These are errors, and `resolve` raises `ValueError` (and no other exception type, except `TypeError` for a bad layer) for each: a path that does not exist (and has no default) or goes through a non-container, an `env` name that is missing with no default, a reference cycle (a value that depends on itself, directly or through other values, also through list items), an embedded dict or list, and a `+` key whose value is not a list.

Merging comes first: a reference sees the merged result, so a higher layer can change what a lower layer's string refers to, and a key removed with `None` cannot be referred to.

## Examples

    resolve([{"a": {"x": 1, "y": 2}}, {"a": {"y": None, "z": 3}}], {})
        == {"a": {"x": 1, "z": 3}}
    resolve([{"name": "app", "ver": 2, "title": "${name}-v${ver}"}], {})
        == {"name": "app", "ver": 2, "title": "app-v2"}
    resolve([{"tags": ["a"]}, {"tags+": ["b"]}, {"port": "${env:PORT:-80}"}], {})
        == {"tags": ["a", "b"], "port": "80"}
