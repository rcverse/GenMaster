# Hidden start of every clip: wait for the recording shell, then a clean screen.
Hide
Sleep 1s
# VHS starts zsh without startup files, so the recording configuration is sourced here.
Type "source /tmp/caffeine-review/.zdot/.zshrc && clear"
Enter
Sleep 400ms
Show
Sleep 500ms
