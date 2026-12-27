# Story topic research

This is the readable copy. The planner reads `data/keyword-bank.json`, which also records which keywords
are used: `studio.py topic` prints the next one and `studio.py plan <name>` (no topic) plans it. A keyword
is marked used only by `studio.py approve <name>`, after you approve the shots. A hand-written draft names
its keyword with `studio.py import <name> <draft> --keyword "..."`. A typed topic that matches a keyword is
refused while that keyword's art is missing.
Each bank entry also lists `must_include` (words the lines must say) and `needs` (settings and props).
`topic` skips entries whose art is not all in `assets/library.json` and says what is missing.

Date: 2026-12-27. Source: vidIQ keyword search (free plan). Volume is vidIQ's estimate of monthly YouTube
searches for the exact keyword, from all searchers, not only parents of 3 to 6 year olds. Competition and
overall score are out of 100. Sorted by overall score.

| # | Keyword | Volume / month | Competition | Overall | Story idea | Setting |
|---|---|---:|---|---:|---|---|
| 1 | sharing for kids | 74,044 | 35 Low | 70 | Mimi shares berries | forest-clearing |
| 2 | brushing teeth for kids | 23,896 | 25.6 Low | 69 | Pip brushes before bed | bathroom |
| 3 | feelings for kids | 50,206 | 36.5 Low | 68 | Mimi gets flustered, names the feeling | garden |
| 4 | kindness for kids | 90,309 | 42.5 Medium | 67 | Pip helps Ducky | riverbank |
| 5 | animals for kids | 432,091 | 57.5 Medium | 67 | Meet the six friends and their homes | forest-clearing, riverbank |
| 6 | counting to 10 | 170,866 | 52.5 Medium | 66 | Bruno counts | forest-clearing |
| 7 | vegetables for kids | 50,521 | 39.5 Low | 66 | Pip tries a carrot and a cabbage | garden |
| 8 | bedtime story for kids | 113,150 | 50.1 Medium | 65 | Grandma Owl reads by lantern light | owl-tree (night variant) |
| 9 | patience for kids | 9,383 | 26.1 Low | 65 | Tito and Pip wait for a sprout | garden |
| 10 | birds for kids | 34,590 | 38.5 Low | 65 | The blue bird and the nest | garden |
| 11 | telling the truth for kids | 13,807 | 30 Low | 65 | Pip owns up to a small mistake | garden |
| 12 | calm down for kids | 8,636 | 28.2 Low | 64 | Tito teaches slow breaths | riverbank |
| 13 | washing hands for kids | 12,948 | 32.1 Low | 64 | Wash after gardening | garden |
| 14 | good manners for kids | 101,294 | 52.5 Medium | 64 | Please and thank you at Pip's door | pips-house |
| 15 | healthy habits for kids | 111,394 | 52.5 Medium | 64 | A good day with Pip | pips-house, garden |
| 16 | clean up song | 137,344 | 60.5 High | 62 | Tidy up before story time | bedroom |
| 17 | taking turns for kids | 6,738 | 38.5 Low | 59 | One red ball, two friends | forest-clearing |
| 18 | rainbow colors for kids | 17,996 | 48 Medium | 59 | Find the colours after rain | riverbank |
| 19 | making friends for kids | 7,680 | 39 Low | 59 | Ducky is new | riverbank |
| 20 | bedtime routine for kids | 19,705 | 47.5 Medium | 59 | Bruno gets ready for sleep | bedroom (night variant) |

The story ideas and settings are our suggestions, not vidIQ data. Some may need new props or indoor art.

Checked and left out (volume under 750): afraid of the dark story, saying sorry for kids, how plants grow
for kids, thunderstorm for kids, day and night for kids.
