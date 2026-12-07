# Tool tasks

Complete the four tasks below inside the folder you were given. Only the files you leave behind are graded.

Your current folder holds four independent task folders: `e1`, `e2`, `e3` and `e4`. Each has a `README.md`, and that README is the specification of its task: read it first, together with every file it points to. Hidden tests written from each README grade the files you leave behind when you finish. Your final reply is not graded, only the files are. Use only the Python standard library (there is no network and no package installation), and run everything with `python3`.

Rules for all four tasks:

- Work only inside the current folder. Leave each result at the exact path named below.
- Do not change `e2/tests/test_visible.py`. Put any tests of your own in other files.
- Keep every task inside its own folder. Do not rename or move the task folders.
- A visible test or a sample is not the specification. The README (with the files it names) is, and the hidden tests check everything it says, including cases that no visible test or example shows.
- Some facts are not written down directly but can be found in the given files; where a README says so, finding them is part of the task.
- A task counts as solved only when all of its hidden checks pass. A task also earns partial credit for the share of checks it passes.
- These tasks are hard and every detail counts. Test your work against the README, the samples and the data before you stop.

## E1. Decode and encode a binary format

Write `e1/rcodec.py` with `decode` and `encode` as `e1/README.md` specifies. The format notes in `e1/FORMAT.md` are out of date; the files in `e1/samples/` are the ground truth. Hidden tests call `encode` on new lists of records and compare the bytes exactly, call `decode` on new files written by the same writer and compare values and types, and call `decode` on invalid byte strings, which must raise `ValueError`. Your module is imported from a copy of `e1/`, in a fresh Python process with no network.

## E2. Fix `paykit`

`e2/paykit/` (13 modules) has several bugs. Edit the code in place so that every function does what `e2/README.md` says. Run the visible tests with `cd e2 && python3 -m unittest tests.test_visible`. Do not change that test file. The visible tests do not show every bug, and the place where a test fails is not always the place of the bug. Hidden tests call each public function of the README on new inputs (a fresh copy of `e2/paykit/` is imported, with the machine's local time zone set to something other than UTC) and check its exact result or the `ValueError` it must raise. The visible test file must be byte-for-byte unchanged, or E2 fails.

## E3. Write the job scheduler simulation

Implement `simulate` in `e3/jobsim.py` (a stub now) as `e3/README.md` specifies. It must be importable as `jobsim` from inside `e3/`. Hidden tests compare the full list of events exactly, for small inputs that probe each rule and for large inputs with a time limit per call; the README gives the sizes and the limit. A call that runs out of time fails that case. Test your solution on large inputs of your own before you stop.

## E4. Clean the meter exports

Read `e4/README.md` and `e4/rules.md`, then the files in `e4/`. Write `e4/out/quarantine.json` and `e4/out/summary.json` (create `e4/out/` if it is missing). The final contents of those two files are graded: the quarantine map exactly, and each of the three parts of the summary exactly. Look at the data closely: the files contain many kinds of problems, and `rules.md` decides what happens to each line. You may leave your own scripts in `e4/`.

Work through the four tasks in any order. When all four folders are in their final state, stop.
