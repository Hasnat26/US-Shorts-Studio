# Goal

A person with no Claude subscription can, on Windows:

1. Clone this repository.
2. Install the free requirements.
3. Give a topic.
4. Get the story from a free LLM: by API, or by pasting a prompt into any free chatbot and pasting the reply back.
5. Get a finished vertical video and a thumbnail that use our characters, backgrounds and props.

They can also add their own characters, backgrounds and props.

## Acceptance test

A fresh clone in an empty folder makes a video without Claude.

- Run on Windows with no files copied from the maintainer's machine, ideally a clean user account
  (so cached models and tools cannot hide a missing step).
- Follow only the README. No Claude, Claude Code or paid service.
- Run twice: once with a free API, once with the paste route.
- Each run ends with `out/studio-<name>.mp4` (voice, captions, cast, background) and
  `out/studio-<name>-thumbnail.jpg`, watched and looked at by a person.
- Adding one new prop through `assets/library.json` works as the README says.

Not part of this goal: YouTube upload, 16:9 long videos.

Note: Remotion is not open source. It is free for individuals and companies of up to 3 employees
(see the README licence section).
