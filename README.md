# Absolam

A fireside dictionary and thesaurus for difficult books. It is a static web app made for a phone: it installs to the home screen and can hold the whole dictionary offline.

- **Read**: 180,000+ entries. Understands old and inflected forms (*walketh*, *slew*, *o'erleap*), splits welded compounds, and looks up any word tapped inside a definition.
- **Write**: turns a plain word into stranger, older ones, filtered by register and part of speech, or swaps words inside a line of prose.
- **Shelves**: McCarthy, Faulkner, Melville, Joyce, the King James Bible, the old small words, Shakespeare, the Romantics, Milton, Chaucer and Spenser.
- **Saved**: words filed by book, with notes, spaced review and backup.

## Run it

```bash
python3 -m http.server 8000 -d docs
```

## Put it online

GitHub: Settings → Pages → Deploy from a branch → choose the branch and the `/docs` folder. Open the address on the phone, then use Add to Home Screen.

## Add words

`data/glossary.tsv` is the hand-written glossary, one word per line:
`word|part of speech|definition|author:book|plain,words,it,replaces`. Authors are `M` (McCarthy), `F` (Faulkner), `H` (Melville), `J` (Joyce) and `O` (older English). Name a book only when a source confirms it. Then rebuild:

```bash
pip install wordfreq pyyaml && python3 tools/build.py
```

`data/kjv.tsv` holds King James words: `word|part of speech|meaning there|plain,words|verse to show`. The build stops if a word isn't in the text.

A public-domain novelist needs only an entry in `NOVELS`: the build pulls the rare words and their sentences from the text. New poet shelves are a `by_author({...})` line near the end of `tools/build.py`.

## Sources

- Webster's Revised Unabridged Dictionary, 1913 (public domain), via `websters-english-dictionary`
- Open English WordNet 2026, [CC BY 4.0](https://github.com/globalwordnet/english-wordnet), derived from Princeton WordNet
- WordNet 3.1, © Princeton University, used under the [WordNet license](https://wordnet.princeton.edu/license-and-commercial-use)
- Melville's and Joyce's texts (public domain in the US) from Project Gutenberg, via the PG-19 dataset
- Roget's Thesaurus, 1911 edition (public domain), Project Gutenberg #22 via GITenberg
- King James Bible, 1769 text (public domain), via `es-kjv`
- Moby Thesaurus (public domain), via `moby`
- Word frequencies from `wordfreq` by Robyn Speer, CC BY-SA 4.0
- IM Fell English and Alegreya, SIL Open Font License 1.1
