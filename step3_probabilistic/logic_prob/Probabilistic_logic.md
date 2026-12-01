# Step 3: How we apply the logic

1. **Input.** Step 3 takes the records Step 2 could not link (4,664 on the contact file) and saves them as `input/records_in.xlsx`.
2. **Run.** `Funnel.probabilistic()` in `dpf.py` scores each waiting record against its possible partners: pick partners, give each field a level, add the weights (log2(m/u)) to the prior, turn the total into a probability.
3. **Decide.** For each record, its best partner is taken:
   - probability 0.99 or more and the name is not "different": link (`union`)
   - 0.03 to 0.99: review list (Step 5)
   - below 0.03: nothing happens
4. **Output.** Two files: matched (linked groups) and passed-on (not linked, go to Step 4). The example (Bianca Martins) is highlighted yellow.
5. **On the contact file.** 4,664 received, 0 linked, 1,142 pairs sent to review.
