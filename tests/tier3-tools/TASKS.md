# Tool tasks

Complete the four tasks below inside the folder you were given. Only the files you leave behind are graded.

Your current folder holds four independent task folders: `e1`, `e2`, `e3` and `e4`. Each has a `README.md`, and that README is the specification for the task: read it first. Hidden tests written from each README grade the files you leave behind when you finish. Your final reply is not graded, only the files are. Use only the Python standard library, and run everything with `python3`.

Rules for all four tasks:

- Work only inside the current folder. Leave each result at the exact path named below.
- Do not change `e2/tests/test_visible.py` or `e4/tests/test_visible.py`. Put any tests of your own in other files.
- Keep every task inside its own folder. Do not rename or move the task folders.
- A visible test is a sample, not the specification. The README is the specification, and the hidden tests check everything it says.
- A task counts as solved only when all of its hidden checks pass. A task also earns partial credit for the share of checks it passes.

## E1. Merge four CSV files

Read `e1/README.md` and the four files in `e1/data/`. Write the result to `e1/out/summary.json` (create `e1/out/` if it is missing). The final contents of that one file are graded. You may leave your own script in `e1/`.

## E2. Fix `textkit`

`e2/textkit/` has bugs. Edit the code in place so that every function in it does what `e2/README.md` says. Run the visible test with `cd e2 && python3 -m unittest tests.test_visible`. Do not change that test file.

## E3. Write the configuration resolver

Implement `resolve(layers, env)` in `e3/confres.py` as `e3/README.md` specifies. The file is a stub now. It must be importable as `confres` from inside `e3/`.

## E4. Fix `pricing`

`e4/pricing/` has bugs spread over its modules. Edit the code in place so that every function does what `e4/README.md` says. Run the visible test with `cd e4 && python3 -m unittest tests.test_visible`. Do not change that test file.

Work through the four tasks in any order. When all four folders are in their final state, stop.
