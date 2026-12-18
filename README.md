# Python Discord Bot

A Discord bot for server moderation, music playback, reminders and link previews. It uses discord.py and includes English and French language files.

## Quick start

Use a private test server for the first run. The launcher installs Python packages and can download FFmpeg and Node.js. Review `bot/core/run.py` before starting it.

1. Install Python 3 with pip. Python 3.12 is a suggested starting point. The dependency list has no version pins.
2. Create a Discord application and bot, then invite it to the test server with application commands enabled. The client requests all intents, including Server Members, Presence and Message Content. Enable the corresponding privileged intents in the Developer Portal.
3. Create `bot/token/token.txt` and put only the Discord bot token in it. The launcher reads a file, so a `.env` file alone will not configure this version.
4. To load the utility extension, put an OpenAI API key in `bot/token/tokengpt.txt`. The extension reads it during startup, so a missing key can also prevent reminders and other utility commands from loading.
5. Review the owner IDs, server settings and file paths in `bot/core/main.py`. Use the local token files instead of the developer-specific fallback paths. Keep credentials out of Git.

### Windows PowerShell

From the repository root, run

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe bot\core\run.py
```

### Linux and macOS

```sh
python3 -m venv .venv
.venv/bin/python bot/core/run.py
```

The repository also includes `run.bat` and `run.sh` for environments where the intended Python interpreter is already active. The launcher installs packages from `bot/core/requirements.txt`, checks for media tools and starts `bot/core/main.py`.

## Commands to try

Start with `/ping` and `/helps`. The bot loads extensions and synchronises slash commands on startup. If a command is absent, check the extension logs first.

| Area | Examples |
| --- | --- |
| Help and diagnostics | `/ping`, `/helps`, `/version` |
| Music | `/mplay`, `/mqueue`, `/mpause`, `/mresume`, `/mstop` |
| Soundboard | `/slist`, `/splay`, `/sstop` |
| Reminders | `/reminder timezone set`, `/reminder set`, `/reminder list`, `/reminder cancel` |
| Levels | `/level`, `/levelboard`, `/levelsettings` |
| Moderation | `/warn`, `/warnboard`, `/clear`, `/kick`, `/ban` |
| Message tools | `/copychannel`, `/forwardmsg`, `/vxt-toggle` |

Grant only the permissions needed for the features you enable. Test moderation and bulk actions in a disposable channel. Audio playback requires a working FFmpeg installation and voice channel access. Some media sources also require Node.js.

## Maintenance

- **Extensions** live in `bot/core/slash_commands/` and `bot/core/auto_commands/`. Shared behaviour lives in `bot/core/services/`.
- **Language files** are in `bot/lang/`. Check both English and French when changing a user-facing message.
- **Server data** includes reminders, levels, warnings and link settings in `bot/json/`. Back up this directory before updates or resets. Avoid publishing server data in commits or bug reports.
- **Troubleshooting** starts with the first failed extension in the startup log. If reporting a bug, include the command, expected result and a redacted error message.

## License

The bot is distributed under the MIT license. See [LICENSE](LICENSE).

## 📜 Credits & Acknowledgements

- **VxT-Python**: Special thanks to **[Aris-In-Vain](https://github.com/Aris-In-Vain/VxT-Python)** for the original Link Conversion logic and configuration structure.
- **Link Services**: Powered by [FixTweet](https://github.com/dangeredwolf/FixTweet) (dangeredwolf), [InstaFix](https://github.com/Wikidepia/InstaFix) (Wikidepia), and others.
- **Tools**: Powered by [discord.py](https://github.com/Rapptz/discord.py) and [yt-dlp](https://github.com/yt-dlp/yt-dlp).
