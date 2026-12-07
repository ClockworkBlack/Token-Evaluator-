# textkit

Two small text helpers. Standard library only. Import them as `from textkit import slugify, wrap`.

## slugify(text)

Turns a string into a URL slug, in this order:

1. normalise with NFKD and remove combining marks, so that `é` becomes `e`;
2. lower-case;
3. replace every run of characters other than `a-z` and `0-9` with one hyphen;
4. remove hyphens at both ends.

An empty result is the empty string. Example: `slugify("Hello,   World!")` is `"hello-world"`.

## wrap(text, width)

Returns a list of lines. The words are `text.split()`. Each line holds as many words as fit, joined by single spaces, in at most `width` characters (greedy: a word goes on the current line when the line plus a space plus the word is at most `width` characters, otherwise it starts a new line). A word longer than `width` gets a line of its own, unbroken. `wrap("", w)` is `[]`.

## Tests

`cd e2 && python3 -m unittest tests.test_visible` runs the visible test. It is a sample only.
