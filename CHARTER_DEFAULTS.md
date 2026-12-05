# Game settings from the AY26/27 charters

A guide for setting up each of the 8 Swiss games in **Tournament Setup**, taken from the **preliminary (Swiss) rounds** sections of the AY26/27 charters. type the **Game name**, add the tiebreaks in **Step 2**, then fill in **Step 3**, using the tables below.

The values follow two rules:

- **Round points:** a match win is set to **1** wherever the charter allows it.
- **Draws:** the app gives each hall half the win points for a drawn match (0.5 when a win is 1). That matches every charter that mentions draws.

**Step 3 boxes (Round Win & BYE Allocation)**

| Box in Step 3 | Meaning |
|---|---|
| Match result: **Points per round win** | Round points for a match win |
| Match result: **Boards per match** | Boards played in a match |
| BYE allocation: **Round points** | Round points a hall gets for a BYE |
| BYE allocation: box named after your **Board wins** tiebreak | Board wins a hall gets for a BYE. Shown only when Board wins is a Step 2 tiebreak |
| BYE allocation: box named after your **Set (leg) wins** tiebreak | Set (leg) wins a hall gets for a BYE. Shown only when that tiebreak is in Step 2 |
| BYE allocation: box named after your **Raw Score / Remaining Score** tiebreak | Raw score (score, spread or seed/disc count) a hall gets for a BYE. Shown only when that tiebreak is in Step 2. Tick **Enter on Results each round** instead when the BYE hall still plays for its score |

**Tiebreaks in Step 2.** Each level has a Label (any name), a Tiebreak (from the menu) and an Order. The charters' tiebreaks map to the menu like this:

