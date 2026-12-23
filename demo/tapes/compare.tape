# Compare · two drafts of the instructions on the same locked sample.
Output out/compare.gif
Output out/compare.webm
Source tapes/frame.tape
Source tapes/open.tape

Hide
# Seed 20 was chosen because its sample holds six of the seven abstracts the drafts disagree on.
Type@25ms "# Try both drafts on the same 8 random abstracts"
Enter
Type "genmaster sample-set create review pilot --rows 8 --seed 20"
Sleep 400ms
Enter
Wait+Screen /Subset/
Sleep 400ms
Show
Type@30ms "genmaster sample run review --sample-set pilot --recipe v1 --recipe v2 --dry-run"
Sleep 400ms
Enter
Wait+Screen /nothing was executed/
Sleep 3.5s
Hide
Type "genmaster run apply --id "
Paste
Type " --yes"
Sleep 500ms
Enter
Wait+Screen /Comparison/
Show
Sleep 4s
Screenshot out/compare-result.png
Source tapes/close.tape
