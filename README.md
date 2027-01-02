# World Writing Systems Timeline

A timeline of where the world's scripts came from, 3400 BCE to 1500 CE, from proto-cuneiform to Cyrillic: **[open it](https://owencorpening.github.io/writing-timeline/)**.

Choose an entry to read about it and see its source. You can zoom, change the text size and show one group at a time. It works by mouse, touch and keyboard (Tab to an entry, Enter to open it), in light and dark mode.

## How it's made

Everything is in `index.html`, with no build step and nothing loaded from elsewhere. GitHub Pages publishes `main`.

Each entry is one line in `events`:

| Field | What it is |
|---|---|
| `y` | Year; BCE is negative |
| `n` | Name |
| `c` | Group, one of those in `cats` |
| `up` | 1 above the line, 0 below |
| `d` | Description |
| `r` | Source |

Entries can be in any order. The page sorts them by date and finds room for each label.

## Tests

```sh
python3 -m venv .venv
.venv/bin/pip install playwright
.venv/bin/python -m unittest discover -s tests
```

They open the page in headless Google Chrome: no errors, every entry drawn once and in order, no label cut off or touching another, readable at 320 pixels wide and in dark mode (WCAG 2.2 AA contrast), and usable by keyboard. They also run on every pull request. They don't check whether an entry is right.

The tests check only how links are written. To ask whether they still answer, run `python3 check_links.py`. The page has none at the moment.