| Charter tiebreak (Label) | Tiebreak menu | Order |
|---|---|---|
| Board Wins, Game Points, Set Wins (Boggle), winning board count | Board wins | Higher is better |
| Set Wins (Carrom), Leg Wins (Darts) | Set (leg) wins | Higher is better |
| Total Score, Seed Count, Total Spread | Raw Score / Remaining Score | Higher is better |
| Remaining Score (Darts) | Raw Score / Remaining Score | Lower is better |
| Buchholz, Buch score, Quality of Win | Buchholz (opponents' round points) | Higher is better |
| Direct Encounter, head-to-head | Direct encounter | Higher is better |
| First Board Wins (Othello) | First board wins (board 1, then 2, …) | Higher is better |

The menu also has Buchholz (opponents' board wins) and Sonneborn-Berger, which no charter uses.

**How the app counts Board Wins:** it sends the engine the hall's **board points**, so a drawn board counts as 0.5 board wins. This document treats every charter's board/set/game wins count the same way.

---

## Summary

| Game | Win | BYE pts | BYE boards | BYE sets/legs | BYE raw | Boards | Tiebreaks after round points |
|---|---|---|---|---|---|---|---|
| Boggle | 1 | 1 | 3 | – | blank¹ | 5 | Board Wins ↓, Total Score ↓, Direct Encounter ↓ |
| Carrom | 1 | 1 | 3 | 6 | 0 | 5 | Buchholz ↓, Board Wins ↓, Set Wins ↓, Seed Count ↓, Direct Encounter ↓ |
| Chinese chess | 1 | 1 | 3 | – | – | 5 | Board Wins ↓, Buchholz ↓ |
| Darts | 1 | 0.5 | 3 | 6 | 0 | 5 | Board Wins ↓, Leg Wins ↓, Remaining Score ↑ |
| International chess | 1 | 1 | 3 | – | – | 5 | Board Wins ↓, Direct Encounter ↓ |
| Othello | 1 | 1 | 3 | – | 99 | 5 | Board Wins ↓, Seed Count ↓, First Board Wins ↓ |
| Scrabble | 1 | 1 | 3 | – | 300 | 5 | Board Wins ↓, Total Spread ↓ |
| Weiqi | 1 | 1 | 3 | – | – | 5 | Buchholz ↓, Board Wins ↓, Direct Encounter ↓ |

Columns: **Win** = Points per round win; **BYE pts / boards / sets/legs / raw** = the Step 3 BYE allocation boxes; **Boards** = Boards per match. Tiebreaks are listed in Step 2 order, top first.
↓ = Higher is better, ↑ = Lower is better (the Order menu). "–" = that tiebreak isn't used, so its box doesn't appear in Step 3.
¹ Tick **Enter on Results each round** under the Total Score box: the hall still plays its BYE or walkover sets for its own score, so the Total Score is entered on the Results page each round.


---

**Round points :** a match is won by the hall with more board wins (a drawn board counts half each). A match level on board wins is a drawn round, and each hall receives half the points for a win. The tiebreaks below only rank halls in the standings; they never decide a match. Carrom's charter breaks a level match by sets, then seeds, which the app no longer does.

## Boggle

**Round points.**
> "The hall with the larger number of set points will win a match and be awarded 1 match point. If the two halls have equal set points, it will be considered a draw and each hall will be awarded 0.5 match points." (7.4)

**Tiebreaks.**
> "In the event of a draw of total accumulated match points, the number of sets won will be considered first, followed by the cumulative scores of each hall. If the halls remain tied, the head-to-head matchup between the tied halls will be considered" (7.6)

**BYE.**
> "In the case of a walkover of the match, the team will be awarded 3/5 set points, unless otherwise specified by the chief umpire." (2.8)

**Boards.**
> "Each match consists of five (5) sets; one (1) set played by each player." (1.1)

**Assumptions / unspecified**

- **Sets and scores:** a Boggle "set" (one player's 3 games) is entered as one board. "Cumulative scores" is the hall's total raw score (Total Score, higher is better).
- **Drawn sets:** "number of sets won" counts a drawn set as 0.5, like every Board Wins value in the app.
- **BYE:** the charter has no BYE or dummy-hall rule. The walkover rule (3 set wins, counted as a match win of 1 point) is used for the BYE. The BYE raw score isn't specified. The players still play their sets alone to get a score, so tick **Enter on Results each round** for it in Step 3; it is then entered on the Results page for each BYE or walkover.
- **Not supported:** the replay tiebreaker in 7.6.1–7.6.2 isn't supported (it's played on the day).

## Carrom

**Round points.**
> "The winning hall of a match will be awarded 1 point in the standings. Each team will be awarded 0.5 points in the case of a draw between the two teams." (12)

**Tiebreaks.**
> "If there is a tie on the rankings of the halls at the end of preliminaries, it will first be determined by quality of wins (number of wins total opponents faced), followed by counting the total number of boards won in the games. Should a tie still exist, the placing will be determined by counting the total number of sets won. Subsequently, if the counting of sets results in a tie, the placing will be determined by counting the total number of seeds. Should a tie still exist, the placing will be determined by the result of the match between the two halls" (4)

**Boards and sets.**
> "Each match between 2 halls will consist of 5 boards … Each board consists of 3 sets." (1)

**Assumptions / unspecified**

- **Buchholz:** "Quality of wins (number of wins total opponents faced)" is read as Buchholz (the sum of opponents' round points).
- **Seed count:** "Total number of seeds" is read as the seeds counted for the hall, higher is better.
- **BYE:** the charter has no BYE, dummy-hall or full-walkover rule, even though 23 halls means one hall has a BYE every round. Assumed values: a match win (1 point), 3 board wins (the minimum winning majority), 6 set wins (2 per board) and **0** seeds.
- **Not supported:** the one-set rematch in all five categories isn't supported.

## Chinese chess

**Round points.**
> "Winners of each round will be awarded 1 point; losers will be awarded 0 points and a draw will result in a score of 0.5-0.5." (2a)

**Tiebreaks.**
> "If there is a tie in the total match points, the team that has the highest accumulated Game Points will then be the winner. If there is still a tie, the Buch score (quality of wins) in the Swiss system will be used to determine the order of ranking following completion of the Swiss rounds." (5.1e)

**Boards.**
> "Each team should be comprised of 5 main players and 2 reserves." (1a)

**Assumptions / unspecified**

- **Game Points:** "accumulated Game Points" (a drawn game counts 0.5) are exactly the app's Board Wins, so this matches.
- **BYE:** no BYE or dummy-hall rule. Assumed values: a match win (1 point) and 3 board wins.

## Darts

**Round points.**
> "1 Round Point is awarded when matched against the Dummy Hall or when the opponent Hall forfeits. 2 points are awarded to halls who win through normal play." (Scoring 1)

**Tiebreaks.**
> "The top 16 teams will proceed on to the Round of 16, based on the following metrics, from highest to lowest precedence: Round Points, Board Wins, Leg Wins, Total Score." (Game Structure 4)

**BYE round and board wins.**
> "Halls that match with Hall 24 will win the round by default, and will be awarded 1 Round Point only." (Game Structure 3)
>
> "Against a forfeiting hall, 5 Board Wins are awarded, and against the dummy hall, 3 Board Wins are awarded." (Scoring 2)

**BYE leg wins.**
> "Against a dummy or forfeited hall, 2 Board Wins are awarded in Preliminaries and Round of 16" (Scoring 3)

**BYE total score.**
> "Against dummy or forfeited halls, 903 points (301 * 3=903) are awarded for each Leg Win awarded." (Scoring 4)

**Total score definition.**
> "Total Score is the total of the points scored throughout all the legs." (Scoring 4)

**Assumptions / unspecified**

- **Round points scaled:** the charter gives 2 for a win and 1 for a BYE. To follow "1 per win", both are halved to **1 and 0.5**. The rankings come out exactly the same. If the standings should show the charter's own numbers, use 2 and 1 instead.
- **BYE leg wins:** Scoring 3 says "2 Board Wins" under *Leg Wins*. This is read as 2 **leg** wins for each board awarded: 3 boards × 2 = **6 leg wins**.
- **BYE Remaining Score:** set to **0**. The charter's BYE award counts points scored (903 per leg win), which doesn't fit Remaining Score; 0 remaining is the counterpart of scoring every point, so a BYE hall gets the best value on this tiebreak.
- **Remaining Score:** the charter ranks by "Total Score", defined as points scored (Scoring 4), which would be higher is better. The app keeps **Remaining Score, lower is better**, as in the original settings.
- **If Total Score is used instead:** the BYE raw score would be points scored: 903 per board won, 3 × 903 = **2709** (higher is better). The literal text says 903 per *leg* win, which would give 6 × 903 = 5418. That looks like a drafting error: 903 (301 × 3) is the most a player can score in one 3-leg board, and 5418 is more than a hall can score in a real 5-board match (5 × 903 = 4515).

## International chess

**Round points.**
> "The winner of a Match will be awarded 1 match point in the Swiss Perfect table; a draw awards 0.5 match point to both teams while the losing team will be awarded 0 match point." (48c)

**Tiebreaks.**
> "The total winning board counts of each of the two halls across 6 rounds will be considered. The higher winning board count hall will be ranked higher." (18a)
>
> "Should board counts be unable to differentiate the two halls, if the two halls have played against each other in any of the 6 rounds, the winner of that round will determine which hall will be ranked higher" (18b)

**BYE.**
> "A dummy hall may be appended to the list of halls should there be an odd-number Halls playing. Halls that match with the dummy hall will win the round by default." (17)

**Assumptions / unspecified**

- **Board Wins:** "winning board count" is taken as the hall's board score (a drawn board counts 0.5).
- **BYE board wins:** not given. Set to **3**, the minimum winning majority, which matches the Darts dummy hall and the Boggle walkover. Another reading is 5: by rule 9b every absent opponent gives a board win.
- **Head-to-head approximation:** the engine's Direct Encounter compares results between halls tied on round points only, not halls also tied on Board Wins.
- **Not supported:** the tie-breaker match in 18c isn't supported.

## Othello

**Round points.**
> "Points awarded for each match will be as follows: a. Win: 1 point b. Draw: 0.5 point c. Lose: 0 point" (Fixtures 3)

**Tiebreaks.**
> "In the case where halls have the same points at the end of Preliminaries, their ranking will be determined by the number of board wins of each hall. If the number of board wins are the same, the rankings will be determined by the respective seed counts. If the seed counts are the same, the total number of wins of each board will be considered starting from the 1st board." (Ending the Game 8)

**BYE.**
> "In the event of a walkover, the non-defaulting hall will be awarded a 5-0 win with 33-0 discs on all 5 boards." (Before the Game 3)

**Assumptions / unspecified**

- **BYE:** no BYE or dummy-hall rule. **Decided (4 Dec 2026): 3 board wins and 3 × 33 = 99 seeds**, a minimum win like most other games. (The walkover rule would give 5 board wins and 5 × 33 = 165.)
- **Seed count:** "Seed count" is the hall's total discs (raw score, higher is better).
- **First Board Wins:** the last tiebreak (wins on board 1, then board 2, and so on) is the **First board wins** tiebreak in the Step 2 menu. A drawn board counts 0.5. A BYE or walkover puts its board wins on the first boards, so the Othello BYE (3 boards) counts as wins on boards 1–3. This answers the TODO note "check if any tiebreak uses the first board": **Othello does**.

## Scrabble

**Round points.**
> "At the end of Preliminary Round 1, Halls which have scored a Round Win will have one win added to their Win Count." (3.2.2)

**Tiebreaks.**
> "Cumulative Round Win(s) … If multiple halls have the same number of Cumulative Round Wins, halls will then be further ranked by the Cumulative Board Win(s). … If multiple halls have the same Cumulative Round and Board Wins, then halls will be further ranked by the Cumulative Spread of the Team." (3.2.4)

**BYE.**
> "A hall with a Walkover Round will be given three Board Wins and 300 points spread distributed across the first three tables." (15.2.2)

**Assumptions / unspecified**

- **Round draws:** a Round Draw is defined (1.5) but **no points are given for it**. The app's 0.5 is assumed.
- **Board draws:** a Board Draw (1.7) counts as 0.5 board wins, like every Board Wins value in the app.
- **BYE:** no BYE rule. The Walkover Round is used: 1 round win, 3 board wins and a **300** spread.
- **Spread:** spread is entered as the hall's raw score per board and can be negative.

## Weiqi

**Round points.**
> "Win: 1 game point Loss: 0 game points" (Scoring Method 1)

**Tiebreaks.**
> "Quality of Win: The hall with the higher Quality of Win (determined by the cumulative scores of opponents faced) will be ranked higher. For example, a 5:0 win is considered a higher quality than a 4:1 win, which is higher than a 3:2 win. A 3:0 walkover win is ranked lower than a 3:2 win unless otherwise specified by the chief umpire." (Scoring Method 1.1)
>
> "Total Boards Won: The hall with the higher total number of boards won cumulatively throughout the tournament will be ranked higher." (1.2)
>
> "Head-to-Head Comparison: If two halls have played against each other previously, the hall that won their previous match-up will be ranked higher." (1.3)

**Assumptions / unspecified**

- **Quality of Win:** the definition ("cumulative scores of opponents faced") is Buchholz, but the examples describe winning margin (5:0 beats 4:1). The definition is used (**Buchholz**). The engine has no winning-margin tiebreak.
- **Round draws:** no hall-level draw is defined. Komi of 7.5 rules out drawn boards, and 5 boards rule out a level match, so it can't happen.
- **BYE:** no BYE rule. Assumed values: a win (1 point) and **3** board wins, based on the "3:0 walkover win" example.
- **Number of rounds:** the charter says both "5 preliminary rounds" and "After 6 rounds". Not a Setup setting, but worth confirming.
- **Not supported:** the rematch tiebreak (1.4) isn't supported.

