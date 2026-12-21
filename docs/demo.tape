# Demo of the installer. Re-record with: vhs docs/demo.tape  (installs into a throwaway HOME)
Output docs/demo.gif
Output docs/demo.mp4

Require curl
Set Shell bash
Set FontSize 22
Set Width 1500
Set Height 860
Set Padding 36
Set Theme "Catppuccin Mocha"
Set TypingSpeed 22ms
Set WindowBar Colorful
Set CursorBlink false

Hide
Type "export HOME=$(mktemp -d) PS1='\[\e[38;5;183m\]❯\[\e[0m\] ' && cd && clear"
Enter
Sleep 300ms
Show

Type "# One command installs a whole pack of agent skills"
Sleep 500ms
Enter
Type "curl -fsSL https://raw.githubusercontent.com/Harshupadhyay-10/agent-skill-packs/main/install.sh | bash -s -- design animation"
Sleep 600ms
Enter
Wait+Screen /Restart your agent/
Sleep 1500ms

Type "ls ~/.claude/skills | column -c 100 | head -8"
Sleep 400ms
Enter
Sleep 3s
Hide
Type "clear"
Enter
Sleep 200ms
Show

Type "# Same packs, every agent: Codex, Cursor, Gemini CLI, OpenCode, Copilot"
Sleep 500ms
Enter
Type "curl -fsSL https://raw.githubusercontent.com/Harshupadhyay-10/agent-skill-packs/main/install.sh | bash -s -- design animation --agent all"
Sleep 600ms
Enter
Wait+Screen /agents\/skills/
Sleep 4s
