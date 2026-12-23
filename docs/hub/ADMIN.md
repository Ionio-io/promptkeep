# Using the hub as an admin

## Signing in

Open the hub's address in a browser and paste your **admin token**. The browser stays signed in for 30
days. **Sign out** is at the bottom left.

There are no email addresses or passwords. A token looks like `pkh_...`, and anybody who has it can read and
delete everything, so keep it in the password manager.

**Give each admin a token of their own**, so that you can take one away without the others noticing. On
the server:

```bash
promptkeep hub token create --scope admin     # shown once
promptkeep hub token list                     # the numbers
promptkeep hub token revoke 3                 # signs that token's browsers out too
```

If the hub runs in Docker, put `docker exec promptkeep-hub` in front of each. Lost your token? Make a new one and
revoke the old one.

## What you see

- **People**: everybody, and whether each laptop is recording (green), paused (amber) or not connected (grey).
  Click a name for their latest chats and their laptops.
- **Sessions**: every chat, the latest first. Click one to read it. Claude's steps in between are folded
  up; click to open them.
- **Prompts**: only what people typed. The search box on the left looks through these.

Sessions and Prompts can be filtered by words, person, folder and date.

## What you can do

| To | Go to |
|---|---|
| Invite somebody | **People**, **Add person** ([INVITE.md](INVITE.md)) |
| Connect somebody's second laptop | their page, **Connect a laptop** |
| Stop a laptop, when it is lost or somebody leaves | their page, the **x** beside the laptop. What it sent before stays |
| Put a chat under the right person | the chat, **Move to someone else** |
| Delete a chat for good | the chat, **Delete** |

A person can't be removed yet, only their laptops and chats. You can't pause somebody else's laptop either:
disconnect it instead.

Everything here, and exporting too, also works from the server's command line: [DEPLOY.md](DEPLOY.md#4-read-and-fix-mistakes).
