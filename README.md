# Talkback

Talkback helps people learn English from B1 to C2 with stories, games and conversations. Each lesson you finish lights a window in Aldmouth, a small harbour city.

**[Try it in your browser](https://claude.ai/artifact/Fehzn7zjZwEEBRap87QkfU)**

![The Learn page: a road of lessons through an evening harbour city](docs/learn.png)

## What is inside

- **Stories:** 38 chapters with 190 lessons, from B1 to C2
- **Words:** 388 words with meanings and examples, and reviews that come back at the right time
- **Conversations:** 10 ready-made missions that work without AI, such as a job interview
- **Games:** catch the boat, Word rush and more
- **Sounds:** English vowels and consonants, in British and American voices
- **Notebook:** keep the words you want to remember

![A story with its new words underlined](docs/story.png)

## Run it on a Mac

You need macOS 12 or later, Python 3 and Apple's command line tools (`xcode-select --install`).

1. Download the code into a folder called `Talkback/app`. The app is built next to it, and your progress is saved there.

   ```bash
   git clone https://github.com/Chiadikobisamuell16/TALKBACK.git Talkback/app
   ```

2. Build the app.

   ```bash
   zsh Talkback/app/build.sh
   ```

3. Open it.

   ```bash
   open Talkback/Talkback.app
   ```

Some parts need extra files or programs that are not in this repository:

| Part | What it needs |
|---|---|
| Natural voices | [Kokoro](https://github.com/hexgrad/kokoro). Without it, the app uses the Mac's own voice. |
| Speaking exercises | [whisper.cpp](https://github.com/ggml-org/whisper.cpp) and a model |
| Meanings of words outside the course | [WordNet 3.0](https://wordnet.princeton.edu/), added with `make_dictionary.py` |
| Free conversations and feedback | [Claude Code](https://claude.com/claude-code) |

The web version cannot be built from this repository alone, because its voice recordings are not included.

## Files

| File | What it does |
|---|---|
| `index.html` | The pages, lessons and games |
| `course.json` | The stories, words and exercises |
| `server.py` | The local server: progress, reviews, voices and AI |
| `Talkback.swift` | The Mac window |
| `web/` | The web version |
| `tests/run.py` | The automatic tests. Three of the 12 need files that are not in this repository. |

## Good to know

- Your progress stays only in your browser.
- You can also build Talkback as a local Mac app (see [Run it on a Mac](#run-it-on-a-mac)). Then your progress stays on your Mac.

## Credits

- Design method: [unslop](https://x.com/heydamir) by Damir Sokolovsky, CC BY 4.0
- Icons: [Lucide](https://lucide.dev)
- Fonts: Newsreader and Figtree, SIL Open Font License
- Voices: Kokoro-82M, Apache 2.0
- Dictionary: WordNet 3.0, Princeton University ([licence](data/WORDNET-LICENSE.txt))
- Earlier versions of the Sounds page used recordings from Wikimedia Commons ([speakers and licences](data/sounds/credits.json))
