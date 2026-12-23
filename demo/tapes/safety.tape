# Safety · stop a run partway, then send only what is left.
Output out/safety.gif
Output out/safety.webm
Source tapes/frame.tape
Source tapes/open.tape

Hide
Type "genmaster run start review --recipe v2 --dry-run"
Sleep 400ms
Enter
Wait+Screen /nothing was executed/
Sleep 400ms
Type "genmaster run apply --id "
Paste
Type " --yes"
Sleep 500ms
Enter
Wait+Screen /Production run/
Show
# The first Ctrl-C lets the requests in flight finish, then stops the run.
Wait+Screen /[3-5] succeeded/
Ctrl+C
Wait+Screen /Next steps/
Sleep 2.5s
Screenshot out/safety-stopped.png

Source tapes/cut.tape
Type@25ms "# Carry on later: only the rows not yet sent go out"
Enter
Type@32ms "genmaster run resume review screening --scope pending --dry-run"
Sleep 400ms
Enter
Wait+Screen /nothing was executed/
Sleep 4s
Screenshot out/safety-resume.png
Hide
Type "genmaster run apply --id "
Paste
Type " --yes"
Sleep 500ms
Enter
Wait+Screen /Next steps/
Show
Sleep 2.5s
Source tapes/close.tape
