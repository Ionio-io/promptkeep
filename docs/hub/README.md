# The hub: every Claude Code chat, in one place

The hub keeps the team's Claude Code sessions on a server you run. Admins read them in a browser.
Everybody else installs one thing once, and can pause it whenever they like.

| I want to | Read |
|---|---|
| understand how it works | this page |
| add somebody, or connect my own laptop | [INVITE.md](INVITE.md) |
| open it as an admin and find things | [ADMIN.md](ADMIN.md) |
| put it on a server, update it, back it up | [DEPLOY.md](DEPLOY.md) |
| know every rule of the plugin | [the plugin's README](../../plugins/claude-code/README.md) |
| change the code that talks between the two | [PROTOCOL.md](PROTOCOL.md) |

Ionio's own server is described in `docs/internal/SERVER.md`. This repository is public, so that
folder is not in it; ask an admin for a copy.

## How it works

```
 somebody's laptop                             the server
┌──────────────────────────────┐             ┌──────────────────────────────┐
│ Claude Code                  │             │ web proxy (HTTPS)            │
│   └ promptkeep plugin        │   HTTPS     │   └ the hub                  │
│       sends what is new,     │ ──────────► │       hub.db   the chats     │
│       in the background      │             │       blobs/   images, files │
└──────────────────────────────┘             └──────────────▲───────────────┘
                                                            │ browser, admin token
                                                          admins
```

1. An admin adds a person. The hub makes an install command that works once, for that person.
2. They run it on their laptop. It installs the plugin and connects the laptop **as them**.
3. They use Claude Code as always. The plugin sends each new message in the background, so Claude never
   waits for it. Without internet, it keeps everything on the laptop and sends it later.
4. Admins sign in to the hub and read.

Whose chat it is depends on whose install command the laptop used, not on which Claude account is
signed in. A shared Claude account is therefore no problem.

## What is kept

What people typed, what Claude answered, the commands it ran and what they printed, images, and files
up to 50 MB. That includes the contents of files Claude read, so passwords and customer data can be in
there. Tell people so before you invite them.

## What is not kept

- anything from a laptop that never ran an install command
- chats from before it was connected, unless that person imports them
- anything typed while paused, unless that person types `/promptkeep:sync` in the same chat
- projects somebody left out with `/promptkeep:only`

## Who can do what

| | Everybody | Admins |
|---|---|---|
| Pause and resume their own laptop | yes | yes, their own |
| Read chats on the hub | no | yes, everybody's |
| Add people, disconnect laptops, move or delete chats | no | yes |

An admin sees **that** a laptop is paused, never what was typed meanwhile. A laptop limited to some
projects, or with a single chat paused, shows as recording; the hub is not told about either.
