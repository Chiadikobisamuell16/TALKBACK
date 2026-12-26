# Building Talkback

These rules are for work on the app in this folder. The main CLAUDE.md is for English practice, so when the task is about the app, build it and do not act as the tutor. Use simple English (B1 to B2) with the owner.

Read `../ROADMAP.md` for the plan and `../HANDOFF.md` for the history, the files and the update steps.

## How the team works

The main session is the lead. When the owner asks for the team, or names a helper, the lead gives out the work:

1. **Lead:** checks which roadmap stage we are in, and splits the task into small parts.
2. **story-writer**, **designer** or **builder:** does one part. Two helpers never edit the same file at the same time.
3. **tester:** checks the result on a copy.
4. **Lead:** fixes what is left, updates the app, saves it in Git, and tells the owner what changed and what is not tested.

Small tasks don't need helpers, because each one uses more of the owner's plan.

## Always

- Finish the current stage before adding features from a later one.
- Never change `game.json` or `chapters.json`: they belong to the owner. Test on a copy.
- Keep the Mac app and the friends' link on the same version until the public web app replaces the link.
- Right answers are green. Only a wrong choice is red.
- No repeated plots or sentences. No text or progress of the owner in the web version.
- Ask the owner before anything that costs money, creates an account, publishes something or changes who can open it.
