# textkit

Small text helpers. Standard library only. Import them as `from textkit import slugify, unique_slug, wrap, display_width, truncate`.

## slugify(text, max_len=None)

Turns a string into a URL slug, in this order:

1. replace these characters, and only these, by the ASCII text shown: `ß` by `ss`, `æ` by `ae`, `Æ` by `AE`, `œ` by `oe`, `Œ` by `OE`, `ø` by `o`, `Ø` by `O`, `đ` by `d`, `Đ` by `D`, `ł` by `l`, `Ł` by `L`;
2. normalise with NFKD and remove combining marks, so that `é` becomes `e`;
3. lower-case;
4. replace every run of characters other than `a-z` and `0-9` with one hyphen (any other non-ASCII character, for example `ẞ` or `þ`, is such a character);
5. remove hyphens at both ends;
6. if `max_len` is not `None` (it is an integer `>= 1`) and the slug is longer than `max_len`: keep its first `max_len` characters; if the character that follows them is not a hyphen and the kept part contains a hyphen, cut the kept part back to just before its last hyphen; finally remove hyphens at the end of what is kept. (A first word longer than `max_len` is therefore cut in the middle.)

An empty result is the empty string. Example: `slugify("Hello,   World!")` is `"hello-world"`.

## unique_slug(text, existing, max_len=None)

`existing` is a list or set of slugs already taken; it is never modified. Let `base` be `slugify(text, max_len)`, or `"untitled"` when that is empty. If `base` is not in `existing`, return it. Otherwise try the suffixes `-2`, `-3`, `-4`, ... in order and return the first `stem + suffix` that is not in `existing`. The stem is `base`, except when `max_len` is not `None` and the suffix is `s` characters long: then the stem is `slugify(text, max_len - s)`, or `"untitled"` when that is empty, so the result is at most `max_len` characters long. `max_len` is at least 8 here.

## wrap(text, width)

Returns a list of lines. The words are `text.split()`. Each line holds as many words as fit, joined by single spaces, in at most `width` characters (greedy: a word goes on the current line when the line plus a space plus the word is at most `width` characters, otherwise it starts a new line). A word longer than `width` gets a line of its own, unbroken. `wrap("", w)` is `[]`.

## display_width(text)

The number of terminal columns of `text`: the sum over its characters, where a character counts 0 when its Unicode category starts with `M` (marks) or is `Cf` (format characters such as the zero width space), 2 when `unicodedata.east_asian_width` of it is `W` or `F`, and 1 otherwise. The text is not normalised.

## truncate(text, width)

Shortens `text` to at most `width` columns, measured with `display_width`. If `display_width(text) <= width`, return `text` unchanged. Otherwise return a kept prefix of `text` followed by `...` (three ASCII dots), where the kept prefix is as long as possible such that the whole result is at most `width` columns, after these rules: a character that counts 0 columns always stays with the character before it (the cut never falls between them), and trailing whitespace of the kept prefix is removed. If `width < 3` return `"." * width`.

## Tests

`cd e2 && python3 -m unittest tests.test_visible` runs the visible test. It is a sample only.
