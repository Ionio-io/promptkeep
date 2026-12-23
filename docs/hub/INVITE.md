# Inviting somebody

## For the admin

1. Open the hub and sign in ([how](ADMIN.md#signing-in)).
2. Under **People**, click **Add person**, type their name, and click **Add person** again.
3. Click **Copy** and send them the command. It looks like this:

   ```bash
   curl -fsSL https://hub.example.com/i/ABCD-EFGH | sh
   ```

The command works for **one laptop**, within **3 days**, and is shown only this once. Send it to them
privately: whoever runs it is recorded as that person.

**A second laptop, or the command ran out?** Open the person and click **Connect a laptop** for a new one.
Don't add them a second time.

**Did it work?** Their laptop shows a green **Recording** under **People**.

### A message to send along

> We keep our Claude Code chats in one place. Please paste this into your terminal once, then restart
> Claude Code:
>
> `curl -fsSL https://hub.example.com/i/ABCD-EFGH | sh`
>
> From then on, your prompts, Claude's answers and the files it reads are stored, and our admins can
> read them. For anything private, type `/promptkeep:pause` first and `/promptkeep:resume` afterwards.
> What you type in between stays on your laptop, unless you type `/promptkeep:sync` in that chat.

## For the person who was invited

You need Claude Code on macOS or Linux, or on Windows inside WSL.

1. Open a terminal, paste the command, press Enter. It ends with "Done."
2. Restart Claude Code if it was open.

That's all. In Claude Code you can type:

| Command | What it does |
|---|---|
| `/promptkeep:pause` | stops recording on this laptop, in every open chat |
| `/promptkeep:pause chat` | stops recording only the chat you type it in |
| `/promptkeep:resume` | records again, from your next message |
| `/promptkeep:sync` | sends now. In a paused chat, it sends that chat with what you typed while paused |
| `/promptkeep:only` | records only the project you type it in, and no others. Type it in another project to add that one |
| `/promptkeep:only clear` | records every project again |
| `/promptkeep:status` | says whether it is recording, and as whom |

Claude remembers what you said while paused and may repeat it once recording is back on. If that matters,
type `/clear` before you resume.

The plugin keeps itself up to date: a new version is in use after Claude Code's next start or two.

To remove it for good: `claude plugin uninstall promptkeep@promptkeep`.

## If something goes wrong

| It says | Do this |
|---|---|
| "Claude Code was not found" | Install Claude Code, then run the same command again. |
| "this computer was not connected" and that the code was not accepted | The command was used already or is too old. Ask for a new one. |
| "could not add the plugin's source" | The laptop can't reach GitHub. Check the internet or the VPN. |
| Done, but the hub shows no chats | Restart Claude Code and send a message, then type `/promptkeep:status`. |

Two people on one laptop: read
[When someone else uses your computer](../../plugins/claude-code/README.md#when-someone-else-uses-your-computer) first.
