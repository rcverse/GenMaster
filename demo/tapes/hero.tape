# One prompt, every row. The page shows the prepared files and the exported table.
Output out/hero.gif
Output out/hero.webm
Source tapes/frame.tape
Source tapes/open.tape

Type "genmaster setup"
Enter
Wait+Screen /Project name/
Type "review"
Enter
Wait+Screen /CSV file/
Sleep 600ms
Enter
Wait+Screen /abstracts.csv/
Sleep 2s
Enter

Hide
Wait+Screen /Create the first recipe/
Enter
Wait+Screen /Recipe name/
Enter
Wait+Screen /Prompt mode/
Enter
Wait+Screen /Prompt file/
Down 2
Sleep 250ms
Show
Sleep 2.5s
Enter
Wait+Screen /Add user suffix/
Enter
Wait+Screen /Choose the columns/
Sleep 400ms
Down
Space
Sleep 800ms
Down
Space
Sleep 3s
Enter

Hide
Wait+Screen /Which columns/
Enter
Wait+Screen /Extra settings column/
Enter
Wait+Screen /Customize generation/
Type "y"
Wait+Screen /API format/
Enter
Wait+Screen /Structured output/
Show
Sleep 1s
Type "y"
Wait+Screen /Schema mode/
Enter
Wait+Screen /Schema file/
Sleep 2.5s
Enter

# The recording uses the demo server and a dummy key.
Hide
Wait+Screen /Model/
Ctrl+U
Type@5ms "gemini-3.1-flash-lite"
Enter
Wait+Screen /Base URL/
Source out/local.tape
Enter
Wait+Screen /Max output tokens/
Enter
Wait+Screen /Thinking level/
Enter
Wait+Screen /Media resolution/
Enter
Wait+Screen /Concurrency/
Backspace
Type "2"
Enter
Wait+Screen /Retry count/
Enter
Wait+Screen /Seconds to wait/
Enter
Wait+Screen /API key environment variable/
Enter
Wait+Screen /Save this recipe/
Show
Sleep 4s
Enter
Hide
Wait+Screen /Store an API key/
Enter
Wait+Screen /Setup complete/
Sleep 400ms
Type "clear"
Enter
Sleep 300ms
Show

Type@35ms "# Check what each of the 12 requests will send"
Enter
Type@45ms "genmaster run start review --dry-run"
Enter
Wait+Screen /nothing was executed/
Wait+Screen /127[.]0[.]0[.]1:[0-9]+/
Sleep 5s
Screenshot out/hero-preview.png

# Apply the saved preview. The recording shell copies its real ID.
Type@45ms "genmaster run apply --id "
Paste
Type " --yes"
Sleep 400ms
Enter
Wait+Screen /Next steps/
Sleep 4s

Source tapes/cut.tape
Type@35ms "# Save the decisions and reasons in Excel"
Enter
Type@45ms "genmaster run export review screening"
Sleep 350ms
Enter
Wait+Screen /Export Result/
Sleep 4s
Source tapes/close.tape
